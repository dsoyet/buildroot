"""Inspect the exported ext2 contents without executing target binaries."""
import hashlib
import json
import os
import sys
import re
import subprocess
import tempfile
from pathlib import Path

editor = sys.argv[1:] == ["m3"]
desktop = editor or sys.argv[1:] == ["m22"]
m2 = desktop or sys.argv[1:] == ["m2"]
out = Path("m22" if desktop else "m2" if m2 else "m1").resolve()
images = (Path("m3").resolve() if editor else out) / "images"
image = images / "rootfs.ext2"
packages = json.loads((images / "packages.json").read_text())
target = {k: v.get("version") for k, v in packages.items() if v["type"] == "target"}
bad = re.compile(
    r"^(?:lib)?(?:x11|xorg|xwayland|xlib|xcb|xext|xrender|xrandr|xfixes|xft|xi|xkbcommon-x11|"
    r"glib2?|gobject|gmodule|gthread|gio|gtk\d*|qt\d*\w*|cairo|pango\w*|gnome|kde|"
    r"bluez\d*|pipewire|wireplumber|pulse(?:audio)?|alsa-utils|asound|mesa|wayland|"
    r"bluetooth|pulseaudio|networkmanager|bash|gcc(?!_s)|g\+\+|as|ld(?!-linux)|make|rustc|cargo|bun|uv)(?:$|[._-])", re.I)
if m2:
    bad = re.compile(bad.pattern.replace("mesa|", "llvmpipe|lavapipe|softpipe|swrast|"), re.I)
if desktop:
    bad = re.compile(bad.pattern.replace("|wayland|", "|xdg-desktop-portal|x11rb|x11rb-protocol|"), re.I)
errors = []
elf = {}
scripts = {}
links = {}
files = []
units = []
modules = set()
nu = next((out / "build").glob("nu-min-*"))
env = dict(os.environ, CARGO_HOME=str(Path("dl/br-cargo-home").resolve()),
           PATH=f"{out}/host/bin:" + os.environ["PATH"])
tree = subprocess.check_output(
    ["cargo", "tree", "--offline", "--locked", "--no-default-features", "--target",
     "x86_64-unknown-linux-gnu", "-e", "normal", "--prefix", "none", "--format", "{p}"],
    cwd=nu, env=env, text=True)
if desktop:
    tree += subprocess.check_output(
        ["cargo", "tree", "--offline", "--locked", "--no-default-features", "--target",
         "x86_64-unknown-linux-gnu", "-e", "normal", "--prefix", "none", "--format", "{p}"],
        cwd="niri-src", env=env, text=True)
    target["niri"] = "26.04"
    if editor:
        target["zed"] = "1.33.0"
        ztree = Path("m3/target.tree").read_text()
        if hashlib.sha256(ztree.encode()).hexdigest() + "  m3/target.tree" not in (images / "build.txt").read_text():
            errors.append("Zed dependency tree mismatch")
        tree += ztree
        if not re.search(r"^gpui_linux .*\bwayland\b", ztree, re.M) or not re.search(r"^wgpu-hal .*\bvulkan\b", ztree, re.M):
            errors.append("Missing Wayland or Vulkan backend")
    forbidden = {"x11", "x11-dl", "x11rb", "xwayland", "pipewire", "glib", "pango", "cairo-rs"}
    errors.extend(sorted(forbidden.intersection(line.split()[0] for line in tree.splitlines())))
crates = sorted(set(line.split()[0] for line in tree.splitlines()))
features = {}
for pkg, keys in {"dbus": ["x11_autolaunch"], "systemd": ["glib", "xdg-autostart", "networkd", "resolve"]}.items():
    options = next((out / "build").glob(f"{pkg}-*/buildroot-build/meson-info/intro-buildoptions.json"))
    features[pkg] = {x["name"]: x["value"] for x in json.loads(options.read_text()) if x["name"] in keys}
if features["dbus"]["x11_autolaunch"] != "disabled" or features["systemd"]["glib"] != "disabled":
    errors.append("Forbidden Meson feature")
if features["systemd"]["xdg-autostart"]:
    errors.append("Unexpected desktop autostart")
