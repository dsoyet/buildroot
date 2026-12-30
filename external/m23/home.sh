#!/bin/sh
# Run as share in a freshly initialized Home. No disk or EFI operations.
set -eu
grep -Eq '^Uid:[[:space:]]+1000[[:space:]]+1000[[:space:]]' /proc/self/status
grep -q ' /home/share ext4 rw,nosuid,nodev' /proc/mounts
dir=$(cd "$(dirname "$0")" && pwd -P)
set -a
. /etc/share.env
set +a
umask 077
cd "$HOME"
test "$HOME" = /home/share
unset CARGO_HOME RUSTUP_HOME RUSTUP_TOOLCHAIN RUSTUP_UPDATE_ROOT
case "$*" in
    '') for path in .cargo/bin .cargo/.crates.toml .cargo/.crates2.json .cache/cargo-target \
            .rustup .local/share/mise .local/share/buildroot .local/share/uv; do
            if test -e "$path" || test -L "$path"; then
                echo "Expected a fresh Home, found $path" >&2
                exit 1
            fi
        done ;;
    --resume) test -d .cache/m23 ;;
    *) exit 2 ;;
esac

# Preseeded public downloads must match the same hashes as HTTPS downloads.
while read -r hash path url; do
    mkdir -p "$(dirname "$path")"
    if ! test -f "$path"; then
        curl -q -fsSL --proto '=https' --retry 4 --connect-timeout 20 -o "$path.part" "$url"
        test "$(busybox sha256sum "$path.part")" = "$hash  $path.part"
        mv "$path.part" "$path"
    fi
    echo "$hash  $path" | busybox sha256sum -c -
done <"$dir/home.lock"

cache=$HOME/.cache/m23
export RUSTUP_INIT_CACHE="$cache/rust/rustup-init" RUSTUP_DIST_SERVER="file://$cache/rust"
(cd "$cache/rust/dist" && busybox sha256sum channel-rust-1.100.0.toml >channel-rust-1.100.0.toml.sha256)

# Bootstrap directly from the two pinned wheels without a host-side Python.
tmp=$cache/bootstrap.$$
mkdir "$tmp"
trap 'rm -rf "$tmp"' EXIT
suffix=py3-none-manylinux2014_x86_64.manylinux_2_17_x86_64.whl
busybox unzip -q "$cache/cmake-4.5.2-$suffix" -d "$tmp"
busybox unzip -q "$cache/ninja-1.13.2-$suffix" -d "$tmp"
tools=$tmp/cmake/data
mv "$tmp/ninja-1.13.2.data/scripts/ninja" "$tools/bin/ninja"
chmod 700 "$tools/bin/cmake" "$tools/bin/ninja"

export LIBCLANG_WHEEL="$cache/libclang-18.1.1-py2.py3-none-manylinux2010_x86_64.whl"
export CARGO_PROFILE_RELEASE_OPT_LEVEL=1 CARGO_PROFILE_RELEASE_DEBUG=0
export CARGO_PROFILE_RELEASE_CODEGEN_UNITS=64 CARGO_PROFILE_RELEASE_LTO=false
export CARGO_PROFILE_RELEASE_STRIP=symbols CARGO_TERM_COLOR=never CARGO_NET_RETRY=5
export CARGO_NET_GIT_FETCH_WITH_CLI=true UV_NO_PROGRESS=1
# mise verifies the official Go .sha256 before extraction. Also pin the
# exact downloaded bytes and remove this temporary copy after verification.
export MISE_ALWAYS_KEEP_DOWNLOAD=1
sh "$dir/../m19/install.sh" --sdk "$HOME/.cache/gcc-15.3.0-m21.tar.gz" "$tools"
go_archive=$(find .local/share/mise/downloads/go -name go1.27.5.linux-amd64.tar.gz)
echo "174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91  $go_archive" | busybox sha256sum -c -
rm "$go_archive"
echo M23-home-installed
