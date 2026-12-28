#!/bin/sh
set -eu
mkdir -p "$BINARIES_DIR/tools"
for tool in kmscube vulkaninfo; do
    if [ -f "$1/usr/bin/$tool" ]; then
        mv "$1/usr/bin/$tool" "$BINARIES_DIR/tools/"
    fi
    test -x "$BINARIES_DIR/tools/$tool"
done
rm -f "$1"/usr/lib/libstdc++.so.*-gdb.py
# Vulkan-Headers installs development generators alongside the runtime ICD directory.
rm -rf "$1/usr/share/vulkan/registry"
rm -f "$1/usr/bin/texturator"
