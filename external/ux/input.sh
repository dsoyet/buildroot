#!/bin/bash
# Test tools stay outside the image and are used only during acceptance.
set -euo pipefail
export ARCH=x86_64 CROSS_COMPILE="$PWD/m51/host/bin/x86_64-linux-"
kernel="$PWD/m10/kernel"
mkdir -p ux17/input
cd ux17/input
cp "$kernel/drivers/input/input-compat.h" ../
cp "$kernel/drivers/input/misc/uinput.c" "$kernel/include/uapi/linux/input-event-codes.h" .
echo 'obj-m := uinput.o' > Makefile
make -C "$kernel" M="$PWD" modules
"${CROSS_COMPILE}gcc" -Os -Wall -Werror -s ../src/keyboard.c -o keyboard
