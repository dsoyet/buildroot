#!/bin/bash
set -euo pipefail
m51/host/bin/x86_64-linux-gcc -Wall -Wextra -Werror -Os -s -Im8/sdk/usr/include -Lm8/sdk/usr/lib \
    m10/src/audio.c -lasound -lm -o m10/audio
