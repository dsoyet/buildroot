#!/bin/bash
# Build only against the pinned, public M17 tree. Reuse M18's device profiles.
set -euo pipefail
[[ $1 = ux || $1 = qemu ]]
test "$(id -u)" = 1000
test -d m19/root
sed -e 's/m18/m19/g; s/M18/M19/g' \
    -e 's|mkdir -p data|mkdir -m700 -p home/share|; s| /data ext4 | /home/share ext4 |' \
    -e 's|LABEL=M19DATA|UUID=9873f967-b132-4fb4-86ec-61340155da86|' \
    "${3:-m19/src}/m18/profile.sh" | bash -s -- "$1" "$2" "${3:+clean}"

if [[ $# = 3 ]]; then
    src=$3
    cd m19/root
    rmdir home/desktop
    sed -i '/<application .*executable="chromium\|<application .*executable="chrome"/,/<\/application>/d' usr/share/drirc.d/00-mesa-defaults.conf
    bash "$src/m19/session.sh" "$1"
    sed -i 's|^PATH=|PATH=/home/share/.local/share/buildroot/rust-shims:|' etc/share.env
    exit
fi

if [[ $1 = ux ]]; then
    # This M16 logind client runs as share. Never resolve a user's Niri as root.
    if ! test -f m19/src/m22/cross.sh; then export PATH="$PWD/m51/host/bin:$PATH"; fi
    protocol=$(x86_64-linux-gcc -print-sysroot)/usr/share/wayland-protocols/staging/ext-idle-notify/ext-idle-notify-v1.xml
    obj=$(mktemp -d)
    trap 'rm -rf "$obj"' EXIT
    wayland-scanner client-header "$protocol" "$obj/idle.h"
    wayland-scanner private-code "$protocol" "$obj/idle-protocol.c"
    sed -e '1i #include <unistd.h>' \
        -e '/^int main(int argc, char \*\*argv) {/a\    if (getuid() != 1000 || geteuid() != 1000) return 1;' \
        -e 's|/usr/bin/niri |/home/share/.cargo/bin/niri |g' \
        m19/src/m16/idle.c >"$obj/idle.c"
    x86_64-linux-gcc -Wall -Wextra -Os -s "$obj/idle.c" "$obj/idle-protocol.c" \
        -lwayland-client -lsystemd -o m19/root/usr/bin/power-idle
else
    rm m19/root/usr/bin/power-idle
fi

cd m19/root
grep -q '^desktop:x:1000:1000:.*:/home/desktop:/usr/bin/nu$' etc/passwd
rmdir home/desktop
rm usr/bin/{nu,niri,zed,terminal,files,pinyin,panel,player,codex-acp}
rm usr/bin/codex-resources/bwrap
rmdir usr/bin/codex-resources
rm usr/share/m4/defaults.nu
rmdir usr/share/m4
sed -i '/<application .*executable="chromium\|<application .*executable="chrome"/,/<\/application>/d' usr/share/drirc.d/00-mesa-defaults.conf
bash ../src/session.sh "$1"
