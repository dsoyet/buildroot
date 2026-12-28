#!/bin/bash
set -eu
sdk=$PWD/m2-sdk
gcc=$PWD/output/build/host-gcc-final-15.3.0
target=x86_64-buildroot-linux-gnu
export CCACHE_DIR=$PWD/ccache
if [ ! -d "$sdk" ]; then
    cp -a m0-sdk "$sdk"
    "$sdk/relocate-sdk.sh"
fi
export PATH="$sdk/bin:$PATH"
mkdir -p m2-gcc
cd m2-gcc
if [ ! -f Makefile ]; then
    python3 - "$gcc" "$sdk" <<'PY'
import shlex, subprocess, sys
src, sdk = sys.argv[1:]
args = subprocess.check_output([src+'/build/config.status','--config'], text=True)
args = args.replace('/storage/brhello/output/host',sdk).replace('--enable-languages=c,lto','--enable-languages=c,c++,lto')
subprocess.run([src+'/configure', *shlex.split(args)],check=True)
PY
fi
make -j16 all-gcc all-target-libstdc++-v3
install gcc/cc1plus "$sdk/libexec/gcc/$target/15.3.0/"
install gcc/g++-cross "$sdk/bin/$target-g++.br_real"
ln -sf toolchain-wrapper "$sdk/bin/$target-g++"
ln -sf toolchain-wrapper "$sdk/bin/x86_64-linux-g++"
ln -sf "$target-g++.br_real" "$sdk/bin/x86_64-linux-g++.br_real"
make install-target-libstdc++-v3
cp -a "$sdk/$target/lib64/"libstdc++.so{,.6,.6.0.*[0-9]} "$sdk/$target/sysroot/usr/lib/"
echo '#include <iostream>
int main(){std::cout<<"C++";}' | x86_64-linux-g++ -x c++ - -o probe
touch "$sdk/.cxx-ready"
