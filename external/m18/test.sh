#!/bin/sh
# Embedded in a read-only test disk by m18vm.py. Only synthetic state.
set -eu
trap 'poweroff' EXIT
sleep 4
test -d /sys/firmware/efi
test "$(cat /proc/1/comm)" = systemd
grep ' / / rw.* - rootfs ' /proc/self/mountinfo
for service in sshd systemd-networkd systemd-resolved systemd-logind; do
    systemctl is-active "$service"
done
networkctl --no-pager status eth0 | grep routable
if test "$phase" = save; then
    ! grep ' /data ' /proc/self/mountinfo || exit 1
    head -n 3 /proc/meminfo
    echo synthetic >/etc/wpa_supplicant.conf
    chmod 600 /etc/wpa_supplicant.conf
    echo added >/home/desktop/saved
    echo edited >/etc/issue
    rm /usr/bin/hello
    cp /etc/machine-id /root/id-check
    cp /etc/ssh/ssh_host_ed25519_key.pub /root/ssh-check
    os save
else
    test "$(grep -c ' /data rw.* - ext4 ' /proc/self/mountinfo)" = 1
    test "$(cat /home/desktop/saved)" = added
    test "$(cat /etc/issue)" = edited
    test ! -e /usr/bin/hello
    test "$(cat /etc/wpa_supplicant.conf)" = synthetic
    diff /etc/machine-id /root/id-check
    diff /etc/ssh/ssh_host_ed25519_key.pub /root/ssh-check
    test -x /data/desktop/cargo/bin/niri
    if test "$phase" != desktop; then test "$(cat /data/probe)" = permanent; fi
fi
case "$phase" in
    desktop)
        echo permanent >/data/probe
        systemd-run --wait --pipe --uid=desktop -E HOME=/home/desktop \
            -E CARGO_HOME=/data/desktop/cargo -E PATH=/usr/bin:/data/desktop/cargo/bin \
            /bin/sh /tmp/dev-test.sh ;;
    update)
        cat /dev/vdd >/tmp/update.efi
        chmod 600 /tmp/update.efi
        os update /tmp/update.efi "$revision" "$checksum"
        if os save >/tmp/rejected 2>&1; then exit 1; fi
        grep 'Boot the installed UKI' /tmp/rejected ;;
    rollback)
        test "$(cat /etc/m18-test)" = update
        test "$(os version)" = "$revision"
        set -- /run/user/1000/niri.*.sock
        socket=$1
        niri() {
            systemd-run --wait --pipe --uid=desktop -E HOME=/home/desktop \
                -E XDG_RUNTIME_DIR=/run/user/1000 -E NIRI_SOCKET="$socket" \
                /data/desktop/cargo/bin/niri msg "$@"
        }
        niri action spawn -- /data/desktop/cargo/bin/terminal
        sleep 4
        niri windows >/tmp/windows
        grep 'App ID: "terminal"' /tmp/windows
        for app in niri zed terminal nu; do
            found=no
            for f in /proc/[0-9]*/exe; do
                if test "$(readlink "$f")" = "/data/desktop/cargo/bin/$app"; then
                    found=yes
                    if test "$app" = terminal; then grep -q libvulkan_virtio "${f%exe}maps"; fi
                fi
            done
            test "$found" = yes
        done
        os rollback ;;
    previous)
        test ! -e /etc/m18-test
        test "$(os version)" = "$original" ;;
esac
sync
echo M18-OK
