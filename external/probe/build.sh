#!/bin/bash
set -eu
out=${1:-$PWD/m2}
src=$PWD/external/probe
mkdir -p "$out/probe"
cd "$out/probe"
for stage in vert frag; do
    "$out/host/bin/glslangValidator" -V --vn "$stage" -o "$stage.h" "$src/test.$stage"
done
"$out/host/bin/x86_64-linux-gcc" -Os -s -I. "$src/draw.c" -lvulkan -o "$out/images/tools/draw"
if [[ $out == */m51 ]]; then
    "$out/host/bin/x86_64-linux-gcc" -Os -s "$src/../m51/interop.c" -lvulkan -o "$out/images/tools/interop"
fi
if [[ $out == */m22 || $out == */m4 || $out == */m51 ]]; then
    for name in xdg-shell presentation-time; do
        xml="$out/staging/usr/share/wayland-protocols/stable/$name/$name.xml"
        "$out/host/bin/wayland-scanner" client-header "$xml" "$name.h"
        "$out/host/bin/wayland-scanner" private-code "$xml" "$name.c"
    done
    "$out/host/bin/x86_64-linux-gcc" -Os -s -I. -DWSI "$src/draw.c" xdg-shell.c presentation-time.c \
        -lvulkan -lwayland-client -lwayland-egl -lEGL -lGLESv2 -o "$out/images/tools/window"
fi
cd "$out/images"
"$out/host/sbin/mke2fs" -q -F -t ext2 -d tools tools.ext2 8M
