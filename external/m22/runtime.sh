#!/bin/bash
# Replace the toolchain-owned runtime and BusyBox with this Buildroot result.
set -euo pipefail
dest=m19/root/usr
if [[ $# = 0 ]]; then
usr=cross/target/usr
for lib in "$usr"/lib/*.so*; do
    name=$(basename "$lib")
    cmp "$lib" "$dest/lib/$name"
    cp -a --remove-destination "$lib" "$dest/lib/$name"
done
install -m755 "$usr/bin/busybox" "$dest/bin/busybox"
fi
staging=${1:-$PWD/cross/staging}
cd "$dest/lib"
for name in stdc++ atomic resolv; do
    ln -sfn "$(readlink "$staging/usr/lib/lib$name.so")" "lib$name.so"
    test -f "lib$name.so"
done
for name in asound va va-drm; do
    ln -sfn "lib$name.so.2" "lib$name.so"
    test -f "lib$name.so"
done
# Same four release checks as the user SDK's ABI.SHA256.
sha256sum -c - <<'EOF'
bf26f42d91848f63952d204374d69940be3ef930b66448b093e595f236e5ea30  libc.so.6
97959cdee036793d862ad6554051ee8148acde26b1e299a211eecea1f277c5c2  ld-linux-x86-64.so.2
570d76afccd4bf482f184565b4b15330fcd110556d1d42d7996efb245af21f3e  libstdc++.so.6
ea6953437169d21ff7411cf88542a7f33b98b41399f019e2e3b714e7f1c47994  libgcc_s.so.1
EOF
