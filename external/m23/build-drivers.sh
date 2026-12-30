#!/bin/bash
# Use only the current Buildroot tree and source downloads, never a desktop image.
set -euo pipefail
test "$(id -u)" != 0
ext=$PWD/repo/external
out=$PWD/out
exec 9<"$out"
flock -n 9
exec > >(tee -a "$out/build.log") 2>&1
git -C repo rev-parse HEAD
git -C repo diff --exit-code HEAD -- external
test -x "$out/host/bin/x86_64-linux-gcc"
test -f "$out/host/lib/libzstd.a"
mkdir -p m8 m10/{network,graphics} m11 dl/{extras,debian}
ln -sfn "$ext/m8" m8/src
ln -sfn "$ext/m10" m10/src
ln -sfn "$PWD/dl/debian" m10/graphics/pkgs
for file in dl/extras/*.tar.*; do
    case ${file##*/} in
        alsa-lib-*) dir=m8 ;;
        wpa_supplicant-*|libnl-*) dir=m10/network ;;
        libva-*|intel-media-*|intel-gmmlib-*) dir=m11 ;;
        *) continue ;;
    esac
    ln -sfn "$PWD/$file" "$dir/"
done

bash "$ext/m8/build.sh" "$out"
"$out/host/bin/x86_64-linux-gcc" -Wall -Wextra -Werror -Os -s -I"$ext/m8" -Im8/sdk/usr/include -Lm8/sdk/usr/lib \
    "$ext/m10/audio.c" -lasound -lm -o m10/audio
bash "$ext/m10/network.sh" "$out" "$ext/m15/wpa.config"
install -Dm755 "$out/build/openssh-10.6p2/ssh-keygen" m10/network/root/usr/bin/

# Independent build directories and read-only access to the common sysroot.
BR_JOBS=${MEDIA_JOBS:-16} bash "$ext/m11/build.sh" "$out" > "$out/media.log" 2>&1 &
media=$!
BR_JOBS=${MESA_JOBS:-16} bash "$ext/m10/graphics.sh" "$out" > "$out/graphics.log" 2>&1 &
graphics=$!
status=0
wait "$media" || { status=1; tail -n 20 "$out/media.log"; }
wait "$graphics" || { status=1; tail -n 20 "$out/graphics.log"; }
test "$status" = 0

# The final archive has the generated user tables and systemd presets.
# Buildroot's intermediate target/ tree has neither.
target=$(mktemp -d "$PWD/.runtime.XXXXXX")
trap 'rm -rf "$target"' EXIT
tar -C "$target" --no-same-owner -xpf "$out/images/rootfs.tar"
# Buildroot archives ./ as 0555. Keep this unprivileged staging tree writable.
chmod u+w "$target"
grep -q '^dbus:x:101:' "$target/etc/group"
grep -q '^systemd-journal:x:104:' "$target/etc/group"
grep -q '^sshd:x:101:102:' "$target/etc/passwd"
grep -q '^systemd-network:x:102:105:' "$target/etc/passwd"
grep -q '^desktop:x:1000:1000:' "$target/etc/passwd"
test -L "$target/etc/systemd/system/multi-user.target.wants/systemd-networkd.service"
test -L "$target/etc/systemd/system/sysinit.target.wants/systemd-resolved.service"

# Keep the M22 maintenance environment, including PAM and native Wayland data.
bash "$ext/session/install.sh" "$target" runtime-only
bash "$ext/m4/install.sh" "$target" runtime-only
(
    cd "$target"
    rm -f etc/X11/xinit/xinitrc.d/50-systemd-user.sh usr/lib/tmpfiles.d/x11.conf \
        usr/lib/systemd/user/xdg-desktop-autostart.target \
        usr/lib/systemd/systemd-xdg-autostart-condition \
        usr/lib/systemd/user-generators/systemd-xdg-autostart-generator \
        usr/bin/{ldd,dbus-test-tool,dbus-launch,dbus-run-session,texturator} \
        usr/lib/systemd/systemd-update-helper usr/lib/libstdc++.so.*-gdb.py
    if test -d etc/X11; then rmdir etc/X11/xinit/xinitrc.d etc/X11/xinit etc/X11; fi
    rm -rf usr/share/vulkan/registry
)
test ! -L runtime
rsync -aH --delete "$target/" runtime/
test runtime/usr/bin/git -ef runtime/usr/bin/git-upload-pack
make -C "$out" legal-info
/usr/bin/python3 "$ext/m23/build-info.py"
echo "Drivers and manifests complete after $SECONDS s"
