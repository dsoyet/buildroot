"""Describe a checked integrated release, or pack changed files against it."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys

EFI = "boot/EFI/Linux/buildroot.efi"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def record(path):
    stat = path.lstat()
    if path.is_symlink():
        target = str(path.readlink())
        if not re.fullmatch(r"(\.\./)?[a-zA-Z0-9_+@.-]+", target):
            raise ValueError(path)
        return target, "link"
    mode = stat.st_mode & 0o7777
    if not path.is_file() or mode not in (0o644, 0o755):
        raise ValueError(path)
    return digest(path), f"{mode:o}"


def integrated(tree, images):
    # The installed profile includes both generations of overlays and the
    # complete module selection, not just the last CS64 upload.
    names = set()
    for folder in (tree.parents[2] / "ux/images", images):
        names.update(json.loads((folder / "changes.json").read_bytes()))
    modules = tree / "usr/lib/modules"
    names.update(str(p.relative_to(tree)) for p in modules.rglob("*") if not p.is_dir())
    if not all(any(n.endswith(x) for n in names) for x in ("/xe.ko", "/iwlwifi.ko", "/modules.dep")):
        raise ValueError("Missing UX module set")
    paths = {name: tree / name for name in names | {"usr/bin/busybox", "usr/lib/os-release"}}
    paths[EFI] = images / "buildroot.efi"
    if "usr/bin/os" not in names:
        raise ValueError("Missing M17 client")
    for name, path in paths.items():
        if not re.fullmatch(r"[a-zA-Z0-9_+@./-]+", name) or ".." in name.split("/"):
            raise ValueError(name)
        if name != EFI and (path.lstat().st_uid or path.lstat().st_gid):
            raise ValueError(f"Unexpected owner {path}")
    return paths


def package(revision, baseline, paths, output):
    if not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("Expected a complete Git revision")
    lines = [f"UX5406SA {revision}"]
    before = {}
    if baseline:
        lines[0] += " " + digest(baseline)
        for line in baseline.read_text().splitlines()[1:]:
            if line:
                value, mode, name = line.split()
                before[name] = value, mode
        unknown = paths.keys() - before.keys()
        if unknown:
            raise ValueError(f"New files need an integrated profile: {unknown}")
    payload = []
    for name in sorted(before.keys() | paths.keys()):
        value, mode = record(paths[name]) if name in paths else before[name]
        line = f"{value} {mode} {name}"
        if baseline and (value, mode) != before[name]:
            if mode == "link" or before[name][1] == "link":
                raise ValueError(f"Unexpected symlink change {name}")
            path = paths[name]
            payload.append(path)
            line += f" {path.stat().st_size}"
            print("Pack", name, value)
        lines.append(line)
    with output.open("wb") as stream:
        stream.write(("\n".join(lines) + "\n\n").encode())
        for path in payload:
            with path.open("rb") as source:
                shutil.copyfileobj(source, stream)
    print(digest(output), output)


if __name__ == "__main__":
    if sys.argv[1] == "--delta":
        _, _, baseline, rev, *parts = sys.argv
        paths = {}
        for part in parts:
            root = Path(part, "root")
            for file in root.rglob("*"):
                if file.is_symlink() or not file.is_dir():
                    name = str(file.relative_to(root))
                    # Never undo the later layers when only a sibling binary changes.
                    if (part, name) not in {("m12", "usr/bin/power"), ("m13", "usr/bin/files")}:
                        paths[name] = file
        package(rev, Path(baseline), paths, Path("release.ux"))
    else:
        _, tree, images, rev, *old = sys.argv
        manifest = Path(images) / "ux.manifest"
        paths = integrated(Path(tree), Path(images))
        package(rev, None, paths, manifest.with_suffix(".tmp"))
        manifest.with_suffix(".tmp").replace(manifest)
        if old:
            package(rev, Path(old[0]), paths, Path(images) / "release.ux")
