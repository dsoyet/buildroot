mkdir /tmp/tools
^mount -t ext2 -o ro /dev/vdc /tmp/tools
require ($env.LAST_EXIT_CODE == 0) 'tools disk'
^/tmp/tools/draw --list
^/tmp/tools/draw 0
require ($env.LAST_EXIT_CODE == 0) 'offscreen draw'
require ((^/tmp/tools/draw 9999 | complete).exit_code == 2) 'invalid device'
^niri validate --config /etc/niri.kdl
require ($env.LAST_EXIT_CODE == 0) 'Niri config'
def status [] {
    ^journalctl -b --no-pager -o cat -u niri -u test-egl -u test-vk -u systemd-logind
}
def start-session [] {
    ^systemctl start niri
    for i in 1..60 {
        if ("/run/user/1000/wayland-1" | path exists) { break }
        sleep 250ms
    }
    status
    ^loginctl list-sessions --no-legend
    ^loginctl show-seat seat0 -p ActiveSession
    require (("/run/user/1000/wayland-1" | path exists) and ((^systemctl is-active niri) == 'active')) 'session'
    let pid = (^systemctl show -p MainPID --value niri | into int)
    let proc = (open --raw $"/proc/($pid)/status")
    print ($proc | lines | where {|line| $line =~ '^(Uid|VmRSS):' } | str join (char nl))
    require ($proc =~ 'Uid:\s+1000\s+1000\s+1000\s+1000\b') 'session uid'
    print (open --raw /proc/meminfo | lines | first 3 | str join (char nl))
    print ('NiriMapped: ' + (open --raw $"/proc/($pid)/maps" | lines | parse -r ' (?P<path>/\S+\.so\S*)$' | get path | uniq | sort | str join ','))
}
def client [unit:string, arg:string, tag:string] {
    # Mesa's sw WSI transfers the Venus image via wl_shm. Keep rendering on the selected GPU.
    let opts = if $unit == 'test-vk' { ['-E' 'WAYLAND_DEBUG=client' '-E' 'MESA_VK_WSI_DEBUG=sw'] } else { [] }
    ^systemd-run --quiet --uid=desktop --unit $unit -E XDG_RUNTIME_DIR=/run/user/1000 -E WAYLAND_DISPLAY=wayland-1 ...$opts /tmp/tools/window $arg
    for i in 1..80 {
        let log = (^journalctl -b --no-pager -o cat -u $unit)
        if ($log | str contains $tag) { print $log; return }
        if ((^systemctl is-active $unit) == 'failed') { break }
        sleep 250ms
    }
    status
    error make {msg: $tag}
}
def layout [phase:string] {
    let pid = (^systemctl show -p MainPID --value niri)
    let sock = $"NIRI_SOCKET=/run/user/1000/niri.wayland-1.($pid).sock"
    let windows = (^systemd-run --quiet --pipe --wait --uid=desktop -E $sock /usr/bin/niri msg --json windows)
    print $'LAYOUT ($phase) ($windows)'
}
start-session
client test-egl egl 'PRESENTED EGL'
print 'INPUT-READY'
sleep 3sec
status
client test-vk '0' 'PRESENTED Vulkan'
layout initial
print 'LEFT-READY'
sleep 2sec
layout left
print 'MOVE-READY'
sleep 2sec
layout moved
print 'CLOSE-READY'
sleep 2sec
layout closed
status
print 'LAST-READY'
sleep 2sec
status
print 'QUIT-READY'
sleep 2sec
status
require (((^systemctl is-active niri | complete).stdout | str trim) == 'inactive') 'clean exit'
start-session
^systemctl stop niri
require ((^systemctl --failed --no-legend --plain | str trim) == '') 'failed units'
print 'DESKTOP-END'
