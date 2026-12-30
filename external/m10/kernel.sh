#!/bin/bash
set -euo pipefail
test "$(id -u)" != 0
host=$PWD/m51/host
out=$PWD/m10
archive=dl/linux/linux-6.18.7.tar.xz
echo "b726a4d15cf9ae06219b56d87820776e34d89fbc137e55fb54a9b9c3015b8f1e  $archive" | sha256sum -c -
if ! test -f "$out/kernel/Makefile"; then
    mkdir -p "$out/kernel"
    tar -xf "$archive" --strip-components=1 -C "$out/kernel"
fi
cd "$out/kernel"
export ARCH=x86_64 CROSS_COMPILE="$host/bin/x86_64-linux-"
HOSTCC="gcc -isystem $host/include -L$host/lib -Wl,-rpath,$host/lib"
# 6.18.7 gates the shared MEI proxy on i915 even for the Xe consumer.
sed -i 's/depends on DRM_I915$/depends on DRM_I915 || DRM_XE/' drivers/misc/mei/gsc_proxy/Kconfig
scripts/kconfig/merge_config.sh -m ../../m8/kernel.config ../src/kernel.fragment
make HOSTCC="$HOSTCC" olddefconfig
while IFS= read -r setting; do
    case $setting in
        CONFIG_*=n) if grep "^${setting%=n}=[ym]" .config; then exit 1; fi ;;
        CONFIG_*=*) grep -qxF "$setting" .config || { echo "Missing $setting" >&2; exit 1; } ;;
    esac
done < ../src/kernel.fragment
cp .config ../kernel.config
make HOSTCC="$HOSTCC" -j16 WERROR=0 KCFLAGS=-Wno-attribute-alias bzImage modules
cp arch/x86/boot/bzImage ../bzImage

source "$out/src/modules.sh"
