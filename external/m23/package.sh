#!/bin/bash
# Package only the current clean build. The restricted os worker writes below job/.
set -euo pipefail
base=$PWD
profile=$1
rev=$2
case $profile in qemu|ux) ;; *) exit 2 ;; esac
test "$(id -u)" = 1000
[[ $rev =~ ^[0-9a-f]{40}$ ]]
work=$base
if [[ $# = 3 ]]; then
    test "$3" = job
    work=$base/job
else
    test "$rev" = "$(git -C repo rev-parse HEAD)"
    git -C repo diff --exit-code HEAD -- external
fi
src=$work/repo/external
dest=$work/$profile
mkdir -p "$dest"
exec 8<"$dest"
flock -n 8
tmp=$(mktemp -d "$work/.package.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
export PATH="$base/rust/bin:$base/out/host/bin:$PATH"
export LC_ALL=C.UTF-8
cd "$tmp"
mkdir -p m19/{root,images}
root=$PWD/m19/root
ln -s "$base/linux-$profile/bzImage" m19/bzImage
for tree in runtime m8/root m10/network/root m11/root overlay; do
    cp -a "$base/$tree/." "$root/"
done
if [[ $profile = ux ]]; then
    cp -a "$base/m10/graphics/root/." "$base/linux-ux/kernel-root/." "$root/"
    cp -a "$base/inputs/firmware" "$root/usr/lib/"
    install -m755 "$base/m10/audio" "$root/usr/bin/"
else
    rm "$root/usr/bin/power-idle"
fi
(
    cd "$root"
    # The UKI never serializes the contents of the devtmpfs mount point.
    rm -f dev/{fd,stdin,stdout,stderr} init \
        etc/systemd/system/getty.target.wants/serial-getty@ttyS0.service \
        etc/systemd/system/sockets.target.wants/systemd-report-sign-plain.socket
    mkdir -p boot home etc/systemd/system/getty.target.wants
    chmod 700 root
    sed -i 's/^root:[^:]*/root:*/' etc/shadow
    sed -i '/^root:/s|:[^:]*$|:/bin/sh|' etc/passwd
    chmod 600 etc/shadow
    chmod 755 usr/bin/busybox
    install -Dm644 "$base/inputs/NotoSansSC-VF.ttf" usr/share/fonts/noto/NotoSansSC-VF.ttf
    install -Dm644 "$base/inputs/NotoSansSC-LICENSE" usr/share/licenses/noto/LICENSE
    install -Dm644 "$src/m51/fonts.conf" etc/fonts/fonts.conf
    install -Dm644 "$src/session/pam" etc/pam.d/niri
    sed -i '/pam_systemd.so/s/$/ default-capability-bounding-set=~CAP_WAKE_ALARM/' etc/pam.d/niri
    units=usr/lib/systemd/system
    install -m644 "$src/desktop/desktop-bus.service" "$src/session/niri.service" "$units/"
    sed -i '/^\[Unit\]/a After=dev-dri-renderD128.device\nRequires=desktop-bus.service\nAfter=desktop-bus.service
            /^\[Service\]/a Environment=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/desktop-bus/bus' "$units/niri.service"
    sed '/^binds {/,$d' "$src/session/config.kdl" >etc/niri.kdl
    cat >>etc/niri.kdl <<'KDL'
spawn-at-startup "/usr/bin/pinyin"
spawn-at-startup "/usr/bin/terminal"
spawn-at-startup "/usr/bin/files" "--portal"
spawn-at-startup "/usr/bin/power" "brightness" "restore"
spawn-at-startup "/usr/bin/panel"
spawn-at-startup "/usr/bin/power-idle"
binds {
    Mod+S { spawn "/usr/bin/panel" "settings"; }
    Mod+Return { spawn "/usr/bin/terminal"; }
    XF86MonBrightnessUp { spawn "/usr/bin/brightness" "up"; }
    XF86MonBrightnessDown { spawn "/usr/bin/brightness" "down"; }
    Alt+E { spawn "/usr/bin/files"; }
KDL
    sed '1,/^binds {/d' "$src/session/config.kdl" >>etc/niri.kdl
    if [[ $profile = ux ]]; then
        echo 'output "eDP-1" { scale 2; }' >>etc/niri.kdl
        rm -f usr/lib/libvulkan_virtio.so usr/share/vulkan/icd.d/virtio* \
            usr/share/drirc.d/00-{venus,virtio_gpu}-defaults.conf etc/systemd/network/eth0.network
        sed -i 's/pcmC0D0p/pcmC0D2p/' usr/lib/udev/rules.d/80-playback.rules
        sed -i 's/QEMU/SoundWire/' "$units/playback-init.service"
        sed -i '1d;s/card 0 device 0/card 0 device 2/' usr/share/alsa/alsa.conf
    fi
)
bash "$src/m19/profile.sh" "$profile" "$rev" "$src"
chmod 755 "$root/usr/bin/brightness"
bash "$src/m22/runtime.sh" "$base/out/staging"
bash "$src/m19/os.sh" "$root" "$base/out"

# Build a new PE from the pinned systemd stub, fresh kernel and Intel microcode.
# Preserve the original dedicated random seed location and m19 PE layout.
python3 - "$base/inputs/systemd-262.2/lib/systemd/boot/efi/linuxx64.efi.stub" <<'PY'
import pathlib, sys, hashlib
stub = pathlib.Path(sys.argv[1]).read_bytes()
if hashlib.sha256(stub).hexdigest() != "1a453a222895736a7ec82c71c0f3043d2938d9d1d5f7ac937da222e74bb06b3b":
    raise ValueError("Wrong systemd stub")
old, new = (s.encode("utf-16le") for s in (r"\loader\random-seed", r"\EFI\Linux\br10.rnd"))
if len(old) != len(new) or stub.count(old) != 1:
    raise ValueError("Unexpected seed path")
pathlib.Path("stub").write_bytes(stub.replace(old, new))
PY
mkdir -p kernel/x86/microcode
cp "$base/inputs/GenuineIntel.bin" kernel/x86/microcode/
echo kernel/x86/microcode/GenuineIntel.bin | cpio -o -H newc --owner=0:0 >early.cpio
test "$(stat -c %s early.cpio)" = 82432
python3 "$base/out/build/systemd-262.2/src/ukify/ukify.py" build --stub=stub \
    --linux=m19/bzImage --initrd=early.cpio --cmdline=rw --uname=6.18.7 \
    --os-release="@$root/usr/lib/os-release" --output=template.efi
m19/image build template.efi "$profile" "$rev" m19/root m19/images/buildroot.efi
PYTHONPATH="$src/m51" python3 -B "$src/m19/audit.py" "$profile" --clean "$base/out/images/packages.json"
cp "$base/linux-$profile/kernel.config" m19/images/
cd m19/images
sha256sum buildroot.efi audit.json files.txt kernel.config >SHA256SUMS
cp buildroot.efi audit.json files.txt kernel.config SHA256SUMS "$dest/"
cd "$dest"
sha256sum -c SHA256SUMS
echo "Packaged $profile at $rev in $SECONDS seconds"
