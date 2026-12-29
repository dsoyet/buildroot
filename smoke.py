"""Windows WHPX acceptance on disposable root and home snapshots only."""
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
import runpy
import socket
import subprocess
import threading
import time

import gpu

OUT = Path("dist/m8").resolve()
BASE = Path("external/m51")
cdp = runpy.run_path(str(BASE / "cdp.py"))
graphics = runpy.run_path(str(BASE / "graphics.py"))
processes = runpy.run_path(str(BASE / "process.py"))
audio = runpy.run_path("external/m8/audio.py")
require, wait = cdp["require"], cdp["wait"]


def command(port):
    audit = json.loads((OUT / "audit.json").read_text(encoding="utf-8"))
    require(not audit["errors"], audit["errors"])
    for path, key in (("rootfs.ext2", "sha256"), ("bzImage", "kernel_sha256")):
        with (OUT / path).open("rb") as f:
            require(hashlib.file_digest(f, "sha256").hexdigest() == audit[key], path)
    report["image"] = audit["sha256"]
    sample = (BASE / "process.nu").read_text(encoding="utf-8").replace("chrom|zed$|niri$", "chrom|zed$|niri$|pinyin$|files$")
    script = Path("external/desktop/smoke.nu").read_text(encoding="utf-8").replace(
        "# SESSION", sample + "\n" + (BASE / "core.nu").read_text(encoding="utf-8"))
    data = script.encode()
    (OUT / "probe.raw").write_bytes(data + b" " * (-len(data) % 512))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        qmp = s.getsockname()[1]
    qemu = OUT.parent / "tools/winq-v27-native-min/qemu-system-x86_64.exe"
    return qmp, [
        qemu, "-accel", "whpx,kernel-irqchip=off", "-cpu", "host", "-smp", "4",
        "-machine", "q35", "-m", "8192M", "-vga", "none", "-display", "win32-vulkan",
        "-device", "virtio-vga-gl,blob=on,hostmem=1G,venus=on,xres=1280,yres=800",
        "-monitor", "none", "-serial", "stdio", "-qmp", f"tcp:127.0.0.1:{qmp},server=on,wait=off",
        "-nic", "user,model=virtio-net-pci,ipv6=off", "-kernel", "bzImage",
        "-audiodev", "dsound,id=snd,out.frequency=48000", "-device", "ich9-intel-hda",
        "-device", "hda-output,audiodev=snd",
        "-drive", "file=rootfs.ext2,format=raw,if=virtio,snapshot=on",
        "-drive", "file=probe.raw,format=raw,if=virtio,readonly=on",
        "-drive", "file=empty-home.ext4,format=raw,if=virtio,snapshot=on",
        "-device", "virtio-serial-pci,id=devtools",
        "-chardev", f"socket,id=pipe,host=127.0.0.1,port={port},server=off",
        "-device", "virtserialport,bus=devtools.0,nr=1,chardev=pipe,name=cdp",
        "-append", "rootwait root=/dev/vda console=ttyS0 net.ifnames=0 systemd.show_status=false"]


