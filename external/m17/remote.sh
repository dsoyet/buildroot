#!/bin/bash
# A transient service owns this tree. CS64 builds use separate stage outputs.
set -euo pipefail
test "$(id -u)" = 1000
test "$PWD" = /storage/brhello
rev=$2
[[ $rev =~ ^[0-9a-f]{40}$ ]]
base=$PWD
cd os
exec 9>.lock
flock -n 9 || { echo 'Laptop output is busy' >&2; exit 1; }
case $1 in
    export|checksum)
        grep -qx "complete $rev" state
        sha256sum --check --status SHA256SUMS
        if [[ $1 = export ]]; then cat release.ux; else cat SHA256SUMS; fi
        exit ;;
    resume) grep -q " $rev$" state ;;
    build) ;;
    *) exit 64 ;;
esac
state() { echo "$1 $rev" >state.tmp; mv -f state.tmp state; }
state running
trap 'state failed' EXIT
trap 'trap - EXIT; state cancelled; exit 130' INT TERM
git=(git --git-dir="$base/os.git")
test "$("${git[@]}" rev-parse --verify "$rev^{commit}")" = "$rev"
test "$("${git[@]}" rev-parse "refs/ux/$rev")" = "$rev"
cp ../ux17/images/ux.manifest baseline
read -r profile origin <baseline
test "$profile" = UX5406SA
"${git[@]}" merge-base --is-ancestor "$origin" "$rev"
echo "Building UX5406SA $origin -> $rev as $(id -u)"
export HOME=$PWD/home
mkdir -p "$HOME"
for entry in m3 m7 m8 m10 m11 m51 m2-sdk dl buildroot-2026.11 ccache; do
    ln -sfn "../$entry" "$entry"
done
# Git transfers only missing objects. Preserve timestamps for unchanged build inputs.
tmp=$(mktemp -d)
"${git[@]}" archive "$rev" external | tar -xf - -C "$tmp"
"${git[@]}" diff --name-only "$origin" "$rev" -- external >changed
if grep -Ev '^external/m1[2-7]/' changed; then
    echo 'These inputs need a new integrated CS64 base' >&2
    exit 1
fi
# M16 composes the power binary from M12. M14 owns the final files binary.
if grep -q '^external/m12/power.rs$' changed; then echo external/m16/build.sh >>changed; fi
if grep -q '^external/m13/files.patch$' changed; then echo external/m14/build.sh >>changed; fi
stages=()
for part in m12 m13 m14 m15 m16 m17; do
    mkdir -p "$part/src"
    rsync -rci --delete "$tmp/external/$part/" "$part/src/"
    if grep -q "^external/$part/" changed; then
        # Seed dependency sources once. Never let Cargo or make write to CS64 outputs.
        if [[ ! -d $part/cargo/registry && -d ../$part/cargo/registry ]]; then
            mkdir -p "$part/cargo"
            cp -a --reflink=auto "../$part/cargo/registry" "$part/cargo/"
        fi
        if [[ $part = m14 && ! -e m14/ffmpeg-9.0.3.tar.xz ]]; then
            cp --reflink=auto ../m14/ffmpeg-9.0.3.tar.xz m14/
        fi
        bash "$part/src/build.sh"
        stages+=("$part")
    fi
done
python3 -B ../m17/src/bundle.py --delta baseline "$rev" "${stages[@]}"
sha256sum release.ux >SHA256SUMS
cat SHA256SUMS
echo "Build completed in $SECONDS seconds"
state complete
trap - EXIT
