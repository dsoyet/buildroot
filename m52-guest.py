"""Build M5.2 on the existing M5.1 node and verify the standalone guest export."""

from compression import zstd
import hashlib
import io
from pathlib import Path
import shlex
import shutil
import subprocess
import tarfile
import tempfile

import remote


IMAGES = ("bzImage", "rootfs.ext2", "empty-home.ext4", "tools.ext2",
          "packages.json", "build.txt", "audit.json")
DEST = Path("dist/m52-guest")


def build():
    # Share the build unit with M5.1 to exclude concurrent Ninja jobs on out/m51.
    inputs = io.BytesIO()
    with tarfile.open(fileobj=inputs, mode="w") as tar:
        for path in map(Path, ("external/m52/guest.sh", "external/m52/venus-canvas.patch", "audit.py")):
            data = path.read_bytes().replace(b"\r\n", b"\n")
            member = tarfile.TarInfo(path.name)
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
    remote.ssh(shlex.join([
        "systemd-run", "--unit=" + remote.UNIT, "--collect", "--pipe", "--wait",
        "-p", "KillSignal=SIGINT", "-p", "MemoryMax=48G", "-p", "CPUWeight=70",
        *remote.CONTAINER, "mkdir -p m52; tar -xf - -C m52; bash m52/guest.sh",
    ]), input=inputs.getvalue())


def export(stage='m52', dest=DEST):
    dest.mkdir(exist_ok=True, parents=True)
    command = remote.inside(f"cd {stage}/images; sha256sum " + " ".join(IMAGES))
    hashes = dict(line.split()[::-1] for line in remote.ssh(
        command, capture_output=True, text=True).stdout.splitlines())
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        for name in IMAGES:
            path = Path(tmp, name)
            command = remote.inside(f"m51/host/bin/zstd -1 -qc {stage}/images/" + name)
            with subprocess.Popen([*remote.SSH, command], stdout=subprocess.PIPE) as p:
                with zstd.open(p.stdout) as stream, path.open("wb") as output:
                    shutil.copyfileobj(stream, output, 1024 * 1024)
                if p.wait():
                    raise RuntimeError(f"Export failed for {name}")
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != hashes[name]:
                    raise RuntimeError(f"SHA-256 mismatch for {name}")
            print(name, hashes[name], flush=True)
        for name in IMAGES:
            Path(tmp, name).replace(dest / name)


if __name__ == "__main__":
    build()
    export()
