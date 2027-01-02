# Assemble only this run's target tree, preserving Buildroot hard links.
tar -C "$root" --no-same-owner -xpf "$out/images/rootfs.tar"
chmod 755 "$root"
(
    cd "$root"
    sha256sum -c "$work/native/ABI.SHA256"
    rm -f init etc/machine-id etc/fstab etc/securetty etc/shells etc/ssh/{moduli,sshd_config} \
        usr/bin/run0 usr/lib/pam.d/systemd-run0 \
        usr/lib/systemd/system-generators/systemd-{gpt-auto,getty,ssh}-generator \
        etc/systemd/system/getty.target.wants/* \
        etc/systemd/system/network-online.target.wants/systemd-networkd-wait-online.service
    rm -rf root home dev etc/pam.d
    mkdir -p boot home dev etc/systemd/network etc/systemd/system/multi-user.target.wants
    mkdir -m700 root home/share
    ln -s usr/lib/systemd/systemd init
    # Keep package-created service accounts and groups. No generated login policy.
    awk -F: '$3 >= 100 && $3 != 1000' etc/passwd > "$work/passwd"
    awk -F: '$3 != 0 && $3 != 1000' etc/group > "$work/group"
    awk -F: 'NR==FNR {service[$1]=1; next} $1 in service' "$work/passwd" etc/shadow > "$work/shadow"
    # The source checkout may have synthetic Windows permissions.
    install -d -m755 etc etc/network etc/niri etc/ssh etc/pam.d etc/systemd etc/systemd/{logind.conf.d,system} \
        etc/udev etc/udev/rules.d
    install -d -m1777 tmp
    install -m644 "$src"/rootfs/etc/{fstab,group,passwd,securetty,shells} etc/
    install -m600 "$src/rootfs/etc/shadow" etc/
    for dir in niri pam.d ssh systemd/logind.conf.d systemd/system udev/rules.d; do
        install -m644 "$src/rootfs/etc/$dir/"* "etc/$dir/"
    done
    for table in passwd group shadow; do
        cat "$work/$table" >> "etc/$table"
    done
    if [[ $profile = zenbook && -n ${M24_AUTH_DIR:-} ]]; then
        [[ $M24_AUTH_DIR = /* ]]
        python3 - "$M24_AUTH_DIR/root.hash" <<'PY'
import re, sys
from pathlib import Path

digest = Path(sys.argv[1]).read_text().rstrip("\n")
if not re.fullmatch(r"\$6\$[./A-Za-z0-9]{1,16}\$[./A-Za-z0-9]{86}", digest):
    sys.exit("Invalid console password hash")
shadow = Path("etc/shadow")
shadow.write_text(shadow.read_text().replace("root:*:", f"root:{digest}:", 1))
PY
        test -s "$M24_AUTH_DIR/operator.pub"
        install -m600 "$M24_AUTH_DIR/operator.pub" etc/ssh/authorized_keys
        test -s "$M24_AUTH_DIR/ssh_host_ed25519_key"
        install -m600 "$M24_AUTH_DIR/ssh_host_ed25519_key" etc/ssh/
        test -s "$M24_AUTH_DIR/wpa_supplicant.conf"
        install -m600 "$M24_AUTH_DIR/wpa_supplicant.conf" etc/
    fi
    : > etc/machine-id
    chmod 755 usr/bin/busybox
    ln -sfn ../getty.service etc/systemd/system/multi-user.target.wants/getty.service
    ln -sfn ../sshd.service etc/systemd/system/multi-user.target.wants/sshd.service
    install -Dm644 "$hw/alsa.conf" usr/share/alsa/alsa.conf
    install -m644 "$hw/80-playback.rules" etc/udev/rules.d/
    if [[ $profile = zenbook ]]; then
        install -Dm644 "$work/inputs/NotoSansSC-VF.ttf" usr/share/fonts/noto/NotoSansSC-VF.ttf
        install -Dm644 "$work/inputs/NotoSansSC-LICENSE" usr/share/licenses/noto/LICENSE
        rm -f usr/lib/libvulkan_virtio.so usr/share/vulkan/icd.d/virtio* \
            usr/share/drirc.d/00-{venus,virtio_gpu}-defaults.conf
        install -m644 "$hw/wpa_supplicant.service" etc/systemd/system/
        ln -s ../wpa_supplicant.service etc/systemd/system/multi-user.target.wants/wpa_supplicant.service
        install -m644 "$hw/20-wlan.network" etc/systemd/network/
        install -Dm644 "$hw/slice.conf" etc/systemd/system/dbus.service.d/slice.conf
        install -m644 "$hw/lid.conf" etc/systemd/logind.conf.d/
        sed -i "/^binds {/r $hw/hotkeys.kdl" etc/niri/config.kdl
        cat "$hw/switch-events.kdl" >> etc/niri/config.kdl
    else
        install -m644 "$hw/eth0.network" etc/systemd/network/
    fi
    rsync -aH --exclude=/bin/bwrap "$work/overlay/usr/" usr/
    test ! -e usr/bin/bwrap
    # Keep the service stacks and the default deny policy.
    for module in usr/lib/security/pam_*.so; do
        case ${module##*/} in
            pam_deny.so|pam_rootok.so|pam_permit.so|pam_systemd.so) ;;
            *) rm "$module" ;;
        esac
    done
    for name in gcc g++ cc ld make flex bison m4 bc bash perl openssl git ssh sshd \
        pkg-config rustc cargo rustdoc niri nu codex uv uvx systemd-run login; do
        test -x "usr/bin/$name" || { echo "Missing $name"; exit 1; }
    done
    for name in elf crypto ssl z stdc++ gcc_s; do
        test -f "usr/lib/lib$name.so" || { echo "Missing lib$name.so"; exit 1; }
    done
    sha256sum -c "$work/native/ABI.SHA256"
    # newc carries numeric ownership, even when the builder is unprivileged.
    FAKEROOTDONTTRYCHOWN=1 "$out/host/bin/fakeroot" -- bash "$src/archive.sh" "$images/files.txt" |
        zstd -T"$BR_JOBS" -10 -c > "$work/root.cpio.zst"
    zstd -dc "$work/root.cpio.zst" | python3 "$src/audit.py"
)
stub=inputs/systemd-262.2/lib/systemd/boot/efi/linuxx64.efi.stub
echo "1a453a222895736a7ec82c71c0f3043d2938d9d1d5f7ac937da222e74bb06b3b  $stub" | sha256sum -c -
initrd=()
cmdline='rw rootfstype=tmpfs systemd.gpt_auto=0 systemd.swap=0 net.ifnames=0'
if [[ $profile = zenbook ]]; then
    cmdline+=' fbcon=font:TER16x32 consoleblank=300'
    install -Dm644 inputs/GenuineIntel.bin kernel/x86/microcode/GenuineIntel.bin
    echo kernel/x86/microcode/GenuineIntel.bin | cpio -o -H newc --owner=0:0 > early.cpio
    initrd+=(--initrd=early.cpio)
