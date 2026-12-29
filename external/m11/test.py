"""Verify real Chromium VA-API playback over the M10 SSH/CDP pipe."""
import base64
import json
from pathlib import Path
import re
import runpy
import shlex
import subprocess
import tempfile
import time

m10 = runpy.run_path("external/m10/test.py")
remote = m10["remote"]
require = m10["require"]
wait = m10["transport"]["wait"]
out = Path("dist/m11")
ffmpeg = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error"]


def va_profiles():
    import remote as builder

    probe = builder.ssh(f"cat {builder.ROOT}{builder.HOME}/m11/profiles", capture_output=True).stdout
    launcher = "umask 077; cat >profiles && chmod 700 profiles && exec ./profiles"
    text = remote("systemd-run --quiet --collect --wait --pipe --uid=desktop "
                  "-p NoNewPrivileges=yes -p RuntimeDirectory=m11-va -p RuntimeDirectoryMode=0700 "
                  "--working-directory=/run/m11-va /bin/sh -ec " + shlex.quote(launcher), probe).decode()
    print(text, flush=True)
    (out / "profiles.txt").write_text(text)
    require("Intel iHD driver" in text, text)
    for profile in ("H264High", "VP9Profile0", "AV1Profile0"):
        require(f"VAProfile{profile} VAEntrypointVLD" in text.splitlines(), profile)


def samples(tmp):
    # Moving hues let the compositor check distinguish video from a blank surface.
    for codec, width, height, options in [
        ("h264", 1920, 1080, "-c:v libx264 -preset veryfast -profile:v high -c:a aac"),
        ("vp9", 1920, 1080, "-c:v libvpx-vp9 -deadline realtime -cpu-used 8 -c:a libopus"),
        ("av1", 3840, 2160, "-c:v libsvtav1 -preset 9 -crf 40 -c:a libopus"),
    ]:
        ext = "mp4" if codec == "h264" else "webm"
        path = Path(tmp, f"{codec}.{ext}")
        subprocess.run([*ffmpeg, "-f", "lavfi", "-i",
                        f"color=0x4268ec:s={width}x{height}:r=24:d=4[bg];"
                        f"color=0xe86732:s={width//2}x{height//2}:r=24:d=4[box];"
                        "[bg][box]overlay=x='W/4+W/5*sin(3*t)':y='H/4+H/6*cos(3*t)',hue=h=120*t",
                        "-f", "lavfi", "-i", "sine=f=440:r=48000:d=4",
                        "-pix_fmt", "yuv420p", *options.split(), "-ac", "2", path], check=True)
        data = base64.b64encode(path.read_bytes()).decode()
        yield codec, [width, height], f"data:video/{ext};base64,{data}"


class MediaPipe(m10["Pipe"]):
    """Observe Media notifications without changing the shared CDP client."""
    def __init__(self, process):
        super().__init__(process)
        self.pending = b""
        self.players = {}

    def recv(self, size):
        block = super().recv(size)
        messages = (self.pending + block).split(b"\0")
        self.pending = messages.pop()
        for message in messages:
            if b"Media.playerPropertiesChanged" in message:
                params = json.loads(message)["params"]
                player = self.players.setdefault(params["playerId"], {})
                player.update((p["name"], (p.get("value") or "").strip('"')) for p in params["properties"])
        return block


