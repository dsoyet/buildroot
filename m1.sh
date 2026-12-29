#!/bin/bash
set -eu
cd /storage/brhello
test "$(id -u)" != 0
src=$PWD/buildroot-2026.11
out=$PWD/${1:-m1}
mkdir -p "$out"
if [ ! -x m0-sdk/relocate-sdk.sh ]; then
    make -C output sdk BR2_SDK_PREFIX=m0-sdk
    tar xf output/images/m0-sdk.tar.gz
    m0-sdk/relocate-sdk.sh
fi
chmod +x external/login.sh
if [ ! -f bb.config ]; then
    tmp=$(mktemp -d "$out/bb.XXXXXX")
    (cd dl/busybox && awk '$3=="busybox-1.38.0.tar.bz2" {print $2, $3}' "$src/package/busybox/busybox.hash" | sha256sum -c -)
    tar xf dl/busybox/busybox-1.38.0.tar.bz2 -C "$tmp" --strip-components=1
    make -C "$tmp" allnoconfig
    cp "$tmp/.config" bb.config
    rm -rf "$tmp"
fi
grep -Ev 'BR2_(PACKAGE_HOST_|ROOTFS_POST_|SYSTEM_DHCP)' "$src/configs/qemu_x86_64_defconfig" > "$out/defconfig"
cat external/hello.config external/m1.config >> "$out/defconfig"
if [[ "$out" == "$PWD/m2" || "$out" == "$PWD/m22" || $1 == m4 || $1 == m51 ]]; then
    chmod +x external/gpu.sh
    sed -i -e 's,/m0-sdk,/m2-sdk,' -e '/^BR2_\(TARGET_ROOTFS_EXT2_SIZE\|LINUX_KERNEL_CONFIG_FRAGMENT_FILES\|ROOTFS_POST_BUILD_SCRIPT\)=/d' "$out/defconfig"
    cat external/m2.config >> "$out/defconfig"
    if [[ $out == "$PWD/m22" || $1 == m4 || $1 == m51 ]]; then
        sed -i '/^BR2_ROOTFS_POST_BUILD_SCRIPT=/s|"$| $(BR2_EXTERNAL_BRHELLO_PATH)/session/install.sh"|' "$out/defconfig"
        chmod +x external/session/install.sh
        cat external/m22.config >> "$out/defconfig"
    fi
fi
if [[ $1 == m4 || $1 == m51 ]]; then
    sed -i 's/EXT2_SIZE="192M"/EXT2_SIZE="896M"/' "$out/defconfig"
    chmod +x external/m4/install.sh
    sed -i '/^BR2_ROOTFS_POST_BUILD_SCRIPT=/s|"$| $(BR2_EXTERNAL_BRHELLO_PATH)/m4/install.sh"|
        /^BR2_PACKAGE_BUSYBOX_CONFIG_FRAGMENT_FILES=/s|"$| /storage/brhello/external/m4/tools.seed"|' "$out/defconfig"
    cat external/m4.config >> "$out/defconfig"
fi
if [[ $1 == m51 ]]; then
    chmod +x external/m51/install.sh
    sed -i 's/EXT2_SIZE="896M"/EXT2_SIZE="2048M"/
        /^BR2_ROOTFS_POST_BUILD_SCRIPT=/s|"$| $(BR2_EXTERNAL_BRHELLO_PATH)/m51/install.sh"|
        /^BR2_STRIP_EXCLUDE_FILES=/s|"$| chrome chrome_crashpad_handler libEGL.so libGLESv2.so"|' "$out/defconfig"
    printf '%s\n' BR2_PACKAGE_LIBNSS=y BR2_PACKAGE_PCIUTILS=y BR2_PACKAGE_DEJAVU=y \
        '# BR2_PACKAGE_DEJAVU_SANS_CONDENSED is not set' \
        '# BR2_PACKAGE_DEJAVU_SERIF_CONDENSED is not set' >> "$out/defconfig"
fi
make -C "$src" O="$out" BR2_EXTERNAL="$PWD/external" BR2_DEFCONFIG="$out/defconfig" defconfig
for key in TOOLCHAIN_EXTERNAL_CUSTOM INIT_SYSTEMD PACKAGE_NU_MIN PACKAGE_SYSTEMD_NETWORKD PACKAGE_SYSTEMD_RESOLVED PACKAGE_HELLO CCACHE; do
    grep -Fx "BR2_${key}=y" "$out/.config"
done
if [[ "$out" == "$PWD/m2" || "$out" == "$PWD/m22" || $1 == m4 || $1 == m51 ]]; then
    if [[ $out == "$PWD/m22" || $1 == m4 || $1 == m51 ]]; then
        while read -r setting; do
            grep -Fx "$setting" "$out/.config"
        done < external/m22.config
    fi
    for key in MESA3D_GALLIUM_DRIVER_VIRGL MESA3D_VULKAN_DRIVER_VIRTIO KMSCUBE VULKAN_TOOLS; do
        grep -Fx "BR2_PACKAGE_${key}=y" "$out/.config"
    done
    if [ -f "$out/build/linux-6.18.7/.config" ] && grep -Eq '^CONFIG_DRM_(QXL|BOCHS)=[ym]' "$out/build/linux-6.18.7/.config"; then
        make -C "$out" linux-dirclean
    fi
    if [ ! -f m2-sdk/.cxx-ready ]; then
        make -C "$out" source
        time bash sdk.sh >m2-sdk.log 2>&1
    fi
fi
if [ -d "$out/build/hello-1" ]; then
    make -C "$out" hello-dirclean
fi
make -C "$out" all
make -s -C "$out" show-info > "$out/images/packages.json"
if [[ "$out" == "$PWD/m2" || "$out" == "$PWD/m22" || $1 == m4 || $1 == m51 ]]; then bash external/probe/build.sh "$out"; fi
