#!/bin/bash
set -euo pipefail
root=$1
src=$(dirname "$0")
export PATH="$PWD/m3/rust/bin:$PWD/m51/host/bin:$PATH"
obj=$(mktemp -d)
trap 'rm -rf "$obj"' EXIT
cp "$src"/m17/{os,console}.rs "$obj/"
patch --batch --fuzz=0 -d "$obj" -p0 < "$src/os.patch"
cp "$src/os-update.rs" "$obj/update.rs"
rustc --edition=2024 --target x86_64-unknown-linux-gnu -C linker=x86_64-linux-gcc \
    -C opt-level=s -C panic=abort -C strip=symbols -Dwarnings "$obj/os.rs" -o "$obj/os"
install -Dm755 "$obj/os" "$root/usr/bin/os"
