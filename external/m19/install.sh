#!/bin/sh
# Fresh Home only, as share. Pass --sdk ARCHIVE TOOLS for M22, or just
# the temporary CMake/Ninja directory after running M21 sdk-init.
set -eu
grep -Eq '^Uid:[[:space:]]+1000[[:space:]]+1000[[:space:]]' /proc/self/status
grep -q ' /home/share ext4 rw,' /proc/mounts
set -a
. /etc/share.env
set +a
if [ "${1:-}" = --sdk ]; then
    shift
    sh "$(dirname "$0")/../m22/bootstrap.sh" "$@"
elif [ ! -x /usr/bin/cargo ]; then
    sh "$(dirname "$0")/../m21/bootstrap.sh" "$@"
fi
cd "$HOME/src"
export CARGO_TARGET_DIR="$HOME/.cache/cargo-target"

cargo install --locked --git https://github.com/dsoyet/pinyin --rev 55623b78af915d1627e6c4bc1b4d7173527e8328
cargo install --locked --git https://github.com/dsoyet/terminal --rev 80c8001ea254aee42aa8c7667dae446d1ad63f5f
cargo install --locked --git https://github.com/dsoyet/player --rev 82e44234f9d8bd83ab65aaefbfe868085b0e4e53
cargo install --locked --git https://github.com/dsoyet/files --rev 1532f4ad8da7a79ca85d264feb8ec933aca9c0f1
cargo install --locked --git https://github.com/dsoyet/panel --rev 4c197b8ed4803d8f6636f03e5d495da5577d5227
cargo install --locked --git https://github.com/dsoyet/nushell --rev da141be11b3acaa55b39321e5f9651d02aa2ed6f --no-default-features --bin nu nu
cargo install --locked --git https://github.com/dsoyet/niri --rev 52957cfa9698f4509abb5846e9b24e745c97026c --no-default-features --bin niri niri
cargo install --locked --git https://github.com/dsoyet/codex --rev 1fd47be30895ed14af77cc17a4453b5091a54acf --bin bwrap codex-bwrap
cargo install --locked --git https://github.com/dsoyet/codex --rev 77bbf679053c76b68a5309550a5e1e25f5a94af9 --bin codex codex-cli

cargo install --locked --git https://github.com/dsoyet/uv --rev 5fa93ac02c84eea0a6dd6eb672562b94d79a75a6 --no-default-features --bin uv --bin uvx uv
uv python install 3.12.16 --default

# Native build dependencies stay with the user, outside the operating system.
uv venv --allow-existing --python 3.12 "$HOME/.cache/deno-build"
uv pip install --python "$HOME/.cache/deno-build/bin/python" "${LIBCLANG_WHEEL:-libclang==18.1.1}"
LIBCLANG_PATH="$HOME/.cache/deno-build/lib/python3.12/site-packages/clang/native" \
BINDGEN_EXTRA_CLANG_ARGS="--sysroot=$(gcc -print-sysroot) -I$(gcc -print-file-name=include)" \
RUSTY_V8_ARCHIVE_SHA256=b89ed93ae31c4ba66b3660b736df2a27f8e9382dceec70126f15b6b55f56bf07 \
RUSTFLAGS='--cfg tokio_unstable' \
cargo install --locked --git https://github.com/dsoyet/deno --rev cfe0328b8245873b9b90ea7038a313b5923dac57 --no-default-features --features deno_core/v8,v8/v8 --bin deno deno

if [ ! -x "$HOME/.cargo/bin/mise" ]; then
    CMAKE_GENERATOR=Ninja uv run --no-project --python 3.12 --with cmake==4.5.2 --with ninja==1.13.2 -- \
    cargo install --locked --git https://github.com/dsoyet/mise --rev 06ae35f6bab6d2992cc55ce8121f9fc75afcd597 --no-default-features --features rustls,vfox/vendored-lua --bin mise mise
fi

# Follow the upstream Nushell setup. Preserve unrelated user configuration.
config=$(nu -n -c 'print $nu.default-config-dir')
mkdir -p "$config"
if ! grep -q 'mise activate nu' "$config/env.nu" 2>/dev/null; then
    cat >>"$config/env.nu" <<'EOF'

let mise_path = $nu.default-config-dir | path join mise.nu
^mise activate nu | save $mise_path --force
EOF
fi
if ! grep -q 'path join mise\.nu' "$config/config.nu" 2>/dev/null; then
    printf '\nuse ($nu.default-config-dir | path join mise.nu)\n' >>"$config/config.nu"
fi
mise use -g go@1.27.5
cargo install --list
