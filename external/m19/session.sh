#!/bin/bash
# Called inside the staged root as the unprivileged builder.
set -euo pipefail
units=usr/lib/systemd/system
sed -i 's/^desktop:/share:/' etc/{passwd,group,shadow}
sed -i '/^share:/s|:/home/desktop:/usr/bin/nu$|:/home/share:/usr/bin/desktop-shell|' etc/passwd
grep -q '^share:x:1000:1000:.*:/home/share:/usr/bin/desktop-shell$' etc/passwd
grep -q '^share:x:1000:' etc/group
grep -q '^share:' etc/shadow
sed -i -E 's/^(User|SocketUser|SocketGroup)=desktop$/\1=share/' \
    "$units"/{niri,desktop-bus,power-low,playback-init}.service \
    "$units"/{ux-release,power-inhibit,panel}.socket
sed -i 's/OWNER="desktop"/OWNER="share"/g' usr/lib/udev/rules.d/80-playback.rules
printf '%s\n' /bin/sh /usr/bin/desktop-shell >etc/shells
cat >etc/share.env <<'EOF'
HOME=/home/share
PATH=/home/share/.cargo/bin:/home/share/.local/bin:/home/share/.local/share/mise/shims:/usr/bin
SHELL=/home/share/.cargo/bin/nu
LANG=C.UTF-8
EOF

# The unmounted placeholder is root-only. Set ownership on the mounted root
# only, and create all nested paths after dropping privilege.
echo 'd /home/share 0700 share share -' >usr/lib/desktop-storage.conf
cat >"$units/desktop-storage.service" <<'EOF'
[Unit]
Description=Prepare the share home directory
Wants=home-share.mount
After=home-share.mount
Before=systemd-user-sessions.service
ConditionPathIsMountPoint=/home/share

[Service]
Type=oneshot
RemainAfterExit=yes
User=share
UMask=0077
ExecStartPre=+/usr/bin/systemd-tmpfiles --create /usr/lib/desktop-storage.conf
ExecStart=/usr/bin/mkdir -p /home/share/.cargo /home/share/.ssh /home/share/.config /home/share/.local/bin /home/share/.codex /home/share/.cache /home/share/src /home/share/files
EOF
if [[ $1 = ux ]]; then
    # PARTUUID survives a reformat. Never give the legacy system tree to share.
    sed -i '/^ExecStartPre=/i ExecStartPre=+/bin/sh -ec "test ! -e /home/share/.m18-recovery && test ! -e /home/share/etc/os-release && test ! -e /home/share/desktop/cargo"' \
        "$units/desktop-storage.service"
fi
mkdir -p "$units"/{multi-user.target.wants,user@1000.service.d}
ln -s ../desktop-storage.service "$units/multi-user.target.wants/"
cat >"$units/user@1000.service.d/20-share.conf" <<'EOF'
[Unit]
Requires=desktop-storage.service
After=desktop-storage.service
ConditionPathIsMountPoint=/home/share

[Service]
EnvironmentFile=/etc/share.env
EOF
ln -s ../user@.service "$units/multi-user.target.wants/user@1000.service"

# systemd --user resets PATH after reading the manager service environment.
generator=usr/lib/systemd/user-environment-generators/20-share
cat >"$generator" <<'EOF'
#!/bin/sh
while read -r field real effective rest; do
    [ "$field" = Uid: ] || continue
    if [ "$real:$effective" = 1000:1000 ]; then
        /usr/bin/cat /etc/share.env
    fi
    exit 0
done </proc/self/status
EOF
chmod 755 "$generator"

# Keep both login shells and commands started via sh -lc on the correct PATH.
# Root and the no-disk fallback have no dependency on user-controlled files.
cat >etc/profile.new <<'EOF'
export PATH=/usr/bin
while read -r field real effective rest; do
    [ "$field" = Uid: ] || continue
    if [ "$real:$effective" = 1000:1000 ] && [ -w /home/share ]; then
        set -a
        . /etc/share.env
        set +a
        [ -x "$SHELL" ] || export SHELL=/bin/sh
    fi
    if [ "$PS1" ]; then
        if [ "$effective" = 0 ]; then PS1='# '; else PS1='$ '; fi
    fi
    break
