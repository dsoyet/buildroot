"""Use a private browser profile and carry CDP over key-authenticated SSH."""
import json
import os
from pathlib import Path
import runpy
import shlex
import subprocess
import sys
import time

out = Path(os.getenv("UX_TEST_OUT", "dist/m10"))
base = Path("external/m51")
sys.path.insert(0, str(Path.cwd()))
triangle = runpy.run_path(str(base / "graphics.py"))["triangle"]
transport = runpy.run_path(str(base / "cdp.py"))
inspect = runpy.run_path(str(base / "process.py"))["inspect"]
require = transport["require"]
ssh = ["ssh", "-T", "-oBatchMode=yes", "-oConnectTimeout=8", "-oStrictHostKeyChecking=yes",
       "-oUserKnownHostsFile=dist/m10/known_hosts", "root@192.168.50.120"]


def remote(command, data=None):
    return subprocess.check_output([*ssh, command], input=data)


def niri(command):
    return remote("systemd-run --quiet --wait --pipe --uid=desktop -E NIRI_SOCKET=$(echo /run/user/1000/niri*.sock) niri msg " + command)


def acp():
    command = ("systemd-run --quiet --collect --pipe --wait --uid=desktop -p RuntimeMaxSec=20 --unit=m10-acp "
               "-p RuntimeDirectory=m10-acp -p RuntimeDirectoryMode=0700 -E HOME=/run/m10-acp "
               "-E CODEX_HOME=/run/m10-acp --working-directory=/run/m10-acp /usr/bin/codex-acp")
    with subprocess.Popen([*ssh, command], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        def call(index, method, params):
            data = dict(jsonrpc="2.0", id=index, method=method, params=params)
            p.stdin.write((json.dumps(data) + "\n").encode())
            p.stdin.flush()
            for line in p.stdout:
                packet = json.loads(line)
                if packet.get("id") == index:
                    return packet
            raise EOFError(method)

        init = call(1, "initialize", dict(protocolVersion=1, clientCapabilities={}))["result"]
        require(init["protocolVersion"] == 1 and init["agentInfo"]["name"] == "codex-acp", init)
        error = call(2, "session/new", dict(cwd="/run/m10-acp", mcpServers=[]))["error"]
        print(init["agentInfo"], error["code"], error["message"])
        require(error["code"] == -32000 and "Authentication required" in error["message"], error)
        remote("systemctl stop m10-acp")


class Pipe:
    def __init__(self, process):
        self.process = process

    def sendall(self, data):
        self.process.stdin.write(data)
        self.process.stdin.flush()

    def settimeout(self, timeout):
        self.timeout = timeout

    def recv(self, size):
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            if os.get_blocking(self.process.stdout.fileno()):
                os.set_blocking(self.process.stdout.fileno(), False)
            data = self.process.stdout.read(size)
            if data is not None:
                return data
            time.sleep(0.02)
        raise TimeoutError("SSH CDP")


def audit():
    nu = (base / "process.nu").read_text().replace("m51-browser", "m10-browser")
    nu += "\nlet browser = (^systemctl show -p MainPID --value m10-browser | into int)\nsample-browser $browser desktop\n"
    text = remote("umask 077; cat >/run/m10.nu && nu -n /run/m10.nu", nu.encode()).decode()
    sample = json.loads(text.split("BROWSER-SAMPLE ")[1].splitlines()[0])
    # Process-title updates can erase /proc/PID/environ after exec.
    launch = remote("cat /run/m10-browser/display").decode().splitlines()
    require(not sample["display"] or set(sample["display"]) == set(launch), sample["display"])
    sample["display"] = launch
    errors = []
    inspect(sample, errors)
    (out / "processes.json").write_text(json.dumps(sample, indent=2))
    require(not errors, errors)
    require(any(p["role"] == "gpu-process" and any("/libwayland-client.so" in lib for lib in p["libraries"])
                for p in sample["processes"]), "Wayland GPU")
    for role in ("gpu-process", "zed"):
        require(any(p["role"] == role and "/usr/lib/libvulkan_intel.so" in p["libraries"]
                    for p in sample["processes"]), role + " ANV")


def browser(c):
    info = c.call("SystemInfo.getInfo")["gpu"]
    print(info["devices"], info["featureStatus"], flush=True)
    require(any(d["vendorId"] == 0x8086 and d["deviceId"] == 0x64a0 for d in info["devices"]), "Arc 140V")
    require(info["auxAttributes"]["sandboxed"], "GPU sandbox")
    require(info["featureStatus"]["gpu_compositing"] == "enabled", "GPU compositing")
    page = next(t for t in c.call("Target.getTargets")["targetInfos"] if t["type"] == "page")
    c.session = c.call("Target.attachToTarget", dict(targetId=page["targetId"], flatten=True))["sessionId"]
    c.page("Network.enable")
    url = "https://example.com/"
    c.navigate(url)
    report = dict(https=c.response(url), devices=info["devices"], features=info["featureStatus"])
    require(report["https"]["securityState"] == "secure", report["https"])
    probe = (base / "probe.js").read_text()
    for mode in ("webgl2", "render", "canvas"):
        result = c.evaluate(f"({probe})('{mode}')")
        print(mode, result, flush=True)
        report[mode] = result
        if mode == "webgl2":
            require("intel" in result["renderer"].lower(), result)
        else:
            require(result["info"]["vendor"] == "intel", result)
        if mode != "render":
            positions = []
            for i in range(3):
                path = f"/run/m10-browser/m10-{mode}-{i}.png"
                niri("action screenshot-window --path " + path)
                time.sleep(0.25)
                png = out / Path(path).name
                png.write_bytes(remote("cat " + path))
                ppm = png.with_suffix(".ppm")
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", png,
                                "-vf", "scale=480:-1", ppm], check=True)
                positions.append(triangle(ppm, mode == "canvas")["x"])
                if max(positions) - min(positions) > 4:
                    break
            require(max(positions) - min(positions) > 4, positions)
            report[mode]["niri_x"] = positions
            stats = c.evaluate("stopProbe()")
            require(stats["frames"] > 2 and not stats["errors"], stats)
            report[mode]["stats"] = stats
    audit()
    (out / "test.json").write_text(json.dumps(report, indent=2))
    c.call("Browser.close")


