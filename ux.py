"""CS64 controller for the physical UX5406SA profiles."""
import argparse
import hashlib
from pathlib import Path
import shlex
import subprocess
import sys
import time

import m10
import remote

BASE = Path("dist/ux")
OUT = Path("dist/ux17")
PARTS = ("m14", "m15", "m16", "m17")
EXTRA = ("changes.json", "ux.manifest")
IMAGES = ("audit.json", "kernel.config", "root.tar.zst", "buildroot.efi", *EXTRA)


def sources(stage):
    root = Path("external") / stage
    names = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others",
                                     "--exclude-standard", "--", root]).decode().split("\0")
    files = {Path(p).relative_to(root).as_posix(): Path(p) for p in names if p}
    if stage == "ux":
        files.update({"audit.py": m10.SRC / "audit.py", "process.py": Path("external/m51/process.py")})
    return m10.archive(dict(sorted(files.items())))


def sync(stage, build=False):
    folder = "ux17" if stage == "ux" else stage
    archive = sources(stage)
    command = f"""set -euo pipefail
mkdir -p {folder}
exec 9<{folder}
flock -n 9 || {{ echo '{folder} busy' >&2; exit 1; }}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
tar -xf - -C "$tmp"
rsync -rci --delete "$tmp/" {folder}/src/
"""
    if build:
        command += f"""rm -f {folder}/source.sha256
bash {folder}/src/build.sh
echo {hashlib.sha256(archive).hexdigest()} >{folder}/source.sha256
"""
    remote.ssh(f"install -d -o 1000 -g 1000 {m10.BASE}/{folder} && "
               + shlex.join([*remote.worker(folder), command]), input=archive)


def build(part):
    start = time.monotonic()
    sync(part, build=True)
    print(f"{part} build {time.monotonic() - start:.1f}s", flush=True)


def fetch(source, target):
    with target.open("wb") as f:
        remote.ssh(f"cat {m10.BASE}/{source}", stdout=f)


def inputs():
    BASE.mkdir(exist_ok=True, parents=True)
    # The kernel and the test-only uinput ABI are unchanged from M13.
    tools = ("keyboard", "uinput.ko", "input-event-codes.h")
    if not all((BASE / name).is_file() for name in tools):
        sync("ux")
        remote.ssh(shlex.join([*remote.worker("ux17"), "bash ux17/src/input.sh"]))
        for name in tools:
            fetch("ux17/input/" + name, BASE / name)


def revision():
    if subprocess.check_output(["git", "status", "--porcelain", "--", "external"]):
        raise RuntimeError("Commit the profile inputs before packaging")
    return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()


def package():
    rev = revision()
    start = time.monotonic()
    sync("ux")
    hashes = [hashlib.sha256(sources(p)).hexdigest() for p in PARTS]
    remote.ssh("! systemctl is-active --quiet buildroot-ux-laptop && "
               + shlex.join(["chroot", remote.ROOT, "/bin/bash", remote.HOME + "/ux17/src/package.sh", rev, *hashes]))
    print(f"Packaging {time.monotonic() - start:.1f}s", flush=True)
    for name in (*IMAGES, "SHA256SUMS"):
        fetch("ux17/images/" + name, OUT / name)
    m10.verify(OUT, EXTRA)


def test(stage):
    if stage not in ("m11", "m12"):
        inputs()
    for part in (PARTS if stage == "ux" else (stage,)):
        if part == "m17":
            subprocess.run([sys.executable, "-u", "external/ux/auth.py"], check=True)
        script = "external/ux/resume.py" if part == "m16" else f"external/{part}/test.py"
        subprocess.run([sys.executable, "-u", script], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("m11", "m12", "m13", *PARTS, "ux"))
    parser.add_argument("action", choices=("build", "package", "test", "update", "live-update", "provision"))
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    if args.action == "build":
        for part in (PARTS if args.stage == "ux" else (args.stage,)):
            build(part)
        if args.stage == "ux":
            package()
    elif args.action == "test":
        test(args.stage)
    elif args.stage != "ux":
        parser.error("Only the integrated profile can be packaged or deployed")
    elif args.action == "package":
        package()
    elif args.action == "provision":
        from external.ux.provision import provision
        provision(OUT)
    elif args.action == "live-update":
        m10.verify()
        m10.install("update", OUT, EXTRA)
    else:
        from external.ux.update import update
        m10.verify(OUT, EXTRA)
        update(OUT)
