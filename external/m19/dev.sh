#!/bin/bash
set -euo pipefail
bash m19/src/m18/dev.sh "$1"
out=$1/usr

# The native Player bridge uses the same decoder and VA interfaces on both targets.
cp -a m14/ff/include/. m11/stage/usr/include/va "$out/include/"
cp -a m14/ff/lib/lib{avformat,avcodec,avutil,swresample}.a "$out/lib/"
for lib in va va-drm; do ln -s "lib$lib.so.2" "$out/lib/lib$lib.so"; done

# codex-bwrap compiles vendored C sources via cc and pkg-config.
echo "0d621e562fd932ccf67b9660fb018e468a683d7b827541df27813228c996bb11  dl/libcap/libcap-2.78.tar.xz" | sha256sum -c -
if ! test -s m19/libcap/libcap/libcap.a; then
    mkdir -p m19/libcap
    tar -C m19/libcap --strip-components=1 -xf dl/libcap/libcap-2.78.tar.xz
    make -s -C m19/libcap/libcap -j4 CROSS_COMPILE="$PWD/m51/host/bin/x86_64-linux-" \
        BUILD_CC=gcc GOLANG=no SHARED=no PTHREADS=yes lib=lib prefix=/usr libcap.a
fi
install -Dm644 m19/libcap/libcap/include/sys/capability.h "$out/include/sys/capability.h"
install -m644 m19/libcap/libcap/libcap.a "$out/lib/"
cat >"$out/lib/pkgconfig/libcap.pc" <<'EOF'
Name: libcap
Description: POSIX capabilities
Version: 2.78
Libs: -lcap
EOF
