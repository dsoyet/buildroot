"""Check the final physical tree before adding any device secrets."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from process import FORBIDDEN, SOFTWARE

root = Path(sys.argv[1])
ux17 = sys.argv[2:] == ["--ux17"]
ux = ux17 or sys.argv[2:] == ["--ux"]
base = json.loads((root.parents[2] / "m8/images/audit.json").read_text())
if base["errors"] or base["sha256"] != "ca59074c040f5a20f2f670c0b924c0e314021991cb14a74ff87a6e9d7181734a":
    sys.exit("Unverified M8 baseline")
elf, firmware, privileged, units, errors = {}, {}, {}, [], []
search, references, digests = {}, {}, {}
extra = re.compile(r"^(lib)?(bluez|bluetooth|pulse(audio)?|wireplumber|networkmanager|gcc|bash|cargo|rustc|make|vulkan_virtio)([.-]|$)", re.I)
desktop = re.compile(r"^(lib)?(va-x11|va-wayland|gst\w*|upower|tlp|power-profiles-daemon)([.-]|$)", re.I)


def forbidden(name):
    return FORBIDDEN.match(name) or SOFTWARE.match(name) or extra.match(name) or (ux and desktop.match(name))


for path in root.rglob("*"):
    name = "/" + str(path.relative_to(root))
    if (path.name != "bluetooth.target" and forbidden(path.name)) or name.startswith(("/home/desktop/", "/usr/include/")) or path.suffix == ".a":
        errors.append(name)
    if path.is_symlink():
        if ".wants/" in name or ".requires/" in name:
            units.append(name)
        continue
    if not path.is_file():
        continue
    st = path.stat()
    if st.st_mode & 0o6000 or "security.capability" in os.listxattr(path):
        privileged[name] = [oct(st.st_mode & 0o7777), st.st_uid, st.st_gid]
    if "security.capability" in os.listxattr(path):
        errors.append(name)
    data = path.read_bytes()
    if name in base["pinned_binaries"] or name in {"/usr/bin/audio", "/usr/bin/brightness", "/usr/bin/zed",
                                                  "/usr/bin/power", "/usr/bin/terminal", "/usr/bin/files",
                                                  "/usr/bin/player", "/usr/bin/panel", "/usr/bin/power-idle",
                                                  "/usr/bin/panel-control", "/usr/bin/os"}:
        digests[name] = hashlib.sha256(data).hexdigest()
    if path.name in {"wpa_supplicant.conf", "operator.pub", "authorized_keys", "auth.json"} or re.search(rb"-----BEGIN (?:OPENSSH |RSA |EC |ENCRYPTED )?PRIVATE KEY-----\r?\n[A-Za-z0-9+/]{32}", data):
        errors.append(name)
    if name.startswith("/usr/lib/firmware/"):
        firmware[name] = hashlib.sha256(data).hexdigest()
    if not data.startswith(b"\x7fELF") or path.suffix == ".ko":
        continue
    meta = subprocess.check_output(["/usr/bin/readelf", "-Wld", path], text=True)
    needed = re.findall(r"\(NEEDED\).*?\[(.*?)\]", meta)
    interp = re.findall(r"Requesting program interpreter: (.*?)\]", meta)
    elf[name] = needed + interp
    search[name] = [p.replace("$ORIGIN", str(Path(name).parent)) for item in
                    re.findall(r"\((?:RUNPATH|RPATH)\).*?\[(.*?)\]", meta) for p in item.split(":")]
    for lib in set(re.findall(rb"lib[\w+.-]{1,96}\.so(?:\.[0-9]+)*\x00", data)):
        if SOFTWARE.match(lib[:-1].decode()):
            references.setdefault(name, []).append(lib[:-1].decode())
        elif forbidden(lib[:-1].decode()):
            errors.append(f"{name}: {lib!r}")


def resolve(path):
    if not path.is_absolute():
        return None
    path = Path(os.path.normpath(path))
    for _ in range(32):
        for parent in reversed([path, *path.parents]):
            link = root / parent.relative_to("/")
            if link.is_symlink():
                path = Path(os.path.normpath(parent.parent / link.readlink() / path.relative_to(parent)))
                break
        else:
            return str(path)
    raise ValueError(path)


checked = set()


def check_tree(name, loaded):
    checked.add(name)
    children = []
    for dep in elf[name]:
        if dep in loaded:
            continue
        for directory in (*search[name], "/lib", "/lib64", "/usr/lib", "/usr/lib64"):
            child = resolve(Path(directory) / dep)
            if child in elf and not forbidden(Path(dep).name):
                loaded.add(dep)
                children.append(child)
                break
        else:
            errors.append(f"{name}: {dep}")
    for child in children:
        check_tree(child, loaded)


for name, deps in elf.items():
    if any(dep.startswith("/") for dep in deps):
        check_tree(name, set())
for name in elf.keys() - checked:
    check_tree(name, set())
icds = list((root / "usr/share/vulkan/icd.d").glob("*.json"))
if len(icds) != 1 or Path(json.loads(icds[0].read_text())["ICD"]["library_path"]).name != "libvulkan_intel.so":
    errors.append("Expected only Intel ANV")
if privileged != base["privileged"] or len(firmware) != 17:
    errors.append(f"Privilege or firmware mismatch {privileged}, {len(firmware)}")
for name, digest in base["pinned_binaries"].items():
    if name != "/usr/lib/chromium/chrome" and digests.get(name) != digest:
        errors.append(f"M8 payload mismatch: {name}")
if "libasound.so.2" not in elf["/usr/lib/chromium/chrome"]:
    errors.append("Missing Chromium ALSA support")
for name in ("usr/lib/libvulkan_intel.so", "usr/bin/sshd", "usr/bin/wpa_supplicant", "usr/bin/zed", "usr/bin/audio"):
    if "/" + name not in elf:
        errors.append(name)
target = {**base["target"], "libnl": "3.12.0", "wpa_supplicant": "2.12"}
if ux:
    import tomllib
    target.update({"libva": "2.24.1", "intel-gmmlib": "22.10.2", "intel-media-driver": "26.4.3",
                   "power": "M12", "terminal": "M13"})
    packages = tomllib.loads((root.parents[2] / "m13/src/Cargo.lock").read_text())["package"]
    target.update({pkg["name"]: pkg["version"] for pkg in packages
                   if pkg["name"] in ("wgpu", "winit", "ab_glyph", "alacritty_terminal", "smithay-clipboard")})
    for name in ("power", "terminal", "files", "iHD_drv_video.so", "libva.so.2", "libva-drm.so.2", "libigdgmm.so.12"):
        if not any(Path(p).name == name or Path(p).name.startswith(name + ".") for p in elf):
            errors.append(name)
    busybox = (root / "usr/bin/busybox").stat()
    if busybox.st_uid or busybox.st_gid or busybox.st_mode & 0o7777 != 0o755:
        errors.append("BusyBox permissions")
if ux17:
    target.update({"player": "M14", "ffmpeg": "9.0.3", "panel": "M15", "power": "M16", "os": "M17"})
    for program in ("player", "panel", "panel-control", "power", "power-idle", "os"):
        if "/usr/bin/" + program not in elf:
            errors.append(program)
    for dep in ("libva.so.2", "libva-drm.so.2", "libasound.so.2"):
        if dep not in elf.get("/usr/bin/player", []):
            errors.append("player: " + dep)
if errors:
    sys.exit(str(errors[:20]))
print(json.dumps(dict(base=base["sha256"], target=target,
                      firmware=firmware, elf=elf, software_references=references, sha256=digests,
                      privileged=privileged, enabled=sorted(units)), indent=2))
