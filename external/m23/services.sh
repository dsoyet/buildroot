#!/bin/bash
# Build the M22 system services once for both profiles. The M19 session step
# renames desktop to share and installs the matching brightness command.
set -euo pipefail
test "$(id -u)" != 0
src=$PWD/repo/external
work=$PWD/maintenance
root=$PWD/overlay
target=x86_64-unknown-linux-gnu
export PATH="$PWD/rust/bin:$PWD/out/host/bin:$PATH"
export CARGO_HOME="$work/cargo" CARGO_TARGET_DIR="$work/target"
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=x86_64-linux-gcc
mkdir -p "$work" "$root/usr/bin"
"$PWD/rust/bin/rustc" -V | grep -F 'rustc 1.100.0 '
test -x out/host/bin/x86_64-linux-gcc

# Only the privileged broker is a system binary. Its lock is the relevant
# subset of M15, with no GUI or HAL dependencies.
manifest=$src/m23/panel-control/Cargo.toml
cargo fetch --locked --manifest-path "$manifest" --target "$target"
cargo build --frozen --manifest-path "$manifest" --target "$target" --release
install -m755 "$CARGO_TARGET_DIR/$target/release/panel-control" "$root/usr/bin/"

# Extend the original M12 power CLI with M16 sleep and inhibition.
sed -e 's/^fn main()/fn controls()/' \
    -e 's/brightness 1\.\.100"/brightness 1..100 | suspend | inhibit COMMAND [ARG...]"/' \
    "$src/m12/power.rs" >"$work/power.rs"
cat "$src/m16/sleep.rs" >>"$work/power.rs"
rustc --edition=2024 --target "$target" -C linker=x86_64-linux-gcc \
    -C codegen-units=2 -C opt-level=s -C panic=abort -C strip=symbols \
    "$work/power.rs" -o "$root/usr/bin/power"

# As in M19, only share may run the idle client that resolves Niri in Home.
protocol=$PWD/out/staging/usr/share/wayland-protocols/staging/ext-idle-notify/ext-idle-notify-v1.xml
wayland-scanner client-header "$protocol" "$work/idle.h"
wayland-scanner private-code "$protocol" "$work/idle-protocol.c"
sed -e '1i #include <unistd.h>' \
    -e '/^int main(int argc, char \*\*argv) {/a\    if (getuid() != 1000 || geteuid() != 1000) return 1;' \
    -e 's|/usr/bin/niri |/home/share/.cargo/bin/niri |g' \
    "$src/m16/idle.c" >"$work/idle.c"
x86_64-linux-gcc -Wall -Wextra -Os -s -I"$work" "$work/idle.c" "$work/idle-protocol.c" \
    -lwayland-client -lsystemd -o "$root/usr/bin/power-idle"

base=$root/usr/lib/systemd
units=$base/system
mkdir -p "$units"/{multi-user,timers,sockets}.target.wants
install -Dm644 "$src/m12/80-power.rules" "$root/usr/lib/udev/rules.d/80-power.rules"
install -Dm644 "$src/m12/logind.conf" "$base/logind.conf.d/80-power.conf"
install -Dm644 "$src/m16/logind.conf" "$base/logind.conf.d/85-sleep.conf"
install -Dm644 "$src/m16/sleep.conf" "$base/sleep.conf.d/80-power.conf"
install -Dm644 "$src/m16/resume.conf" "$units/systemd-suspend.service.d/80-power.conf"
install -Dm644 "$src/m15/50-panel.conf" "$units/wifi.service.d/50-panel.conf"
install -m644 "$src/m12"/power{,-low}.service "$src/m12/power-low.timer" "$units/"
ln -sfn ../power.service "$units/multi-user.target.wants/"
ln -sfn ../power-low.timer "$units/timers.target.wants/"
for pair in m15/panel m16/power-inhibit m17/ux-release; do
    install -m644 "$src/$pair.socket" "$src/$pair@.service" "$units/"
    ln -sfn "../${pair#*/}.socket" "$units/sockets.target.wants/"
done
