"""Install Core M2.0's pinned runtime, including firmware."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

dest = Path("dist/tools/winq-11.2.0")
exe = "qemu-system-x86_64.exe"
pins = {
    exe: "d0a1309376890e130261b7b8fe989d9c9b5ba4332a1280e90465634685fa9f98",
    "libvirglrenderer-1.dll": "d5c4c48fb4eaed34be421c9e1237de8f27c426284fa52f08e898e122286e8f88",
}


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


if sys.argv[1:] == ["--check"]:
    # Called from dist/m4 before attaching the operator's disk.
    for name, expected in pins.items():
        if digest(Path("../tools/winq-11.2.0") / name) != expected:
            sys.exit(f"Invalid runtime: {name}")
    audit = json.loads(Path("audit.json").read_text())
    if (audit["errors"] or not audit["audited_files"] or "codex-acp" not in audit["target"]
            or digest(Path("rootfs.ext2")) != audit["sha256"]
            or digest(Path("bzImage")) != audit["kernel_sha256"]):
        sys.exit("M4 audit or image mismatch")
    sys.exit(0)

package = Path(sys.argv[1])
if digest(package) != "0816d40ef96b5c71e666278d8cccb0445d9dae2c1af0cfe1a45514c67f52a162":
    sys.exit("Unexpected WINQ archive")
with zipfile.ZipFile(package) as archive:
    manifest = {row["name"]: row["Hash"].lower() for row in json.loads(archive.read("runtime.json"))}
    if not pins.items() <= manifest.items():
        sys.exit("Unexpected runtime manifest")
    archive.extractall(dest)
    for entry in archive.namelist():
        if not entry.endswith("/") and digest(dest / entry) != hashlib.sha256(archive.read(entry)).hexdigest():
            sys.exit(f"Invalid deployment: {entry}")
for name, expected in manifest.items():
    if digest(dest / name) != expected:
        sys.exit(f"Invalid runtime: {name}")
print(dest, len(manifest), "runtime files verified")
