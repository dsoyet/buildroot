#!/bin/bash
set -euo pipefail
test "$(id -u)" = 1000
export PATH="$PWD/m3/rust/bin:$PWD/m51/host/bin:$PATH"
cd m17
rustc --edition=2024 --target x86_64-unknown-linux-gnu -C linker=x86_64-linux-gcc \
    -C opt-level=s -C panic=abort -C strip=symbols -Dwarnings src/os.rs -o os
install -Dm755 os root/usr/bin/os
sha256sum root/usr/bin/os
echo "M17 elapsed $SECONDS seconds"
