#!/bin/bash
set -euo pipefail
test "$(id -u)" = 1000
[[ $1 = ux || $1 = qemu ]] && [[ $2 =~ ^[[:xdigit:]]{40}$ ]] || exit 2
test "$PWD" = /storage/brhello || test "$PWD" = /storage/brhello/os18
export PATH="$PWD/m3/rust/bin:$PWD/m51/host/bin:$PATH"
cd m18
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
    if ! sha256sum -c m18/kernel.sha256 --status 2>/dev/null; then
        bash m18/src/kernel.sh >m18/k.log 2>&1 || { tail -30 m18/k.log; exit 1; }
        sha256sum m18/src/kernel.sh m8/kernel.config m18/bzImage >m18/kernel.sha256
    fi
fi
rm -rf m18/root m18/data m18/dev
mkdir -p m18/root m18/data
zstdcat m18/input/root.tar.zst | tar -C m18/root --xattrs --acls --no-same-owner -xpf -
bash m18/src/dev.sh m18/dev
rsync -a m18/dev/ m18/root/
if ! sha256sum -c m18/apps.sha256 --status 2>/dev/null; then
    bash m18/src/apps-build.sh m18/apps
    sha256sum m18/src/apps-build.sh m18/src/apps.patch m18/apps/bin/* >m18/apps.sha256
fi
bash m18/src/apps.sh m18/root m18/data "$1"
bash m18/src/os.sh m18/root
rustc --edition 2024 -C linker=x86_64-linux-gcc -C strip=symbols -C opt-level=2 -Dwarnings -L native=m51/host/lib m18/src/image.rs -o m18/image
install -Dm755 m18/image m18/root/usr/libexec/m18
ln -s usr/libexec/m18 m18/root/init
bash m18/src/profile.sh "$1" "$2"
printf '%s %s\n' "$1" "$2" >m18/built
echo "Build: $SECONDS s"
