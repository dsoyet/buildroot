"""Exercise one clean M19 installation and a second boot on disposable KVM disks."""
from pathlib import Path
import re
import shlex
from tempfile import TemporaryDirectory

import m10
import m18vm
import remote


GUEST = r"""#!/bin/sh
set -eu
if [ "$1" != desktop ]; then
    test -d /sys/firmware/efi
    test "$(cat /proc/1/comm)" = systemd
    test "$(cat /usr/lib/m19-profile)" = qemu
    grep '/mnt ext4 rw,nosuid,nodev' /proc/mounts
    systemctl is-active desktop-storage.service
    systemd-run --quiet --pipe --wait --uid=desktop /bin/sh /run/cache/test.sh desktop "$1"
    if [ "$1" = install ]; then
        echo system-saved >/etc/m19-acceptance
        os save
    else
        grep -q ' m19.kind=private ' /proc/cmdline
        test "$(cat /etc/m19-acceptance)" = system-saved
        # Inspect the running UKI's mount point after checking both disk markers.
        sync
        umount /mnt
        test "$(find /mnt)" = /mnt
    fi
    echo "M19-$1-PASS"
    exit 0
fi

set -a
. /etc/desktop.env
set +a
cd "$HOME"
if [ "$2" = install ]; then
    test -z "$(cargo install --list)"
    cp -R /run/cache/cargo/. "$CARGO_HOME/"
    export CARGO_PROFILE_RELEASE_OPT_LEVEL=0 CARGO_PROFILE_RELEASE_DEBUG=0
    export CARGO_PROFILE_RELEASE_LTO=false CARGO_PROFILE_RELEASE_CODEGEN_UNITS=64
    export CARGO_PROFILE_RELEASE_STRIP=symbols CARGO_NET_GIT_FETCH_WITH_CLI=true CARGO_TERM_COLOR=never
    /bin/sh /run/cache/install.sh
    cargo uninstall pinyin
    test ! -e "$CARGO_HOME/bin/pinyin"
    /bin/sh -e /run/cache/reinstall.sh
    /bin/sh /run/cache/codex-test.sh
    echo home-marker >.config/acceptance
    echo file-marker >/mnt/files/probe
else
    test "$(cat .config/acceptance)" = home-marker
    test "$(cat /mnt/files/probe)" = file-marker
    records=$(cargo install --list)
    echo "M19-CARGO-LIST"
    echo "$records"
    echo "M19-CARGO-END"
    for app in pinyin terminal player files panel nu niri bwrap codex; do
        test -x "$CARGO_HOME/bin/$app"
        echo "$records" | grep -Eq "^[[:space:]]+$app\$"
    done
fi
"""


def host(script):
    return "cd " + m10.BASE + " && exec " + shlex.join([
        "setpriv", "--reuid=1000", "--regid=1000", "--clear-groups", "--no-new-privs",
        "env", "HOME=/tmp", "bash", "--noprofile", "--norc", "-ec", script])


def main():
    src = Path("external/m19")
    fw = Path("dist/winq/bin/bin/share")
    install = (src / "install.sh").read_text()
    pinyin, = [line for line in install.splitlines()
               if line.startswith("cargo install --locked --git https://github.com/dsoyet/pinyin ")]
    with TemporaryDirectory() as temp:
        template = Path(temp) / "template.fd"
        m18vm.variables(fw / "edk2-i386-vars.fd", template)
        files = {"template.fd": template.read_bytes(), "code.fd": (fw / "edk2-x86_64-code.fd").read_bytes(),
                 "kvm.sh": src / "kvm.sh", "inputs/test.sh": GUEST.encode(),
                 "inputs/install.sh": install.encode(), "inputs/reinstall.sh": (pinyin + "\n").encode()}
    for name in ("codex-test.sh", "tests/codex-pty.c"):
        files["inputs/" + name] = src / name
    work = remote.ssh(host("mktemp -d m19/vm-XXXXXX"), capture_output=True, text=True).stdout.strip()
    if not re.fullmatch(r"m19/vm-[A-Za-z0-9]{6}", work):
        raise ValueError("Unexpected KVM workspace")
    print(f"KVM workspace {m10.BASE}/{work}", flush=True)
    remote.ssh(host(f"cd {work}; tar xf -; exec bash kvm.sh"), input=m10.archive(files))
    print(f"M19 KVM passed. Remote data image {m10.BASE}/{work}/data.raw")


if __name__ == "__main__":
    main()
