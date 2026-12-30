#!/bin/sh
# Only the disposable KVM guest can use this fixture.
set -eu
test "$(cat /usr/lib/m19-profile)" = qemu
grep '/home/share ext4 rw,nosuid,nodev' /proc/mounts
if [ "$1" = install ]; then
    systemd-run --quiet --pipe --wait --uid=share /bin/sh /run/cache/test.sh user
    echo m20 >/etc/m20-saved
    test -z "$(systemctl --failed --no-legend --no-pager)"
    os save
    echo M20-install-PASS
    exit
fi
set -a
. /etc/share.env
set +a
cd "$HOME"
test -z "$(cargo install --list)"
test ! -e .local/share/buildroot
if sdk-init /etc/passwd; then exit 1; fi
sdk-init /run/cache/native-sdk.cpio.zst
sdk-init /run/cache/native-sdk.cpio.zst
sdk=$HOME/.local/share/buildroot/sdk/$(cat /usr/lib/native-sdk.sha256)
test "$(gcc -dumpfullversion)" = 15.3.0
test "$(cd "$(gcc -print-sysroot)" && pwd -P)" = "$sdk/usr/x86_64-buildroot-linux-gnu/sysroot"
echo M20-T03-PASS
cd src
gcc -print-sysroot
gcc -print-file-name=crt1.o
pkg-config --cflags --libs wayland-client
cat >probe.c <<'EOF'
#include <stdio.h>
#include <wayland-client.h>
int main(void) { puts(wl_display_interface.name); }
EOF
gcc probe.c -o c $(pkg-config --cflags --libs wayland-client)
test "$(./c)" = wl_display
echo '#include <iostream>
int main() { std::cout << 42; }' >probe.cpp
g++ probe.cpp -o cpp
test "$(./cpp)" = 42
echo M20-T04-PASS
rustdoc --version
ld.lld --version
cargo new --vcs none mixed
cd mixed
cargo run --offline
echo M20-T05-PASS
cat >build.rs <<'EOF'
use std::process::Command;
fn main() {
    assert!(Command::new("cc").args(["-c","answer.c","-o","answer.o"]).status().unwrap().success());
    println!("cargo:rustc-link-arg=answer.o");
}
EOF
echo 'int answer(void) { return 42; }' >answer.c
echo 'unsafe extern "C" { fn answer() -> i32; }
fn main() { assert_eq!(unsafe {answer()}, 42); }' >src/main.rs
cargo run --offline
echo M20-T06-PASS
cd ..
cp -R /run/cache/cargo/. "$HOME/.cargo/"
cp -R /run/cache/bootstrap "$HOME/.cache/"
export CARGO_NET_OFFLINE=true CARGO_PROFILE_RELEASE_OPT_LEVEL=0 CARGO_PROFILE_RELEASE_DEBUG=0
export CARGO_PROFILE_RELEASE_LTO=false CARGO_PROFILE_RELEASE_CODEGEN_UNITS=64
export CARGO_PROFILE_RELEASE_STRIP=symbols CARGO_TERM_COLOR=never
sh /run/cache/bootstrap.sh "$HOME/.cache/bootstrap"
cargo install --list | grep '^mise v2026.12.21 .*dsoyet/mise.*#06ae35f6'
mise --version
echo M20-T07-PASS
cp -R /run/cache/clang "$HOME/.local/share/"
export MISE_OFFLINE=1
mise link clang@24.0.0-c3223914 "$HOME/.local/share/clang"
mise exec clang@24.0.0-c3223914 -- clang --version
mise exec clang@24.0.0-c3223914 -- clang --sysroot="$sdk" --gcc-install-dir="$(dirname "$(gcc -print-libgcc-file-name)")" probe.c -lwayland-client -o clang-test
test "$(./clang-test)" = wl_display
echo M20-T08-PASS
