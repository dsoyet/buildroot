#!/bin/bash
# Repack the M21 release, without following any of its target-side symlinks.
# Arguments: original archive, unpacked M21 system root, output directory.
set -euo pipefail
export LC_ALL=C
umask 022
archive=$(realpath "$1")
root=$(realpath "$2")
output=$(realpath "$3")
src=$(cd "$(dirname "$0")" && pwd -P)
echo "d1e913e138dd8583473212318f19f917ab605f9603ccc2a47ffad92334055669  $archive" | sha256sum -c -
work=$(mktemp -d "$output/.pack.XXXXXX")
trap 'rm -rf "$work"' EXIT
cd "$work"
zstd -dc "$archive" | cpio -id --quiet --no-preserve-owner --nonmatching .m19-xattrs
(cd "$root" && sha256sum -c -) < ABI.SHA256
# The M21 guest has Git SHA-256 support but no sha256sum applet.
git init -q --bare --template= --object-format=sha256 hash
while read -r sum path; do
    echo "$(git --git-dir=hash hash-object --no-filters "$root/$path")  $path"
done < ABI.SHA256 > ABI.git

# mise refuses tar members pointing outside its installation. Encode these
# runtime aliases as data, then link them to the verified OS during install.
find usr -type l -lname '/*' -print | sort > runtime.links
while read -r path; do
    test "$(readlink "$path")" = "/$path"
    unlink "$path"
done < runtime.links
install -m 644 "$src/relocate.sh" .
tar --sort=name --mtime=@0 --numeric-owner --owner=0 --group=0 -cf - \
    ABI.SHA256 ABI.git runtime.links relocate.sh lib lib64 usr | gzip -n > sdk.tar.gz
dest=$output/gcc-15.3.0-m21.tar.gz
if test -e "$dest"; then
    cmp sdk.tar.gz "$dest"
else
    mv sdk.tar.gz "$dest"
fi
sha256sum "$dest"
