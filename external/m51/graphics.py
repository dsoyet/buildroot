"""Correlate Chromium's GPU data, submitted work and actual WINQ SDL frames."""
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from pathlib import Path
import re
from statistics import median
import time

from gpu import adapters, capture_window, sample

PROBE = Path(__file__).with_name("probe.js").read_text()
SOFTWARE = re.compile(r"swiftshader|llvmpipe|lavapipe|softpipe|basic render|software rasterizer", re.I)


def triangle(path, yellow):
    """Locate a solid triangle between blue margins without assuming window position."""
    _, size, _, rgb = path.read_bytes().split(b"\n", 3)
    width, height = map(int, size.split())
    high = bytes(int(i >= 235) for i in range(256))
    low = bytes(int(i <= 20) for i in range(256))

    def mask(r, g, b):
        bits = (int.from_bytes(rgb[0::3].translate(r))
                & int.from_bytes(rgb[1::3].translate(g))
                & int.from_bytes(rgb[2::3].translate(b)))
        return bits.to_bytes(width * height)

    foreground = mask(high, high if yellow else low, low)
    background = mask(low, low, high)
    rows = []
    for i in range(0, len(foreground), width):
        line = foreground[i:i+width]
        left, right = line.find(1), line.rfind(1)
        span = right - left + 1
        if span < 12 or line.count(1) < span * 0.9:
            continue
        blue = background[i:i+width]
        if blue[:left].count(1) >= 5 and blue[right+1:].count(1) >= 5:
            rows.append((span, (left + right) / 2))
    if len(rows) < 32:
        raise RuntimeError(f"Triangle or blue background absent in {path.name}")
    quartile = len(rows) // 4
    top = median(w for w, _ in rows[:quartile])
    bottom = median(w for w, _ in rows[-quartile:])
    if bottom < 2 * top:
        raise RuntimeError(f"Triangle edges missing in {path.name}")
    return {"x": median(x for _, x in rows), "rows": len(rows), "base": bottom}


def observe(pid, output, mode, stats, report, *, screen=False):
    """Sample a single foreground animation and correlate the active adapter."""
    yellow = mode == "canvas"
    run = report[mode]
    run["host"] = frames = []
    before = stats()
    with ThreadPoolExecutor(max_workers=1) as pool:
        engines = pool.submit(sample, pid)
        for index in range(8):
            time.sleep(0.19)
            path = output / f"{mode}-{index}.ppm"
            capture_window(pid, path, live=True, screen=screen)
            frames.append({"time": time.time(), **triangle(path, yellow)})
        run["engines"] = engines.result()
    after = stats()
    run["stats"] = after
    if after["errors"] or after["frames"] <= before["frames"]:
        raise RuntimeError(f"{mode} stopped drawing")
    run["raf_fps"] = 1000 * (after["frames"] - before["frames"]) / (after["lastMs"] - before["lastMs"])
    run["distinct_positions"] = len({round(frame["x"]) for frame in frames})
    if run["distinct_positions"] < 3:
        raise RuntimeError(f"{mode} frozen in the host window")
    run["active"] = [
        name for luid, name in report["adapters"].items()
        if re.search(r"NVIDIA|Intel", name, re.I)
        and any(luid in row["InstanceName"].lower()
                and re.search("engtype_(3d|compute)", row["InstanceName"], re.I)
                and row["CookedValue"] > 0 for row in run["engines"])
    ]
    if not run["active"]:
        raise RuntimeError(f"{mode} lacks QEMU GPU engine evidence")


def check_hardware(report, core):
    if not report["system"]["auxAttributes"]["sandboxed"]:
        raise RuntimeError("GPU process is not sandboxed")
    status = report["system"]["featureStatus"]
    for key in ("gpu_compositing", "webgl", "webgpu"):
        if status.get(key) not in ("enabled", "enabled_on"):
            raise RuntimeError(f"GPU status {key}: {status.get(key)}")
    for mode in ("webgl", "webgl2"):
        renderer = report[mode]["renderer"]
        if SOFTWARE.search(renderer) or not re.search("virgl|venus", renderer, re.I):
            raise RuntimeError(f"Unexpected {mode} renderer: {renderer}")
    for stage in ("render", "compute"):
        info = report[stage]["info"]
        if info["isFallbackAdapter"] or SOFTWARE.search(str(info)):
            raise RuntimeError(f"Software WebGPU adapter: {info}")
    # Correlate the guest device with the QEMU adapter, not an inactive ICD.
    if not any("Vulkan backend" in line and "venus" in line.lower()
               and any(name in line for name in report["webgl2" if core else "canvas"]["active"])
               for line in report["dawn"]):
        raise RuntimeError("No Venus Vulkan adapter matching QEMU's active GPU")
    if not any(name in report["webgl2"]["renderer"] for name in report["webgl2"]["active"]):
        raise RuntimeError("Host GPU does not match WebGL2 renderer")


