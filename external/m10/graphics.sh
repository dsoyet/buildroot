#!/bin/bash
# Run in the M8 builder. The SDK and desktop outputs are read-only inputs.
set -euo pipefail
test "$(id -u)" = 1000
out=${1:-$PWD/m51}
sdk=$out/host
mesa=$out/build/mesa3d-26.2.8
mkdir -p m10/graphics
cd m10/graphics

# Host-only LLVM and Clang for Mesa's OpenCL shader compiler. Hashes from
# the Debian trixie amd64 Packages index verified with the archive keyring.
if ! cmp -s ../src/graphics.sha256 tools/manifest; then
    mkdir -p pkgs
    while read -r hash path; do
        file=pkgs/${path##*/}
        if ! echo "$hash  $file" | sha256sum --status -c -; then
            curl -fsSL --retry 3 "https://mirrors.ustc.edu.cn/debian/$path" -o "$file"
            echo "$hash  $file" | sha256sum -c -
        fi
        dpkg-deb -x "$file" tools
    done < ../src/graphics.sha256
    cp ../src/graphics.sha256 tools/manifest
fi
tools=$PWD/tools/usr
lib=$tools/lib/x86_64-linux-gnu
export PATH=$sdk/bin:$PATH LD_LIBRARY_PATH=$lib:$sdk/lib
(
    export PATH=$tools/lib/llvm-19/bin:$PATH
    export PKG_CONFIG=$sdk/bin/pkgconf PKG_CONFIG_SYSROOT_DIR=/
    export PKG_CONFIG_SYSTEM_INCLUDE_PATH=/usr/include PKG_CONFIG_SYSTEM_LIBRARY_PATH=/usr/lib
    export CPATH=$sdk/include LIBRARY_PATH=$sdk/lib
    export PKG_CONFIG_PATH=$lib/pkgconfig:$sdk/lib/pkgconfig
    sed -i -e "s!^prefix=.*!prefix=$tools!" -e "s!^libdir=.*!libdir=$lib!" "$lib/pkgconfig/LLVMSPIRVLib.pc"
    meson setup clc "$mesa" --buildtype=plain -Dc_args=-O0 -Dcpp_args=-O0 \
        -Dgallium-drivers= -Dvulkan-drivers= -Dplatforms= -Dglx=disabled \
        -Dmesa-clc=enabled -Dinstall-mesa-clc=true -Dllvm=enabled -Dshared-llvm=enabled \
        -Dlibunwind=disabled -Dvalgrind=disabled -Dzstd=disabled
    ninja -C clc -j10 src/compiler/clc/mesa_clc src/compiler/spirv/vtn_bindgen2
)
export PATH="$PWD/clc/src/compiler/clc:$PWD/clc/src/compiler/spirv:$PATH"
meson setup native "$mesa" --cross-file "$mesa/buildroot-build/cross-compilation.conf" \
    --prefix=/usr --libdir=lib --buildtype=release \
    -Dbuild.pkg_config_path="$sdk/lib/pkgconfig" -Dbuild.cmake_prefix_path="$sdk/lib/cmake" \
    -Dmesa-clc=system -Dmicrosoft-clc=disabled -Dllvm=disabled -Dgallium-rusticl=false \
    -Dgallium-drivers=iris -Dvulkan-drivers=intel -Dintel-elk=false -Dintel-rt=disabled \
    -Ddisplay-info=enabled -Dopengl=true -Dgallium-va=disabled -Dvideo-codecs=all_free \
    -Dplatforms=wayland -Dgbm=enabled -Degl=enabled -Dgles2=enabled -Dglx=disabled \
    -Dvalgrind=disabled -Dlibunwind=disabled -Dlmsensors=disabled -Dzstd=disabled \
    -Dglvnd=disabled -Dgles1=disabled -Dgallium-extra-hud=false
ninja -C native -j"${BR_JOBS:-10}"
meson install -C native --no-rebuild --strip --destdir "$PWD/stage"

# Preserve the M8 symlinks to the versioned files.
for f in libgallium-26.2.8.so libgbm.so.1.0.0 gbm/dri_gbm.so libEGL.so.1.0.0 \
         libGLESv2.so.2.0.0 libvulkan_intel.so; do
    install -Dm755 "stage/usr/lib/$f" "root/usr/lib/$f"
done
install -Dm644 stage/usr/share/vulkan/icd.d/intel_icd..json root/usr/share/vulkan/icd.d/intel_icd.json
install -Dm644 -t root/usr/share/drirc.d stage/usr/share/drirc.d/00-{anv,iris}-defaults.conf
if [[ $# -gt 0 ]]; then exit 0; fi

# Keep M8 ALSA, Wayland DMA-BUF and SyncFD support. Remove the Venus
# swapchain path and grant the sandbox broker access to just the ANV ICD.
unset LD_LIBRARY_PATH
export PATH=$out/tools:$PATH
if ! test -d chromium; then
    mkdir -p chromium.tmp
    cp -a ../../desktop/chromium/. chromium.tmp/
    mv -T chromium.tmp chromium
fi
cd chromium
sha256sum -c - <<'EOF'
2a585ee0d898b23218933f253fcd25f1910466e1b53921ac36c695dfdf00db9e  DEPS
EOF
venus=../../../desktop/src/venus-canvas.patch
if patch -p1 -R -f --fuzz=0 --dry-run < "$venus" >/dev/null; then
    patch -p1 -R -f --fuzz=0 < "$venus"
fi
patch -p1 -f --fuzz=0 --dry-run < "$venus" >/dev/null
hook=content/common/gpu_pre_sandbox_hook_linux.cc
if grep -q libvulkan_virtio "$hook"; then
    sed -i -e 's/virtio_icd\.\.json/intel_icd.json/g' -e 's/libvulkan_virtio/libvulkan_intel/g' "$hook"
fi
grep -q '/usr/share/vulkan/icd.d/intel_icd.json' "$hook"
# Iris compares two descriptors in the same GPU process (Linux F_DUPFD_QUERY).
# The Chromium sysroot predates the macro. Keep all other fcntl checks intact.
policy=sandbox/policy/linux/bpf_gpu_policy_linux.cc
if ! grep -q 'kDupFdQuery' "$policy"; then
    sed -i '/return If(add_seals, Allow())/i\      constexpr unsigned int kDupFdQuery = 1027;  // F_DUPFD_QUERY' "$policy"
    sed -i 's/If(add_seals, Allow())/If(AnyOf(add_seals, cmd == kDupFdQuery), Allow())/' "$policy"
fi
grep -q 'cmd == kDupFdQuery' "$policy"
grep -q 'use_alsa = true' out/m51/args.gn
third_party/ninja/ninja -C out/m51 -j10 chrome
install -Dm755 out/m51/chrome ../root/usr/lib/chromium/chrome
