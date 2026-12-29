# Only added to the disposable VM after Niri and Zed start.
let restore = M51_RESTORE
let core = M51_CORE
def browser-windows [socket: string] {
    ^systemd-run --quiet --pipe --wait --uid=desktop -E $socket /usr/bin/niri msg --json windows | from json
}
let ports = (glob /dev/vport*p1)
require (($ports | length) == 1) 'unique CDP port'
let port = $ports.0
$"z ($port) 0600 desktop desktop -" | ^systemd-tmpfiles --create -
require ($env.LAST_EXIT_CODE == 0) 'CDP port permissions'
'<!DOCTYPE html><meta charset="utf-8"><title>M51</title><body></body>' | save -f /tmp/m51.html
let launch = (date now | into int)
^systemd-run --quiet --uid=desktop --unit=m51-browser -E XDG_RUNTIME_DIR=/run/user/1000 -E WAYLAND_DISPLAY=wayland-1 -E XKB_CONFIG_ROOT=/usr/share/xkb -E $"CDP_PORT=($port)" -E HOME=/home/desktop -E LANG=C.UTF-8 /bin/sh -c 'exec 3<>"$CDP_PORT" 4>&3; exec /usr/bin/chromium --remote-debugging-pipe --enable-automation --user-data-dir=/home/desktop/.config/m51-test --no-first-run about:blank'
let browser = (^systemctl show -p MainPID --value m51-browser | into int)
mut visible = false
for i in 1..200 {
    sleep 200ms
    if not ($"/proc/($browser)" | path exists) { break }
    let wins = (browser-windows $sock)
    if ($wins | any {|w| $w.pid == $browser and $w.is_focused }) {
        print $'BROWSER-START-MS ((((date now | into int) - $launch) // 1000000))'
        print ($wins | to json -r)
        $visible = true
        break
    }
}
if not $visible { ^journalctl -u m51-browser -o cat --no-pager -n 250 }
require $visible 'Wayland Chromium window'
sample-browser $browser blank
print 'BROWSER-READY'
mut resized = false
for i in 1..720 {
    if not ($"/proc/($browser)" | path exists) { break }
    sleep 500ms
    if $core or $restore or $resized { continue }
    let wins = (browser-windows $sock)
    if ($wins | any {|w| $w.pid == $browser and ($w.title | str contains 'M51-DIAG') }) {
        sample-browser $browser diagnostic
        $resized = true
        continue
    }
    if ($wins | any {|w| $w.pid == $browser and $w.is_focused and ($w.title | str contains 'M51-GPU') }) {
        sleep 1sec
        ^systemd-run --quiet --pipe --wait --uid=desktop -E $sock /usr/bin/niri msg action set-column-width '+100'
        require ($env.LAST_EXIT_CODE == 0) 'Niri resize'
        sample-browser $browser gpu
        $resized = true
    }
}
require (not ($"/proc/($browser)" | path exists)) 'Chromium exit'
^journalctl -u m51-browser -o cat --no-pager | lines | first 180 | str join (char nl) | print
sleep 1sec
print ''
sample-browser $browser exit
if not $core { require ((open --raw /home/desktop/Downloads/m51.txt) == 'M51 browser download') 'download contents' }
^sync
print 'BROWSER-EXIT'

if $restore {
    # Exercise the normal shortcut and default profile independently of CDP.
    print 'SHORTCUT-READY'
    mut shortcut = 0
    for i in 1..80 {
        sleep 500ms
        let wins = (browser-windows $sock)
        for win in ($wins | where is_focused) {
            if (^readlink $"/proc/($win.pid)/exe" | str trim) == '/usr/lib/chromium/chrome' {
                $shortcut = $win.pid
                break
            }
        }
        if $shortcut > 0 { break }
    }
    if $shortcut == 0 { print (browser-windows $sock | to json -r); ^journalctl -u niri -o cat -n 25 --no-pager }
    require ($shortcut > 0) 'Alt+F3 launch'
    sleep 2sec
    print (browser-windows $sock | to json -r)
    let flags = (open --raw $"/proc/($shortcut)/cmdline" | ^tr '\0' '\n')
    require ($flags !~ '--(remote-debugging|no-sandbox|disable-gpu|ignore-certificate-errors)') 'normal browser flags'
    require ((open --raw $"/proc/($shortcut)/status") =~ 'Uid:\s+1000\s+1000\s+1000\s+1000\b') 'shortcut UID'
    ^systemd-run --quiet --pipe --wait --uid=desktop -E $sock /usr/bin/niri msg action close-window
    for i in 1..30 {
        if not ($"/proc/($shortcut)" | path exists) { break }
        sleep 500ms
    }
    require (not ($"/proc/($shortcut)" | path exists)) 'normal browser exit'
    sleep 1sec
    require (not (ps | any {|p| $p.name =~ '^chrom' })) 'no browser respawn'
    print 'SHORTCUT-PASS'
}
