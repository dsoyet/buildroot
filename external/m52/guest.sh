#!/bin/bash
# Reuse the M5.1 build tree. Only modify a fresh copy of the guest filesystem.
set -euo pipefail
cd /storage/brhello
test "$(id -u)" != 0
grep -qx 0 m51/result
sha256sum -c - <<'EOF'
ec159fad54c378b373d97bb41f304fcd83bad922e432e06f9a67246a4159a20b  m51/images/rootfs.ext2
EOF
src=m51/chromium-159.0.8154.112
cmp external/m51/args.gn "$src/out/m51/args.gn"
export PATH="$PWD/m51/tools:$PATH"
(
    cd "$src"
    change=../../m52/venus-canvas.patch
    patch -p1 --forward --batch --fuzz=0 --dry-run < "$change"
    patch -p1 --forward --batch --fuzz=0 < "$change"
    trap 'patch -p1 -R --batch --fuzz=0 < "$change"' EXIT
    third_party/ninja/ninja -C out/m51 -n chrome > ../../m52/plan.log
    tail -1 ../../m52/plan.log
    third_party/ninja/ninja -C out/m51 -j16 chrome 2>&1 | tee ../../m52/compile.log
)
out=m52/images
mkdir -p "$out"
cp --sparse=always m51/images/{rootfs.ext2,bzImage,empty-home.ext4,tools.ext2,build.txt,packages.json} "$out/"
image=$out/rootfs.ext2
debugfs=m51/host/sbin/debugfs
"$debugfs" -R 'cat /etc/pam.d/niri' "$image" > m52/pam
grep -q 'pam_systemd.so' m52/pam
sed -i '/pam_systemd.so/s/$/ default-capability-bounding-set=~CAP_WAKE_ALARM/' m52/pam
"$debugfs" -w -f - "$image" <<EOF
rm /usr/lib/chromium/chrome
write $src/out/m51/chrome /usr/lib/chromium/chrome
set_inode_field /usr/lib/chromium/chrome uid 0
set_inode_field /usr/lib/chromium/chrome gid 0
rm /etc/pam.d/niri
write m52/pam /etc/pam.d/niri
set_inode_field /etc/pam.d/niri uid 0
set_inode_field /etc/pam.d/niri gid 0
EOF
"$debugfs" -R 'cat /etc/pam.d/niri' "$image" | cmp - m52/pam
m51/host/sbin/e2fsck -fn "$image"
{
    echo 'M5.2 incremental Chromium and Niri PAM update'
    sha256sum m51/images/rootfs.ext2 m52/venus-canvas.patch "$src/out/m51/chrome" m52/pam
} >> "$out/build.txt"
PYTHONPATH=$PWD python3 -B m52/audit.py m52
