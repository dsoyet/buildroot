"""Add reviewed regular files to a copy of the pinned M5.2 disk."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

base = Path("m52/images")
stage = sys.argv[1]
levels = ["m6", "m7", "m8"]
components = levels[:levels.index(stage) + 1]
out = Path(stage, "images")
src = Path("desktop/src")
image = out / "rootfs.ext2"
debugfs = Path("m51/host/sbin/debugfs")
baseline = json.loads((base / "audit.json").read_text())
known = set(baseline["files"])


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


if digest(base / image.name) != "85354b924ba47a4ca7a2afc8360dbfd3f858945d1bbfb8094d2f9069cbf10f8c":
    sys.exit("Unexpected M5.2 base disk")
out.mkdir(exist_ok=True)
(out / "audit.json").unlink(missing_ok=True)
for name in ("rootfs.ext2", "tools.ext2", "empty-home.ext4", "build.txt", "packages.json", "bzImage"):
    source = Path("m8/bzImage") if stage == "m8" and name == "bzImage" else base / name
    subprocess.run(["cp", "--sparse=always", source, out / name], check=True)

manifest = {}
commands = []


def install(path, name, owner="session", executable=False):
    if not re.fullmatch(r"/(?:usr|etc)/[A-Za-z0-9._/@+-]+", name) or ".." in Path(name).parts:
        raise ValueError(name)
    if name in manifest or path.is_symlink() or not path.is_file():
        raise ValueError(path)
    for parent in reversed(Path(name).parents):
        directory = str(parent)
        if directory in baseline["links"]:
            raise ValueError(directory)
        if directory != "/" and directory not in known:
            commands.append(f"mkdir {directory}")
            known.add(directory)
            for key in ("uid", "gid"):
                commands.append(f"set_inode_field {directory} {key} 0")
    mode = 0o755 if executable else 0o644
    if name in known:
        commands.append(f"rm {name}")
    commands.append(f"write {path} {name}")
    for key, value in (("uid", 0), ("gid", 0), ("mode", f"0100{mode:o}")):
        commands.append(f"set_inode_field {name} {key} {value}")
    manifest[name] = dict(owner=owner, mode=mode, sha256=digest(path), bytes=path.stat().st_size)


for level in components:
    root = Path(level, "root")
    for path in sorted(root.rglob("*")):
        if not path.is_dir():
            install(path, "/" + str(path.relative_to(root)), level, bool(path.stat().st_mode & 0o111))

config = Path(stage, "niri.kdl")
text = subprocess.check_output([debugfs, "-R", "cat /etc/niri.kdl", image], text=True)
text = text.replace("spawn-at-startup", 'spawn-at-startup "/usr/bin/pinyin"\nspawn-at-startup', 1)
if "m7" in components:
    text = text.replace("binds {", '''spawn-at-startup "/usr/bin/files" "--portal"
binds {
    Alt+E { spawn "/usr/bin/files"; }''')
    install(src / "desktop-bus.service", "/usr/lib/systemd/system/desktop-bus.service")
    unit = "/usr/lib/systemd/system/niri.service"
    service = Path(stage, "niri.service")
    original = subprocess.check_output([debugfs, "-R", "cat " + unit, image], text=True)
    service.write_text(original.replace("[Unit]", "[Unit]\nRequires=desktop-bus.service\nAfter=desktop-bus.service")
                       .replace("[Service]", "[Service]\nEnvironment=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/desktop-bus/bus"))
    install(service, unit)
config.write_text(text)
install(config, "/etc/niri.kdl")
if stage == "m8":
    install(src / "chromium", "/usr/bin/chromium", executable=True)
    install(Path("desktop/chromium/out/m51/chrome"), "/usr/lib/chromium/chrome", "chromium", True)
    packages = json.loads((out / "packages.json").read_text())
    packages["alsa-lib"] = {"type": "target", "version": "1.2.16.1"}
    (out / "packages.json").write_text(json.dumps(packages, indent=2))
(out / "overlay.json").write_text(json.dumps(manifest, indent=2))
subprocess.run([debugfs, "-w", "-f", "-", image], input="\n".join(commands)+"\n",
               stdout=subprocess.DEVNULL, text=True, check=True)
subprocess.run(["m51/host/sbin/e2fsck", "-fn", image], check=True)
with (out / "build.txt").open("a") as log:
    print(stage, "over M5.2", baseline["sha256"], file=log)
    for level in components:
        if level != "m8":
            print(digest(Path(level, "target.tree")), " " + level + "/target.tree", file=log)
    print("Kernel bytes", (out / "bzImage").stat().st_size, file=log)
    subprocess.run(["m51/host/sbin/dumpe2fs", "-h", image], stdout=log, check=True)
