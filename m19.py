"""CS64 controller. Only public build inputs and outputs cross the SSH boundary."""
import argparse
import hashlib
from pathlib import Path
import shlex
import subprocess
import sys
import time

import m10
import remote
import ux


def worker(command, sync=False, baseline=None, stage="m19"):
    archive = None
    prefix = ""
    folder = "m22-os" if stage == "m22" else stage
    if stage in ("m20", "m21", "m22"):
        entries = "m3 m8 m18 m51 ux17" if stage == "m22" else "dl m2-sdk m3 m8 m11 m14 m18 m51 ux17"
        prefix = f"""cd {folder}
mkdir -p m19
for entry in {entries}; do
    ln -sfn "../$entry" "$entry"
done
"""
    if sync:
        # Only tracked source paths. Local keys, user images and untracked
        # test inputs must never enter the builder.
        names = subprocess.check_output([
            "git", "ls-files", "-z", "--", "external/m19", "external/m16/idle.c",
            *(["external/m20"] if stage != "m19" else []),
            *(["external/m21"] if stage in ("m21", "m22") else []),
            *(["external/m22", "external/busybox.seed", "external/m4/tools.seed"] if stage == "m22" else []),
            "external/m17/os.rs", "external/m17/console.rs", "external/m51/process.py",
            *("external/m18/" + name for name in
              "os.patch os-update.rs profile.sh image.rs tree.rs dev.sh".split())
        ]).decode().split("\0")
        files = {}
        for name in filter(None, names):
            path = Path(name)
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Unexpected build input: {name}")
            key = path.relative_to("external").as_posix().removeprefix("m19/").removeprefix("m51/")
            files[key] = path
        if baseline:
            files["baseline.json"] = baseline
        archive = m10.archive(files)
        command = """tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
tar xf - -C "$tmp"
if test -f "$tmp/baseline.json"; then mv "$tmp/baseline.json" m19/baseline.json; fi
rsync -rc --delete "$tmp/" m19/src/
""" + command
    remote.ssh(f"install -d -o 1000 -g 1000 {m10.BASE}/{folder} && "
               + shlex.join([*remote.worker(folder), f"exec 9<{folder}; flock -n 9\n" + prefix + command]), input=archive)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "package", "test", "run"))
    parser.add_argument("--profile", choices=("ux", "qemu"), default="qemu")
    versions = parser.add_mutually_exclusive_group()
    for stage in ("m20", "m21", "m22"):
        versions.add_argument("--" + stage, dest="stage", action="store_const", const=stage, default="m19")
    args = parser.parse_args()
    stage = args.stage
    if stage != "m19" and subprocess.check_output(["git", "status", "--porcelain", "--", "external"]):
        raise RuntimeError(f"Commit the {stage} profile inputs before building")
    rev = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    out = Path("dist") / stage / args.profile
    out.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    if args.action == "build":
        baseline = None
        if stage != "m19":
            subprocess.run([sys.executable, "external/m20/audit.py", "baseline", args.profile, stage], check=True)
            baseline = out / "baseline.json"
        worker(f"bash m19/src/build.sh {args.profile} {rev}", sync=True, baseline=baseline, stage=stage)
    elif args.action == "package":
        worker(f"bash m19/src/package.sh {args.profile} {rev}", stage=stage)
        names = {"buildroot.efi", "audit.json", "files.txt"}
        images = "m19/images/"
        if stage == "m22":
            images = "m22-os/" + images
            names.update(("build.log", "build.config"))
        elif stage != "m19":
            images = stage + "/" + images
            names.add("native-sdk.cpio.zst")
        ux.fetch(images + "SHA256SUMS", out / "SHA256SUMS")
        checks = dict(line.split()[::-1] for line in (out / "SHA256SUMS").read_text().splitlines())
        if checks.keys() != names:
            raise ValueError("Unexpected export")
        for name in sorted(names):
            path = out / name
            ux.fetch(images + name, path)
            with path.open("rb") as file:
                if hashlib.file_digest(file, "sha256").hexdigest() != checks[name]:
                    raise ValueError(f"Checksum failed for {name}")
        print("UKI bytes", (out / "buildroot.efi").stat().st_size)
    else:
        if args.profile != "qemu" or stage != "m19":
            parser.error("Only disposable QEMU disks are supported")
        from m19vm import launch
        launch(out.resolve(), args.action == "test")
    print(f"{stage.upper()} {args.action} {time.monotonic() - start:.1f}s")


if __name__ == "__main__":
    main()
