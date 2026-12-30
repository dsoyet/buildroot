#!/bin/bash
# One-time export from the accepted M2 C/C++ SDK on 7945HX.
set -euo pipefail
export LC_ALL=C
test "$(id -u)" = 1000
cd /storage/brhello/m22-cross
tmp=$(mktemp -d .pack.XXXXXX)
trap 'rm -rf "$tmp"' EXIT
t=x86_64-buildroot-linux-gnu
sdk=x86_64-linux-15.3.0
mkdir "$tmp/$sdk"
(
    cd ../m2-sdk
    # Keep the GCC installation, binutils and the libc/headers sysroot only.
    tar --exclude='*.la' --exclude='*-gdb.py' --exclude=install-tools --exclude=plugin \
        --exclude='*-lto-dump' -cf - bin/x86_64-*-* lib{,exec}/gcc \
        lib/lib{gmp,mpc,mpfr,z}.so.* "$t"/{bin,include,lib64} \
        "$t"/sysroot/{lib,lib64,usr/include,usr/lib,usr/lib64}
) | tar -C "$tmp/$sdk" -xf -
(
    cd "$tmp/$sdk"
    # Buildroot creates a new wrapper with its own staging paths. Expose
    # the real drivers directly and do not retain the old ccache wrapper.
    for f in bin/"$t"-*.br_real; do
        name=${f#bin/"$t"-}
        name=${name%.br_real}
        mv -f "$f" "bin/$t-$name"
        ln -sfn "$t-$name" "bin/x86_64-linux-$name"
        rm "bin/x86_64-linux-$name.br_real"
    done
    patchelf=/storage/brhello/m2-sdk/bin/patchelf
    "$patchelf" --set-rpath '$ORIGIN/../lib' "bin/$t-g++"
    "$patchelf" --set-rpath '$ORIGIN/../../../../lib' "libexec/gcc/$t/15.3.0/cc1plus"
    # GCC resolves lib/../lib64 for its C++ support files. M2 updated
    # libgcc_s there; the original M0 sysroot still carries an older copy.
    mkdir "$t/lib"
    ln -f "$t/lib64/libgcc_s.so.1" "$t/sysroot/lib/libgcc_s.so.1"
    test -z "$(find . -xtype l -print -quit)"
)
tar -C "$tmp" --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -cf - "$sdk" |
    ../m51/host/bin/zstd -q -T1 -3 >"$tmp/$sdk.tar.zst"
if test -e "$sdk.tar.zst"; then
    cmp "$sdk.tar.zst" "$tmp/$sdk.tar.zst"
else
    mv "$tmp/$sdk.tar.zst" .
fi
sha256sum "$sdk.tar.zst"
