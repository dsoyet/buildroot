"""Check UX5406SA power controls over the pinned M10 SSH connection."""
import shlex
import subprocess

SSH = ["ssh", "-T", "-oBatchMode=yes", "-oConnectTimeout=8", "-oStrictHostKeyChecking=yes",
       "-oUserKnownHostsFile=dist/m10/known_hosts", "root@192.168.50.120"]

# TemporaryFileSystem hides the real policy files only in this transient unit.
MODES = r"""
set -eu
set -- /sys/devices/system/cpu/cpufreq/policy*
test "$#" = 8
verify() {
    for p in /sys/devices/system/cpu/cpufreq/policy*; do
        test "$(cat "$p/scaling_governor")" = "$2"
        test "$(cat "$p/energy_performance_preference")" = "$3"
    done
    power status | grep "^Mode: $1 "
}
power performance
verify performance performance performance
power balanced
verify balanced powersave balance_performance
power powersave
verify powersave powersave power
echo balance_performance > /sys/devices/system/cpu/cpufreq/policy0/energy_performance_preference
power apply
verify powersave powersave power
"""

# logind checks the caller's active seat. Spawn inside Niri with isolated state.
BRIGHTNESS = r"""
set -eu
export XDG_STATE_HOME=/run/m12-brightness
cd /sys/class/backlight/intel_backlight
test ! -w brightness
test ! -w /var/lib/power
test ! -w /sys/devices/system/cpu/cpufreq/policy0/energy_performance_preference
old=$(cat brightness)
test "$old" = ORIGINAL_RAW
reset() {
    busctl call org.freedesktop.login1 /org/freedesktop/login1/session/self \
        org.freedesktop.login1.Session SetBrightness ssu backlight intel_backlight "$old"
    test "$(cat brightness)" = "$old"
}
trap reset EXIT
target=TARGET_RAW
power brightness TARGET_PERCENT
test "$(cat brightness)" = "$target"
reset
power brightness restore
test "$(cat brightness)" = "$target"
reset
trap - EXIT
echo "Desktop brightness $old -> $target -> $old -> restored $target -> $old" > "$XDG_STATE_HOME/result"
"""

WAIT = f"""
set -eu
niri msg action spawn -- /bin/sh -ec {shlex.quote(BRIGHTNESS)}
for i in 1 2 3 4 5; do
    sleep 1
    if test -s /run/m12-brightness/result; then
        cat /run/m12-brightness/result
        exit 0
    fi
done
echo 'Desktop brightness test failed, see the Niri journal' >&2
exit 1
"""

CHECK = r"""
set -eu
grep -qx ID=buildroot /etc/os-release
grep -q 'root=PARTUUID=ce20d5cf-ac56-402d-b46a-7c7953a1a602' /proc/cmdline
grep -q UX5406SA /sys/class/dmi/id/product_name
systemctl is-active niri
systemctl is-active power-low.timer
journalctl -b -u systemd-logind --no-pager | grep 'Watching system buttons .*Lid Switch'
journalctl -b -u systemd-logind --no-pager | grep 'Watching system buttons .*Power Button'
for key in PowerKey PowerKeyLongPress RebootKey RebootKeyLongPress SuspendKey SuspendKeyLongPress \
           HibernateKey HibernateKeyLongPress LidSwitch LidSwitchDocked LidSwitchExternalPower; do
    busctl get-property org.freedesktop.login1 /org/freedesktop/login1 \
        org.freedesktop.login1.Manager "Handle$key" | grep -qx 's "ignore"'
done
desktop() {
    systemd-run --quiet --wait --collect --pipe --uid=desktop "$@"
}
status=$(desktop /usr/bin/power status)
echo "$status"
if grep -qx 1 /sys/class/power_supply/AC0/online; then ac=online; else ac=offline; fi
echo "$status" | grep -qx "AC: $ac"
bat=/sys/class/power_supply/BAT0
echo "$status" | grep -q "^BAT0: $(cat "$bat/capacity")% $(cat "$bat/status"),"
echo "$status" | grep -q '^Estimate: '
original=$(echo "$status" | grep '^Mode: ')
trap 'systemctl start power.service' EXIT
systemd-run --quiet --wait --collect --pipe -p TemporaryFileSystem=/var/lib/power:mode=0755 \
    /bin/sh -ec MODES_SCRIPT
systemctl start power.service
trap - EXIT
restored=$(desktop /usr/bin/power status | grep '^Mode: ')
test "$restored" = "$original"
echo "Restored $restored"
desktop -p RuntimeDirectory=m12-brightness -p RuntimeDirectoryMode=0700 \
    -E NIRI_SOCKET=$(echo /run/user/1000/niri*.sock) /bin/sh -ec WAIT_SCRIPT
"""


def build_script(old, maximum):
    # The target's minimal BusyBox ash has no arithmetic expansion.
    current = (old * 100 + maximum // 2) // maximum
    percent = current - 5 if current > 5 else current + 5
    target = max(1, (percent * maximum + 50) // 100)
    wait = (WAIT.replace("ORIGINAL_RAW", str(old)).replace("TARGET_RAW", str(target))
            .replace("TARGET_PERCENT", str(percent)))
    return CHECK.replace("MODES_SCRIPT", shlex.quote(MODES)).replace("WAIT_SCRIPT", shlex.quote(wait))


if __name__ == "__main__":
    panel = "/sys/class/backlight/intel_backlight"
    values = subprocess.check_output([*SSH, f"cat {panel}/brightness {panel}/max_brightness"])
    subprocess.run([*SSH, build_script(*map(int, values.split()))], check=True)
