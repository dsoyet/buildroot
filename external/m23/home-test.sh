#!/bin/sh
# Run as share after "systemctl start niri" and again with "reboot" on the next boot.
set -eu
grep -Eq '^Uid:[[:space:]]+1000[[:space:]]+1000[[:space:]]' /proc/self/status
grep -q ' /home/share ext4 rw,nosuid,nodev' /proc/mounts
dir=$(cd "$(dirname "$0")" && pwd -P)
set -a
. /etc/share.env
set +a
cd "$HOME"
ls -ldn . | grep -E '^drwx------[[:space:]]+[0-9]+[[:space:]]+1000[[:space:]]+1000'
test "$(mise current http:gcc)" = 15.3.0-m21
test "$(mise current rust)" = 1.100.0
test "$(mise current go)" = 1.27.5
test "$(gcc -dumpfullversion)" = 15.3.0
rustc --version | grep '^rustc 1.100.0 '
go version | grep '^go version go1.27.5 linux/amd64'
python - "$dir/../m19/install.sh" <<'PY'
from pathlib import Path
import re
import subprocess
import sys
import tomllib

assert sys.version_info[:3] == (3, 12, 16)
entries = tomllib.loads(Path(".cargo/.crates.toml").read_text())["v1"]
installed = subprocess.check_output(["cargo", "install", "--list"], text=True)
print(installed)
expected = set(re.findall(r"--git (\S+) --rev ([0-9a-f]{40})", Path(sys.argv[1]).read_text()))
assert len(entries) == len(expected) == 12
for url, rev in expected:
    assert sum(f"git+{url}?rev={rev}#{rev}" in name for name in entries) == 1, url
bins = set("nu niri terminal files player pinyin panel codex bwrap uv uvx deno mise".split())
assert sorted(exe for group in entries.values() for exe in group) == sorted(bins)
for exe in bins:
    assert Path(".cargo/bin", exe).stat().st_mode & 0o100
    assert f"    {exe}\n" in installed
running = set()
for proc in Path("/proc").glob("[0-9]*/exe"):
    try:
        if proc.parent.stat().st_uid == 1000:
            running.add(proc.readlink())
    except (FileNotFoundError, PermissionError):
        continue
for name in ["niri", "terminal", "nu"]:
    assert Path.cwd() / ".cargo/bin" / name in running, name
print("Cargo records, desktop processes and Python OK")
PY
test "$(deno eval 'const n: number = 42; console.log(n)')" = 42
os status
case "$*" in
    reboot)
        test "$(cat .cache/m23/installed-boot)" != "$(cat /proc/sys/kernel/random/boot_id)"
        busybox sha256sum -c .cache/m23/installed.sha256
        echo M23-persistence-PASS
        exit ;;
    '') ;;
    *) exit 2 ;;
esac

umask 077
tmp=$HOME/.cache/m23/check.$$
mkdir "$tmp"
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
echo '#include <stdio.h>
int main(void) { puts("C"); }' >hello.c
gcc hello.c -o c
test "$(./c)" = C
echo '#include <iostream>
int main() { std::cout << 42; }' >hello.cpp
g++ hello.cpp -o cpp
test "$(./cpp)" = 42
echo 'fn main() { println!("Rust"); }' >hello.rs
rustc hello.rs -o rust
test "$(./rust)" = Rust
echo 'package main
import "fmt"
func main() { fmt.Println("Go") }' >hello.go
test "$(go run hello.go)" = Go
python "$dir/../m19/tests/nushell.py"

unset OPENAI_API_KEY CODEX_API_KEY CODEX_ACCESS_TOKEN
export CODEX_HOME="$tmp/auth" TERM=xterm-256color
mkdir auth project
printf '%s\n' 'cli_auth_credentials_store = "file"' 'check_for_update_on_startup = false' >auth/config.toml
gcc "$dir/../m19/tests/codex-pty.c" -lutil -o pty
cd project
git init -q
codex --version | grep ' 0.137.0$'
../pty tui
test ! -e "$CODEX_HOME/auth.json"
codex sandbox -- /bin/sh -ec '
    cargo --version
    test "$(../rust)" = Rust
    if (echo denied >../escape) 2>/dev/null; then exit 1; fi'
test ! -e ../escape
cd "$HOME"
cat /proc/sys/kernel/random/boot_id >.cache/m23/installed-boot
busybox sha256sum .cargo/.crates.toml .cargo/.crates2.json .config/niri/config.kdl \
    .config/nushell/config.nu .config/mise/config.toml >.cache/m23/installed.sha256
echo M23-development-PASS
