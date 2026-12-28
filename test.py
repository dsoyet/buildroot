import os
import hashlib
import json
import re
import tempfile
import subprocess
import sys
import threading
import time
from pathlib import Path

if sys.platform != "win32":
    sys.exit("Run this test on Windows with WHPX.")
images = Path(__file__).resolve().parent
editor = sys.argv[1:] == ["m3"]
desktop = editor or sys.argv[1:] == ["m22"]
m2 = desktop or sys.argv[1:] == ["m2"]
m1 = sys.argv[1:] != ["m0"]
qemu = str(images.parent / "winq/bin/bin/qemu-system-x86_64.exe") if m2 else None
if editor:
    qemu = str(images.parent / "m23/winq/bin/bin/qemu-system-x86_64.exe")
    os.environ["M22_NATIVE_WSI"] = "1"
if not qemu:
    prefix = subprocess.check_output(
        ["pwsh", "-NoProfile", "-Command", "scoop prefix qemu"], text=True
    ).strip()
    qemu = str(Path(prefix) / "qemu-system-x86_64.exe")
cmd = [
    qemu, "-accel", "whpx", "-m", "256M", "-nographic",
    "-monitor", "none", "-nic", "user,model=virtio-net-pci,restrict=on",
    "-no-reboot", "-snapshot",
    "-kernel", str(images / "bzImage"),
    "-drive", "file=rootfs.ext2,format=raw,if=virtio",
    "-append", "rootwait root=/dev/vda console=ttyS0",
]
if m1:
    (images / "report.txt").unlink(missing_ok=True)
    # Restricted slirp omits IPv4 router and DNS options from the DHCP lease.
    cmd[cmd.index("-nic") + 1] = "user,model=virtio-net-pci,ipv6=off"
    audit = json.loads((images / "audit.json").read_text())
    with (images / "rootfs.ext2").open("rb") as f:
        if audit["errors"] or hashlib.file_digest(f, "sha256").hexdigest() != audit["sha256"]:
            sys.exit("Target audit failed or image mismatch")
    with (images / "bzImage").open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != audit["kernel_sha256"]:
            sys.exit("Kernel mismatch")
    script = (images / "check.nu").read_bytes()
    if m2:
        import gpu
        script += b"\n" + (images / ("desktop.nu" if desktop else "gpu.nu")).read_bytes()
        if desktop and os.environ.get("M22_NATIVE_WSI") == "1":
            script = script.replace(b" '-E' 'MESA_VK_WSI_DEBUG=sw'", b"")
        if editor:
            script = script.replace(b"^systemctl stop niri", (images / "editor.nu").read_bytes() + b"\n^systemctl stop niri")
    drive = tempfile.NamedTemporaryFile(dir=images, delete=False)
    with drive:
        drive.write(script + b" " * (-len(script) % 512))
    cmd.extend(["-drive", f"file={Path(drive.name).name},format=raw,if=virtio,readonly=on"])
    cmd[cmd.index("-append")+1] += " net.ifnames=0 systemd.show_status=false"

if m2:
    port, result = gpu.configure(cmd, images, desktop)
    if editor:
        cmd[cmd.index("1024M")] = "4096M"
        result["editor"] = True
    if desktop:
        result["animated_probe"] = b"PROBE_ANIMATE=1" in script
        result["wsi"] = "default" if os.environ.get("M22_NATIVE_WSI") == "1" else "wl_shm"
    (images / "gpu.json").write_text(json.dumps(result, indent=2))

with (images / "boot.log").open("wb") as log, subprocess.Popen(
    cmd, cwd=images, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
) as vm:
    timer = threading.Timer(360 if editor else 180, vm.kill)
    timer.start()

    def expect(marker):
        data = bytearray()
        while not data.endswith(marker):
            byte = vm.stdout.read(1)
            if not byte:
                raise RuntimeError(f"Missing {marker!r}, see boot.log")
            log.write(byte)
            if byte == b"\n":
                log.flush()
            data.extend(byte)
            if m2 and byte == b"\n" and b"failed to initialize venus renderer" in data:
                result["initialization_errors"] = [s for s in data.decode(errors="replace").splitlines()
                    if "virglrenderer" in s or "failed to initialize venus renderer" in s]
                (images / "gpu.json").write_text(json.dumps(result, indent=2))
                raise RuntimeError("Host Venus renderer initialization failed. See gpu.json and boot.log")
            if m1 and (data.endswith(b"\x1b]133;D;1\x1b\\") or
                       (b"Error: nu::" in data[-600:] and data.endswith(b"\n") and b"\n" in data.split(b"Error: nu::")[-1].rstrip())):
                raise RuntimeError("Nushell check failed, see boot.log")
            if data.endswith(b"\x1b[6n"):
                vm.stdin.write(b"\x1b[1;1R")
                vm.stdin.flush()

    def send(line):
        # Pace UART input to avoid dropped characters under WHPX.
        for byte in line + b"\n":
            vm.stdin.write(bytes([byte]))
            vm.stdin.flush()
            time.sleep(0.04)

    try:
        expect(b"login: ")
        send(b"root")
        if m1:
            expect(b"\x1b[6n")
            time.sleep(0.3)
            send(b"source /dev/vdb")
            expect(b"Hello, Buildroot!\r\n")
            expect(b"M1-PASS\r\n")
            if desktop:
                import desktop as session
                session.verify(vm, expect, images, port, result)
            elif m2:
                gpu.verify(vm, expect, images, port, result)
        else:
            expect(b"# ")
            send(b"test \"$(command -v hello)\" = /usr/bin/hello && hello && echo DONE")
            expect(b"\nHello, Buildroot!\r\nDONE\r\n")
    finally:
        timer.cancel()
        vm.kill()
        vm.wait()
        if m1:
            for attempt in range(11):
                try:
                    Path(drive.name).unlink()
                    break
                except PermissionError:
                    if attempt == 10:
                        raise
                    time.sleep(0.2)

