"""Inspect the exported ext2 contents without executing target binaries."""
import hashlib
import json
import os
import sys
import re
import subprocess
import tempfile
from pathlib import Path

stages = ("m6", "m7", "m8")
if len(sys.argv) != 2 or sys.argv[1] not in {"m0", "m1", "m2", "m22", "m3", "m4", "m51", "m52", *stages}:
    sys.exit("Unsupported image stage. Refusing to audit a different image.")

stage = sys.argv[1]
audio = stage == "m8"
m52 = stage in stages or stage == "m52"
m51 = m52 or sys.argv[1] == "m51"
m4 = m51 or sys.argv[1] == "m4"
editor = m4 or sys.argv[1:] == ["m3"]
desktop = editor or sys.argv[1:] == ["m22"]
m2 = desktop or sys.argv[1:] == ["m2"]
m0 = sys.argv[1:] == ["m0"]
out = Path("output" if m0 else "m51" if m51 else sys.argv[1] if m4 else "m22" if desktop else "m2" if m2 else "m1").resolve()
images = (Path(stage).resolve() if m52 else Path("m3").resolve() if editor and not m4 else out) / "images"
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
pinned = {
    "/usr/bin/codex-acp": "23a9f2af247fc61aa9a895d5ee91a62a35d05a883bddc2c85d1dc6b2be697087",
    "/usr/bin/codex-resources/bwrap": "5a5104807cfbe9b509d0b9fa1c46054ff48dbed5393f30d261b34263ebf0e3fe",
}
if m4:
    import tomllib
    lock = Path("m4/acp.lock").read_bytes()
    if hashlib.sha256(lock).hexdigest() != "997dea035caa1622fbe905434945039af640738c1216b4d6714f481fefa19061":
        errors.append("ACP source lock mismatch")
    acp_packages = tomllib.loads(lock.decode())["package"]
    for executable in ("busybox", "nu", "zed", "codex-acp", "codex-resources/bwrap"):
        stat = subprocess.check_output([out / "host/sbin/debugfs", "-R",
                                        f"stat /usr/bin/{executable}", image], text=True)
        if not re.search(r"Mode:\s+0755\b", stat) or not re.search(r"User:\s+0\s+Group:\s+0\b", stat):
            errors.append(f"Unexpected executable mode or owner: {executable}")
    target["codex-acp"] = "0.16.0"
    target["codex-core"] = "0.137.0"
    target["bwrap"] = "bundled with codex-acp 0.16.0"
    bad = re.compile(bad.pattern.replace("bluez", "webrtc|libwebrtc|cpal|alsa|node(?!_runtime$)|npm|sshd|bluez"), re.I)

