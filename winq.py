"""Install and check the pinned Core display runtimes, including firmware."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile

parser = argparse.ArgumentParser()
parser.add_argument("--native", action="store_true", help="use Core V2.7 native-min")
action = parser.add_mutually_exclusive_group(required=True)
action.add_argument("--check", action="store_true", help="verify from the guest image directory")
action.add_argument("package", type=Path, nargs="?")
args = parser.parse_args()

dest = Path(__file__).resolve().parent / "dist/tools" / (
    "winq-v27-native-min" if args.native else "winq-11.2.0"
)
archive_sha = "0816d40ef96b5c71e666278d8cccb0445d9dae2c1af0cfe1a45514c67f52a162"
exe = "qemu-system-x86_64.exe"
pins = {
    exe: "d0a1309376890e130261b7b8fe989d9c9b5ba4332a1280e90465634685fa9f98",
    "libvirglrenderer-1.dll": "d5c4c48fb4eaed34be421c9e1237de8f27c426284fa52f08e898e122286e8f88",
}
if args.native:
    archive_sha = "3b14da2581488c5f57c546a6e098c8f9aa88f1f2b4bd637bd5939f0d270b4898"
    pins = {
        exe: "74e4fda48bdf31db7e6a9923c02fbde6d167a2da52fb8511bed91faadb4b36da",
        "libvirglrenderer-1.dll": "075002d5e21fecfc672467e3440d43b245a85faa033d1ab5f9ef2fb9b11e2b28",
    }


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


if not args.check:
    if digest(args.package) != archive_sha:
        sys.exit("Unexpected WINQ archive")
    with zipfile.ZipFile(args.package) as archive:
        archive.extractall(dest)
        for entry in archive.namelist():
            if not entry.endswith("/") and digest(dest / entry) != hashlib.sha256(archive.read(entry)).hexdigest():
                sys.exit(f"Invalid deployment: {entry}")

if args.native:
    build = json.loads((dest / "build.json").read_text())
    config = build["configuration"]
    if (build["variant"] != "native-min"
            or build["qemuCommit"] != "a1c87498d96e71d11e3cfbb2d0ae60a2f296062c"
            or build["rendererCommit"] != "8bcec45ff8bd7e829522a245fb127079680c6980"
            or not {"WHPX", "VIRGL", "OPENGL", "WIN32_VULKAN"} <= set(config["enabled"])
            or not {"SDL", "SDL_IMAGE", "AUDIO_SDL"} <= set(config["disabled"])):
        sys.exit("Unexpected Core V2.7 configuration")
    if digest(dest / "runtime.json") != "14b48883261c0938dc127b50459a5f7873742c1c9c67388e0da2e51778d80b77":
        sys.exit("Unexpected native runtime manifest")

if args.native or not args.check:
    manifest = {row["name"]: row["Hash"].lower() for row in json.loads((dest / "runtime.json").read_text())}
    if args.native:
        binaries = {p.name for p in dest.iterdir() if p.suffix.lower() in (".exe", ".dll")}
        if binaries != manifest.keys():
            sys.exit("Unexpected native executable or DLL")
    if not pins.items() <= manifest.items():
        sys.exit("Unexpected runtime manifest")
    pins = manifest
for name, expected in pins.items():
    if digest(dest / name) != expected:
        sys.exit(f"Invalid runtime: {name}")

if args.check:
    # Verify the snapshot base before attaching the operator's disk.
    audit = json.loads(Path("audit.json").read_text())
    if (audit["errors"] or not audit["audited_files"] or "codex-acp" not in audit["target"]
            or (args.native and "chromium" not in audit["target"])
            or digest(Path("rootfs.ext2")) != audit["sha256"]
            or digest(Path("bzImage")) != audit["kernel_sha256"]):
        sys.exit("Guest audit or image mismatch")
else:
    print(dest, len(pins), "runtime files verified")
