"""Measure an identical no-disk boot and exercise the existing synthetic M19 Home via snapshot."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from tempfile import mkdtemp

import m19vm

OUT = Path("dist/m20/qemu").resolve()
OLD = Path("dist/m19/qemu").resolve()
SERVICES = r"""
failed=$(systemctl --failed --no-legend --no-pager)
if [ -n "$failed" ]; then echo "$failed"; exit 1; fi
"""
IDLE = "sleep 5\n" + SERVICES + r"""
echo IDLE
grep -E '^Mem(Total|Available):' /proc/meminfo
"""
SDK = r"""
systemctl is-active user@1000.service
desktop /usr/bin/systemctl --user show-environment | grep -F '/buildroot/sdk/@DIGEST@/usr/bin:'
# The raw virtio disk is sector padded. Minimal BusyBox builds lack head -c.
if head -c 0 /dev/null 2>/dev/null; then
    head -c @SIZE@ /dev/vdd >/tmp/native-sdk.cpio.zst
    chmod 644 /tmp/native-sdk.cpio.zst
else
    cat /dev/vdd >/tmp/sdk.raw
    chmod 644 /tmp/sdk.raw
    desktop "$bin/nu" -n -c 'open --raw /tmp/sdk.raw | bytes at 0..<@SIZE@ | save --raw /tmp/native-sdk.cpio.zst'
fi
desktop /usr/bin/sdk-init /tmp/native-sdk.cpio.zst
"""
TOOLS = r"""
desktop /usr/bin/desktop-shell -c 'gcc --version'
desktop /bin/sh -ec '
    set -a
    . /etc/share.env
    set +a
    test "$(cd "$(gcc -print-sysroot)" && pwd -P)" = "$HOME/.local/share/buildroot/sdk/@DIGEST@/usr/x86_64-buildroot-linux-gnu/sysroot"
    /usr/lib/ld-linux-x86-64.so.2 --list "$HOME/.cargo/bin/player" >/dev/null
    echo M20-T09-PASS
    unset OPENAI_API_KEY CODEX_API_KEY CODEX_ACCESS_TOKEN
    export CODEX_HOME="$XDG_RUNTIME_DIR/codex-test"
    mkdir "$CODEX_HOME" "$HOME/src/m20-sandbox"
    cd "$HOME/src/m20-sandbox"
    git init -q
    codex --version
    codex sandbox -- /bin/sh -ec "
        cargo --version
        gcc --version
        uv --version
        deno --version
        mise --version
        go version"
    test ! -e "$CODEX_HOME/auth.json"
    echo M20-T10-PASS'
"""


def maintenance(stage):
    work = Path(mkdtemp(prefix=stage + "-", dir=OUT))
    m19vm.esp(OLD if stage == "m19" else OUT, work)
    checks = m19vm.MAINTENANCE
    if stage in ("m21", "m22"):
        checks = m19vm.MAINTENANCE_BASE + r"""
systemd-run --quiet --wait --pipe --uid=share /usr/bin/desktop-shell -ec '
    test "$SHELL" = /bin/sh
    test "$PATH" = /usr/bin
    for tool in cargo rustc rustup gcc; do test ! -e "/usr/bin/$tool"; done
    os version'
"""
    elapsed = m19vm.boot(work, False, checks + IDLE)
    log = (work / "maintenance.log").read_text(errors="replace")
    total, available = map(int, re.findall(r"^Mem(?:Total|Available):\s+(\d+)", log, re.M))
    stats = dict(shell_seconds=round(elapsed, 3), total_kib=total, available_kib=available,
                 used_kib=total - available)
    print(stats)
    (OUT / (stage + "-idle.json")).write_text(json.dumps(stats, indent=2) + "\n")
    return work


def migrate(*, sandbox=True):
    script = "mkdir -p /run/m21\n"
    for name in ("bootstrap.sh", "rustup.sh", "shims.sh"):
        content = (Path("external/m21") / name).read_text()
        script += f"cat > /run/m21/{name} <<'END_SCRIPT'\n{content}\nEND_SCRIPT\n"
    script += r"""
desktop /bin/sh -ec '
    set -a
    . /etc/share.env
    set +a
    cd "$HOME"
    cp .cargo/.crates.toml /tmp/before.toml
    cp .cargo/.crates2.json /tmp/before.json
    sh /run/m21/bootstrap.sh
    diff /tmp/before.toml .cargo/.crates.toml
    diff /tmp/before.json .cargo/.crates2.json
    cargo install --list >/tmp/records
    test "$(grep -c "^.* v[0-9]" /tmp/records)" = 12
    for app in bwrap codex deno files mise niri nu panel pinyin player terminal uv uvx; do
        test -x ".cargo/bin/$app"
    done
    /usr/bin/desktop-shell -c "rustc --version; cargo --version; gcc --version"
    echo M21-T08-PASS
"""
    if not sandbox:
        return script + "'\n"
    return script + r"""
    unset OPENAI_API_KEY CODEX_API_KEY CODEX_ACCESS_TOKEN
    export CODEX_HOME="$XDG_RUNTIME_DIR/codex-test"
    mkdir "$CODEX_HOME" src/m21-sandbox
    cd src/m21-sandbox
    git init -q
    codex sandbox -- /bin/sh -ec "
        rustc --version
        cargo --version
        gcc --version
        mise current rust"
    test ! -e "$CODEX_HOME/auth.json"
    echo M21-T09-PASS'
"""


def desktop(stage):
    work = Path(mkdtemp(prefix="desktop-", dir=OUT))
    print(f"WHPX snapshot in {work}", flush=True)
    m19vm.esp(OUT, work)
    sdk = (OUT / "native-sdk.cpio.zst").read_bytes()
    digest = hashlib.sha256(sdk).hexdigest()
    (work / "sdk.raw").write_bytes(sdk + bytes(-len(sdk) % 512))
    # Keep the desktop, process, GPU and screenshot assertions from M19.
    checks = m19vm.DESKTOP.replace(
        "/mise/shims:/usr/bin$", f"/mise/shims:/home/share/.local/share/buildroot/sdk/{digest}/usr/bin:/usr/bin$"
    )
    tools = TOOLS
    if stage == "m21":
        checks = checks.replace("^PATH=/home/share/.cargo", "^PATH=/home/share/.local/share/buildroot/rust-shims:/home/share/.cargo")
        tools = migrate()
    checks += (SDK + tools).replace("@SIZE@", str(len(sdk))).replace("@DIGEST@", digest) + SERVICES
    m19vm.boot(work, True, checks, OLD / "data.raw",
               ["-drive", "file=sdk.raw,format=raw,if=virtio,readonly=on"], timeout=600 if stage == "m21" else 120)
    print("WHPX desktop and service checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("m19", "m20", "desktop", "m21"))
    stage = parser.parse_args().stage
    if stage == "m21":
        OUT = Path("dist/m21/qemu").resolve()
    if stage != "desktop":
        maintenance(stage)
    if stage != "m19":
        desktop(stage)
