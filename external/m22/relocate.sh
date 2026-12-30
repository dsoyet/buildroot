#!/bin/sh
# Executed both by the temporary CMake bootstrap and by mise postinstall.
set -eu
cd "$(dirname "$0")"
umask 077
hash=$HOME/.cache/sdk-check.$$
mkdir "$hash"
trap 'rm -rf "$hash"' EXIT
git init -q --bare --template= --object-format=sha256 "$hash"
while read -r expected path; do
    if test "$(git --git-dir="$hash" hash-object --no-filters "/$path")" != "$expected"; then
        echo "GCC SDK ABI mismatch at /$path" >&2
        exit 1
    fi
done < ABI.git
while read -r path; do
    if test -L "$path"; then
        test "$(readlink "$path")" = "/$path"
    else
        test ! -e "$path"
        cp -s "/$path" "$path"
    fi
done < runtime.links
