import os
import shutil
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
m52 = sys.argv[1:] == ["m52"]
m51 = m52 or sys.argv[1:] == ["m51"]
core = m52 or (m51 and os.environ.get("M51_EXTENDED") != "1")
m4 = m51 or sys.argv[1:] == ["m4"]
editor = m4 or sys.argv[1:] == ["m3"]
desktop = editor or sys.argv[1:] == ["m22"]
m2 = desktop or sys.argv[1:] == ["m2"]
m1 = sys.argv[1:] != ["m0"]
dist = next(path for path in (images, *images.parents) if path.name == "dist")
qemu = str(dist / "tools/winq-11.2.0/qemu-system-x86_64.exe")
if m52:
    qemu = str(dist / "tools/winq-v27-native-min/qemu-system-x86_64.exe")
    for key in ("WINQ_BLOB_GL", "WINQ_BLOB_VK", "WINQ_SAMPLE", "M2_GL_ONLY"):
        os.environ.pop(key, None)
    (images / "renderer.log").unlink(missing_ok=True)
    os.environ.update(VIRGL_LOG_LEVEL="debug", VIRGL_LOG_FILE=str(images / "renderer.log"))
if desktop:
    os.environ.setdefault("M22_NATIVE_WSI", "1")
if editor:
    os.environ["M22_NATIVE_WSI"] = "1"
cmd = [
    qemu, "-accel", "whpx", "-cpu", "host", "-m", "256M", "-nographic",
    "-monitor", "none", "-nic", "user,model=virtio-net-pci,restrict=on",
    "-snapshot",
    "-kernel", str(images / "bzImage"),
    "-drive", "file=rootfs.ext2,format=raw,if=virtio",
    "-append", "rootwait root=/dev/vda console=ttyS0",
]
audit = json.loads((images / "audit.json").read_text())
with (images / "rootfs.ext2").open("rb") as f:
    if not audit["audited_files"] or audit["errors"] or hashlib.file_digest(f, "sha256").hexdigest() != audit["sha256"]:
        sys.exit("Target audit failed or image mismatch")
with (images / "bzImage").open("rb") as f:
    if not (images / "bzImage").stat().st_size or hashlib.file_digest(f, "sha256").hexdigest() != audit["kernel_sha256"]:
        sys.exit("Kernel mismatch")
if m1:
    (images / "report.txt").unlink(missing_ok=True)
    # Restricted slirp omits IPv4 router and DNS options from the DHCP lease.
    cmd[cmd.index("-nic") + 1] = "user,model=virtio-net-pci,ipv6=off"
    script = (images / "check.nu").read_bytes()
    if not m2:
        # A local serial test account exists only on the disposable M1 snapshot.
        script += b"""'serialtest::1001:1001::/tmp:/usr/bin/nu' | save --append --raw /etc/passwd
exit
"""
    if m2:
        import gpu
        script += b"\n" + (images / ("desktop.nu" if desktop else "gpu.nu")).read_bytes()
        if m51:
            script = script.replace(b"^/tmp/tools/draw --list",
                b"^/tmp/tools/interop\nrequire ($env.LAST_EXIT_CODE == 0) 'Vulkan capabilities'\n"
                b"^/tmp/tools/draw --list")
        if desktop and os.environ.get("M22_NATIVE_WSI") == "1":
            script = script.replace(b" '-E' 'MESA_VK_WSI_DEBUG=sw'", b"")
        if editor and not core:
            editor_script = (images / "editor.nu").read_text()
            if m4:
                import bridge
                # Only the first snapshot needs an empty layout and explicit editor processes.
                script = script.replace(b"^systemctl start niri", b"^sed -i '/^spawn-at-startup /d' /etc/niri.kdl\n    ^systemctl start niri")
                server = bridge.start()
                setup = (images / "setup.nu").read_text()
                for file in ("project.nu", "term.nu", "remote.nu"):
                    setup = json.dumps((images / file).read_text(), ensure_ascii=False) + f" | save /tmp/{file}\n" + setup
                setup = setup.replace("BUILD_PORT", str(server.server_port)).replace("HOST_EPOCH", str(int(time.time())))
                editor_script = setup + editor_script[editor_script.index("let project"):editor_script.index("^systemd-run")] + editor_script[editor_script.index("for phase"):]
                editor_script = editor_script.replace("    print $'($phase)-SAVED'", (images / "interaction.nu").read_text() + "\n    print $'($phase)-SAVED'")
                editor_script = editor_script.replace("-E HOME=/home/desktop /usr/bin/zed", "-E HOME=/home/desktop -E SHELL=/usr/bin/nu -E LANG=C.UTF-8 /usr/bin/zed")
                editor_script += "\ndesktop-run 'nu -n /tmp/remote.nu'\ndesktop-run 'mv -f /home/desktop/original.json /home/desktop/.config/zed/settings.json; rm /home/desktop/request /home/desktop/response'\n^sync\n"
            script = script.replace(b"^systemctl stop niri", editor_script.encode() + b"\n^systemctl stop niri")
    drive = tempfile.NamedTemporaryFile(dir=images, delete=False)
    with drive:
        drive.write(script + b" " * (-len(script) % 512))
    cmd.extend(["-drive", f"file={Path(drive.name).name},format=raw,if=virtio,readonly=on"])
    cmd[cmd.index("-append")+1] += " net.ifnames=0 systemd.show_status=false"

