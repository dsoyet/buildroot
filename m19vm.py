"""Check the KVM-installed desktop on WHPX/Venus and boot without storage."""
import base64
import hashlib
from pathlib import Path
import re
import struct
import subprocess
from tempfile import mkdtemp
import time
from uuid import UUID

import m18vm


START = r"""set -eu
trap 'poweroff' EXIT
test -d /sys/firmware/efi
test "$(cat /proc/1/comm)" = systemd
test "$(cat /usr/lib/m19-profile)" = qemu
os version
"""

MAINTENANCE_BASE = r"""
if grep -q ' /home/share ' /proc/self/mountinfo || systemctl is-active --quiet niri; then exit 1; fi
test "$(find /home/share)" = /home/share
systemctl is-active sshd
"""
MAINTENANCE = MAINTENANCE_BASE + r"""
systemd-run --quiet --wait --pipe --uid=share /usr/bin/desktop-shell -c '
    test "$SHELL" = /bin/sh && test "$PATH" = /usr/bin && cargo --version && rustc --version'
"""

DESKTOP = r"""
grep ' /home/share rw.* - ext4 ' /proc/self/mountinfo
systemctl is-active desktop-storage.service
bin=/home/share/.cargo/bin
runtime=/run/user/1000
desktop() {
    systemd-run --quiet --wait --pipe --uid=share -E HOME=/home/share \
        -E XDG_RUNTIME_DIR="$runtime" -E NIRI_SOCKET="$socket" "$@"
}
for attempt in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    set -- "$runtime"/niri.*.sock
    socket=$1
    if [ -S "$socket" ] && desktop "$bin/niri" msg --json focused-window >/tmp/window &&
       grep -Eq '"app_id":[[:space:]]*"terminal"' /tmp/window; then break; fi
    sleep 2
done
cat /tmp/window
grep -Eq '"app_id":[[:space:]]*"terminal"' /tmp/window
systemctl is-active niri.service
sleep 1
for app in niri terminal nu pinyin files panel; do
    found=no
    for exe in /proc/[0-9]*/exe; do
        [ "$(readlink "$exe")" = "$bin/$app" ] || continue
        dir=$(dirname "$exe")
        grep -Eq '^Uid:[[:space:]]+1000[[:space:]]+1000[[:space:]]' "$dir/status"
        if [ "$app" = niri ] || [ "$app" = terminal ]; then
            tr '\000' '\n' <"$dir/environ" | grep -q '^PATH=/home/share/.cargo/bin:/home/share/.local/bin:/home/share/.local/share/mise/shims:/usr/bin$'
        fi
        if [ "$app" = terminal ]; then
            grep -q libvulkan_virtio "$dir/maps"
            grep -q libwayland-client "$dir/maps"
            terminal=$(basename "$dir")
        elif [ "$app" = nu ]; then
            grep -Eq "^PPid:[[:space:]]+$terminal\$" "$dir/status" || continue
        fi
        echo "$dir $bin/$app"
        found=yes
        break
    done
    test "$found" = yes
done

# Read back the focused Wayland surface. Keep the transfer on the VM serial
# console so a screenshot never requires a writable host share or extra disk.
desktop "$bin/niri" msg action screenshot-window --path "$runtime/terminal.png"
sleep 1
test -s "$runtime/terminal.png"
desktop "$bin/nu" -n -c 'print ("M19-PNG=" + (open --raw /run/user/1000/terminal.png | encode base64))'
"""

DEVICE = r"""
cat >/tmp/codex-pty.c <<'END_C'
@SOURCE@
END_C
desktop /bin/sh -ec '
    set -a
    . /etc/share.env
    set +a
    umask 077
    export TERM=xterm-256color CODEX_HOME="$XDG_RUNTIME_DIR/device-test"
    mkdir "$CODEX_HOME"
    gcc -std=c11 -Wall -Wextra -Werror /tmp/codex-pty.c -lutil -o "$CODEX_HOME/pty"
    "$CODEX_HOME/pty" device
    test ! -e "$CODEX_HOME/auth.json"'
"""

SUCCESS = "\nsync\necho M19-OK\nexit\n"


