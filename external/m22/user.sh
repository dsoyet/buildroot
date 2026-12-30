#!/bin/sh
# prepare ARCHIVE TOOLS EMPTY_DIR for the first Cargo build only.
# use ARCHIVE also works on a system with an existing mise installation.
set -eu
grep -Eq '^Uid:[[:space:]]+1000[[:space:]]+1000[[:space:]]' /proc/self/status
grep -q ' /home/share ext4 rw,' /proc/mounts
set -a
. /etc/share.env
set +a
umask 077
version=15.3.0-m21
sha=83edbe1e21d0104bfccf65e7e3d290aa87d7fd7b94ca2857fb597a394967e93e
archive=$HOME/.cache/gcc-$version.tar.gz
mkdir -p "$HOME/.cache"
if ! test -f "$archive"; then
    cp "$2" "$archive.part.$$"
    mv "$archive.part.$$" "$archive"
fi
cd "$HOME"
case $1 in
    prepare)
        cmake=$3/bin/cmake
        test "$("$cmake" -E sha256sum "$archive")" = "$sha  $archive" || {
            echo "Invalid GCC SDK checksum: $archive" >&2
            exit 1
        }
        cd "$4"
        "$cmake" -E tar xf "$archive"
        sh ./relocate.sh
        ;;
    use)
        export MISE_OFFLINE=1
        mise use -g --postinstall 'sh "$MISE_TOOL_INSTALL_PATH/relocate.sh"' \
            "http:gcc[url=file://$archive,checksum=sha256:$sha,bin_path=usr/bin,strip_components=0]@$version"
        mise reshim
        sdk=$(mise where http:gcc)
        test "$(mise which gcc)" = "$sdk/usr/bin/gcc"
        # Recheck the running OS even when mise reuses a previous installation.
        sh "$sdk/relocate.sh"
        test "$(gcc -dumpfullversion)" = 15.3.0
        # M21 hard-codes this path after the shims. Keep it for rollback
        # without silently activating GCC when the managed version is removed.
        old=$HOME/.local/share/buildroot/sdk/d1e913e138dd8583473212318f19f917ab605f9603ccc2a47ffad92334055669
        if test -d "$old"; then
            test ! -L "$old"
            test ! -e "$old.m21" && test ! -L "$old.m21" || exit 1
            mv "$old" "$old.m21"
        fi
        mise ls http:gcc
        ;;
    *) exit 2 ;;
esac
