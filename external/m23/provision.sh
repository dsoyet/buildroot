#!/bin/sh
# Run as root on the initialized M22 RAM system before the first M23 update.
# Pin device identity locally. Never read Home, mount disks or change the ESP.
set -eu
grep -Eq '^Uid:[[:space:]]+0[[:space:]]+0[[:space:]]' /proc/self/status
grep -q ' m19.profile=ux m19.rev=[0-9a-f]* m19.kind=private m19.home=share ' /proc/cmdline
grep -q '^rootfs / rootfs rw,' /proc/mounts
grep -qx 'ASUS Zenbook S 14 UX5406SA_UX5406SA' /sys/class/dmi/id/product_name
disk=/sys/class/block/nvme0n1
grep -qx 'SAMSUNG MZVL21T0HCLR-00B00 *' "$disk/device/model"
grep -Eq '^[A-Za-z0-9]+ *$' "$disk/device/serial"
test -s /etc/ssh/operator.pub
test -s /etc/ssh/ssh_host_ed25519_key
test -s /etc/wpa_supplicant.conf
test ! -L /etc/fstab
test -f /etc/fstab
grep -q " $(cat "$disk"p5/dev) / /home/share rw,nosuid,nodev.* - ext4 /dev/nvme0n1p5 " /proc/self/mountinfo
home=$(grep '^PARTUUID=' "$disk"p5/uevent)
esp=$(grep '^PARTUUID=' "$disk"p1/uevent)
test "$home" != "$esp"
test "$(cat /etc/fstab)" = "$home /home/share ext4 rw,nosuid,nodev,nofail,x-systemd.device-timeout=3s 0 0
$esp /boot vfat noauto,umask=0077,nosuid,nodev,noexec 0 0"
umask 077
for file in ux-serial ux-fstab; do
    case $file in
        ux-serial) src=$disk/device/serial ;;
        ux-fstab) src=/etc/fstab ;;
    esac
    dest=/etc/$file
    test ! -L "$dest"
    if ! test -e "$dest"; then
        (set -C; cat "$src" >"$dest")
    fi
    test -f "$dest"
    test "$(cat "$dest")" = "$(cat "$src")"
done
echo 'Device identity ready in RAM for os update'
