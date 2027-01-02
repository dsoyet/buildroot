"""Check the native player on the deployed UX5406SA with self-generated material."""
import json
from pathlib import Path
import re
import runpy
import secrets
import shlex
import struct
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, "external/m13")
import keys

ui = runpy.run_path("external/m13/test.py")
desktop, niri, remote = ui["desktop"], ui["niri"], ui["remote"]
windows, require, wait = ui["windows"], ui["require"], ui["wait"]
work = "/run/user/1000/m14-" + secrets.token_hex(6)
out = Path("dist/ux/m14")
ffmpeg = ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error"]


def samples(directory):
    for name, size, options in [
        ("h264.mp4", "1920x1080", "-c:v libx264 -preset veryfast -c:a aac"),
        ("hevc.mkv", "1920x1080", "-c:v libx265 -preset ultrafast -x265-params log-level=error -c:a aac"),
        ("vp9.webm", "1280x720", "-c:v libvpx-vp9 -deadline realtime -cpu-used 8 -c:a libopus"),
        ("av1.webm", "3840x2160", "-c:v libsvtav1 -preset 9 -crf 40 -c:a libopus"),
    ]:
        codec = name.split(".")[0]
        width, height = map(int, size.split("x"))
        pixels = "yuv420p10le" if codec == "hevc" else "yuv420p"
        seconds = 9 if codec == "h264" else 6
        video = (f"color=0x4268ec:s={size}:r=24:d={seconds}[bg];"
                 f"color=0xe86732:s={width//2}x{height//2}:r=24:d={seconds}[box];"
                 "[bg][box]overlay=x='W/4+W/5*sin(3*t)':y='H/4+H/6*cos(3*t)',hue=h=70*t")
        path = Path(directory, name)
        subprocess.run([*ffmpeg, "-f", "lavfi", "-i", video, "-f", "lavfi", "-i",
                        f"sine=f=440:r=48000:d={seconds}", "-pix_fmt", pixels, "-g", "24",
                        *options.split(), "-ac", "2", path], check=True)
        yield path, codec, size, seconds


def focus(app, prior):
    return wait(lambda: next((w for w in windows() if w["is_focused"] and
                              w["app_id"] == app and w["id"] not in prior), None),
                "No focused " + app)


def focused(window):
    current = json.loads(niri("--json focused-window")) or {}
    require(current.get("id") == window["id"], "Test window lost focus")
    return current["title"]


def screenshot(window, name):
    focused(window)
    niri(f"action screenshot-window --path {work}/{name}.png")
    time.sleep(0.25)
    data = desktop(f"cat {work}/{name}.png")
    path = out / (name + ".png")
    path.write_bytes(data)
    return path, struct.unpack(">II", data[16:24])


