#!/bin/sh
# Run as share after mise use. Keep ordinary Cargo programs ahead of mise
# shims while enabling project Rust selection outside interactive shells.
set -eu
grep -Eq '^Uid:[[:space:]]+1000[[:space:]]+1000[[:space:]]' /proc/self/status
grep -q ' /home/share ext4 rw,' /proc/mounts
mkdir -p /home/share/.local/share/buildroot/rust-shims
cd /home/share/.local/share/buildroot/rust-shims
for tool in cargo rustc rustdoc rustup rustfmt cargo-fmt cargo-clippy clippy-driver \
            cargo-miri rust-analyzer rust-gdb rust-gdbgui rust-lldb; do
    shim=../../mise/shims/$tool
    case $tool in
        cargo|rustc|rustdoc|rustup) test -x "$shim" ;;
        *) test -x "$shim" || continue ;;
    esac
    if test -L "$tool"; then
        test "$(readlink "$tool")" = "$shim"
    else
        # This BusyBox build has cp -s but no ln applet.
        test ! -e "$tool"
        cp -s "$shim" "$tool"
    fi
done
