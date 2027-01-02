#!/bin/bash
set -euo pipefail
test "$(id -u)" = 1000
export PATH="$PWD/m3/rust/bin:$PWD/m51/host/bin:$PWD/m51/host/sbin:$PATH"
export CARGO_HOME="$PWD/m8-clipboard/cargo" CARGO_TARGET_DIR="$PWD/m8-clipboard/target"
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=x86_64-linux-gcc
cd m8-clipboard
mkdir -p cargo/registry
for part in index cache; do
    test -L "cargo/registry/$part" || ln -s "$HOME/dl/br-cargo-home/registry/$part" "cargo/registry/$part"
done
args=(--manifest-path src/Cargo.toml --frozen --release --target x86_64-unknown-linux-gnu -j6)
cargo test "${args[@]}"
cargo build "${args[@]}"
exe=root/usr/bin/m8-clipboard
install -Dm755 target/x86_64-unknown-linux-gnu/release/m8-clipboard "$exe"
x86_64-linux-strip "$exe"
x86_64-linux-readelf -d "$exe" | grep NEEDED
install -Dm644 src/80-m8-clipboard.rules root/usr/lib/udev/rules.d/80-m8-clipboard.rules
install -Dm644 src/m8-clipboard.service root/usr/lib/systemd/system/m8-clipboard.service
install -m644 src/start.sh root/start.sh
mke2fs -q -t ext2 -F -d root -L M8CLIP clipboard.ext2 4M
e2fsck -fn clipboard.ext2
sha256sum "$exe" clipboard.ext2 | tee SHA256SUMS
