#!/bin/bash
set -euo pipefail
cd /storage/brhello
src=m51/chromium-159.0.8154.112/out/m51
dest=$1/usr/lib/chromium
install -Dm755 "$src/chrome" "$dest/chrome"
install -Dm755 "$src/chrome_crashpad_handler" "$dest/chrome_crashpad_handler"
for name in snapshot_blob.bin libEGL.so libGLESv2.so icudtl.dat v8_context_snapshot.bin resources.pak chrome_100_percent.pak chrome_200_percent.pak locales/en-US.pak; do
    install -Dm644 "$src/$name" "$dest/$name"
done
ln -sfn ../lib/chromium/chrome "$1/usr/bin/chromium"
sed -i '/^binds {/a\    Alt+F3 { spawn "/usr/bin/chromium"; }' "$1/etc/niri.kdl"
install -Dm644 external/m51/fonts.conf "$1/etc/fonts/fonts.conf"
# Only runtime libraries are needed from pciutils and NSS.
rm -f "$1"/usr/bin/{lspci,pcilmr,compile-et.pl,setpci,update-pciids,certutil} "$1/usr/lib/libnssckbi-testlib.so"
