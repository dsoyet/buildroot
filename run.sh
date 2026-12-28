#!/bin/bash
set -eu
cd /storage/brhello
case "$1" in
    m0) script=build.sh; out=output ;;
    m1) script=m1.sh; out=m1 ;;
    m2|m22) script=m1.sh; out=$1 ;;
    *) exit 2 ;;
esac
if ! bash "$script" "$1" > "$1.log" 2>&1; then
    tail -25 "$1.log" | cut -c1-300
    exit 1
fi
{
    echo "Buildroot 2026.11 $1 build time: $SECONDS seconds"
    if [ "$1" != m0 ]; then
        sdk=m0-sdk
        if [[ "$1" == m2* ]]; then
            sdk=m2-sdk
            echo "M0 SDK copy with GCC C++ frontend and libstdc++"
            sha256sum {m0,m2}-sdk/bin/x86_64-buildroot-linux-gnu-{gcc.br_real,ld} \
                {m0,m2}-sdk/x86_64-buildroot-linux-gnu/sysroot/lib/libc.so.6
        fi
        echo "M0 output/host -> make sdk -> relocated $sdk; independent $out output"
        $sdk/bin/x86_64-linux-gcc -dumpmachine
        $sdk/bin/x86_64-linux-gcc -dumpfullversion
        $sdk/bin/x86_64-linux-ld -v
        sysroot=$($sdk/bin/x86_64-linux-gcc -print-sysroot)
        grep -E '^#define[[:space:]]+__GLIBC(_MINOR)?__' "$sysroot/usr/include/features.h"
        grep 'LINUX_VERSION_' "$sysroot/usr/include/linux/version.h"
        grep -E '^BR2_(TOOLCHAIN_(EXTERNAL_PATH|HAS_THREADS_NPTL|HAS_SSP_STRONG)|SHARED_LIBS|JLEVEL|CCACHE_DIR)=' $out/.config
        echo "BusyBox applets"
        cat "$out"/build/busybox-*/busybox.links
    fi
    stat -Lc '%n %s bytes' "$out/images/bzImage" "$out/images/rootfs.ext2"
    "$out/host/sbin/dumpe2fs" -h "$out/images/rootfs.ext2" 2>/dev/null | grep -E 'Block count|Free blocks|Block size'
    echo "Cumulative shared ccache stats"
    CCACHE_DIR=$PWD/ccache "$out/host/bin/ccache" -s
    df -h /storage
} | tee "$out/images/build.txt"
