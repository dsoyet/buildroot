#!/usr/bin/env bash
set -euo pipefail
root=ce20d5cf-ac56-402d-b46a-7c7953a1a602
esp=7d25cbf4-682c-4b77-af05-6e288761c630
disk=/dev/nvme0n1
grep -qx 'ASUS Zenbook S 14 UX5406SA_UX5406SA' /sys/class/dmi/id/product_name
test "$(lsblk -dnro SERIAL "$disk")" = S676NL0W386565
test "$(lsblk -dno MODEL "$disk" | xargs)" = 'SAMSUNG MZVL21T0HCLR-00B00'
for part in "$root:p5:ext4" "$esp:p1:vfat"; do
    IFS=: read -r id nr fs <<< "$part"
    dev=/dev/disk/by-partuuid/$id
    test "$dev" -ef "$disk$nr"
    test "$(blkid -s PARTUUID -o value "$dev")" = "$id"
    test "$(blkid -s TYPE -o value "$dev")" = "$fs"
    test -z "$(lsblk -dnro MOUNTPOINTS "$dev")"
done
for var in SetupMode:1 SecureBoot:0; do
    test "$(od -An -j4 -tu1 /sys/firmware/efi/efivars/${var%:*}-* | xargs)" = "${var#*:}"
done
if [[ ${1-} != check ]]; then
    uname -r
    lsblk -o NAME,MODEL,SERIAL,PARTUUID,FSTYPE "$disk"
    efibootmgr
    lspci -nnk
    lsusb
    grep Name /proc/bus/input/devices
    cat /sys/class/drm/*eDP-1/{status,modes} /proc/asound/{cards,pcm}
    dmesg | grep -Ei 'firmware|iwlwifi|cs35l56|tplg|sof-audio| xe '
fi
