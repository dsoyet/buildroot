#!/bin/sh
# Online delta updates require the exact installed M10 device and unchanged UKI.
set -eu
grep -qx 'ASUS Zenbook S 14 UX5406SA_UX5406SA' /sys/class/dmi/id/product_name
grep -qx 'S676NL0W386565 *' /sys/class/block/nvme0n1/device/serial
grep -qx 'SAMSUNG MZVL21T0HCLR-00B00 *' /sys/class/block/nvme0n1/device/model
grep -qx PARTUUID=ce20d5cf-ac56-402d-b46a-7c7953a1a602 /sys/class/block/nvme0n1p5/uevent
grep -qx PARTUUID=7d25cbf4-682c-4b77-af05-6e288761c630 /sys/class/block/nvme0n1p1/uevent
grep -x ID=buildroot /etc/os-release
grep " $(cat /sys/class/block/nvme0n1p5/dev) / / rw,.* - ext4 " /proc/self/mountinfo
test "$(uname -r)" = 6.18.7
test -s /etc/ssh/ssh_host_ed25519_key
test -s /etc/wpa_supplicant.conf
if grep -q " $(cat /sys/class/block/nvme0n1p1/dev) " /proc/self/mountinfo; then exit 1; fi
mount -t vfat -o ro,umask=0077,nosuid,nodev,noexec /dev/nvme0n1p1 /boot
trap 'umount /boot' EXIT
test "$(nu -n -c 'open --raw /boot/EFI/Linux/buildroot.efi | hash sha256')" = cb65e7641e7fcf4f334e0c703b4ae08e934953e3e56cde62949179ba3b4b0f0e
