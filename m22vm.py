"""Check the two migrations separately, preserving a synthetic M21 Home snapshot."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
from tempfile import mkdtemp

import m19vm
import m20vm

OUT = Path("dist/m22/qemu").resolve()
OLD = Path("dist/m21/qemu").resolve()
DATA = m20vm.OLD / "data.raw"
DIGEST = "d1e913e138dd8583473212318f19f917ab605f9603ccc2a47ffad92334055669"


def checked(base, name):
    data = (base / name).read_bytes()
    expected = dict(line.split()[::-1] for line in (base / "SHA256SUMS").read_text().splitlines())
    if hashlib.sha256(data).hexdigest() != expected[name]:
        raise ValueError(name)
    return data


def desktop(old):
    checks = m19vm.DESKTOP.replace("^PATH=/home/share/.cargo", "^PATH=/home/share/.local/share/buildroot/rust-shims:/home/share/.cargo")
    if old:
        checks = checks.replace("/mise/shims:/usr/bin$", f"/mise/shims:/home/share/.local/share/buildroot/sdk/{DIGEST}/usr/bin:/usr/bin$")
    return checks


def snapshot():
    """M21's WHPX run was ephemeral. Replay its migration on a disposable overlay."""
    work = Path(mkdtemp(prefix="baseline-", dir=OUT))
    print(work, flush=True)
    checked(OLD, "buildroot.efi")
    m19vm.esp(OLD, work)
    sdk = checked(OLD, "native-sdk.cpio.zst")
    (work / "sdk.raw").write_bytes(sdk + bytes(-len(sdk) % 512))
    subprocess.run(["dist/winq/bin/bin/qemu-img.exe", "create", "-f", "qcow2", "-F", "raw",
                    "-b", DATA, work / "home.qcow2"], check=True)
    init = m20vm.SDK.replace("@SIZE@", str(len(sdk))).replace("@DIGEST@", DIGEST)
    migrate = m20vm.migrate(sandbox=False)
    m19vm.boot(work, True, desktop(True) + init + migrate + m20vm.SERVICES, DATA,
               ["-drive", "file=sdk.raw,format=raw,if=virtio,readonly=on"], timeout=600)
    (OUT / "m21-home").write_text(work.name)


def overlay(work, name):
    src = (OUT / name).read_text()
    if not re.fullmatch(r"(baseline|user)-[\w-]+", src):
        raise ValueError("Expected a disposable Home snapshot")
    subprocess.run(["dist/winq/bin/bin/qemu-img.exe", "create", "-f", "qcow2", "-F", "qcow2",
                    "-b", OUT / src / "home.qcow2", work / "home.qcow2"], check=True)


def scripts(*paths):
    script = "mkdir /run/m22\n"
    for name in paths:
        data = (Path("external/m22") / name).read_text()
        script += f"cat >/run/m22/{name} <<'SCRIPT'\n{data}\nSCRIPT\n"
    return script


RECORDS = r"""
set -a
. /etc/share.env
set +a
cd "$HOME"
records() {
    git hash-object .cargo/.crates.toml .cargo/.crates2.json
    for app in bwrap codex deno files mise niri nu panel pinyin player terminal uv uvx; do
        test -x ".cargo/bin/$app"
        git hash-object ".cargo/bin/$app"
    done
    cargo install --list >/tmp/list
    test "$(grep -c "^.* v[0-9]" /tmp/list)" = 12
    cat /tmp/list
}
"""


def user():
    if not (OUT / "m21-home").exists():
        snapshot()
    work = Path(mkdtemp(prefix="user-", dir=OUT))
    print(work, flush=True)
    overlay(work, "m21-home")
    checked(OLD, "buildroot.efi")
    m19vm.esp(OLD, work)
    sdk = (OUT.parent / "toolchains/gcc-15.3.0-m21.tar.gz").read_bytes()
    (work / "sdk.raw").write_bytes(sdk + bytes(-len(sdk) % 512))
    checks = desktop(True) + scripts("bootstrap.sh", "user.sh", "test.sh") + r"""
cat /dev/vdd >/tmp/sdk.raw
chmod 644 /tmp/sdk.raw
desktop "$bin/nu" -n -c 'open --raw /tmp/sdk.raw | bytes at 0..<@SIZE@ | save --raw /tmp/gcc-15.3.0-m21.tar.gz'
desktop /bin/sh -ec '
""" + RECORDS + r"""
    records >.cache/m22-before
    sh /run/m22/bootstrap.sh /tmp/gcc-15.3.0-m21.tar.gz
    records >/tmp/after
    diff .cache/m22-before /tmp/after
    echo M22-T07-PASS
    sh /run/m22/test.sh probe'
"""
    m19vm.boot(work, True, checks.replace("@SIZE@", str(len(sdk))) + m20vm.SERVICES, DATA,
               ["-drive", "file=sdk.raw,format=raw,if=virtio,readonly=on"], timeout=240)
    (OUT / "user-home").write_text(work.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("snapshot", "user"))
    OUT.mkdir(parents=True, exist_ok=True)
    {"snapshot": snapshot, "user": user}[parser.parse_args().mode]()
