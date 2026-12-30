#!/bin/bash
# Only run inside a freshly allocated work directory, outside the SDK chroot.
set -euo pipefail
test "$(id -u)" = 1000
[[ $PWD =~ /m19/vm-[[:alnum:]]{6}$ ]]
stage=${1:-M19}
base=../..
if [[ $stage = M22 ]]; then
    [[ $PWD = */m22-vm/m19/vm-* ]]
    base=../../..
elif [[ $stage = M20 || $stage = M21 ]]; then
    [[ $PWD = */${stage,,}/m19/vm-* ]]
    base=../../..
fi
umask 077
for file in data.raw esp.raw cache.raw; do
    [[ ! -e $file && ! -L $file ]]
done
truncate -s 40G data.raw
mkfs.ext4 -q -L M19DATA -U 9873f967-b132-4fb4-86ec-61340155da86 -E root_owner=0:0 data.raw
truncate -s 2049M esp.raw
echo '2048,4194304,ef,*' | sfdisk -q esp.raw
mkfs.fat -F 32 -n M19ESP --offset=2048 esp.raw 2097152
mmd -i esp.raw@@1048576 ::EFI ::EFI/Linux
(
    flock -sn 9
    if [[ $stage = M22 ]]; then
        echo '25a2c147977e368535e4c1490c8c75f9f6b4e97a3e0a212a943d39dc226056b5  buildroot.efi' | sha256sum -c -
        mcopy -i esp.raw@@1048576 buildroot.efi ::EFI/Linux/buildroot.efi
    else
        grep -q '^qemu ' ../built
        (cd ../images && sha256sum -c --status SHA256SUMS)
        mcopy -i esp.raw@@1048576 ../images/buildroot.efi ::EFI/Linux/buildroot.efi
        if [[ $stage != M19 ]]; then
            cp ../images/native-sdk.cpio.zst inputs/
        fi
    fi
) 9<..

# Only public crates.io downloads and the pinned Git databases. Recreate bare
# configs locally so no hooks, credential helpers or host-specific remotes travel.
mkdir -p inputs/cargo/{git/db,registry/{index,cache}}
for cache in "$base"/{m19-a/mise/ready,m19-b/deno/cargo,m19-c/uv/cargo,m19-d/cargo,m19-a/cargo,m19-b/ready,m19-c/cargo}; do
    for kind in cache index; do
        dir=$cache/registry/$kind/index.crates.io-1949cf8c6b5b557f
        if [[ -d $dir ]]; then cp -a --update=none "$dir" inputs/cargo/registry/"$kind"/; fi
    done
    if [[ $stage = M19 && -d $cache/.rusty_v8 ]]; then
        mkdir -p inputs/cargo/.rusty_v8
        for archive in "$cache"/.rusty_v8/{https___github_com_denoland_rusty_v8_releases_download_v147_4_0_librusty_v8_release_x86_64_unknown_linux_gnu_a_gz,v158_0_0_librusty_v8_release_x86_64_unknown_linux_gnu_a_gz,v158_0_0_src_binding_release_x86_64_unknown_linux_gnu_rs}; do
            if [[ -f $archive ]]; then cp -a "$archive" inputs/cargo/.rusty_v8/; fi
        done
    fi
    for db in "$cache"/git/db/*; do
        name=$(basename "$db")
        if [[ $stage != M19 && $name != mise-8c26082da0e91cb7 ]]; then continue; fi
        case $name in
            files-9a5ccf23e612b086|panel-d4772db2961534a7|\
            mise-8c26082da0e91cb7|uv-dba0f4e6c0d8b329|deno-ea833684ab0f1537|\
            niri-3251196ab7087178|nushell-8577bb8d29526e00|smithay-7589cbd7bb6fc731|\
            wgpu-hal-5be37e8107912c15|codex-58560a1c44a2c5d5|crossterm-8af208d8974c82d2|\
            ratatui-caae81b9af813392|nucleo-425d994cd74b3654|rules_rust-7226a686fb7656c8|\
            rust-sdks-74a8aa8f037419fd|protocol-182e842ecb97ea51|libyuv-d82fc4caa7c5a27c|\
            tokio-tungstenite-ea4445d9acecae62|tungstenite-rs-006aed970da0a0a9) ;;
            *) continue ;;
        esac
        dest=inputs/cargo/git/db/$name
        [[ ! -d $dest ]] || continue
        mkdir -p "$dest"
        printf '[core]\n\tbare = true\n' >"$dest/config"
        for entry in HEAD refs objects shallow packed-refs; do
            if [[ -e $db/$entry ]]; then cp -a "$db/$entry" "$dest/"; fi
        done
    done
done
if [[ $stage = M20 ]]; then
    llvm=$base/m51/chromium-159.0.8154.112/third_party/llvm-build/Release+Asserts
    echo "ce651efa75057a5563ef0ef94e7c0926177cebae1509bde47f115c64910be8f0  $llvm/bin/clang" | sha256sum -c -
    mkdir -p inputs/clang/{bin,lib/clang/24}
    cp "$llvm/bin/clang" inputs/clang/bin/
    cp -a "$llvm/lib/clang/24/include" inputs/clang/lib/clang/24/
fi
test -z "$(find inputs/cargo \( -type l -o -name alternates \) -print -quit)"
chmod 755 inputs
truncate -s 4G cache.raw
mkfs.ext4 -q -L CACHE -d inputs cache.raw

mkfifo serial
exec 8<>serial
boot() {
    local phase=$1 log=$1.log
    cp template.fd vars.fd
    timeout -k 10s 3h qemu-system-x86_64 -machine q35,accel=kvm -cpu host -smp 24 -m 48G \
        -no-reboot -monitor none -display none -serial stdio -nic user,model=virtio-net-pci,ipv6=off \
        -drive if=pflash,format=raw,readonly=on,file=code.fd \
        -drive if=pflash,format=raw,file=vars.fd \
        -drive file=esp.raw,format=raw,if=none,id=esp \
        -device virtio-blk-pci,drive=esp,serial=m19-esp \
        -drive file=data.raw,format=raw,if=virtio \
        -drive file=cache.raw,format=raw,if=virtio,readonly=on <&8 >"$log" 2>&1 &
    pid=$!
    trap 'kill "$pid" 2>/dev/null || true' EXIT
    for attempt in {1..120}; do
        if grep -aq '^# ' "$log"; then break; fi
        kill -0 "$pid"
        sleep 1
    done
    grep -aq '^BusyBox v' "$log"
    grep -aq '^# ' "$log"
    printf "sh -ec 'mkdir /run/cache; mount -o ro,nosuid,nodev,noexec /dev/vdc /run/cache; sh /run/cache/test.sh %s'; sync; poweroff\n" "$phase" >&8
    tail --pid="$pid" -n+1 -f "$log" | grep -a --line-buffered -E 'Installed package|^M(19|20|21|22)-|^T09 |^error:|^   Finished' || :
    wait "$pid"
    trap - EXIT
    if ! grep -aq "^$stage-$phase-PASS" "$log"; then
        sed -n '/^# /,/^# /p' "$log" | tail -45 >&2
        exit 1
    fi
    sed -n '/^M19-CARGO-LIST/,/^M19-CARGO-END/p' "$log"
    echo "$phase finished at $SECONDS s"
}
boot install
if [[ $stage = M22 ]]; then exit 0; fi
if [[ $stage != M19 ]]; then
    mcopy -i esp.raw@@1048576 ::EFI/Linux/buildroot.efi saved.efi
else
    boot reboot
fi
