# This file runs in build.sh's clean workspace.
mkdir -p m8 dl/{debian,extras}
ln -s "$ext/m8" m8/src
alsa=alsa-lib-1.2.16.1.tar.bz2
if [[ -f dl/extras/$alsa ]]; then ln -s "$base/dl/extras/$alsa" m8/; fi
bash "$ext/m8/build.sh" "$out"
if [[ ! -L m8/$alsa ]]; then cp "m8/$alsa" dl/extras/; fi
mkdir -p overlay/usr/{bin,lib,libexec}
cp -a m8/root/usr/lib/libasound.so.2 overlay/usr/lib/
sshdir=$out/build/openssh-10.6p2
install -m755 "$sshdir"/{sshd,ssh-keygen} overlay/usr/bin/
install -m755 "$sshdir"/{sshd-session,sshd-auth} overlay/usr/libexec/
if [[ $profile = zenbook ]]; then
    mkdir -p m10/graphics
    ln -s "$ext/m10" m10/src
    ln -s "$base/dl/debian" m10/graphics/pkgs
    bash "$ext/m10/graphics.sh" "$out"
    cp -a m10/graphics/root/usr/. linux/kernel-root/usr/. overlay/usr/
    cp -a inputs/firmware overlay/usr/lib/
    "$out/host/bin/x86_64-linux-gcc" -Wall -Wextra -Werror -Os -s -I"$ext/m8" \
        -Im8/sdk/usr/include -Lm8/sdk/usr/lib "$hw/audio.c" -lasound -lm -o overlay/usr/bin/audio
else
    cp m8/root/usr/bin/audio overlay/usr/bin/
fi
"$out/host/bin/x86_64-linux-strip" --strip-unneeded overlay/usr/bin/* overlay/usr/libexec/*
