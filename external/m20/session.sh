#!/bin/bash
# All M19 login and user-service paths already source this file as share.
set -euo pipefail
[[ $2 =~ ^[0-9a-f]{64}$ ]]
cd "${1:?missing staged root}"
test -x usr/libexec/m19
ln -s ../libexec/m19 usr/bin/sdk-init
printf '%s\n' "$2" >usr/lib/native-sdk.sha256
chmod 644 usr/lib/native-sdk.sha256
sdk=/home/share/.local/share/buildroot/sdk/$2
grep -q '^PATH=.*:/usr/bin$' etc/share.env
sed -i "/^PATH=/s|:/usr/bin$|:$sdk/usr/bin:/usr/bin|" etc/share.env