if m51:
    from external.m51.process import FORBIDDEN, SOFTWARE

    target["chromium"] = "159.0.8154.112"
    meta = Path("desktop") if audio else out
    src = meta / ("chromium" if audio else "chromium-" + target["chromium"])
    chromium = src / "out/m51"
    prefix = "/usr/lib/chromium/"
    binaries = ("chrome", "chrome_crashpad_handler", "libEGL.so", "libGLESv2.so")
    gn_args = (meta / "effective-args.txt").read_text().splitlines()
    graph = (meta / "deps.txt").read_text().splitlines()
    libraries = (meta / "libs.txt").read_text().splitlines()
    runtime = (meta / "runtime.txt").read_text().splitlines()
    expected = Path("external/m51/args.gn").read_text()
    if audio:
        expected = expected.replace("use_alsa = false", "use_alsa = true")
        bad = re.compile(bad.pattern.replace("|asound|", "|").replace("|alsa|", "|"), re.I)
    if (chromium / "args.gn").read_text() != expected:
        errors.append("GN input differs from the project configuration")
    flags = {s.split("#", 1)[0].strip() for s in expected.splitlines()} - {""}
    flags.update({"angle_use_x11 = false", "rtc_use_x11 = false", "rtc_use_x11_extensions = false",
                  "ozone_platform_headless = false", "use_dawn = true", "enable_vulkan = true",
                  "angle_enable_vulkan = true", "dawn_enable_vulkan = true"})
    errors.extend(f"Chromium argument mismatch: {line}" for line in sorted(flags - set(gn_args)))
    for required in ("//ui/ozone/platform/wayland:wayland", "//sandbox/linux:seccomp_bpf",
                     "//third_party/dawn/src/dawn/native:native"):
        if required not in graph:
            errors.append(f"Missing Chromium target: {required}")

    # Check the generated code as well as declared arguments. USE_QT and
    # USE_ATK are derived features, not independently settable GN arguments.
    platforms = (chromium / "gen/ui/ozone/platform_list.txt").read_text().split()
    if platforms != ["wayland"]:
        errors.append(f"Unexpected Ozone platforms: {platforms}")
    headers = "".join((chromium / "gen/ui" / group / "buildflags.h").read_text() for group in ("base", "gl"))
    buildflags = dict(re.findall(r"BUILDFLAG_INTERNAL_(USE_ATK|USE_GTK|USE_QT|USE_DAWN|ENABLE_VULKAN)\(\) \((\d)\)", headers))
    if buildflags != {"USE_ATK": "0", "USE_GTK": "0", "USE_QT": "0", "USE_DAWN": "1", "ENABLE_VULKAN": "1"}:
        errors.append(f"Unexpected Chromium build flags: {buildflags}")
    defines = {}
    for rule, needed in {
        "angle/libANGLE": {"ANGLE_USE_WAYLAND", "ANGLE_ENABLE_VULKAN", "EGL_NO_X11"},
        "dawn/src/dawn/native/sources": {"DAWN_ENABLE_BACKEND_VULKAN"},
        "vulkan-loader/src/libvulkan": set(),
    }.items():
        text = (chromium / f"obj/third_party/{rule}.ninja").read_text()
        config = set(re.findall(r" -D(\w+)", text))
        unexpected = config & {"VK_USE_PLATFORM_XLIB_KHR", "VK_USE_PLATFORM_XCB_KHR", "ANGLE_USE_X11",
                               "DAWN_USE_X11", "DAWN_ENABLE_SWIFTSHADER"}
        needed.add("VK_USE_PLATFORM_WAYLAND_KHR")
        if unexpected or needed - config:
            errors.append(f"{rule}: unsupported {unexpected}, missing {needed - config}")
        defines[rule] = sorted((needed & config) | unexpected)

    # GN describes targets. Ninja identifies actual inputs, including static
    # objects and archives. Omit host-tool directories and unused source trees.
    excluded = re.compile(
        r"(?:/|:)(?:x11|xcb|xlib|glx|gtk|gdk|glib|gio|gobject|qt[56]?|atk|cairo|pangocairo|"
        r"pango|swiftshader|pipewire|X11Functions|message_pump_glib)(?:[/:.]|$)", re.I)
    for dep in graph:
        if excluded.search(dep):
            errors.append(f"Forbidden Chromium dependency: {dep}")
    inputs = subprocess.check_output([src / "third_party/ninja/ninja", "-C", chromium,
                                      "-t", "inputs", *binaries], text=True)
    objects = sorted({p for p in inputs.splitlines() if p.startswith("obj/") and p.endswith((".o", ".a", ".rlib"))})
    if not objects:
        errors.append("No Chromium link inputs found")
    errors.extend(f"Forbidden Chromium input: {p}" for p in objects if excluded.search(p))
    errors.extend(f"Forbidden GN library: {lib}" for lib in libraries if FORBIDDEN.match(Path(lib).name))
    icds = {}
    chromium_modes = {}
    # Ozone's Vulkan loader can contain the string "libvk_swiftshader.so"
    # even when the implementation is absent. Check build inputs, installed
    # files, linked dependencies and the sampled process maps separately.
    software_references = {}
    for resource in (*binaries, "icudtl.dat", "snapshot_blob.bin", "v8_context_snapshot.bin",
                     "resources.pak", "chrome_100_percent.pak", "chrome_200_percent.pak", "locales/en-US.pak"):
        with (chromium / resource).open("rb") as file:
            pinned[prefix + resource] = hashlib.file_digest(file, "sha256").hexdigest()

