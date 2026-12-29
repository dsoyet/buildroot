"""Short CS64 acceptance for the active UX5406SA desktop, over its existing Wi-Fi."""
import json
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m13"))
from keys import press
from test import desktop, niri, opened, remote, require, wait, windows, work

out = Path("dist/ux/m15")


def output():
    return json.loads(niri("-j outputs"))["eDP-1"]


def spaces():
    return json.loads(niri("-j workspaces"))


def focused():
    return next(w["idx"] for w in spaces() if w["is_focused"])


def audio():
    level, mute = re.fullmatch(rb"Volume (\d+)%, (muted|unmuted)\s*", desktop("audio status")).groups()
    return int(level), mute == b"muted"


def power():
    status = desktop("power status").decode()
    mode = re.search(r"^Mode: (\w+)", status, re.M)[1]
    brightness = re.search(r"^Brightness: (\d+)% \((\d+)/(\d+)\)", status, re.M)
    return mode, *map(int, brightness.groups())


def app(window):
    return next(w for w in windows() if w["id"] == window["id"])


def verify_gpu(pid):
    require(re.search(rb"Uid:\s+1000\s+1000\s+1000\s+1000\b", remote(f"cat /proc/{pid}/status")), "UID")
    maps = remote(f"cat /proc/{pid}/maps")
    require(b"libvulkan_intel.so" in maps and b"libwayland-client.so" in maps, "Wayland + ANV")
    require(b"/dev/dri/renderD128" in remote(f"ls -l /proc/{pid}/fd"), "Intel GPU")


def bar(idx, scale):
    # Keep just the active workspace marker and compare the status pixels in memory.
    path = f"{work}/screen.png"
    time.sleep(0.3)
    niri(f"action screenshot-screen --show-pointer false --path {path}")
    time.sleep(0.4)
    image = desktop(f"cat {path} && rm {path}")
    rgb = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", "pipe:0", "-vf", f"crop=iw:{round(34 * scale)}:0:0,scale=1440:34",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1",
    ], input=image)
    start = 7 + (idx - 1) * 33
    pixels = [3 * (y * 1440 + x) for y in range(34) for x in range(start, start + 33)]
    mark = [rgb[k:k + 3] for k in pixels]
    require(sum(g > 175 and b > 145 and r < 145 for r, g, b in mark) > 320, "active workspace marker")
    return b"".join(rgb[(1440*y+910)*3:(1440*y+1260)*3] for y in range(34))