kernel = (out / "build/linux-6.18.7/.config").read_text()
errors.extend(re.findall(r"^CONFIG_(?:SOUND|BT|WLAN)=[ym]", kernel, re.M))
if m2:
    errors.extend(re.findall(r"^CONFIG_DRM_(?:QXL|BOCHS)=[ym]", kernel, re.M))
    if not {"CONFIG_DRM_VIRTIO_GPU=y", "CONFIG_DRM_VIRTIO_GPU_KMS=y"} <= set(kernel.splitlines()):
        errors.append("VirtIO GPU missing")
    info = next((out / "build").glob("mesa3d-*/buildroot-build/meson-info"))
    opts = {x["name"]: x["value"] for x in json.loads((info / "intro-buildoptions.json").read_text())}
    required = {"gallium-drivers": ["virgl"], "vulkan-drivers": ["virtio"],
                "platforms": ["wayland"] if desktop else [], "glx": "disabled", "gles1": "disabled",
                "egl": "enabled", "gbm": "enabled", "gles2": "enabled"}
    features["mesa"] = {k: opts[k] for k in required}
    if features["mesa"] != required:
        errors.append("Unexpected Mesa features")
    deps = json.loads((info / "intro-dependencies.json").read_text())
    features["mesa-deps"] = sorted({d["name"] for d in deps})
    errors.extend(d for d in features["mesa-deps"] if bad.match(d))
elif re.search(r"^CONFIG_DRM=[ym]", kernel, re.M):
    errors.append("Unexpected DRM")
if "host-qemu" in packages:
    errors.append("Unexpected host QEMU build")
for name in target:
    if bad.match(name):
        errors.append(name)
for name in crates:
    if bad.match(name) and name not in {"rustc-hash", "rustc-demangle"}:
        errors.append(name)

with tempfile.TemporaryDirectory(dir=out) as d:
    root = Path(d)
    dump = subprocess.run([out / "host/bin/fakeroot", out / "host/sbin/debugfs",
                           "-R", f"rdump / {root}", image], check=True, env=env,
                          stderr=subprocess.PIPE, text=True)
    errors.extend(line for line in dump.stderr.splitlines() if not line.startswith("debugfs "))
    for path in root.rglob("*"):
        name = "/" + str(path.relative_to(root))
        files.append(name)
        # Passive upstream synchronization points have no implementation.
        if path.name == "bluetooth.target" and not path.is_symlink() and not re.search(
            r"^(?!Description=|Documentation=|StopWhenUnneeded=)[A-Za-z]+=|^\[Service\]",
            path.read_text(), re.M
        ):
            continue
        if bad.match(path.name) or name.startswith("/usr/include/") or name.endswith(".a"):
            errors.append(name)
        if path.is_symlink():
            links[name] = os.readlink(path)
            if ".wants/" in name or ".requires/" in name:
                units.append(name)
            continue
        if not path.is_file():
            continue
        data = path.read_bytes()
        if editor and name == "/usr/bin/zed":
            if hashlib.sha256(data).hexdigest() + "  m3/zed.bin" not in (images / "build.txt").read_text():
                errors.append("Zed binary mismatch")
            for lib in set(re.findall(rb"lib[A-Za-z0-9_+-]+\.so", data)):
                if bad.match(lib.decode()):
                    errors.append(lib.decode())
        if path.suffix == ".service" and b"/bin/sh" in data:
            scripts[name] = "systemd shell command"
        if data.startswith(b"#!"):
            scripts[name] = data.splitlines()[0].decode()
        if not data.startswith(b"\x7fELF"):
            continue
        meta = subprocess.check_output(["readelf", "-Wld", path], text=True)
        def fields(tag):
            return re.findall(r"\(" + tag + r"\).*?\[(.*?)\]", meta)
        interp = re.findall(r"Requesting program interpreter: (.*?)\]", meta)
        elf[name] = dict(needed=fields("NEEDED"), soname=fields("SONAME"),
                         interpreter=interp, runpath=fields("RUNPATH") + fields("RPATH"))
        for lib in re.findall(rb"(?<![\w-])lib[\w+.-]+\.so(?:\.[0-9]+)*\x00", data):
            modules.add(lib[:-1].decode())

