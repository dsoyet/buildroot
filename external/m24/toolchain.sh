# Buildroot provides flex as a target library by default (see external.mk).
# Its m4 and bison recipes only expose host packages. Use their verified sources.
make -C "$out" host-m4-source host-bison-source
(
    export PATH="$out/host/bin:$PATH"
    for pkg in m4-1.4.21 bison-3.8.2; do
        tar xf "dl/${pkg%-*}/$pkg.tar.xz"
        (
            cd "$pkg"
            M4=/usr/bin/m4 ac_cv_libtextstyle=no ./configure --build="$(gcc -dumpmachine)" --host=x86_64-linux \
                --prefix=/usr --disable-nls --disable-rpath
            # Bison examples are not parallel-safe.
            make -j1
            make DESTDIR="$work/parser" install
        )
    done
)
usr=$work/overlay/usr
install -m755 parser/usr/bin/{m4,bison} "$usr/bin/"
mkdir -p "$usr/share"
cp -a parser/usr/share/bison "$usr/share/"

# Cross-build pinned applications with the Buildroot sysroot. Keep host build
# scripts on the host compiler and do not install Cargo's tracking files.
target=x86_64-unknown-linux-gnu
(
    export PATH="$work/rust/bin:$PATH"
    export CARGO_TARGET_DIR=$work/target CARGO_BUILD_TARGET=$target
    export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=$out/host/bin/x86_64-linux-gcc
    export CC_x86_64_unknown_linux_gnu=$out/host/bin/x86_64-linux-gcc
    export CXX_x86_64_unknown_linux_gnu=$out/host/bin/x86_64-linux-g++
    export AR_x86_64_unknown_linux_gnu=$out/host/bin/x86_64-linux-ar
    export PKG_CONFIG_x86_64_unknown_linux_gnu=$out/host/bin/pkg-config
    export PKG_CONFIG_SYSROOT_DIR_x86_64_unknown_linux_gnu=$out/staging
    export CARGO_PROFILE_RELEASE_OPT_LEVEL=1 CARGO_PROFILE_RELEASE_DEBUG=0
    export CARGO_PROFILE_RELEASE_CODEGEN_UNITS=64 CARGO_PROFILE_RELEASE_LTO=false
    export CARGO_PROFILE_RELEASE_STRIP=symbols CARGO_NET_RETRY=5 CARGO_NET_GIT_FETCH_WITH_CLI=true
    export CARGO_BUILD_JOBS=$BR_JOBS
    while read -r project rev options; do
        read -ra args <<< "$options"
        cargo install --locked --root "$work/apps" --target "$target" \
            --git "https://github.com/dsoyet/$project" --rev "$rev" "${args[@]}"
    done < "$src/apps.lock"
)
install -m755 apps/bin/{niri,nu,codex,uv,uvx} "$usr/bin/"
cp "$src/apps.lock" "$images/"

# Official native Rust distribution, including rustc's default lld backend.
rustlib=lib/rustlib/$target
mkdir -p "$usr/$rustlib/bin/gcc-ld"
cp -a rust/bin/{cargo,rustc,rustdoc} "$usr/bin/"
cp -a rust/lib/{librustc_driver-*.so,libLLVM.so.*} "$usr/lib/"
cp -a "rust/$rustlib/lib" "$usr/$rustlib/"
cp -a "rust/$rustlib/bin/rust-lld" "$usr/$rustlib/bin/"
cp -a "rust/$rustlib/bin/gcc-ld/ld.lld" "$usr/$rustlib/bin/gcc-ld/"

# Merge the native SDK's relocatable /usr into the target. Its sysroot already
# points back to /usr/{include,lib}. runtime.links denotes the system's own
# libraries: never materialize those absolute links on top of their destinations.
rsync -a --exclude='/lib/libav*.a' --exclude='/lib/libswresample.a' \
    --exclude='/include/libav*/' --exclude='/include/libswresample/' \
    --exclude='/include/va/' --exclude='/lib/pkgconfig/libva*.pc' \
    native/usr/ "$usr/"
stage=$out/staging/usr
cp -a "$stage/include"/{elfutils,libelf.h,gelf.h,openssl,zlib.h,zconf.h} "$usr/include/"
cp -a "$stage/lib/pkgconfig"/{libelf,openssl,libcrypto,libssl,zlib}.pc "$usr/lib/pkgconfig/"
cp -a "$stage/lib/libelf.so" "$usr/lib/"
if [[ $profile = zenbook ]]; then
    cp -a "$stage/include"/{libavcodec,libavformat,libavutil,libswresample,va} "$usr/include/"
    cp -a "$stage/lib"/lib{avcodec,avformat,avutil,swresample}.a "$usr/lib/"
    cp -a "$stage/lib"/libva{,-drm}.so "$usr/lib/"
    cp -a "$stage/lib/pkgconfig"/lib{avcodec,avformat,avutil,swresample,va,va-drm}.pc "$usr/lib/pkgconfig/"
    # FFmpeg records cross-pkg-config's VA search path in its static Libs.
    sed -i -E 's@ -L/[^ ]*/sysroot/usr/lib( |$)@\1@g' "$usr/lib/pkgconfig"/lib{avcodec,avformat,avutil,swresample}.pc
fi
for lib in stdc++ atomic resolv; do
    ln -sfn "$(readlink "$stage/lib/lib$lib.so")" "$usr/lib/lib$lib.so"
done
ln -sfn libasound.so.2 "$usr/lib/libasound.so"
