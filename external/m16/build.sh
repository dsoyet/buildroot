#!/bin/bash
set -euo pipefail
export PATH="$PWD/m3/rust/bin:$PWD/m51/host/bin:$PATH"
cd m16

# Extend the M12 CLI without changing the previous profile or its sources.
sed -e 's/^fn main()/fn controls()/' \
    -e 's/brightness 1\.\.100"/brightness 1..100 | suspend | inhibit COMMAND [ARG...]"/' \
    ../m12/src/power.rs > power.rs
cat src/sleep.rs >> power.rs
rustc --edition=2024 --target x86_64-unknown-linux-gnu -C linker=x86_64-linux-gcc \
    -C codegen-units=2 -C opt-level=s -C panic=abort -C strip=symbols power.rs -o power

protocol=$(x86_64-linux-gcc -print-sysroot)/usr/share/wayland-protocols/staging/ext-idle-notify/ext-idle-notify-v1.xml
wayland-scanner client-header "$protocol" idle.h
wayland-scanner private-code "$protocol" idle-protocol.c
x86_64-linux-gcc -Wall -Wextra -Os -s -I. src/idle.c idle-protocol.c \
    -lwayland-client -lsystemd -o power-idle

install -Dm755 power power-idle -t root/usr/bin
base=root/usr/lib/systemd
install -Dm644 src/sleep.conf "$base/sleep.conf.d/80-power.conf"
install -Dm644 src/logind.conf "$base/logind.conf.d/85-sleep.conf"
units="$base/system"
install -Dm644 src/resume.conf "$units/systemd-suspend.service.d/80-power.conf"
install -m644 src/power-inhibit.socket src/power-inhibit@.service "$units/"
mkdir -p "$units/sockets.target.wants"
ln -sfn ../power-inhibit.socket "$units/sockets.target.wants/"
