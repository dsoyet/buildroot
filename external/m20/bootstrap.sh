#!/bin/sh
# Run as share once the matching SDK is installed. Pass a temporary directory
# prepared by bootstrap.py if uv and Python are not installed yet.
set -eu
grep -Eq '^Uid:[[:space:]]+1000[[:space:]]+1000[[:space:]]' /proc/self/status
grep -q ' /home/share ext4 rw,' /proc/mounts
set -a
. /etc/share.env
set +a
# Only Cargo's initial mise build needs the temporary compiler on M22.
if [ -n "${MISE_BOOTSTRAP_GCC:-}" ]; then
    export PATH="$MISE_BOOTSTRAP_GCC:$PATH"
fi
if [ "$#" = 1 ]; then
    export PATH="$1/bin:$PATH"
    cmake --version
    ninja --version
    set --
else
    set -- uv run --no-project --python 3.12 --with cmake==4.5.2 --with ninja==1.13.2 --
fi
cd "$HOME/src"
export CARGO_TARGET_DIR="$HOME/.cache/cargo-target"
CMAKE_GENERATOR=Ninja "$@" cargo install --locked --git https://github.com/dsoyet/mise --rev 06ae35f6bab6d2992cc55ce8121f9fc75afcd597 --no-default-features --features rustls,vfox/vendored-lua --bin mise mise
