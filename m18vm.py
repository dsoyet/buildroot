"""Disposable WHPX disks and an EDK II file-path boot entry. Never opens a host device."""
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import threading
import time
import uuid


def variables(template, output):
    # EFI authenticated variable store in the pinned, empty OVMF VARS file.
    buf = bytearray(template.read_bytes())
    pos = 100
    guid = uuid.UUID("8be4df61-93ca-11d2-aa0d-00e098032b8c").bytes_le

    def wide(s):
        return (s + "\0").encode("utf-16-le")

    def add(name, value):
        nonlocal pos
        key = wide(name)
        record = struct.pack("<HBBI28xII16s", 0x55AA, 0x3F, 0, 7, len(key), len(value), guid) + key + value
        if buf[pos:pos+len(record)] != b"\xff"*len(record):
            raise ValueError("Expected blank VM firmware store")
        buf[pos:pos+len(record)] = record
        pos = (pos + len(record) + 3) & ~3

    path = wide(r"\EFI\Linux\buildroot.efi")
    device = struct.pack("<BBH", 4, 4, len(path)+4) + path + b"\x7f\xff\x04\x00"
    add("Boot0018", struct.pack("<IH", 1, len(device)) + wide("Buildroot") + device)
    add("BootOrder", b"\x18\0")
    output.write_bytes(buf)


def disks(out, work):
    from compression import zstd
    from pyfatfs.PyFat import PyFat
    from pyfatfs.PyFatFS import PyFatFS

    esp = work / "esp.raw"
    size = 2 << 30
    with esp.open("xb") as file:
        file.seek(446)
        file.write(struct.pack("<B3xB3xII", 0x80, 0xef, 2048, size // 512))
        file.seek(510)
        file.write(b"\x55\xaa")
    fs = PyFat(offset=1 << 20)
    fs.mkfs(str(esp), fat_type=32, size=size, label="M18ESP")
    fs.close()
    with PyFatFS(str(esp), offset=1 << 20) as fs:
        fs.makedirs("EFI/Linux")
        fs.writebytes("EFI/Linux/buildroot.efi", (out / "buildroot.efi").read_bytes())
    with zstd.open(out / "data.ext4.zst") as data, (work / "data.raw").open("xb") as dest:
        shutil.copyfileobj(data, dest, 1 << 20)


def command(work, data, gui):
    base = next(d for d in [Path("dist"), Path("../buildroot/dist")] if (d / "tools/winq-v27-native-min/qemu-system-x86_64.exe").exists()).resolve()
    fw = base / "winq/bin/bin/share"
    variables(fw / "edk2-i386-vars.fd", work / "vars.fd")
    args = [
        base / "tools/winq-v27-native-min/qemu-system-x86_64.exe",
        "-accel", "whpx,kernel-irqchip=off", "-cpu", "host", "-smp", "4",
        "-machine", "q35", "-m", "16384M", "-monitor", "none", "-serial", "stdio",
        "-no-reboot", "-nic", "user,model=virtio-net-pci,ipv6=off",
        "-drive", f"if=pflash,format=raw,readonly=on,file={fw / 'edk2-x86_64-code.fd'}",
        "-drive", "if=pflash,format=raw,file=vars.fd",
        "-drive", "file=esp.raw,format=raw,if=none,id=esp",
        "-device", "virtio-blk-pci,drive=esp,serial=m18-esp",
    ]
    if data:
        args += ["-drive", "file=data.raw,format=raw,if=virtio"]
    if gui:
        args += ["-display", "win32-vulkan", "-vga", "none", "-device",
                 "virtio-vga-gl,blob=on,hostmem=1G,venus=on,xres=1280,yres=800",
                 "-audiodev", "dsound,id=snd,out.frequency=48000", "-device", "ich9-intel-hda",
                 "-device", "hda-output,audiodev=snd"]
    else:
        args += ["-display", "none"]
    return args


def boot(work, name, data, gui, script, timeout=180):
    start = time.monotonic()
    raw = (script + "\nexit\n").encode()
    (work / "test.raw").write_bytes(raw + b" " * (-len(raw) % 512))
    args = command(work, data, gui) + ["-drive", "file=test.raw,format=raw,if=virtio,readonly=on"]
    if name == "update":
        args += ["-drive", "file=../update.efi,format=raw,if=virtio,readonly=on"]
    with (work / (name + ".log")).open("wb") as log, subprocess.Popen(
        args, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, bufsize=0
    ) as vm:
        timer = threading.Timer(timeout, vm.kill)
        timer.start()
        buf = bytearray()
        try:
            sent = False
            while chunk := vm.stdout.read(4096):
                log.write(chunk)
                log.flush()
                buf.extend(chunk)
                if not sent and b"# " in buf and b"BusyBox v" in buf:
                    sent = True
                    print(f"{name}: shell {time.monotonic()-start:.1f}s", flush=True)
                    for byte in (b"exec sh /dev/vdc\n" if data else b"exec sh /dev/vdb\n"):
                        vm.stdin.write(bytes([byte]))
                        time.sleep(0.05)
            if vm.wait() or b"\nM18-OK\r" not in buf:
                raise RuntimeError(f"Check {log.name}")
        finally:
            timer.cancel()
            if vm.poll() is None:
                vm.kill()





def launch(out, test):
    from tempfile import mkdtemp
    from m18 import worker
    import ux

    for line in (out / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split()
        with (out / name).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError(f"Check {name}")
    if not test:
        work = out / "run"
        if not work.exists():
            work.mkdir()
            disks(out, work)
        subprocess.run(command(work, True, True), cwd=work, check=True)
        return

    work = Path(mkdtemp(prefix="test-", dir=out))
    print("Disposable VM:", work, flush=True)
    disks(out, work)
    # Build a second generic UKI with a synthetic version and a single system file.
    revision = hashlib.sha1(b"M18 synthetic update\n").hexdigest()
    original = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    worker(f"""test "$(cat m18/built)" = "qemu {original}"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -a m18/root/. "$stage/"
echo {revision} >"$stage/usr/lib/m18-version"
echo update >"$stage/etc/m18-test"
rm -f m18/images/update.efi
m18/image build m18/input/buildroot.efi qemu {revision} "$stage" m18/images/update.efi
cd m18/images
sha256sum update.efi > update.sha256""")
    for name in ("update.efi", "update.sha256"):
        ux.fetch("m18/images/" + name, out / name)
    checksum = (out / "update.sha256").read_text().split()[0]
    with (out / "update.efi").open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != checksum:
            raise ValueError("Corrupt synthetic update")
    src = Path("external/m18")
    for phase in ("save", "desktop", "update", "rollback", "previous"):
        script = f"phase={phase}\noriginal={original}\nrevision={revision}\nchecksum={checksum}\n"
        if phase == "desktop":
            script += "cat >/tmp/dev-test.sh <<'DEVTEST'\n" + (src / "dev-test.sh").read_text() + "\nDEVTEST\n"
        boot(work, phase, phase != "save", phase in ("desktop", "rollback"),
             script + (src / "test.sh").read_text())
    print("M18 acceptance passed")