def gpu_sample(pid):
    # Xe reports cumulative decode cycles per DRM client, not per descriptor.
    text = remote(f"""cd /proc/{pid} || exit 1
grep -E '^(Uid|Seccomp|NoNewPrivs):' status
grep -E '/(libva(-drm)?|libigdgmm|iHD_drv_video|libwayland-client|libgallium)[.-]' maps
grep -HE '^(drm-client-id|drm-cycles-vcs|size|exp_name|ino):' fdinfo/* 2>/dev/null
for child in $(cat /sys/fs/cgroup/system.slice/m11-browser.service/cgroup.procs); do
    ls -l /proc/$child/fd 2>/dev/null | grep /dev/snd/pcmC0D2p
done
cat /sys/bus/soundwire/devices/*:3556:*/power/runtime_status
""").decode()
    clients = {}
    buffers = {}
    fds = {}
    for fd, key, value in re.findall(r"^fdinfo/(\d+):([\w-]+):\s+(\S+)", text, re.M):
        fds.setdefault(fd, {})[key] = value
    for fd in fds.values():
        if "drm-cycles-vcs" in fd:
            clients[fd["drm-client-id"]] = int(fd["drm-cycles-vcs"])
        if "exp_name" in fd and "size" in fd:
            buffers[fd["ino"]] = int(fd["size"])
    libraries = sorted(set(re.findall(r" /usr/lib/(\S+)", text)))
    require(all(re.search(rf"^{key}:\s+{value}\b", text, re.M)
                for key, value in (("Uid", 1000), ("Seccomp", 2), ("NoNewPrivs", 1))), text[:120])
    return dict(vcs=clients, dmabufs=buffers, libraries=libraries, alsa="/dev/snd/pcmC0D2p" in text and text.splitlines().count("active") == 4)


def frame(c, name):
    x, y = c.evaluate("[Math.floor(innerWidth/2), Math.floor(innerHeight/2)]")
    shot = c.page("Page.captureScreenshot", clip=dict(x=x-8, y=y-8, width=16, height=16, scale=1))
    png = base64.b64decode(shot["data"])
    (out / f"{name}.png").write_bytes(png)
    rgb = subprocess.check_output([*ffmpeg, "-i", "pipe:0", "-vf", "scale=1:1",
                                   "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"], input=png)
    return list(rgb)


def playback(c, pid, codec, size, url):
    before = gpu_sample(pid)
    previous = set(c.wire.players)
    c.evaluate("""(async url => {
        document.body.style = 'margin:0;overflow:hidden';
        const v = window.v = document.createElement('video');
        document.body.replaceChildren(v);
        v.style = 'width:100vw;height:100vh;display:block';
        v.volume = 0.12;
        v.src = url;
        window.framesSeen = 0;
        v.requestVideoFrameCallback(function next() {
            if (!v.isConnected) return;
            window.framesSeen++;
            v.requestVideoFrameCallback(next);
        });
        await v.play();
    })(""" + json.dumps(url) + ")", gesture=True)
    wait(lambda: c.evaluate("framesSeen >= 4"), codec, 5)
    first = frame(c, codec + "-1")
    active = gpu_sample(pid)
    time.sleep(0.5)
    second = frame(c, codec + "-2")
    wait(lambda: c.evaluate("v.currentTime >= 1.5"), codec, 5)
    end = gpu_sample(pid)
    stats = c.evaluate("""({
        size:[v.videoWidth,v.videoHeight], seconds:v.currentTime, presented:framesSeen,
        audioBytes:v.webkitAudioDecodedByteCount, dropped:v.getVideoPlaybackQuality().droppedVideoFrames,
        error:v.error?.message
    })""")
    c.evaluate("v.pause(); v.removeAttribute('src'); v.load(); v.remove()")
    players = [v for k, v in c.wire.players.items() if k not in previous]
    decoder = next((p for p in players if "kVideoDecoderName" in p), {})
    delta = max((n - before["vcs"].get(k, 0) for k, n in end["vcs"].items()), default=0)
    buffers = [v for k, v in active["dmabufs"].items() if k not in before["dmabufs"]]
    info = dict(**stats, rgb=[first, second], drm_cycles_vcs_delta=delta,
                new_dmabuf_sizes=sorted(buffers), alsa_running=active["alsa"] or end["alsa"],
                media={k: v for k, v in decoder.items() if k.startswith(("kIsPlatform", "kVideo", "kAudio"))})
    print(codec, info, flush=True)
    require(stats["size"] == size and stats["presented"] >= 12 and not stats.get("error"), stats)
    require(max(abs(a-b) for a, b in zip(first, second)) > 30, info["rgb"])
    require(stats["audioBytes"] > 0 and info["alsa_running"] and decoder.get("kAudioDecoderName"), info)
    require(decoder.get("kIsPlatformVideoDecoder") == "true" and
            decoder.get("kVideoDecoderName") in {"VaapiVideoDecoder", "MojoVideoDecoder"} and delta > 0, info)
    return info


