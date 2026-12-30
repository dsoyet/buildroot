#!/bin/bash
# Private M10 Chromium tree and Buildroot SDK. Only M11 is writable.
set -euo pipefail
test "$(id -u)" = 1000
out=${1:-$PWD/m51}
sdk=$out/host
cross=$out/build/mesa3d-26.2.8/buildroot-build/cross-compilation.conf
if [[ $# -eq 0 ]]; then export PATH=$out/tools:$PATH; fi
cd m11
if [[ $# -eq 0 ]]; then
if ! test -d chromium; then
    mkdir -p chromium.tmp
    cp -a ../m10/graphics/chromium/. chromium.tmp/
    mv -T chromium.tmp chromium
fi
(
    cd chromium
    echo '2a585ee0d898b23218933f253fcd25f1910466e1b53921ac36c695dfdf00db9e  DEPS' | sha256sum -c -
    out=out/m51
    base=../../m10/graphics/chromium/$out
    cat "$base/args.gn" - >../args.gn <<'EOF'
proprietary_codecs = true
ffmpeg_branding = "Chrome"
media_use_openh264 = false
enable_hls_demuxer = false
EOF
    if ! cmp -s ../args.gn "$out/args.gn"; then
        cp ../args.gn "$out/args.gn"
        gn gen "$out" --fail-on-unused-args
    fi
    third_party/ninja/ninja -C "$out" -j"${BR_JOBS:-24}" chrome
    grep -Fq 'BUILDFLAG_INTERNAL_USE_VAAPI() (1)' "$out/gen/media/gpu/buildflags.h"
    grep -Fq 'BUILDFLAG_INTERNAL_USE_PROPRIETARY_CODECS() (1)' "$out/gen/media/media_buildflags.h"
    for file in snapshot_blob.bin v8_context_snapshot.bin libEGL.so libGLESv2.so icudtl.dat \
                resources.pak chrome_{100,200}_percent.pak locales/en-US.pak chrome_crashpad_handler; do
        cmp "$base/$file" "$out/$file"
    done
    install -Dm755 "$out/chrome" ../root/usr/lib/chromium/chrome
)
fi

# Pin all three sources to the checksums in the builder's Buildroot release.
source_package() {
    local package=$1 name=$2
    if ! test -s "$name.tar.gz"; then
        curl --retry 3 -fsSL "https://sources.buildroot.net/$package/$name.tar.gz" -o "$name.tar.gz.tmp"
        mv "$name.tar.gz.tmp" "$name.tar.gz"
    fi
    grep "  $name.tar.gz$" "../buildroot-2026.11/package/$package/$package.hash" |
        sed 's/^sha256  //' | sha256sum -c -
    if ! test -d "$name"; then
        mkdir -p "$name.tmp"
        tar --strip-components=1 -xf "$name.tar.gz" -C "$name.tmp"
        mv -T "$name.tmp" "$name"
    fi
}
source_package libva libva-2.24.1
source_package intel-gmmlib intel-gmmlib-22.10.2
source_package intel-mediadriver intel-media-26.4.3
grep -Fq 'RegisterDevice(0x64A0, &lnlInfo)' intel-media-26.4.3/media_softlet/linux/xe2_lpm/ddi/media_sysinfo_lnl.cpp

export PATH=$sdk/bin:$PATH
meson setup va libva-2.24.1 --cross-file "$cross" --prefix=/usr --libdir=lib --buildtype=release \
    -Ddriverdir=/usr/lib/va -Dwith_x11=no -Dwith_glx=no -Dwith_wayland=no -Ddisable_drm=false
ninja -C va -j4
meson install -C va --no-rebuild --strip --destdir "$PWD/stage"

if ! test -f gmm-build/build.ninja; then
    cmake -S intel-gmmlib-22.10.2 -B gmm-build -G Ninja \
        -DCMAKE_TOOLCHAIN_FILE="$sdk/share/buildroot/toolchainfile.cmake" \
        -DCMAKE_INSTALL_PREFIX=/usr -DCMAKE_INSTALL_LIBDIR=lib -DRUN_TEST_SUITE=OFF
fi
ninja -C gmm-build -j4
DESTDIR=$PWD/stage cmake --install gmm-build --strip

# Point pkg-config at our staged headers and libraries without modifying the SDK.
export PKG_CONFIG_PATH=$PWD/stage/usr/lib/pkgconfig
if ! test -f ihd-decode/build.ninja; then
    cat >driver-toolchain.cmake <<EOF
include("$sdk/share/buildroot/toolchainfile.cmake")
set(ENV{PKG_CONFIG_SYSROOT_DIR} "$PWD/stage")
EOF
    cmake -S intel-media-26.4.3 -B ihd-decode -G Ninja -DCMAKE_TOOLCHAIN_FILE="$PWD/driver-toolchain.cmake" \
        -DCMAKE_SKIP_RPATH=ON -DCMAKE_INSTALL_PREFIX=/usr -DCMAKE_INSTALL_LIBDIR=lib \
        -DLIBVA_DRIVERS_PATH=/usr/lib/va -DCMAKE_DISABLE_FIND_PACKAGE_X11=ON \
        -DINSTALL_DRIVER_SYSCONF=OFF -DMEDIA_RUN_TEST_SUITE=OFF -DMEDIA_BUILD_FATAL_WARNINGS=OFF \
        -DENABLE_NONFREE_KERNELS=OFF -DLNL=ON -DEncode_VDEnc_Supported=no -DGEN8=OFF -DGEN9=OFF -DGEN11=OFF -DGEN12=OFF \
        -DNVL=OFF -DCRI=OFF -DPTL=OFF -DBMG=OFF
fi
ninja -C ihd-decode -j"${BR_JOBS:-7}" iHD_drv_video
install -Dm644 -t root/usr/lib stage/usr/lib/{libva.so.2,libva-drm.so.2,libigdgmm.so.12}
install -Dm644 ihd-decode/media_driver/iHD_drv_video.so root/usr/lib/va/iHD_drv_video.so
x86_64-linux-strip --strip-unneeded root/usr/lib/va/iHD_drv_video.so
if [[ $# -gt 0 ]]; then exit 0; fi

# Transfer only for the physical check, outside the installed tree.
x86_64-linux-gcc -Os -Wall -Wextra -Werror -s -Istage/usr/include -Lstage/usr/lib \
    src/profiles.c -lva-drm -lva -o profiles
