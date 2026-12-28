"""Exercise the real input path through QMP and check Niri IPC snapshots."""
from gpu import capture_window, sample
import json
import re
import socket
from collections import Counter
import time


def triangle(path):
    """Distinguish both orientations from noise, stale frames and wrong tiling."""
    _, size, _, pixels = path.read_bytes().split(b"\n", 3)
    w, h = map(int, size.split())
    rows = []
    for y in range(h):
        line = pixels[y*w*3:(y+1)*w*3:3]
        left, right = line.find(b"\xff"), line.rfind(b"\xff")
        if left >= 0 and right - left > 12:
            rows.append((right - left, line.count(255)))
    if len(rows) < 100:
        raise ValueError(f"No triangle in {path}")
    # Discard cursor outliers. Both edges must converge or diverge steadily.
    solid = [width for width, n in rows if n >= width * 0.96]
    if len(solid) < 0.85 * len(rows):
        raise ValueError(f"Fragmented scanlines in {path}")
    delta = solid[-10] - solid[10]
    if abs(delta) < 80 or sum(abs(b-a) <= 2 for a,b in zip(solid, solid[1:])) < len(solid)*0.9:
        raise ValueError(f"Invalid triangle edges in {path}")
    return delta > 0


def verify(vm, expect, images, port, result):
    with socket.create_connection(("127.0.0.1", port), timeout=5) as conn:
        stream = conn.makefile("rb")
        assert "QMP" in json.loads(stream.readline())

        def execute(command, **args):
            conn.sendall(json.dumps({"execute": command, "arguments": args}).encode() + b"\n")
            while True:
                reply = json.loads(stream.readline())
                if "error" in reply:
                    raise RuntimeError(reply)
                if "return" in reply:
                    return

        def press(*keys):
            execute("send-key", keys=[dict(type="qcode", data=k) for k in keys], **{"hold-time": 80})

        execute("qmp_capabilities")
        expect(b"INPUT-READY\r\n")
        press("a")
        time.sleep(0.25)
        execute("input-send-event", events=[
            dict(type="rel", data=dict(axis="x", value=12)),
            dict(type="rel", data=dict(axis="y", value=6))])
        time.sleep(0.25)
        for down in (True, False):
            execute("input-send-event", events=[dict(type="btn", data=dict(button="left", down=down))])
        animated = result.get("animated_probe", False)
        phases = [("LEFT", ["meta_l", "left"]), ("MOVE", ["meta_l", "shift", "right"]),
                  ("CLOSE", ["meta_l", "q"]), ("LAST", ["meta_l", "q"])]
        if animated:
            phases.append(("REOPEN", ["meta_l", "q"]))
        phases.append(("QUIT", ["meta_l", "shift", "e"]))
        for phase, keys in phases:
            expect(f"{phase}-READY\r\n".encode())
            if phase in ("LEFT", "MOVE"):
                execute("input-send-event", events=[dict(type="rel", data=dict(axis="x", value=8))])
                time.sleep(0.35)
            if phase in ("LEFT", "MOVE", "LAST"):
                capture_window(vm.pid, images / f"{phase}.ppm", live=True)
            if phase == "LAST" and animated:
                # Sample the triangle away from the cursor and decorations.
                signs = []
                for i in range(10):
                    path = images / f"frame{i}.ppm"
                    capture_window(vm.pid, path, live=True)
                    signs.append(triangle(path))
                    time.sleep(0.13)
                result["flips"] = sum(a != b for a, b in zip(signs, signs[1:]))
                result["engines"] = sample(vm.pid)
            if phase == "REOPEN":
                time.sleep(0.35)
                path = images / "reopen.ppm"
                capture_window(vm.pid, path, live=True)
                triangle(path)
            press(*keys)
        if result.get("editor"):
            for phase, actions in [
                ("EDIT", ["ctrl-a", "z", "e", "d", "ctrl-a", "ctrl-c", "right", "ctrl-v", "ctrl-s"]),
                ("READ", ["ctrl-home", "x", "ctrl-s"]),
            ]:
                expect(f"{phase}-READY\r\n".encode())
                if phase == "EDIT":
                    # Confirm the newly created, empty test project in Zed's trust dialog.
                    press("ret")
                    time.sleep(2)
                capture_window(vm.pid, images / f"{phase}.ppm", live=True)
                for keys in actions:
                    press(*keys.split("-"))
                    time.sleep(0.35)
                if result.get("m4") and phase == "READ":
                    expect(b"TERMINAL-READY\r\n")
                    def type_command(command):
                        for char in command:
                            press({" ": "spc", ".": "dot"}.get(char, char))
                            time.sleep(0.13)
                        press("ret")
                        time.sleep(1.5)
                    for index in range(2):
                        press("ctrl", "grave_accent")
                        time.sleep(2)
                        type_command("nu term.nu")
                        capture_window(vm.pid, images / f"terminal{index}.ppm", live=True)
                        type_command("exit")
                    expect(b"ACP-READY\r\n")
                    press("ctrl", "shift", "g")
                    time.sleep(1)
                    capture_window(vm.pid, images / "git.ppm", live=True)
                    press("ctrl", "g")
                    time.sleep(0.25)
                    press("d")
                    time.sleep(0.75)
                    press("ctrl", "alt", "b")
                    time.sleep(1.5)
                    capture_window(vm.pid, images / "diff.ppm", live=True)
                    started = time.monotonic()
                    press("ctrl", "alt", "c")
                    expect(b"AGENT-REPLIED\r\n")
                    result["auth_required_seconds"] = time.monotonic() - started
                    time.sleep(4)
                    capture_window(vm.pid, images / "agent.ppm", live=True)
                    expect(b"ACP-V1-AUTH-REQUIRED\r\n")
                expect(f"{phase}-SAVED\r\n".encode())
                press("meta_l", "q")
            expect(b"ZED-PASS\r\n")
        expect(b"DESKTOP-END\r\n")

    boot = (images / "boot.log").read_text(errors="replace")
    layouts = {phase: {w["title"]: w for w in json.loads(data)}
               for phase, data in re.findall(r"^LAYOUT (\w+) (.+)", boot, re.M)}
    result["layouts"] = layouts
    start, left, moved = (layouts[k]["EGL"] for k in ["initial", "left", "moved"])
    frames = {}
    for phase in ("LEFT", "MOVE", "LAST"):
        pixels = (images / f"{phase}.ppm").read_bytes().split(b"\n", 3)[-1]
        colors = Counter(zip(pixels[::3], pixels[1::3], pixels[2::3]))
        frames[phase] = dict(red=colors[255,0,0], green=colors[0,255,0], blue=colors[0,0,255])
    result["pixels"] = frames
    events = "\n".join(re.findall(r"^(?:MOTION|KEY|FOCUS) .+", boot, re.M))
    pointer = re.search(r"MOTION Vulkan (\d+) (\d+)\n"
                        r"(?:KEY Vulkan 125\nFOCUS EGL|FOCUS EGL\nKEY Vulkan 125)\n"
                        r"MOTION EGL (\d+) (\d+)\nKEY EGL 125\nKEY EGL 42\nMOTION EGL (\d+) (\d+)", events)
    points = list(map(int, pointer.groups())) if pointer else []
    result["pointer"] = points
    result["checks"] = {
        "offscreen": "VENUS-DRAW-PASS" in boot.split("INPUT-READY")[0],
        "egl": "EGL renderer virgl" in boot and "PRESENTED EGL" in boot and frames["MOVE"]["green"] > 10000,
        "visible_vulkan": frames["LAST"]["red"] > 1000 and frames["LAST"]["blue"] > 1000,
        "visible_scroll": frames["MOVE"]["green"] > frames["LEFT"]["green"] + 5000,
        "transport": bool(re.search(r"wl_shm#\d+\.create_pool", boot)) if result["wsi"] == "wl_shm"
                     else bool(re.search(r"zwp_linux_buffer_params_v1#\d+\.create", boot)),
        "vulkan": "VULKAN-QUEUED" in boot and "PRESENTED Vulkan" in boot,
        "keyboard": "KEY EGL 30" in boot,
        "mouse": "MOTION EGL " in boot and "BUTTON EGL 272" in boot,
        "scroll": layouts["initial"]["Vulkan"]["is_focused"] and left["is_focused"] and
                  bool(points) and points[1] == points[3] == points[5] and
                  points[2] - points[0] > 100 and points[2] - points[4] > 100,
        "move": start["layout"]["pos_in_scrolling_layout"] == [1, 1] and
                moved["layout"]["pos_in_scrolling_layout"] == [2, 1],
        "close": "CLOSED EGL" in boot and "CLOSED Vulkan" in boot and list(layouts["closed"]) == ["Vulkan"],
        "restart": boot.count("NiriMapped: ") == 2,
    }
    if animated:
        result["checks"]["animated"] = result["flips"] >= 3
        result["checks"]["hardware"] = any(
            luid in engine["InstanceName"] and "NVIDIA" in name
            for luid, name in result["adapters"].items() for engine in result["engines"]
        )
    result["passed"] = all(result["checks"].values())
    (images / "gpu.json").write_text(json.dumps(result, indent=2))
