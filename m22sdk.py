"""Fetch pinned releases over the existing SSH connection, outside the UKI build."""
import hashlib
from pathlib import Path
import tomllib

import ux


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


out = Path("dist/m22/toolchains")
out.mkdir(parents=True, exist_ok=True)
manifest = out / "manifest.toml"
sources = Path("external/m22")
records = [(sources / "user.toml").read_bytes()]
if (sources / "cross.toml").is_file():
    records.append((sources / "cross.toml").read_bytes())
manifest.write_bytes(b"\n".join(records))
files = [manifest]
for info in tomllib.loads(manifest.read_text()).values():
    source = info["source"].removeprefix("file:///storage/brhello/")
    path = out / Path(source).name
    if not path.exists():
        tmp = path.with_suffix(".part")
        ux.fetch(source, tmp)
        if digest(tmp) != info["sha256"]:
            raise ValueError(f"Unexpected release at {source}")
        tmp.replace(path)
    if digest(path) != info["sha256"]:
        raise ValueError(f"Invalid cached archive at {path}")
    files.append(path)
checks = "".join(f"{digest(p)}  {p.name}\n" for p in files)
(out / "SHA256SUMS").write_bytes(checks.encode())
print(checks)
