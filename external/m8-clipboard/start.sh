#!/bin/sh
# Enable the optional component in /run for a single M8 test boot.
set -eu
cd /run/clip
test -c /dev/virtio-ports/com.redhat.spice.0
mkdir -p /run/udev/rules.d /run/systemd/system
cp usr/lib/udev/rules.d/80-m8-clipboard.rules /run/udev/rules.d/
udevadm control --reload
udevadm trigger --settle --subsystem-match=virtio-ports --attr-match=name=com.redhat.spice.0
sed 's|^ExecStart=/usr/|ExecStart=/run/clip/usr/|' usr/lib/systemd/system/m8-clipboard.service > /run/systemd/system/m8-clipboard.service
systemctl daemon-reload
systemctl enable --runtime m8-clipboard.service
if systemctl is-active --quiet niri.service; then
    systemctl restart m8-clipboard.service
fi
