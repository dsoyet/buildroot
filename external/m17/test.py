"""Explicit physical acceptance. Only an isolated branch changes on the private builder."""
from pathlib import Path
import re
import secrets
import shlex
import subprocess
import time

SSH = ["ssh", "-T", "-oBatchMode=yes", "-oConnectTimeout=8", "-oStrictHostKeyChecking=yes",
       "-oUserKnownHostsFile=dist/m10/known_hosts", "root@192.168.50.120"]
PROJECT = "/home/desktop/buildroot"
URL = "ux-builder:os.git"


def remote(command):
    return subprocess.check_output([*SSH, command], timeout=120, text=True).strip()


def desktop(script):
    return remote("systemd-run --quiet --wait --collect --pipe --uid=desktop "
                  "-E HOME=/home/desktop --working-directory=" + PROJECT +
                  " /bin/sh -ec " + shlex.quote(script))


def require(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def restore_history(state, commit):
    # Rollback normally keeps the outgoing release available. Do not leave
    # the temporary marker as the operator's next recovery target.
    require(len(state) == 3 and state[0] == state[1] and
            all(re.fullmatch("[0-9a-f]{64}", item) for item in state), "Invalid original history")
    require(re.fullmatch("[0-9a-f]{40}", commit), "Invalid marker")
    remote(f"""set -eu
umask 077
mkdir /run/ux-deploy
trap "nu -n -c 'rm /run/ux-deploy'" EXIT
cd /var/lib/ux
test ! -e pending
read base current previous <state
test "$base" = {state[0]} && test "$current" = {state[1]} || exit 1
test "$(head -n 1 "$previous")" = "UX5406SA {commit}"
for id in {state[0]} {state[2]}; do
    test "$(nu -n -c "open --raw $id | hash sha256")" = "$id"
done
test ! -e state.before-test
echo '{" ".join(state)}' >state.before-test
sync
mv state.before-test state
sync
""")
    require(remote("cat /var/lib/ux/state").split() == state, "Recovery history changed")


def test():
    token = secrets.token_hex(6)
    branch = f"m17-{token}"
    folder = f"dist/{branch}"
    work = f"{folder}/buildroot"
    baseline = desktop("os version")
    expected = Path(__file__).with_name("version").read_text().strip()
    require(baseline == expected, "Unexpected installed version")
    state = remote("cat /var/lib/ux/state").split()
    require(len(state) == 3 and state[0] == state[1] and re.fullmatch("[a-f0-9]{64}", state[0]),
            "Start with the adopted CS64 release")
    revision = remote(f"head -n 1 /var/lib/ux/{state[0]}").split()[1]
    require(re.fullmatch("[a-f0-9]{40}", revision), "Missing baseline revision")
    sentinel = f"cat {folder}/user-file; git rev-parse HEAD; git status --porcelain"
    desktop(f"mkdir -p dist; mkdir {folder}; echo {token} > {folder}/user-file")
    before = desktop(sentinel)
    version = f"{baseline}-{token}"
    commit = desktop(f"""
git clone {URL} {work}
cd {work}
git pull --ff-only >&2
git merge-base --is-ancestor {revision} HEAD
git checkout -b {branch} {revision} >&2
echo {version} > external/m17/version
git add external/m17/version
git -c user.name=UX5406SA -c user.email=ux@localhost commit -m 'Verify UX incremental build' >&2
git push origin HEAD:refs/heads/{branch}
git ls-remote origin refs/heads/{branch} | grep -q "^$(git rev-parse HEAD)"
git rev-parse HEAD
""")
    require(re.fullmatch("[a-f0-9]{40}", commit), commit)
    print("Desktop Git clone, pull, commit and push", branch, commit, flush=True)
    print(desktop(f"cd {work}; os build"), flush=True)
    # The starting SSH session has gone away. Each query is a fresh connection.
    end = time.monotonic() + 180
    while time.monotonic() < end:
        status = desktop("os status")
        if f"complete {commit}" in status:
            break
        require(not re.search(rf"(failed|cancelled) {commit}", status), status)
        time.sleep(2)
    else:
        raise TimeoutError(status)
    print(status, flush=True)
    exported = desktop(f"cd {work}; os export")
    print(exported, flush=True)
    match = re.fullmatch(rf"Verified /usr/bin/os\nVerified dist/ux/{commit}\.ux {commit} ([0-9a-f]{{64}})",
                         exported)
    require(match, "Expected exactly the version-only update")
    archive = f"{PROJECT}/{work}/dist/ux/{commit}.ux"
    print(remote(f"os update {archive} {commit} {match[1]}"), flush=True)
    require(desktop("os version") == version, "New version did not take effect")
    require(desktop(sentinel) == before, "User workspace changed")
    print(remote("os rollback"), flush=True)
    require(desktop("os version") == baseline and desktop(sentinel) == before,
            "Rollback or user data mismatch")
    require(remote("cat /var/lib/ux/state").split()[1] == state[1], "Original manifest not restored")
    restore_history(state, commit)
    print("Verified", baseline, "->", version, "->", baseline, "and unchanged user workspace")


if __name__ == "__main__":
    test()