def resolve(name):
    for _ in range(32):
        parts = Path(name).parts
        for i in range(2, len(parts) + 1):
            prefix = str(Path(*parts[:i]))
            if prefix in links:
                name = os.path.normpath(os.path.join(os.path.dirname(prefix), links[prefix], *parts[i:]))
                break
        else:
            return name
    raise ValueError(name)

checked = set()
def check_tree(name, loaded):
    obj = elf[name]
    checked.add(name)
    paths = ["/lib", "/lib64", "/usr/lib", "/usr/lib64"]
    for item in obj["runpath"]:
        paths.extend(item.replace("$ORIGIN", os.path.dirname(name)).split(":"))
    children = []
    for dep in obj["needed"] + obj["interpreter"]:
        if dep in loaded:
            continue
        for p in paths:
            child = resolve(os.path.join(p, dep))
            if child in elf:
                loaded.add(dep)
                children.append(child)
                break
        else:
            errors.append(f"{name} missing {dep}")
    modules.update(obj["needed"] + obj["soname"])
    for child in children:
        check_tree(child, loaded)

for name, obj in elf.items():
    if obj["interpreter"]:
        check_tree(name, set())
for name in elf.keys() - checked:
    check_tree(name, set())
errors.extend(m for m in modules if bad.match(m))
for name, line in scripts.items():
    if not line.startswith("#!"):
        if resolve("/bin/sh") not in elf:
            errors.append(f"{name} missing /bin/sh")
        continue
    if resolve(line[2:].strip().split()[0]) not in elf:
        errors.append(f"{name} missing interpreter {line}")
if desktop:
    for package, keys in {"systemd": ["logind", "pam"], "libxkbcommon": ["enable-x11"],
                          "seatd": ["libseat-seatd", "libseat-builtin", "libseat-logind"]}.items():
        options = next((out / "build").glob(f"{package}-*/buildroot-build/meson-info/intro-buildoptions.json"))
        features.setdefault(package, {}).update({x["name"]: x["value"] for x in json.loads(
            options.read_text()) if x["name"] in keys})
    if (features["libxkbcommon"]["enable-x11"] or not features["systemd"]["logind"]
            or features["seatd"] != {"libseat-logind": "systemd", "libseat-builtin": "disabled",
                                   "libseat-seatd": "disabled"}):
        errors.append("Unexpected input backend")
    for binary in ["/usr/bin/niri", "/usr/lib/systemd/systemd-logind"]:
        if binary not in elf:
            errors.append(binary)
    cache = next((out / "build").glob("vulkan-loader-*/**/CMakeCache.txt")).read_text()
    features["loader"] = dict(re.findall(r"BUILD_WSI_(WAYLAND|XLIB|XCB)_SUPPORT:BOOL=(ON|OFF)", cache))
    if features["loader"] != {"WAYLAND": "ON", "XLIB": "OFF", "XCB": "OFF"}:
        errors.append("Unexpected WSI backends")
if editor and "/usr/bin/zed" not in elf:
    errors.append("Missing Zed executable")
if "/usr/bin/nu" not in elf or "/usr/bin/hello" not in elf:
    errors.append("Missing target executables")
if m2:
    errors.extend(f for f in files if Path(f).name in {"kmscube", "vulkaninfo", "draw", "window", "texturator", "wayland-scanner"})
report = dict(sha256=hashlib.file_digest(image.open("rb"), "sha256").hexdigest(),
              kernel_sha256=hashlib.file_digest((images / "bzImage").open("rb"), "sha256").hexdigest(),
              rust_dependencies=tree.splitlines(),
              target=target, features=features, crates=crates, files=sorted(files), links=links, elf=elf,
              module_candidates=sorted(modules), scripts=scripts, enabled=units, errors=errors)
(images / "audit.json").write_text(json.dumps(report, indent=2, sort_keys=True))
print(target, len(elf), "ELF files,", len(crates), "Rust packages", errors)
if errors:
    raise SystemExit(1)