if m2:
    port, result = gpu.configure(cmd, images, desktop)
    if m52:
        cmd[cmd.index("whpx")] = "whpx,kernel-irqchip=off"
        cmd[cmd.index("-display")+1] = "win32-vulkan"
        cmd.extend(["-d", "guest_errors", "-D", "display.log"])
    if editor:
        cmd[cmd.index("1024M")] = "8192M" if m51 else "4096M"
        result["editor"] = True
        if m4:
            result["m4"] = True
            shutil.copyfile(images / "empty-home.ext4", images / "test-home.ext4")
            cmd.remove("-snapshot")
            cmd[cmd.index("file=rootfs.ext2,format=raw,if=virtio")] += ",snapshot=on"
            cmd.extend(["-drive", "file=test-home.ext4,format=raw,if=virtio"])
    if desktop:
        result["animated_probe"] = b"PROBE_ANIMATE=1" in script
        result["wsi"] = "default" if os.environ.get("M22_NATIVE_WSI") == "1" else "wl_shm"
    (images / "gpu.json").write_text(json.dumps(result, indent=2))

timings = {}
failures = []
boots = ["boot.log", "resume.log"] if m4 else ["boot.log"]
if m51:
    import runpy
    import socket
    from concurrent.futures import ThreadPoolExecutor

    boots = ["core.log"] if core else [*boots, "browser-resume.log"]
    suite = dist.parent / "external/m51"
    cdp = runpy.run_path(str((suite.parent / "m52" if m52 else suite) / "cdp.py"))
    inspect_browser = runpy.run_path(str(suite / "process.py"))["verify"]

