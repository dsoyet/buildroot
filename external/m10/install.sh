#!/usr/bin/env bash
# Run from a private staging directory in NixOS Live RAM.
set -euo pipefail
grep -qx ID=nixos /etc/os-release
source ./probe.sh check
sha256sum -c SHA256SUMS
order=$(efibootmgr | grep '^BootOrder:')
test -n "$order"
if efibootmgr | grep '^BootNext:'; then exit 1; fi
mkdir tree system efi
zstd -dc root.tar.zst | tar -C tree --acls --xattrs --xattrs-include='*' --numeric-owner -xpf -
mount -t ext4 "/dev/disk/by-partuuid/$root" system
trap 'if mountpoint -q system/dev; then umount system/dev; fi; if mountpoint -q efi; then umount efi; fi; umount system' EXIT
mount -t vfat -o ro,umask=0077,nosuid,nodev,noexec "/dev/disk/by-partuuid/$esp" efi
dir=efi/EFI/Linux
file=$dir/buildroot.efi
entry() {
    efibootmgr | grep -Fi "\\EFI\\Linux\\buildroot.efi" | grep -Fi "GPT,$esp," |
        sed -nE 's/^Boot([0-9A-Fa-f]{4})\* Buildroot[[:space:]].*/\1/p'
}
case "$1" in
    install)
        test -z "$(find system -mindepth 1 -maxdepth 1 ! -name lost+found ! -name boot -print -quit)"
        test ! -e "$file"
        test -z "$(entry || :)"
        ;;
    update)
        test -s "$file"
        # The UX17 Live recovery archive is a root-only overlay. A changed
        # UKI must go through the paired module/UKI transaction instead.
        if [[ -e ux.manifest ]]; then
            cmp buildroot.efi "$file"
            test "$(entry)" = 0001
        fi
        grep -qx ID=buildroot system/usr/lib/os-release
        test -s system/etc/ssh/ssh_host_ed25519_key
        test -s system/etc/wpa_supplicant.conf
        ;;
    *) exit 2 ;;
esac
# Never prune unrelated files. Keep home, machine identity and per-device secrets.
opts=(-aHAX --numeric-ids --exclude=/boot --exclude=/lost+found)
if [[ $1 == update ]]; then
    opts+=(--exclude=/home --exclude=/root --exclude=/var --exclude=/etc/machine-id
           --exclude=/etc/ssh/operator.pub --exclude='/etc/ssh/ssh_host_*' --exclude=/etc/wpa_supplicant.conf)
fi
rsync "${opts[@]}" tree/ system/
rsync "${opts[@]}" -nci tree/ system/ > differences
test ! -s differences
if [[ $1 == install ]]; then
    bash network-install.sh "$PWD/system" operator.pub
fi
cmp operator.pub system/etc/ssh/operator.pub
cp system/etc/ssh/ssh_host_ed25519_key.pub host.pub
test "$(stat -c '%u:%a' system/etc/wpa_supplicant.conf)" = 0:600
mount --bind /dev system/dev
chroot system /usr/bin/sshd -t
chroot system /usr/bin/niri validate --config /etc/niri.kdl
umount system/dev
if ! cmp -s buildroot.efi "$file"; then
    test ! -e ux.manifest
    mount -o remount,rw,umask=0077,nosuid,nodev,noexec efi
    mkdir -p "$dir"
    if [[ -f $file ]]; then
        cp "$file" "$dir/.buildroot-previous.tmp"
        cmp "$file" "$dir/.buildroot-previous.tmp"
        mv -f "$dir/.buildroot-previous.tmp" "$dir/buildroot-previous.efi"
    fi
    cp buildroot.efi "$dir/.buildroot.tmp"
    cmp buildroot.efi "$dir/.buildroot.tmp"
    mv -f "$dir/.buildroot.tmp" "$file"
fi
sync
sha256sum "$file"
cmp buildroot.efi "$file"
if [[ $1 == install ]]; then
    efibootmgr --create-only --disk "$disk" --part 1 --label Buildroot --loader '\EFI\Linux\buildroot.efi'
fi
id=$(entry)
[[ $id =~ ^[0-9A-Fa-f]{4}$ ]]
test "$(efibootmgr | grep '^BootOrder:')" = "$order"
efibootmgr --bootnext "$id"
efibootmgr | grep -Fx "BootNext: $id"
test "$(efibootmgr | grep '^BootOrder:')" = "$order"
