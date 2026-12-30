#!/bin/sh
# Only for the new KVM test partition. No installed applications are imported.
set -eu
test "$(cat /usr/lib/m19-profile)" = qemu
grep '/home/share ext4 rw,nosuid,nodev' /proc/mounts
if [ "$1" = install ]; then
    systemd-run --quiet --pipe --wait --uid=share /bin/sh /run/cache/test.sh user
    echo m21 >/etc/m21-saved
    test -z "$(systemctl --failed --no-legend --no-pager)"
    os save
    echo M21-install-PASS
    exit
fi

set -a
. /etc/share.env
set +a
cd "$HOME"
for dir in $(echo "$PATH" | tr : ' '); do
    for tool in rustc cargo rustup mise gcc; do
        test ! -e "$dir/$tool"
    done
done
test ! -e .rustup
test ! -e .local/share/buildroot
sdk-init /run/cache/native-sdk.cpio.zst
test "$(gcc -dumpfullversion)" = 15.3.0
test ! -e ".local/share/buildroot/sdk/$(cat /usr/lib/native-sdk.sha256)/usr/bin/rustdoc"
echo M21-T03-PASS

cp -R /run/cache/cargo/. .cargo/
cp -R /run/cache/bootstrap .cache/
export CARGO_NET_OFFLINE=true CARGO_PROFILE_RELEASE_OPT_LEVEL=0 CARGO_PROFILE_RELEASE_DEBUG=0
export CARGO_PROFILE_RELEASE_LTO=false CARGO_PROFILE_RELEASE_CODEGEN_UNITS=64
export CARGO_PROFILE_RELEASE_STRIP=symbols CARGO_TERM_COLOR=never
cd /run/cache
if test -f rust/rustup-init; then
    export RUSTUP_INIT_CACHE=/run/cache/rust/rustup-init RUSTUP_DIST_SERVER=file:///run/cache/rust
fi
sh external/m21/bootstrap.sh "$HOME/.cache/bootstrap"
cd "$HOME/src"
cargo install --list | grep '^mise v2026.12.21 .*dsoyet/mise.*#06ae35f6'
echo M21-T04-T05-PASS
mise ls
test "$(mise current rust)" = 1.100.0
rustup show active-toolchain | grep '^1.100.0-x86_64-unknown-linux-gnu '
rustc --version | grep '^rustc 1.100.0 '
cargo --version | grep '^cargo 1.100.0 '
test "$(rustc --print sysroot)" = "$HOME/.rustup/toolchains/1.100.0-x86_64-unknown-linux-gnu"
echo 'fn main() { println!("rust"); }' >probe.rs
rustc probe.rs
test "$(./probe)" = rust
echo M21-T06-PASS
echo '#include <stdio.h>
int main(void) { puts("c"); }' >probe.c
gcc probe.c -o c
test "$(./c)" = c
echo '#include <iostream>
int main() { std::cout << 42; }' >probe.cpp
g++ probe.cpp -o cpp
test "$(./cpp)" = 42
# Building mise above also builds libz-ng-sys with the SDK, CMake and Ninja.
echo M21-T07-PASS