for logfile in boots:
    browser_boot = m51 and logfile != "boot.log"
    restore = logfile == "browser-resume.log"
    command = cmd.copy()
    cdp_wire = None
    if logfile != "boot.log":
        session_script = suite / "core.nu" if core else images / "resume.nu"
        script = (images / "check.nu").read_bytes() + b"\n" + session_script.read_bytes()
        if m52:
            script += b"\n" + (suite.parent / "m52/input.nu").read_bytes()
        if browser_boot:
            if not restore:
                services = [] if m52 else runpy.run_path(str(suite / "web.py"))["start"](images)
            # Only QEMU connects back. Close this ephemeral listener before Chromium starts.
            listener = socket.socket()
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            listener.settimeout(10)
            cdp_port = listener.getsockname()[1]
            command = [arg.replace("xres=640,yres=480", "xres=1280,yres=800") for arg in command]
            command.extend(["-smp", "4", "-device", "virtio-serial-pci,id=devtools",
                            "-chardev", f"socket,id=pipe,host=127.0.0.1,port={cdp_port},server=off",
                            "-device", "virtserialport,bus=devtools.0,nr=1,chardev=pipe,name=cdp"])
            script += b"\n" + (suite / "process.nu").read_bytes()
            script += b"\n" + (suite / "browser.nu").read_bytes().replace(
                b"M51_RESTORE", b"true" if restore or m52 else b"false").replace(
                b"M51_CORE", b"true" if core else b"false")
            if m52:
                script = script.replace(b"--unit=m51-browser ", b"--unit=m51-browser -E WAYLAND_DEBUG=client ")
                script = script.replace(b"lines | first 180", b"""lines | where {|line|
    $line =~ 'linux_buffer_params_v1.*(add|create)|wl_surface.*attach|Received signal|GPU process exited|ERROR:|FATAL:|^#'
} | first 180""")
        Path(drive.name).write_bytes(script + b" " * (-len(script) % 512))
    path = images / logfile
    if path.exists():
        path.rename(images / f"{path.stem}-{time.time_ns()}.log")
    start = time.monotonic()
    with (images / logfile).open("wb") as log, subprocess.Popen(
        command, cwd=images, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    ) as vm:
        timer = threading.Timer(540 if browser_boot else 360 if editor else 180, vm.kill)
        timer.start()

        def expect(marker):
            data = bytearray()
            while not data.endswith(marker):
                byte = vm.stdout.read(1)
                if not byte:
                    raise RuntimeError(f"Missing {marker!r}, see {logfile}")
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
                    raise RuntimeError(f"Nushell check failed, see {logfile}")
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
            if browser_boot:
                with listener:
                    cdp_wire, _ = listener.accept()
            expect(b"login: ")
            if m52:
                hwnd = cdp["window"](vm.pid)
            timings[logfile] = time.monotonic() - start
            print(logfile, "cold login", timings[logfile], flush=True)
            send(b"root")
            if m1:
                expect(b"\x1b[6n")
                time.sleep(0.3)
                send(b"source /dev/vdb")
                expect(b"Hello, Buildroot!\r\n")
                expect(b"M1-PASS\r\n")
                if logfile != "boot.log":
                    expect(b"SESSION-READY\r\n" if core else b"PERSISTENCE-PASS\r\n")
                    if m52:
                        expect(b"MOUSE-READY\r\n")
                        cdp["resize_click"](vm.pid, hwnd, images)
                        expect(b"MOUSE-PASS\r\n")
                    if browser_boot:
                        expect(b"BROWSER-READY\r\n")
                        # Continue draining serial diagnostics during the GPU and CDP checks.
                        with ThreadPoolExecutor(max_workers=1) as pool:
                            checks = pool.submit(cdp["verify"], cdp_wire, services, vm.pid,
                                                 port, images, restore, core)
                            checks.add_done_callback(lambda job: vm.kill() if job.exception() else None)
                            try:
                                expect(b"BROWSER-EXIT\r\n")
                            finally:
                                failure = checks.result()
                                if failure:
                                    failures.append(failure)
                        log.flush()
                        try:
                            inspect_browser(path, gpu=not restore and not core)
                        except RuntimeError as exc:
                            failures.append(str(exc))
                        if restore or m52:
                            expect(b"SHORTCUT-READY\r\n")
                            if m52:
                                cdp["reopen"](vm.pid, hwnd)
                            else:
                                with cdp["keyboard"](port) as press:
                                    press("alt", "f3")
                            expect(b"SHORTCUT-PASS\r\n")
                elif not m2:
                    expect(b"login: ")
                    send(b"serialtest")
                    expect(b"\x1b[6n")
                    time.sleep(0.3)
                    send(b"open --raw /proc/self/status")
                    expect(b"Uid:\t1001\t1001\t1001\t1001")
                    expect(b"\x1b[6n")
                    time.sleep(0.3)
                    send(b"sh -c hello")
                    expect(b"Hello, Buildroot!")
                    expect(b"\x1b[6n")
                    time.sleep(0.3)
                    send(b"exit")
                    expect(b"login: ")
                    send(b"root")
                elif desktop:
                    import desktop as session
                    session.verify(vm, expect, images, port, result)
                elif m2:
                    gpu.verify(vm, expect, images, port, result)
            else:
                expect(b"# ")
                send(b"cat /proc/1/maps /proc/$$/maps")
                expect(b"# ")
                send(b"test \"$(command -v hello)\" = /usr/bin/hello && hello && echo DONE")
                expect(b"\nHello, Buildroot!\r\nDONE\r\n")
            if m1:
                expect(b"\x1b[6n")
                time.sleep(0.3)
                if logfile == "boot.log":
                    start = time.monotonic()
                    send(b"systemctl reboot")
                    expect(b"login: ")
                    timings["reboot"] = time.monotonic() - start
                    print("restart login", timings["reboot"], flush=True)
                    send(b"root")
                    expect(b"\x1b[6n")
                    time.sleep(0.3)
                    send(b"systemctl is-system-running --wait")
                    expect(b"running\r\n")
                    expect(b"\x1b[6n")
                    time.sleep(0.3)
                send(b"systemctl poweroff")
            else:
                start = time.monotonic()
                send(b"reboot")
                expect(b"login: ")
                timings["reboot"] = time.monotonic() - start
                send(b"root")
                expect(b"# ")
                send(b"poweroff")
            tail = vm.stdout.read()
            log.write(tail)
            if vm.wait() or b"Power down" not in tail:
                raise RuntimeError("Unclean shutdown")
        finally:
            if m4 and logfile == "boot.log":
                server.shutdown()
                server.server_close()
            if browser_boot:
                if cdp_wire is not None:
                    cdp_wire.close()
                if core or restore or sys.exc_info()[0]:
                    for service in services:
                        service.shutdown()
                        service.server_close()
            timer.cancel()
            vm.kill()
            vm.wait()
            if m1 and (logfile == boots[-1] or sys.exc_info()[0]):
                for attempt in range(11):
                    try:
                        Path(drive.name).unlink()
                        break
                    except PermissionError:
                        if attempt == 10:
                            raise
                        time.sleep(0.2)

