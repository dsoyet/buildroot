# Serial-only commands on a disposable snapshot. The normal image has no CDP port.
$env.SYSTEMD_PAGER = ''
$env.SYSTEMD_COLORS = '0'
def windows [socket: string] {
    ^systemd-run --quiet --pipe --wait --uid=desktop -E $socket /usr/bin/niri msg --json windows
}
def require [ok: bool, what: string] {
    if not $ok { error make {msg: $what} }
}
print (open --raw /proc/meminfo | lines | first 3 | str join (char nl))
^systemd-run --quiet --wait --pipe --uid=desktop /bin/sh -c 'mkdir /tmp/f /tmp/g; touch /tmp/a /tmp/f/中文'
'<!DOCTYPE html><meta charset=utf-8><input id=t autofocus><input type=file id=f>' | save /tmp/m8.html
'<!DOCTYPE html><meta charset=utf-8><title>Local</title>' | save /tmp/你好.html
# SESSION
let port = (glob /dev/vport*p1 | first)
$"z ($port) 0600 desktop desktop -" | ^systemd-tmpfiles --create -
mut browser = 0
loop {
    print 'M8-READY'
    let op = (^/bin/sh -c 'IFS= read -r cmd; echo "$cmd"' | str trim)
    print 'M8-RESULT'
    match $op {
        w => { print (windows $sock | from json | to json -r) }
        files => {
            print (glob '/tmp/[fg]/*' | sort | to json -r)
        }
        rank => { try { print (open --raw /home/desktop/.local/share/pinyin/ranking.tsv) } }
        edit => { print (open --raw /tmp/a) }
        term => { try { print (open --raw /tmp/t) } }
        save => { try { print (open --raw /tmp/s) } }
        logs => {
            ^journalctl -b -o cat --no-pager -n 70
            try { print (open --raw /home/desktop/.local/share/zed/logs/Zed.log | lines | last 10 | str join (char nl)) }
        }
        browser => {
            ^systemd-run --quiet --uid=desktop --unit=m51-browser -E XDG_RUNTIME_DIR=/run/user/1000 -E WAYLAND_DISPLAY=wayland-1 -E DBUS_SESSION_BUS_ADDRESS=unix:path=/run/desktop-bus/bus -E XKB_CONFIG_ROOT=/usr/share/xkb -E $"CDP_PORT=($port)" -E HOME=/home/desktop -E LANG=C.UTF-8 /bin/sh -c 'env > /home/desktop/launch.env; exec 3<>"$CDP_PORT" 4>&3; exec /usr/bin/chromium --remote-debugging-pipe --enable-automation --user-data-dir=/home/desktop/.config/m8-test --no-first-run file:///tmp/m8.html'
            $browser = (^systemctl show -p MainPID --value m51-browser | into int)
            let pid = $browser
            for i in 1..80 {
                sleep 250ms
                if not ($"/proc/($browser)" | path exists) { break }
                if (windows $sock | from json | any {|w| $w.pid == $pid and $w.is_focused }) {
                    print 'BROWSER-VISIBLE'
                    break
                }
            }
            ^journalctl -u m51-browser -o cat --no-pager -n 16
        }
        sample => {
            let display = (open --raw /home/desktop/launch.env | lines | where {|line|
                $line =~ '^(DISPLAY|WAYLAND_DISPLAY|XDG_RUNTIME_DIR|MESA_VK_WSI_DEBUG|LIBGL_ALWAYS_SOFTWARE)='
            })
            print ('LAUNCH ' + ($display | to json -r))
            sample-browser $browser desktop
        }
        off => { ^systemctl poweroff; break }
        _ => {
            if ($op | str starts-with 'audio ') {
                ^systemd-run --quiet --pipe --wait --uid=desktop /usr/bin/audio ($op | split row ' ' | last)
                if $env.LAST_EXIT_CODE != 0 { print 'AUDIO-ERROR' }
            }
        }
    }
}
