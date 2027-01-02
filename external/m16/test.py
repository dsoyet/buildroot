"""Run once from ux/resume.py with saved work and the private Chromium still open."""
import json
from pathlib import Path
import secrets
import shlex
import subprocess
import sys
import time

sys.path[:0] = [".", "external/m13"]
from external.m13.test import closed, desktop, inspect, niri, remote, require, wait, windows
from keys import press, ssh

out = Path("dist/ux/m16")
login = "org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager"
blockers = f"busctl get-property {login} BlockInhibited"
dpms = "/sys/class/drm/card0-eDP-1/dpms"
marker = "/run/m16-sleep"
check = r"""
set -eu
grep -qx ID=buildroot /etc/os-release
grep -q UX5406SA /sys/class/dmi/id/product_name
grep -q 'root=PARTUUID=ce20d5cf-ac56-402d-b46a-7c7953a1a602' /proc/cmdline
grep -q "^S676NL0W386565 *$" /sys/class/nvme/nvme0/serial
grep -q " $(cat /sys/class/block/nvme0n1p5/dev) / / rw,.* - ext4 " /proc/self/mountinfo
grep -qx live /sys/class/nvme/nvme0/state
grep -qx 0x64a0 /sys/class/drm/card0/device/device
readlink /sys/class/drm/card0/device/driver | grep -q '/xe$'
grep -qx connected /sys/class/drm/card0-eDP-1/status
grep -qx enabled /sys/class/drm/card0-eDP-1/enabled
grep -qx On /sys/class/drm/card0-eDP-1/dpms
grep -qx up /sys/class/net/wlan0/operstate
grep -q sof-soundwire /proc/asound/cards
grep -q Speaker /proc/asound/pcm
for unit in sshd wifi systemd-networkd systemd-resolved niri power-inhibit.socket; do
    systemctl is-active --quiet "$unit"
done
pid=$(systemctl show -p MainPID --value niri)
for fd in /proc/"$pid"/fd/*; do
    dev=$(readlink "$fd") || continue
    case "$dev" in
        /dev/input/event*) cat "/sys/class/input/${dev##*/}/device/name" ;;
    esac
done
"""
guards = rf"""
set -eu
test ! -e {marker}
grep -qw mem /sys/power/state
grep -q '\[s2idle\]' /sys/power/mem_sleep
grep -qx 1 /sys/class/power_supply/AC0/online
grep -q open /proc/acpi/button/lid/LID/state
grep -qx enabled /sys/bus/acpi/devices/PNP0C0C:00/power/wakeup
grep -qx enabled /sys/bus/acpi/devices/PNP0C0D:01/power/wakeup
rtc=/sys/class/rtc/rtc0
grep -qx enabled "$rtc/device/power/wakeup"
test -w "$rtc/wakealarm"
test -z "$(cat "$rtc/wakealarm")"
busctl call {login} CanSuspend | grep -qx 's "yes"'
{blockers} | grep -qx 's ""'
"""
# This unit owns the RTC alarm and does not depend on SSH staying connected.
# Claim the once-per-boot marker only after every check, including alarm readback.
suspend = guards + rf"""
sync
before=$(cat /sys/power/suspend_stats/success)
echo +25 > "$rtc/wakealarm"
alarm=$(cat "$rtc/wakealarm")
test -n "$alarm"
trap 'if test "$(cat "$rtc/wakealarm")" = "$alarm"; then echo 0 > "$rtc/wakealarm"; fi' EXIT
test "$alarm" -gt "$(cat "$rtc/since_epoch")"
echo "RTC wake at $alarm"
mkdir -m700 {marker}
# After logind accepts the request, never cancel a wake while sleep may be pending.
trap 'journalctl -b -k --no-pager -n 250 > {marker}/kernel.log' EXIT
power suspend
for i in 1 2 3 4 5 6 7 8 9 10 11 12; do
    sleep 1
    if test "$(cat /sys/power/suspend_stats/success)" -gt "$before"; then
        if test "$(cat "$rtc/wakealarm")" = "$alarm"; then echo 0 > "$rtc/wakealarm"; fi
        echo "Resumed at $(cat "$rtc/since_epoch")"
        exit 0
    fi
done
echo "No successful suspend recorded" >&2
exit 1
"""


def preflight():
    remote(check)
    remote(guards)
    for key in ("IdleAction", "HandlePowerKey", "HandleSuspendKey", "HandleLidSwitch",
                "HandleLidSwitchExternalPower", "HandleLidSwitchDocked"):
        require(remote(f"busctl get-property {login} {key}").strip() == b's "ignore"', key)
    for run in (remote, desktop):
        held = run("power inhibit " + blockers)
        require(set(shlex.split(held.decode())[1].split(":")) == {"sleep", "idle"}, held)
        wait(lambda: remote(blockers).strip() == b's ""', "inhibitor not released")

    # Shorten only the test client's idle interval. Verify a real KMS power cycle.
    remote("systemd-run --quiet --collect --uid=desktop --unit=m16-idle "
           "-E XDG_RUNTIME_DIR=/run/user/1000 -E WAYLAND_DISPLAY=wayland-1 "
           "-E NIRI_SOCKET=$(echo /run/user/1000/niri*.sock) /usr/bin/power-idle 3")
    try:
        desktop(f"power inhibit /bin/sh -ec 'sleep 4; grep -qx On {dpms}'")
        wait(lambda: remote("cat " + dpms).strip() == b"Off", "idle blank")
        desktop("power inhibit /usr/bin/sleep 1")
        wait(lambda: remote("cat " + dpms).strip() == b"On", "idle restore")
    finally:
        remote("systemctl stop m16-idle || true")
        niri("action power-on-monitors")
    print("RTC, key and lid policy, sleep/idle inhibitors and DPMS checked", flush=True)


