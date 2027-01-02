#!/bin/bash
# Run as the builder in /storage/brhello. The M17 base supplies Git and runtime libraries.
set -euo pipefail
test "$(id -u)" = 1000
out=${1:?missing development overlay directory}/usr
sdk=m2-sdk
host=m51/host
target=x86_64-buildroot-linux-gnu
sys=$host/$target/sysroot/usr
gcc=gcc/$target/$("$sdk/bin/x86_64-linux-gcc.br_real" -dumpfullversion)
rustlib=lib/rustlib/x86_64-unknown-linux-gnu

mkdir -p "$out"/{bin,lib/pkgconfig,libexec,include,share/pkgconfig} \
    "$out/$rustlib/bin/gcc-ld" "$out"/{lib,libexec}/"$gcc" "$out/$target/include" "$out/$target/bin"

# rustc locates its backend and std relative to its executable. Only the native
# backend and Linux linker are required; omit other targets and host utilities.
cp -a m3/rust/bin/{cargo,rustc,rustdoc} "$out/bin/"
cp -a m3/rust/lib/{librustc_driver-*.so,libLLVM.so.*} "$out/lib/"
cp -a m3/rust/"$rustlib"/lib "$out/$rustlib/"
cp -a m3/rust/"$rustlib"/bin/rust-lld "$out/$rustlib/bin/"
cp -a m3/rust/"$rustlib"/bin/gcc-ld/ld.lld "$out/$rustlib/bin/gcc-ld/"

# Replace Buildroot's host wrapper and SDK sysroot, retaining GCC's relative
# libexec, C++ headers and plugin paths. Native ld must also search the target.
for tool in gcc g++ cpp; do
    install "$sdk/bin/x86_64-linux-$tool.br_real" "$out/bin/$target-$tool"
    printf '#!/bin/sh\nexec /usr/bin/%s --sysroot=/ "$@"\n' "$target-$tool" > "$out/bin/$tool"
    chmod 755 "$out/bin/$tool"
done
ln -sfn ../../bin/ld "$out/$target/bin/ld"
ln -sfn gcc "$out/bin/cc"
ln -sfn g++ "$out/bin/c++"
for tool in ar as ld nm objcopy objdump ranlib readelf size strings strip; do
    install "$sdk/bin/x86_64-linux-$tool" "$out/bin/$tool"
done
cp -a "$sdk/lib/$gcc"/{include,include-fixed,crt*.o,libgcc*.a} "$out/lib/$gcc/"
cp -a "$sdk/libexec/$gcc"/{cc1,cc1plus,collect2,liblto_plugin.so,lto-wrapper,lto1} "$out/libexec/$gcc/"
cp -a "$sdk/$target/include/c++" "$out/$target/include/"
for lib in libmpc.so.3 libmpfr.so.6 libgmp.so.10; do
    install -m644 "$sdk/lib/$lib" "$out/lib/$lib"
done

# Preserve glibc nss.h, excluding the unrelated Mozilla NSS, NSPR and libpci.
rsync -a --exclude=/nss/ --exclude=/nspr/ --exclude=/pci/ "$sys/include/" "$out/include/"
cp -a "$sys/lib"/{crt*.o,Scrt1.o,libc_nonshared.a,lib{dl,pthread,rt,util}.a,lib{c,m,gcc_s,stdc++,atomic,resolv}.so,dbus-1.0} "$out/lib/"
rsync -a --exclude=nss.pc --exclude=nspr.pc --exclude=libpci.pc --exclude=wayland-scanner.pc \
    "$sys/lib/pkgconfig/" "$out/lib/pkgconfig/"
sed -Ei 's@-L/storage/[^ ]+/sysroot/usr/lib(64)?@-L/usr/lib@g' "$out/lib/pkgconfig"/{libcurl,libxml-2.0}.pc
cp -a "$sys/share"/{wayland,wayland-protocols} "$out/share/"
cp -a "$sys/share/pkgconfig/wayland-protocols.pc" "$out/share/pkgconfig/"
cp -a m8/sdk/usr/include/. "$out/include/"
cp -a m8/sdk/usr/lib/pkgconfig/alsa.pc "$out/lib/pkgconfig/"
ln -sfn libasound.so.2 "$out/lib/libasound.so"

# pkgconf from the SDK defaults to the build host's absolute prefix.
install "$host/bin/pkgconf" "$out/libexec/pkgconf"
install -m644 "$host/lib/libpkgconf.so.5" "$out/lib/"
cat > "$out/bin/pkgconf" <<'EOF'
#!/bin/sh
export PKG_CONFIG_LIBDIR="${PKG_CONFIG_LIBDIR-/usr/lib/pkgconfig:/usr/share/pkgconfig}"
exec /usr/libexec/pkgconf "$@"
EOF
chmod 755 "$out/bin/pkgconf"
ln -sfn pkgconf "$out/bin/pkg-config"
