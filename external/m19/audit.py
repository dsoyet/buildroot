"""Audit the public M19 staging trees, without executing any target programs."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from process import FORBIDDEN, SOFTWARE

profile = sys.argv[1]
clean = len(sys.argv) == 4 and sys.argv[2] == "--clean"
sdk = Path(sys.argv[2]) if not clean and len(sys.argv) > 2 else None
root, out = map(Path, ("m19/root", "m19/images"))
m21 = clean or Path("m19/src/m21").is_dir()
m22 = clean or Path("m19/src/m22/cross.sh").is_file()
if clean:
    packages = json.loads(Path(sys.argv[3]).read_text())
    fw = (Path(__file__).resolve().parents[1] / "m23/firmware.sha256").read_text()
    base = {
        "target": {k: v.get("version") for k, v in packages.items() if v["type"] == "target"},
        "privileged": {"/usr/libexec/dbus-daemon-launch-helper": ["0o4750", 0, 101]},
        "firmware": {"/usr/lib/firmware/" + p: h for h, p in map(str.split, fw.splitlines())},
    }
    base["target"].update({"linux": "6.18.7", "alsa-lib": "1.2.16.1", "libnl": "3.12.0",
                           "wpa_supplicant": "2.12", "libva": "2.24.1", "power": "M16",
                           "intel-gmmlib": "22.10.2", "intel-media-driver": "26.4.3"})
else:
    base = json.loads(Path("m19/input/audit.json").read_text())
apps = "nu niri terminal zed files pinyin player panel codex-acp codex bwrap node npm bun deno mise go uv uvx pip python python3".split()
removed = re.compile(
    r"^(?:zed|codex-acp|codex-resources|gpui|node_modules|chromium|chrome|lspci|setpci|pcilmr|pci\.ids|prerr\.properties|"
    r"lib(?:freebl3|nspr4|nss3|nssckbi|nssdbm3|nssutil3|pci|plc4|plds4|smime3|softokn3|ssl3))"
    r"(?:$|[._-])", re.I)
private = re.compile(rb"-----BEGIN (?:OPENSSH |RSA |EC |ENCRYPTED )?PRIVATE KEY-----\r?\n[A-Za-z0-9+/]{32}")
secret = {"wpa_supplicant.conf", "authorized_keys", "operator.pub", "auth.json", "credentials.toml"}
if clean:
    secret.update({"ux-serial", "ux-fstab", "networks.conf", "id_ux_build", ".netrc"})
files = {"/.m19-base", "/.m19-xattrs"}  # generated directly in newc
elf, search, links, references, privileged, firmware, digests = {}, {}, {}, {}, {}, {}, {}
errors = []


def forbidden(name):
    return FORBIDDEN.match(name) or SOFTWARE.match(name) or removed.match(name)


def scan(tree, prefix):
    for path in tree.rglob("*"):
        name = prefix + path.relative_to(tree).as_posix()
        files.add(name)
        if removed.match(path.name) or path.name in secret or path.name.startswith("ssh_host_"):
            errors.append(name)
        if path.is_symlink():
            links[name] = os.readlink(path)
            continue
        if not path.is_file():
            continue
        mode = path.stat().st_mode & 0o7777
        if mode & 0o6000:
            # tree.rs assigns this helper to root:dbus in the CPIO.
            privileged[name] = [oct(mode), 0, 101 if name == "/usr/libexec/dbus-daemon-launch-helper" else 0]
        if mode & 0o002 or "security.capability" in os.listxattr(path):
            errors.append("Unexpected privileges: " + name)
        blob = path.read_bytes()
        if private.search(blob) or (name == "/etc/machine-id" and blob.strip() not in (b"", b"uninitialized")):
            errors.append("Private data: " + name)
        if name.startswith("/usr/lib/firmware/"):
            firmware[name] = hashlib.sha256(blob).hexdigest()
        if not blob.startswith(b"\x7fELF") or path.suffix == ".ko":
            if name.startswith(("/etc/", "/usr/share/drirc.d/", "/usr/lib/systemd/system/", "/usr/bin/")):
                if re.search(rb"chromium|\bzed\b|codex-acp|/data/desktop|/mnt/home/desktop|/home/desktop", blob, re.I):
                    errors.append("Legacy integration: " + name)
                if name.endswith(".service") and b"/home/share/.cargo/bin/" in blob and b"\nUser=share\n" not in blob:
                    errors.append("Unsafe unit: " + name)
            continue
        if forbidden(path.name):
            errors.append(name)
        if name.startswith("/usr/bin/"):
            digests[name] = hashlib.sha256(blob).hexdigest()
        meta = subprocess.check_output(["/usr/bin/readelf", "-Wld", path], text=True)
        needed = re.findall(r"\(NEEDED\).*?\[(.*?)\]", meta)
        elf[name] = needed + re.findall(r"Requesting program interpreter: (.*?)\]", meta)
        search[name] = [p.replace("$ORIGIN", str(Path(name).parent)) for item in
                        re.findall(r"\((?:RUNPATH|RPATH)\).*?\[(.*?)\]", meta) for p in item.split(":")]
        libs = {s.decode() for s in re.findall(rb"lib[\w+.-]{1,96}\.so(?:\.[0-9]+)*(?=\x00)", blob)}
        for lib in libs:
            if removed.match(lib) or FORBIDDEN.match(lib):
                errors.append(f"{name} references {lib}")
        if libs.difference(needed):
            references[name] = sorted(libs.difference(needed))


def resolve(path):
    # Resolve links against the inventory, never against the builder's /lib.
    for _ in range(32):
        path = Path(os.path.normpath(path))
        for parent in reversed([path, *path.parents]):
            if str(parent) in links:
                path = parent.parent / links[str(parent)] / path.relative_to(parent)
                break
        else:
            return str(path)
    raise ValueError(path)


scan(root, "/")
if sdk is not None:
    # Separate namespace for SDK RPATH resolution. Never use it as a
    # default search path of a program in the system image.
    scan(sdk, "/sdk/")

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

for path in files:
    if path == "/home/share":
        continue
    if (path.startswith(("/mnt/", "/home/", "/data/")) or path == "/data"
            or (path.startswith(("/usr/bin/", "/usr/libexec/")) and Path(path).name in apps)):
        errors.append("User content: " + path)
required = ["git", "os", "sshd", "ssh-keygen"]
required.extend(["curl"] if m21 else ["cargo", "rustc"])
for tool in required:
    if "/usr/bin/" + tool not in files:
        errors.append("Missing " + tool)
for tool in "cc g++ ld pkgconf".split():
    path = "/usr/bin/" + tool
    if m22:
        if path in files:
            errors.append("Unexpected tool: " + path)
    elif (("/sdk" if sdk is not None else "") + path not in files
            or (sdk is not None and path in files)):
        errors.append("Missing or misplaced " + tool)
if privileged != base["privileged"] or (root / "usr/bin/busybox").stat().st_mode & 0o7777 != 0o755:
    errors.append("Privilege mismatch")
if firmware != (base["firmware"] if profile == "ux" else {}):
    errors.append("Firmware mismatch")
icds = [Path(json.loads(p.read_text())["ICD"]["library_path"]).name
        for p in (root / "usr/share/vulkan/icd.d").glob("*.json")]
if icds != ["libvulkan_intel.so" if profile == "ux" else "libvulkan_virtio.so"]:
    errors.append("Vulkan ICD mismatch")
if errors:
    sys.exit(str(errors[:20]))

target = dict(base["target"])
for key in (
    "bwrap", "codex-acp", "codex-core", "niri", "nu-min", "zed", "terminal", "ab_glyph",
    "alacritty_terminal", "smithay-clipboard", "wgpu", "winit", "player", "panel",
    "chromium", "libnspr", "libnss", "pciutils", "kmscube", "vulkan-tools",
):
    target.pop(key, None)
target["libcap"] = "2.78 (static SDK)"
if profile == "qemu":
    for key in ("intel-gmmlib", "intel-media-driver"):
        target.pop(key)
if not m21:
    target.update({"rustc": "1.100.0", "cargo": "1.100.0", "rust-std": "1.100.0"})
target.update({"gcc": "15.3.0",
               "binutils": "2.46.1", "pkgconf": "2.3.0", "glibc": "2.44", "gmp": "6.3.0",
               "mpfr": "4.2.2", "mpc": "1.4.1", "zstd": "1.6.0 (static)", "os": "M19"})
if m22:
    for name in "gcc binutils gmp mpc mpfr pkgconf libcap ffmpeg vulkan-headers vulkan-sdk wayland-protocols libpthread-stubs".split():
        if clean:
            target.pop(name, None)
        else:
            target.pop(name)
    target.update(os="M23" if clean else "M22", gcc_runtime="15.3.0")
report = dict(profile=profile, target=target, firmware=firmware, elf=elf,
              library_strings=references, privileged=privileged, sha256=digests)
(out / "audit.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
(out / "files.txt").write_text("".join(name + "\n" for name in sorted(files)))
