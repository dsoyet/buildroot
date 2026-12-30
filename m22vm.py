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


def system():
    """Only use synthetic Home and ESP. Verify the saved image after rolling back."""
    from pyfatfs.PyFatFS import PyFatFS
    from external.m20.audit import measure

    checked(OUT, "buildroot.efi")
    m20vm.OUT = OUT
    m20vm.maintenance("m22")
    work = Path(mkdtemp(prefix="system-", dir=OUT))
    print(work, flush=True)
    overlay(work, "user-home")
    m19vm.esp(OUT, work)
    old = checked(OLD, "buildroot.efi")
    digest = hashlib.sha256(old).hexdigest()
    if digest != "25a2c147977e368535e4c1490c8c75f9f6b4e97a3e0a212a943d39dc226056b5":
        raise ValueError("Unexpected M21 QEMU release")
    checks = desktop(False) + scripts("test.sh") + r"""
desktop /bin/sh -ec '
""" + RECORDS + r"""
    records >/tmp/after
    diff .cache/m22-before /tmp/after
    test -z "$(systemctl --user --failed --no-legend --no-pager)"
    systemctl --user show-environment | grep "/mise/shims:/usr/bin$"
    /usr/bin/desktop-shell -c "gcc --version; cargo --version"
    sh /run/m22/test.sh probe
    unset OPENAI_API_KEY CODEX_API_KEY CODEX_ACCESS_TOKEN
    export CODEX_HOME="$XDG_RUNTIME_DIR/codex-test"
    mkdir "$CODEX_HOME" src/m22-sandbox
    cd src/m22-sandbox
    git init -q
    codex sandbox -- /bin/sh -ec "
        gcc -dumpfullversion
        rustc --version
        cargo --version
        mise which gcc
        mise current rust"
    test ! -e "$CODEX_HOME/auth.json"'
echo M22-T13-T15-PASS
echo saved >/etc/m22-saved
os save
cat /dev/vdd >/tmp/public.efi
os update /tmp/public.efi 4f021c814b5b156e18f44af959f701bba0978147 @HASH@
os rollback
desktop /bin/sh -ec '
""" + RECORDS + r"""
    records >/tmp/after
    diff .cache/m22-before /tmp/after'
echo M22-T16-PASS
"""
    m19vm.boot(work, True, checks.replace("@HASH@", digest) + m20vm.SERVICES, DATA,
               ["-drive", f"file={OLD / 'buildroot.efi'},format=raw,if=virtio,readonly=on"], timeout=240)
    with PyFatFS(str(work / "esp.raw"), offset=1 << 20, read_only=True) as fs:
        saved = fs.readbytes("EFI/Linux/buildroot.efi")
    hashes = re.findall(rb"Installed ([0-9a-f]{64})\.", (work / "desktop.log").read_bytes())
    if len(hashes) != 3 or hashes[0] != hashes[2] or hashes[0] != hashlib.sha256(saved).hexdigest().encode():
        raise ValueError("Rollback digest mismatch")
    (work / "saved.efi").write_bytes(saved)
    measure(work / "saved.efi", "qemu", "m22-saved")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("snapshot", "user", "system"))
    OUT.mkdir(parents=True, exist_ok=True)
    {"snapshot": snapshot, "user": user, "system": system}[parser.parse_args().mode]()
