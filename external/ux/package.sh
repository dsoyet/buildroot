#!/bin/bash
# Only unpacking, preserving and checking root filesystem metadata requires root.
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cd /storage/brhello
test "$(id -u)" = 0
[[ $1 =~ ^[0-9a-f]{40}$ ]]
rev=$1
shift
test "$#" = 4
export PATH="$PATH:$PWD/m51/host/bin"
for part in m14 m15 m16 m17; do
    exec {fd}<"$part"
    flock -n "$fd" || { echo "$part busy" >&2; exit 1; }
    test "$(cat "$part/source.sha256")" = "$1" || { echo "Rebuild $part" >&2; exit 1; }
    shift
done
cd ux17
exec 9<.
flock -n 9 || exit 1
mkdir -p images
work=$(mktemp -d "$PWD/package.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
tree="$work/tree"
mkdir "$tree"
(
    cd ../ux/images
    sha256sum -c - <<'EOF'
e0e39f6ff26d883075161a1865cafd61b64093ef6fd4269580c17f096de7ff7e  root.tar.zst
cb65e7641e7fcf4f334e0c703b4ae08e934953e3e56cde62949179ba3b4b0f0e  buildroot.efi
8907334c7d39bced104b1c35785460bab049c792d832378261cff46816cf467a  kernel.config
883ef1a39efc922cc888cb915e93e341887cf7e55929cac7b56385072a9a0f64  changes.json
EOF
    cp buildroot.efi kernel.config ../../ux17/images/
    zstd -dc root.tar.zst | tar --acls --xattrs --xattrs-include='*' --numeric-owner -C "$tree" -xpf -
)
du -sb "$tree"
python3 -B src/merge.py "$tree" >images/changes.json
python3 -B src/audit.py "$tree" --ux17 >images/audit.json
python3 -B ../m17/src/bundle.py "$tree" "$PWD/images" "$rev"
du -sb "$tree"
tar --acls --xattrs --xattrs-include='*' --numeric-owner -C "$tree" -cf - . | zstd -T4 -2 -f -o images/root.tar.zst
cd images
sha256sum root.tar.zst buildroot.efi audit.json kernel.config changes.json ux.manifest | tee SHA256SUMS
echo "Package elapsed $SECONDS seconds"
