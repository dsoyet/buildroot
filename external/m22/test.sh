#!/bin/sh
# Only install on a new KVM partition. "probe" runs as share on an existing Home.
set -eu
if [ "$1" = install ]; then
    test "$(cat /usr/lib/m19-profile)" = qemu
    grep '/home/share ext4 rw,nosuid,nodev' /proc/mounts
    systemd-run --quiet --pipe --wait --uid=share /bin/sh /run/cache/test.sh user
    test -z "$(systemctl --failed --no-legend --no-pager)"
    echo M22-install-PASS
    exit
fi

grep -Eq '^Uid:[[:space:]]+1000[[:space:]]+1000[[:space:]]' /proc/self/status
grep -q ' /home/share ext4 rw,' /proc/mounts
set -a
. /etc/share.env
set +a
cd "$HOME"
if [ "$1" = user ]; then
    test "$(cat /usr/lib/m19-profile)" = qemu
    for path in .cargo/bin .cargo/.crates.toml .cargo/.crates2.json .rustup .local/share/buildroot .local/share/mise; do
        test ! -e "$path"
    done
    cp -R /run/cache/cargo/. .cargo/
    cp -R /run/cache/bootstrap .cache/
    export CARGO_NET_OFFLINE=true CARGO_PROFILE_RELEASE_OPT_LEVEL=0 CARGO_PROFILE_RELEASE_DEBUG=0
    export CARGO_PROFILE_RELEASE_LTO=false CARGO_PROFILE_RELEASE_CODEGEN_UNITS=64
    export CARGO_PROFILE_RELEASE_STRIP=symbols CARGO_TERM_COLOR=never
    if test -f /run/cache/rust/rustup-init; then
        export RUSTUP_INIT_CACHE=/run/cache/rust/rustup-init RUSTUP_DIST_SERVER=file:///run/cache/rust
    fi
    sh /run/cache/external/m22/bootstrap.sh /run/cache/gcc-15.3.0-m21.tar.gz "$HOME/.cache/bootstrap"
    cargo install --list | grep '^mise v2026.12.21 .*dsoyet/mise.*#06ae35f6'
    for path in .cache/m22-gcc.*; do test ! -e "$path"; done
    echo M22-T06-PASS
else
    test "$1" = probe
fi

export MISE_OFFLINE=1
test -z "${LD_LIBRARY_PATH:-}"
tmp=$HOME/.cache/m22-probe.$$
mkdir "$tmp"
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
mise ls
test "$(mise current http:gcc)" = 15.3.0-m21
for tool in cc gcc c++ g++ ar as ld ranlib strip pkg-config; do
    test -x "$HOME/.local/share/mise/shims/$tool"
done
test "$(gcc -dumpfullversion)" = 15.3.0
test "$(gcc -dumpmachine)" = x86_64-buildroot-linux-gnu
ld --version | grep '2\.46\.1'
sysroot=$(cd "$(gcc -print-sysroot)" && pwd -P)
case $sysroot in "$HOME"/.local/share/mise/installs/*/usr/x86_64-buildroot-linux-gnu/sysroot) ;; *) exit 1 ;; esac
echo "$sysroot"
gcc -print-search-dirs >search
gcc -v -E -x c /dev/null >/dev/null 2>verbose
sed -n '/^#include .*search starts here:/,/^End of search list/p' verbose >>search
for file in crt1.o libc.so libgcc.a libstdc++.so; do
    path=$(gcc -print-file-name="$file")
    test -f "$path"
    echo "$path" >>search
done
pkg-config --cflags --libs wayland-client vulkan >>search
cat search
echo M22-T02-PASS

cat >probe.c <<'EOF'
#include <gnu/libc-version.h>
#include <stdio.h>
int main(void) { puts(gnu_get_libc_version()); }
EOF
gcc probe.c -o c
test "$(LD_BIND_NOW=1 ./c)" = 2.44
cat >probe.cpp <<'EOF'
#include <iostream>
#include <string>
int main() {
    try { throw std::string("C++"); }
    catch (const std::string &s) { std::cout << s; }
}
EOF
g++ probe.cpp -o cpp
test "$(LD_BIND_NOW=1 ./cpp)" = C++
echo M22-T03-PASS

test "$(mise current rust)" = 1.100.0
rustup show active-toolchain | grep '^1.100.0-x86_64-unknown-linux-gnu '
rustc --version | grep '^rustc 1.100.0 '
cargo --version | grep '^cargo 1.100.0 '
test "$(rustc --print sysroot)" = "$HOME/.rustup/toolchains/1.100.0-x86_64-unknown-linux-gnu"
cargo new --vcs none mixed
cd mixed
cat >native.c <<'EOF'
#include <wayland-client.h>
#include <vulkan/vulkan.h>
#include <string.h>
int native(void) {
    uint32_t version;
    return !strcmp(wl_display_interface.name, "wl_display") &&
           vkEnumerateInstanceVersion(&version) == VK_SUCCESS && version >= VK_API_VERSION_1_0;
}
EOF
cat >build.rs <<'EOF'
use std::process::Command;
fn main() {
    assert!(Command::new("cc").args(["-fPIC", "-c", "native.c"]).status().unwrap().success());
    let libs = Command::new("pkg-config").args(["--libs", "wayland-client", "vulkan"]).output().unwrap();
    assert!(libs.status.success());
    println!("cargo:rustc-link-arg=native.o");
    for arg in String::from_utf8(libs.stdout).unwrap().split_whitespace() {
        println!("cargo:rustc-link-arg={arg}");
    }
}
EOF
cat >src/main.rs <<'EOF'
unsafe extern "C" { fn native() -> i32; }
fn main() { assert_eq!(unsafe { native() }, 1); }
EOF
cargo build --offline --target-dir target
LD_BIND_NOW=1 target/debug/mixed
echo M22-T04-T05-PASS
cd ..
for file in c cpp mixed/target/debug/mixed; do
    /usr/lib/ld-linux-x86-64.so.2 --list "./$file"
    readelf -WV "$file" | grep 'Name: .*_'
    strings "$file" >>search
done
if grep -E '/storage/brhello|/var/lib/machines/br-m51' search; then
    echo "Builder path leaked into compiler search paths or executable" >&2
    exit 1
fi
echo M22-T08-PASS
