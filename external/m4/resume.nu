let base = '/home/desktop'
require ((open --raw /proc/mounts) =~ ' /home/desktop ext4 ') 'home remount'
require ((open --raw /home/desktop/m3-project/sample.txt | str trim) == 'xzedzed') 'saved file'
require ((open /home/desktop/.config/zed/settings.json | get agent_servers."Codex ACP".command) == '/usr/bin/codex-acp') 'saved settings'
require ('/home/desktop/.codex' | path exists) 'Codex home'
require ('/home/desktop/.config/git/config' | path exists) 'Git user config'
^systemctl start niri
let niri = (^systemctl show -p MainPID --value niri)
let sock = $"NIRI_SOCKET=/run/user/1000/niri.wayland-1.($niri).sock"
mut started = false
for i in 1..60 {
    sleep 500ms
    if not ($"/run/user/1000/niri.wayland-1.($niri).sock" | path exists) { continue }
    let windows = (^systemd-run --quiet --pipe --wait --uid=desktop -E $sock /usr/bin/niri msg --json windows | from json)
    if ($windows | any {|w| $w.is_focused and $w.app_id == 'dev.zed.Zed' }) {
        let pid = ($windows | where is_focused | first | get pid)
        require ((open --raw $"/proc/($pid)/status") =~ 'Uid:\s+1000\s+1000\s+1000\s+1000\b') 'autostart Zed uid'
        ^systemd-run --quiet --pipe --wait --uid=desktop -E $sock /usr/bin/niri msg action close-window
        sleep 2sec
        require (not ($"/proc/($pid)" | path exists)) 'autostart Zed exited'
        $started = true
        break
    }
}
require ($started) 'Zed autostart'
^systemd-run --quiet --uid=desktop --unit=resume-zed -E XDG_RUNTIME_DIR=/run/user/1000 -E WAYLAND_DISPLAY=wayland-1 -E XKB_CONFIG_ROOT=/usr/share/xkb -E HOME=/home/desktop -E SHELL=/usr/bin/nu /usr/bin/zed /home/desktop/buildroot /home/desktop/buildroot/SPEC.md
let pid = (^systemctl show -p MainPID --value resume-zed | into int)
mut ready = false
for i in 1..60 {
    sleep 500ms
    let windows = (^systemd-run --quiet --pipe --wait --uid=desktop -E $sock /usr/bin/niri msg --json windows | from json)
    if ($windows | any {|w| $w.pid == $pid and $w.is_focused and ($w.title | str contains 'SPEC.md') and ($w.title | str contains 'buildroot') }) {
        print ($windows | to json -r)
        $ready = true
        break
    }
}
require $ready 'reopen buildroot'
print 'PERSISTENCE-PASS'
