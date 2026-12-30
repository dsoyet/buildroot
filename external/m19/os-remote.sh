#!/bin/bash
# Entered by the forced SSH command in a read-only Debian root. os19/ is
# this job's only writable build directory, separate from os/ and CS64.
set -euo pipefail
test "$(id -u)" = 1000
test "$PWD" = /storage/brhello
base=$PWD
cd os19
mkdir -p m19
exec 9<m19
flock -n 9 || { echo 'M19 job busy' >&2; exit 1; }
rev=$2
[[ $rev =~ ^[0-9a-f]{40}$ ]]
case $1 in
    export|checksum)
        grep -qx "complete $rev" state
        cd m19/images
        sha256sum --check --status public.sha256
        if [[ $1 = export ]]; then cat buildroot.efi; else cat public.sha256; fi
        exit ;;
    resume) grep -q " $rev$" state ;;
    build) ;;
    *) exit 64 ;;
esac
state() { echo "$1 $rev" > state.tmp; mv -f state.tmp state; }
state running
trap 'state failed' EXIT
trap 'trap - EXIT; state cancelled; exit 130' INT TERM
git=(git --git-dir="$base/os.git")
test "$("${git[@]}" rev-parse --verify "$rev^{commit}")" = "$rev"
test "$("${git[@]}" rev-parse "refs/ux/$rev")" = "$rev"
read -r profile origin < ../ux17/images/ux.manifest
test "$profile" = UX5406SA
"${git[@]}" merge-base --is-ancestor "$origin" "$rev"
export HOME=$PWD/home
mkdir -p "$HOME"
entries="m3 m8 m18 m51 ux17"
if ! "${git[@]}" cat-file -e "$rev:external/m22/cross.sh" 2>/dev/null; then
    entries="$entries dl m2-sdk m11 m14"
fi
for entry in $entries; do
    ln -sfn "../$entry" "$entry"
done
tmp=$(mktemp -d)
"${git[@]}" archive "$rev" external/m19 external/m16/idle.c external/m17/{os,console}.rs \
    external/m18/{audit.py,dev.sh,profile.sh,os.patch,os-update.rs,image.rs,tree.rs} external/m51/process.py |
    tar -xf - -C "$tmp"
mv "$tmp/external"/{m16,m17,m18,m51/process.py} "$tmp/external/m19/"
for stage in m20 m21; do
    if "${git[@]}" cat-file -e "$rev:external/$stage"; then
        "${git[@]}" archive "$rev" "external/$stage" | tar -xf - -C "$tmp"
        mv "$tmp/external/$stage" "$tmp/external/m19/"
    fi
done
if "${git[@]}" cat-file -e "$rev:external/m22/cross.sh" 2>/dev/null; then
    "${git[@]}" archive "$rev" external/m22 external/busybox.seed external/m4/tools.seed | tar -xf - -C "$tmp"
    mv "$tmp/external"/{m22,busybox.seed,m4} "$tmp/external/m19/"
fi
rsync -rcli --delete "$tmp/external/m19/" m19/src/
bash m19/src/build.sh ux "$rev"
bash m19/src/package.sh ux "$rev"
(cd m19/images && sha256sum -c --status SHA256SUMS && sha256sum buildroot.efi > public.sha256)
state complete
trap - EXIT
