"""Print a root-owned forced SSH command for the device's restricted key."""
from pathlib import Path
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import remote


def container(directory):
    # The key can modify only the bare repository OR the isolated output.
    args = [s.replace("--resolv-conf=copy-host", "--resolv-conf=bind-host")
            for s in remote.CONTAINER]
    mount = f"{remote.HOME}/{directory}"
    args[1:1] = ["--read-only", "--tmpfs=/tmp", f"--bind={remote.ROOT}{mount}:{mount}"]
    return shlex.join(args)


if __name__ == "__main__":
    work = container("os")
    repo = container("os.git")
    unit = "buildroot-ux-laptop"
    sys.stdout.reconfigure(newline="\n")
    print(f"""#!/usr/bin/env bash
set -euo pipefail
case "$SSH_ORIGINAL_COMMAND" in
    "git-upload-pack 'os.git'")
        exec {repo} 'exec git-upload-pack os.git' ;;
    "git-receive-pack 'os.git'")
        exec {repo} 'exec git-receive-pack os.git' ;;
    status)
        systemctl show {unit} -p ActiveState,Result,MemoryCurrent,TasksCurrent
        exec {work} 'if test -f os/state; then cat os/state; fi' ;;
    logs)
        exec journalctl -u {unit} -n 80 -f --no-pager ;;
    cancel)
        exec systemctl stop {unit} ;;
esac
[[ $SSH_ORIGINAL_COMMAND =~ ^(build|resume|export|checksum)\\ ([0-9a-f]{{40}})$ ]] || exit 64
action=${{BASH_REMATCH[1]}}
rev=${{BASH_REMATCH[2]}}
cmd="exec bash m17/src/remote.sh $action $rev"
case $action in
    build|resume)
        exec systemd-run --expand-environment=no --collect --unit={unit} \\
            -p KillSignal=SIGINT -p TimeoutStopSec=120 -p MemoryMax=48G \\
            -p CPUWeight=70 -p TasksMax=4096 {work} "$cmd" ;;
    *) exec {work} "$cmd" ;;
esac""")
