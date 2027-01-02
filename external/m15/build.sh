#!/bin/bash
set -euo pipefail
test "$(id -u)" = 1000
export PATH="$PWD/m3/rust/bin:$PWD/m51/host/bin:$PATH"
export CARGO_HOME="$PWD/m15/cargo" CARGO_TARGET_DIR="$PWD/m15/target"
export CC_x86_64_unknown_linux_gnu=x86_64-linux-gcc
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=x86_64-linux-gcc
export PKG_CONFIG_ALLOW_CROSS=1
target=x86_64-unknown-linux-gnu

# Keep the M7 Vulkan-only HAL patch, M10 nl80211 recipe and caches isolated.
cd m15
echo 'a57452fe453658e141aafdb09de1028afa498805fab518238ddf372a518813ff  ../m7/hal.crate' | sha256sum -c -
if ! cmp -s ../m7/src/vulkan.patch hal/applied.patch; then
    mkdir -p hal
    tar xf ../m7/hal.crate -C hal --strip-components=1
    patch --fuzz=0 -d hal -p1 < ../m7/src/vulkan.patch
    cp ../m7/src/vulkan.patch hal/applied.patch
fi
if ! test -d cargo/registry && test -d ../m13/cargo/registry; then
    mkdir -p cargo
    cp -a --reflink=auto ../m13/cargo/registry cargo/
fi
cargo tree --manifest-path src/Cargo.toml --locked --target "$target" -e normal --prefix none -f '{p} {f}' > panel.tree
if grep -Ei '^(x11|x11rb|xcb|glib|gio|gobject|gtk|qt|cairo|pango)( |-|$)|^(winit|eframe|egui-winit|wgpu[^ ]*) .*\b(x11|gles|glow)\b' panel.tree; then
    exit 1
fi
flags=(--manifest-path src/Cargo.toml --locked --target "$target" -j8 --release)
cargo rustc "${flags[@]}" --bin panel -- -L "native=$PWD/../m8/sdk/usr/lib"
cargo build "${flags[@]}" --bin panel-control

nl=$PWD/../m10/network/libnl-3.12.0
file=wpa_supplicant-2.12.tar.gz
(
    cd ../m10/network
    grep "  $file$" ../../buildroot-2026.11/package/wpa_supplicant/wpa_supplicant.hash |
        sed 's/^sha256  //' | sha256sum -c -
)
if ! test -d wpa_supplicant-2.12; then
    tar xf "../m10/network/$file"
fi
(
    cd wpa_supplicant-2.12/wpa_supplicant
    cmp -s ../../src/wpa.config .config || cp ../../src/wpa.config .config
    CC=x86_64-linux-gcc CFLAGS=-Os LIBNL_INC="$nl/include" LDFLAGS="-L$nl/lib/.libs" make -j4 wpa_supplicant
)
install -Dm755 -t root/usr/bin "target/$target/release/"{panel,panel-control} wpa_supplicant-2.12/wpa_supplicant/wpa_supplicant
x86_64-linux-strip --strip-unneeded root/usr/bin/wpa_supplicant
units=root/usr/lib/systemd/system
mkdir -p "$units/sockets.target.wants"
install -m644 src/panel.socket src/panel@.service "$units/"
ln -sfn ../panel.socket "$units/sockets.target.wants/"
install -Dm644 src/50-panel.conf "$units/wifi.service.d/50-panel.conf"
sha256sum root/usr/bin/* panel.tree
echo "M15 elapsed $SECONDS seconds"
