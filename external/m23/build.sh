#!/bin/bash
# Run from a fresh Linux workspace containing a GitHub checkout named repo.
set -euo pipefail
test "$(id -u)" != 0
export LC_ALL=C.UTF-8
base=$PWD
ext=$base/repo/external
out=$base/out
src=$base/buildroot-2026.11
test -f "$ext/m23/build_defconfig"
mkdir -p dl/linux "$out/images"
exec 9<"$out"
flock -n 9
exec > >(tee -a "$out/build.log") 2>&1
date -u
git -C repo rev-parse HEAD
git -C repo diff --exit-code HEAD -- external

fetch() {
    local url=$1 path=$2 hash=$3
    if ! test -f "$path"; then
        curl -fLsS --retry 4 --connect-timeout 15 --speed-limit 1024 --speed-time 30 \
            --proto '=https' --proto-redir '=https' "$url" -o "$path.partial"
        echo "$hash  $path.partial" | sha256sum -c -
        mv "$path.partial" "$path"
    fi
    echo "$hash  $path" | sha256sum -c -
}

tag=${1:-m23}
[[ $tag = m23 || $tag =~ ^m23-rc[1-9][0-9]*$ ]] || exit 2
sdk=x86_64-linux-15.3.0.tar.zst
hash=$(python3 -c 'import tomllib; print(tomllib.load(open("repo/external/m22/cross.toml","rb"))["cross"]["sha256"])')
fetch "https://github.com/dsoyet/buildroot/releases/download/$tag/$sdk" "dl/$sdk" "$hash"
if ! test -d "$out/sdk"; then
    unpack=$(mktemp -d "$out/.sdk.XXXXXX")
    tar --zstd -xf "dl/$sdk" --strip-components=1 -C "$unpack"
    mv -T "$unpack" "$out/sdk"
fi
test "$("$out/sdk/bin/x86_64-linux-g++" -dumpfullversion)" = 15.3.0
echo "External SDK $hash ready after $SECONDS s"

fetch https://buildroot.org/downloads/buildroot-2026.11.tar.xz dl/buildroot-2026.11.tar.xz \
    55ca95e9c864403ebd87e346110a68d8c079644e9922cd886872674e4797d616
if ! test -d "$src"; then tar xf dl/buildroot-2026.11.tar.xz; fi
fetch https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.18.7.tar.xz dl/linux/linux-6.18.7.tar.xz \
    b726a4d15cf9ae06219b56d87820776e34d89fbc137e55fb54a9b9c3015b8f1e
make -s -C "$src" O="$out" BR2_EXTERNAL="$ext" BR2_DEFCONFIG="$ext/m23/build_defconfig" defconfig
grep -Fx BR2_TOOLCHAIN_EXTERNAL=y "$out/.config"
grep -Fx BR2_TOOLCHAIN_EXTERNAL_CUSTOM=y "$out/.config"
grep -Fx 'BR2_TOOLCHAIN_EXTERNAL_PATH="$(BASE_DIR)/sdk"' "$out/.config"
make -s -C "$out" show-info > "$out/images/packages.json"
python3 - "$out/images/packages.json" <<'PY'
import json, sys
for name in json.load(open(sys.argv[1])):
    if name.removeprefix("host-").split("-")[0] in ("gcc","binutils","glibc","llvm","rust","rustc"):
        raise SystemExit(f"Unexpected toolchain build: {name}")
PY
if ! test -f "$out/bb.config"; then
    make -C "$out" busybox-source
    tmp=$(mktemp -d "$out/.bb.XXXXXX")
    tar xf dl/busybox/busybox-1.38.0.tar.bz2 --strip-components=1 -C "$tmp"
    KCONFIG_NOTIMESTAMP=1 make -s -C "$tmp" allnoconfig
    cp "$tmp/.config" "$out/bb.config"
    rm -rf "$tmp"
fi
echo "bc1bc49094cea9be53fce78cd5eaec41dee088001a2d0d008ed7d52b62f6724a  $out/bb.config" | sha256sum -c -
make -C "$out" all
cp "$out/.config" "$out/images/build.config"
cp "$out/build/busybox-1.38.0/.config" "$out/images/busybox.config"
for opt in PAM UNZIP FEATURE_UNZIP_CDF SHA256SUM FEATURE_MD5_SHA1_SUM_CHECK; do
    grep -Fx "CONFIG_$opt=y" "$out/images/busybox.config"
done
echo "Buildroot complete after $SECONDS s"
