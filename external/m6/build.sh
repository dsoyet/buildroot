#!/bin/bash
set -euo pipefail
export PATH="$PWD/m3/rust/bin:$PWD/m51/host/bin:$PATH"
export CARGO_HOME="$PWD/m6/cargo" CARGO_TARGET_DIR="$PWD/m6/target"
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=x86_64-linux-gcc PKG_CONFIG_ALLOW_CROSS=1
cd m6
args=(--manifest-path src/Cargo.toml --locked --target x86_64-unknown-linux-gnu)
cargo build "${args[@]}" --release -j8
cargo tree "${args[@]}" --offline -e normal --prefix none -f '{p} {f}' > target.tree
install -Dm755 target/x86_64-unknown-linux-gnu/release/pinyin root/usr/bin/pinyin
x86_64-linux-strip root/usr/bin/pinyin

fetch() {
    local base=https://raw.githubusercontent.com/notofonts/noto-cjk/523d033d6cb47f4a80c58a35753646f5c3608a78
    if ! echo "$3  $2" | sha256sum -c --status; then
        curl -fsSL --retry 3 "$base/$1" -o "$2.part"
        echo "$3  $2.part" | sha256sum -c -
        mv "$2.part" "$2"
    fi
}
fetch Sans/Variable/TTF/Subset/NotoSansSC-VF.ttf NotoSansSC-VF.ttf d68bafcb48a2707749396aa12bbbd833cb70401f3a9a689fd2902c7e0d295964
fetch LICENSE NotoSansSC-LICENSE 6a73f9541c2de74158c0e7cf6b0a58ef774f5a780bf191f2d7ec9cc53efe2bf2
install -Dm644 NotoSansSC-VF.ttf root/usr/share/fonts/noto/NotoSansSC-VF.ttf
licenses=root/usr/share/licenses/pinyin
install -Dm644 NotoSansSC-LICENSE "$licenses/NotoSansSC-LICENSE"
install -m644 cargo/registry/src/*/inputx-pinyin-1.4.0/LICENSE-{MIT,UNICODE,JIEBA,PYPINYIN} "$licenses/"
cat > "$licenses/NOTICE" <<'EOF'
Noto Sans SC (c) 2014-2021 Adobe, with Reserved Font Name 'Source'. SIL OFL 1.1.
https://github.com/notofonts/noto-cjk/tree/523d033d6cb47f4a80c58a35753646f5c3608a78

Inputx Pinyin 1.4.0 and its embedded core dictionary by GOLIA K.K.
https://docs.rs/crate/inputx-pinyin/1.4.0
Readings from Unihan (Unicode License v3), jieba and pypinyin (MIT).
Frequency scores derived by Inputx from the Leipzig Corpora Collection
(zho_wikipedia_2018_1M, zho_news_2020_100K) and SUBTLEX-CH-WF (Cai and Brysbaert),
CC BY 4.0 https://creativecommons.org/licenses/by/4.0/
EOF
