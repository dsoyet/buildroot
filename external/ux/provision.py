"""Enroll this UX5406SA without exporting its private key or reusing the CS64 identity."""
import hashlib
import re
import shlex
import subprocess
import tempfile
from pathlib import Path

import m10
import remote
from external.m17.gateway import gateway
from external.ux.update import run, ssh

HOME = "/home/desktop"
PROJECT = HOME + "/buildroot"
HOST = "192.168.1.3"


def desktop(script, data=None):
    return subprocess.check_output([*ssh, "systemd-run --quiet --wait --collect --pipe --uid=desktop "
        "-E HOME=/home/desktop --working-directory=/home/desktop /bin/sh -ec " + shlex.quote(script)],
        input=data, timeout=90)


def builder(script, data=None):
    return remote.ssh(script, input=data, stdout=subprocess.PIPE).stdout


def enroll():
    run(Path(__file__).with_name("check.sh").read_text())
    builder(f'test "$(hostname)" = rar8x && test -d {m10.BASE}/m51/host')
    host_key = builder("cat /etc/ssh/ssh_host_ed25519_key.pub").decode().split()
    if host_key[0] != "ssh-ed25519" or not re.fullmatch(r"[A-Za-z0-9+/]{68}", host_key[1]):
        raise ValueError("Unexpected host key")
    keygen = builder(f"cat {m10.BASE}/m51/build/openssh-10.6p2/ssh-keygen")
    if hashlib.sha256(keygen).hexdigest() != "40d2d4bc50526b5e678d7f6717b2d573f49ce6f32800d20eb7bd327fbc15a67a":
        raise ValueError("Unverified target ssh-keygen")
    public = desktop("""umask 077
mkdir -p .ssh
cd .ssh
if ! test -e id_ux_build; then
    test ! -e id_ux_build.pub
    test ! -e /run/user/1000/ux-keygen
    trap 'rm -f /run/user/1000/ux-keygen' EXIT
    cat >/run/user/1000/ux-keygen
    chmod 700 /run/user/1000/ux-keygen
    /run/user/1000/ux-keygen -q -t ed25519 -C UX5406SA -N '' -f id_ux_build
fi
cat id_ux_build.pub
""", keygen).decode().strip()
    if not re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/]{68} UX5406SA", public):
        raise ValueError("Unexpected device identity")
    # Provision the same fixed command for this key only. Never replace operator access.
    key = 'restrict,command="/root/ux-builder" ' + public
    builder(f"""set -eu
umask 077
install -d -o 1000 -g 1000 -m700 {m10.BASE}/os {m10.BASE}/os.git
install -d -m700 /root/.ssh
cd /root
test ! -L ux-builder
if test -e ux-builder; then grep -qxF '# Buildroot UX5406SA' ux-builder; fi
file=$(mktemp /root/.ux-builder.XXXXXXXX)
cat >"$file"
bash -n "$file"
chmod 700 "$file"
mv "$file" ux-builder
auth=.ssh/authorized_keys
test ! -L "$auth"
touch "$auth"
if ! grep -qxF {shlex.quote(key)} "$auth"; then
    if grep -qF {shlex.quote(public.split()[1])} "$auth"; then exit 1; fi
    echo {shlex.quote(key)} >> "$auth"
fi
""", (gateway() + "# Buildroot UX5406SA\n").encode())
    config = f"""Host ux-builder
    HostName {HOST}
    User root
    IdentityFile ~/.ssh/id_ux_build
    IdentitiesOnly yes
    UserKnownHostsFile ~/.ssh/ux_known_hosts
    StrictHostKeyChecking yes
    BatchMode yes
    ConnectTimeout 8
"""
    for name, data in (("ux_known_hosts", f"{HOST} ssh-ed25519 {host_key[1]}\n"), ("config", config)):
        desktop(f"""umask 077
cd .ssh
if test -e {name}; then diff {name} -; else cat >{name}; fi""", data.encode())
    print(desktop("ssh -T ux-builder status").decode(), flush=True)


def provision(out):
    revision = (out / "ux.manifest").read_text().splitlines()[0].split()[1]
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Invalid source revision")
    enroll()
    # Seed the bare repository with one checked Git history, omitting all working files.
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "source.bundle"
        subprocess.run(["git", "bundle", "create", archive, "main"], check=True)
        builder(shlex.join([*remote.worker("os.git"), f"""
set -eu
test -f os.git/HEAD || git init -q --bare --initial-branch=main os.git
cat >/tmp/source.bundle
cd os.git
git fetch -q /tmp/source.bundle refs/heads/main:refs/heads/main
git merge-base --is-ancestor {revision} refs/heads/main
git config receive.denyNonFastForwards true
git config receive.denyDeletes true
"""]), archive.read_bytes())
    print(desktop(f"""
if ! test -e buildroot; then git clone ux-builder:os.git buildroot; fi
cd buildroot
test "$(git remote get-url origin)" = ux-builder:os.git
git rev-parse HEAD
git status --short --branch
""").decode())
