#!/usr/bin/env bash
# First transition only, from a private 0700 directory in Live RAM.
set -euo pipefail
umask 077
trap 'echo "Stopped at live.sh line $LINENO" >&2' ERR
[[ $PWD == /tmp/m18.* && $(stat -c '%u:%a' .) == 0:700 && $(stat -f -c %T .) == tmpfs ]]
grep -qx ID=nixos /etc/os-release
source ./probe.sh check
sha256sum --strict -c SHA256SUMS
order=$(efibootmgr | grep '^BootOrder:')
test -n "$order"
if efibootmgr | grep -q '^BootNext:'; then exit 1; fi
entry() {
    efibootmgr -v | grep -Fi '\EFI\Linux\buildroot.efi' | grep -Fi "GPT,$esp," |
        sed -nE 's/^Boot([[:xdigit:]]{4})\* Buildroot[[:space:]].*/\1/p'
}
test -z "$(entry || :)"
mkdir -m700 old esp apps tree data
cleanup() {
    for d in apps esp old; do if mountpoint -q "$d"; then umount "$d"; fi; done
}
trap cleanup EXIT
mount -t ext4 -o ro,noload,nosuid,nodev,noexec "/dev/disk/by-partuuid/$root" old
mount -t vfat -o ro,umask=0077,nosuid,nodev,noexec "/dev/disk/by-partuuid/$esp" esp
for p in desktop .m18-recovery .m18-new; do [[ ! -e old/$p && ! -L old/$p ]]; done
dir=esp/EFI/Linux
test ! -e "$dir/.buildroot-new"
sha256sum -c - <<'EOF'
cb65e7641e7fcf4f334e0c703b4ae08e934953e3e56cde62949179ba3b4b0f0e  esp/EFI/Linux/buildroot.efi
d0c9d37a6704ca05ac1731dee73c715ee77dbb998afdcc8b126754c77fc4e38b  esp/EFI/Linux/buildroot-previous.efi
EOF
# UX17 template ends exactly after the early microcode (PE .initrd prefix).
# Exclude PE FileAlignment padding and finish decoding before consuming newc.
word() { od -An -tu4 -j "$1" -N4 buildroot.efi | xargs; }
section=$(( $(word 60) + 24 + 240 + 10*40 ))
test "$(od -An -tc -j "$section" -N7 buildroot.efi | tr -d '[:space:]')" = .initrd
offset=$(word "$((section+20))")
size=$(word "$((section+8))")
test "$((offset+0x14200))" = 7378432
dd if=buildroot.efi bs=1M iflag=skip_bytes,count_bytes skip=7378432 count="$((size-0x14200))" status=none |
    zstd -dc >root.cpio
(cd tree && cpio -idmu --quiet --no-absolute-filenames <../root.cpio)
rm root.cpio
image=(tree/usr/lib/ld-linux-x86-64.so.2 --library-path "$PWD/tree/usr/lib" tree/usr/libexec/m18)
"${image[@]}" verify buildroot.efi >/dev/null
test ! -s tree/.m18-xattrs
rm tree/.m18-xattrs
zstd -dc data.ext4.zst >data.raw
mount -t ext4 -o ro,noload,loop,nosuid,nodev,noexec data.raw apps
rsync -aHAX --numeric-ids apps/desktop data/
umount apps
bash migrate.sh "$PWD/old" "$PWD/tree" "$PWD/data/desktop/src"
# Keep user databases closed for the first authorized save. Remove this
# temporary mask in RAM after checking SSH and before running os save.
ln -s /dev/null tree/etc/systemd/system/niri.service
test -x data/desktop/cargo/bin/niri
test "$(stat -c %u:%g data/desktop)" = 1000:1000
"${image[@]}" provision buildroot.efi "$PWD/tree" private.efi
"${image[@]}" verify private.efi >/dev/null
bytes=$(stat -c %s private.efi)
echo "Private UKI bytes $bytes"
test "$(df --output=avail -B1 esp | tail -1)" -gt "$((3*bytes+1048576))"
test "$(df --output=avail -B1 old | tail -1)" -gt "$(( $(du -sb data | cut -f1)+67108864 ))"
test "$1" = check && exit 0
test "$1" = deploy
umount old
mount -t ext4 -o rw,nosuid,nodev,noexec "/dev/disk/by-partuuid/$root" old
for p in desktop .m18-recovery .m18-new; do [[ ! -e old/$p && ! -L old/$p ]]; done
mkdir -m700 old/.m18-recovery old/.m18-new
for name in buildroot.efi buildroot-previous.efi; do
    cp "$dir/$name" old/.m18-recovery/
    cmp -s "$dir/$name" "old/.m18-recovery/$name"
done
rsync -aHAX --numeric-ids data/desktop old/.m18-new/
rsync -aHAXnci --numeric-ids data/desktop old/.m18-new/ >diff
test ! -s diff
mv -T old/.m18-new/desktop old/desktop
rmdir old/.m18-new
sync -f old
umount old
mount -o remount,rw,umask=0077,nosuid,nodev,noexec esp
cp private.efi "$dir/.buildroot-new"
sync -f esp
cmp -s private.efi "$dir/.buildroot-new"
cp "$dir/buildroot.efi" "$dir/buildroot-previous.efi"
cmp -s "$dir/buildroot.efi" "$dir/buildroot-previous.efi"
mv -f "$dir/.buildroot-new" "$dir/buildroot.efi"
sync -f esp
cmp -s private.efi "$dir/buildroot.efi"
umount esp
efibootmgr --create-only --disk "$disk" --part 1 --label Buildroot --loader '\EFI\Linux\buildroot.efi' >/dev/null
test "$(efibootmgr | grep '^BootOrder:')" = "$order"
id=$(entry)
[[ $id =~ ^[[:xdigit:]]{4}$ ]]
efibootmgr --bootnext "$id" >/dev/null
efibootmgr | grep -Fx "BootNext: $id"
test "$(efibootmgr | grep '^BootOrder:')" = "$order"
echo "M18 staged. No automatic reboot."
