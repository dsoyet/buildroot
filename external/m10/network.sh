#!/bin/bash
# Run as brhello from the existing M8 builder.
set -euo pipefail
test "$(id -u)" = 1000
out=${1:-$PWD/m51}
export PATH="$out/host/bin:$PATH"
sshdir=$out/build/openssh-10.6p2
wpa_config=${2:-}
mkdir -p m10/network
cd m10/network

source_package() {
    local pkg=$1 file=$2.tar.gz url=$3
    if ! test -f "$file"; then
        curl -fsSL --retry 3 "$url/$file" -o "$file.tmp"
        mv "$file.tmp" "$file"
    fi
    grep "  $file$" "../../buildroot-2026.11/package/$pkg/$pkg.hash" |
        sed 's/^sha256  //' | sha256sum -c -
    if ! test -d "$2"; then tar -xzf "$file"; fi
}

source_package libnl libnl-3.12.0 https://github.com/thom311/libnl/releases/download/libnl3_12_0
source_package wpa_supplicant wpa_supplicant-2.12 https://sources.buildroot.net/wpa_supplicant
nl=$PWD/libnl-3.12.0
(
    cd "$nl"
    if ! test -f Makefile; then
        CFLAGS=-Os ./configure --host=x86_64-linux --prefix=/usr \
            --disable-static --disable-cli --disable-unit-tests
    fi
    make -j4 lib/libnl-3.la lib/libnl-genl-3.la
)
(
    cd wpa_supplicant-2.12/wpa_supplicant
    if [[ -n $wpa_config ]]; then
        cp "$wpa_config" .config
    else
        cat > .config <<EOF
CONFIG_DRIVER_NL80211=y
CONFIG_LIBNL32=y
CONFIG_BACKEND=file
CONFIG_TLS=openssl
CONFIG_NO_CONFIG_WRITE=y
CONFIG_NO_CONFIG_BLOBS=y
CONFIG_NO_TKIP=y
CONFIG_NO_WPA_PASSPHRASE=y
EOF
    fi
    CC=x86_64-linux-gcc CFLAGS=-Os LIBNL_INC="$nl/include" LDFLAGS="-L$nl/lib/.libs" make -j4 wpa_supplicant
)
mkdir -p root/usr/{bin,lib,libexec}
install -m755 "$sshdir"/sshd wpa_supplicant-2.12/wpa_supplicant/wpa_supplicant root/usr/bin/
install -m755 "$sshdir"/{sshd-auth,sshd-session} root/usr/libexec/
install -m755 "$nl"/lib/.libs/{libnl-3,libnl-genl-3}.so.200 root/usr/lib/
x86_64-linux-strip --strip-unneeded root/usr/{bin/*,libexec/*,lib/*.so.200}

units=root/usr/lib/systemd/system
wants=root/etc/systemd/system/multi-user.target.wants
mkdir -p "$units" "$wants" root/etc/{ssh,systemd/network}
cat >root/etc/systemd/network/20-wlan.network <<'EOF'
[Match]
Name=wlan0

[Network]
DHCP=ipv4

[DHCPv4]
ClientIdentifier=mac
EOF

cat >"$units/wifi.service" <<'EOF'
[Unit]
Description=BE201 wireless connection
After=sys-subsystem-net-devices-wlan0.device
Wants=sys-subsystem-net-devices-wlan0.device
StartLimitIntervalSec=0

[Service]
ExecStart=/usr/bin/wpa_supplicant -q -Dnl80211 -i wlan0 -c /etc/wpa_supplicant.conf
Restart=always
RestartSec=3
CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_RAW
NoNewPrivileges=yes
EOF

cat >root/etc/ssh/sshd_config <<'EOF'
HostKey /etc/ssh/ssh_host_ed25519_key
AllowUsers root
AuthorizedKeysFile /etc/ssh/operator.pub
PermitRootLogin prohibit-password
AuthenticationMethods publickey
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM no
DisableForwarding yes
Subsystem sftp internal-sftp
EOF

cat >"$units/sshd.service" <<'EOF'
[Unit]
Description=OpenSSH management
After=network.target

[Service]
ExecStart=/usr/bin/sshd -D -e
Restart=on-failure
RestartSec=3
EOF
for unit in wifi sshd; do
    ln -sfn /usr/lib/systemd/system/"$unit.service" "$wants/"
done
