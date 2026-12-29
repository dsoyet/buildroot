"""Windows graphics adapters and per-QEMU engine activity."""
import ctypes as c
from concurrent.futures import ThreadPoolExecutor
import json
import os
import hashlib
from pathlib import Path
import re
import socket
import subprocess
import time
import uuid


def adapters():
    class Desc(c.Structure):
        _fields_ = [("name", c.c_wchar * 128), ("ids", c.c_uint * 4),
                    ("sizes", c.c_size_t * 3), ("luid", c.c_uint * 2)]

    def method(obj, index, *args):
        addr = c.cast(obj, c.POINTER(c.POINTER(c.c_void_p)))[0][index]
        return c.WINFUNCTYPE(c.c_long, c.c_void_p, *args)(addr)

    factory = c.c_void_p()
    iid = uuid.UUID("7b7166ec-21c7-44ae-b21a-c9ae321ae369").bytes_le
    c.OleDLL("dxgi").CreateDXGIFactory(iid, c.byref(factory))
    devices = {}
    adapter = c.c_void_p()
    while method(factory, 7, c.c_uint, c.c_void_p)(factory, len(devices), c.byref(adapter)) == 0:
        desc = Desc()
        if method(adapter, 8, c.c_void_p)(adapter, c.byref(desc)):
            raise RuntimeError("DXGI GetDesc failed")
        devices["0x%08x_0x%08x" % tuple(reversed(desc.luid))] = desc.name
        method(adapter, 2)(adapter)
    method(factory, 2)(factory)
    return devices


def sample(pid):
    command = rf"""
    $ErrorActionPreference='Stop'
    (Get-Counter '\GPU Engine(pid_{pid}_*)\Utilization Percentage').CounterSamples |
        Where-Object {{ $_.InstanceName -like 'pid_{pid}_*' -and $_.CookedValue -gt 0 }} |
        Select-Object InstanceName,CookedValue | ConvertTo-Json -AsArray
    """
    return json.loads(subprocess.check_output(
        ["pwsh", "-NoProfile", "-Command", command], timeout=15, text=True) or "[]")

def configure(cmd, images, desktop=False):
    version = subprocess.check_output([cmd[0], "--version"], text=True).splitlines()[0]
    if "version 11.2.0 (winq-11.2)" not in version:
        raise RuntimeError(version)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    cmd[cmd.index("256M")] = "1024M"
    cmd.remove("-nographic")
    diagnostic = os.environ.get("M2_GL_ONLY") == "1"
    device = "virtio-vga-gl,blob=on,hostmem=1G,venus=off" if diagnostic else "virtio-vga-gl,blob=on,hostmem=1G,venus=on"
    if desktop:
        device += ",xres=640,yres=480"
    cmd.extend(["-machine", "q35", "-serial", "stdio", "-vga", "none",
                "-device", device,
                "-display", "sdl,gl=on", "-qmp", f"tcp:127.0.0.1:{port},server=on,wait=off",
                "-drive", "file=tools.ext2,format=raw,if=virtio,readonly=on"])
    for name in ["cube.ppm", "gpu.json"]:
        (images / name).unlink(missing_ok=True)
    dll = Path(cmd[0]).with_name("libvirglrenderer-1.dll")
    caps = {}
    with os.add_dll_directory(str(dll.parent)):
        lib = c.CDLL(str(dll))
        for index in (1, 2, 4):
            v, size = c.c_uint(), c.c_uint()
            lib.virgl_renderer_get_cap_set(index, c.byref(v), c.byref(size))
            caps[index] = {"max_version": v.value, "max_size": size.value}
    return port, {"qemu": version, "device": device, "adapters": adapters(), "passed": False,
                  "dll": str(dll), "sha256": hashlib.sha256(dll.read_bytes()).hexdigest(),
                  "standalone_caps": caps}


def capture(port):
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
        stream = sock.makefile("rb")
        assert "QMP" in json.loads(stream.readline())
        for request in [{"execute": "qmp_capabilities"},
                        {"execute": "screendump", "arguments": {"filename": "cube.ppm"}}]:
            sock.sendall(json.dumps(request).encode() + b"\n")
            while True:
                msg = json.loads(stream.readline())
                if "error" in msg:
                    raise RuntimeError(msg)
                if "return" in msg:
                    break