def session(vm, log, wire, press):
    def expect(marker):
        data = bytearray()
        while not data.endswith(marker):
            b = vm.stdout.read(1)
            if not b:
                raise EOFError(marker)
            log.write(b)
            data.extend(b)
            if b == b"\n":
                log.flush()
            if data.endswith(b"\x1b[6n"):
                vm.stdin.write(b"\x1b[1;1R")
                vm.stdin.flush()
        return data[:-len(marker)].decode(errors="replace").strip()

    def send(op):
        for char in op.encode() + b"\n":
            vm.stdin.write(bytes([char]))
            vm.stdin.flush()
            time.sleep(0.035)

    def run(op):
        send(op)
        expect(b"M8-RESULT\r\n")
        result = expect(b"M8-READY\r\n")
        require("AUDIO-ERROR" not in result, result)
        return result

    def snap(name):
        time.sleep(.45)
        gpu.capture_window(vm.pid, OUT / (name + ".ppm"), live=True, screen=True)

    def keys(*chords):
        for chord in chords:
            press(*chord.split("-"))

    def type_text(text):
        for c in text:
            keys({" ": "spc", ".": "dot", "/": "slash", ":": "shift-semicolon",
                  "|": "shift-backslash"}.get(c, c))

    def focused(app):
        return any(w["app_id"] == app and w["is_focused"] for w in json.loads(run("w")))

    def choose(path):
        keys("ctrl-l", "ctrl-a")
        type_text(path)
        keys("ret")
        time.sleep(1)

    def chinese(code, name):
        keys("ctrl-spc")
        type_text(code)
        snap(name + "-candidate")
        keys("1", "ctrl-spc")
        snap(name)

    def check(name, test):
        print(name, flush=True)
        try:
            test()
            report["passed"].append(name)
        except Exception as err:
            report["failures"][name] = str(err)
            print(name, repr(err), flush=True)
            snap("error-" + name)
            run("logs")
        save()

    expect(b"login: ")
    send("root")
    expect(b"\x1b[6n")
    time.sleep(.35)
    send("source /dev/vdb")
    expect(b"M8-READY\r\n")
    hwnd = runpy.run_path("external/m52/cdp.py")["window"](vm.pid)
    require(ct.windll.user32.SetWindowPos(ct.c_void_p(hwnd), ct.c_void_p(-1), 12, 24, 0, 0, 0x11), "Show test window")
    print(run("w"), flush=True)
    check("native", lambda: audio["native"](run, report))
    def manager():
        keys("alt-e")
        wait(lambda: focused("files"), "Manager focus")
        time.sleep(.6)
        try:
            choose("/tmp/f")
            snap("files")
            keys("ctrl-n", "b", "ret", "f2", "ctrl-a", "c", "ret")
            before = json.loads(run("files"))
            require(before == ["/tmp/f/c", "/tmp/f/中文"], before)
            keys("ctrl-c")
            choose("/tmp/g")
            keys("ctrl-v", "f2", "ctrl-a", "d", "ret", "ctrl-x")
            copied = json.loads(run("files"))
            require("/tmp/g/d" in copied, copied)
            choose("/tmp/f")
            keys("ctrl-v")
            moved = json.loads(run("files"))
            require("/tmp/f/d" in moved and "/tmp/g/d" not in moved, moved)
            keys("delete")
            snap("confirm")
            keys("y")
            after = json.loads(run("files"))
            require(before == after, after)
            report["files"] = [before, copied, moved, after]
        finally:
            snap("manager-end")
            keys("esc", "esc")
            if focused("files"):
                keys("meta_l-q")
            wait(lambda: focused("dev.zed.Zed"), "Editor focus")

    def editor():
        keys("ctrl-o")
        wait(lambda: focused("files"), "Open dialog")
        snap("open")
        choose("/tmp/a")
        time.sleep(1)
        snap("opened")
        keys("ctrl-a")
        chinese("nihao", "zed")
        keys("ctrl-s")
        time.sleep(1)
        report["edit"] = text = run("edit")
        require(text == "你好", text)

    def save_as():
        keys("ctrl-shift-s")
        wait(lambda: focused("files"), "Save dialog")
        snap("save")
        choose("/tmp/s")
        text = run("save")
        require(text == "你好", text)
        keys("ctrl-o")
        wait(lambda: focused("files"), "Open dialog")
        before = json.loads(run("w"))
        keys("esc")
        time.sleep(.6)
        after = json.loads(run("w"))
        require(len(before) == len(after) + 1 and run("save") == text, (before, after))

    def terminal():
        keys("ctrl-grave_accent")
        time.sleep(1.5)
        type_text("echo ")
        chinese("ceshi", "terminal")
        type_text(" | save /tmp/t")
        keys("ret")
        snap("term-end")
        report["terminal"] = text = run("term")
        require(text == "测试", text)

    check("manager", manager)
    check("zed-open-ime", editor)
    check("save-cancel", save_as)
    check("terminal", terminal)
    launch = run("browser")
    require("BROWSER-VISIBLE" in launch, launch)
    client = cdp["Client"](wire)
    target = wait(lambda: next((t for t in client.call("Target.getTargets")["targetInfos"]
                                if t["type"] == "page" and "m8.html" in t["url"]), None), "HTML page", 30)
    client.session = client.call("Target.attachToTarget", dict(targetId=target["targetId"], flatten=True))["sessionId"]
    client.call("Target.activateTarget", {"targetId": target["targetId"]})
    wait(lambda: client.evaluate("document.readyState === 'complete'"), "loaded")

    def browser():
        client.evaluate("t.focus()")
        chinese("zhongwen", "web")
        report["text"] = text = client.evaluate("t.value")
        require(text == "中文", text)

    def upload():
        client.evaluate("f.click()", gesture=True)
        wait(lambda: focused("files"), "Upload dialog")
        snap("upload")
        choose("/tmp/a")
        report["upload"] = name = client.evaluate("f.files[0]?.name")
        require(name == "a", name)

    def address():
        keys("ctrl-l")
        type_text("file:///tmp/")
        chinese("nihao", "address")
        type_text(".html")
        keys("ret")
        wait(lambda: client.evaluate("document.title==='Local'"), "omnibox local page")
        report["address"] = client.evaluate("decodeURI(location.href)")
        require(report["address"] == "file:///tmp/你好.html", report["address"])

    def dynamic():
        report["adapters"] = graphics["adapters"]()
        report["canvas"] = client.evaluate(f"({graphics['PROBE']})('canvas')")
        graphics["observe"](vm.pid, OUT, "canvas", lambda: client.evaluate("frameStats"), report, screen=True)
        require(not client.evaluate("stopProbe().errors"), "GPU frame error")
        require(client.call("SystemInfo.getInfo")["gpu"]["auxAttributes"]["sandboxed"], "GPU sandbox")

    def audit():
        raw = run("sample")
        sample = json.loads(raw.split("BROWSER-SAMPLE ")[1].splitlines()[0])
        # Chromium can overwrite argv and environ when updating its process title.
        # Capture the actual exec environment too, and require the GPU Wayland mapping.
        launch = json.loads(raw.split("LAUNCH ")[1].splitlines()[0])
        sample["proc_display"] = sample["display"]
        require(not sample["display"] or set(sample["display"]) == set(launch), sample["display"])
        sample["display"] = launch
        errors = []
        roles = processes["inspect"](sample, errors)
        (OUT / "processes.json").write_text(json.dumps(sample, indent=2))
        require({"files", "pinyin"} <= roles and not errors, (roles, errors))
        require(any(p["role"] == "gpu-process" and any("libwayland-client.so" in lib
                    for lib in p["libraries"]) for p in sample["processes"]), "No Wayland GPU library")
        report["roles"] = sorted(roles)

    check("web", browser)
    check("upload", upload)
    check("address", address)
    client.navigate("file:///tmp/m8.html")
    check("html-audio-video", lambda: audio["html"](client, report))
    check("webgpu", dynamic)
    check("processes", audit)
    report["ranking"] = run("rank")
    client.call("Browser.close")
    run("logs")
    send("off")
    tail = vm.stdout.read()
    log.write(tail)
    require(not vm.wait() and b"Power down" in tail, "shutdown")
    report["shutdown"] = True


def save():
    (OUT / "smoke.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    for key in ("WINQ_BLOB_GL", "WINQ_BLOB_VK", "WINQ_SAMPLE", "M2_GL_ONLY"):
        os.environ.pop(key, None)
    with socket.socket() as listener, (OUT / "smoke.log").open("wb") as log:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(15)
        port, args = command(listener.getsockname()[1])
        with subprocess.Popen(args, cwd=OUT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT) as vm:
            timer = threading.Timer(600, vm.kill)
            timer.start()
            try:
                with listener.accept()[0] as wire, cdp["keyboard"](port) as press:
                    session(vm, log, wire, press)
            finally:
                timer.cancel()
                vm.kill()
                vm.wait()
                save()
    require(not report["failures"], report["failures"])


if __name__ == "__main__":
    report = {"passed": [], "failures": {}}
    main()