if m1:
    boot = (images / "boot.log").read_text(encoding="utf-8", errors="replace")
    mapped = re.search(r"^Mapped: (.+)$", boot, re.M).group(1).split(",")
    if desktop:
        for libs in re.findall(r"^(?:Niri|Zed)Mapped: (.+)$", boot, re.M):
            mapped.extend(libs.split(","))
    unknown = set(mapped) - audit["elf"].keys()
    if unknown:
        sys.exit(f"Unaudited runtime libraries: {unknown}")
    build = (images / "build.txt").read_text()
    def stat(label):
        return int(re.search(label + r":\s+(\d+)", build).group(1))
    used = (stat("Block count") - stat("Free blocks")) * stat("Block size")
    summary = [build, f"Ext2 allocated bytes including metadata: {used}",
               f"Windows QEMU WHPX, 1 vCPU, {4096 if editor else 1024 if m2 else 256} MiB, snapshot. Post-login /proc/meminfo:",
               *re.findall(r"^Mem(?:Total|Free|Available):.*", boot, re.M),
               "Running services after login:",
               *re.findall(r"^\S+\.service +loaded active running.*", boot, re.M),
               "Target packages (including virtual providers):", json.dumps(audit["target"]),
               "Meson features: " + json.dumps(audit["features"]),
               "Nu built offline with --no-default-features. No plugins, clipboard, network, trash or SQLite.",
               "Linux sound, " + ("" if m2 else "DRM, ") + "Bluetooth and WLAN disabled. Inert systemd bluetooth.target units do not launch services.",
               f"Audited {len(audit['elf'])} ELF files and {len(audit['crates'])} Rust packages.",
               "BusyBox login starts Nu. ash provides /bin/sh for systemd debug and breakpoint units.",
               "util-linux supplies getty, sulogin, fsck and mount tools. kmod supplies module tools.",
               "PASS: PID 1, units, udev, journal, interactive Nu, UTF-8, files, pipeline, ps, hello, DHCP, default route and live DNS.",
               "See boot.log, packages.json and audit.json. Mapped libraries checked for PID 1, Nu and five services.",
               "Unexercised optional dynamic loading paths are not verified at runtime.",
               *[s for s in boot.splitlines() if "warning:" in s or "Failed to" in s]]
    if editor:
        summary += ["Zed Wayland project, keyboard, clipboard, save and reopen passed.",
                    "AI, telemetry, automatic updates and extension installation disabled by default.",
                    "No user bus or portal installed for Zed. Online services not tested.",
                    *re.findall(r"^.*(?:Selected GPU | ERROR | WARN |hang detected:|ms + - /storage/).*", boot, re.M)]
    if desktop:
        summary += ["M2.2 Wayland acceptance " + json.dumps(result["checks"]),
                    "Vulkan WSI transport " + result["wsi"],
                    "Window evidence " + json.dumps(result["pixels"]),
                    "The wl_shm run uses MESA_VK_WSI_DEBUG=sw only on the Venus client for CPU transfer.",
                    "Rerun with M22_NATIVE_WSI=1 to check the default DMA-BUF path separately.",
                    "Niri 26.04, no default features. Text overlays and Xwayland satellite startup removed.",
                    "Service niri.service uses desktop UID 1000, tty1, PAM user-light, libseat logind.",
                    "Test-only clients draw and window reside on read-only tools.ext2.",
                    "Niri session memory (KiB)", *re.findall(r"^VmRSS:.*", boot.split("Zed PID ")[0], re.M)]
        if editor:
            summary += ["Zed memory after first frame (KiB)",
                        *re.findall(r"^VmRSS:.*", boot.split("Zed PID ", 1)[1], re.M)]
    elif m2:
        summary += ["M2.1 GPU acceptance: " + json.dumps(result["checks"]),
                    "Acceptance disk only: kmscube, vulkaninfo, draw",
                    "Niri not built. No Niri patches."]
        baseline = images.parent / "audit.json"
        if baseline.exists():
            original = json.loads(baseline.read_text())
            if not original["features"].get("mesa"):
                added = sorted(audit["target"].keys() - original["target"].keys())
                summary.append("Additional build packages vs M1: " + json.dumps(added))
                summary.append("Added ELF files: " + json.dumps(sorted(audit["elf"].keys() - original["elf"].keys())))
    (images / "report.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")

if m2 and not result["passed"]:
    sys.exit(f"GPU acceptance failed: {result['checks']}. See gpu.json and boot.log.")
print("QEMU (WHPX) passed. Hello, Buildroot!")
