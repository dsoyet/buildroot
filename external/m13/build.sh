#!/bin/bash
set -euo pipefail
export PATH="$PWD/m3/rust/bin:$PWD/m51/host/bin:$PATH"
export CARGO_HOME="$PWD/m13/cargo" CARGO_TARGET_DIR="$PWD/m13/target"
export CC_x86_64_unknown_linux_gnu=x86_64-linux-gcc
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=x86_64-linux-gcc
export PKG_CONFIG_ALLOW_CROSS=1
target=x86_64-unknown-linux-gnu

# Share the M7 Wayland-only HAL recipe, without writing to its build tree.
cd m13
# These are the M7 inputs from the retained baseline, before the Ctrl+T patch.
m7=$(cd ../m7/src && sha256sum Cargo.lock Cargo.toml main.rs ops.rs parent.rs portal.rs view.rs vulkan.patch | sha256sum)
if [[ ${m7%% *} != 988a68cb318d1d9cc6d6df61157fb33f8b9839a75d6ad40bf7de794cc4192f0a ]]; then
    echo "M7 source digest mismatch" >&2
    exit 1
fi
echo 'a57452fe453658e141aafdb09de1028afa498805fab518238ddf372a518813ff  ../m7/hal.crate' | sha256sum -c -
if ! cmp -s ../m7/src/vulkan.patch hal/applied.patch; then
    mkdir -p hal
    tar xf ../m7/hal.crate -C hal --strip-components=1
    patch --fuzz=0 -d hal -p1 < ../m7/src/vulkan.patch
    cp ../m7/src/vulkan.patch hal/applied.patch
fi

mkdir -p files
cp ../m7/src/{Cargo.toml,Cargo.lock,main.rs,ops.rs,parent.rs,portal.rs,view.rs} files/
patch --fuzz=0 -d files -p1 < src/files.patch
for app in files src; do
    manifest="$app/Cargo.toml"
    cargo tree --manifest-path "$manifest" --locked --target "$target" -e normal --prefix none -f '{p} {f}' > "$app.tree"
    if grep -Ei '^(x11|x11rb|xcb|glib|gio|gobject|gtk|qt|cairo|pango)( |-|$)|^(winit|eframe|egui-winit|wgpu[^ ]*) .*\b(x11|gles|glow)\b' "$app.tree"; then
        exit 1
    fi
    cargo build --manifest-path "$manifest" --locked --target "$target" -j9 --release
done
install -Dm755 -t root/usr/bin "target/$target/release/"{files,terminal}
sha256sum root/usr/bin/* *.tree
echo "M13 elapsed $SECONDS seconds"
