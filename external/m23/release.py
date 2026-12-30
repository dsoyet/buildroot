"""Prepare an explicit allowlist of public M23 assets. Never creates a GitHub release."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import struct
import subprocess
import tarfile
import tomllib

ROOT = Path("dist/m23")
HERE = Path("external/m23")
URL = "https://github.com/dsoyet/buildroot/releases/download"
PUBLIC = ROOT / "public"
BUILD = PUBLIC / "build"
PROFILES = ("qemu", "ux")
SDK_SOURCE_SHA = "003f3bb2837fd3a9d474a8f6802aa7fa8a32e593cc85411e88298494cf864f8f"
RC_SUMS = "b8491994beff8a5a4ccdf814fe3322f930e764fd70aee3a38e51e4bed5879e7f"
PRIVATE = re.compile(
    rb"-----BEGIN (?:OPENSSH |RSA |EC |ENCRYPTED )?PRIVATE KEY-----\r?\n[A-Za-z0-9+/]{32}"
    rb"|github_pat_[A-Za-z0-9_]{50}|gh[pousr]_[A-Za-z0-9]{36}|sk-(?:proj-)?[a-zA-Z0-9_-]{40}"
    rb"|(?:psk|sae_password)=[^\0\n]{8,}|ssh-ed25519 AAAA[A-Za-z0-9+/]{40}"
)
DENY = {".ssh", ".codex", "auth.json", "authorized_keys", "credentials.toml",
        "wpa_supplicant.conf", "operator.pub", ".git-credentials", ".netrc", "networks.conf",
        "ux-serial", "ux-fstab", "operator", "id_ux_build"}
DEVICE_PREFIXES = (b"s676nl0w", b"ce20d5cf-ac56-", b"7d25cbf4-682c-", b"92e40b01-18ca-")


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def scan(name, data):
    path = PurePosixPath(name)
    lowered = data.lower()
    if (path.is_absolute() or ".." in path.parts or DENY.intersection(path.parts)
            or path.name.startswith("ssh_host_") or (name.startswith("home/") and name != "home/share")
            or any(key in lowered for key in DEVICE_PREFIXES)
            or (name == "etc/machine-id" and data.strip() not in (b"", b"uninitialized"))
            or (name == "etc/shadow" and any(line.split(b":")[1].strip(b"!*x")
                                              for line in data.splitlines() if line))
            or (any(s in data for s in (b"PRIVATE KEY-----", b"github_pat_", b"ghp_", b"gho_",
                                         b"ghu_", b"ghs_", b"ghr_", b"sk-", b"psk=",
                                         b"sae_password=", b"ssh-ed25519 AAAA")) and PRIVATE.search(data))):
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


def download(url, dest, expected):
    tmp = dest.with_name(dest.name + ".partial")
    subprocess.run(["curl", "-fsSL", "--retry", "3", "--retry-all-errors", "--connect-timeout", "30", "--proto", "=https",
                    "--proto-redir", "=https", "-o", tmp, url], check=True)
    if digest(tmp) != expected:
        raise ValueError(f"Unexpected digest for {dest.name}")
    tmp.replace(dest)
    print("Verified", dest.name, flush=True)


def source(path, url, expected):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        download(url, path, expected)
    if path.is_symlink() or digest(path) != expected:
        raise ValueError(f"Invalid input {path}")
    return path


def member(tar, name, data):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    tar.addfile(info, io.BytesIO(data))


def sdk_sources(out, cache):
    index = HERE / "release-sdk.tsv"
    with index.open() as f, tarfile.open(out / "sdk-sources.tar", "w") as tar:
        for row in csv.DictReader(f, delimiter="\t"):
            name = row["source"].split("/")[-1]
            path = source(cache / name, row["source"], row["sha256"])
            info = tarfile.TarInfo(name)
            info.size = path.stat().st_size
            with path.open("rb") as src:
                tar.addfile(info, src)


def uki(path, profile, rev, files):
    """Check the public M19 identity and scan the actual initramfs, including symlinks."""
    from compression import zstd
    image = bytearray(path.read_bytes())
    pe = struct.unpack_from("<I", image, 60)[0]
    if image[:2] != b"MZ" or image[pe:pe + 8] != b"PE\0\0\x64\x86\x0b\0":
        raise ValueError("Unexpected PE header")
    sections = {}
    for index in range(11):
        name, size, _, _, offset = struct.unpack_from("<8s4I", image, pe + 264 + 40 * index)
        sections[name.rstrip(b"\0")] = (offset, size)
    off, size = sections[b".cmdline"]
    cmd = image[off:off+size].decode()
    console = "console=ttyS0 " if profile == "qemu" else ""
    image[off+size-64:off+size] = b"0" * 64
    ident = hashlib.sha256(image).hexdigest()
    if cmd != (f"rw net.ifnames=0 {console}m19.profile={profile} m19.rev={rev} "
               f"m19.kind=public m19.home=share m19.id={ident}"):
        raise ValueError(f"Wrong public UKI identity, profile or source commit for {path}")
    off, size = sections[b".initrd"]
    early = 0x14200 if profile == "ux" else 0
    if off + size > len(image) or any(image[off + size:]):
        raise ValueError("Unexpected data outside the initramfs")
    scan("uki-header", image[:off + early])
    data = zstd.decompress(image[off + early:off + size])
    paths = set()
    pos = 0
    while data[pos:pos+6] == b"070701":
        end = pos + 110 + int(data[pos+94:pos+102], 16)
        name = data[pos+110:end-1].decode()
        mode = int(data[pos+14:pos+22], 16)
        length = int(data[pos+54:pos+62], 16)
        pos = (end + 3) & ~3
        if name == "TRAILER!!!":
            if length or any(data[pos:]):
                raise ValueError("Unexpected extra initramfs payload")
            break
        if not (name == "root/.ssh" and not length and stat.S_ISDIR(mode)):
            scan(name, data[pos:pos+length])
        paths.add("/" + name)
        pos += (length + 3) & ~3
    else:
        raise ValueError("Invalid newc archive")
    if paths != set(files.read_text().splitlines()):
        raise ValueError("UKI inventory mismatch")
    print(f"Verified public {profile} UKI, {len(paths)} entries")


def system_sources(out):
    """Keep licensed upstream material separate from the public UKIs."""
    extra = HERE / "release-extra.tsv"
    with (HERE / "release-sdk.tsv").open() as f:
        sdk = {row["sha256"] for row in csv.DictReader(f, delimiter="\t")}
    with (BUILD / "sources.tsv").open() as f:
        sources = {row[0] for row in csv.reader(f, delimiter="\t")}
    lock = HERE / "panel-control/Cargo.lock"
    crates = {p["checksum"] for p in tomllib.loads(lock.read_text())["package"] if "checksum" in p}
    with tarfile.open(out / "system-sources.tar", "w") as tar:
        with tarfile.open(PUBLIC / "legal-info.tar") as archive:
            for item in archive:
                if item.isdir():
                    continue
                name = item.name
                if (not item.isfile() or ".." in PurePosixPath(name).parts or
                        (name != "manifest.csv" and not name.startswith(("licenses/", "sources/",
                         "host-licenses/zstd-", "host-sources/zstd-", "extras/", "rust/", "crates/")))):
                    raise ValueError(f"Unexpected legal-info member {name}")
                if name.startswith("sources/hello-1/"):
                    continue  # Local recipe and source are already in external/package/hello/.
                data = archive.extractfile(item).read()
                h = hashlib.sha256(data).hexdigest()
                if h in sdk:
                    continue
                if name.endswith(".crate"):
                    crates.remove(h)
                elif ".tar." in name or name.endswith((".tgz", ".zip")):
                    if h not in sources:
                        raise ValueError(f"Unrecorded source archive {name}")
                else:
                    scan(name, data)
                member(tar, name, data)
        if crates:
            raise ValueError("Missing locked Rust dependency sources")
        notices = []
        with extra.open() as f:
            for row in csv.DictReader(f, delimiter="\t"):
                name = row["path"]
                path = source(ROOT / "licenses" / name, row["source"], row["sha256"])
                if name == "regdb.tar.xz":
                    with tarfile.open(path) as regdb:
                        data = regdb.extractfile("wireless-regdb-2026.09.03/LICENSE").read()
                    member(tar, "extras/wireless-regdb-2026.09.03.tar.xz", path.read_bytes())
                elif name.endswith((".nix", ".patch")) or name == "nixpkgs-COPYING":
                    member(tar, "systemd-stub/" + name, path.read_bytes())
                    continue
                else:
                    data = path.read_bytes()
                notices.append(row["source"].encode() + b"\n\n" + data)
        firmware = b"\n\n".join(notices) + b"\n"
        (out / "firmware-licenses.txt").write_bytes(firmware)
        member(tar, "licenses/firmware-licenses.txt", firmware)
        member(tar, "release-extra.tsv", extra.read_bytes())
        member(tar, "crates/Cargo.lock", lock.read_bytes())


def system(out, assets, entries, rev):
    with tarfile.open(out / "gcc-15.3.0-m21.tar.gz") as sdk:
        required = {"/" + p for p in sdk.extractfile("runtime.links").read().decode().splitlines()}
    if len(required) != 64:
        raise ValueError("Unexpected M22 SDK runtime dependency list")
    system_sources(out)
    assets.update(["system-sources.tar", "firmware-licenses.txt"])
    with tarfile.open(out / "build-info.tar.gz", "w:gz") as tar:
        for path in [*(BUILD / item for item in ("build.config", "busybox.config", "host.txt",
                     "packages.json", "sources.tsv", "sources.sha256")),
                     HERE / "inputs.sha256", HERE / "firmware.sha256", HERE / "home.lock",
                     HERE / "release-extra.tsv", HERE / "release-system.txt"]:
            data = path.read_bytes()
            scan(path.name, data)
            member(tar, path.name, data)
        for profile in PROFILES:
            src = PUBLIC / profile
            name = f"buildroot-{profile}.efi"
            checks = dict(line.split()[::-1] for line in (src / "SHA256SUMS").read_text().splitlines())
            for file in ("audit.json", "files.txt", "kernel.config", "buildroot.efi"):
                path = src / file
                if digest(path) != checks[file]:
                    raise ValueError(f"Export mismatch {path}")
                if file != "buildroot.efi":
                    data = path.read_bytes()
                    scan(file, data)
                    member(tar, f"{profile}/{file}", data)
            shutil.copyfile(src / "buildroot.efi", out / name)
            uki(out / name, profile, rev, src / "files.txt")
            missing = required.difference((src / "files.txt").read_text().splitlines())
            if missing:
                raise ValueError(f"{profile} missing SDK runtime dependencies: {sorted(missing)}")
            assets.add(name)
            entries += ["", f"[{profile}]", f'url = "{URL}/m23/{name}"',
                        f'sha256 = "{digest(out / name)}"', f'bytes = {(out / name).stat().st_size}',
                        f'kernel_config = "{profile}/kernel.config"']
    assets.add("build-info.tar.gz")


def volumes(out, assets, entries, args):
    """Only source archives can be split. Both SDKs and UKIs remain single files."""
    for name in sorted(x for x in assets if x.endswith(".tar")):
        path = out / name
        links = args.tag == "m23" and name == "sdk-sources.tar"
        tag = "m23-rc1" if links else args.tag
        if links:
            # The candidate source bundle is immutable. Its checksum list pins the parts.
            sums = source(args.sdk / "SHA256SUMS", f"{URL}/{tag}/SHA256SUMS", RC_SUMS)
            rows = [s for s in sums.read_text().splitlines() if s.split()[1].startswith(name + ".")]
            index = out / "sdk-sources.sha256"
            index.write_bytes(("\n".join(rows) + "\n").encode())
            count = len(rows)
            sha = SDK_SOURCE_SHA
            assets.remove(name)
            assets.add(index.name)
        else:
            sha = digest(path)
            count = 1
            if args.part_mib and path.stat().st_size > args.part_mib << 20:
                count = 0
                with path.open("rb") as src:
                    while data := src.read(args.part_mib << 20):
                        count += 1
                        part = f"{name}.{count:03d}"
                        (out / part).write_bytes(data)
                        assets.add(part)
                path.unlink()
                assets.remove(name)
        entries += ["", f"[{name.split('-')[0]}_sources]", f'archive = "{name}"',
                    f'sha256 = "{sha}"', f'base = "{URL}/{tag}/"', f'parts = {count}']
        if name == "sdk-sources.tar" and count > 1:
            notice = out / "release-sdk.txt"
            text = notice.read_text().replace(
                "Download sdk-sources.tar next to the two SDK archives on this Release.",
                f"Download all {count} numbered source files from\n"
                f"https://github.com/dsoyet/buildroot/releases/tag/{tag}\n\n"
                f"    gh release download {tag} -R dsoyet/buildroot -p 'sdk-sources.tar.*'\n")
            if links:
                text += "\nSee sdk-sources.sha256 for the part names and SHA-256 checks.\n"
            text += ("\nReassemble in a clean directory after checking all the parts.\n\n"
                     f"    sha256sum -c {'sdk-sources.sha256' if links else 'SHA256SUMS'}\n"
                     f"    cat {name}.[0-9][0-9][0-9] > {name}\n"
                     f"    echo '{sha}  {name}' | sha256sum -c -\n")
            notice.write_bytes(text.encode())


def verify(tag, expected):
    """Fetch public assets without credentials, pinning the publisher's checksum list."""
    dest = ROOT / "verified" / tag
    dest.mkdir(parents=True, exist_ok=True)
    sums = dest / "SHA256SUMS"
    download(f"{URL}/{tag}/SHA256SUMS", sums, expected)

    def fetch(record):
        base, h, name = record
        if not re.fullmatch(r"[\w.-]+", name) or name in (".", ".."):
            raise ValueError(name)
        if base == f"{URL}/{tag}/":
            download(base + name, dest / name, h)
        elif base == f"{URL}/m23-rc1/":
            # A referenced source volume can have been independently downloaded
            # during the build. Always check it again against the final index.
            source(dest.parent / "m23-rc1" / name, base + name, h)
        else:
            raise ValueError(f"Unexpected source location {base}")

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, [(f"{URL}/{tag}/", *line.split()) for line in sums.read_text().splitlines()]))
        manifest = tomllib.loads((dest / "manifest.toml").read_text())
        if tag == "m23-rc1" and expected == RC_SUMS:
            manifest["sdk_sources"] = dict(archive="sdk-sources.tar", parts=16, sha256=SDK_SOURCE_SHA)
        if "sdk-sources.sha256" in sums.read_text():
            base = manifest["sdk_sources"]["base"]
            rows = (dest / "sdk-sources.sha256").read_text().splitlines()
            list(pool.map(fetch, [(base, *line.split()) for line in rows]))
        for role in ("sdk_sources", "system_sources"):
            if role not in manifest:
                continue
            info = manifest[role]
            root = dest if info.get("base", f"{URL}/{tag}/") == f"{URL}/{tag}/" else dest.parent / "m23-rc1"
            combined = hashlib.sha256()
            for i in range(1, info["parts"] + 1):
                suffix = f".{i:03d}" if info["parts"] > 1 else ""
                with (root / (info["archive"] + suffix)).open("rb") as f:
                    while data := f.read(1024 * 1024):
                        combined.update(data)
            if combined.hexdigest() != info["sha256"]:
                raise ValueError("Reassembled digest mismatch")
            print("Verified", info["archive"], combined.hexdigest())


