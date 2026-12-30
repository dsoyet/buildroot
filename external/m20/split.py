"""Split the M19 development overlay out of a disposable, assembled system."""
from pathlib import Path
import re
import subprocess
import sys


TARGET = "x86_64-buildroot-linux-gnu"
RUST = Path("usr/lib/rustlib/x86_64-unknown-linux-gnu")


def split(root, sdk):
    # Use the exact overlay from dev.sh, not patterns over the whole OS.
    dev = root.parent / "dev"
    sdk.mkdir()
    for path in sorted(dev.rglob("*"), reverse=True):
        name = path.relative_to(dev)
        src = root / name
        if not path.is_symlink() and path.is_dir():
            if not any(src.iterdir()):
                src.rmdir()
            continue
        if (str(name) in {"usr/bin/rustc", "usr/bin/cargo"}
                or name.match("usr/lib/librustc_driver-*.so")
                or name.match("usr/lib/libLLVM.so.*")
                or RUST in name.parents):
            continue
        # Keep runtime aliases usable by dlopen. Supply linker aliases below.
        if name.match("usr/lib/*.so") and path.is_symlink():
            continue
        dest = sdk / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        src.rename(dest)

    # The original GCC drivers and ld all discover <prefix>/<target>/sysroot
    # when it exists. Their own $ORIGIN paths locate the compiler libraries.
    usr = sdk / "usr"
    # The M2 SDK retained its builder's absolute RUNPATH on cc1plus alone.
    cc1plus, = (usr / "libexec/gcc" / TARGET).glob("*/cc1plus")
    subprocess.run(["patchelf", "--set-rpath", "$ORIGIN/../../../../lib", cc1plus], check=True)
    for tool in ("gcc", "g++", "cpp"):
        driver = usr / "bin" / tool
        driver.unlink()  # discard M19's fixed --sysroot=/ wrapper
        driver.symlink_to(f"{TARGET}-{tool}")
    sysroot = usr / TARGET / "sysroot"
    (sysroot / "usr").mkdir(parents=True)
    for part in ("include", "lib"):
        (sysroot / "usr" / part).symlink_to("../../../" + part)
    for tree in (sdk, sysroot):
        (tree / "usr/lib64").symlink_to("lib")
        (tree / "lib64").symlink_to("usr/lib")
        (tree / "lib").symlink_to("usr/lib")

    # glibc's linker scripts reference the interpreter and versioned DSOs.
    # Bind to the running OS instead of shipping another copy of its ABI.
    lib = root / "usr/lib"
    # GNU ld also resolves the transitive DT_NEEDED closure in its sysroot
    # (e.g. libwayland-client.so needs libffi.so.8).
    pending = {p.name for p in lib.glob("*.so") if p.is_symlink()}
    pending.update(["ld-linux-x86-64.so.2", "libc.so.6", "libm.so.6", "libmvec.so.1", "libgcc_s.so.1"])
    seen = set()
    while pending:
        soname = pending.pop()
        seen.add(soname)
        if not (lib / soname).is_file():
            raise ValueError(f"Missing target runtime: {soname}")
        (usr / "lib" / soname).symlink_to("/usr/lib/" + soname)
        meta = subprocess.check_output(["/usr/bin/readelf", "-Wd", lib / soname], text=True)
        pending.update(set(re.findall(r"\(NEEDED\).*?\[([^/\]]+)\]", meta)) - seen)
    # Scripts found via -L may be outside ld's canonical sysroot. Resolve
    # libc_nonshared.a and the runtime links via the same SDK library search.
    for name in ("libc.so", "libm.so"):
        script = usr / "lib" / name
        script.write_text(script.read_text().replace("/usr/lib64/", "").replace("/lib64/", ""))

    # Rust 1.100 checks its own sysroot for the self-contained linker,
    # even with ld.lld on PATH. Let rustdoc use the same sysroot contents.
    (usr / "lib/rustlib").symlink_to("/usr/lib/rustlib")
    (usr / "bin/ld.lld").symlink_to(Path("/") / RUST / "bin/gcc-ld/ld.lld")

    (usr / "bin/pkgconf").write_text("""#!/bin/sh
set -eu
sdk=$(cd "$(dirname "$0")/../.." && pwd -P)
export PKG_CONFIG_LIBDIR="${PKG_CONFIG_LIBDIR-$sdk/usr/lib/pkgconfig:$sdk/usr/share/pkgconfig}"
export PKG_CONFIG_SYSROOT_DIR="${PKG_CONFIG_SYSROOT_DIR-$sdk}"
exec "$sdk/usr/libexec/pkgconf" "$@"
""")


if __name__ == "__main__":
    split(*map(Path, sys.argv[1:]))
