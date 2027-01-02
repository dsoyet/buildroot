#!/bin/bash
set -euo pipefail
profile=$1
src=$PWD/repo/external
out=$PWD/linux
export ARCH=x86_64 CROSS_COMPILE="$PWD/out/sdk/bin/x86_64-linux-"
export KBUILD_BUILD_USER=buildroot KBUILD_BUILD_HOST=builder KBUILD_BUILD_VERSION=1
export KBUILD_BUILD_TIMESTAMP="$(git -C repo show -s --format=%cD HEAD)"
host=/usr
HOSTCC=gcc
mkdir -p "$out/kernel"
tar xf dl/linux/linux-6.18.7.tar.xz --strip-components=1 -C "$out/kernel"
cd "$out/kernel"
targets=(bzImage)
if [[ $profile = zenbook ]]; then
    # Lunar Lake GSC proxy with Xe, without the i915 driver.
    sed -i 's/depends on DRM_I915$/depends on DRM_I915 || DRM_XE/' drivers/misc/mei/gsc_proxy/Kconfig
    targets+=(modules)
fi
cp "$src/m24/profiles/$profile/kernel.config" .config
make olddefconfig
for opt in EFI_STUB BLK_DEV_INITRD RD_ZSTD TMPFS EXT4_FS VFAT_FS VT_CONSOLE DRM_FBDEV_EMULATION FRAMEBUFFER_CONSOLE USER_NS SECCOMP_FILTER; do
    grep -Fxq "CONFIG_$opt=y" .config || { echo "Missing $opt"; exit 1; }
done
make -j"$BR_JOBS" WERROR=0 KCFLAGS=-Wno-attribute-alias "${targets[@]}"
cp .config ../kernel.config
cp arch/x86/boot/bzImage ../bzImage
if [[ $profile = zenbook ]]; then source "$src/m10/modules.sh"; fi