def verify(call, page, evaluate, target, session, vm_pid, output, core=False):
    report = {"adapters": adapters(), "passed": False}

    def save():
        (output / "graphics.json").write_text(json.dumps(report, indent=2))

    @contextmanager
    def other(url, window=False):
        key = call("Target.createTarget", {"url": url, "newWindow": window})["targetId"]
        try:
            sid = call("Target.attachToTarget", {"targetId": key, "flatten": True})["sessionId"]

            def run(expression):
                response = call("Runtime.evaluate", {"expression": expression,
                                "returnByValue": True, "awaitPromise": True}, sid)
                if "exceptionDetails" in response:
                    raise RuntimeError(response["exceptionDetails"])
                return response["result"].get("value")

            call("Target.activateTarget", {"targetId": key})
            for _ in range(100):
                if run("document.readyState === 'complete' && location.href !== 'about:blank'"):
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError(f"{url} failed to load")
            yield run
        finally:
            call("Target.closeTarget", {"targetId": key})
            call("Target.activateTarget", {"targetId": target})

    def screenshot(mode):
        data = page("Page.captureScreenshot", format="png")["data"]
        (output / f"{mode}.png").write_bytes(base64.b64decode(data, validate=True))
        # Use the browser's PNG decoder. This samples a CDP compositor screenshot,
        # independently of the GPU buffer readback and Win32 BitBlt captures.
        pixels = evaluate(f"""(async () => {{
            const bytes = Uint8Array.from(atob('{data}'), c => c.charCodeAt(0));
            const bitmap = await createImageBitmap(new Blob([bytes], {{type: 'image/png'}}));
            const w = bitmap.width, h = bitmap.height;
            const ctx = new OffscreenCanvas(w,h).getContext('2d');
            ctx.drawImage(bitmap, 0, 0);
            bitmap.close();
            return [[w/2,h/2],[3,3]].map(([x,y]) => [...ctx.getImageData(x,y,1,1).data]);
        }})()""")
        report[mode]["screenshot"] = pixels
        if pixels != [[255, 255 if mode == "canvas" else 0, 0, 255], [0, 0, 255, 255]]:
            raise RuntimeError(f"CDP {mode} pixel mismatch: {pixels}")

    def stats():
        return evaluate("window.frameStats")

    def probe(mode, run=evaluate):
        return run(f"({PROBE})('{mode}')")

    try:
        report["system"] = call("SystemInfo.getInfo")["gpu"]
        with other("chrome://gpu/") as run:
            # Chromium's WebUI exports browserBridge and gpuPagePopulated for tests.
            for _ in range(50):
                if run("window.gpuPagePopulated && !!browserBridge.gpuInfo?.dawnInfo?.length"):
                    break
                time.sleep(0.2)
            gpu = run("window.browserBridge?.gpuInfo")
            (output / "chrome-gpu.json").write_text(json.dumps({
                "info": gpu, "log": run("window.browserBridge?.logMessages"),
                "client": run("window.browserBridge?.clientInfo")}, indent=2))
            if not gpu:
                raise RuntimeError("chrome://gpu did not return GPU data")
            report["dawn"] = [line for line in gpu.get("dawnInfo", []) if " backend - " in line]
        url = evaluate("location.href")
        modes = ("webgl", "webgl2", "render", "compute")
        for mode in modes if core else (*modes, "canvas"):
            report[mode] = probe(mode)
            save()
            if mode not in ("webgl2", "canvas"):
                continue
            if mode == "canvas":
                # browser.nu observes this title and resizes the actual Niri column.
                evaluate("document.title = 'M51-GPU'")
                for _ in range(150):
                    if len({w for w, _ in stats()["sizes"]}) > 1:
                        break
                    time.sleep(0.2)
                else:
                    raise RuntimeError("No Niri width change during WebGPU presentation")
            time.sleep(0.5)
            screenshot(mode)
            observe(vm_pid, output, mode, stats, report)
            if mode == "webgl2":
                evaluate("window.stopProbe()")
            save()

        if not core:
            # Leave the WebGPU page active while a second window submits WebGL2.
            with other(url, window=True) as run:
                report["second_window"] = probe("webgl2", run)
                starts = [stats()["frames"], run("frameStats.frames")]
                time.sleep(1)
                ends = [stats()["frames"], run("frameStats.frames")]
                report["concurrent_frames"] = [end-start for end, start in zip(ends, starts)]
                if min(report["concurrent_frames"]) < 1 or run("stopProbe()")["errors"]:
                    raise RuntimeError("Two windows did not render concurrently")

            # A new tab must not destroy the previous tab's GPU resources.
            with other(url) as run:
                report["second_tab"] = probe("render", run)
            restored = stats()["frames"]
            time.sleep(0.8)
            screenshot("canvas")
            final = evaluate("window.stopProbe()")
            report["restored"] = final
            if final["frames"] <= restored or final["errors"]:
                raise RuntimeError("WebGPU did not resume after tab switch")
            evaluate("document.title = 'M51-verified'")
            with other(url, window=True) as run:
                report["recreated"] = probe("render", run)

        check_hardware(report, core)
        report["passed"] = True
        return report
    except Exception as exc:
        report["error"] = str(exc)
        raise
    finally:
        save()
