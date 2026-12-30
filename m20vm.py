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
TOOLS = r"""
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
    elapsed = m19vm.boot(work, False, m19vm.MAINTENANCE + IDLE)
    log = (work / "maintenance.log").read_text(errors="replace")
    total, available = map(int, re.findall(r"^Mem(?:Total|Available):\s+(\d+)", log, re.M))
    stats = dict(shell_seconds=round(elapsed, 3), total_kib=total, available_kib=available,
                 used_kib=total - available)
    print(stats)
    (OUT / (stage + "-idle.json")).write_text(json.dumps(stats, indent=2) + "\n")
    return work


def desktop():
    work = Path(mkdtemp(prefix="desktop-", dir=OUT))
    print(f"M20 WHPX snapshot in {work}", flush=True)
    m19vm.esp(OUT, work)
    sdk = (OUT / "native-sdk.cpio.zst").read_bytes()
    digest = hashlib.sha256(sdk).hexdigest()
    (work / "sdk.raw").write_bytes(sdk + bytes(-len(sdk) % 512))
    # Keep the desktop, process, GPU and screenshot assertions from M19.
    checks = m19vm.DESKTOP.replace(
        "/mise/shims:/usr/bin$", f"/mise/shims:/home/share/.local/share/buildroot/sdk/{digest}/usr/bin:/usr/bin$"
    )
    checks += TOOLS.replace("@SIZE@", str(len(sdk))).replace("@DIGEST@", digest) + SERVICES
    m19vm.boot(work, True, checks, OLD / "data.raw",
               ["-drive", "file=sdk.raw,format=raw,if=virtio,readonly=on"])
    print("M20 WHPX T09 T10 and service checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("m19", "m20", "desktop"))
    stage = parser.parse_args().stage
    if stage != "desktop":
        maintenance(stage)
    if stage != "m19":
        desktop()