def prepare(args):
    tag = args.tag
    out = args.output or ROOT / ("rc1" if tag == "m23-rc1" else "release")
    if args.verify:
        expected = args.sums_sha256 or (RC_SUMS if tag == "m23-rc1" else digest(out / "SHA256SUMS"))
        return verify(tag, expected)
    rev = subprocess.check_output(["git", "rev-parse", "--verify", args.rev + "^{commit}"], text=True).strip()
    out.mkdir(parents=True, exist_ok=True)
    entries = [f'tag = "{tag}"', f'commit = "{rev}"']
    assets = {"sdk-sources.tar", "release-sdk.txt", "release-sdk.tsv", "sdk-files.tsv", "manifest.toml"}
    for item in ("release-sdk.tsv", "release-sdk.txt"):
        shutil.copyfile(HERE / item, out / item)
    if tag == "m23-rc1":
        sdk_sources(out, args.cache)
    with (out / "sdk-files.tsv").open("w", newline="\n") as report:
        report.write("archive\tpath\tmode\tsha256_or_link\n")
        for role in ("user", "cross"):
            spec = tomllib.loads((HERE.parent / "m22" / f"{role}.toml").read_text())[role]
            name = spec.pop("source").split("/")[-1]
            assets.add(name)
            spec["url"] = f"{URL}/{tag}/{name}"
            path = args.sdk / name
            if tag == "m23":
                source(path, f"{URL}/m23-rc1/{name}", spec["sha256"])
            shutil.copyfile(path, out / name)
            if digest(out / name) != spec["sha256"]:
                raise ValueError(f"Unexpected SDK {name}")
            sdk_audit(out / name, report)
            entries += ["", f"[{role}]"]
            entries += [f"{k} = {json.dumps(v)}" for k, v in spec.items()]
    if tag == "m23":
        system(out, assets, entries, rev)
    volumes(out, assets, entries, args)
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
    parser.add_argument("tag", choices=["m23-rc1", "m23"])
    parser.add_argument("--sdk", type=Path, default=ROOT / "sdk")
    parser.add_argument("--rev", default="HEAD", help="UKI source commit")
    parser.add_argument("--cache", type=Path, default=ROOT / "source-cache")
    parser.add_argument("--output", type=Path, help="Local staging directory")
    parser.add_argument("--part-mib", type=int, default=32, help="Source volume size in MiB (0 for single file)")
    parser.add_argument("--verify", action="store_true", help="Independently download and verify the published files")
    parser.add_argument("--sums-sha256", help="Trusted SHA-256 of SHA256SUMS for verification on a fresh machine")
    args = parser.parse_args()
    if args.part_mib < 0:
        parser.error("Invalid source volume options")
    prepare(args)
