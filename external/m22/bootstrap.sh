#!/bin/sh
# Run as share. Only a new Home needs the temporary M20 CMake/Ninja tools.
set -eu
dir=$(cd "$(dirname "$0")" && pwd -P)
archive=${1:?Usage: bootstrap.sh ARCHIVE [TOOLS]}
case $archive in /*) ;; *) archive=$PWD/$archive ;; esac
shift
test "$#" -le 1
grep -Eq '^Uid:[[:space:]]+1000[[:space:]]+1000[[:space:]]' /proc/self/status
grep -q ' /home/share ext4 rw,' /proc/mounts
if [ ! -x /home/share/.cargo/bin/mise ]; then
    tools=${1:?Missing bootstrap CMake and Ninja directory}
    case $tools in /*) ;; *) tools=$PWD/$tools ;; esac
    tmp=/home/share/.cache/m22-gcc.$$
    (umask 077 && mkdir "$tmp")
    trap 'rm -rf "$tmp"' EXIT
    sh "$dir/user.sh" prepare "$archive" "$tools" "$tmp"
    MISE_BOOTSTRAP_GCC="$tmp/usr/bin" sh "$dir/../m21/bootstrap.sh" "$tools"
fi
sh "$dir/user.sh" use "$archive"
