"""Render the builder's root-owned, restricted SSH command."""
import shlex
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import remote


def gateway():
    unit = "buildroot-ux-laptop"
    work = shlex.join(remote.worker("os"))
    repo = shlex.join(remote.worker("os.git"))
    build = shlex.join(remote.worker("os", unit=unit))
    return f"""#!/run/current-system/sw/bin/bash
set -euo pipefail
case "$SSH_ORIGINAL_COMMAND" in
    "git-upload-pack 'os.git'")
        exec {repo} 'exec git-upload-pack os.git' ;;
    "git-receive-pack 'os.git'")
        exec {repo} 'exec git-receive-pack os.git' ;;
    status)
        systemctl show {unit} -p ActiveState,Result,MemoryCurrent,TasksCurrent || :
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
    build|resume) exec {build} "$cmd" ;;
    *) exec {work} "$cmd" ;;
esac
"""


if __name__ == "__main__":
    sys.stdout.reconfigure(newline="\n")
    print(gateway(), end="")
