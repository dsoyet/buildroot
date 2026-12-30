#!/bin/bash
set -euo pipefail
test "$(id -u)" = 1000
[[ $1 = ux || $1 = qemu ]] && [[ $2 =~ ^[[:xdigit:]]{40}$ ]] || exit 2
case "$PWD" in /storage/brhello|/storage/brhello/os19|/storage/brhello/m20|/storage/brhello/m21|/storage/brhello/m22-os) ;; *) exit 2 ;; esac
export PATH="$PWD/m51/host/bin:$PATH"
cd m19
rm -f built
mkdir -p input
for f in root.tar.zst buildroot.efi audit.json kernel.config; do
    ln -sfn "../../ux17/images/$f" "input/$f"
done
(cd input && sha256sum -c - <<'EOF'
62149e2b418929f53b788861532a1d318281f594b827a74e1555c6a976c7dc54  root.tar.zst
cb65e7641e7fcf4f334e0c703b4ae08e934953e3e56cde62949179ba3b4b0f0e  buildroot.efi
0dee92f484ebe74c48d358eb969a54094340d32cbaa74012d9067870751171b7  audit.json
8907334c7d39bced104b1c35785460bab049c792d832378261cff46816cf467a  kernel.config
EOF
)
cd ..
if [[ $1 = qemu ]]; then
    echo '74a22a603d3f5b0751e5be52b8bfd674f8dbe5da9d85df83466cc45d4afa53fa  m18/bzImage' | sha256sum -c -
    ln -sfn ../m18/bzImage m19/bzImage
fi
rm -rf m19/root m19/dev
mkdir m19/root
zstdcat m19/input/root.tar.zst | tar -C m19/root --xattrs --acls --no-same-owner -xpf -
# M21 starts with the runtime tree alone. os.sh uses the cached host
# compiler privately to build the maintenance programs.
if ! test -d m19/src/m21; then
    bash m19/src/dev.sh m19/dev
    rsync -a m19/dev/ m19/root/
fi
if test -f m19/src/m22/cross.sh; then
    bash m19/src/m22/cross.sh
    export PATH="$PWD/cross/host/bin:$PATH"
    test "$(command -v x86_64-linux-gcc)" = "$PWD/cross/host/bin/x86_64-linux-gcc"
    exec > >(tee -a cross/build.log) 2>&1
    echo "Profile $1 revision $2"
    echo "Linker $(command -v x86_64-linux-gcc)"
    m3/rust/bin/rustc --version
    bash m19/src/m22/runtime.sh
fi
bash m19/src/profile.sh "$1" "$2"
bash m19/src/os.sh m19/root
if test -f m19/src/m22/cross.sh; then
    sed -i 's|^PATH=|PATH=/home/share/.local/share/buildroot/rust-shims:|' m19/root/etc/share.env
elif test -d m19/src/m20; then
    rm -rf m19/sdk
    if test -d m19/src/m21; then
        python3 -B m19/src/m21/sdk.py m19/root m19/sdk
    else
        python3 -B m19/src/m20/split.py m19/root m19/sdk
    fi
    (cd m19/root && sha256sum usr/lib/{libc.so.6,ld-linux-x86-64.so.2,libstdc++.so.6,libgcc_s.so.1}) >m19/sdk/ABI.SHA256
    mkdir -p m19/images
    sdk=m19/images/native-sdk.cpio.zst
    m19/image sdk-pack m19/sdk "$sdk"
    read -r digest _ < <(sha256sum "$sdk")
    bash m19/src/m20/session.sh m19/root "$digest"
fi
printf '%s %s\n' "$1" "$2" >m19/built
echo "Build: $SECONDS s"
