#!/bin/bash
# Linux builds are independent of the Buildroot package graph.
set -euo pipefail
test "$(id -u)" != 0
case "$1" in qemu|ux) ;; *) exit 2 ;; esac
profile=$1
out=$PWD/linux-$profile
src=$PWD/repo/external
archive=$PWD/dl/linux/linux-6.18.7.tar.xz
echo "b726a4d15cf9ae06219b56d87820776e34d89fbc137e55fb54a9b9c3015b8f1e  $archive" | sha256sum -c -
export ARCH=x86_64 CROSS_COMPILE="$PWD/out/sdk/bin/x86_64-linux-"
export KBUILD_BUILD_USER=buildroot KBUILD_BUILD_HOST=builder KBUILD_BUILD_VERSION=1
export KBUILD_BUILD_TIMESTAMP="$(git -C repo show -s --format=%cD HEAD)"
test "$("${CROSS_COMPILE}gcc" -dumpfullversion)" = 15.3.0
host=/usr
HOSTCC=gcc
mkdir -p "$out"
exec 8<"$out"
flock -n 8
exec > >(tee -a "$out/build.log") 2>&1
if ! test -f "$out/kernel/Makefile"; then
    temp=$(mktemp -d "$out/source.XXXXXX")
    tar xf "$archive" --strip-components=1 -C "$temp"
    if [[ $profile = ux ]]; then
        sed -i 's/depends on DRM_I915$/depends on DRM_I915 || DRM_XE/' "$temp/drivers/misc/mei/gsc_proxy/Kconfig"
    fi
    mv -T "$temp" "$out/kernel"
fi
cd "$out/kernel"
cp "$src/m23/$profile.config" .config
make olddefconfig
scripts/diffconfig "$src/m23/$profile.config" .config
cp .config ../kernel.config
targets=(bzImage)
if [[ $profile = ux ]]; then
    targets+=(modules)
    while read -r opt; do
        case "$opt" in
            CONFIG_*=n) ! grep -Eq "^${opt%=n}=[ym]$" .config || exit 1 ;;
            CONFIG_*=*) grep -Fxq "$opt" .config || { echo "Missing $opt"; exit 1; } ;;
        esac
    done < "$src/m10/kernel.fragment"
else
    for opt in EFI_STUB BLK_DEV_INITRD RD_ZSTD VFAT_FS VIRTIO_BLK DRM_VIRTIO_GPU; do
        grep -Fxq "CONFIG_$opt=y" .config
    done
fi
make -j"${BR_JOBS:-12}" WERROR=0 KCFLAGS=-Wno-attribute-alias "${targets[@]}"
test "$(cat include/config/kernel.release)" = 6.18.7
cp arch/x86/boot/bzImage ../bzImage
if [[ $profile = ux ]]; then source "$src/m10/modules.sh"; fi
echo "Linux $profile complete in $SECONDS seconds"
