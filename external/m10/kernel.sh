#!/bin/bash
set -euo pipefail
test "$(id -u)" != 0
host=$PWD/m51/host
out=$PWD/m10
archive=dl/linux/linux-6.18.7.tar.xz
echo "b726a4d15cf9ae06219b56d87820776e34d89fbc137e55fb54a9b9c3015b8f1e  $archive" | sha256sum -c -
if ! test -f "$out/kernel/Makefile"; then
    mkdir -p "$out/kernel"
    tar -xf "$archive" --strip-components=1 -C "$out/kernel"
fi
cd "$out/kernel"
export ARCH=x86_64 CROSS_COMPILE="$host/bin/x86_64-linux-"
HOSTCC="gcc -isystem $host/include -L$host/lib -Wl,-rpath,$host/lib"
# 6.18.7 gates the shared MEI proxy on i915 even for the Xe consumer.
sed -i 's/depends on DRM_I915$/depends on DRM_I915 || DRM_XE/' drivers/misc/mei/gsc_proxy/Kconfig
scripts/kconfig/merge_config.sh -m ../../m8/kernel.config ../src/kernel.fragment
make HOSTCC="$HOSTCC" olddefconfig
while IFS= read -r setting; do
    case $setting in
        CONFIG_*=n) if grep "^${setting%=n}=[ym]" .config; then exit 1; fi ;;
        CONFIG_*=*) grep -qxF "$setting" .config || { echo "Missing $setting" >&2; exit 1; } ;;
    esac
done < ../src/kernel.fragment
cp .config ../kernel.config
make HOSTCC="$HOSTCC" -j16 WERROR=0 KCFLAGS=-Wno-attribute-alias bzImage modules
cp arch/x86/boot/bzImage ../bzImage

# The generic SoundWire machine selects many unrelated codecs. Stage only
# the observed devices and their transitive module dependencies.
stage="$out/kernel-stage"
root=$(mktemp -d "$out/kernel-modules.XXXXXX")
trap 'rm -rf "$root"' EXIT
chmod 755 "$root"
release=$(cat include/config/kernel.release)
dir="lib/modules/$release"
make HOSTCC="$HOSTCC" DEPMOD="$host/sbin/depmod" INSTALL_MOD_PATH="$stage" INSTALL_MOD_STRIP=1 modules_install
modules=(
    xe mei_gsc_proxy iwlwifi iwlmld
    snd-sof-pci-intel-lnl snd-sof-intel-hda-sdw-bpt snd-soc-sof-sdw
    snd-soc-hdac-hda snd-hda-codec-intelhdmi snd-soc-dmic
    soundwire-intel soundwire-generic-allocation
    cs42l43-sdw pinctrl-cs42l43 spi-cs42l43 snd-soc-cs42l43 snd-soc-cs35l56-sdw
)
cd "$stage"
mkdir -p "$root/$dir" "$root/lib/modules-load.d"
cp "$dir"/modules.builtin{,.modinfo} "$root/$dir/"
for module in "${modules[@]}"; do
    "$host/sbin/modprobe" -d "$stage" -S "$release" --show-depends "$module"
done | awk '$1=="insmod"{print $2}' | sort -u > "$out/kernel.paths"
while read -r path; do
    cp --parents "${path#"$stage"/}" "$root/"
done < "$out/kernel.paths"
grep -Fxf <(sed "s|^$stage/$dir/||" "$out/kernel.paths") "$dir/modules.order" > "$root/$dir/modules.order"
"$host/sbin/depmod" -b "$root" "$release"
printf '%s\n' mei_gsc_proxy xe iwlwifi iwlmld snd-sof-pci-intel-lnl > "$root/lib/modules-load.d/lunar-lake.conf"
for alias in pci:v00008086d000064A0sv00001043sd00001E13bc03sc00i00 \
             pci:v00008086d0000A840sv00008086sd000000E4bc02sc80i00 \
             pci:v00008086d0000A828sv00001043sd00001E13bc04sc01i00 \
             sdw:m01FAp4243v03c01 sdw:m01FAp3556v03c01 platform:cs42l43-codec platform:sof_sdw; do
    "$host/sbin/modprobe" -d "$root" -S "$release" --resolve-alias "$alias"
done
mkdir -p "$out/kernel-root/usr"
rsync -a --delete "$root/" "$out/kernel-root/usr/"
