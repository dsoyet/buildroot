#!/bin/bash
set -euo pipefail
test "$(id -u)" = 1000
test "$(cat m19/built)" = "$1 $2"
export PATH="$PWD/m51/host/bin:$PWD/m51/host/sbin:$PATH"
mkdir -p m19/images
rm -f m19/images/SHA256SUMS m19/images/buildroot.efi
m19/image build m19/input/buildroot.efi "$1" "$2" m19/root m19/images/buildroot.efi
extra=()
if test -d m19/src/m20; then
    python3 -B m19/src/m20/audit.py "$1"
    extra+=(native-sdk.cpio.zst)
else
    python3 -B m19/src/audit.py "$1"
fi
cd m19/images
sha256sum buildroot.efi audit.json files.txt "${extra[@]}" >SHA256SUMS
echo "Package: $SECONDS s"
