#!/bin/bash
set -euo pipefail
test "$(id -u)" != 0
export PATH="${1:-$PWD/m51}/host/bin:$PATH"
cd m8
lib=alsa-lib-1.2.16.1
if ! test -s "$lib.tar.bz2"; then
    curl --retry 3 -fsSL "https://www.alsa-project.org/files/pub/lib/$lib.tar.bz2" -o "$lib.tar.bz2.tmp"
    mv "$lib.tar.bz2.tmp" "$lib.tar.bz2"
fi
grep "  $lib.tar.bz2$" ../buildroot-2026.11/package/alsa-lib/alsa-lib.hash |
    sed 's/^sha256  //' | sha256sum -c -
(
    if ! test -d "$lib"; then
        tar -xf "$lib.tar.bz2"
    fi
    cd "$lib"
    if ! test -f Makefile || ! cmp -s ../src/build.sh .m8-build; then
        if test -f Makefile; then make clean; fi
        CFLAGS="-Os" LDFLAGS="-lm" ./configure --host=x86_64-linux --prefix=/usr \
            --disable-static --disable-aload --disable-hwdep --disable-rawmidi --disable-seq \
            --disable-ucm --disable-python --disable-topology --disable-old-symbols \
            --with-pcm-plugins=plug,route,rate,dmix --with-ctl-plugins= --with-max-cards=1
        cp ../src/build.sh .m8-build
    fi
    make -j8
    make DESTDIR="$PWD/../sdk" install
)
install -Dm644 sdk/usr/lib/libasound.so.2 root/usr/lib/libasound.so.2
x86_64-linux-strip --strip-unneeded root/usr/lib/libasound.so.2
install -Dm644 src/alsa.conf root/usr/share/alsa/alsa.conf
install -Dm644 src/80-playback.rules root/usr/lib/udev/rules.d/80-playback.rules
install -Dm644 src/playback-init.service root/usr/lib/systemd/system/playback-init.service
mkdir -p root/usr/bin
x86_64-linux-gcc -Wall -Wextra -Werror -Os -s -Isdk/usr/include -Lsdk/usr/lib \
    src/audio.c -lasound -lm -o root/usr/bin/audio
cd ..
if [[ $# -gt 0 ]]; then exit 0; fi
bash m8/src/kernel.sh