elf = {}
scripts = {}
links = {}
files = []
sizes = {}
units = []
modules = set()

env = dict(os.environ, CARGO_HOME=str(Path("dl/br-cargo-home").resolve()),
           PATH=f"{out}/host/bin:" + os.environ["PATH"])
tree = "" if m0 else subprocess.check_output(
    ["cargo", "tree", "--offline", "--locked", "--no-default-features", "--target",
     "x86_64-unknown-linux-gnu", "-e", "normal", "--prefix", "none", "--format", "{p}"],
    cwd=next((out / "build").glob("nu-min-*")), env=env, text=True)
if desktop:
    if m4:
        for package in acp_packages:
            if (bad.match(package["name"]) and package["name"] not in {"rustc-hash", "rustc-demangle", "rustc_version"}) or package["name"] in {"x11-dl", "rodio", "libpulse-binding"}:
                errors.append("ACP dependency: " + package["name"])
    tree += subprocess.check_output(
        ["cargo", "tree", "--offline", "--locked", "--no-default-features", "--target",
         "x86_64-unknown-linux-gnu", "-e", "normal", "--prefix", "none", "--format", "{p}"],
        cwd="niri-src", env=env, text=True)
    target["niri"] = "26.04"
    if editor:
        target["zed"] = "1.33.0"
        zed_out = "m4" if m4 else "m3"
        ztree = Path(zed_out, "target.tree").read_text()
        if hashlib.sha256(ztree.encode()).hexdigest() + f"  {zed_out}/target.tree" not in (images / "build.txt").read_text():
            errors.append("Zed dependency tree mismatch")
        tree += ztree
        if not re.search(r"^gpui_linux .*\bwayland\b", ztree, re.M) or not re.search(r"^wgpu-hal .*\bvulkan\b", ztree, re.M):
            errors.append("Missing Wayland or Vulkan backend")
    if stage in stages:
        for component in stages[:min(stages.index(stage)+1, 2)]:
            tree += Path(component, "target.tree").read_text()
    forbidden = {"x11", "x11-dl", "x11rb", "xwayland", "pipewire", "glib", "pango", "cairo-rs"}
    errors.extend(sorted(forbidden.intersection(line.split()[0] for line in tree.splitlines())))
crates = sorted(set(line.split()[0] for line in tree.splitlines()))
features = {}
if not m0:
    for pkg, keys in {"dbus": ["x11_autolaunch"], "systemd": ["glib", "xdg-autostart", "networkd", "resolve"]}.items():
        options = next((out / "build").glob(f"{pkg}-*/buildroot-build/meson-info/intro-buildoptions.json"))
        features[pkg] = {x["name"]: x["value"] for x in json.loads(options.read_text()) if x["name"] in keys}
    if features["dbus"]["x11_autolaunch"] != "disabled" or features["systemd"]["glib"] != "disabled":
        errors.append("Forbidden Meson feature")
    if features["systemd"]["xdg-autostart"]:
        errors.append("Unexpected desktop autostart")
    kernel = (Path("m8/kernel.config") if audio else out / "build/linux-6.18.7/.config").read_text()
    errors.extend(re.findall(r"^CONFIG_(?:BT|WLAN)=[ym]", kernel, re.M))
    if audio:
        if "CONFIG_SND_HDA_INTEL=y" not in kernel.splitlines():
            errors.append("Missing HDA")
    elif re.search(r"^CONFIG_SOUND=[ym]", kernel, re.M):
        errors.append("Unexpected audio")
    if m51:
        required = ("USER_NS", "PID_NS", "NET_NS", "SECCOMP", "SECCOMP_FILTER", "SHMEM",
                    "PROC_PAGE_MONITOR", "VIRTIO_CONSOLE")
        features["kernel"] = {k: f"CONFIG_{k}=y" in kernel.splitlines() for k in required}
        errors.extend(f"Missing kernel CONFIG_{k}" for k, ok in features["kernel"].items() if not ok)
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
elif not m0 and re.search(r"^CONFIG_DRM=[ym]", kernel, re.M):
    errors.append("Unexpected DRM")
