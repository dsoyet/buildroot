let project = '/home/desktop/m3-project'
let file = $'($project)/sample.txt'
^systemd-run --quiet --pipe --wait --uid=desktop /usr/bin/nu -n -c 'mkdir /home/desktop/m3-project; "seed" | save /home/desktop/m3-project/sample.txt'
require ($env.LAST_EXIT_CODE == 0) 'create desktop project'
for phase in [EDIT READ] {
    let unit = $'zed-($phase)'
    ^systemd-run --quiet --uid=desktop --unit $unit -E XDG_RUNTIME_DIR=/run/user/1000 -E WAYLAND_DISPLAY=wayland-1 -E XKB_CONFIG_ROOT=/usr/share/xkb -E HOME=/home/desktop /usr/bin/zed $project $file
    sleep 1sec
    let pid = (^systemctl show -p MainPID --value $unit | into int)
    print $'Zed PID ($pid)'
    let niri = (^systemctl show -p MainPID --value niri)
    let sock = $"NIRI_SOCKET=/run/user/1000/niri.wayland-1.($niri).sock"
    mut ready = false
    for i in 1..90 {
        sleep 500ms
        if not ($"/proc/($pid)" | path exists) { break }
        let windows = (^systemd-run --quiet --pipe --wait --uid=desktop -E $sock /usr/bin/niri msg --json windows | from json)
        if ($windows | any {|w| $w.pid == $pid and $w.is_focused and $w.app_id == 'dev.zed.Zed' and ($w.title | str contains 'm3-project') and ($w.title | str contains 'sample.txt') }) {
            print ($windows | to json -r)
            $ready = true
            break
        }
    }
    sleep 2sec
    ^journalctl -b --no-pager -o cat -u $unit
    if not $ready {
        ^systemctl status $unit --no-pager
        if ($"/proc/($pid)/status" | path exists) {
            print (open --raw $"/proc/($pid)/status")
            print (open --raw $"/proc/($pid)/wchan")
        }
    }
    let logs = (open --raw /home/desktop/.local/share/zed/logs/Zed.log | split row '========== starting zed version' | last)
    print ($logs | lines | last 30 | str join (char nl))
    require $ready 'focused Zed document in Niri'
    require (($logs =~ 'Selected GPU .*Virtio-GPU Venus .*Vulkan') and ($logs | str contains 'Rendered first frame')) 'Venus presentation'
    let proc = (open --raw $"/proc/($pid)/status")
    require ($proc =~ 'Uid:\s+1000\s+1000\s+1000\s+1000\b') 'Zed uid'
    print ($proc | lines | where {|line| $line =~ '^(Uid|VmRSS):' } | str join (char nl))
    let maps = (open --raw $"/proc/($pid)/maps" | lines | parse -r ' (?P<path>/\S+\.so\S*)$' | get path | uniq | sort | str join ',')
    print ('ZedMapped: ' + $maps)
    require (($maps | str contains 'libwayland-client') and ($maps | str contains 'libvulkan_virtio')) 'Wayland and Venus'
    print $'($phase)-READY'
    let expected = if $phase == EDIT { 'zedzed' } else { 'xzedzed' }
    for i in 1..80 {
        sleep 250ms
        if ((open --raw $file | str trim) == $expected) { break }
    }
    print (open --raw $file)
    require ((open --raw $file | str trim) == $expected) 'saved contents'
    print $'($phase)-SAVED'
    for i in 1..40 {
        sleep 250ms
        if not ($"/proc/($pid)" | path exists) { break }
    }
    require (not ($"/proc/($pid)" | path exists)) 'Zed exited'
}
print 'ZED-PASS'
