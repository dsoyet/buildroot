^systemctl start niri
let niri = (^systemctl show -p MainPID --value niri)
let sock = $"NIRI_SOCKET=/run/user/1000/niri.wayland-1.($niri).sock"
mut ready = false
for i in 1..60 {
    sleep 500ms
    if not ($"/run/user/1000/niri.wayland-1.($niri).sock" | path exists) { continue }
    let wins = (^systemd-run --quiet --pipe --wait --uid=desktop -E $sock /usr/bin/niri msg --json windows | from json)
    if ($wins | any {|w| $w.app_id == 'dev.zed.Zed' }) { $ready = true; break }
}
require $ready 'Niri and Zed startup'
print 'SESSION-READY'
