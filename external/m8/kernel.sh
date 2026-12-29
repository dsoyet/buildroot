#!/bin/bash
# Reuse the validated M5.1 configuration and SDK without changing either.
set -euo pipefail
test "$(id -u)" != 0
host=$PWD/m51/host
kernel=linux-6.18.7
sha256sum -c - <<EOF
b726a4d15cf9ae06219b56d87820776e34d89fbc137e55fb54a9b9c3015b8f1e  dl/linux/$kernel.tar.xz
EOF
if ! test -d m8/$kernel; then
    tar -xf dl/linux/$kernel.tar.xz -C m8
fi
(
    cd m8/$kernel
    scripts/kconfig/merge_config.sh -m ../../m51/build/$kernel/.config ../src/linux.fragment
    export CROSS_COMPILE="$host/bin/x86_64-linux-"
    HOSTCC="gcc -isystem $host/include -L$host/lib -Wl,-rpath,$host/lib"
    make ARCH=x86_64 HOSTCC="$HOSTCC" olddefconfig
    grep -qx CONFIG_SND_HDA_INTEL=y .config
    grep -qx CONFIG_SND_HDA_GENERIC=y .config
    make ARCH=x86_64 HOSTCC="$HOSTCC" -j8 WERROR=0 KCFLAGS=-Wno-attribute-alias bzImage
    cp .config ../kernel.config
    cp arch/x86/boot/bzImage ../bzImage
)