fi
python3 "$out/build/systemd-262.2/src/ukify/ukify.py" build --stub="$stub" \
    --linux=linux/bzImage "${initrd[@]}" --initrd=root.cpio.zst --uname=6.18.7 \
    --cmdline="$cmdline" \
    --os-release="@$root/usr/lib/os-release" --output="$images/buildroot-m24.efi"
cp linux/kernel.config "$images/"
{
    echo "profile=$profile"
    git -C "$repo" rev-parse HEAD
    git -C "$repo" status --porcelain -- external/m24 external/m8 external/m10 external/m15 external/m22 external/m23
    sha256sum dl/{buildroot-2026.11.tar.xz,linux/linux-6.18.7.tar.xz,x86_64-linux-15.3.0.tar.zst,gcc-15.3.0-m21.tar.gz} \
        dl/m4/m4-1.4.21.tar.xz dl/bison/bison-3.8.2.tar.xz "$stub"
    sha256sum dl/extras/alsa-lib-1.2.16.1.tar.bz2
    if [[ $profile = zenbook ]]; then
        sha256sum inputs/GenuineIntel.bin
        cat "$ext/m23/firmware.sha256"
    fi
    rust/bin/rustc -V
    rust/bin/cargo -V
} > "$images/manifest.txt"
(cd "$images" && sha256sum buildroot-m24.efi *.config *.txt *.json apps.lock > SHA256SUMS)
