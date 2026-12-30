"""Export the public M23 profiles or boot the new QEMU image on KVM or WHPX."""
import argparse
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

import remote
from external.m23.gateway import worker

ROOT = Path("dist/m23/public")
FILES = ("buildroot.efi", "kernel.config", "files.txt", "audit.json")
BUILD = ("build.config", "busybox.config", "host.txt", "packages.json", "sources.tsv", "sources.sha256")


def verify(path):
    sums = dict(line.split()[::-1] for line in (path / "SHA256SUMS").read_text().splitlines())
    if set(sums) != set(FILES):
        raise ValueError("Unexpected profile file list")
    for name in FILES:
        with (path / name).open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != sums[name]:
                raise ValueError(f"Checksum failed for {name}")


def export():
    root = "/var/lib/machines/br-m23/work"
    for folder, names in (("build", BUILD), ("qemu", (*FILES, "SHA256SUMS")), ("ux", (*FILES, "SHA256SUMS"))):
        out = ROOT / folder
        out.mkdir(parents=True, exist_ok=True)
        source = "out/images" if folder == "build" else folder
        # Only fixed public paths. Never fetch a device image, Home or build logs.
        for name in names:
            path = f"{root}/{source}/{name}"
            with (out / name).open("wb") as f:
                remote.ssh(f'test "$(realpath -e {path})" = {path} && cat {path}', stdout=f)
        if folder != "build":
            verify(out)
            print(folder, (out / "buildroot.efi").stat().st_size, "bytes")
    with (ROOT / "legal-info.tar").open("wb") as archive:
        remote.ssh(shlex.join([*worker(), "bash repo/external/m23/release-sources.sh"]),
                   stdin=subprocess.DEVNULL, stdout=archive)


def test():
    import m19vm

    linux = sys.platform == "linux"
    out = (Path("../qemu") if linux else ROOT / "qemu").resolve()
    verify(out)
    work = Path(tempfile.mkdtemp(prefix="kvm-" if linux else "whpx-", dir=out))
    command = None
    if linux:
        # Use Debian's QEMU and blank OVMF store. The only writable disks are
        # disposable files and a virtual FAT directory within this test run.
        fw = Path(os.environ.get("OVMF_DIR", "/usr/share/OVMF")).resolve()
        boot = work / "esp/EFI/BOOT"
        boot.mkdir(parents=True)
        shutil.copyfile(out / "buildroot.efi", boot / "BOOTX64.EFI")
        shutil.copyfile(fw / "OVMF_VARS_4M.fd", work / "vars.fd")
        command = [
            "qemu-system-x86_64", "-machine", "q35,accel=kvm", "-cpu", "host", "-smp", "4",
            "-m", "4096M", "-display", "none", "-serial", "stdio", "-monitor", "none",
            "-no-reboot", "-nic", "none", "-drive", f"if=pflash,format=raw,readonly=on,file={fw / 'OVMF_CODE_4M.fd'}",
            "-drive", "if=pflash,format=raw,file=vars.fd", "-drive", "file=fat:rw:esp,format=raw,if=none,id=esp",
            "-device", "virtio-blk-pci,drive=esp,serial=m19-esp",
        ]
    else:
        m19vm.esp(out, work)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    checks = m19vm.MAINTENANCE_BASE + r"""
grep -F 'm19.profile=qemu m19.rev=@REV@ m19.kind=public m19.home=share ' /proc/cmdline
test "$(cat /usr/lib/m19-version)" = @REV@
test "$(uname -r)" = 6.18.7
test ! -e /usr/bin/rustc && test ! -e /usr/bin/gcc || exit 1
test -x /usr/bin/ssh-keygen
test -x /usr/bin/curl
busybox sha256sum /usr/bin/busybox
systemctl --failed --no-pager --no-legend >/run/failed
cat /run/failed
test ! -s /run/failed
echo M23-T05-PASS
"""
    print(work)
    m19vm.boot(work, False, checks.replace("@REV@", revision), vm_command=command)
    if b"M23-T05-PASS" not in (work / "maintenance.log").read_bytes():
        raise RuntimeError("Missing M23 boot result")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("export", "test"))
    args = parser.parse_args()
    (export if args.action == "export" else test)()