def main():
    out.mkdir(parents=True, exist_ok=True)
    remote("grep -q UX5406SA /sys/class/dmi/id/product_name && grep -x ID=buildroot /etc/os-release "
           "&& systemctl is-active wifi.service && systemctl is-active panel.socket")
    desktop("test ! -r /etc/wpa_supplicant.conf && test ! -r /var/lib/panel/networks.conf "
            "&& test ! -w /run/wpa_supplicant/wlan0 && test ! -w /var/lib/power")
    layers = [l for l in json.loads(niri("-j layers")) if l["namespace"] == "panel"]
    require(len(layers) == 1 and layers[0]["layer"] == "Top" and layers[0]["output"] == "eDP-1"
            and layers[0]["keyboard_interactivity"] == "None", "layer shell")
    require(not any(w["app_id"] == "settings" for w in windows()), "close existing Settings first")
    pid = int(remote('for p in /proc/[0-9]*; do if test "$(readlink "$p/exe")" = /usr/bin/panel; '
                     'then echo "$p"; fi; done').strip().removeprefix(b"/proc/"))
    verify_gpu(pid)
    original = output()
    mode = original["current_mode"]
    scale = original["logical"]["scale"]
    require(original["logical"]["width"] == 1440 and len(original["modes"]) == 2, "UX5406SA modes")
    first = focused()
    volume, muted = audio()
    policy, brightness, raw, maximum = power()
    source = "ac" if remote("cat /sys/class/power_supply/AC0/online").strip() == b"1" else "battery"
    saved = f"/var/lib/power/{source}"
    existed = remote(f"if test -e {saved}; then echo yes; fi")
    report = dict(layer=layers[0], pid=pid, power=policy, volume=volume, muted=muted, brightness=brightness)
    owned = []
    desktop(f"umask 077; mkdir {work}")
    try:
        win = opened("settings", "LEFTMETA+S", owned)
        verify_gpu(win["pid"])
        require(win["layout"]["window_size"][1] <= original["logical"]["height"] - 34, "reserved height")
        before = bar(first, scale)
        target = next(w["idx"] for w in spaces() if 1 <= w["idx"] <= 9 and w["idx"] != first)
        press(str(target))
        wait(lambda: focused() == target, "workspace change")
        bar(target, scale)
        niri(f"action focus-workspace {first}")
        wait(lambda: app(win)["is_focused"], "return to Settings")
        report["workspaces"] = [first, target, first]
        press("F3")
        wait(lambda: audio() == (volume, not muted), "mute")
        after = bar(first, scale)
        delta = sum(abs(a-b) > 12 for a, b in zip(before, after))
        require(delta > 80, "status bar did not follow mute")
        report["status_changed_bytes"] = delta
        press("F3")
        wait(lambda: audio() == (volume, muted), "restore mute")
        direction = -5 if volume >= 5 else 5
        press("F5" if direction < 0 else "F6")
        wait(lambda: audio() == (volume + direction, muted), "volume")
        press("F6" if direction < 0 else "F5")
        wait(lambda: audio() == (volume, muted), "restore volume")
        direction = -5 if brightness > 5 else 5
        press("F7" if direction < 0 else "F8")
        wait(lambda: power()[1] == brightness + direction, "brightness")
        press("F8" if direction < 0 else "F7")
        wait(lambda: power()[1] == brightness, "restore brightness")
        policies = ["performance", "balanced", "powersave"]
        for _ in range(3):
            expected = policies[(policies.index(power()[0]) + 1) % 3]
            press("F4")
            wait(lambda: power()[0] == expected, "power mode " + expected)
        require(power()[0] == policy, "restore power policy")
        print("M15 panel, workspace, volume, brightness and policies passed", flush=True)
        press("F1")
        found = wait(lambda: re.search(r"Found ([1-9]\d*) networks", app(win)["title"]), "Wi-Fi scan")
        report["networks"] = int(found[1])
        # Do not disconnect the only SSH transport. Select the connected known
        # profile and require wpa_supplicant to report COMPLETED for its ID.
        press("F2")
        wait(lambda: app(win)["title"].endswith("Connected"), "known network selection")
        report["current_network_selected"] = True
        print("M15 Wi-Fi scan and connected profile verified", flush=True)
        for index in (1 - mode, mode):
            press("F9")
            wait(lambda: output()["current_mode"] == index, "refresh mode")
            time.sleep(0.45)
            press("K")
            wait(lambda: app(win)["is_focused"] and output()["current_mode"] == index, "keep refresh mode")
            time.sleep(0.3)
        report["refresh_millihertz"] = [m["refresh_rate"] for m in original["modes"]]
        press("F10")
        wait(lambda: output()["logical"]["scale"] != scale, "scale preview")
        preview = output()["logical"]["scale"]
        time.sleep(10)
        wait(lambda: output()["logical"]["scale"] == scale, "scale timeout restoration")
        report["scale"] = [scale, preview, scale]
        bar(first, scale)
        print("M15 confirmed refresh and restored scale", flush=True)
    finally:
        for window in windows():
            if window["id"] in owned:
                niri(f"action close-window --id {window['id']}")
        wait(lambda: not any(w["id"] in owned for w in windows()), "Settings exit")
        if focused() != first:
            niri(f"action focus-workspace {first}")
        if output()["current_mode"] != mode:
            old = original["modes"][mode]
            niri(f"output eDP-1 mode {old['width']}x{old['height']}@{old['refresh_rate']/1000:.3f}")
        if output()["logical"]["scale"] != scale:
            niri(f"output eDP-1 scale {scale}")
        if audio() != (volume, muted):
            desktop(f"audio {volume} && audio {'mute' if muted else 'unmute'}")
        if power()[0] != policy:
            remote(f"power {policy} {source}")
        if not existed:
            remote(f'if test -f {saved} && grep -qx {policy} {saved}; then rm {saved}; fi')
        if power()[2] != raw:
            niri(f"action spawn -- /usr/bin/busctl call org.freedesktop.login1 "
                 f"/org/freedesktop/login1/session/self org.freedesktop.login1.Session "
                 f"SetBrightness ssu backlight intel_backlight {raw}")
            wait(lambda: power()[2] == raw, "raw brightness restoration")
        desktop(f"rm -rf {work}")
    require(power() == (policy, brightness, raw, maximum) and audio() == (volume, muted), "settings changed")
    (out / "test.json").write_text(json.dumps(report, indent=2))
    print("M15 PASS", json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
