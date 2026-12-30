#!/bin/bash
set -euo pipefail
# Git installs aliases for built-ins and optional Perl/Python integrations.
# Keep native subcommands, local transport and the HTTPS helpers.
printf '[core]\n    pager = cat\n' > "$1/etc/gitconfig"
gitdir="$1/usr/libexec/git-core"
find "$gitdir" -samefile "$1/usr/bin/git" -delete
rm -f "$gitdir"/git-{archimport,svn,instaweb,cvsserver,cvsexportcommit,p4,send-email,cvsimport,daemon,http-backend,imap-send,remote-ftp,remote-ftps,web--browse}
rm -f "$1"/usr/bin/{git-cvsserver,git-shell,wcurl,ssh-agent,ssh-add,ssh-copy-id,scp,sftp}
rm -f "$1"/etc/{pam.d/sshd,ssh/sshd_config,ssh/moduli}
rm -f "$1"/usr/libexec/{ssh-keysign,ssh-pkcs11-helper}
rm -rf "$1"/usr/share/{gitweb,perl5,git-core/templates/hooks}
rm -f "$1"/etc/ssl/misc/{CA.pl,tsget,tsget.pl}
# OpenSSL also enables an unrelated systemd report signing socket.
rm -f "$1"/usr/lib/systemd/{systemd-report-sign-plain,system/systemd-report-sign-plain.socket,system/systemd-report-sign-plain@.service}
if [[ ${2:-} = runtime-only ]]; then exit 0; fi
cd /storage/brhello
lock=997dea035caa1622fbe905434945039af640738c1216b4d6714f481fefa19061
if ! echo "$lock  m4/acp.lock" | sha256sum -c --status; then
    curl -fsSL --retry 3 https://raw.githubusercontent.com/zed-industries/codex-acp/v0.16.0/Cargo.lock -o m4/acp.lock
    echo "$lock  m4/acp.lock" | sha256sum -c -
fi
archive=m4/acp.tgz
hash=0a9ad6c31ec9b2b87dccb7e9da3faf5d387e74470d24dbced75a160ed7b22d06
if ! echo "$hash  $archive" | sha256sum -c --status; then
    curl -fsSL --retry 3 https://github.com/zed-industries/codex-acp/releases/download/v0.16.0/codex-acp-0.16.0-x86_64-unknown-linux-gnu.tar.gz -o "$archive.part"
    echo "$hash  $archive.part" | sha256sum -c -
    mv "$archive.part" "$archive"
fi
tar -xf "$archive" -C "$BASE_DIR" codex-acp codex-resources/bwrap
install -Dm755 m4/zed.bin "$1/usr/bin/zed"
install -Dm755 "$BASE_DIR/codex-acp" "$1/usr/bin/codex-acp"
install -Dm755 "$BASE_DIR/codex-resources/bwrap" "$1/usr/bin/codex-resources/bwrap"
install -Dm644 external/m4/defaults.nu "$1/usr/share/m4/defaults.nu"
sed -i '/^\[Unit\]/a RequiresMountsFor=/home/desktop' "$1/usr/lib/systemd/system/niri.service"
sed -i '/^ExecStart=/i Environment=LANG=C.UTF-8 SHELL=/usr/bin/nu\nExecStartPre=/usr/bin/nu -n /usr/share/m4/defaults.nu' "$1/usr/lib/systemd/system/niri.service"
sed -i '/^binds {/i spawn-at-startup "/usr/bin/zed"
/^binds {/a\    Mod+Z { spawn "/usr/bin/zed"; }\n    Alt+F2 { spawn "/usr/bin/zed"; }' "$1/etc/niri.kdl"
# The home volume is supplied by the operator. Never format it at boot.
sed -i '\|^LABEL=M4HOME |d' "$1/etc/fstab"
echo 'LABEL=M4HOME /home/desktop ext4 nosuid,nodev,nofail,x-systemd.device-timeout=3s 0 0' >> "$1/etc/fstab"
home_size=128M
if [[ $BASE_DIR == */m51 ]]; then home_size=2048M; fi
"$HOST_DIR/sbin/mke2fs" -q -F -t ext4 -L M4HOME -E root_owner=1000:1000 "$BINARIES_DIR/empty-home.ext4" "$home_size"
