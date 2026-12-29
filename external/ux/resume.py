"""Keep one private Chromium and CDP pipe through the single M16 sleep cycle."""
import json
from pathlib import Path
import secrets
import shlex
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path.cwd()))
from external.m11 import test as media
from external.m51.process import UNSAFE

out = media.out = Path("dist/ux/m16")
require = media.require
launcher = """set -e
echo '<!doctype html><title>M16 resume</title>' > /run/m11-browser/resume.html
env | grep -E '^(DISPLAY|WAYLAND_DISPLAY|XDG_RUNTIME_DIR|MESA_VK_WSI_DEBUG|LIBGL_ALWAYS_SOFTWARE)=' > /run/m11-browser/display
exec 3<>/run/m16-cdp/in 4<>/run/m16-cdp/out
exec /usr/bin/chromium --remote-debugging-pipe --enable-automation --no-first-run \
    --user-data-dir=/run/m11-browser/profile --enable-logging=stderr \
    --vmodule=video_decoder_pipeline=2 about:blank >/dev/null
"""
command = ("systemd-run --quiet --collect --uid=desktop --unit=m11-browser "
           "-p RuntimeMaxSec=240 -p StandardError=file:/run/m16-cdp/browser.log "
           "-p RuntimeDirectory=m11-browser -p RuntimeDirectoryMode=0700 "
           "-E XDG_RUNTIME_DIR=/run/user/1000 -E WAYLAND_DISPLAY=wayland-1 "
           "-E DBUS_SESSION_BUS_ADDRESS=unix:path=/run/desktop-bus/bus "
           "-E XKB_CONFIG_ROOT=/usr/share/xkb -E HOME=/home/desktop -E LANG=C.UTF-8 "
           "/bin/sh -c " + shlex.quote(launcher))

# Remain on the private debugging pipe even if Wi-Fi tears down all SSH
# connections. Only this ephemeral service and the test have access.
setup = """set -eu
mkdir -m700 /run/m16-cdp
systemd-tmpfiles --create - <<'EOF'
d /run/m16-cdp 0710 root desktop -
p /run/m16-cdp/in 0600 desktop desktop -
p /run/m16-cdp/out 0600 desktop desktop -
EOF
"""
bridge = """set -eu
cat /run/m16-cdp/out &
reader=$!
trap 'kill "$reader" 2>/dev/null || true; wait "$reader" || true' EXIT
cat >/run/m16-cdp/in
"""


def connect():
    return subprocess.Popen([*media.m10["ssh"], bridge], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, bufsize=0)


def disconnect(proc):
    proc.stdin.close()
    try:
        require(proc.wait(timeout=6) == 0, "CDP transport exit")
    except subprocess.TimeoutExpired:
        proc.kill()
        raise
    finally:
        proc.stdout.close()


def sandbox():
    # Reuse M10's host-namespace audit, including renderer user/PID namespaces.
    script = Path("external/m51/process.nu").read_text().replace("m51-browser", "m11-browser")
    script += "\nlet browser = (^systemctl show -p MainPID --value m11-browser | into int)\n"
    script += "sample-browser $browser desktop\n"
    text = media.remote("nu -n -c " + shlex.quote(script)).decode()
    sample = json.loads(text.split("BROWSER-SAMPLE ")[1].splitlines()[0])
    launch = media.remote("cat /run/m11-browser/display").decode().splitlines()
    require(not sample["display"] or set(sample["display"]) == set(launch), sample["display"])
    sample["display"] = launch
    errors = []
    media.m10["inspect"](sample, errors)
    (out / "processes.json").write_text(json.dumps(sample, indent=2))
    require(not errors, errors)


def resume(client, clip, report):
    args = client.call("Browser.getBrowserCommandLine")["arguments"]
    require("--remote-debugging-pipe" in args and not UNSAFE.intersection(
        arg.split("=", 1)[0] for arg in args), args)
    page = next(t for t in client.call("Target.getTargets")["targetInfos"] if t["type"] == "page")
    client.session = client.call("Target.attachToTarget", dict(targetId=page["targetId"], flatten=True))["sessionId"]
    # Use a local secure context so a Wi-Fi reassociation does not replace the page.
    client.navigate("file:///run/m11-browser/resume.html")
    token = secrets.token_hex(16)
    client.evaluate(f"window.m16 = '{token}'")
    require(client.evaluate("isSecureContext && !!navigator.gpu"), "WebGPU context")
    processes = client.call("SystemInfo.getProcessInfo")["processInfo"]
    report["gpu_before"] = next(p["id"] for p in processes if p["type"] == "GPU")
    disconnect(client.wire.process)
    subprocess.run([sys.executable, "-u", "external/m16/test.py"], check=True)
    client.wire.process = connect()

    require(client.evaluate("window.m16") == token, "Chromium document lost during suspend")
    probe = Path("external/m51/probe.js").read_text()
    render = report["webgpu"] = client.evaluate(f"({probe})('render')")
    require(render["info"]["vendor"] == "intel" and not render["info"]["isFallbackAdapter"], render)
    print("WebGPU after resume", render, flush=True)
    sandbox()
    client.call("Target.detachFromTarget", dict(sessionId=client.session))
    # M11 attaches to the same page, checks iHD mappings, Xe decode cycles,
    # changing frames, playback audio and GPU sandbox, then closes Chromium.
    media.verify(client, [clip], report)
    require(report["gpu_pid"] == report["gpu_before"], "GPU process restarted")


def main():
    if len(sys.argv) != 1:
        raise SystemExit("Run task m16:test with saved work, AC connected and the lid open.")
    out.mkdir(parents=True, exist_ok=True)
    media.remote("grep -qx ID=buildroot /etc/os-release && test ! -e /run/m16-sleep "
                 "&& test ! -e /run/m11-browser")
    with tempfile.TemporaryDirectory() as tmp:
        clip = next(media.samples(tmp))
    require(clip[0] == "h264", clip[0])
    report = {"passed": False}
    media.remote(setup)
    try:
        media.remote(command)
        client = media.m10["transport"]["Client"](media.MediaPipe(connect()))
        try:
            resume(client, clip, report)
        finally:
            if not client.wire.process.stdin.closed:
                disconnect(client.wire.process)
        media.wait(lambda: media.remote("test -e /run/m11-browser || echo closed").strip(),
                   "Chromium exit")
        report["passed"] = True
    finally:
        (out / "browser.json").write_text(json.dumps(report, indent=2))
        (out / "browser.log").write_bytes(media.remote("cat /run/m16-cdp/browser.log || true"))
        media.remote("systemctl stop m11-browser 2>/dev/null || true; "
                     "rm -f /run/m16-cdp/in /run/m16-cdp/out /run/m16-cdp/browser.log; "
                     "nu -n -c 'rm /run/m16-cdp'")
    print("M16 Chromium PASS")


if __name__ == "__main__":
    main()
