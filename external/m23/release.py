"""Prepare an explicit allowlist of public M23 assets. Never creates a GitHub release."""

import argparse
import csv
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile
import tomllib

ROOT = Path("dist/m23")
HERE = Path("external/m23")
URL = "https://github.com/dsoyet/buildroot/releases/download"
PRIVATE = re.compile(
    rb"-----BEGIN (?:OPENSSH |RSA |EC |ENCRYPTED )?PRIVATE KEY-----\r?\n[A-Za-z0-9+/]{32}"
    rb"|github_pat_[A-Za-z0-9_]{50}|gh[pousr]_[A-Za-z0-9]{36}|sk-(?:proj-)?[a-zA-Z0-9_-]{40}"
    rb"|(?:^|\n)[ \t]*(?:psk|sae_password)=[^\n]{8,}|ssh-ed25519 AAAA[A-Za-z0-9+/]{40}"
)
DENY = {".ssh", ".codex", "auth.json", "authorized_keys", "credentials.toml",
        "wpa_supplicant.conf", "operator.pub", ".git-credentials", ".netrc"}


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def scan(name, data):
    path = PurePosixPath(name)
    if (path.is_absolute() or ".." in path.parts or DENY.intersection(path.parts)
            or path.name.startswith("ssh_host_") or name.startswith(("home/share/", "root/"))
            or (name == "etc/machine-id" and data.strip() not in (b"", b"uninitialized"))
            or PRIVATE.search(data)):
        raise ValueError(f"Unexpected private content or path in {name}")


def sdk_audit(archive, report):
    with tarfile.open(archive) as tar:
        for item in tar:
            if item.isfile():
                data = tar.extractfile(item).read()
                scan(item.name, data)
                value = hashlib.sha256(data).hexdigest()
            elif item.isdir() or item.issym() or item.islnk():
                scan(item.name, item.linkname.encode())
                value = item.linkname or "directory"
            else:
                raise ValueError(item.name)
            report.write(f"{archive.name}\t{item.name}\t{item.mode:o}\t{value}\n")


def sdk_sources(out, cache):
    index = HERE / "release-sdk.tsv"
    with index.open() as f, tarfile.open(out / "sdk-sources.tar", "w") as tar:
        for row in csv.DictReader(f, delimiter="\t"):
            name = row["source"].split("/")[-1]
            path = cache / name
            if path.is_symlink() or digest(path) != row["sha256"]:
                raise ValueError(f"Invalid source archive {name}")
            info = tarfile.TarInfo(name)
            info.size = path.stat().st_size
            with path.open("rb") as src:
                tar.addfile(info, src)
    for path in (index, HERE / "release-sdk.txt"):
        shutil.copyfile(path, out / path.name)


def prepare(args):
    tag = args.tag
    out = ROOT / "rc1"
    rev = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    out.mkdir(parents=True, exist_ok=True)
    entries = [f'tag = "{tag}"', f'commit = "{rev}"']
    assets = {"sdk-sources.tar", "release-sdk.txt", "release-sdk.tsv", "sdk-files.tsv", "manifest.toml"}
    sdk_sources(out, args.cache)
    with (out / "sdk-files.tsv").open("w", newline="\n") as report:
        report.write("archive\tpath\tmode\tsha256_or_link\n")
        for role in ("user", "cross"):
            spec = tomllib.loads((HERE.parent / "m22" / f"{role}.toml").read_text())[role]
            name = spec.pop("source").split("/")[-1]
            assets.add(name)
            spec["url"] = f"{URL}/{tag}/{name}"
            shutil.copyfile(args.sdk / name, out / name)
            if digest(out / name) != spec["sha256"]:
                raise ValueError(f"Unexpected SDK {name}")
            sdk_audit(out / name, report)
            entries += ["", f"[{role}]"]
            entries += [f"{k} = {json.dumps(v)}" for k, v in spec.items()]
    (out / "manifest.toml").write_bytes(("\n".join(entries) + "\n").encode())
    sums = []
    if any(p.is_symlink() or p.name not in assets | {"SHA256SUMS"} for p in out.iterdir()):
        raise ValueError("Unexpected file in output directory")
    for name in sorted(assets):
        path = out / name
        if path.suffix in (".txt", ".tsv", ".toml"):
            scan(path.name, path.read_bytes())
        sums.append(f"{digest(path)}  {path.name}\n")
    (out / "SHA256SUMS").write_bytes("".join(sums).encode())
    print("".join(sums), end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag", choices=["m23-rc1"])
    parser.add_argument("--sdk", type=Path, default=Path("dist/m22/toolchains"))
    parser.add_argument("--cache", type=Path, default=ROOT / "source-cache")
    prepare(parser.parse_args())
