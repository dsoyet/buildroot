#!/bin/bash
set -euo pipefail
cd /storage/brhello
bash external/m51/prepare.sh
export PATH="$PWD/m51/tools:$PATH"
cd m51/chromium-159.0.8154.112
third_party/llvm-build/Release+Asserts/bin/clang --version
third_party/rust-toolchain/bin/rustc -V
third_party/ninja/ninja --version
third_party/ninja/ninja -C out/m51 -n chrome > ../plan.log
tail -1 ../plan.log
time third_party/ninja/ninja -C out/m51 -j"${BR_JOBS:-8}" chrome 2>&1 | tee ../compile.log
gn desc out/m51 //chrome:chrome_initial libs > ../libs.txt
gn desc out/m51 //chrome:chrome runtime_deps > ../runtime.txt
