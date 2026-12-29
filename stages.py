"""Build cumulative M6–M8 stages in isolated component directories on the M5.2 node."""
import argparse
import io
from pathlib import Path
import runpy
import shlex
import subprocess
import tarfile

import remote

STAGES = ("m6", "m7", "m8")


def build(stage):
    components = STAGES[:STAGES.index(stage) + 1]
    files = {"audit.py": "desktop/src/audit.py", "external/m52/venus-canvas.patch": "desktop/src/venus-canvas.patch",
             "external/m51/args.gn": "desktop/src/args.gn"}
    for folder in ("desktop", *components):
        prefix = f"external/{folder}/"
        paths = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others",
                                         "--exclude-standard", "--", prefix]).decode().split("\0")
        for name in filter(None, paths):
            files[name] = folder + "/src/" + name.removeprefix(prefix)
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as archive:
        for name, dest in files.items():
            raw = Path(name).read_bytes().replace(b"\r\n", b"\n")
            info = tarfile.TarInfo(dest)
            info.size = len(raw)
            archive.addfile(info, io.BytesIO(raw))
    commands = [
        "set -euo pipefail", "test $(id -u) = 1000", "test $PWD = /storage/brhello",
        "tmp=$(mktemp -d)", """trap 'rm -rf "$tmp"' EXIT""", 'tar -xzf - -C "$tmp"',
        'for d in "$tmp"/*; do mkdir -p "${d##*/}/src"; rsync -rci --delete "$d/src/" "${d##*/}/src/"; done',
        "start=$SECONDS",
    ]
    for level in components:
        commands.append(f"bash {level}/src/build.sh")
    if stage == "m8":
        commands.append("bash desktop/src/chromium.sh")
    commands.extend([f"python3 desktop/src/image.py {stage}",
                     f"PYTHONPATH=$PWD python3 -B desktop/src/audit.py {stage}",
                     f"echo Build+audit seconds $((SECONDS-start)) >> {stage}/images/build.txt"])
    remote.ssh(shlex.join(["systemd-run", "--expand-environment=no", "--unit=" + remote.UNIT, "--collect", "--pipe", "--wait",
                           "-p", "MemoryMax=48G", "-p", "CPUWeight=70",
                           *remote.CONTAINER, "\n".join(commands)]), input=data.getvalue())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["build", "export"])
    parser.add_argument("stage", choices=STAGES)
    args = parser.parse_args()
    if args.operation == "build":
        build(args.stage)
    else:
        remote.idle()
        runpy.run_path("m52-guest.py")["export"](args.stage, Path("dist", args.stage))
