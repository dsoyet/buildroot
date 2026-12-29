#!/bin/bash
# Clone the completed Ninja tree once. Keep M5.1 and M5.2 outputs untouched.
set -euo pipefail
cd /storage/brhello
export PATH="$PWD/m51/tools:$PATH"
if ! test -d desktop/chromium; then
    cp -a m51/chromium-159.0.8154.112 desktop/chromium.tmp
    mv -T desktop/chromium.tmp desktop/chromium
fi
cd desktop/chromium
sha256sum -c - <<'EOF'
2a585ee0d898b23218933f253fcd25f1910466e1b53921ac36c695dfdf00db9e  DEPS
EOF
# The playback-only libasound intentionally omits the sequencer and hwdep.
for change in ../src/{venus-canvas,playback}.patch; do
    if ! patch -p1 --force --fuzz=0 --dry-run -R < "$change" >/dev/null 2>&1; then
        patch -p1 --forward --batch --fuzz=0 < "$change"
    fi
done
sed 's/^use_alsa = false$/use_alsa = true/' ../src/args.gn > ../args.gn
if ! cmp -s ../args.gn out/m51/args.gn; then
    cp ../args.gn out/m51/
    gn gen out/m51 --fail-on-unused-args
fi
third_party/ninja/ninja -C out/m51 -j12 chrome 2>&1 | tee ../compile.log
gn args out/m51 --list --short > ../effective-args.txt
gn desc out/m51 //chrome:chrome deps --all > ../deps.txt
gn desc out/m51 //chrome:chrome_initial libs > ../libs.txt
gn desc out/m51 //chrome:chrome runtime_deps > ../runtime.txt
