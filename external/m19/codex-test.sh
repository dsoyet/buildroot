#!/bin/sh
# Disposable guest only. Run as desktop with the adjacent tests/ directory.
set -eu
grep -Eq '^Uid:[[:space:]]+1000[[:space:]]+1000[[:space:]]' /proc/self/status
grep -q ' /mnt rw.* - ext4 ' /proc/self/mountinfo
test "$(cat /usr/lib/m19-profile)" = qemu
set -a
. /etc/desktop.env
set +a
umask 077
unset OPENAI_API_KEY CODEX_API_KEY CODEX_ACCESS_TOKEN
export TERM=xterm-256color COLORTERM=truecolor
work=/mnt/src/.m19-codex-$$
mkdir "$work"
trap 'rm -rf "$work"' EXIT
export CODEX_HOME="$work/auth"
mkdir "$CODEX_HOME" "$work/project"
cat >"$CODEX_HOME/config.toml" <<'EOF'
cli_auth_credentials_store = "file"
check_for_update_on_startup = false
[analytics]
enabled = false
EOF
gcc -std=c11 -Wall -Wextra -Werror -o "$work/pty" "$(dirname "$0")/tests/codex-pty.c" -lutil
cd "$work/project"
git init -q
test "$(command -v codex)" = "$CARGO_HOME/bin/codex"
version=$(nu -n -c 'codex --version')
echo "$version"
case "$version" in *" 0.137.0") ;; *) exit 1 ;; esac
codex exec --help >/dev/null
codex resume --help >/dev/null
codex exec resume --help >/dev/null

# Prove the command actually ran. Write a file under the explicit workspace
# policy, then read it under the default policy and reject a sibling write.
echo unchanged >../outside
codex -c 'sandbox_mode="workspace-write"' sandbox -- /bin/sh -ec '
    test "$(git rev-parse --is-inside-work-tree)" = true
    cargo --version
    echo inside >probe'
test "$(cat probe)" = inside
result=$(codex sandbox -- /bin/sh -ec '
    test "$(cat probe)" = inside
    if (echo overwritten >../outside) 2>/dev/null; then exit 1; fi
    echo blocked')
test "$result" = blocked
test "$(cat ../outside)" = unchanged
echo "Codex sandbox allowed project I/O and blocked the outside write"

"$work/pty" tui
"$work/pty" device
test ! -e "$CODEX_HOME/auth.json"
echo "T09 passed without signing in or calling a model"
