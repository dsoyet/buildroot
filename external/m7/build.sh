#!/bin/bash
set -euo pipefail
export PATH="$PWD/m3/rust/bin:$PWD/m51/host/bin:$PATH" CARGO_HOME="$PWD/m7/cargo"
export CC_x86_64_unknown_linux_gnu=x86_64-linux-gcc
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=x86_64-linux-gcc
export PKG_CONFIG_ALLOW_CROSS=1 CARGO_TARGET_DIR="$PWD/m7/target"
cd m7
hash=a57452fe453658e141aafdb09de1028afa498805fab518238ddf372a518813ff
if ! echo "$hash  hal.crate" | sha256sum -c --status; then
    curl -fsSL --retry 3 https://static.crates.io/crates/wgpu-hal/wgpu-hal-30.0.2.crate -o hal.crate
    echo "$hash  hal.crate" | sha256sum -c -
fi
key=$(sha256sum src/vulkan.patch hal.crate | sha256sum)
if ! grep -Fxq "$key" hal/.patched 2>/dev/null; then
    mkdir -p hal
    tar xf hal.crate -C hal --strip-components=1
    patch --fuzz=0 -d hal -p1 < src/vulkan.patch
    echo "$key" > hal/.patched
fi
cd src
target=x86_64-unknown-linux-gnu
cargo tree --locked --target "$target" -e normal --prefix none -f '{p} {f}' > ../target.tree
if grep -Ei '^(x11|x11rb|xcb|glib|gio|gobject|gtk|qt|cairo|pango)( |-|$)|^(winit|eframe|egui-winit|wgpu[^ ]*) .*\b(x11|gles|glow)\b' ../target.tree; then
    exit 1
fi
cargo build --locked --target "$target" -j8 --release
install -Dm755 "$CARGO_TARGET_DIR/$target/release/files" ../root/usr/bin/files
