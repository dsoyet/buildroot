#!/bin/bash
set -eu
# Only keyboard definitions are needed. Do not retain the X11 data directory.
if [ -d "$1/usr/share/X11/xkb" ]; then
    mkdir -p "$1/usr/share/xkb"
    cp -a "$1/usr/share/X11/xkb/." "$1/usr/share/xkb/"
    rm -rf "$1/usr/share/X11/xkb"
    rmdir "$1/usr/share/X11"
fi
# Keep PAM modules referenced by login, systemd and the local session.
for module in "$1"/usr/lib/security/pam_*.so; do
    case "${module##*/}" in
        pam_unix.so|pam_limits.so|pam_env.so|pam_deny.so|pam_permit.so|pam_systemd.so|\
        pam_rootok.so|pam_loginuid.so|pam_keyinit.so|pam_namespace.so|pam_umask.so) ;;
        *) rm -f "$module" ;;
    esac
done
# Keep libinput's udev helpers and quirks, omit interactive diagnostic tools.
rm -rf "$1/usr/libexec/libinput"
rm -f "$1/usr/share/hwdata/pci.ids" "$1/usr/share/hwdata/usb.ids"
rm -f "$1/usr/bin/wayland-scanner" "$1/usr/bin/pam_timestamp_check"
rm -f "$1/usr/bin/libinput" "$1/usr/bin/xmlcatalog" "$1/usr/bin/xmllint"
if [[ ${2:-} = runtime-only ]]; then exit 0; fi
cd /storage/brhello
bash external/session/build.sh
dir=external/session
install -Dm755 niri-src/target/x86_64-unknown-linux-gnu/release/niri "$1/usr/bin/niri"
"$HOST_DIR/bin/x86_64-linux-strip" "$1/usr/bin/niri"
install -Dm644 "$dir/config.kdl" "$1/etc/niri.kdl"
install -Dm644 "$dir/niri.service" "$1/usr/lib/systemd/system/niri.service"
install -Dm644 "$dir/pam" "$1/etc/pam.d/niri"
