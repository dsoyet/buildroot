#!/bin/sh
# Only run as desktop on a disposable test data disk. No registry or network.
set -eu
test "$CARGO_HOME" = /data/desktop/cargo
test -w "$CARGO_HOME"
test ! -e "$CARGO_HOME/bin/m18-check"
export CARGO_TARGET_DIR=/data/desktop/cache/m18-check-$$
work=/data/desktop/src/m18-check-$$
mkdir "$work" "$CARGO_TARGET_DIR"
cd "$work"
mkdir src
cat > Cargo.toml <<'EOF'
[package]
name = "m18-check"
version = "0.1.0"
edition = "2024"
EOF
echo 'fn main() { println!("ok"); }' > src/main.rs
git --version
cargo generate-lockfile --offline
cargo install --offline --locked --path .
test "$("$CARGO_HOME/bin/m18-check")" = ok
cargo uninstall m18-check
test ! -e "$CARGO_HOME/bin/m18-check"
echo 'T05 PASS'

cat > native.cpp <<'EOF'
#include <string>
#include <vulkan/vulkan.h>
#include <wayland-client.h>
extern "C" int probe() {
    return std::string(wl_display_interface.name) == "wl_display"
        && vkGetInstanceProcAddr(nullptr, "vkCreateInstance");
}
EOF
c++ -fPIC $(pkg-config --cflags vulkan wayland-client) -c native.cpp
ar rcs libprobe.a native.o
cat > build.rs <<'EOF'
fn main() {
    println!("cargo::rustc-link-search=native={}", env!("CARGO_MANIFEST_DIR"));
    println!("cargo::rustc-link-lib=static=probe");
    println!("cargo::rustc-link-lib=stdc++");
    println!("cargo::rustc-link-lib=wayland-client");
    println!("cargo::rustc-link-lib=vulkan");
}
EOF
cat > src/main.rs <<'EOF'
unsafe extern "C" { fn probe() -> i32; }
fn main() { assert_eq!(unsafe { probe() }, 1); }
EOF
cargo run --offline --locked
echo 'T06 PASS'
cd /
rm -rf "$work" "$CARGO_TARGET_DIR"
