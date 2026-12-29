#!/bin/bash
set -euo pipefail
test "$(id -u)" = 1000
export PATH="$PWD/m3/rust/bin:$PWD/m51/host/bin:$PATH"
export CARGO_HOME="$PWD/m14/cargo" CARGO_TARGET_DIR="$PWD/m14/target"
export CC_x86_64_unknown_linux_gnu=x86_64-linux-gcc
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=x86_64-linux-gcc
export PKG_CONFIG_ALLOW_CROSS=1
target=x86_64-unknown-linux-gnu
va=$PWD/m11/stage/usr
alsa=$PWD/m8/sdk/usr
cd m14

ff=ffmpeg-9.0.3
if ! test -s "$ff.tar.xz"; then
    curl -fsSL --retry 3 "https://ffmpeg.org/releases/$ff.tar.xz" -o "$ff.tar.xz.tmp"
    mv "$ff.tar.xz.tmp" "$ff.tar.xz"
fi
grep "  $ff.tar.xz$" ../buildroot-2026.11/package/ffmpeg/ffmpeg.hash |
    sed 's/^sha256  //' | sha256sum -c -
if ! test -d "$ff"; then
    tar -xf "$ff.tar.xz"
fi
(
    cd "$ff"
    # Only libva and its DRM backend are visible via pkg-config here.
    export PKG_CONFIG_LIBDIR=$va/lib/pkgconfig PKG_CONFIG_SYSROOT_DIR=$va/..
    if ! cmp -s ../src/build.sh .configured; then
        ./configure --prefix="$PWD/../ff" --enable-cross-compile --arch=x86_64 \
            --target-os=linux --cross-prefix=x86_64-linux- --pkg-config=pkg-config \
            --disable-everything --disable-autodetect --disable-x86asm --disable-debug \
            --disable-programs --disable-doc --disable-network --disable-avdevice \
            --disable-avfilter --disable-swscale --enable-pic --enable-small \
            --enable-vaapi --enable-protocol=file --enable-demuxer=mov,matroska \
            --enable-parser=h264,hevc,vp9,av1,aac,opus,vorbis \
            --enable-decoder=h264,hevc,vp9,av1,aac,opus,vorbis,mp3,flac \
            --enable-hwaccel=h264_vaapi,hevc_vaapi,vp9_vaapi,av1_vaapi \
            --extra-cflags="-I$va/include" --extra-ldflags="-L$va/lib"
        grep -Fxq '#define HAVE_VAAPI_DRM 1' config.h
        for codec in H264 HEVC VP9 AV1; do
            grep -Fxq "#define CONFIG_${codec}_VAAPI_HWACCEL 1" config_components.h
        done
        if grep -E '^#define CONFIG_.*_(ENCODER|MUXER|FILTER) 1$' config_components.h; then exit 1; fi
        cp ../src/build.sh .configured
    fi
    make -j"${BR_JOBS:-8}"
    make install-headers install-libs
)
x86_64-linux-gcc -Wall -Wextra -Werror -O2 -fPIC -Iff/include -I"$va/include" -I"$alsa/include" \
    -c src/media.c -o media.o
x86_64-linux-ar rcs libmedia.a media.o

# Reuse the files manager's Wayland-only HAL and layer the two manager changes.
echo 'a57452fe453658e141aafdb09de1028afa498805fab518238ddf372a518813ff  ../m7/hal.crate' | sha256sum -c -
if ! cmp -s ../m7/src/vulkan.patch hal/applied.patch; then
    mkdir -p hal
    tar xf ../m7/hal.crate -C hal --strip-components=1
    patch --fuzz=0 -d hal -p1 < ../m7/src/vulkan.patch
    cp ../m7/src/vulkan.patch hal/applied.patch
fi
mkdir -p files
cp ../m7/src/{Cargo.toml,Cargo.lock,main.rs,ops.rs,parent.rs,portal.rs,view.rs} files/
patch --fuzz=0 -d files -p1 < ../m13/src/files.patch
patch --fuzz=0 -d files -p1 < src/files.patch

if ! test -d cargo/registry && test -d ../m13/cargo/registry; then
    mkdir -p cargo
    cp -a --reflink=auto ../m13/cargo/registry cargo/
fi
for app in src files; do
    manifest=$app/Cargo.toml
    cargo tree --manifest-path "$manifest" --locked --target "$target" -e normal --prefix none -f '{p} {f}' >"$app.tree"
    if grep -Ei '^(x11|x11rb|xcb|glib|gio|gobject|gtk|qt|cairo|pango)( |-|$)|^(winit|eframe|egui-winit|wgpu[^ ]*) .*\b(x11|gles|glow)\b' "$app.tree"; then
        exit 1
    fi
    cargo build --manifest-path "$manifest" --locked --target "$target" -j"${BR_JOBS:-8}" --release
done
install -Dm755 -t root/usr/bin "target/$target/release/"{player,files}
sha256sum root/usr/bin/* *.tree
echo "M14 elapsed $SECONDS seconds"
