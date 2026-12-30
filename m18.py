"""CS64 controller. Only public build inputs and outputs cross the SSH boundary."""
import argparse
import hashlib
from pathlib import Path
import shlex
import subprocess
import time

import m10
import remote
import ux

DIST = Path("dist/m18")


def worker(command, sync=False):
    archive = None
    if sync:
        # Only tracked source paths. Local keys, user images and untracked
        # test inputs must never enter the builder.
        names = subprocess.check_output([
            "git", "ls-files", "-z", "--", "external/m18", "external/m17", "external/m51/process.py"
        ]).decode().split("\0")
        files = {}
        for name in filter(None, names):
            path = Path(name)
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Unexpected build input: {name}")
            key = path.relative_to("external").as_posix().removeprefix("m18/").removeprefix("m51/")
            files[key] = path
        archive = m10.archive(files)
        command = """tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
tar xf - -C "$tmp"
rsync -rc --delete "$tmp/" m18/src/
""" + command
    remote.ssh(f"install -d -o 1000 -g 1000 {m10.BASE}/m18 && "
               + shlex.join([*remote.worker("m18"), "exec 9<m18; flock -n 9\n" + command]), input=archive)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "package", "test", "run"))
    parser.add_argument("--profile", choices=("ux", "qemu"), default="qemu")
    args = parser.parse_args()
    rev = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    out = DIST / args.profile
    out.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    if args.action == "build":
        worker(f"bash m18/src/build.sh {args.profile} {rev}", sync=True)
    elif args.action == "package":
        worker(f"bash m18/src/package.sh {args.profile} {rev}")
        names = {"buildroot.efi", "audit.json", "files.txt", "data.ext4.zst"}
        ux.fetch("m18/images/SHA256SUMS", out / "SHA256SUMS")
        checks = dict(line.split()[::-1] for line in (out / "SHA256SUMS").read_text().splitlines())
        if checks.keys() != names:
            raise ValueError("Unexpected M18 export")
        for name in sorted(names):
            path = out / name
            ux.fetch("m18/images/" + name, path)
            with path.open("rb") as file:
                if hashlib.file_digest(file, "sha256").hexdigest() != checks[name]:
                    raise ValueError(f"Checksum failed for {name}")
        print("UKI bytes", (out / "buildroot.efi").stat().st_size)
    else:
        if args.profile != "qemu":
            parser.error("Only disposable QEMU disks are supported")
        from m18vm import launch
        launch(out.resolve(), args.action == "test")
    print(f"M18 {args.action} {time.monotonic() - start:.1f}s")


if __name__ == "__main__":
    main()
