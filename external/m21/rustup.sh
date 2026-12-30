#!/bin/sh
# Sourced by bootstrap.sh as share. Rustup provides the initial compiler.
set -eu
grep -Eq '^Uid:[[:space:]]+1000[[:space:]]+1000[[:space:]]' /proc/self/status
grep -q ' /home/share ext4 rw,' /proc/mounts
set -a
. /etc/share.env
set +a
unset CARGO_HOME RUSTUP_HOME RUSTUP_TOOLCHAIN RUSTUP_UPDATE_ROOT
cd "$HOME"
test -x "${MISE_BOOTSTRAP_GCC:-.local/share/buildroot/sdk/$(cat /usr/lib/native-sdk.sha256)/usr/bin}/gcc"
version=1.100.0
host=x86_64-unknown-linux-gnu
bin=$HOME/.cargo/bin

install_rustup() (
    # Rustup writes shell snippets even with --no-modify-path. Stop before
    # touching existing files that might belong to someone else's install.
    for name in env env.fish env.nu bin/rustup bin/rustc bin/rustdoc bin/cargo \
            bin/rust-lldb bin/rust-gdb bin/rust-gdbgui bin/rls bin/cargo-clippy \
            bin/clippy-driver bin/cargo-miri bin/rust-analyzer bin/rustfmt bin/cargo-fmt; do
        if test -e ".cargo/$name" || test -L ".cargo/$name"; then
            echo "Refusing to overwrite .cargo/$name" >&2
            exit 1
        fi
    done
    umask 077
    tmp=$HOME/.cache/rustup-init.$$
    mkdir "$tmp"
    trap 'rm -rf "$tmp"' EXIT
    if test -n "${RUSTUP_INIT_CACHE:-}"; then
        cp "$RUSTUP_INIT_CACHE" "$tmp/rustup-init"
    else
        curl -q -fsSL --proto '=https' --retry 2 -o "$tmp/rustup-init" \
            "https://static.rust-lang.org/rustup/archive/1.29.4/$host/rustup-init"
    fi
    # M20 has Git but no sha256sum applet. Pin Git's SHA-256 of the blob
    # (including "blob <size>\0"), derived from the official file verified
    # against dd881cd289f588cae10e098b675fe77e2dc66cba7246a2ef2381f33a0f363c13.
    git init -q --bare --template= --object-format=sha256 "$tmp/hash"
    blob() { git --git-dir="$tmp/hash" hash-object --no-filters "$1"; }
    test "$(blob "$tmp/rustup-init")" = 655bd004fc0a24453c9339255238e1f65c2e6fef7475f18700e34667f8cb7036 || {
        echo "Unexpected rustup-init checksum" >&2
        exit 1
    }
    # Only allow a VM's local cache when its manifest matches the release.
    case ${RUSTUP_DIST_SERVER:-} in
        ''|https://static.rust-lang.org) ;;
        file:///*)
            test "$(blob "${RUSTUP_DIST_SERVER#file://}/dist/channel-rust-$version.toml")" = \
                843aab552a8d2cd115b1d9ff2202f5016194b271ba5d5baef0f0449cac7d6f3c ;;
        *) echo "Unexpected Rust distribution server" >&2; exit 1 ;;
    esac
    chmod 700 "$tmp/rustup-init"
    # M20 still has /usr/bin/{rustc,cargo} until the integration reboot.
    RUSTUP_INIT_SKIP_PATH_CHECK=yes "$tmp/rustup-init" -y --no-modify-path \
        --profile minimal --default-host "$host" --default-toolchain "$version"
)

if ! test -x "$bin/rustup"; then
    install_rustup
fi
"$bin/rustup" show active-toolchain
