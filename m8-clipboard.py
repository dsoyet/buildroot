"""Build only the optional clipboard component with the existing M5.1 SDK."""
import argparse
import hashlib
from pathlib import Path
import subprocess

import remote
import ux

PART = "m8-clipboard"
DIST = Path("dist") / PART
ARTIFACTS = ("root/usr/bin/m8-clipboard", "clipboard.ext2")


def local_build():
    vm = ["smolvm", "machine", "exec", "--name", "buildroot", "-u", "brhello",
          "-e", f"HOME={remote.HOME}", "-w", remote.HOME, "--", "bash", "-ec"]
    subprocess.run([*vm, "mkdir -p m8-clipboard/src"], check=True)
    archive = DIST / "src.tar"
    archive.write_bytes(ux.sources(PART))
    subprocess.run(["smolvm", "machine", "cp", "--uid", "1000", "--gid", "1000", archive,
                    f"buildroot:{remote.HOME}/{PART}/src.tar"], check=True)
    subprocess.run([*vm, """exec 9<m8-clipboard
flock -n 9
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
tar -xf m8-clipboard/src.tar -C "$tmp"
rsync -rc --delete "$tmp/" m8-clipboard/src/
bash m8-clipboard/src/build.sh"""], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", help="Use the original buildroot smolvm")
    args = parser.parse_args()
    DIST.mkdir(parents=True, exist_ok=True)
    if args.local:
        local_build()
    else:
        ux.build(PART)
    for name in ("SHA256SUMS", *ARTIFACTS):
        path = DIST / Path(name).name
        if args.local:
            subprocess.run(["smolvm", "machine", "cp", f"buildroot:{remote.HOME}/{PART}/{name}", path], check=True)
        else:
            ux.fetch(f"{PART}/{name}", path)
    manifest = (DIST / "SHA256SUMS").read_text().splitlines()
    for name in ARTIFACTS:
        digest = hashlib.sha256((DIST / Path(name).name).read_bytes()).hexdigest()
        if f"{digest}  {name}" not in manifest:
            raise ValueError(f"Checksum mismatch for {name}")
