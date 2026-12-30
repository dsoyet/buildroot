"""Exercise one clean M19 installation and a second boot on disposable KVM disks."""
from compression import zstd
import os
from pathlib import Path
import re
import shlex
import subprocess
from tempfile import TemporaryDirectory

import m10
import m18vm
import remote


GUEST = r"""#!/bin/sh
set -eu
if [ "$1" != user ]; then
    test -d /sys/firmware/efi
    test "$(cat /proc/1/comm)" = systemd
    test "$(cat /usr/lib/m19-profile)" = qemu
    grep '/home/share ext4 rw,nosuid,nodev' /proc/mounts
    systemctl is-active desktop-storage.service
    systemctl is-active user@1000.service
    grep -Eq '^share:x:1000:1000:.*:/home/share:/usr/bin/desktop-shell$' /etc/passwd
    grep -q '^share:x:1000:' /etc/group
    ls -ldn /home/share | grep -E '^drwx------[[:space:]]+[0-9]+[[:space:]]+1000[[:space:]]+1000'
    systemd-run --quiet --pipe --wait --uid=share /bin/sh /run/cache/test.sh user "$1"
    if [ "$1" = install ]; then
        echo system-saved >/etc/m19-acceptance
        os save
    else
        grep -q ' m19.kind=private ' /proc/cmdline
        test "$(cat /etc/m19-acceptance)" = system-saved
        # Inspect the running UKI's mount point after checking both disk markers.
        systemctl stop user@1000.service
        sync
        umount /home/share
        test "$(find /home/share)" = /home/share
    fi
    echo "M19-$1-PASS"
    exit 0
fi

set -a
. /etc/share.env
set +a
cd "$HOME"
if [ "$2" = install ]; then
    test "$HOME" = /home/share
    test -z "${CARGO_HOME+x}"
    test -z "$(cargo install --list)"
    export CARGO_TARGET_DIR="$HOME/.cache/cargo-target"
    cp -R /run/cache/cargo/. "$HOME/.cargo/"
    export CARGO_PROFILE_RELEASE_OPT_LEVEL=0 CARGO_PROFILE_RELEASE_DEBUG=0
    export CARGO_PROFILE_RELEASE_LTO=false CARGO_PROFILE_RELEASE_CODEGEN_UNITS=64
    export CARGO_PROFILE_RELEASE_STRIP=symbols CARGO_NET_GIT_FETCH_WITH_CLI=true CARGO_TERM_COLOR=never
    export UV_NO_PROGRESS=1
    /bin/sh /run/cache/install.sh
    cargo uninstall pinyin
    test ! -e "$HOME/.cargo/bin/pinyin"
    /bin/sh -e /run/cache/reinstall.sh
    /bin/sh /run/cache/codex-test.sh
    echo home-marker >.config/acceptance
    echo file-marker >/home/share/files/probe
else
    test "$(cat .config/acceptance)" = home-marker
    test "$(cat /home/share/files/probe)" = file-marker
    records=$(cargo install --list)
    echo "M19-CARGO-LIST"
    echo "$records"
    echo "M19-CARGO-END"
    for app in pinyin terminal player files panel nu niri bwrap codex uv uvx deno mise; do
        test -x "$HOME/.cargo/bin/$app"
        echo "$records" | grep -Eq "^[[:space:]]+$app\$"
    done
fi
python -c 'import sys; assert sys.version_info[:2] == (3, 12); print(sys.version)'
deno eval 'console.log("JavaScript OK")'
deno eval 'const n: number = 42; console.log(n)'
test -d .local/share/uv/python
test -d .local/share/mise/installs/go
test -x .local/share/mise/shims/go
test -s .config/mise/config.toml
python /run/cache/tests/nushell.py
test -s .config/nushell/mise.nu
mise ls
go version
go env GOROOT GOPATH
if [ "$2" = install ]; then
    printf '%s\n' 'package main' 'import "fmt"' 'func main() { fmt.Println("Go OK") }' >src/m19.go
    test "$(go run src/m19.go)" = 'Go OK'
    rm src/m19.go
fi
"""


def host(script):
    return "cd " + m10.BASE + " && exec " + shlex.join([
        "setpriv", "--reuid=1000", "--regid=1000", "--clear-groups", "--no-new-privs",
        "env", "HOME=/tmp", "bash", "--noprofile", "--norc", "-ec", script])


def fetch_guest(work, out):
    """Transfer the powered-off synthetic test disk, including Cargo's real records."""
    if not re.fullmatch(r"m19/vm-[A-Za-z0-9]{6}", work):
        raise ValueError("Unexpected KVM workspace")
    disk = out / "data.raw"
    if disk.exists():
        raise FileExistsError("Move the existing disposable data.raw before importing a new disk")
    command = host(f"""cd {work}
test -f data.raw && test ! -L data.raw
grep -aq '^M19-reboot-PASS' reboot.log
exec flock -sn data.raw zstd -q -1 -T4 -c data.raw""")
    temp = out / "data.raw.partial"
    temp.touch(exist_ok=False)
    if os.name == "nt":
        subprocess.run(["fsutil", "sparse", "setflag", temp], check=True)
    with temp.open("r+b") as f, subprocess.Popen([*remote.SSH, command], stdout=subprocess.PIPE) as proc:
        zero = bytes(1 << 20)
        with zstd.open(proc.stdout, "rb") as stream:
            while chunk := stream.read(len(zero)):
                if chunk == zero:
                    f.seek(len(chunk), os.SEEK_CUR)
                else:
                    f.write(chunk)
        if proc.wait() or f.tell() != 40 << 30:
            raise RuntimeError("Incomplete KVM test disk")
        f.truncate()
    temp.rename(disk)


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
    for name in ("codex-test.sh", "tests/codex-pty.c", "tests/nushell.py"):
        files["inputs/" + name] = src / name
    work = remote.ssh(host("mktemp -d m19/vm-XXXXXX"), capture_output=True, text=True).stdout.strip()
    if not re.fullmatch(r"m19/vm-[A-Za-z0-9]{6}", work):
        raise ValueError("Unexpected KVM workspace")
    print(f"KVM workspace {m10.BASE}/{work}", flush=True)
    remote.ssh(host(f"cd {work}; tar xf -; exec bash kvm.sh"), input=m10.archive(files))
    print(f"M19 KVM passed. Remote data image {m10.BASE}/{work}/data.raw")
    fetch_guest(work, Path("dist/m19/qemu"))


if __name__ == "__main__":
    main()
