#!/bin/bash
# Run only against a freshly extracted public M17 tree and an empty staging /data.
set -euo pipefail
root=${1:?root}
data=${2:?data}
profile=${3:?profile}
apps=$(dirname "$0")/../apps
[[ $profile = ux || $profile = qemu ]]
[[ $(realpath "$root") != / && ! -e $data/desktop && ! -L $data/desktop ]]
grep -q '^desktop:x:1000:1000:.*:/home/desktop:/usr/bin/nu$' "$root/etc/passwd"

user=$data/desktop
bin=$user/cargo/bin
mkdir -p "$bin" "$user"/{cache,src}
chmod 700 "$user"
# First installation from accepted binaries does not forge Cargo metadata.
for app in nu niri zed player pinyin codex-acp codex-resources; do
    mv "$root/usr/bin/$app" "$bin/"
done
for app in files panel terminal; do
    install -m755 "$apps/bin/$app" "$bin/"
    rm "$root/usr/bin/$app"
done
# Device login uses the same Codex core as ACP 0.16.0. Keep ACP's own bwrap.
cli=codex-x86_64-unknown-linux-musl
archive=$apps/../codex-0.137.0.tar.gz
hash=d96e88313b95597e9cbb8704f6db16dbb81c07142b08cfb628479ab433696931
if ! echo "$hash  $archive" | sha256sum -c --status; then
    curl -fsSL --retry 3 "https://github.com/openai/codex/releases/download/rust-v0.137.0/$cli.tar.gz" -o "$archive.part"
    echo "$hash  $archive.part" | sha256sum -c -
    mv "$archive.part" "$archive"
fi
tar -xOf "$archive" "$cli" >"$bin/codex"
chmod 755 "$bin/codex"
cp -a "$apps/src"/{files,panel,terminal,hal} "$user/src/"
rm -f "$user/src/panel/control.rs"
if [[ $(id -u) = 0 ]]; then
    chown -hR 1000:1000 "$user"
else
    test "$(id -u):$(id -g)" = 1000:1000
fi

cd "$root"
# Zed detects the shell language by executable name, independently of passwd.
cat >etc/desktop.env <<'EOF'
PATH=/data/desktop/cargo/bin:/usr/bin
CARGO_HOME=/data/desktop/cargo
CARGO_TARGET_DIR=/data/desktop/cache/target
SHELL=/data/desktop/cargo/bin/nu
LANG=C.UTF-8
EOF
# An explicit UID gate also protects accidental invocation by a privileged caller.
cat >usr/bin/desktop-shell <<'EOF'
#!/bin/sh
while read -r field real effective rest <&3; do
    if [ "$field" = Uid: ]; then
        [ "$real:$effective" = 1000:1000 ] || exit 1
        exec 3<&-
        set -a
        . /etc/desktop.env
        set +a
        if [ -x "$SHELL" ]; then
            exec "$SHELL" "$@"
        fi
        export SHELL=/bin/sh PATH=/usr/bin
        exec /bin/sh "$@"
    fi
done 3</proc/self/status
exit 1
EOF
chmod 755 usr/bin/desktop-shell
sed -i '/^desktop:/s|/usr/bin/nu$|/usr/bin/desktop-shell|' etc/passwd
printf '%s\n' /bin/sh /usr/bin/desktop-shell >etc/shells

# Codex can run /bin/sh -lc. Buildroot's profile drops Cargo's bin directory
# and invokes id, which is absent from this BusyBox configuration.
cat >etc/profile.new <<'EOF'
export PATH=/usr/bin
while read -r field real effective rest; do
    [ "$field" = Uid: ] || continue
    if [ "$real:$effective" = 1000:1000 ] && [ -d /data/desktop/cargo/bin ]; then
        PATH=/data/desktop/cargo/bin:/usr/bin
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

# System hardware controls stay independent of Nu, including the brightness keys.
printf '%s\n' '#!/bin/sh' 'exec /usr/bin/power brightness "$@"' >usr/bin/brightness
sed -i -E '/chromium/d; s#/usr/bin/(files|zed|panel|terminal|pinyin)"#/data/desktop/cargo/bin/\1"#g' etc/niri.kdl
sed -i '/<application .*executable="chromium\|<application .*executable="chrome"/,/<\/application>/d' usr/share/drirc.d/00-mesa-defaults.conf
if [[ $profile = qemu ]]; then
    sed -i '/^output "eDP-1"/d; /brightness/d; /power-idle/d' etc/niri.kdl
fi

# Match the M4 ACP defaults without requiring Nu or overwriting a user's settings.
rm usr/share/m4/defaults.nu
cat >usr/share/m4/defaults.sh <<'EOF'
#!/bin/sh
set -eC
dir=$HOME/.config/zed
mkdir -p "$dir"
if [ ! -e "$dir/settings.json" ]; then
    cat >"$dir/settings.json" <<'JSON'
{
  "disable_ai": false, "auto_update": false, "enable_language_server": false,
  "telemetry": {"metrics": false, "diagnostics": false},
  "terminal": {"shell": {"program": "/data/desktop/cargo/bin/nu"}},
  "agent_servers": {"Codex ACP": {"type": "custom", "command": "/data/desktop/cargo/bin/codex-acp", "args": [], "env": {}}}
}
JSON
fi
if [ ! -e "$dir/keymap.json" ]; then
    cat >"$dir/keymap.json" <<'JSON'
[{"context":"Workspace","bindings":{"ctrl-alt-c":["agent::NewExternalAgentThread",{"agent":"Codex ACP"}]}}]
JSON
fi
EOF
units=usr/lib/systemd/system
# Trigger the optional session from the render node. Neither a missing GPU nor
# the absence of a data disk should hold up the maintenance environment.
rm -f usr/lib/udev/rules.d/79-xe.rules
cat >usr/lib/udev/rules.d/79-m18.rules <<'EOF'
SUBSYSTEM=="drm", KERNEL=="renderD128", TAG+="systemd", ENV{SYSTEMD_WANTS}+="niri.service"
EOF
sed -i '/^\[Unit\]/a After=data.mount\nConditionPathIsMountPoint=/data\nConditionFileIsExecutable=/data/desktop/cargo/bin/niri' \
    "$units"/{niri,desktop-bus}.service
sed -i '/^Requires=dev-dri-renderD128.device$/d
    /^Environment=LANG=/c EnvironmentFile=/etc/desktop.env
    /^ExecStartPre=/c ExecStartPre=/bin/sh /usr/share/m4/defaults.sh
    s|^ExecStart=/usr/bin/niri |ExecStart=/data/desktop/cargo/bin/niri |' "$units/niri.service"
grep -qx User=desktop "$units/niri.service"
