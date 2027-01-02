"""Check numeric ownership and modes directly in the decompressed newc stream."""

import stat
import sys
from pathlib import Path


def account(table, name):
    for line in Path("etc", table).read_text().splitlines():
        fields = line.split(":")
        if fields[0] == name:
            return int(fields[2]), int(fields[3]) if table == "passwd" else 0
    sys.exit(f"Missing account: {name}")


def read(size):
    data = sys.stdin.buffer.read(size)
    if len(data) != size:
        sys.exit("Truncated newc archive")
    return data


directory = stat.S_IFDIR
regular = stat.S_IFREG
required = {
    name: (directory | 0o755, 0, 0) for name in (".", "etc", "etc/ssh", "home", "var/empty")
}
required.update({
    "root": (directory | 0o700, 0, 0),
    "home/share": (directory | 0o700, 1000, 1000),
    "tmp": (directory | 0o1777, 0, 0),
    "etc/shadow": (regular | 0o600, 0, 0),
    "usr/libexec/dbus-daemon-launch-helper": (
        regular | 0o4750, 0, account("group", "dbus")[0]
    ),
})
overlay = Path(__file__).with_name("rootfs")
for path in overlay.rglob("*"):
    if path.is_file():
        required.setdefault(str(path.relative_to(overlay)),
                            (regular | 0o644, 0, 0))
if Path("etc/ssh/ssh_host_ed25519_key").exists():
    for name in ("ssh/authorized_keys", "ssh/ssh_host_ed25519_key", "wpa_supplicant.conf"):
        required["etc/" + name] = (regular | 0o600, 0, 0)
if Path("var/tmp").is_dir():
    required["var/tmp"] = (directory | 0o1777, 0, 0)
if Path("var/log/journal").is_dir():
    required["var/log/journal"] = (directory | 0o2755, 0, account("group", "systemd-journal")[0])
if Path("var/lib/systemd/network").is_dir():
    required["var/lib/systemd/network"] = (directory | 0o755, *account("passwd", "systemd-network"))

seen = set()
while True:
    header = read(110)
    if header[:6] != b"070701":
        sys.exit("Expected newc archive")
    fields = [int(header[i:i+8], 16) for i in range(6, 110, 8)]
    mode, uid, gid = fields[1:4]
    size, length = fields[6], fields[11]
    name = read(length)[:-1].decode().removeprefix("./")
    read(-(110 + length) % 4)
    if name == "TRAILER!!!":
        break
    if name.startswith("etc/ssh/ssh_host_") and name != "etc/ssh/ssh_host_ed25519_key":
        sys.exit(f"Unexpected host key: {name}")
    if name in seen or name in ("usr/bin/bwrap", "etc/ssh/operator.pub"):
        sys.exit(f"Unexpected entry: {name}")
    seen.add(name)
    # Linux ignores symlink mode bits. Their parent directories are checked.
    unsafe = uid or gid or (not stat.S_ISLNK(mode) and mode & 0o7022)
    if name in required:
        unsafe = required.pop(name) != (mode, uid, gid)
    if unsafe:
        sys.exit(f"Unsafe permissions: {mode:o} {uid}:{gid} {name}")
    while size:
        size -= len(read(min(size, 1024 * 1024)))
    read(-fields[6] % 4)

if required or any(sys.stdin.buffer.read()):
    sys.exit(f"Incomplete or unexpected archive: {list(required)}")
print(f"Permissions verified for {len(seen)} entries")
