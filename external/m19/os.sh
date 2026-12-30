#!/bin/bash
# Build the existing system maintenance programs in an isolated source copy.
set -euo pipefail
root=$1
src=$(dirname "$0")
patches=$src
libs=m51/host/lib
if [[ $# = 2 ]]; then
    # Fresh M23 builds use the checkout directly and its newly built host tools.
    src=$(realpath "$src/..")
    libs=$2/host/lib
elif test -f "$src/m22/cross.sh"; then
    libs=cross/staging/usr/lib
    export PATH="$PWD/m3/rust/bin:$PATH"
else
    export PATH="$PWD/m3/rust/bin:$PWD/m51/host/bin:$PATH"
fi
obj=$(mktemp -d)
trap 'rm -rf "$obj"' EXIT
cp "$src"/m17/{os,console}.rs "$obj/"
patch --batch --fuzz=0 -d "$obj" -p0 <"$src/m18/os.patch"
cp "$src"/m18/{image,tree}.rs "$obj/"
cp "$src/m18/os-update.rs" "$obj/update.rs"
# Distinct UKI identity and gateway namespace prevent cross-layout rollback.
sed -i 's/m18/m19/g; s/M18/M19/g; s/Run as desktop/Run as share/g' "$obj"/*.rs
patch --batch --fuzz=0 -d "$obj" -p0 <"$patches/os.patch"
if [[ $# = 2 ]]; then
    patch --batch --fuzz=0 -d "$obj" -p0 <"$src/m23/device.patch"
fi
if test -f "$src/m20/sdk-init.patch" && ! test -f "$src/m22/cross.sh"; then
    cp "$src/m20/sdk-init.rs" "$obj/"
    patch --batch --fuzz=0 -d "$obj" -p0 <"$src/m20/sdk-init.patch"
fi
rustc --edition=2024 --target x86_64-unknown-linux-gnu -C linker=x86_64-linux-gcc \
    -C opt-level=s -C panic=abort -C strip=symbols -Dwarnings "$obj/os.rs" -o "$obj/os"
install -Dm755 "$obj/os" "$root/usr/bin/os"
rustc --edition=2024 -C linker=x86_64-linux-gcc -C strip=symbols -C opt-level=2 \
    -Dwarnings -L native="$libs" "$obj/image.rs" -o m19/image
install -Dm755 m19/image "$root/usr/libexec/m19"
ln -s usr/libexec/m19 "$root/init"
