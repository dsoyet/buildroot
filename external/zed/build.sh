#!/bin/bash
set -euo pipefail
SECONDS=0
cd /storage/brhello
export PATH="$PWD/m22/host/bin:$PATH" CARGO_HOME="$PWD/dl/br-cargo-home"
export CC_x86_64_unknown_linux_gnu=x86_64-linux-gcc
export CXX_x86_64_unknown_linux_gnu=x86_64-linux-g++
export AR_x86_64_unknown_linux_gnu=x86_64-linux-ar
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=x86_64-linux-gcc
export PKG_CONFIG_ALLOW_CROSS=1 CARGO_PROFILE_RELEASE_FAST_DEBUG=0 CARGO_PROFILE_RELEASE_FAST_OPT_LEVEL=1
export PATH="$PWD/m3/rust/bin:$PATH"
stage_name=${1:-m3}
case $stage_name in
    m3) export CARGO_TARGET_DIR="$PWD/m3/target" ;;
    m4) export CARGO_TARGET_DIR="$PWD/m4/zed-target"; test -f m3/rust/.ready ;;
    *) exit 2 ;;
esac
mkdir -p "$stage_name"
recipe=$PWD/external/zed
exec > >(tee "$stage_name/compile.log") 2>&1
cd "$stage_name"
unpack() {
    if [ ! -f "$1" ] || ! echo "$2  $1" | sha256sum -c --status; then
        curl --retry 3 -fsSL "$3" -o "$1.part"
        echo "$2  $1.part" | sha256sum -c -
        mv "$1.part" "$1"
    fi
    mkdir -p "$4"
    tar xf "$1" -C "$4" --strip-components=1
}
if [[ $stage_name == m3 && ! -f rust/.ready ]]; then
    while read -r component hash; do
        name=$component-1.100.0-x86_64-unknown-linux-gnu.tar.xz
        unpack "$name" "$hash" "https://static.rust-lang.org/dist/2026-11-12/$name" "install-$component"
        bash "install-$component/install.sh" --prefix="$PWD/rust" --disable-ldconfig
    done <<'EOF'
rustc f1d0b1dec81dab6f523cd098507763487b0d4bd7fd2c87582f154128719be03b
rust-std 4591b6486594ded52ecd6135db95bf9355bbd3ca7a380888b141528bbcf9a5d4
cargo 7e29ce07d7c6e92d1826870575ba27d57fff6cb3e754aa57d99099cb88fab35d
EOF
    touch rust/.ready
fi
zed=a598cd8e7e9bba8f6ecbfd609c7ea34e623dcf47
zed_hash=5766a9c9fe257f905b5a6712ca86b2f9b7e0bdd16bab6423cc4ea4fe9b46d359
if [[ $stage_name == m4 ]]; then
    zed=9c3882a219e124202f2ad9551ea839148ad66d0f
    zed_hash=29f0c963e3f2bce0400d809b8c015ddfccd09ac2c3e6899ee85745f01c8710a0
fi
gpui=72729192efec27c9f1072f5fba3c272dc38ee2fa
# Publish the three sibling trees together only after both patches apply.
key=$(sha256sum "$recipe"/{build.sh,gpui.patch,vulkan.patch} | sha256sum | cut -d' ' -f1)
tree=$PWD/target.tree
src=$PWD/sources/$key
if [ ! -d "$src" ]; then
    mkdir -p sources
    stage=$(mktemp -d "$PWD/sources/unpack.XXXXXXXX")
    unpack "zed-$zed.tar.gz" "$zed_hash" "https://codeload.github.com/dsoyet/zed/tar.gz/$zed" "$stage/editor"
    unpack gpui.tar.gz 865b06745d9042cc6339edb96810d4816266a76bb463a63b9dc4c0c3807c0ec3 "https://codeload.github.com/zed-industries/gpui/tar.gz/$gpui" "$stage/gpui"
    unpack hal.crate 97ba5a341557bbb85a670e1f710ea500d069013d4add5b23eea7548a3755e2db https://static.crates.io/crates/wgpu-hal/wgpu-hal-31.0.1.crate "$stage/hal"
    patch -d "$stage/gpui" -p1 --fuzz=0 < "$recipe/gpui.patch"
    patch -d "$stage/hal" -p1 --fuzz=0 < "$recipe/vulkan.patch"
    mv -T "$stage" "$src"
fi
cd "$src/editor"
args=(-p zed --no-default-features --target x86_64-unknown-linux-gnu)
echo "a7ece91a011ea7547d5c828fe478585b516684ba33622fa33042a0201488cbed  Cargo.lock" | sha256sum -c -
cargo tree --locked "${args[@]}" -e normal --prefix none -f '{p} {f}' > "$tree"
if grep -Ei '^(x11|xcb|x11rb|glib|gio|gobject|gtk|cairo|pango|qt|libwebrtc|zed-scap|alsa|cpal|rodio)( |-|$)|^gpui[^ ]* .*\b(x11|screen-capture)\b|^wgpu-hal .*\bgles\b' "$tree"; then
    exit 1
fi
cargo build "${args[@]}" --profile release-fast --locked --bin zed -j16
cd /storage/brhello
export PATH="$PWD/m22/host/sbin:$PATH"
if [[ $stage_name == m4 ]]; then
    x86_64-linux-strip -o m4/zed.bin "$CARGO_TARGET_DIR/x86_64-unknown-linux-gnu/release-fast/zed"
    chmod 755 m4/zed.bin
    exit 0
fi
images=m3/images
mkdir -p "$images"
cp --sparse=always m22/images/{bzImage,rootfs.ext2,tools.ext2,packages.json} "$images/"
bin=m3/target/x86_64-unknown-linux-gnu/release-fast/zed
x86_64-linux-strip -o m3/zed.bin "$bin"
chmod 755 m3/zed.bin
image=$images/rootfs.ext2
e2fsck -pf "$image"
resize2fs "$image" "$(($(du -m --apparent-size "$image" | cut -f1) + $(du -m m3/zed.bin | cut -f1)))M"
debugfs -w -f - "$image" <<'EOF'
write m3/zed.bin /usr/bin/zed
set_inode_field /usr/bin/zed uid 0
set_inode_field /usr/bin/zed gid 0
EOF
e2fsck -fn "$image"
{
    echo "Buildroot 2026.11 Linux 6.18.7 M22 base + Zed 1.33.0 Vulkan, M3 elapsed $SECONDS seconds"
    echo "dsoyet/zed $zed, GPUI $gpui, wgpu-hal 31.0.1"
    rustc -V
    x86_64-linux-gcc -v 2>&1 | tail -1
    sha256sum m22/images/rootfs.ext2 m3/zed.bin m3/target.tree "$src/editor/Cargo.lock"
    echo "M0 GCC/glibc SDK with M2 C++ frontend. Reused m22 host and Cargo cache. Cache hit rate unavailable."
    stat -c '%n %s bytes' "$images/bzImage" "$image"
    dumpe2fs -h "$image" | grep -E '^(Block count|Free blocks|Block size):'
} > "$images/build.txt"
