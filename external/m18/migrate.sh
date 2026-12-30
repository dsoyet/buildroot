#!/usr/bin/env bash
# NixOS Live only. The caller owns the read-only mount and private RAM staging.
set +x
set -euo pipefail
umask 077
trap 'echo "M18 migration stopped at line $LINENO. Discard the staged copy." >&2' ERR
test "$#" = 3
old=$1
tree=$2
src=$3
test "$(id -u)" = 0
grep -qx ID=nixos /etc/os-release
for dir in "$old" "$tree" "$src"; do
    [[ $dir = /* && $dir != / && -d $dir && $(realpath -e "$dir") = "$dir" ]]
done
[[ $src = */desktop/src && $src/ != "$tree/"* && $tree/ != "$src/"* ]]
[[ ! -e $src/buildroot && ! -L $src/buildroot ]]
test "$(stat -f -c %T "$tree")" = tmpfs
test "$(stat -f -c %T "$src")" = tmpfs
test "$(findmnt -rn -M "$old" -o FSTYPE)" = ext4
test "$(findmnt -rn -M "$old" -o SOURCE)" -ef /dev/disk/by-partuuid/ce20d5cf-ac56-402d-b46a-7c7953a1a602
test "$(findmnt -rnR -M "$old" -o TARGET | wc -l)" = 1
[[ ,$(findmnt -rn -M "$old" -o OPTIONS), = *,ro,* ]]
grep -qx ux "$tree/usr/lib/m18-profile"
grep -qx ID=buildroot "$old/usr/lib/os-release"
for path in etc etc/ssh root home home/desktop var/lib; do
    for base in "$old" "$tree"; do
        [[ -d $base/$path && $(realpath -e "$base/$path") = "$base/$path" ]]
    done
done
for path in machine-id ssh/operator.pub ssh/ssh_host_ed25519_key wpa_supplicant.conf shadow passwd group niri.kdl fstab profile; do
    file=$old/etc/$path
    [[ -f $file && ! -L $file && -s $file && $(stat -c %u "$file") = 0 ]]
done
for path in ssh/operator.pub ssh/ssh_host_ed25519_key wpa_supplicant.conf shadow; do
    test "$(stat -c %a "$old/etc/$path")" = 600
done
grep -Eq '^[0-9a-f]{32}$' "$old/etc/machine-id"
grep -q '^desktop:x:1000:1000:[^:]*:/home/desktop:/usr/bin/nu$' "$old/etc/passwd"
grep -q '^desktop:x:1000:' "$old/etc/group"
test "$(stat -c %u:%g "$old/home/desktop")" = 1000:1000
project=$old/home/desktop/buildroot
[[ -d $project && ! -L $project && $(stat -c %u "$project") = 1000 ]]
# Do not silently discard locally edited boot or compositor configuration.
(
    cd "$old"
    sha256sum --status -c - <<'EOF'
43461929e9d0487f1c22111f2e1965d7e5bc4fff52033b7b20cdaf56822ddb34  etc/fstab
28f9c0530bf259faa69a729bcc1b7a302008372eb5006efa7dbab36606a15f47  etc/niri.kdl
61062e0475596a77a77d8d71238ed686acc6ee42836abda4abd41ea8efe6b831  etc/profile
EOF
)

# Never follow user links. Keep the legacy rollback store, browser profiles and
# old executable tree on p5. The independent project copy includes local edits.
opts=(-aHAXx --numeric-ids --checksum)
rsync "${opts[@]}" --relative \
    --exclude=/etc/fstab --exclude=/etc/niri.kdl --exclude=/etc/shells --exclude=/etc/profile \
    --exclude=/etc/desktop.env --exclude=/etc/systemd/network-online.target.wants/systemd-networkd-wait-online.service \
    --exclude=/etc/systemd/system/network-online.target.wants/systemd-networkd-wait-online.service \
    --exclude=/var/lib/ux\* --exclude=/var/lib/systemd/random-seed --exclude=/var/lib/systemd/coredump/\* \
    --exclude=/home/desktop/buildroot --exclude='**/.config/chromium' --exclude='**/.cache/chromium' \
    "$old"/./{etc,home,root,var/lib} "$tree/" 2>/dev/null
rsync "${opts[@]}" "$project" "$src/" 2>/dev/null
ln -s /data/desktop/src/buildroot "$tree/home/desktop/buildroot"
chown -h 1000:1000 "$tree/home/desktop/buildroot"

# Change only known M17 paths, preserving JSONC, unrelated preferences and ACLs.
tmp=$(mktemp "$tree/.migrate.XXXXXXXX")
trap 'rm -f "$tmp"' EXIT
passwd=$tree/etc/passwd
test "$(stat -c %h "$passwd")" = 1
sed '/^desktop:/s|/usr/bin/nu$|/usr/bin/desktop-shell|' "$passwd" >"$tmp"
cat "$tmp" >"$passwd"
settings=$tree/home/desktop/.config/zed/settings.json
if [[ -e $settings || -L $settings ]]; then
    [[ -f $settings && $(realpath -e "$settings") = "$settings" ]]
    test "$(stat -c %u:%h "$settings")" = 1000:1
    sed -E -e 's#("program"[[:space:]]*:[[:space:]]*)"/usr/bin/(nu|desktop-shell)"#\1"/data/desktop/cargo/bin/nu"#g' \
        -e 's#("command"[[:space:]]*:[[:space:]]*)"/usr/bin/codex-acp"#\1"/data/desktop/cargo/bin/codex-acp"#g' "$settings" >"$tmp"
    cat "$tmp" >"$settings"
fi
for path in machine-id ssh/operator.pub ssh/ssh_host_ed25519_key wpa_supplicant.conf shadow group; do
    cmp -s "$old/etc/$path" "$tree/etc/$path"
done
grep -q '^desktop:x:1000:1000:[^:]*:/home/desktop:/usr/bin/desktop-shell$' "$passwd"
echo 'M18 staged device configuration, service state, homes and project.'