def main():
    print(remote("""set -e
grep -x ID=buildroot /etc/os-release
grep 'root=PARTUUID=ce20d5cf-ac56-402d-b46a-7c7953a1a602' /proc/cmdline
grep " $(cat /sys/class/block/nvme0n1p5/dev) / / .* - ext4 " /proc/self/mountinfo
grep -x 0x64a0 /sys/class/drm/card0/device/device
grep -x connected /sys/class/drm/card0-eDP-1/status
grep -x up /sys/class/net/wlan0/operstate
grep 'AT Translated' /proc/bus/input/devices
grep 'ASUF1208.*Touchpad' /proc/bus/input/devices
grep Speaker /proc/asound/pcm
for unit in sshd wifi systemd-networkd systemd-resolved niri; do systemctl is-active "$unit"; done
systemd-run --quiet --wait --pipe --uid=desktop /usr/bin/audio status
systemd-run --quiet --wait --pipe --uid=desktop /usr/bin/audio test
""").decode())
    acp()
    launcher = ("env | grep -E '^(DISPLAY|WAYLAND_DISPLAY|XDG_RUNTIME_DIR|MESA_VK_WSI_DEBUG|LIBGL_ALWAYS_SOFTWARE)=' "
                ">/run/m10-browser/display; exec 3<&0 4>&1; exec /usr/bin/chromium --remote-debugging-pipe "
                "--enable-automation --user-data-dir=/run/m10-browser/profile --no-first-run about:blank >/dev/null")
    command = ("systemd-run --quiet --collect --wait --pipe --uid=desktop --unit=m10-browser "
               "-p RuntimeDirectory=m10-browser -p RuntimeDirectoryMode=0700 "
               "-E XDG_RUNTIME_DIR=/run/user/1000 -E WAYLAND_DISPLAY=wayland-1 "
               "-E DBUS_SESSION_BUS_ADDRESS=unix:path=/run/desktop-bus/bus "
               "-E XKB_CONFIG_ROOT=/usr/share/xkb -E HOME=/home/desktop -E LANG=C.UTF-8 "
               "/bin/sh -c " + shlex.quote(launcher))
    with (out / "browser.log").open("wb") as log, subprocess.Popen(
            [*ssh, command], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, bufsize=0) as p:
        try:
            browser(transport["Client"](Pipe(p)))
        finally:
            if p.poll() is None:
                p.stdin.close()
                try:
                    p.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    remote("systemctl stop m10-browser")
                    p.kill()


if __name__ == "__main__":
    main()
