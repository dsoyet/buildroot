"""Apply only the physical profile additions. Record preimages for checked online updates."""
import hashlib
import json
from pathlib import Path
import shutil
import sys

tree = Path(sys.argv[1])
base = tree.parents[2]
changes = {}


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def stage(name, source):
    dest = tree / name
    if (name in changes or name.parts[0] not in ("usr", "etc") or
            dest.resolve() != dest or dest.is_symlink() or source.stat(follow_symlinks=False).st_mode & 0o6000):
        raise ValueError(name)
    record = {}
    if dest.exists():
        if str(name) not in ("usr/bin/files", "usr/bin/brightness", "usr/bin/chromium", "etc/niri.kdl") and not str(name).startswith("usr/lib/chromium/"):
            raise ValueError(f"Unexpected replacement {name}")
        record["before"] = digest(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if source.is_symlink():
        record["link"] = str(source.readlink())
        dest.symlink_to(record["link"])
    elif source.is_file():
        record["mode"] = source.stat().st_mode & 0o777
        shutil.copy(source, dest)
        record["sha256"] = digest(dest)
    else:
        raise ValueError(name)
    changes[name] = record


for stage_name in ("m11", "m12", "m13"):
    overlay = base / stage_name / "root"
    for file in sorted(overlay.rglob("*")):
        if file.is_symlink() or not file.is_dir():
            stage(file.relative_to(overlay), file)

niri = Path("etc/niri.kdl")
config = (tree / niri).read_text()
if config.count("binds {") != 1 or "Mod+Return" in config:
    raise ValueError("Check M10 Niri bindings")
patched = tree.parent / "niri.kdl"
patched.write_text(config.replace("binds {", '''spawn-at-startup "/usr/bin/power" "brightness" "restore"
binds {
    Mod+Return { spawn "/usr/bin/terminal"; }'''))
stage(niri, patched)
for required in ("usr/bin/terminal", "usr/bin/power", "usr/bin/files", "usr/lib/chromium/chrome"):
    if Path(required) not in changes:
        raise ValueError(required)
print(json.dumps({str(k): v for k, v in changes.items()}, indent=2))
