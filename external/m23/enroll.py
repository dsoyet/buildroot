"""Register the UX5406SA build identity after a fresh M23 installation."""
import argparse
from ipaddress import IPv4Address
from pathlib import Path
import re
import shlex
import subprocess

from gateway import remote, worker


# Never retrieve authorized_keys or the device private key.
CHECK = r"""
set -eu
test "$(hostname)" = rar8x
cd /root
test ! -L ux-builder
grep -qxF '# Buildroot UX5406SA' ux-builder
auth=.ssh/authorized_keys
test ! -L .ssh
if test -e .ssh; then test -d .ssh; fi
test ! -L "$auth"
if test -e "$auth"; then test -f "$auth"; fi
pattern='^restrict,command="/root/ux-builder" ssh-ed25519 [A-Za-z0-9+/]{68} UX5406SA$'
"""

FIRST = r"""
if test -f "$auth"; then
    test "$(grep -cF UX5406SA "$auth")" = 0
    test "$(grep -cF /root/ux-builder "$auth")" = 0
fi
"""

REPLACE = r"""
test -f "$auth"
test "$(grep -cE "$pattern" "$auth")" = 1
test "$(grep -cF UX5406SA "$auth")" = 1
test "$(grep -cF /root/ux-builder "$auth")" = 1
"""


def builder(command):
    return remote.ssh(command, stdout=subprocess.PIPE, timeout=60).stdout.decode().strip()


def register(public, first):
    # Recheck the operation under the lock. Insert before unrelated lines so
    # even a missing final newline on a pre-existing key is preserved.
    entry = 'restrict,command="/root/ux-builder" ' + public
    write = r"""
printf '%s\n' "$entry" >"$tmp"
if test -f "$auth"; then cat "$auth" >>"$tmp"; fi
""" if first else r"""
sed -E "s|$pattern|$entry|" "$auth" >"$tmp"
"""
    builder(CHECK + f"""
umask 077
{'test -d .ssh || mkdir .ssh' if first else 'test -d .ssh'}
exec 9<.ssh
flock -n 9
{FIRST if first else REPLACE}
entry={shlex.quote(entry)}
if test -f "$auth" && grep -qxF "$entry" "$auth"; then exit 0; fi
if test -f "$auth"; then test "$(grep -cF {shlex.quote(public.split()[1])} "$auth")" = 0; fi
tmp=$(mktemp .ssh/.authorized-keys.XXXXXXXX)
trap 'rm -f "$tmp"' EXIT
{write}
grep -qxF "$entry" "$tmp"
mv "$tmp" "$auth"
""")


def enroll(host, known_hosts, address, first):
    ssh = ["ssh", "-T", "-oBatchMode=yes", "-oConnectTimeout=10",
           "-oStrictHostKeyChecking=yes", "-oUpdateHostKeys=no"]
    if known_hosts:
        ssh.append("-oUserKnownHostsFile=" + str(known_hosts.resolve(strict=True)))
    ssh.append("root@" + str(host))

    def device(command, data=None):
        return subprocess.check_output([*ssh, command], input=data, timeout=60).decode().strip()

    def share(script, data=None):
        return device("systemd-run --quiet --wait --collect --pipe --uid=share "
                      "-E HOME=/home/share --working-directory=/home/share /bin/sh -ec "
                      + shlex.quote("umask 077\n" + script), data)

    revision = builder(CHECK + (FIRST if first else REPLACE) +
                       shlex.join([*worker(), "git --git-dir=os.git rev-parse refs/heads/main"]))
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Unexpected builder revision")
    host_key = builder("cat /etc/ssh/ssh_host_ed25519_key.pub").split()
    if host_key[0] != "ssh-ed25519" or not re.fullmatch(r"[A-Za-z0-9+/]{68}", host_key[1]):
        raise ValueError("Unexpected builder host key")

    device(f"""set -eu
grep -qx 'ASUS Zenbook S 14 UX5406SA_UX5406SA' /sys/class/dmi/id/product_name
grep -qx 'S676NL0W386565 *' /sys/class/block/nvme0n1/device/serial
grep -qx 'SAMSUNG MZVL21T0HCLR-00B00 *' /sys/class/block/nvme0n1/device/model
grep -qx PARTUUID=ce20d5cf-ac56-402d-b46a-7c7953a1a602 /sys/class/block/nvme0n1p5/uevent
grep -q " $(cat /sys/class/block/nvme0n1p5/dev) / /home/share rw,nosuid,nodev.* - ext4 " /proc/self/mountinfo
grep -q ' m19.profile=ux m19.rev={revision} m19.kind=private m19.home=share ' /proc/cmdline
systemctl is-active --quiet desktop-storage.service
test -x /usr/bin/ssh-keygen
""")
    public = share("""test ! -L .ssh
cd .ssh
for path in id_ux_build id_ux_build.pub ux_known_hosts config; do test ! -L "$path"; done
if ! test -e id_ux_build; then
    test ! -e id_ux_build.pub
    ssh-keygen -q -t ed25519 -C UX5406SA -N '' -f id_ux_build
fi
ssh-keygen -y -P '' -f id_ux_build
""")
    if not re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/]{68} UX5406SA", public):
        raise ValueError("Unexpected device public key")
    config = f"""Host ux-builder
    HostName {address}
    User root
    IdentityFile ~/.ssh/id_ux_build
    IdentitiesOnly yes
    UserKnownHostsFile ~/.ssh/ux_known_hosts
    HostKeyAlgorithms ssh-ed25519
    StrictHostKeyChecking yes
    UpdateHostKeys no
    BatchMode yes
    ConnectTimeout 8
"""
    for name, data in (("ux_known_hosts", f"{address} ssh-ed25519 {host_key[1]}\n"), ("config", config)):
        share(f"""cd .ssh
if test -e {name}; then diff {name} -; else cat >{name}; fi""", data.encode())
    register(public, first)
    print(share("os status"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", type=IPv4Address, default="192.168.50.120")
    parser.add_argument("--known-hosts", type=Path, help="Trusted device host key file on the controller")
    parser.add_argument("--builder-address", type=IPv4Address, default="192.168.1.3")
    parser.add_argument("--first-registration", action="store_true",
                        help="Add a new restricted key only on a builder without a UX registration")
    args = parser.parse_args()
    enroll(args.device, args.known_hosts, args.builder_address, args.first_registration)
