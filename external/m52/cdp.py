"""Single-boot WebGPU Canvas and native HWND checks."""
import json
from pathlib import Path
import runpy
import time


suite = Path(__file__).resolve().parents[1] / "m51"
cdp = runpy.run_path(str(suite / "cdp.py"))
graphics = runpy.run_path(str(suite / "graphics.py"))
wait, require = cdp["wait"], cdp["require"]


def verify(wire, services, vm_pid, qmp_port, output, resume, core=False):
    c = cdp["Client"](wire)
    report = {"passed": False}

    def gpu_pid():
        processes = c.call("SystemInfo.getProcessInfo")["processInfo"]
        gpu = [p["id"] for p in processes if p["type"] == "GPU"]
        require(len(gpu) == 1, processes)
        return gpu[0]

    try:
        report["version"] = c.call("Browser.getVersion")
        report["command"] = c.call("Browser.getBrowserCommandLine")["arguments"]
        report["system"] = system = c.call("SystemInfo.getInfo")["gpu"]
        report["gpu_pid"] = gpu_pid()
        report["adapters"] = graphics["adapters"]()
        target = c.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        c.session = c.call("Target.attachToTarget", dict(targetId=target, flatten=True))["sessionId"]
        c.call("Target.activateTarget", {"targetId": target})
        c.navigate("file:///tmp/m51.html")

        # Start with the failing M5.1 import. Neither HTTPS nor a prior WebGL
        # context is needed to reproduce it. The moving triangle is sampled
        # directly from QEMU's visible client area with BitBlt.
        for mode in ("canvas", "compute", "webgl2"):
            report[mode] = c.evaluate(f"({graphics['PROBE']})('{mode}')")
            if mode != "compute":
                time.sleep(0.5)
                graphics["observe"](vm_pid, output, mode, lambda: c.evaluate("frameStats"),
                                    report, screen=True)
                final = c.evaluate("stopProbe()")
                require(not final["errors"], final)

        c.navigate("chrome://gpu/")
        wait(lambda: c.evaluate("window.gpuPagePopulated && !!browserBridge.gpuInfo?.dawnInfo?.length"),
             "Dawn adapter list")
        report["dawn"] = c.evaluate("browserBridge.gpuInfo.dawnInfo.filter(s => s.includes(' backend - '))")
        canvas, gl = report["canvas"], report["webgl2"]
        info = canvas["info"]
        require(not info["isFallbackAdapter"] and info == report["compute"]["info"]
                and not graphics["SOFTWARE"].search(str(info)), info)
        require(info["vendor"] and any("Vulkan backend - Virtio-GPU Venus" in line
                    and name in line and info["vendor"].lower() in name.lower()
                    for line in report["dawn"] for name in canvas["active"]), report["dawn"])
        require("virgl" in gl["renderer"].lower() and not graphics["SOFTWARE"].search(gl["renderer"])
                and any(name in gl["renderer"] for name in gl["active"]), gl["renderer"])
        require(system["auxAttributes"]["sandboxed"] and all(
            system["featureStatus"].get(key) in ("enabled", "enabled_on")
            for key in ("gpu_compositing", "webgl", "webgpu")), system["featureStatus"])
        c.page("Network.enable")
        public = "https://example.com/"
        c.navigate(public)
        report["https"] = c.response(public)
        require(report["https"]["securityState"] == "secure" and
                c.evaluate("isSecureContext && document.title.includes('Example Domain')"), report["https"])
        c.call("Target.closeTarget", {"targetId": target})
        report["gpu_pid_after"] = gpu_pid()
        require(report["gpu_pid"] == report["gpu_pid_after"], "GPU process restarted")
        report["passed"] = True
    except Exception as exc:
        report["error"] = repr(exc)
    finally:
        (output / "cdp.json").write_text(json.dumps(report, indent=2))
        # Allow the guest to flush the browser journal even after an import crash.
        c.call("Browser.close")
    return report.get("error")

