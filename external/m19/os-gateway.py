"""Extend an enrolled M18 forced command without changing its SSH identity."""
import argparse
from pathlib import Path
import runpy
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import remote


def gateway():
    unit = "buildroot-m19-laptop"
    work = shlex.join(remote.worker("os19"))
    build = shlex.join(remote.worker("os19", unit=unit))
    script = shlex.quote(Path(__file__).with_name("os-remote.sh").read_text())
    # All strings from SSH are either checked enums or full hex revisions.
    prefix = rf"""case "$SSH_ORIGINAL_COMMAND" in
    "m19 status")
        systemctl show {unit} -p ActiveState,Result,MemoryCurrent,TasksCurrent || :
        exec {work} 'if test -f os19/state; then cat os19/state; fi' ;;
    "m19 logs") exec journalctl -u {unit} -n 80 -f --no-pager ;;
    "m19 cancel") exec systemctl stop {unit} ;;
esac
if [[ $SSH_ORIGINAL_COMMAND =~ ^m19\ (build|resume|export|checksum)\ ([0-9a-f]{{40}})$ ]]; then
    action=${{BASH_REMATCH[1]}}
    rev=${{BASH_REMATCH[2]}}
    case $action in
        build|resume) exec {build} {script} bash "$action" "$rev" ;;
        *) exec {work} {script} bash "$action" "$rev" ;;
    esac
fi
"""
    legacy = runpy.run_path(str(Path(__file__).resolve().parents[1] / "m18/os-gateway.py"))
    return legacy["gateway"]().replace("set -euo pipefail\n", "set -euo pipefail\n" + prefix, 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", help="Upgrade an enrolled 7945HX gateway")
    if parser.parse_args().install:
        remote.ssh(f"""set -eu
test "$(hostname)" = rar8x
cd /root
test ! -L ux-builder
grep -qxF '# Buildroot UX5406SA' ux-builder
test -d {remote.ROOT}{remote.HOME}/os.git
install -d -o 1000 -g 1000 -m700 {remote.ROOT}{remote.HOME}/os19
umask 077
tmp=$(mktemp .ux-builder.XXXXXXXX)
trap 'rm -f "$tmp"' EXIT
cat > "$tmp"
bash -n "$tmp"
chmod 700 "$tmp"
mv "$tmp" ux-builder
""", input=gateway().encode())
    else:
        sys.stdout.reconfigure(newline="\n")
        print(gateway(), end="")
