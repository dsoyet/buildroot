"""Render or install the restricted M23 builder on an initialized 7945HX."""
import argparse
from pathlib import Path
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import remote

ROOT = "/var/lib/machines/br-m23"
UNIT = "buildroot-m23-laptop"


def worker(writable=None, *, background=False):
    args = ["systemd-run", "-q", "--expand-environment=no", "--collect",
            "-p", "RootDirectory=" + ROOT, "-p", "WorkingDirectory=/work",
            "-p", "MountAPIVFS=yes", "-p", "PrivateNetwork=yes",
            "-p", "PrivateDevices=yes", "-p", "PrivateTmp=yes",
            "-p", "ProtectSystem=strict", "-p", "NoNewPrivileges=yes",
            "-p", "MemoryMax=48G", "-p", "CPUWeight=70",
            "--setenv=PATH=/usr/bin:/bin:/usr/sbin:/sbin", "--setenv=HOME=/tmp",
            "--setenv=USER=brhello", "--setenv=LOGNAME=brhello"]
    if writable:
        args.extend(["-p", "ReadWritePaths=+/work/" + writable])
    if background:
        args.extend(["--unit=" + UNIT, "-p", "KillSignal=SIGINT", "-p", "TimeoutStopSec=120"])
    else:
        args.extend(["--pipe", "--wait"])
    return [*args, "/usr/bin/setpriv", "--reuid=1000", "--regid=1000", "--clear-groups",
            "--no-new-privs", "/bin/bash", "-ec"]


def gateway():
    read = shlex.join(worker())
    receive = shlex.join(worker("os.git"))
    build = shlex.join(worker("job", background=True))
    script = shlex.quote(Path(__file__).with_name("os-remote.sh").read_text())
    return rf"""#!/run/current-system/sw/bin/bash
# Buildroot UX5406SA
set -euo pipefail
case "$SSH_ORIGINAL_COMMAND" in
    "git-upload-pack 'os.git'") exec {read} 'exec git-upload-pack os.git' ;;
    "git-receive-pack 'os.git'") exec {receive} 'exec git-receive-pack os.git' ;;
    "m19 status")
        systemctl show {UNIT} -p ActiveState,Result,MemoryCurrent,TasksCurrent || :
        exec {read} 'if test -f job/state; then cat job/state; fi' ;;
    "m19 logs") exec journalctl -u {UNIT} -n 80 -f --no-pager ;;
    "m19 cancel") exec systemctl stop {UNIT} ;;
esac
[[ $SSH_ORIGINAL_COMMAND =~ ^m19\ (build|resume|export|checksum)\ ([0-9a-f]{{40}})$ ]] || exit 64
action=${{BASH_REMATCH[1]}}
rev=${{BASH_REMATCH[2]}}
case $action in
    build|resume) exec {build} {script} bash "$action" "$rev" ;;
    *) exec {read} {script} bash "$action" "$rev" ;;
esac
"""


# The local GitHub checkout may itself be shallow. Copy just its checked-out
# commit with Git transport. Never link to its objects or inherit its config.
INIT = r"""
set -euo pipefail
rev=$(git -C repo rev-parse --verify HEAD)
[[ $rev =~ ^[0-9a-f]{40}$ ]]
git -C repo diff --exit-code HEAD -- external/m23
git -C repo cat-file -e "$rev:external/m23/package.sh"
if ! test -f os.git/HEAD; then
    git init -q --bare --initial-branch=main os.git
fi
cd os.git
if ! git show-ref --quiet --verify refs/heads/main; then
    git fetch -q --no-tags --depth=1 --update-shallow file:///work/repo HEAD:refs/heads/main
fi
test "$(git rev-parse refs/heads/main)" = "$rev"
git config receive.denyNonFastForwards true
git config receive.denyDeletes true
git config receive.fsckObjects true
cat >hooks/pre-receive <<'EOF'
#!/bin/bash
set -eu
while read -r old new ref; do
    [[ $old =~ ^0{40}$ && $new =~ ^[0-9a-f]{40}$ && $ref = "refs/ux/$new" ]] || exit 1
    git merge-base --is-ancestor refs/heads/main "$new"
done
EOF
chmod 700 hooks/pre-receive
echo "Pinned M23 builder to $rev"
"""


def install():
    remote.ssh(f"""set -eu
test "$(hostname)" = rar8x
test ! -L /root/ux-builder
if test -e /root/ux-builder; then grep -qxF '# Buildroot UX5406SA' /root/ux-builder; fi
if systemctl is-active --quiet {UNIT}; then exit 1; fi
cd {ROOT}/work
test -d repo/.git && test -d out || exit 1
for dir in job os.git; do
    test ! -L "$dir"
    install -d -o 1000 -g 1000 -m700 "$dir"
done
{shlex.join([*worker("os.git"), INIT])} </dev/null
cd /root
umask 077
tmp=$(mktemp .ux-builder.XXXXXXXX)
trap 'rm -f "$tmp"' EXIT
cat >"$tmp"
grep -qxF '# Buildroot UX5406SA' "$tmp"
bash -n "$tmp"
chmod 700 "$tmp"
mv "$tmp" ux-builder
""", input=gateway().encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true")
    if parser.parse_args().install:
        install()
    else:
        sys.stdout.reconfigure(newline="\n")
        print(gateway(), end="")
