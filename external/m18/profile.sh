#!/bin/bash
set -euo pipefail
base=$PWD
cd m18/root
echo "$1" >usr/lib/m18-profile
echo "$2" >usr/lib/m18-version
mkdir -p data
# NSS here is Mozilla's browser stack. Leave glibc libnss_*.so and nss.h intact.
rm -rf usr/lib/chromium
rm -f usr/bin/chromium usr/bin/prerr.properties usr/share/pci.ids.gz usr/lib/libpci.so* \
    usr/lib/lib{freebl3,nspr4,nss3,nssckbi,nssdbm3,nssutil3,plc4,plds4,smime3,softokn3,ssl3}.so
chmod 4750 usr/libexec/dbus-daemon-launch-helper
sed -i '/[Cc]hromium/d' usr/share/alsa/alsa.conf
mkdir -p etc/systemd/journald.conf.d
printf '[Journal]\nStorage=volatile\n' >etc/systemd/journald.conf.d/ram.conf
# Generate host keys on first use. Authorization keys only come from local provisioning.
if [[ ${3:-} != clean ]]; then install -m755 "$base"/m51/build/openssh-*/ssh-keygen usr/bin/; fi
test -x usr/bin/ssh-keygen
sed -i '/^\[Service\]/a ExecStartPre=/bin/sh -ec "test -s /etc/ssh/ssh_host_ed25519_key || /usr/bin/ssh-keygen -q -t ed25519 -N \\x27\\x27 -f /etc/ssh/ssh_host_ed25519_key"' usr/lib/systemd/system/sshd.service
rm -f etc/systemd/system/network-online.target.wants/systemd-networkd-wait-online.service
if [[ $1 = qemu ]]; then
    rm -rf usr/lib/{firmware,modules,va} usr/lib/modules-load.d/lunar-lake.conf
    rm -f usr/lib/lib{vulkan_intel,igdgmm}.so* usr/share/vulkan/icd.d/intel* \
        usr/lib/systemd/system/multi-user.target.wants/power.service \
        usr/lib/systemd/system/timers.target.wants/power-low.timer \
        usr/lib/udev/rules.d/80-power.rules etc/systemd/system/multi-user.target.wants/wifi.service \
        etc/systemd/network/20-wlan.network
    mkdir -p var/lib/power
    sed -i 's@ReadWritePaths=/sys/devices/system/cpu/cpufreq@ReadWritePaths=-/sys/devices/system/cpu/cpufreq@' usr/lib/systemd/system/panel@.service
    if [[ ${3:-} != clean ]]; then
    vm=$base/m51/target/usr
    cp -a "$vm"/lib/{libEGL.so*,libGLESv2.so*,libgallium*.so*,libgbm.so*,gbm,libvulkan_virtio.so} usr/lib/
    cp "$vm"/share/vulkan/icd.d/virtio* usr/share/vulkan/icd.d/
    cp "$vm"/share/drirc.d/*{venus,virtio_gpu}* usr/share/drirc.d/
    cp "$base"/m8/root/usr/lib/udev/rules.d/80-playback.rules usr/lib/udev/rules.d/
    cp "$base"/m8/root/usr/lib/systemd/system/playback-init.service usr/lib/systemd/system/
    cp "$base"/m8/root/usr/bin/audio usr/bin/
    sed '/[Cc]hromium/d' "$base"/m8/root/usr/share/alsa/alsa.conf >usr/share/alsa/alsa.conf
    fi
    printf '[Match]\nName=eth0\n[Network]\nDHCP=ipv4\n' >etc/systemd/network/eth0.network
    # Serial maintenance is exclusive to the disposable WHPX profile.
    cat >etc/systemd/system/serial-getty@ttyS0.service <<'EOF'
[Unit]
Description=M18 local VM maintenance
After=systemd-user-sessions.service
[Service]
ExecStart=/bin/sh -i
KillSignal=SIGHUP
Environment=HOME=/root PATH=/usr/bin
StandardInput=tty-force
StandardOutput=tty
StandardError=tty
TTYPath=/dev/ttyS0
Restart=always
EOF
    ln -sf ../serial-getty@ttyS0.service etc/systemd/system/getty.target.wants/
    data=LABEL=M18DATA
    esp=LABEL=M18ESP
else
    # Keep a local unprivileged rescue shell even when the data disk is missing.
    cat >etc/systemd/system/getty@tty3.service <<'EOF'
[Unit]
Description=Local maintenance shell
After=systemd-user-sessions.service
[Service]
User=desktop
Environment=HOME=/home/desktop PATH=/usr/bin
ExecStart=/bin/sh -i
KillSignal=SIGHUP
StandardInput=tty
StandardOutput=tty
StandardError=tty
TTYPath=/dev/tty3
TTYReset=yes
Restart=always
EOF
    ln -sf ../getty@tty3.service etc/systemd/system/getty.target.wants/
    if [[ ${3:-} = clean ]]; then
        # os update imports this file only on the device, outside the public archive.
        ln -sfn ux-fstab etc/fstab
        exit 0
    fi
    data=PARTUUID=ce20d5cf-ac56-402d-b46a-7c7953a1a602
    esp=PARTUUID=7d25cbf4-682c-4b77-af05-6e288761c630
fi
cat >etc/fstab <<EOF
$data /data ext4 rw,nosuid,nodev,nofail,x-systemd.device-timeout=3s 0 0
$esp /boot vfat noauto,umask=0077,nosuid,nodev,noexec 0 0
EOF
