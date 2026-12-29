"""Capture the Zed auth prompt in an empty project without sending credentials."""
import json
from pathlib import Path
import secrets
import subprocess
import sys
import time

sys.path.insert(0, "external/m13")
from keys import press, ssh


def desktop(command):
    return subprocess.check_output([*ssh, "systemd-run --quiet --wait --pipe --uid=desktop "
                                    "-E NIRI_SOCKET=$(echo /run/user/1000/niri*.sock) " + command])


def focused():
    return json.loads(desktop("niri msg -j focused-window")) or {}


project = "ux-acp-" + secrets.token_hex(4)
folder = "/run/user/1000/" + project
desktop("mkdir -m700 " + folder)
try:
    desktop(f"env HOME={folder} nu -n /usr/share/m4/defaults.nu")
    desktop(f"mkdir {folder}/data {folder}/codex")
    desktop(f"mv {folder}/.config/zed {folder}/data/config")
    desktop("touch " + folder + "/note.txt")
    desktop(f"niri msg action spawn -- /usr/bin/env HOME={folder} CODEX_HOME={folder}/codex /usr/bin/zed --user-data-dir {folder}/data {folder} {folder}/note.txt")
    for _ in range(25):
        time.sleep(0.3)
        window = focused()
        if window.get("app_id") == "dev.zed.Zed" and project in window["title"]:
            break
    else:
        raise RuntimeError("No focused test project")
    # This empty project and its Zed database are both disposable.
    press("ENTER")
    time.sleep(0.4)
    press("LEFTCTRL+LEFTALT+C")
    time.sleep(2)
    if focused().get("id") != window["id"]:
        raise RuntimeError("Zed lost focus")
    desktop("niri msg action screenshot-window --path " + folder + "/auth.png")
    time.sleep(0.5)
    Path("dist/ux/auth.png").write_bytes(desktop("cat " + folder + "/auth.png"))
    print("Inspect the Codex ACP sign-in options in dist/ux/auth.png")
    desktop(f"niri msg action close-window --id {window['id']}")
finally:
    desktop("rm -rf " + folder)
