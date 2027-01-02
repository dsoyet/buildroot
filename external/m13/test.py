"""Exercise the physical UX5406SA desktop. Run from the project root."""
import json
import random
import re
import shlex
import subprocess
import time
from pathlib import Path

from keys import press, ssh

out = Path("dist/ux/m13")
work = f"/run/user/1000/m13{random.randrange(10**8, 10**9)}"
script = """
term size | to json | save initial
input --reedline 'Text > ' | str upcase | save text
print -n (ansi --escape '?1049h')
[north south] | input list 'Direction' | save chosen
print -n (ansi --escape '?1049l')
input 'Zoom > ' | ignore
term size | to json | save zoom
input 'Resize > ' | ignore
term size | to json | save resized
let rows = (term size).rows
for c in ['42m' '41m'] {
    for i in 1..$rows {
        print $"(ansi --escape $c)  row ($i)            (ansi reset)"
    }
}
input 'Scroll > ' | ignore
"""


def remote(command, data=None):
    return subprocess.check_output([*ssh, command], input=data, timeout=20)


def desktop(command, data=None):
    return remote("systemd-run --quiet --collect --wait --pipe --uid=desktop "
                  "/bin/sh -ec " + shlex.quote(command), data)


def niri(command):
    return desktop("NIRI_SOCKET=$(echo /run/user/1000/niri*.sock) niri msg " + command)


def windows():
    return json.loads(niri("--json windows"))


def require(condition, what):
    if not condition:
        raise RuntimeError(what)


def wait(action, message):
    end = time.monotonic() + 10
    while time.monotonic() < end:
        if result := action():
            return result
        time.sleep(0.15)
    raise TimeoutError(message)


def read(name):
    return wait(lambda: desktop(f"if test -s {work}/{name}; then cat {work}/{name}; fi"),
                name + " from interactive Nu")


def chars(text):
    special = {" ": "SPACE", ".": "DOT", "/": "SLASH", "-": "MINUS"}
    return [special.get(c, c.upper()) for c in text]


def opened(app, shortcut, owned):
    prior = {w["id"] for w in windows()}
    press(shortcut)
    win = wait(lambda: next((w for w in windows() if w["is_focused"] and w["app_id"] == app
                             and w["id"] not in prior), None), app + " did not open")
    owned.append(win["id"])
    time.sleep(0.35)
    return win


def inspect(win, directory):
    pid = win["pid"]
    shell = wait(lambda: json.loads(remote(
        f"""nu -n -c "ps | where ppid == {pid} | where name == 'nu' | get pid | to json" """)),
                 "Nu child")[0]
    for process in (pid, shell):
        status = remote(f"cat /proc/{process}/status")
        require(re.search(rb"Uid:\s+1000\s+1000\s+1000\s+1000\b", status), "desktop UID")
    maps = remote(f"cat /proc/{pid}/maps")
    require(b"libvulkan_intel.so" in maps and b"libwayland-client.so" in maps, "ANV/Wayland")
    require(b"/dev/dri/renderD128" in remote(f"ls -l /proc/{pid}/fd"), "missing Intel GPU fd")
    cwd = remote(f"readlink /proc/{shell}/cwd").decode().strip()
    require(cwd == directory, (cwd, directory))
    print("Terminal", pid, "Nu", shell, "Wayland + ANV", cwd, flush=True)
    return pid, shell


def closed(pair):
    a, b = pair
    wait(lambda: remote(f"if ! test -d /proc/{a} && ! test -d /proc/{b}; then echo ok; fi"),
         "terminal or Nu not reaped")


def screen(name, color=None):
    time.sleep(0.25)
    niri(f"action screenshot-window --path {work}/{name}.png")
    time.sleep(0.3)
    path = out / (name + ".png")
    path.write_bytes(read(path.name))
    if not color:
        return
    rgb = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-vf", "scale=320:-1",
                                   "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"])
    red = green = 0
    for r, g, b in zip(rgb[::3], rgb[1::3], rgb[2::3]):
        red += r > g + 60 and r > b + 60
        green += g > r + 40 and g > b + 35
    print(name, "red", red, "green", green, flush=True)
    foreground, other = (red, green) if color == "red" else (green, red)
    require(foreground > max(1000, other * 3), (name, color, red, green))


