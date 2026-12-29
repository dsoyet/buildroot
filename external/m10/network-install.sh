#!/bin/bash
# Run on the Live ISO only. Never export credentials to the controller or builder.
set +x
set -euo pipefail
umask 077
root=${1:?}
operator=${2:?}
uuid=$(nmcli -g GENERAL.CON-UUID device show wlo1)
test "$(nmcli -g 802-11-wireless-security.key-mgmt connection show uuid "$uuid")" = wpa-psk
ssid=$(nmcli -e no -g 802-11-wireless.ssid connection show uuid "$uuid")
secret=$(nmcli -e no -s -g 802-11-wireless-security.psk connection show uuid "$uuid")
if [[ $secret =~ ^[[:xdigit:]]{64}$ ]]; then
    psk=$secret
else
    psk=$(printf '%s\n' "$secret" | wpa_passphrase "$ssid" | sed -n 's/^[[:space:]]*psk=//p')
fi
unset secret
[[ $psk =~ ^[[:xdigit:]]{64}$ ]]
ssid_hex=$(printf %s "$ssid" | od -An -tx1 -v | tr -d ' \n')
[[ $ssid_hex =~ ^[[:xdigit:]]{2,64}$ ]]
tmp=$(mktemp "$root/etc/.wpa.XXXXXX")
trap 'rm -f "$tmp"' EXIT
cat >"$tmp" <<EOF
network={
    ssid=$ssid_hex
    key_mgmt=WPA-PSK
    psk=$psk
}
EOF
mv -f "$tmp" "$root/etc/wpa_supplicant.conf"
test "$(stat -c '%u:%a' "$root/etc/wpa_supplicant.conf")" = 0:600
install -m600 "$operator" "$root/etc/ssh/operator.pub"
key=$root/etc/ssh/ssh_host_ed25519_key
if ! test -s "$key"; then
    ssh-keygen -q -t ed25519 -N '' -C buildroot -f "$key"
fi
ssh-keygen -lf "$key.pub"
