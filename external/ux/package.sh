#!/bin/bash
# Extract M10 with the same ownership, ACLs and extended attributes as its Live installer.
set -euo pipefail
test "$PWD" = /var/lib/machines/br-m51/storage/brhello
cd ux
mkdir -p images
work=$(mktemp -d "$PWD/package.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
tree="$work/tree"
mkdir "$tree"
(
    cd ../m10/images
    sha256sum -c - <<'EOF'
2faf761bfff6d9383555271d1d73bc27933b8c5e534e3fcc364292de03137ea0  root.tar.zst
cb65e7641e7fcf4f334e0c703b4ae08e934953e3e56cde62949179ba3b4b0f0e  buildroot.efi
8907334c7d39bced104b1c35785460bab049c792d832378261cff46816cf467a  kernel.config
EOF
    cp buildroot.efi kernel.config ../../ux/images/
    zstd -dc root.tar.zst | tar --acls --xattrs --xattrs-include='*' --numeric-owner -C "$tree" -xpf -
)
du -sb "$tree"
base=/storage/brhello/ux
run() {
    chroot /var/lib/machines/br-m51 /usr/bin/python3 -B "$base/src/$1.py" "$base/$(basename "$work")/tree" "${@:2}"
}
run merge >images/changes.json
run audit --ux >images/audit.json
du -sb "$tree"
tar --acls --xattrs --xattrs-include='*' --numeric-owner -C "$tree" -cf - . | zstd -T4 -2 -f -o images/root.tar.zst
cd images
sha256sum root.tar.zst buildroot.efi audit.json kernel.config changes.json | tee SHA256SUMS
echo "Package elapsed $SECONDS seconds"
