#!/bin/bash
set -euo pipefail
test "$(id -u)" = 1000
export PATH="$PWD/m3/rust/bin:$PWD/m51/host/bin:$PATH"
cd m17
rustc --edition=2024 --target x86_64-unknown-linux-gnu -C linker=x86_64-linux-gcc \
    -C opt-level=s -C panic=abort -C strip=symbols -Dwarnings src/os.rs -o os
install -Dm755 os root/usr/bin/os
units=root/usr/lib/systemd/system
mkdir -p "$units/sockets.target.wants"
install -m644 src/ux-release.socket src/ux-release@.service "$units/"
ln -sfn ../ux-release.socket "$units/sockets.target.wants/"
sha256sum root/usr/bin/os
echo "M17 elapsed $SECONDS seconds"