def snapshot():
    inputs = remote(check).decode().splitlines()
    require(any("AT Translated" in s for s in inputs) and
            any("ASUF1208" in s and "Touchpad" in s for s in inputs), inputs)
    values = remote("cat /proc/sys/kernel/random/boot_id; systemctl show -p MainPID --value niri; "
                    "cd /sys/power/suspend_stats && cat success fail last_hw_sleep total_hw_sleep; "
                    "cat /sys/class/rtc/rtc0/since_epoch /sys/class/rtc/rtc0/device/power/wakeup_count "
                    "/sys/class/backlight/intel_backlight/brightness").decode().split()
    names = ("niri", "success", "fail", "last_hw_sleep", "total_hw_sleep", "rtc", "rtc_wakeups", "brightness")
    return dict(boot=values[0], inputs=inputs, **dict(zip(names, map(int, values[1:]), strict=True)))


def cycle(before):
    cursor = remote("journalctl -k -b -n1 --show-cursor -o cat").decode().split("-- cursor: ")[1].strip()
    print("Requesting one s2idle suspend with RTC wake in 25s", flush=True)
    start = time.monotonic()
    try:
        remote("systemd-run --quiet --collect --no-block --expand-environment=no "
               "--unit=m16-sleep /bin/sh -ec " + shlex.quote(suspend))
    except subprocess.CalledProcessError as e:
        if e.returncode != 255:
            raise
    except subprocess.TimeoutExpired:
        pass  # Never resubmit. The first request may have already put the host to sleep.

    while time.monotonic() - start < 120:
        time.sleep(3)
        try:
            state = subprocess.check_output(
                [*ssh, "cat /proc/sys/kernel/random/boot_id; systemctl is-active m16-sleep || true"],
                stderr=subprocess.DEVNULL, timeout=10).decode().split()
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            continue
        require(state[0] == before["boot"], "unexpected reboot")
        if state[1] in ("inactive", "failed"):
            break
    else:
        raise TimeoutError("No SSH recovery or sleep unit still active. Do not retry suspend.")
    elapsed = round(time.monotonic() - start, 1)
    print(f"SSH restored after {elapsed}s", flush=True)
    journal = "journalctl --no-pager -b -o short-monotonic --after-cursor=" + shlex.quote(cursor)
    kernel = remote(journal + " -k")
    (out / "kernel.log").write_bytes(kernel)
    (out / "suspend.log").write_bytes(remote(journal + " -u systemd-suspend -u power -u m16-sleep "
                                            "-u systemd-logind -u wifi"))
    (out / "wake.log").write_bytes(remote("cat /sys/power/pm_wakeup_irq 2>/dev/null; "
                                         "grep rtc0 /proc/interrupts; cat /proc/driver/rtc; "
                                         "cat /sys/power/suspend_stats/*"))
    after = snapshot()
    after["ssh_seconds"] = elapsed
    (out / "after.json").write_text(json.dumps(after, indent=2))
    print(after, flush=True)
    require(kernel.count(b"PM: suspend entry (s2idle)") == 1 and
            kernel.count(b"PM: suspend exit") == 1, "kernel sleep trace")
    require(after["success"] == before["success"] + 1 and after["fail"] == before["fail"],
            "kernel sleep counters")
    require(after["rtc"] - before["rtc"] >= 20, "unexpected early wake")
    require(after["niri"] == before["niri"] and after["brightness"] == before["brightness"],
            "Niri or brightness changed")
    desktop("audio test")


def main():
    require(sys.argv[1:] in ([], ["--preflight"]), "usage: test.py [--preflight]")
    out.mkdir(parents=True, exist_ok=True)
    preflight()
    if sys.argv[1:] == ["--preflight"]:
        return
    for name in ("keyboard", "uinput.ko", "input-event-codes.h"):
        require((out.parent / name).is_file(), f"missing UX test tool {name}")
    initial = windows()
    zed = next(w for w in initial if w["app_id"] == "dev.zed.Zed")
    pids = set(map(int, remote("cat /sys/fs/cgroup/system.slice/m11-browser.service/cgroup.procs").split()))
    browser = next(w for w in initial if w["pid"] in pids)
    token = secrets.token_hex(12)
    work = "/home/desktop/.m16-" + token
    desktop(f"umask 077; mkdir {work}; echo {token} > {work}/saved")
    niri("action spawn -- /usr/bin/terminal " + work)
    prior = {w["id"] for w in initial}
    term = wait(lambda: next((w for w in windows() if w["id"] not in prior and
                              w["is_focused"] and w["app_id"] == "terminal"), None), "Terminal")
    pair = inspect(term, work)
    before = snapshot()
    before["windows"] = [(w["id"], w["pid"], w["app_id"]) for w in (zed, browser, term)]
    (out / "before.json").write_text(json.dumps(before, indent=2))
    cycle(before)
    active = windows()
    for identity in before["windows"]:
        require(identity in [(w["id"], w["pid"], w["app_id"]) for w in active], identity)
    require(inspect(term, work) == pair, "Terminal or Nushell restarted")
    require(desktop(f"cat {work}/saved").decode().strip() == token, "saved file changed")
    niri(f"action focus-window --id {term['id']}")
    require(json.loads(niri("-j focused-window"))["id"] == term["id"], "Terminal focus")
    press("LEFTCTRL+D")
    closed(pair)
    desktop(f"rm {work}/saved; nu -n -c 'rm {work}'")
    niri(f"action focus-window --id {browser['id']}")
    print("M16 resumed with the original Zed, Chromium, Terminal, Nushell and file")


if __name__ == "__main__":
    main()
