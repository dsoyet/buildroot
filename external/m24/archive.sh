#!/bin/bash
# Called only by fakeroot in the disposable root.
set -euo pipefail
: "${FAKEROOTKEY:?}"
chown -hR 0:0 .
find . -type f -perm /6000 -exec chmod ug-s {} +
chown 1000:1000 home/share
chown "0:$(awk -F: '$1=="dbus" {print $3}' etc/group)" usr/libexec/dbus-daemon-launch-helper
chmod 4750 usr/libexec/dbus-daemon-launch-helper
if [[ -d var/lib/systemd/network ]]; then
    chown "$(awk -F: '$1=="systemd-network" {print $3 ":" $4}' etc/passwd)" var/lib/systemd/network
fi
if [[ -d var/log/journal ]]; then
    chown "0:$(awk -F: '$1=="systemd-journal" {print $3}' etc/group)" var/log/journal
    chmod 2755 var/log/journal
fi
mknod -m600 dev/console c 5 1
find . -printf '%m %U:%G %p %l\n' | sort > "$1"
find . -print0 | sort -z | cpio --null -o -H newc
