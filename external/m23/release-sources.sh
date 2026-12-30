#!/bin/bash
# From the clean build workspace, redirect stdout to legal-info.tar.
set -euo pipefail
base=$PWD
cache=("$base"/maintenance/cargo/registry/cache/index.crates.io-*)
test "${#cache[@]}" = 1
cd out/legal-info
test -s manifest.csv
tar --hard-dereference --owner=0 --group=0 --numeric-owner --mtime=@0 --sort=name \
    --transform='s,^share/doc/rust/,rust/,' --transform='s,^index\.crates\.io-[0-9a-f]*/,crates/,' \
    -cf - manifest.csv licenses sources extras host-licenses/zstd-* host-sources/zstd-* \
    -C "$base/rust" share/doc/rust/{COPYRIGHT,COPYRIGHT-library}.html share/doc/rust/licenses \
    -C "$base/maintenance/cargo/registry/cache" "${cache[0]##*/}"
