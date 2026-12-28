"""Build the Alpha 10 renderer with a process-local UCRT64 toolchain."""

from pathlib import Path
import hashlib
import re
import os
import shutil
import subprocess
import sys
import tarfile

root = Path("dist/m23").resolve()
bin_dir = root / "ucrt64/bin"
src = root / "vr"
renderer_repo = "https://github.com/dsoyet/winq-emu-virglrenderer.git"
renderer_rev = "f6b2373b275eb7554d5ede1b898df338920066b3"
qemu_repo = "https://github.com/dsoyet/winq-emu-qemu.git"
qemu_rev = "67fc0008da2d6d8816f8cf347456423d42dc98bc"
dll = "libvirglrenderer-1.dll"


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def toolchain():
    for line in Path("m23.sha256").read_text().splitlines():
        digest, name = line.split()
        archive = root / name
        if not archive.exists():
            run(
                "curl.exe",
                "--retry",
                "2",
                "-fsSL",
                "--remove-on-error",
                "https://repo.msys2.org/mingw/ucrt64/" + name,
                "-o",
                archive,
            )
        if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
            sys.exit(f"Invalid MSYS2 package: {name}")
        stamp = root / digest
        if not stamp.exists():
            with tarfile.open(archive) as package:
                for item in package:
                    if item.name.startswith("ucrt64/") and (
                        item.isfile() or item.islnk()
                    ):
                        package.extract(item, root, filter="data")
            stamp.touch()
    os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ["PATH"]
    os.environ["CC"] = "gcc"
    os.environ["PKG_CONFIG_PATH"] = str(root / "ucrt64/lib/pkgconfig")


def pinned_source(path, repo, revision, git_options=()):
    git = ["git", *git_options]
    if not path.exists():
        run(*git, "clone", "--branch", "m23", "--single-branch", repo, path)
        run(*git, "checkout", "--detach", revision, cwd=path)
    actual = subprocess.check_output(
        [*git, "rev-parse", "HEAD"], cwd=path, text=True
    ).strip()
    if actual != revision:
        sys.exit(f"Unexpected {path.name} revision: {actual}; expected {revision}")
    if subprocess.check_output([*git, "diff", "HEAD"], cwd=path):
        sys.exit(f"Modified tracked files in {path}")


def build():
    pinned_source(src, renderer_repo, renderer_rev)
    build_dir = root / "gccbuild"
    run(
        "meson",
        "setup",
        build_dir,
        src,
        "-Dvenus=true",
        "-Dvideo=true",
        "-Dtests=false",
        "-Dcheck-gl-errors=true",
    )
    run("ninja", "-C", build_dir, "-j12")
    dest = root / "winq/bin/bin"
    shutil.copytree(
        "dist/winq/bin/bin",
        dest,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(dll),
    )
    shutil.copyfile(build_dir / "src" / dll, dest / dll)
    run(dest / "qemu-system-x86_64.exe", "--version")
    print(hashlib.sha256((dest / dll).read_bytes()).hexdigest())


def host():
    q = root / "qemu"
    pinned_source(q, qemu_repo, qemu_rev, ("-c", "core.autocrlf=false"))
    prefix = root / "ucrt64"
    headers = prefix / "include/virgl"
    headers.mkdir(exist_ok=True)
    for f in (src / "src").glob("virglrenderer*.h"):
        shutil.copy(f, headers)
    build_dir = root / "gccbuild"
    shutil.copy(build_dir / "src/virgl-version.h", headers)
    shutil.copy(build_dir / "src/libvirglrenderer.dll.a", prefix / "lib")
    shutil.copy(build_dir / "src" / dll, bin_dir)
    pc = (build_dir / "meson-private/virglrenderer.pc").read_text()
    (prefix / "lib/pkgconfig/virglrenderer.pc").write_text(
        re.sub("^prefix=.*", "prefix=" + prefix.as_posix(), pc)
    )
    os.environ.update(MSYSTEM="UCRT64", PYTHONDONTWRITEBYTECODE="1")
    shell = 'set -e; cd dist/m23; export PATH="$PWD/ucrt64/bin:$PATH"; mkdir -p qbuild; cd qbuild; '
    if not (root / "qbuild/build.ninja").exists():
        run(
            "bash",
            "-c",
            shell
            + "../qemu/configure --cc=gcc --cxx=g++ --target-list=x86_64-softmmu --enable-whpx --enable-opengl --enable-virglrenderer --enable-slirp --enable-sdl --disable-docs --disable-plugins --disable-werror --disable-gtk --disable-tools --disable-guest-agent --disable-tcg --disable-debug-info",
        )
    run("bash", "-c", shell + "ninja -j16 qemu-system-x86_64.exe")
    u = root / "ucrt64/bin"
    dest = root / "host/bin/bin"
    dest.mkdir(exist_ok=True, parents=True)
    shutil.copytree("dist/winq/bin/bin/share", dest / "share", dirs_exist_ok=True)
    done = set()

    def deploy(f):
        if f.name.lower() in done:
            return
        done.add(f.name.lower())
        shutil.copyfile(f, dest / f.name)
        info = subprocess.check_output(
            [u / "objdump.exe", "-p", f], text=True, errors="replace"
        )
        for dll in re.findall(r"DLL Name: (\S+)", info):
            dep = u / dll
            if dll.lower() == "libvirglrenderer-1.dll":
                dep = root / "gccbuild/src" / dll
            if dep.exists():
                deploy(dep)

    deploy(root / "qbuild/qemu-system-x86_64.exe")
    deploy(u / "SDL3.dll")
    run(dest / "qemu-system-x86_64.exe", "--version")


root.mkdir(parents=True, exist_ok=True)
toolchain()
if sys.argv[1:] == ["probe"]:
    for stage in ("vert", "frag"):
        if not (root / f"{stage}.h").exists():
            run(
                "smolvm",
                "machine",
                "cp",
                f"buildroot:/storage/brhello/m22/probe/{stage}.h",
                root / f"{stage}.h",
            )
    run(
        "gcc",
        "-O2",
        "-I",
        root,
        "external/probe/draw.c",
        "-lvulkan-1",
        "-o",
        root / "draw-m23.exe",
    )
    run(
        "gcc",
        "-O2",
        "-DWSI",
        "-I",
        root,
        "external/probe/draw.c",
        "-lvulkan-1",
        "-o",
        root / "window-m23.exe",
    )
    run(
        "g++",
        "-static",
        "-O2",
        "m23-d3d.cpp",
        "-ld3d11",
        "-ld3d12",
        "-ldxgi",
        "-ld3dcompiler",
        "-o",
        root / "d3d-m23.exe",
    )
elif sys.argv[1:] == ["host"]:
    host()
else:
    build()
