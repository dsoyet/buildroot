#!/bin/bash
# Run as brhello in the existing SDK worker. No disk, mount or deployment actions.
set -euo pipefail
test "$(id -u)" = 1000
test "$PWD" = /storage/brhello
umask 077
src=$(realpath "$(dirname "$0")")
out=${1:?supply a fresh output directory}
mkdir -m700 "$out"
mkdir "$out"/{bin,sbin,lib,etc}
obj=$(mktemp -d)
trap 'rm -rf "$obj"' EXIT
export PATH="$PWD/m3/rust/bin:$PWD/m51/host/bin:$PATH"

# Use the same archive codec and identity namespace as the M19 release.
# Replace the entry point only in this isolated build. This tool never enters a UKI.
cp "$src"/m18/{image,tree}.rs "$obj/"
cp "$src/m18/os-update.rs" "$obj/update.rs"
sed -i 's/m18/m19/g; s/M18/M19/g' "$obj"/*.rs
patch --batch --fuzz=0 -d "$obj" -p0 <"$src/os.patch"
cp "$src/provision.rs" "$obj/"
sed -i 's/^fn main() -> Result {/#[allow(dead_code)]\nfn image_cli() -> Result {/' "$obj/image.rs"
printf '\nfn main() -> Result { tree::provision() }\n' >>"$obj/image.rs"
printf '\ninclude!("provision.rs");\n' >>"$obj/tree.rs"
rustc --edition 2024 -C linker=x86_64-linux-gcc -C strip=symbols -C opt-level=2 \
    -Dwarnings -L native=m51/host/lib "$obj/image.rs" -o "$out/bin/m19-provision"

# The SDK tools resolve their libraries relative to $ORIGIN. Supply only the
# SONAMEs absent from M18, using regular files for individual SSH transfers.
install -m700 m51/host/sbin/mke2fs "$out/sbin/mkfs.ext4"
install -m700 m51/host/sbin/blkid "$out/sbin/"
install -m700 m51/host/bin/{lsblk,findmnt} /usr/bin/sha256sum "$out/bin/"
install -m600 m51/host/etc/mke2fs.conf "$out/etc/"
install -m600 m51/host/lib/{libext2fs.so.2,libcom_err.so.2,libe2p.so.2,libsmartcols.so.1} "$out/lib/"
(cd "$out" && sha256sum bin/* etc/* lib/* sbin/* >SHA256SUMS)
