#!/bin/sh
set -eu
sed -i '/^root:/s|:[^:]*$|:/usr/bin/nu|' "$1/etc/passwd"
echo /usr/bin/nu > "$1/etc/shells"

# systemd installs these desktop hooks even on a console-only build.
cd "$1"
install -d -m 0700 root/.config/nushell
echo '$env.config.show_banner = false' > root/.config/nushell/config.nu
echo '$env.LANG = "C.UTF-8"' > root/.config/nushell/env.nu
rm -f etc/X11/xinit/xinitrc.d/50-systemd-user.sh usr/lib/tmpfiles.d/x11.conf \
    usr/lib/systemd/user/xdg-desktop-autostart.target \
    usr/lib/systemd/systemd-xdg-autostart-condition \
    usr/lib/systemd/user-generators/systemd-xdg-autostart-generator
if [ -d etc/X11 ]; then
    rmdir etc/X11/xinit/xinitrc.d etc/X11/xinit etc/X11
fi
# The SDK ldd script requires Bash extensions. No target development tools.
rm -f usr/bin/ldd usr/bin/dbus-test-tool usr/bin/dbus-launch usr/bin/dbus-run-session
# Bash helper for distribution package upgrades, unused on this image.
rm -f usr/lib/systemd/systemd-update-helper
