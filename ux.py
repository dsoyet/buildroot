"""CS64 controller for the M11–M13 UX5406SA profile."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import time

import m10
import remote

OUT = Path("dist/ux")
PARTS = ("m11", "m12", "m13")
EXTRA = ("changes.json",)
IMAGES = ("audit.json", "kernel.config", "root.tar.zst", "buildroot.efi", *EXTRA)


def sync(stage):
    root = Path("external") / stage
    files = {p.relative_to(root).as_posix(): p for p in root.rglob("*")
             if p.is_file() and "__pycache__" not in p.parts}
    if stage == "ux":
        files.update({"audit.py": m10.SRC / "audit.py", "process.py": Path("external/m51/process.py")})
    remote.ssh(remote.inside(f"mkdir -p {stage}/src; tar -xmf - -C {stage}/src"), input=m10.archive(files))


def build(part):
    start = time.monotonic()
    sync(part)
    remote.ssh(remote.inside(f"bash {part}/src/build.sh"))
    print(f"{part} build {time.monotonic() - start:.1f}s", flush=True)


def fetch(source, target):
    with target.open("wb") as f:
        remote.ssh(f"cat {m10.BASE}/ux/{source}", stdout=f)


def inputs():
    sync("ux")
    remote.ssh(remote.inside("bash ux/src/input.sh"))
    for name in ("keyboard", "uinput.ko", "input-event-codes.h"):
        fetch("input/" + name, OUT / name)


def package():
    start = time.monotonic()
    sync("ux")
    remote.ssh(f"cd {m10.BASE} && bash ux/src/package.sh")
    print(f"Packaging {time.monotonic() - start:.1f}s", flush=True)
    for name in (*IMAGES, "SHA256SUMS"):
        fetch("images/" + name, OUT / name)
    m10.verify(OUT, EXTRA)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=(*PARTS, "ux"))
    parser.add_argument("action", choices=("build", "package", "test", "update", "live-update"))
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    parts = PARTS if args.stage == "ux" else [args.stage]
    if args.action == "build":
        for part in parts:
            build(part)
        if args.stage == "ux":
            package()
    elif args.action == "test":
        if "m13" in parts:
            inputs()
        if args.stage == "ux":
            subprocess.run([sys.executable, "m10.py", "test"], check=True,
                           env={**os.environ, "UX_TEST_OUT": str(OUT)})
            subprocess.run([sys.executable, "external/ux/auth.py"], check=True)
        for part in parts:
            subprocess.run([sys.executable, f"external/{part}/test.py"], check=True)
    elif args.stage != "ux":
        parser.error("Only the integrated profile can be packaged or deployed")
    elif args.action == "package":
        package()
    elif args.action == "live-update":
        m10.verify()
        m10.install("update", OUT, EXTRA)
    else:
        from external.ux.update import update
        m10.verify(OUT, EXTRA)
        update(OUT)
