#!/bin/bash
# Prepare private RAM maintenance tools only. No device or filesystem operations.
set -euo pipefail
test "$(id -u)" != 0
umask 077
out=$PWD/install-tools
mkdir "$out"
mkdir "$out"/{bin,sbin,lib,etc}
mkdir -p maintenance/pkgs
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT

# Debian trixie/main amd64 Packages, verified with Debian's archive keyring.
while read -r hash path; do
    deb=maintenance/pkgs/${path##*/}
    if ! test -f "$deb"; then
        curl -fsSL --proto '=https' --retry 3 --connect-timeout 15 \
            "https://mirrors.ustc.edu.cn/debian/$path" -o "$deb.part"
        echo "$hash  $deb.part" | sha256sum -c -
        mv "$deb.part" "$deb"
    fi
    echo "$hash  $deb" | sha256sum -c -
    dpkg-deb -x "$deb" "$root"
done <<'PACKAGES'
1299ab6f9389a288eb2f5f3dd222c26cc777b9a2d5ecb6ee4cbd340cebcdada2  pool/main/c/coreutils/coreutils_9.7-3_amd64.deb
e9e638eb3e22b5f14d01ce0b28aa512a5a22fcc0e70d1c733444579b67ea236b  pool/main/e/e2fsprogs/e2fsprogs_1.47.2-3+b12_amd64.deb
bd43e020b8fed399db3eebf098111f10fba4c436fff99ccad72cc7e27c9764ec  pool/main/e/e2fsprogs/libcom-err2_1.47.2-3+b12_amd64.deb
9f5783fa48239e42260d41846fbc6c8b19c233251063524456096195660eaa09  pool/main/e/e2fsprogs/libext2fs2t64_1.47.2-3+b12_amd64.deb
8b9f6a7983e9418564e48a627518de4c03917b56efe68d7f3e93bd8fffa1cc10  pool/main/n/ncurses/libtinfo6_6.5+20250216-2_amd64.deb
d96bac9c8805685f2734885098a214b82950da6ebb182c27a6b7a124a0323392  pool/main/u/util-linux/libsmartcols1_2.41.5-0+deb13u1_amd64.deb
7d5b1176cc3d8cc6b290b3ec17af458f362d9200845f30da22057a8198744430  pool/main/u/util-linux/util-linux_2.41.5-0+deb13u1_amd64.deb
PACKAGES

# The loader, libc, libcrypto, libblkid, libuuid, libmount and libudev come
# from the running UKI. Pass --library-path to the loader on individual calls.
install -m700 "$root"/usr/sbin/{blkid,mke2fs} "$out/sbin/"
install -m700 "$root"/usr/bin/{lsblk,findmnt,sha256sum} "$out/bin/"
install -m600 "$root/etc/mke2fs.conf" "$out/etc/"
install -m600 "$root"/usr/lib/x86_64-linux-gnu/{libext2fs.so.2,libcom_err.so.2,libe2p.so.2,libsmartcols.so.1,libtinfo.so.6} "$out/lib/"
(cd "$out" && sha256sum bin/* etc/* lib/* sbin/* >SHA256SUMS)
