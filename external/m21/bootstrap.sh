#!/bin/sh
# As share, after sdk-init. For an empty Home pass the M20 bootstrap tools.
set -eu
dir=$(cd "$(dirname "$0")" && pwd -P)
. "$dir/rustup.sh"
if ! test -x "$bin/mise"; then
    test "$(rustc --print sysroot)" = "$HOME/.rustup/toolchains/$version-$host"
    sh "$dir/../m20/bootstrap.sh" "$@"
fi

# Select only Rust. Preserve the existing Go entry and any later Rust upgrade.
export MISE_OFFLINE=1
if test -z "$("$bin/mise" current rust)"; then
    "$bin/mise" use -g "rust@$version"
fi
"$bin/mise" reshim
sh "$dir/shims.sh"
"$bin/mise" ls rust
"$bin/mise" exec -- rustup show active-toolchain
"$bin/mise" exec -- rustc --version
"$bin/mise" exec -- cargo --version
"$bin/mise" exec -- rustc --print sysroot