if "host-qemu" in packages:
    errors.append("Unexpected host QEMU build")
for name in target:
    # Internal cross compiler supplies target runtime libraries on M0.
    if bad.match(name) and not (m0 and name == "gcc-final"):
        errors.append(name)
    if m51 and (FORBIDDEN.match(name) or SOFTWARE.match(name)):
        errors.append(f"Forbidden target package: {name}")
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
        if m51 and (FORBIDDEN.match(path.name) or SOFTWARE.match(path.name)):
            errors.append(f"Forbidden image file: {name}")
        if path.is_symlink():
            links[name] = os.readlink(path)
            if ".wants/" in name or ".requires/" in name:
                units.append(name)
            continue
        if not path.is_file():
            continue
        data = path.read_bytes()
        if m4:
            sizes[name] = len(data)
        if m51 and name.startswith("/usr/share/vulkan/icd.d/") and name.endswith(".json"):
            icds[name] = json.loads(data)["ICD"]
        if m4:
            if name in pinned:
                if hashlib.sha256(data).hexdigest() != pinned[name]:
                    errors.append(f"Unrecognized binary {name}")
                if m51 and name.startswith(prefix):
                    if path.name in binaries:
                        for raw in set(re.findall(rb"lib[A-Za-z0-9_+.-]+\.so", data)):
                            lib = raw.decode()
                            if bad.match(lib) or FORBIDDEN.match(lib):
                                errors.append(f"{name}: review {lib}")
                            if SOFTWARE.match(lib):
                                software_references.setdefault(name, []).append(lib)
                elif re.search(rb"/(?:x11rb|x11-dl|xcb|gtk|glib|alsa|cpal|webrtc)-[0-9]|lib(?:X11|xcb|glib-2|asound|pulse)\.so", data):
                    errors.append(f"Forbidden dependency marker in {name}")
            if (name.startswith("/home/desktop/") or path.name in {"auth.json", ".gitconfig", ".git-credentials", "id_rsa", "id_ed25519"}
                    or re.search(rb"-----BEGIN (?:OPENSSH |RSA |EC |ENCRYPTED )?PRIVATE KEY-----\r?\n[A-Za-z0-9+/]{32}", data)
                    or re.search(rb"(?:gh[pousr]_[A-Za-z0-9]{36}|sk-proj-[\w-]{60,})", data)):
                errors.append(f"Possible user data in {name}")
        if editor and name == "/usr/bin/zed":
            if hashlib.sha256(data).hexdigest() + f"  {zed_out}/zed.bin" not in (images / "build.txt").read_text():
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
        if m51:
            elf[name]["bytes"] = len(data)
        if m51 and name.startswith(prefix):
            symbols = subprocess.check_output(["readelf", "-W", "--dyn-syms", path], text=True)
            unexpected = re.findall(
                r"\bUND\s+((?:X(?:OpenDisplay|CloseDisplay|CreateWindow|GetWindow|QueryExtension|InternAtom)|"
                r"xcb_|gtk_|gdk_|cairo_|pango_|g_(?:object|main|type|signal|file|bus|dbus|variant)_)[\w@.]*)",
                symbols)
            errors.extend(f"{name} imports {s}" for s in unexpected)
        for lib in re.findall(rb"(?<![\w-])lib[\w+.-]+\.so(?:\.[0-9]+)*\x00", data):
            modules.add(lib[:-1].decode())

    if audio:
        # The Chromium sysroot has a full ALSA. A matching target SONAME
        # alone does not establish that the stripped plugin set is usable.
        def alsa_symbols(name, option):
            lines = subprocess.check_output(["nm", "-D", option, root / name], text=True)
            return {line.split()[-1].replace("@@", "@") for line in lines.splitlines()
                    if " snd_" in line}

        available = alsa_symbols("usr/lib/libasound.so.2", "--defined-only")
        for client in ("usr/lib/chromium/chrome", "usr/bin/audio"):
            missing = alsa_symbols(client, "--undefined-only") - available
            errors.extend(f"{client} missing {symbol}" for symbol in sorted(missing))

    # rdump can lose mode bits and xattrs. Inspect the on-disk inodes directly.
    additions = json.loads((images / "overlay.json").read_text()) if stage in stages else {}
    regular = sorted(name for name in files if name not in links and (root / name[1:]).is_file())
    errors.extend(f"Missing overlay file: {name}" for name in additions.keys() - set(regular))
    stats = subprocess.run([out / "host/sbin/debugfs", "-f", "-", image],
                           input="".join(f'stat "{name}"\n' for name in regular),
                           text=True, capture_output=True, check=True)
    records = stats.stdout.split("debugfs: stat ")[1:]
    if len(records) != len(regular):
        raise SystemExit(f"Incomplete inode audit: {stats.stderr[:300]} {stats.stdout[:120]}")
    privileged = {}
    for name, record in zip(regular, records):
        mode = int(re.search(r"Mode:\s+([0-7]+)", record)[1], 8)
        uid, gid = map(int, re.search(r"User:\s+(\d+)\s+Group:\s+(\d+)", record).groups())
        if stage in stages and name in additions:
            if uid or gid or mode != additions[name]["mode"]:
                errors.append(f"Overlay permission mismatch: {name}")
            if hashlib.file_digest((root / name[1:]).open("rb"), "sha256").hexdigest() != additions[name]["sha256"]:
                errors.append(f"Overlay mismatch: {name}")
        if m51 and name.startswith(prefix):
            chromium_modes[name] = [oct(mode), uid, gid]
            executable = Path(name).name in {"chrome", "chrome_crashpad_handler"}
            if uid or gid or mode != (0o755 if executable else 0o644):
                errors.append(f"Unexpected permissions for {name}: {chromium_modes[name]}")
        if mode & 0o6000 or "security.capability" in record:
            privileged[name] = [oct(mode), uid, gid]
            if (name != "/usr/libexec/dbus-daemon-launch-helper" or mode != 0o4750
                    or uid or not re.search(fr"^dbus:[^:]*:{gid}:", (root / "etc/group").read_text(), re.M)
                    or "security.capability" in record):
                errors.append(f"Unexpected privilege: {name}")
        if name.endswith("/busybox") and (mode != 0o755 or uid or gid):
            errors.append(f"Unsafe BusyBox: {name}")
    if not {"/bin/busybox", "/usr/bin/busybox"}.intersection(regular):
        errors.append("Missing BusyBox")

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
    # The target session has no LD_LIBRARY_PATH. Prefer a component's own
    # $ORIGIN (e.g. ANGLE) over a system library with the same basename.
    paths = []
    for item in obj["runpath"]:
        origin = os.path.dirname(name)
        paths.extend(item.replace("$ORIGIN", origin).replace("${ORIGIN}", origin).split(":"))
    paths.extend(["/lib", "/lib64", "/usr/lib", "/usr/lib64"])
    children = []
    for dep in obj["needed"] + obj["interpreter"]:
        if dep in loaded:
            continue
        for p in paths:
            child = resolve(os.path.normpath(os.path.join(p, dep)))
            if child in elf:
                if m51:
                    obj.setdefault("resolved", {})[dep] = child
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
if m51:
    errors.extend(f"Forbidden module: {m}" for m in modules if FORBIDDEN.match(m))
    if audio:
        if "libasound.so.2" not in elf[prefix + "chrome"]["needed"]:
            errors.append("Missing Chromium ALSA backend")
    elif resolve("/usr/bin/chromium") != prefix + "chrome":
        errors.append("Invalid Chromium entry point")
    if len(icds) != 1 or not all(Path(icd["library_path"]).name == "libvulkan_virtio.so" for icd in icds.values()):
        errors.append(f"Unexpected Vulkan ICD configuration: {icds}")
    if "/usr/lib/libvulkan_virtio.so" not in elf:
        errors.append("Missing Venus ICD")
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
if m4:
    for name in [*pinned, "/usr/bin/git", "/usr/bin/ssh", "/usr/bin/curl", "/etc/ssl/certs/ca-certificates.crt"]:
        if name not in files:
            errors.append(f"Missing {name}")
