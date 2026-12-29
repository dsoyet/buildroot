"""Keep one test keyboard attached during the smoke test. No permanent input agent."""
import atexit
from pathlib import Path
import re
import subprocess

ssh = ["ssh", "-T", "-oBatchMode=yes", "-oConnectTimeout=8", "-oStrictHostKeyChecking=yes",
       "-oUserKnownHostsFile=dist/m10/known_hosts", "root@192.168.50.120"]
keyboard = None
codes = {}


def close():
    global keyboard
    if keyboard:
        keyboard.stdin.close()
        keyboard.wait(timeout=10)
        keyboard = None
    subprocess.run([*ssh, "if test -f /run/ux-keys/loaded; then rmmod uinput || exit 1; fi; "
                    "rm -rf /run/ux-keys"], check=True)


def start():
    global keyboard
    directory = Path("dist/ux")
    header = (directory / "input-event-codes.h").read_text()
    codes.update(re.findall(r"^#define\s+KEY_(\w+)\s+(\d+)\b", header, re.M))
    subprocess.run([*ssh, "umask 077; mkdir /run/ux-keys"], check=True)
    atexit.register(close)
    for name in ("keyboard", "uinput.ko"):
        subprocess.run([*ssh, f"cat >/run/ux-keys/{name}"], input=(directory / name).read_bytes(), check=True)
    keyboard = subprocess.Popen([*ssh, """set -e
cd /run/ux-keys
chmod 700 keyboard
if ! test -e /dev/uinput; then insmod ./uinput.ko; touch loaded; sleep 0.2; fi
exec ./keyboard"""], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)


def press(*chords):
    if not keyboard:
        start()
    for chord in chords:
        keys = [codes[key.upper()] for key in chord.split("+")]
        print(*keys, *("-" + key for key in reversed(keys)), file=keyboard.stdin)
    print(0, file=keyboard.stdin, flush=True)
    if keyboard.stdout.readline().strip() != "ok":
        raise RuntimeError("uinput keyboard disconnected")
