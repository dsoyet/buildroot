#!/bin/bash
set -euo pipefail
test "$(id -u)" = 1000
test "$(cat m18/built)" = "$1 $2"
export PATH="$PWD/m51/host/bin:$PWD/m51/host/sbin:$PATH"
mkdir -p m18/images
rm -f m18/images/SHA256SUMS m18/images/buildroot.efi
python3 -B m18/src/audit.py "$1"
m18/image build m18/input/buildroot.efi "$1" "$2" m18/root m18/images/buildroot.efi
# Only the disposable image is formatted. Never point mkfs at a block device.
cd m18/images
tmp=$(mktemp ./data.XXXXXX)
trap 'rm -f "$tmp"' EXIT
truncate -s 4G "$tmp"
mkfs.ext4 -q -F -L M18DATA -E root_owner=0:0 -d ../data "$tmp"
zstd -T4 -1 -f "$tmp" -o data.ext4.zst
sha256sum buildroot.efi audit.json files.txt data.ext4.zst >SHA256SUMS
echo "Package: $SECONDS s"
