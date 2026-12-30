"""Audit the public M18 staging trees, without executing any target programs."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from process import FORBIDDEN, SOFTWARE

profile = sys.argv[1]
root, data, out = map(Path, ("m18/root", "m18/data", "m18/images"))
base = json.loads(Path("m18/input/audit.json").read_text())
cargo = "/data/desktop/cargo/bin/"
apps = "nu niri terminal zed files pinyin player panel codex-acp codex".split()
removed = re.compile(
    r"^(?:chromium|chrome|lspci|setpci|pcilmr|pci\.ids|prerr\.properties|"
    r"lib(?:freebl3|nspr4|nss3|nssckbi|nssdbm3|nssutil3|pci|plc4|plds4|smime3|softokn3|ssl3))"
    r"(?:$|[._-])", re.I)
private = re.compile(rb"-----BEGIN (?:OPENSSH |RSA |EC |ENCRYPTED )?PRIVATE KEY-----\r?\n[A-Za-z0-9+/]{32}")
secret = {"wpa_supplicant.conf", "authorized_keys", "operator.pub", "auth.json", "credentials.toml"}
files = {"/.m18-base", "/.m18-xattrs"}  # generated directly in newc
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
                if b"chromium" in blob.lower():
                    errors.append("Browser integration: " + name)
                if name.endswith(".service") and b"/data/desktop/cargo/bin/" in blob and b"\nUser=desktop\n" not in blob:
                    errors.append("Unsafe unit: " + name)
            continue
        if forbidden(path.name):
            errors.append(name)
        if name.startswith((cargo, "/usr/bin/")):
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
scan(data, "/data/")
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

for app in apps:
    if cargo + app not in elf or "/usr/bin/" + app in files:
        errors.append("App placement: " + app)
    if app in ("codex-acp", "zed", "player") and digests.get(cargo + app) != base["sha256"].get("/usr/bin/" + app):
        errors.append("Changed pinned binary: " + app)
for tool in "cargo rustc git cc g++ ld pkgconf os sshd ssh-keygen".split():
    if "/usr/bin/" + tool not in files:
        errors.append("Missing " + tool)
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

# Retain inherited versions from the pinned M17 manifest, separating the data disk.
target = dict(base["target"])
desktop = {k: target.pop(k) for k in (
    "bwrap", "codex-acp", "codex-core", "niri", "nu-min", "zed", "terminal", "ab_glyph",
    "alacritty_terminal", "smithay-clipboard", "wgpu", "winit", "player", "ffmpeg", "panel")}
desktop.update(files="M18", pinyin="M6", codex="0.137.0")
for key in ("chromium", "libnspr", "libnss", "pciutils", "kmscube", "vulkan-tools"):
    target.pop(key, None)
if profile == "qemu":
    for key in ("intel-gmmlib", "intel-media-driver"):
        target.pop(key)
target.update({"rustc": "1.100.0", "cargo": "1.100.0", "rust-std": "1.100.0", "gcc": "15.3.0",
               "binutils": "2.46.1", "pkgconf": "2.3.0", "glibc": "2.44", "gmp": "6.3.0",
               "mpfr": "4.2.2", "mpc": "1.4.1", "zstd": "1.6.0 (static)", "os": "M18"})
report = dict(profile=profile, target=target, desktop=desktop, firmware=firmware, elf=elf,
              library_strings=references, privileged=privileged, sha256=digests)
(out / "audit.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
(out / "files.txt").write_text("".join(name + "\n" for name in sorted(files)))
