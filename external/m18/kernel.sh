#!/bin/bash
set -euo pipefail
host=$PWD/m51/host
src=m8/linux-6.18.7
# The accepted virtio kernel omits EFI, initramfs and VFAT. Keep its object cache intact.
if ! test -f m18/kernel/Makefile; then
    cp -a --reflink=auto "$src" m18/kernel
fi
cd m18/kernel
export ARCH=x86_64 CROSS_COMPILE="$host/bin/x86_64-linux-"
export HOSTCC="gcc -isystem $host/include -L$host/lib -Wl,-rpath,$host/lib"
scripts/config -e EFI -e EFI_STUB -e BLK_DEV_INITRD -e RD_ZSTD -e VFAT_FS \
    -e NLS_CODEPAGE_437 -e NLS_ISO8859_1 -e NLS_UTF8 -e EFIVAR_FS
make HOSTCC="$HOSTCC" olddefconfig
for opt in EFI_STUB BLK_DEV_INITRD RD_ZSTD VFAT_FS NLS_CODEPAGE_437 NLS_ISO8859_1 VIRTIO_BLK DRM_VIRTIO_GPU; do
    grep -qx "CONFIG_$opt=y" .config
done
make HOSTCC="$HOSTCC" -j12 WERROR=0 KCFLAGS=-Wno-attribute-alias bzImage
cp arch/x86/boot/bzImage ../bzImage
