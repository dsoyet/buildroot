#!/bin/bash
set -euo pipefail
cd /storage/brhello
version=159.0.8154.112
archive=chromium-$version.tar.xz
src=m51/chromium-$version
mkdir -p m51/tools
fetch() {
    local name=$1 sha=$2 url=$3
    if [[ ! -e dl/$name ]]; then
        curl -fSL --retry 4 -C - "$url" -o "dl/$name.part"
        echo "$sha  dl/$name.part" | sha256sum -c -
        mv "dl/$name.part" "dl/$name"
    else
        echo "$sha  dl/$name" | sha256sum -c -
    fi
}
fetch "$archive" 10e4991b2c524301fa4979ac2cb9af9fc60a5e4da99050bd092e8336e35ad992 \
    "https://storage.googleapis.com/chromium-browser-official/$archive"
fetch gn-4df39f48.zip 23ae36c0e4f1181f9bb9368b35b3e90a637f6d115d0ee0242a314ad8c5c80f54 \
    https://chrome-infra-packages.appspot.com/dl/gn/gn/linux-amd64/+/git_revision:4df39f484f1f49f5c7f6264adc88d27811cb7b00
unzip -o dl/gn-4df39f48.zip gn -d m51/tools
m51/tools/gn --version
if [[ ! -f $src/.unpacked ]]; then
    xz -T8 -dc "dl/$archive" | tar -xf - -C m51
    touch "$src/.unpacked"
fi
echo "2a585ee0d898b23218933f253fcd25f1910466e1b53921ac36c695dfdf00db9e  $src/DEPS" | sha256sum -c -
mkdir -p "$src/out/m51"
cmp -s external/m51/args.gn "$src/out/m51/args.gn" || cp external/m51/args.gn "$src/out/m51/"
ln -sf "$PWD/m4/host/bin/pkgconf" m51/tools/pkg-config
export PATH="$PWD/m51/tools:$PATH"
cd "$src"
for change in ../../external/m51/*.patch; do
    if ! patch -p1 --force --fuzz=0 --dry-run -R < "$change" >/dev/null 2>&1; then
        patch -p1 --forward --fuzz=0 --batch < "$change"
    fi
done
# The stable tarball has an empty Clang stamp. Check the executable against
# bin/clang in the exact Linux_x64 package before restoring its metadata.
llvm=third_party/llvm-build/Release+Asserts
echo "ce651efa75057a5563ef0ef94e7c0926177cebae1509bde47f115c64910be8f0  $llvm/bin/clang" | sha256sum -c -
revision=llvmorg-24-init-17044-gc3223914-1
if [[ $(cat "$llvm/cr_build_revision") != "$revision" ]]; then
    echo "$revision" > "$llvm/cr_build_revision"
fi
../tools/gn gen out/m51 --fail-on-unused-args
../tools/gn args out/m51 --list --short > ../effective-args.txt
../tools/gn desc out/m51 //chrome:chrome deps --all > ../deps.txt
