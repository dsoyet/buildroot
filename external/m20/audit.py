"""Measure the packed UKI payload. Run baseline on CS64 and final checks on the worker."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import stat
import struct
import subprocess
import sys

BINUTILS = "ar as ld nm objcopy objdump ranlib readelf size strings strip".split()
RUST = "cargo rustc rustdoc rustup rustup-init".split()


def component(path):
    # Used for reporting and rejecting unexpected payloads, never deletion.
    name = path.rsplit("/", 1)[-1]
    if path.startswith("/usr/bin/"):
        if name in RUST:
            return name
        if name in BINUTILS:
            return "binutils"
        if name in {"gcc", "cc", "g++", "c++", "cpp"} or name.startswith("x86_64-buildroot-linux-gnu-"):
            return "gcc_drivers"
    if path.startswith("/usr/lib/libLLVM.so.") and "-rust-" in path:
        return "rust_llvm"
    if name.startswith(("clang", "libclang", "llvm-", "libLLVM")) or "/include/llvm/" in path:
        return "llvm_dev"
    if path.startswith("/usr/lib/librustc_driver-"):
        return "rustc"
    if path == "/usr/lib/rustlib" or path.startswith("/usr/lib/rustlib/"):
        return "rust_lld" if "/bin/" in path else "rust_std"
    if name in ("ld.lld", "rust-lld"):
        return "rust_lld"
    if path.startswith("/usr/libexec/gcc/"):
        return "cc1plus" if name == "cc1plus" else "cc1" if name == "cc1" else "gcc_helpers"
    if path.startswith(("/usr/lib/libmpc.", "/usr/lib/libmpfr.", "/usr/lib/libgmp.")):
        return "gcc_helpers"
    if "/include/" in path or "/include-fixed/" in path:
        return "headers"
    if path.endswith(".a"):
        return "static_archives"
    if path.endswith(".o"):
        return "crt"
    if path in {"/usr/lib/libc.so", "/usr/lib/libm.so", "/usr/lib/libgcc_s.so"}:
        return "link_scripts"
    if "pkgconf" in path or path.startswith("/usr/share/wayland"):
        return "build_metadata"
    if path.startswith(("/usr/lib/firmware/", "/usr/lib/modules/")):
        return "drivers_firmware"
    return "system"


def inventory(sizes):
    dirs = Counter()
    groups = Counter(llvm_dev=0, rust_lld=0, rust_llvm=0)
    for path, size in sizes.items():
        groups[component(path)] += size
        parent = path.rsplit("/", 1)[0]
        dirs["/".join(parent.split("/")[:3 if parent.startswith("/usr/") else 2]) or "/"] += size
    return dict(payload_bytes=sum(sizes.values()), directory_bytes=dirs, component_bytes=groups,
                gcc_binutils_bytes=sum(groups[k] for k in
                                       ("gcc_drivers", "cc1", "cc1plus", "gcc_helpers", "binutils")),
                rust_bytes=sum(groups[k] for k in (*RUST, "rust_std", "rust_lld", "rust_llvm")),
                llvm_dev_bytes=groups["llvm_dev"] + groups["rust_lld"])


def measure(path, profile, expected=None):
    with path.open("rb") as file:
        header = file.read(4096)
        table = struct.unpack_from("<I", header, 60)[0] + 24 + 240
        sections = {}
        for i in range(11):
            name, size, _, _, offset = struct.unpack_from("<8s4I", header, table + i * 40)
            sections[name.rstrip(b"\0")] = (size, offset)
        kernel_size, kernel = sections[b".linux"]
        file.seek(kernel)
        kernel_hash = hashlib.sha256(file.read(kernel_size)).hexdigest()
        size, offset = sections[b".initrd"]
        microcode = 0x14200 if profile == "ux" else 0
        file.seek(offset + microcode)
        frame = file.read(size - microcode)
    return dict(profile=profile, uki_bytes=path.stat().st_size, kernel_bytes=kernel_size,
                kernel_sha256=kernel_hash, microcode_bytes=microcode, initrd_bytes=size,
                **archive(frame, expected))


def archive(frame, expected):
    if sys.version_info >= (3, 14):
        from compression import zstd
        data = zstd.decompress(frame)
    else:
        data = subprocess.check_output(["zstd", "-dc"], input=frame)
    pos = 0
    sizes = {}
    names = set()
    while True:
        h = data[pos:pos + 110]
        if not h.startswith(b"070701"):
            raise ValueError("Invalid newc header")
        end = pos + 110 + int(h[94:102], 16)
        name = data[pos + 110:end - 1].decode()
        if name == "TRAILER!!!":
            break
        names.add("/" + name)
        length = int(h[54:62], 16)
        if stat.S_ISREG(int(h[14:22], 16)):
            sizes["/" + name] = length
        pos = ((end + 3) & ~3) + ((length + 3) & ~3)
    if expected in ("saved", "m21-saved", "m22-saved"):
        marker = "/etc/m20-saved" if expected == "saved" else "/etc/" + expected
        if (marker not in names or "/home/share" not in names
                or any(name.startswith("/home/share/") for name in names)):
            raise ValueError("Invalid os save persistence boundary")
        if expected != "saved":
            check_runtime(names)
        print({"saved": "M20-T11-PASS", "m21-saved": "M21-T10-PASS", "m22-saved": "M22-T16-PASS"}[expected])
    elif expected is not None and names != expected:
        raise ValueError(f"Packed inventory differs from audited tree: {sorted(names ^ expected)[:10]}")
    return dict(zstd_bytes=len(frame), newc_bytes=len(data), **inventory(sizes))


def baseline(profile, stage="m20"):
    previous = {"m20": "m19", "m21": "m20", "m22": "m21"}[stage]
    base = Path("dist") / previous / profile
    out = Path("dist") / stage / profile
    out.mkdir(parents=True, exist_ok=True)
    sums = dict(line.split()[::-1] for line in (base / "SHA256SUMS").read_text().splitlines())
    inputs = ["audit.json", "buildroot.efi"]
    if stage in ("m21", "m22"):
        inputs.append("native-sdk.cpio.zst")
    for name in inputs:
        with (base / name).open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != sums[name]:
                raise ValueError(f"Invalid {previous} baseline {name}")
    report = json.loads((base / "audit.json").read_text())
    stats = measure(base / "buildroot.efi", profile)
    stats.update(sha256=sums["buildroot.efi"], home_sdk_bytes=0, elf=report["elf"])
    if stage in ("m21", "m22"):
        sdk = report["sdk"]
        if sdk["sha256"] != sums["native-sdk.cpio.zst"]:
            raise ValueError(f"Unexpected {previous} SDK")
        stats.update(home_sdk_bytes=sdk["payload_bytes"], sdk_zstd_bytes=sdk["zstd_bytes"],
                     sdk_sha256=sdk["sha256"])
        # Record every consumer of the compiler runtimes, including rustdoc
        # in the old Home SDK. No retained binary may depend on either.
        consumers = {}
        for tree in (report, sdk):
            for field in ("elf", "library_strings"):
                for name, refs in tree[field].items():
                    deps = [lib for lib in refs if lib.startswith(("libLLVM", "librustc_driver"))]
                    if deps:
                        consumers.setdefault(name, set()).update(deps)
                        if component(name) not in ("rustc", "rust_lld", "rustdoc"):
                            raise ValueError(f"Shared compiler runtime required by {name}")
        stats["compiler_runtime_references"] = {name: sorted(libs) for name, libs in consumers.items()}
    (out / "baseline.json").write_text(json.dumps(stats, indent=2, sort_keys=True) + "\n")
    print({key: value for key, value in stats.items() if key != "elf"})


def check_runtime(names, m21=True):
    allowed = {"system", "drivers_firmware"}
    if not m21:
        allowed.update(("rustc", "cargo", "rust_std", "rust_llvm", "rust_lld"))
    for name in names:
        if (component(name) not in allowed
                or name.endswith(("/cmake", "/ninja", "/make", "/gdb", "/native-sdk.cpio.zst"))):
            raise ValueError(f"Unexpected development file in UKI: {name}")


def external(profile):
    import re
    import tomllib
    out = Path("m19/images")
    path = out / "audit.json"
    report = json.loads(path.read_text())
    names = set((out / "files.txt").read_text().splitlines())
    names = {name for name in names if not name.startswith("/dev/")}
    check_runtime(names)
    if names.intersection({"/usr/bin/sdk-init", "/usr/lib/native-sdk.sha256"}):
        raise ValueError("Unexpected system SDK pin")
    (out / "files.txt").write_text("".join(name + "\n" for name in sorted(names)))
    current = measure(out / "buildroot.efi", profile, names)
    old = Path("m19/baseline.json")
    if old.exists():
        before = json.loads(old.read_text())
        if before["profile"] != profile or before["kernel_sha256"] != current["kernel_sha256"]:
            raise ValueError("Incorrect M21 baseline")
        report["m21"] = before
    cross = tomllib.loads(Path("m19/src/m22/cross.toml").read_text())["cross"]
    log = (out / "build.log").read_text()
    built = sorted(set(re.findall(r"^>>> (\S+) .* Building$", log, re.M)))
    if ("BR2_TOOLCHAIN_EXTERNAL=y" not in (out / "build.config").read_text().splitlines()
            or cross["sha256"] not in log or "busybox" not in built
            or any(re.search(r"gcc|binutils|rust|llvm|glibc", p) for p in built)):
        raise ValueError(f"Unexpected Buildroot build history: {built}")
    if report["sha256"]["/usr/bin/busybox"] != hashlib.sha256(Path("cross/target/usr/bin/busybox").read_bytes()).hexdigest():
        raise ValueError("Stale BusyBox")
    report.update(m22=current, cross=cross, buildroot_built=built)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


def package(profile):
    m21 = Path("m19/src/m21").is_dir()
    stage, previous = ("m21", "m20") if m21 else ("m20", "m19")
    sdk = Path("m19/sdk")
    out = Path("m19/images")
    subprocess.run([sys.executable, "-B", "m19/src/audit.py", profile, sdk], check=True)
    path = out / "audit.json"
    report = json.loads(path.read_text())
    names = (out / "files.txt").read_text().splitlines()
    native = [name.removeprefix("/sdk") for name in names if name.startswith("/sdk/")]
    # tree.rs leaves /dev empty and emits the attribute table in both
    # archives. The SDK installer consumes this table during unpacking.
    root = [name for name in names if not name.startswith(("/sdk/", "/dev/"))]
    if "/usr/bin/sdk-init" not in root:
        raise ValueError("Missing SDK initializer")
    for name in ("cc", "gcc", "g++", "pkg-config", *BINUTILS):
        if "/usr/bin/" + name not in native:
            raise ValueError(f"Missing SDK tool {name}")
    check_runtime(root, m21)
    if m21:
        for name in native:
            if component(name).startswith(("rust", "llvm")) or component(name) == "cargo":
                raise ValueError(f"Unexpected compiler component in SDK: {name}")
    (out / "files.txt").write_text("".join(name + "\n" for name in root))
    frame = (out / "native-sdk.cpio.zst").read_bytes()
    digest = hashlib.sha256(frame).hexdigest()
    if Path("m19/root/usr/lib/native-sdk.sha256").read_text().strip() != digest:
        raise ValueError("SDK digest does not match UKI")
    target = report["target"]
    moved = "gcc binutils gmp mpc mpfr pkgconf libcap ffmpeg vulkan-headers vulkan-sdk wayland-protocols libpthread-stubs"
    report["sdk"] = dict(sha256=digest, files=native, **archive(frame, set(native) | {"/.m19-xattrs"}),
                         packages={key: target.pop(key) for key in moved.split()})
    target.update(os=stage.upper(), gcc_runtime="15.3.0")
    if not m21:
        target["llvm_runtime"] = "23.1 (rustc)"
    for field in ("elf", "library_strings"):
        items = report[field]
        report["sdk"][field] = {name[4:]: items.pop(name) for name in list(items) if name.startswith("/sdk/")}
    report[stage] = current = measure(out / "buildroot.efi", profile, set(root))
    current["home_sdk_bytes"] = report["sdk"]["payload_bytes"]
    if m21:
        current["sdk_zstd_bytes"] = len(frame)
    old = Path("m19/baseline.json")
    if old.exists():
        report[previous] = before = json.loads(old.read_text())
        if (before["profile"] != profile or before["kernel_sha256"] != current["kernel_sha256"]
                or current["uki_bytes"] >= before["uki_bytes"]):
            raise ValueError(f"Incorrect {previous} baseline or no UKI reduction")
        changes = {key: current[key] - before[key] for key in current if key.endswith("_bytes")
                   and isinstance(current[key], int)}
        for key in ("directory_bytes", "component_bytes"):
            changes[key] = {k: current[key].get(k, 0) - before[key].get(k, 0)
                            for k in current[key].keys() | before[key].keys()}
        report["delta_bytes"] = changes
    print(current)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    if sys.argv[1] == "baseline":
        baseline(*sys.argv[2:])
    elif sys.argv[1] == "saved":
        measure(Path(sys.argv[2]), "qemu", "m21-saved" if sys.argv[3:] == ["m21"] else "saved")
    elif Path("m19/src/m22/cross.sh").is_file():
        external(sys.argv[1])
    else:
        package(sys.argv[1])
