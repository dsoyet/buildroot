#!/usr/bin/env bash
# Run on the NixOS host so that the M8 inode metadata survives extraction.
set -euo pipefail
test "$PWD" = /var/lib/machines/br-m51/storage/brhello
echo 'ca59074c040f5a20f2f670c0b924c0e314021991cb14a74ff87a6e9d7181734a  m8/images/rootfs.ext2' | sha256sum -c -
cd m10
mkdir -p images
work=$(mktemp -d "$PWD/package.XXXXXXXX")
tree=$work/tree
mkdir "$tree" "$work/base"
trap 'if mountpoint -q "$work/base"; then umount "$work/base"; fi; rm -rf "$work"' EXIT
mount -o ro,loop ../m8/images/rootfs.ext2 "$work/base"
cp -a "$work/base/." "$tree/"
umount "$work/base"
rmdir "$tree/lost+found"
rm -f "$tree/usr/share/drirc.d/00-virtio_gpu-defaults.conf" "$tree/usr/share/drirc.d/00-venus-defaults.conf" \
    "$tree/usr/lib/libvulkan_virtio.so" "$tree"/usr/share/vulkan/icd.d/virtio*.json \
    "$tree/etc/systemd/network/eth0.network" "$tree/etc/systemd/system/getty.target.wants/serial-getty@ttyS0.service"
for overlay in graphics/root network/root kernel-root; do
    tar --owner=0 --group=0 -C "$overlay" -cf - . | tar -C "$tree" -xpf -
done
mkdir -p "$tree/usr/lib/firmware"
tar -xf firmware.tar -C "$tree/usr/lib/firmware"
codec=/run/current-system/firmware/cs42l43.bin.zst
echo "868d60081caa037c4b9751a0d19f0aa423c03efd14d0e68626b2fb110b7cef92  $codec" | sha256sum -c -
install -m644 "$codec" "$tree/usr/lib/firmware/"
install -m755 audio src/brightness "$tree/usr/bin/"
(
    cd "$tree"
    sed -i 's/^root:[^:]*/root:*/' etc/shadow
    sed -i '/^root:/s|/usr/bin/nu$|/bin/sh|' etc/passwd
    cat >etc/fstab <<EOF
PARTUUID=ce20d5cf-ac56-402d-b46a-7c7953a1a602 / ext4 rw 0 0
PARTUUID=7d25cbf4-682c-4b77-af05-6e288761c630 /boot vfat noauto,umask=0077,nosuid,nodev,noexec 0 0
EOF
    mkdir -p boot
    sed -i 's/pcmC0D0p/pcmC0D2p/' usr/lib/udev/rules.d/80-playback.rules
    sed -i 's/QEMU/SoundWire/' usr/lib/systemd/system/playback-init.service
    sed -i '1d;s/card 0 device 0/card 0 device 2/' usr/share/alsa/alsa.conf
    echo 'SUBSYSTEM=="drm", KERNEL=="renderD128", TAG+="systemd"' >usr/lib/udev/rules.d/79-xe.rules
    sed -i '/^\[Unit\]/a Requires=dev-dri-renderD128.device\nAfter=dev-dri-renderD128.device' usr/lib/systemd/system/niri.service
    sed -i '/^binds {/a\    XF86MonBrightnessUp { spawn "/usr/bin/brightness" "up"; }\n    XF86MonBrightnessDown { spawn "/usr/bin/brightness" "down"; }' etc/niri.kdl
    echo 'output "eDP-1" { scale 2; }' >>etc/niri.kdl
)
cp kernel.config images/
chroot /var/lib/machines/br-m51 /usr/bin/python3 -B /storage/brhello/m10/src/audit.py "/storage/brhello/m10/$(basename "$work")/tree" >images/audit.json
mkdir -p "$work/kernel/x86/microcode"
cp GenuineIntel.bin "$work/kernel/x86/microcode/"
(cd "$work"; echo kernel/x86/microcode/GenuineIntel.bin | cpio -o -H newc >initrd)
ukify=(/nix/store/*/lib/systemd/ukify)
stub=$(dirname "$ukify")/boot/efi/linuxx64.efi.stub
python=(/nix/store/*-python3-*/bin/python3)
"$python" - "$stub" "$work/stub" <<'PY'
from pathlib import Path
import sys
data = Path(sys.argv[1]).read_bytes()
old, new = (s.encode("utf-16le") for s in (r"\loader\random-seed", r"\EFI\Linux\br10.rnd"))
if len(old) != len(new) or data.count(old) != 1:
    raise ValueError("Unexpected systemd-stub random seed path")
Path(sys.argv[2]).write_bytes(data.replace(old, new))
PY
"$ukify" build --stub="$work/stub" --linux=bzImage --initrd="$work/initrd" \
    --cmdline='root=PARTUUID=ce20d5cf-ac56-402d-b46a-7c7953a1a602 rootwait rw net.ifnames=0 systemd.wants=niri.service' \
    --os-release="@$tree/usr/lib/os-release" --uname=6.18.7 --output=images/buildroot.efi
"$ukify" inspect images/buildroot.efi | grep -E '^\.(linux|initrd|cmdline|osrel)|PARTUUID'
tar --acls --xattrs --xattrs-include='*' --numeric-owner -C "$tree" -cf - . | zstd -T4 -2 -f -o images/root.tar.zst
cd images
sha256sum root.tar.zst buildroot.efi audit.json kernel.config | tee SHA256SUMS
