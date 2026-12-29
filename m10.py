"""Control the dedicated UX5406SA profile from CS64."""
import argparse
import hashlib
import io
from pathlib import Path
import runpy
import struct
import subprocess
import tarfile

import remote

SRC = Path("external/m10")
DIST = Path("dist/m10")
BASE = remote.ROOT + remote.HOME
LIVE = ["ssh", "-T", "-oBatchMode=yes", "-oConnectTimeout=8", "root@192.168.50.120"]


def live(script):
    return subprocess.check_output([*LIVE, "bash -se"], input=script.replace("\r", "").encode())


def archive(files):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as tar:
        for name, source in files.items():
            content = source.read_bytes().replace(b"\r\n", b"\n") if isinstance(source, Path) else source
            info = tarfile.TarInfo(name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
    return data.getvalue()


def probe():
    report = live((SRC / "probe.sh").read_text())
    (DIST / "probe.txt").write_bytes(report)
    print(report.decode().split("BootCurrent:")[0])
    fw = live((SRC / "firmware.sh").read_text())
    # The NixOS microcode archive contains many CPUs. Select CPUID 000b06d1, platform 7.
    microcode = live("""set -o pipefail
img=$(nix-build '<nixpkgs>' -A microcode-intel --no-out-link --arg config '{allowUnfree=true;}')
cpio -i --to-stdout kernel/x86/microcode/GenuineIntel.bin < "$img/intel-ucode.img"
""")
    offset = 0
    matches = []
    while offset < len(microcode):
        version, rev, _, cpu, _, _, flags, _, size = struct.unpack_from("<9I", microcode, offset)
        size = size or 2048
        if version != 1 or offset + size > len(microcode):
            raise ValueError("Intel microcode header")
        if cpu == 0xb06d1 and flags & 0x80:
            matches.append((rev, microcode[offset:offset + size]))
        offset += size
    revision, blob = max(matches)
    print("Intel microcode", hex(revision))
    (DIST / "GenuineIntel.bin").write_bytes(blob)
    (DIST / "firmware.tar").write_bytes(fw)


def sync():
    sources = {"src/" + p.name: p for p in SRC.iterdir() if p.is_file()}
    sources.update({"src/process.py": Path("external/m51/process.py"),
                    "src/tone.h": Path("external/m8/tone.h"),
                    "firmware.tar": (DIST / "firmware.tar").read_bytes(),
                    "GenuineIntel.bin": (DIST / "GenuineIntel.bin").read_bytes()})
    remote.ssh(remote.inside("mkdir -p m10; tar -xf - -C m10"), input=archive(sources))


def build():
    sync()
    remote.ssh(remote.inside("set -e; for part in kernel network graphics audio; do bash m10/src/$part.sh; done"))
    package()


def package():
    remote.ssh(f"cd {BASE} && bash m10/src/package.sh")


def export():
    for name in ("SHA256SUMS", "audit.json", "kernel.config", "buildroot.efi", "root.tar.zst"):
        with (DIST / name).open("wb") as out:
            remote.ssh(f"cat {BASE}/m10/images/{name}", stdout=out)
    verify()


def verify(directory=DIST, extra=()):
    hashes = {}
    for line in (directory / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split()
        hashes[name] = digest
    if set(hashes) != {"buildroot.efi", "root.tar.zst", "audit.json", "kernel.config", *extra}:
        raise ValueError("Unexpected export")
    for name, digest in hashes.items():
        with (directory / name).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError(name)
        print(name, digest)


def install(mode, directory=DIST, extra=()):
    verify(directory, extra)
    tmp = live("mktemp -d /tmp/m10.XXXXXXXX").decode().strip()
    if not tmp.startswith("/tmp/m10.") or not tmp[9:].isalnum():
        raise ValueError(tmp)
    files = {name: SRC / name for name in ("install.sh", "probe.sh", "network-install.sh")}
    files["operator.pub"] = Path("../bestnix/hosts/operator.pub")
    subprocess.run([*LIVE, f"cd {tmp} && tar -xf -"], input=archive(files), check=True)
    for name in ("SHA256SUMS", "buildroot.efi", "root.tar.zst", "audit.json", "kernel.config", *extra):
        with (directory / name).open("rb") as f:
            subprocess.run([*LIVE, f"cat > {tmp}/{name}"], stdin=f, check=True)
    subprocess.run([*LIVE, f"cd {tmp} && bash install.sh {mode}"], check=True)
    key = live(f"cat {tmp}/host.pub")
    (DIST / "known_hosts").write_bytes(b"192.168.50.120 " + key)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["probe", "build", "export", "install", "update", "test"])
    action = parser.parse_args().action
    DIST.mkdir(parents=True, exist_ok=True)
    if action in ("install", "update"):
        install(action)
    elif action == "test":
        runpy.run_path(str(SRC / "test.py"), run_name="__main__")
    else:
        globals()[action]()