if editor and "/usr/bin/zed" not in elf:
    errors.append("Missing Zed executable")
if (not m0 and "/usr/bin/nu" not in elf) or "/usr/bin/hello" not in elf:
    errors.append("Missing target executables")
if m2:
    errors.extend(f for f in files if Path(f).name in {"kmscube", "vulkaninfo", "draw", "window", "texturator", "wayland-scanner"})
report = dict(privileged=privileged, audited_files=len(regular), sha256=hashlib.file_digest(image.open("rb"), "sha256").hexdigest(),
              kernel_sha256=hashlib.file_digest((images / "bzImage").open("rb"), "sha256").hexdigest(),
              rust_dependencies=tree.splitlines(),
              target=target, features=features, crates=crates, files=sorted(files), links=links, elf=elf,
              module_candidates=sorted(modules), scripts=scripts, enabled=units, errors=errors)
if m4:
    owners = {}
    for row in (out / "build/packages-file-list.txt").read_text().splitlines():
        pkg, path = row.split(",", 1)
        owners[path.removeprefix(".")] = pkg
    owners.update({"/usr/bin/zed": "zed", "/usr/bin/codex-acp": "codex-acp",
                   "/usr/bin/codex-resources/bwrap": "bwrap",
                   "/etc/ssl/certs/ca-certificates.crt": "ca-certificates"})
    totals = {}
    if stage in stages:
        owners.update({name: item["owner"] for name, item in additions.items()})
        report["overlay"] = additions
    for name, size in sizes.items():
        owner = "chromium" if m51 and name.startswith(prefix) else owners.get(name, "other")
        totals[owner] = totals.get(owner, 0) + size
    report["regular_file_bytes_by_package"] = totals
    report["acp_source_lock"] = acp_packages
    report["pinned_binaries"] = pinned
