#!/bin/bash
set -euo pipefail
export PATH="$PWD/m3/rust/bin:$PWD/m51/host/bin:$PATH"
cd m12
rustc -V
rustc --edition=2024 --target x86_64-unknown-linux-gnu -C linker=x86_64-linux-gcc \
    -C codegen-units=2 -C opt-level=s -C panic=abort -C strip=symbols src/power.rs -o power
install -Dm755 power root/usr/bin/power
install -m755 src/brightness root/usr/bin/
install -Dm644 src/logind.conf root/usr/lib/systemd/logind.conf.d/80-power.conf
install -Dm644 src/80-power.rules root/usr/lib/udev/rules.d/80-power.rules
units=root/usr/lib/systemd/system
mkdir -p "$units"/{multi-user,timers}.target.wants
install -m644 src/power{,-low}.service src/power-low.timer "$units/"
ln -sfn ../power.service "$units/multi-user.target.wants/"
ln -sfn ../power-low.timer "$units/timers.target.wants/"