def verify(c, clips, report):
    page = next(t for t in c.call("Target.getTargets")["targetInfos"] if t["type"] == "page")
    c.session = c.call("Target.attachToTarget", dict(targetId=page["targetId"], flatten=True))["sessionId"]
    # On Chromium 159 opening this page requests the Mojo video capabilities.
    c.navigate("chrome://gpu/?skip-dawn-info")
    wait(lambda: c.call("SystemInfo.getInfo")["gpu"]["videoDecoding"], "No GPU decoder profiles")
    gpu = c.call("SystemInfo.getInfo")["gpu"]
    report["profiles"] = gpu["videoDecoding"]
    report["features"] = gpu["featureStatus"]
    print(report, flush=True)
    require(gpu["auxAttributes"]["sandboxed"] and
            gpu["featureStatus"]["gpu_compositing"] == "enabled" and
            gpu["featureStatus"]["video_decode"] == "enabled", gpu["featureStatus"])
    require(any(d["vendorId"] == 0x8086 and d["deviceId"] == 0x64a0 for d in gpu["devices"]), gpu["devices"])
    c.navigate("about:blank")
    c.page("Media.enable")
    pid = int(remote("""for p in $(cat /sys/fs/cgroup/system.slice/m11-browser.service/cgroup.procs); do
    if tr '\\0' ' ' < /proc/$p/cmdline | grep -q -- '--type=gpu-process'; then echo "$p"; break; fi
done"""))
    report["gpu_pid"] = pid
    report["libraries"] = gpu_sample(pid)["libraries"]
    for name in ("libva.so.2", "libva-drm.so.2", "libigdgmm.so.12", "va/iHD_drv_video.so"):
        require(name in report["libraries"], report["libraries"])
    for codec, size, url in clips:
        require(any(p["profile"].startswith(codec + " ") and p["maxResolution"]["width"] >= size[0]
                    and p["maxResolution"]["height"] >= size[1] for p in report["profiles"]), codec)
        report[codec] = playback(c, pid, codec, size, url)
    c.call("Browser.close")


def main():
    out.mkdir(parents=True, exist_ok=True)
    va_profiles()
    with tempfile.TemporaryDirectory() as tmp:
        clips = list(samples(tmp))
    launcher = ("exec 3<&0 4>&1; exec /usr/bin/chromium --remote-debugging-pipe "
                "--user-data-dir=/run/m11-browser/profile --no-first-run --enable-logging=stderr "
                "--vmodule=video_decoder_pipeline=2 about:blank >/dev/null")
    command = ("systemd-run --quiet --collect --wait --pipe --uid=desktop --unit=m11-browser "
               "-p RuntimeDirectory=m11-browser -p RuntimeDirectoryMode=0700 "
               "-E XDG_RUNTIME_DIR=/run/user/1000 -E WAYLAND_DISPLAY=wayland-1 "
               "-E DBUS_SESSION_BUS_ADDRESS=unix:path=/run/desktop-bus/bus "
               "-E XKB_CONFIG_ROOT=/usr/share/xkb -E HOME=/home/desktop -E LANG=C.UTF-8 "
               "/bin/sh -c " + shlex.quote(launcher))
    report = {}
    log_path = out / "browser.log"
    with log_path.open("wb") as log, subprocess.Popen(
            [*m10["ssh"], command], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, bufsize=0) as p:
        try:
            verify(m10["transport"]["Client"](MediaPipe(p)), clips, report)
        finally:
            if p.poll() is None:
                p.stdin.close()
                try:
                    p.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    remote("systemctl stop m11-browser")
                    p.kill()
            report["frame_pool"] = [line for line in log_path.read_text(errors="replace").splitlines()
                                    if "ImageProcessor" in line and "video_decoder_pipeline" in line]
            (out / "test.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
