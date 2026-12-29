"""Open the real checkout in the native terminal and a disposable Zed profile."""
import json
from pathlib import Path
import secrets
import sys
import time

sys.path[:0] = [".", "external/m13"]
from keys import press
from external.m13.test import chars, chinese, closed, desktop, inspect, niri, require, wait, windows

project = "/home/desktop/buildroot"
folder = "/run/user/1000/ux-acp-" + secrets.token_hex(4)
out = Path("dist/ux17")
out.mkdir(exist_ok=True, parents=True)


def launch(command, app_id):
    prior = {w["id"] for w in windows()}
    niri("action spawn -- " + command)
    return wait(lambda: next((w for w in windows() if w["id"] not in prior and
                              w["is_focused"] and w["app_id"] == app_id), None), app_id)


def focused(window):
    require((json.loads(niri("-j focused-window")) or {}).get("id") == window["id"], "lost focus")


desktop(f"umask 077; mkdir {folder}; cd {project}; git rev-parse HEAD >{folder}/head")
try:
    desktop(f"""cat >{folder}/check.nu""", f"""git rev-parse HEAD | str trim | save {folder}/result
os version | str trim | save {folder}/version
""".encode())
    term = launch("/usr/bin/terminal " + project, "terminal")
    time.sleep(0.45)
    pair = inspect(term, project)
    focused(term)
    initial = chinese()
    if initial:
        press("LEFTCTRL+SPACE")
    press(*chars("nu -n " + folder + "/check.nu"), "ENTER")
    wait(lambda: desktop(f"if test -s {folder}/version; then cat {folder}/version; fi"), "terminal command")
    rev = desktop(f"cat {folder}/result").strip()
    require(rev == desktop(f"cat {folder}/head").strip(), "terminal revision")
    print("Terminal", rev.decode(), desktop(f"cat {folder}/version").decode(), flush=True)
    focused(term)
    if initial:
        press("LEFTCTRL+SPACE")
    press("LEFTCTRL+D")
    closed(pair)
    desktop(f"env HOME={folder} nu -n /usr/share/m4/defaults.nu; mkdir {folder}/data {folder}/codex; "
            f"mv {folder}/.config/zed {folder}/data/config")
    zed = launch(f"/usr/bin/env HOME={folder} CODEX_HOME={folder}/codex /usr/bin/zed "
                 f"--user-data-dir {folder}/data {project} {project}/SPEC.md", "dev.zed.Zed")
    time.sleep(1)
    focused(zed)
    title = json.loads(niri("-j focused-window"))["title"]
    require("buildroot" in title and "SPEC.md" in title, "Zed project")
    print("Zed", title, flush=True)
    press("ENTER")
    time.sleep(0.4)
    focused(zed)
    press("LEFTCTRL+LEFTALT+C")
    time.sleep(2)
    focused(zed)
    niri("action screenshot-window --path " + folder + "/auth.png")
    time.sleep(0.45)
    (out / "auth.png").write_bytes(desktop("cat " + folder + "/auth.png"))
    print("Check the project and ACP sign-in options in dist/ux17/auth.png")
    niri(f"action close-window --id {zed['id']}")
    wait(lambda: not any(w["id"] == zed["id"] for w in windows()), "Zed project exit")
finally:
    desktop("rm -rf " + folder)
