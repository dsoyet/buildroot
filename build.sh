#!/bin/bash
set -eu
cd /storage/brhello
test "$(id -u)" != 0
src=$PWD/buildroot-2026.11
out=$PWD/output
mkdir -p dl ccache "$out"
if [ ! -d "$src" ]; then
    archive=buildroot-2026.11.tar.xz
    curl -fL --retry 3 "https://buildroot.org/downloads/$archive" -o "dl/$archive"
    echo "55ca95e9c864403ebd87e346110a68d8c079644e9922cd886872674e4797d616  dl/$archive" | sha256sum -c -
    tar -xf "dl/$archive"
fi
br() {
    make -C "$src" O="$out" BR2_EXTERNAL="$PWD/external" "$@"
}
grep -Ev '^BR2_(PACKAGE_HOST_QEMU|ROOTFS_POST_IMAGE_SCRIPT)' "$src/configs/qemu_x86_64_defconfig" > "$out/hello_defconfig"
cat external/hello.config >> "$out/hello_defconfig"
br BR2_DEFCONFIG="$out/hello_defconfig" defconfig
while read -r setting; do
    grep -Fx "$setting" "$out/.config"
done < external/hello.config
if [ -d "$out/build/hello-1" ]; then
    br hello-dirclean
fi
br all
stat -Lc '%n %s' "$out/images/bzImage" "$out/images/rootfs.ext2"
df -B1 /storage
du -sh "$out" dl ccache "$src"
make -s -C "$out" show-info > "$out/images/packages.json"