def window(pid):
    """Require exactly one visible top-level window belonging to this QEMU."""
    import ctypes as ct
    from ctypes import wintypes as w

    user = ct.windll.user32
    require(user.SetThreadDpiAwarenessContext(ct.c_void_p(-4)), "DPI context")
    windows = {}

    @ct.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def visit(hwnd, _):
        owner = w.DWORD()
        user.GetWindowThreadProcessId(hwnd, ct.byref(owner))
        if owner.value == pid and user.IsWindowVisible(hwnd):
            name = ct.create_unicode_buffer(256)
            user.GetClassNameW(hwnd, name, len(name))
            windows[hwnd] = name.value
        return True

    user.EnumWindows(visit, 0)
    require(list(windows.values()) == ["WINQ-Vulkan"], windows)
    return next(iter(windows))


def resize_click(pid, hwnd, output):
    import ctypes as ct
    from ctypes import wintypes as w
    import subprocess

    require(window(pid) == hwnd, "Niri changed HWND")
    user = ct.windll.user32
    rect = w.RECT()
    user.GetWindowRect(hwnd, ct.byref(rect))
    width, height = rect.right - rect.left, rect.bottom - rect.top
    require(user.SetWindowPos(hwnd, 0, 0, 0, width-128, height-80, 0x16), "resize")
    time.sleep(0.3)
    # Exercise the native window procedure, including PS/2 button forwarding.
    for message, state in [(0x201, 1), (0x202, 0)]:
        require(user.PostMessageW(hwnd, message, state, 100 << 16 | 100), "mouse")
        time.sleep(0.08)
    user.GetClientRect(hwnd, ct.byref(rect))
    require(user.SetWindowPos(hwnd, 0, 0, 0, width, height, 0x16), "restore")
    modules = json.loads(subprocess.check_output([
        "pwsh", "-NoProfile", "-Command",
        f"(Get-Process -Id {pid}).Modules.ModuleName | ConvertTo-Json -AsArray"
    ], timeout=10))
    names = {name.lower() for name in modules}
    require({"libvirglrenderer-1.dll", "winhvplatform.dll", "vulkan-1.dll", "opengl32.dll"} <= names
            and not any("sdl" in name for name in names), modules)
    (output / "window.json").write_text(json.dumps({
        "hwnd": hwnd, "resized": [rect.right, rect.bottom], "modules": modules,
    }, indent=2))


def reopen(pid, hwnd):
    import ctypes as ct

    require(window(pid) == hwnd, "Chromium changed HWND")
    for key, scan, up in [(18, 56, False), (114, 61, False), (114, 61, True), (18, 56, True)]:
        flags = (scan << 16) | 1 | (0xc0000000 if up else 0)
        require(ct.windll.user32.PostMessageW(hwnd, 0x105 if up else 0x104, key, flags), "Alt+F3")
        time.sleep(0.06)


def verify_display(path, hwnd):
    import re

    display = path.with_name("display.log").read_text(errors="replace")
    swaps = re.findall(r"winq-vk: HWND=([\da-fA-F]+) swap=(\d+x\d+)", display)
    require({int(h, 16) for h, _ in swaps} == {hwnd}, swaps)
    resized = json.loads(path.with_name("window.json").read_text())["resized"]
    require("x".join(map(str, resized)) in [size for _, size in swaps]
            and "shared GL image" in display, swaps)
    serial = path.read_text(errors="replace")
    require("Received signal" not in serial and "GPU process exited" not in serial, "GPU crash")
    buffers = re.findall(r"linux_buffer_params_v1[@#]\d+\.create_immed\(new id wl_buffer[@#](\d+)", serial)
    attached = re.findall(r"wl_surface[@#]\d+\.attach\(wl_buffer[@#](\d+)", serial)
    require(set(buffers) & set(attached), "No Wayland DMA-BUF attached")
    print("M5.2 passed. HWND", hex(hwnd), "swaps", swaps, "DMA-BUF", sorted(set(buffers) & set(attached)))
