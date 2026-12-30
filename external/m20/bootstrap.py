"""Stage the native parts of M19's pinned wheels on the builder for an empty Home."""
import hashlib
from pathlib import Path
import sys
from zipfile import ZipFile


def stage(cache, out):
    out.mkdir()
    for prefix, digest in (
        ("cmake-4.5.2", "5e0d6b0a0e2a1feef1d9e6d5b902cc50778adffd5f1b0117981a50da08cb01cb"),
        ("ninja-1.13.2", "65a24341b5ac09fcadcc37082660be40a94174e51a937fabf6e2cae26225fa2c"),
    ):
        wheel, = cache.glob(prefix + "-*x86_64.whl")
        if hashlib.sha256(wheel.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected wheel {wheel}")
        with ZipFile(wheel) as package:
            for entry in package.namelist():
                name = entry.removeprefix("cmake/data/")
                if name == "ninja-1.13.2.data/scripts/ninja":
                    name = "bin/ninja"
                if name in ("bin/cmake", "bin/ninja") or name.startswith(
                    ("share/cmake-4.5/Modules/", "share/cmake-4.5/Templates/")
                ):
                    if name.endswith("/"):
                        continue
                    dest = out / name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(package.read(entry))
                    if name.startswith("bin/"):
                        dest.chmod(0o755)


if __name__ == "__main__":
    stage(*map(Path, sys.argv[1:]))
