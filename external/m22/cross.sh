#!/bin/bash
# Run under the existing profile lock. Buildroot output is private to the job.
set -euo pipefail
test "$(id -u)" = 1000
export PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin LC_ALL=C.UTF-8
base=/storage/brhello
src=$PWD/m19/src/m22
out=$PWD/cross
mkdir -p "$out"
exec > >(tee -a "$out/build.log") 2>&1
read -r hash sdk < <(python3 - "$src/cross.toml" <<'PY'
import sys, tomllib
with open(sys.argv[1], "rb") as f:
    cross = tomllib.load(f)["cross"]
print(cross["sha256"], cross["source"].removeprefix("file://"))
PY
)
echo "$hash  $sdk" | sha256sum -c -
echo "External SDK: $hash"
echo "68492ccb7f6be14d689ea6a484ca0faec00696c89320d314d8205e2070f42c1b  $base/bb.config" | sha256sum -c -
tmp=$(mktemp -d "$out/.sdk.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
"$base/m51/host/bin/zstd" -dc "$sdk" | tar -C "$tmp" --strip-components=1 -xf -
if test -d "$out/sdk"; then
    diff -qr --no-dereference "$tmp" "$out/sdk"
else
    mv "$tmp" "$out/sdk"
fi
make -s -C "$base/buildroot-2026.11" O="$out" BR2_DEFCONFIG="$src/cross_defconfig" defconfig
grep -Fx BR2_TOOLCHAIN_EXTERNAL=y "$out/.config"
grep -Fx BR2_TOOLCHAIN_EXTERNAL_CUSTOM=y "$out/.config"
grep -Fx BR2_TOOLCHAIN_EXTERNAL_CXX=y "$out/.config"
grep -Fx 'BR2_TOOLCHAIN_EXTERNAL_PATH="$(BASE_DIR)/sdk"' "$out/.config"
make -C "$out" all
grep -Fx CONFIG_PAM=y "$out/build/busybox-1.38.0/.config"
"$out/host/bin/x86_64-linux-gcc" -print-sysroot
"$out/host/bin/x86_64-linux-g++" -dumpfullversion
echo "Buildroot external build: $SECONDS s"
