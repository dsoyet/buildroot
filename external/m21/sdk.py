"""Repack the verified M20 GCC SDK without its old Rust integration."""
import hashlib
from pathlib import Path
import subprocess
import sys


def reuse(root, sdk):
    # Both M20 profiles shipped the same archive. Never modify its source tree.
    archive = Path("../m20/m19/images/native-sdk.cpio.zst").read_bytes()
    if hashlib.sha256(archive).hexdigest() != "0a186dda6399e55a93567e8e8350cf38d3315fb2032c034a016b6c779d628cf5":
        raise ValueError("Unexpected M20 SDK")
    sdk.mkdir()
    data = subprocess.check_output(["zstd", "-dc"], input=archive)
    # sdk-pack regenerates the reserved newc attributes entry.
    subprocess.run(
        ["/usr/bin/cpio", "-id", "--quiet", "--no-preserve-owner", "--nonmatching",
         ".m19-xattrs", "usr/bin/rustdoc", "usr/lib/rustlib", "usr/bin/ld.lld"],
        cwd=sdk, input=data, check=True,
    )
    subprocess.run(["sha256sum", "-c", "-"], cwd=root,
                   input=(sdk / "ABI.SHA256").read_bytes(), check=True)

    # Recreate the six runtime aliases M20 kept from the development overlay.
    # No compiler inputs or second runtime need to be staged in the UKI.
    syslib = Path("m51/host/x86_64-buildroot-linux-gnu/sysroot/usr/lib")
    for name in ("stdc++", "atomic", "resolv", "asound", "va", "va-drm"):
        link = root / f"usr/lib/lib{name}.so"
        target = (f"{link.name}.2" if name in ("asound", "va", "va-drm")
                  else (syslib / link.name).readlink())
        if not link.is_symlink():
            link.symlink_to(target)
        if link.readlink() != Path(target) or not link.is_file():
            raise ValueError(f"Unexpected runtime alias: {link}")


if __name__ == "__main__":
    reuse(*map(Path, sys.argv[1:]))
