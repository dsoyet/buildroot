#!/bin/bash
# Entered by the forced command. Only /work/job is writable in this service.
set -euo pipefail
test "$(id -u)" = 1000
test "$PWD" = /work
exec 9<job
flock -n 9 || { echo "M23 job busy" >&2; exit 1; }
rev=$2
[[ $rev =~ ^[0-9a-f]{40}$ ]]
case $1 in
    export|checksum)
        grep -qx "complete $rev" job/state
        cd job/ux
        sha256sum -c --status public.sha256
        if [[ $1 = export ]]; then cat buildroot.efi; else cat public.sha256; fi
        exit ;;
    resume) grep -q " $rev$" job/state ;;
    build) ;;
    *) exit 64 ;;
esac

git=(git --git-dir=/work/os.git)
test "$("${git[@]}" rev-parse --verify "$rev^{commit}")" = "$rev"
test "$("${git[@]}" rev-parse "refs/ux/$rev")" = "$rev"
"${git[@]}" merge-base --is-ancestor refs/heads/main "$rev"
state() { echo "$1 $rev" >job/state.tmp; mv -f job/state.tmp job/state; }
state running
trap 'state failed' EXIT
trap 'trap - EXIT; state cancelled; exit 130' INT TERM
mkdir -p job/home
stage=$(mktemp -d)
"${git[@]}" archive "$rev" | tar -xf - -C "$stage"
test -f "$stage/external/m23/package.sh"
test ! -L job/repo
rsync -rcl --delete "$stage/" job/repo/
HOME=$PWD/job/home bash job/repo/external/m23/package.sh ux "$rev" job
(cd job/ux && sha256sum -c --status SHA256SUMS && sha256sum buildroot.efi >public.sha256)
state complete
trap - EXIT
