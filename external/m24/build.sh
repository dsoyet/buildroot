#!/bin/bash
# Non-root Linux build. Only download caches survive between clean builds.
set -euo pipefail
umask 022
export LC_ALL=C.UTF-8
case ${1:-} in qemu|zenbook) profile=$1 ;; *) exit 2 ;; esac
[[ $(uname -sm) = 'Linux x86_64' && $EUID != 0 ]]
if [[ $profile = zenbook && $EUID != 1000 ]]; then
    echo "The M10 graphics recipe requires UID 1000" >&2
    exit 2
fi
repo=$(git rev-parse --show-toplevel)
ext=$repo/external
src=$ext/m24
hw=$src/profiles/$profile
base=$repo/dist/m24
mkdir -p "$base"/{dl/linux,downloads,cargo}
exec 9<"$base"
flock -n 9
work=$(mktemp -d "$base/.build.XXXXXX")
trap 'rm -rf "$work"' EXIT
cd "$work"
ln -s "$repo" repo
ln -s "$base/dl" dl
ln -s "$base/downloads" downloads
out=$work/out
root=$work/root
images=$work/images
br=$work/buildroot-2026.11
mkdir -p "$out/sdk" "$images" "$root" inputs
export CARGO_HOME=$base/cargo
export BR_JOBS=${BR_JOBS:-$(nproc)}
[[ $BR_JOBS =~ ^[1-9][0-9]*$ ]]

fetch() {
    local url=$1 file=$2 digest=$3
    if [[ ! -f $file ]]; then
        curl --proto '=https' -fLsS --retry 4 "$url" -o "$file.part"
        echo "$digest  $file.part" | sha256sum -c -
        mv "$file.part" "$file"
    fi
    echo "$digest  $file" | sha256sum -c -
}

sdk=x86_64-linux-15.3.0.tar.zst
hash=$(python3 -c 'import tomllib; print(tomllib.load(open("repo/external/m22/cross.toml","rb"))["cross"]["sha256"])')
fetch "https://github.com/dsoyet/buildroot/releases/download/m23/$sdk" "dl/$sdk" "$hash"
tar --zstd -xf "dl/$sdk" --strip-components=1 -C "$out/sdk"
fetch https://buildroot.org/downloads/buildroot-2026.11.tar.xz dl/buildroot-2026.11.tar.xz \
    55ca95e9c864403ebd87e346110a68d8c079644e9922cd886872674e4797d616
tar xf dl/buildroot-2026.11.tar.xz
fetch https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.18.7.tar.xz dl/linux/linux-6.18.7.tar.xz \
    b726a4d15cf9ae06219b56d87820776e34d89fbc137e55fb54a9b9c3015b8f1e
read -r digest file url < <(grep '  .cache/gcc-15.3.0-m21.tar.gz  ' "$ext/m23/home.lock")
fetch "$url" "dl/${file##*/}" "$digest"
mkdir native
tar xf "dl/${file##*/}" -C native
bash "$ext/m23/inputs.sh" rust
if [[ $profile = zenbook ]]; then
    bash "$ext/m23/inputs.sh" firmware
else
    read -r digest name url < <(grep '  systemd-262.2  ' "$ext/m23/inputs.sha256")
    fetch "$url" "downloads/${url##*/}" "$digest"
    zstd -dc "downloads/${url##*/}" | nix-store --restore "inputs/$name"
fi

defconfig=$src/build_defconfig
if [[ $profile = zenbook ]]; then
    defconfig=$work/zenbook_defconfig
    cat "$src/build_defconfig" "$hw/build.fragment" > "$defconfig"
fi
make -s -C "$br" O="$out" BR2_EXTERNAL="$src" BR2_DEFCONFIG="$defconfig" defconfig
grep -Fx 'BR2_TOOLCHAIN_EXTERNAL_PATH="$(BASE_DIR)/sdk"' "$out/.config"
make -s -C "$out" show-info > "$images/packages.json"
python3 - "$images/packages.json" <<'PY'
import json, sys
for name in json.load(open(sys.argv[1])):
    if name.removeprefix("host-").split("-")[0] in ("gcc","binutils","glibc","llvm","rust","rustc"):
        raise SystemExit(f"Unexpected toolchain build: {name}")
PY
make -C "$out" busybox-source
mkdir bb
tar xf dl/busybox/busybox-1.38.0.tar.bz2 --strip-components=1 -C bb
KCONFIG_NOTIMESTAMP=1 make -s -C bb allnoconfig
cp bb/.config "$out/bb.config"
make -C "$out" BR2_JLEVEL="$BR_JOBS" all
cp "$out/.config" "$images/build.config"
cp "$out/build/busybox-1.38.0/.config" "$images/busybox.config"
grep -Fx '# CONFIG_PAM is not set' "$images/busybox.config"
for opt in LOGIN GETTY FEATURE_SHADOWPASSWDS MOUNT BC; do
    grep -Fx "CONFIG_$opt=y" "$images/busybox.config"
done
bash "$src/kernel.sh" "$profile"
source "$src/drivers.sh"
source "$src/toolchain.sh"
source "$src/package.sh"
mkdir -p "$base/$profile"
cp "$images"/* "$base/$profile/"