def chinese():
    return desktop("cat /home/desktop/.config/pinyin/mode 2>/dev/null || true").strip() == b"zh"


def main():
    out.mkdir(parents=True, exist_ok=True)
    remote("grep -x ID=buildroot /etc/os-release && grep -x 0x64a0 /sys/class/drm/card0/device/device "
           "&& test -x /usr/bin/terminal")
    owned = []
    original = chinese()
    desktop(f"umask 077; mkdir {work}; cat >{work}/check.nu", (f"cd {work}\n" + script).encode())
    try:
        term = opened("terminal", "LEFTMETA+ENTER", owned)
        first = inspect(term, "/home/desktop")
        if original:
            press("LEFTCTRL+SPACE")
        press(*chars("nu -n " + work + "/check.nu"), "ENTER")
        initial = json.loads(read("initial"))
        time.sleep(0.25)
        press("LEFTCTRL+SPACE", "N", "I", "H", "A", "O")
        screen("preedit")
        press("SPACE", "LEFTCTRL+SPACE", "SPACE", *chars("m13clip"))
        time.sleep(0.3)
        press("LEFTCTRL+LEFTSHIFT+LEFT", "LEFTCTRL+LEFTSHIFT+C")
        time.sleep(0.25)
        press("SPACE", "LEFTCTRL+LEFTSHIFT+V", "ENTER")
        text = read("text").decode().strip()
        require(text == "你好 M13CLIP M13CLIP", "IME, selection, clipboard or Nu pipeline failed")
        screen("tui")
        press("DOWN", "ENTER")
        require(read("chosen").strip() == b"south", "TUI selection")
        press("LEFTCTRL+EQUAL", "LEFTCTRL+EQUAL")
        time.sleep(0.35)
        press("ENTER")
        zoom = json.loads(read("zoom"))
        niri("action set-column-width 80%")
        time.sleep(0.4)
        press("ENTER")
        resized = json.loads(read("resized"))
        print("PTY", initial, zoom, resized, flush=True)
        require(initial["rows"] > zoom["rows"] > 0 and initial["columns"] > zoom["columns"] > 0
                and resized["columns"] > zoom["columns"], "PTY size")
        screen("bottom", "red")
        press("LEFTSHIFT+PAGEUP")
        screen("history", "green")
        press("LEFTSHIFT+END", "ENTER")
        files = opened("files", "LEFTALT+E", owned)
        press("LEFTCTRL+L")
        time.sleep(0.2)
        press("LEFTCTRL+A", *chars(work), "ENTER")
        time.sleep(0.3)
        second = inspect(opened("terminal", "LEFTCTRL+T", owned), work)
        require(first != second and remote(f"test -d /proc/{first[0]} && echo ok"), "multi-window")
        press("LEFTMETA+Q")
        closed(second)
        niri(f"action close-window --id {files['id']}")
        wait(lambda: any(w["id"] == term["id"] and w["is_focused"] for w in windows()), "focus")
        if original:
            press("LEFTCTRL+SPACE")
        press("LEFTCTRL+D")
        closed(first)
        again = inspect(opened("terminal", "LEFTMETA+ENTER", owned), "/home/desktop")
        press("LEFTMETA+Q")
        closed(again)
        require(chinese() == original, "Pinyin mode not restored")
        report = dict(text=text, initial=initial, zoom=zoom, resized=resized,
                      first=first, files=second, reopened=again)
        (out / "test.json").write_text(json.dumps(report, indent=2))
        print("M13 PASS")
    finally:
        active = [w for w in windows() if w["id"] in owned]
        if any(w["is_focused"] for w in active) and chinese() != original:
            press("LEFTCTRL+SPACE")
        for window in active:
            niri(f"action close-window --id {window['id']}")
        desktop(f"rm -rf {work}")


if __name__ == "__main__":
    main()
