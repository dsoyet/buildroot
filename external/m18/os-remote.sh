#!/bin/bash
# Entered by the forced SSH command in a read-only Debian root. os18/ is
# this job's only writable build directory, separate from os/ and CS64.
set -euo pipefail
test "$(id -u)" = 1000
test "$PWD" = /storage/brhello
base=$PWD
cd os18
mkdir -p m18
exec 9<m18
flock -n 9 || { echo 'M18 job busy' >&2; exit 1; }
rev=$2
[[ $rev =~ ^[0-9a-f]{40}$ ]]
case $1 in
    export|checksum)
        grep -qx "complete $rev" state
        cd m18/images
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
for entry in m2-sdk m3 m7 m8 m13 m14 m15 m51 ux17; do
    ln -sfn "../$entry" "$entry"
done
tmp=$(mktemp -d)
"${git[@]}" archive "$rev" external/m18 external/m17 external/m51/process.py |
    tar -xf - -C "$tmp"
mv "$tmp/external/m17" "$tmp/external/m18/m17"
mv "$tmp/external/m51/process.py" "$tmp/external/m18/"
rsync -rcli --delete "$tmp/external/m18/" m18/src/
bash m18/src/build.sh ux "$rev"
bash m18/src/package.sh ux "$rev"
(cd m18/images && sha256sum -c --status SHA256SUMS && sha256sum buildroot.efi > public.sha256)
state complete
trap - EXIT