def verify(vm, expect, images, port, result):
    path = images / "gpu.json"
    def save():
        path.write_text(json.dumps(result, indent=2))
    save()
    try:
        expect(b"GL-BEGIN\r\n")
        def screenshot():
            time.sleep(1)
            try:
                capture(port)
            except Exception as exc:
                result["qmp_error"] = str(exc)
                capture_window(vm.pid, images / "cube.ppm")
        with ThreadPoolExecutor(2) as pool:
            shot = pool.submit(screenshot)
            gl = pool.submit(sample, vm.pid)
            expect(b"VK-BEGIN\r\n")
            vk = pool.submit(sample, vm.pid)
            expect(b"INTEL-BEGIN\r\n")
            intel = pool.submit(sample, vm.pid)
            expect(b"GPU-END\r\n")
            shot.result()
            result["intel"] = intel.result()
            result["gl"], result["vk"] = gl.result(), vk.result()
        boot = (images / "boot.log").read_text(errors="replace")
        loaded = sorted(set(re.findall(r"calling init: (/\S+)", boot)))
        result["loaded"] = loaded
        audit = json.loads((images / "audit.json").read_text())
        def canonical(name):
            for _ in range(16):
                parts = name.split("/")
                for i in range(2, len(parts)+1):
                    prefix = "/".join(parts[:i])
                    if prefix in audit["links"]:
                        import posixpath
                        name = posixpath.normpath(posixpath.join(posixpath.dirname(prefix),
                            audit["links"][prefix], *parts[i:]))
                        break
                else:
                    return name
            raise ValueError(name)
        result["unknown"] = sorted({canonical(name) for name in loaded} - audit["elf"].keys())
        result["initialization_errors"] = [line for line in boot.splitlines() if
            "failed to initialize venus" in line or "Render server support" in line
            or "timed out waiting for cap set" in line or "vkEnumeratePhysicalDevices failed" in line]
        result["guest_caps"] = re.findall(r"cap set [0-9]+: id .*", boot)
        result["details"] = re.findall(r"^.*(?:renderer:|version:|driverName|driverID|deviceName|apiVersion|driverInfo|center=|EXIT=).*", boot, re.M)
        ppm = images / "cube.ppm"
        pixels = ppm.read_bytes().split(b"\n", 3)[-1] if ppm.exists() else b""
        def active(phase):
            return [name for luid, name in result["adapters"].items()
                    if "Basic Render" not in name and any(luid in row["InstanceName"]
                    and "engtype_3d" in row["InstanceName"] for row in result[phase])]
        result["gl_gpu"] = active("gl") if "GL-EXIT=0" in boot else []
        result["vk_gpu"] = active("vk") if "VENUS-DRAW-PASS" in boot else []
        result["intel_gpu"] = active("intel")
        intel_log = boot.split("INTEL-BEGIN", 1)[1]
        result["checks"] = {
            "intel_hardware": any("Intel" in name for name in result["intel_gpu"])
                and "GPU Virtio-GPU Venus (Intel" in intel_log and "VENUS-DRAW-PASS" in intel_log,
            "runtime": bool(loaded) and not result["unknown"],
            "scanout": sum(abs(r-b) > 40 for r,b in zip(pixels[::3],pixels[2::3])) > 1000,
            "virgl": bool(re.search(r"Rendered [1-9]\d* frames", boot)) and bool(re.search('renderer: "virgl', boot, re.I)) and "GL-EXIT=0" in boot,
            "venus": "INFO-EXIT=0" in boot and "VENUS-DRAW-PASS" in boot,
            "gl_hardware": any(name in boot for name in result["gl_gpu"]),
            "vk_hardware": any("GPU Virtio-GPU Venus (" + name + ") driver venus " in boot for name in result["vk_gpu"])}
        result["passed"] = all(result["checks"].values()) and "venus=on" in result["device"]

    finally:
        save()

def capture_window(pid, path, *, live=False, screen=False):
    # Accelerated SDL scanouts can lack a QMP software surface.
    from ctypes import wintypes as w
    user, gdi = c.windll.user32, c.windll.gdi32
    user.SetThreadDpiAwarenessContext(c.c_void_p(-4))
    handles = []

    @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def visit(hwnd, _):
        owner = w.DWORD()
        user.GetWindowThreadProcessId(hwnd, c.byref(owner))
        if owner.value == pid and user.IsWindowVisible(hwnd):
            rect = w.RECT()
            user.GetClientRect(hwnd, c.byref(rect))
            handles.append((rect.right * rect.bottom, hwnd, rect.right, rect.bottom))
        return True

    user.EnumWindows(visit, 0)
    _, hwnd, width, height = max(handles)
    # Vulkan swapchains can leave the window DC with a stale redirected
    # bitmap. Sample the composited desktop at the physical client origin.
    origin = w.POINT()
    if screen:
        if not live or not user.ClientToScreen(hwnd, c.byref(origin)):
            raise RuntimeError("Missing live display origin")
        for x in (0, width // 2, width - 1):
            for y in (0, height // 2, height - 1):
                if user.WindowFromPoint(w.POINT(origin.x+x, origin.y+y)) != hwnd:
                    raise RuntimeError("QEMU display obscured")
        hwnd = None
    dc = user.GetDC(hwnd)
    dest = gdi.CreateCompatibleDC(dc)
    bitmap = gdi.CreateCompatibleBitmap(dc, width, height)
    prev = gdi.SelectObject(dest, bitmap)
    try:
        if not live:
            if not user.PrintWindow(hwnd, dest, 3):
                raise RuntimeError("PrintWindow failed")
        elif not gdi.BitBlt(dest, 0, 0, width, height, dc, origin.x, origin.y, 0x40CC0020):
            raise RuntimeError("BitBlt failed")
        gdi.SelectObject(dest, prev)
        header = (c.c_int * 10)(40, width, -height, 1 | (32 << 16))
        buf = c.create_string_buffer(width * height * 4)
        if gdi.GetDIBits(dest, bitmap, 0, height, buf, header, 0) != height:
            raise RuntimeError("GetDIBits failed")
        pixels = bytearray(width * height * 3)
        for i in range(3):
            pixels[i::3] = buf.raw[2-i::4]
        path.write_bytes(f"P6\n{width} {height}\n255\n".encode() + pixels)
    finally:
        gdi.DeleteObject(bitmap)
        gdi.DeleteDC(dest)
        user.ReleaseDC(hwnd, dc)