def rgb(path):
    return list(subprocess.check_output([*ffmpeg, "-i", path, "-vf",
                "crop=16:16:iw/8:ih/2,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]))


def hardware(pid):
    # Xe reports cumulative cycles per DRM client. A completed fd import
    # consumes the PRIME fd, so also check the player's actual import log.
    text = remote(f"""cd /proc/{pid} || exit 1
grep '^Uid:' status
grep -E '/(libva(-drm)?|iHD_drv_video|libvulkan_intel|libwayland-client)[.-]' maps
grep -HE '^(drm-client-id|drm-cycles-vcs):' fdinfo/* 2>/dev/null
ls -l fd | grep /dev/snd/pcmC0D2p
cat /sys/bus/soundwire/devices/*:3556:*/power/runtime_status
""").decode()
    require(re.search(r"Uid:\s+1000\s+1000\s+1000\s+1000\b", text), "desktop UID")
    for lib in ("libva-drm.so", "iHD_drv_video.so", "libvulkan_intel.so", "libwayland-client.so"):
        require(lib in text, lib)
    fds = {}
    for fd, key, value in re.findall(r"^fdinfo/(\d+):([\w-]+):\s+(\d+)", text, re.M):
        fds.setdefault(fd, {})[key] = int(value)
    clients = {f["drm-client-id"]: f["drm-cycles-vcs"] for f in fds.values() if "drm-cycles-vcs" in f}
    return clients, "/dev/snd/pcmC0D2p" in text and text.splitlines().count("active") == 4


def play(path, codec, size, seconds, owned):
    clip = f"{work}/pick/{path.name}" if codec == "h264" else f"{work}/{path.name}"
    desktop(f"umask 077; cat >{clip}", path.read_bytes())
    prior = {w["id"] for w in windows()}
    log = f"{work}/{codec}.log"
    cmd = f"exec /usr/bin/player {clip} 2>{log}"
    niri("action spawn -- /bin/sh -ec " + shlex.quote(cmd))
    try:
        window = focus("player", prior)
        owned.add(window["id"])
        first, alsa = hardware(window["pid"])
        one = screenshot(window, codec + "-1")[0]
        time.sleep(0.65)
        two = screenshot(window, codec + "-2")[0]
        last, active = hardware(window["pid"])
        wait(lambda: all(w["id"] != window["id"] for w in windows()), "End of file")
    finally:
        text = desktop(f"cat {log}").decode(errors="replace")
        (out / f"{codec}.log").write_text(text)
        print(text, flush=True)
    colors = [rgb(one), rgb(two)]
    delta = max((last.get(k, 0) - v for k, v in first.items()), default=0)
    fmt = "P010" if codec == "hevc" else "NV12"
    require(f"Video codec={codec} backend=VA-API" in text and "GPU Vulkan" in text and
            f"DRM PRIME format={fmt} size={size}" in text and "modifier=" in text and
            "gpu_copy=" in text and "Sleep inhibitor:" not in text, text)
    stats = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", text.split("Playback ")[-1])}
    require(stats["presented"] >= 20 * seconds and stats["audio_frames"] >= 20 * seconds and
            stats["last_pts_us"] >= seconds * 1e6 - 100000 and stats["peak_av_us"] < 100000,
            stats)
    require(delta > 0 and (alsa or active), (delta, alsa, active))
    require(max(abs(a - b) for a, b in zip(*colors)) > 30, colors)
    result = dict(stats, rgb=colors, drm_cycles_vcs_delta=delta, alsa=True, format=fmt, size=size)
    print(codec, result, flush=True)
    return result


def controls(owned):
    keys.start()
    prior = {w["id"] for w in windows()}
    niri(f"action spawn -- /usr/bin/files {work}/pick")
    files = focus("files", prior)
    owned.add(files["id"])

    def launch():
        focused(files)
        keys.press("ENTER")
        player = focus("player", prior | owned)
        owned.add(player["id"])
        require("h264.mp4" in focused(player), "Files did not open the video")
        return player

    def key(code):
        focused(window)
        keys.press(code)
        time.sleep(0.15)
        return focused(window)

    def position(title):
        return float(re.search(r"(\d+\.\d+)s", title)[1])

    def quit_player(code):
        focused(window)
        keys.press(code)
        wait(lambda: all(w["id"] != window["id"] for w in windows()), "Quit player")

    time.sleep(0.3)
    window = launch()
    paused = key("SPACE")
    require("Paused" in paused, paused)
    normal = screenshot(window, "paused")[1]
    require(focused(window) == paused, "Paused position changed")
    forward = key("RIGHT")
    back = key("LEFT")
    require(position(forward) - position(paused) > 4 and
            abs(position(paused) - position(back)) < .2, (paused, forward, back))
    require("75%" in key("DOWN") and "80%" in key("UP"), "Volume")
    require("muted" in key("M") and "muted" not in key("M"), "Mute")
    key("F")
    time.sleep(0.35)
    full = screenshot(window, "fullscreen")[1]
    require(full[0] > normal[0], (normal, full))
    key("F")
    require("Playing" in key("SPACE"), "Resume")
    wait(lambda: position(focused(window)) > position(back) + .5, "Resume clock")
    quit_player("Q")
    window = launch()
    quit_player("ESC")
    return dict(paused=paused, forward=forward, back=back, window=normal, full=full)


def main():
    out.mkdir(parents=True, exist_ok=True)
    remote("grep -x ID=buildroot /etc/os-release && grep -x 0x64a0 /sys/class/drm/card0/device/device "
           "&& test -x /usr/bin/player && test -x /usr/bin/files")
    owned = set()
    report = {}
    desktop(f"umask 077; mkdir {work}; mkdir {work}/pick")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for path, codec, size, seconds in samples(tmp):
                report[codec] = play(path, codec, size, seconds, owned)
        report["controls"] = controls(owned)
        print("M14 PASS", report["controls"])
    finally:
        (out / "test.json").write_text(json.dumps(report, indent=2))
        for window in windows():
            if window["id"] in owned:
                niri(f"action close-window --id {window['id']}")
        desktop(f"rm -rf {work}")


if __name__ == "__main__":
    main()