done </proc/self/status
unset field real effective rest

EOF
sed -n '/^export EDITOR/,$p' etc/profile >>etc/profile.new
mv etc/profile.new etc/profile
cat >usr/bin/desktop-shell <<'EOF'
#!/bin/sh
while read -r field real effective rest <&3; do
    [ "$field" = Uid: ] || continue
    [ "$real:$effective" = 1000:1000 ] || exit 1
    exec 3<&-
    if [ -w /home/share ]; then
        set -a
        . /etc/share.env
        set +a
        cd "$HOME" || exit 1
        [ ! -x "$SHELL" ] || exec "$SHELL" "$@"
    else
        export HOME=/run/desktop-maintenance PATH=/usr/bin
        [ -d "$HOME" ] || export HOME=/
        cd "$HOME" || exit 1
    fi
    export SHELL=/bin/sh
    exec /bin/sh "$@"
done 3</proc/self/status
exit 1
EOF
chmod 755 usr/bin/desktop-shell
if [[ $1 = ux ]]; then
    sed -i 's/^User=desktop$/User=share/
        /^\[Unit\]/a Wants=desktop-storage.service\nAfter=desktop-storage.service
        /^Environment=HOME=/c RuntimeDirectory=desktop-maintenance\nRuntimeDirectoryMode=0700
        /^ExecStart=/c ExecStart=/usr/bin/desktop-shell' etc/systemd/system/getty@tty3.service
else
    sed -i '/^\[Unit\]/a After=desktop-storage.service' etc/systemd/system/serial-getty@ttyS0.service
fi

# Install a default only on first launch. No startup scripts run from the
# persistent disk until the session has switched to the share account.
printf '%s\n' '#!/bin/sh' 'exec /usr/bin/power brightness "$@"' >usr/bin/brightness
sed -i -E '/chromium/d
    s|^spawn-at-startup "/usr/bin/zed"|spawn-at-startup "/usr/bin/terminal"|
    /\/usr\/bin\/zed/d
    s#/usr/bin/(files|panel|terminal|pinyin)"#/home/share/.cargo/bin/\1"#g' etc/niri.kdl
if [[ $1 = qemu ]]; then
    sed -i '/^output "eDP-1"/d; /brightness/d; /power-idle/d' etc/niri.kdl
fi
mkdir -p usr/libexec
cat >usr/libexec/desktop-session <<'EOF'
#!/bin/sh
set -eC
config=$HOME/.config/niri/config.kdl
if [ ! -e "$config" ]; then
    mkdir -p "$HOME/.config/niri"
    cat /etc/niri.kdl >"$config"
fi
[ -x "$SHELL" ] || export SHELL=/bin/sh
exec "$HOME/.cargo/bin/niri" --config "$config"
EOF
chmod 755 usr/libexec/desktop-session
rm -f usr/lib/udev/rules.d/79-xe.rules
cat >usr/lib/udev/rules.d/79-m19.rules <<'EOF'
SUBSYSTEM=="drm", KERNEL=="renderD128", TAG+="systemd", ENV{SYSTEMD_WANTS}+="niri.service"
EOF
sed -i '/^\[Unit\]/a Requires=desktop-storage.service\nAfter=desktop-storage.service\nConditionPathIsMountPoint=/home/share\nConditionFileIsExecutable=/home/share/.cargo/bin/niri
    /^\[Service\]/a EnvironmentFile=/etc/share.env\nWorkingDirectory=/home/share' \
    "$units"/{niri,desktop-bus}.service
sed -i '/^Requires=dev-dri-renderD128.device$/d
    /^RequiresMountsFor=/d
    /^Environment=LANG=/d
    /^ExecStartPre=/d
    /^ExecStart=/c ExecStart=/usr/libexec/desktop-session' "$units/niri.service"
for unit in niri desktop-bus; do
    grep -qx User=share "$units/$unit.service"
done
