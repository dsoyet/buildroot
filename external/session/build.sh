#!/bin/bash
set -eu
out=$PWD/m22
export PATH="$out/host/bin:$PATH" CARGO_HOME=$PWD/dl/br-cargo-home
export CC_x86_64_unknown_linux_gnu=x86_64-linux-gcc
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=x86_64-linux-gcc
export CARGO_PROFILE_RELEASE_DEBUG=false CARGO_PROFILE_RELEASE_LTO=false
bash external/session/source.sh
cd niri-src
cargo tree --no-default-features --target x86_64-unknown-linux-gnu -e normal >/dev/null
cargo build --offline --locked --no-default-features --release --target x86_64-unknown-linux-gnu --bin niri -j16