(images / "login-seconds.json").write_text(json.dumps(timings, indent=2))
if failures:
    sys.exit(f"Browser acceptance failed: {failures}")
if m52:
    cdp["verify_display"](path, hwnd)
    result.update(passed=True, device=command[command.index("-device")+1],
                  display="win32-vulkan", hwnd=hwnd, image=audit["sha256"])
    (images / "gpu.json").write_text(json.dumps(result, indent=2))
    sys.exit(0)
if core:
    print("M5.1 core passed. Extended checks not run.")
    sys.exit(0)
boot = (images / "boot.log").read_text(encoding="utf-8", errors="replace")
if not m1:
    mapped = set(re.findall(r"^.*\s(/[^\s]+\.so\S*)$", boot, re.M))
    if not mapped or mapped - audit["elf"].keys():
        sys.exit(f"Unexpected M0 mappings: {mapped}")
    (images / "report.txt").write_text((images / "build.txt").read_text()
        + f"WHPX -cpu host login seconds: {timings}\nPID 1 and ash libraries: {sorted(mapped)}\n"
        + "Serial login, hello, reboot and poweroff passed.\n")
else:
    mapped = re.search(r"^Mapped: (.+)$", boot, re.M).group(1).split(",")
    if desktop:
        for libs in re.findall(r"^(?:Niri|Zed|ACP)Mapped: (.+)$", boot, re.M):
            mapped.extend(libs.split(","))
    unknown = set(mapped) - audit["elf"].keys()
    if unknown:
        sys.exit(f"Unaudited runtime libraries: {unknown}")
    build = (images / "build.txt").read_text()
    def stat(label):
        return int(re.search(label + r":\s+(\d+)", build).group(1))
    used = (stat("Block count") - stat("Free blocks")) * stat("Block size")
    summary = [build, f"WHPX -cpu host login seconds: {timings}", f"Ext2 allocated bytes including metadata: {used}",
               f"Windows QEMU WHPX, 1 vCPU, {8192 if m51 else 4096 if editor else 1024 if m2 else 256} MiB, snapshot. Post-login /proc/meminfo:",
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
                    "Codex ACP v1 authentication required, Nu terminal, Git, TLS, bubblewrap, remote SDK and reboot passed." if m4 else
                    "AI, telemetry, automatic updates and extension installation disabled by default.",
                    "No user bus or portal installed for Zed. Model service not tested.",
                    *re.findall(r"^.*(?:Selected GPU | ERROR | WARN |hang detected:|ms + - /storage/).*", boot, re.M)]
    if desktop:
        summary += ["M2.2 Wayland acceptance " + json.dumps(result["checks"]),
                    "Vulkan WSI transport " + result["wsi"],
                    "Window evidence " + json.dumps(result["pixels"]),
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
    if m4:
        sizes = audit["regular_file_bytes_by_package"]
        summary += [
            f"{'M5.1' if m51 else 'M4'} MiB: kernel {(images / 'bzImage').stat().st_size / 2**20:.2f}, ext2 used {used / 2**20:.2f}",
            "File lengths (bytes; hard links counted per path): " + json.dumps(sizes),
            f"Zed action to unauthenticated ACP reply including polling: {result['auth_required_seconds']:.3f} s",
            *re.findall(r"^(?:Idle busy percent|VmRSS|ACPMapped):.*", boot, re.M),
            "User volume survived a new WHPX boot. See resume.log.",
            "No credentials supplied. Model latency, authenticated sessions and agent actions unverified.",
        ]
    if m51:
        starts = {}
        for name in boots[1:]:
            serial = (images / name).read_text(errors="replace")
            starts[name] = int(re.search(r"BROWSER-START-MS (\d+)", serial)[1])
        (images / "browser-start-ms.json").write_text(json.dumps(starts, indent=2))
        summary += [
            "Browser boots: 4 vCPUs, 8192 MiB, 1280x800, WHPX, SDL, default DMA-BUF.",
            "Chromium launch to focused Niri window, ms including polling: "
            f"{starts['resume.log']} first, {starts['browser-resume.log']} after guest restart.",
            "CDP, HTTP, TLS, WebSocket, WebAssembly, download, clipboard and Alt+F3 passed.",
            "Homepage, cookie, local storage, IndexedDB and downloaded bytes survived a new boot.",
            "See cdp.json, cdp-resume.json, graphics.json and *-processes.json.",
        ]
    (images / "report.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")

if m2 and not result["passed"]:
    sys.exit(f"GPU acceptance failed: {result['checks']}. See gpu.json and boot.log.")
print("QEMU (WHPX) passed. Hello, Buildroot!")
