#!/bin/bash
# Reuse M13–15 caches. Only the apps that hard-coded an executable path change.
set -euo pipefail
test "$(id -u)" != 0
export PATH="$PWD/m3/rust/bin:$PWD/m51/host/bin:$PATH"
export CC_x86_64_unknown_linux_gnu=x86_64-linux-gcc
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=x86_64-linux-gcc
export PKG_CONFIG_ALLOW_CROSS=1
target=x86_64-unknown-linux-gnu
out=$(realpath -m "$1")
mkdir -p "$out"/{src,bin}
src=$out/src
if ! test -d "$src/hal"; then
    cp -a m14/hal "$src/hal"
fi
for app in files terminal panel; do
    case "$app" in
        files) stage=m14; project=m14/files ;;
        terminal) stage=m13; project=m13/src ;;
        panel) stage=m15; project=m15/src ;;
    esac
    export CARGO_HOME=$out/$stage/cargo CARGO_TARGET_DIR=$out/$stage/target
    mkdir -p "$out/$stage" "$src/$app"
    for cache in cargo target; do
        if ! test -d "$out/$stage/$cache"; then
            cp -a --reflink=auto "$stage/$cache" "$out/$stage/"
        fi
    done
    cp "$project"/{Cargo.toml,Cargo.lock,*.rs} "$src/$app/"
done
cp m13/src/glyph.wgsl "$src/terminal/"
patch --fuzz=0 -d "$src" -p1 < "$(dirname "$0")/apps.patch"
for app in files terminal panel; do
    case "$app" in
        files) stage=m14 ;;
        terminal) stage=m13 ;;
        panel) stage=m15 ;;
    esac
    export CARGO_HOME=$out/$stage/cargo CARGO_TARGET_DIR=$out/$stage/target
    args=(--manifest-path "$src/$app/Cargo.toml" --frozen --target "$target")
    cargo tree "${args[@]}" -e normal --prefix none -f '{p} {f}' >"$out/$app.tree"
    if grep -Ei '^(x11|x11rb|xcb|glib|gio|gobject|gtk|qt|cairo|pango)( |-|$)|^(winit|eframe|egui-winit|wgpu[^ ]*) .*\b(x11|gles|glow)\b' "$out/$app.tree"; then
        exit 1
    fi
    flags=()
    if [[ $app = panel ]]; then flags+=(-L "native=$PWD/m8/sdk/usr/lib"); fi
    cargo rustc "${args[@]}" -j"${BR_JOBS:-8}" --release --bin "$app" -- "${flags[@]}"
    install -m755 "$CARGO_TARGET_DIR/$target/release/$app" "$out/bin/"
done
sha256sum "$out"/bin/*
