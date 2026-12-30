#!/bin/bash
# Run in the workspace as an unprivileged user. Only NAR extraction needs nix-store.
set -euo pipefail
test "$(id -u)" != 0
src=$PWD/repo/external/m23
mkdir -p downloads inputs
case $1 in firmware|rust) ;; *) exit 2 ;; esac
while read -r hash name url; do
    case "$1:$url" in
        firmware:*static.rust-lang.org*|rust:*githubusercontent*|rust:*nixos.org*) continue ;;
    esac
    f=downloads/${url##*/}
    # The same NAR may be mirrored uncompressed by the NixOS host.
    if [[ $name = linux-firmware-20261124 && -f downloads/$name.nar ]]; then
        f=downloads/$name.nar
        hash=c494d46574b62e58e78129169973ea705f356d0074270e1088c9cbb112eee30f
    fi
    if ! test -f "$f"; then
        curl -fLsS --retry 3 --proto '=https' --proto-redir '=https' "$url" -o "$f.part"
        echo "$hash  $f.part" | sha256sum -c -
        mv "$f.part" "$f"
    fi
    echo "$hash  $f" | sha256sum -c -
    case "$f" in
        *.nar|*.nar.zst)
            if ! test -d "inputs/$name"; then
                tmp=$(mktemp -d inputs/unpack.XXXXXX)
                if [[ $f = *.nar ]]; then cat "$f"; else zstd -dc "$f"; fi |
                    nix-store --restore "$tmp/tree"
                mv -T "$tmp/tree" "inputs/$name"
                rmdir "$tmp"
            fi ;;
        *.tar.xz)
            if ! test -f "rust/lib/rustlib/manifest-$name" && ! test -f "rust/lib/rustlib/manifest-$name-x86_64-unknown-linux-gnu"; then
                tmp=$(mktemp -d inputs/install.XXXXXX)
                tar xf "$f" --strip-components=1 -C "$tmp"
                bash "$tmp/install.sh" --disable-ldconfig --prefix="$PWD/rust"
                rm -rf "$tmp"
            fi ;;
        *) install -m644 "$f" "inputs/$name" ;;
    esac
done <"$src/inputs.sha256"
if [[ $1 = rust ]]; then
    rust/bin/rustc -V | grep -F 'rustc 1.100.0 '
    rust/bin/cargo -V | grep -F 'cargo 1.100.0 '
    exit
fi

cd inputs
echo '1a453a222895736a7ec82c71c0f3043d2938d9d1d5f7ac937da222e74bb06b3b  systemd-262.2/lib/systemd/boot/efi/linuxx64.efi.stub' | sha256sum -c -
while read -r hash path; do
    case "$path" in
        intel/sof-*) package=sof-firmware-2025.12.2 ;;
        regulatory.*) package=wireless-regdb-2026.09.03 ;;
        *) package=linux-firmware-20261124 ;;
    esac
    f=$(realpath -e "$package/lib/firmware/$path")
    [[ $f = "$PWD/$package/lib/firmware/"* ]]
    install -Dm644 "$f" "firmware/$path"
done <"$src/firmware.sha256"
(cd firmware && sha256sum -c "$src/firmware.sha256")