if m51:
    report["host_packages"] = {k: v.get("version") for k, v in packages.items() if v["type"] == "host"}
    report["chromium"] = {
        "effective_args": gn_args,
        "generated_platforms": platforms,
        "generated_features": buildflags,
        "backend_defines": defines,
        "dependencies": graph,
        "libraries": libraries,
        "runtime_deps": runtime,
        "vulkan_icds": icds,
        "permissions": chromium_modes,
        "software_loader_strings": software_references,
        "binary_bytes": sizes.get(prefix + "chrome"),
        "payload_bytes": totals.get("chromium"),
        "binary_sizes": {name: sizes.get(prefix + name) for name in binaries},
        "resources_bytes": sum(v for k, v in sizes.items() if k.startswith(prefix) and Path(k).name not in binaries),
        "ninja_object_count": len(objects),
        "ninja_objects_sha256": hashlib.sha256("\n".join(objects).encode()).hexdigest(),
        "ninja_archives": [p for p in objects if p.endswith((".a", ".rlib"))],
        "review_inputs": [p for p in objects if re.search(r"(?:gtk_|kde_|x11_|xcb_|cairo_|pango_|glib_)", p, re.I)],
        "unverified": ["optional dynamic loads outside sampled paths", "transient processes between samples"],
        "runtime_evidence": "Produced separately by task test in *-processes.json",
    }
(images / "audit.json").write_text(json.dumps(report, indent=2, sort_keys=True))
print(target, len(elf), "ELF files,", len(crates), "Rust packages", errors)
if errors:
    raise SystemExit(1)