def esp(out, work):
    from pyfatfs.PyFat import PyFat
    from pyfatfs.PyFatFS import PyFatFS

    disk = work / "esp.raw"
    size = 2 << 30
    with disk.open("xb") as file:
        file.seek(446)
        file.write(struct.pack("<B3xB3xII", 0x80, 0xef, 2048, size // 512))
        file.seek(510)
        file.write(b"\x55\xaa")
    fs = PyFat(offset=1 << 20)
    fs.mkfs(str(disk), fat_type=32, size=size, label="M19ESP")
    fs.close()
    with PyFatFS(str(disk), offset=1 << 20) as fs:
        fs.makedirs("EFI/Linux")
        fs.writebytes("EFI/Linux/buildroot.efi", (out / "buildroot.efi").read_bytes())


def command(work, desktop, test, data=None):
    args = m18vm.command(work, False, desktop)
    args[args.index("virtio-blk-pci,drive=esp,serial=m18-esp")] = "virtio-blk-pci,drive=esp,serial=m19-esp"
    if desktop:
        disk = data or work.parent / "data.raw"
        if disk.is_symlink() or not disk.is_file():
            raise ValueError(f"Missing KVM test image at {disk}")
        with disk.open("rb") as file:
            file.seek(1024)
            sb = file.read(136)
        if sb[56:58] != b"\x53\xef" or UUID(bytes=sb[104:120]) != UUID("9873f967-b132-4fb4-86ec-61340155da86"):
            raise ValueError("Expected the M19 test ext4 UUID")
        if test and (work / "home.qcow2").exists():
            # A disposable, persistent overlay for tests spanning UKI revisions.
            args += ["-drive", "file=home.qcow2,format=qcow2,if=virtio"]
        else:
            args += ["-drive", f"file={disk.resolve()},format=raw,if=virtio" + (",snapshot=on" if test else "")]
    return args


def check_frame(work, log):
    marker = re.search(rb"^M19-PNG=([A-Za-z0-9+/=]+)\r?$", log, re.M)
    if not marker:
        raise RuntimeError("Missing Terminal screenshot")
    png = work / "terminal.png"
    png.write_bytes(base64.b64decode(marker[1], validate=True))
    pixels = subprocess.check_output([
        "ffmpeg", "-v", "error", "-nostdin", "-i", png, "-frames:v", "1",
        "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1",
    ])
    if len(pixels) < 240 * 140 or sum(p > 100 for p in pixels) < 100 or min(pixels) >= 60:
        raise RuntimeError(f"Missing light text or dark background in {png}")
    print(f"Terminal frame verified in {png}")


def boot(work, desktop, checks=None, data=None, extra=(), timeout=120, vm_command=None):
    phase = "desktop" if desktop else "maintenance"
    log = work / f"{phase}.log"
    if checks is None:
        checks = MAINTENANCE
        if desktop:
            checks = DESKTOP + DEVICE.replace("@SOURCE@", Path("external/m19/tests/codex-pty.c").read_text())
    script = (START + checks + SUCCESS).encode()
    (work / "test.raw").write_bytes(script + b" " * (-len(script) % 512))
    args = (vm_command or command(work, desktop, True, data)) + [
        "-drive", "file=test.raw,format=raw,if=virtio,readonly=on", *extra]
    start = time.monotonic()
    with log.open("wb") as output, subprocess.Popen(
        args, cwd=work, stdin=subprocess.PIPE, stdout=output, stderr=subprocess.STDOUT, bufsize=0
    ) as vm:
        try:
            while vm.poll() is None and time.monotonic() - start < 120:
                buf = log.read_bytes()
                if b"BusyBox v" in buf and b"# " in buf:
                    elapsed = time.monotonic() - start
                    print(f"{phase} shell in {elapsed:.1f}s", flush=True)
                    for byte in b"exec sh /dev/vdc\n" if desktop else b"exec sh /dev/vdb\n":
                        vm.stdin.write(bytes([byte]))
                        time.sleep(0.05)
                    break
                time.sleep(0.2)
            else:
                raise RuntimeError(f"No serial shell. Check {log}")
            if vm.wait(timeout=timeout) or b"\nM19-OK\r" not in log.read_bytes():
                raise RuntimeError(f"Check {log}")
        finally:
            if vm.poll() is None:
                vm.kill()
    if desktop:
        check_frame(work, log.read_bytes())
    return elapsed


def launch(out: Path, test: bool):
    checks = out / "SHA256SUMS"
    if checks.exists():
        expected = dict(line.split()[::-1] for line in checks.read_text().splitlines())
        with (out / "buildroot.efi").open("rb") as image:
            if hashlib.file_digest(image, "sha256").hexdigest() != expected.get("buildroot.efi"):
                raise ValueError("Invalid M19 UKI checksum")
    work = Path(mkdtemp(prefix="whpx-", dir=out)) if test else out / "run"
    work.mkdir(exist_ok=True)
    print(f"M19 WHPX disks in {work}", flush=True)
    if not (work / "esp.raw").exists():
        esp(out, work)
    if test:
        boot(work, False)
        boot(work, True)
        print("M19 WHPX T07 T08 T12 passed")
    else:
        subprocess.run(command(work, True, False), cwd=work, check=True)
