# Loaded from a temporary read-only virtio disk by the serial login shell.
$env.SYSTEMD_PAGER = ''
$env.SYSTEMD_COLORS = '0'
def require [ok: bool, what: string] {
    if not $ok { error make {msg: $what} }
}
require ($nu.is-interactive and $nu.is-login) 'interactive login'
require ($nu.current-exe == '/usr/bin/nu') 'login executable'
require ($env.LANG == 'C.UTF-8') 'login environment'
require ((open --raw /proc/1/comm | str trim) == 'systemd') 'PID 1'
require ((ps | where pid == 1 | length) == 1) 'process query'
let value = ([{n: 1} {n: 2}] | get n | math sum)
require ($value == 3) 'pipeline'
'你好，Nushell' | save -f /tmp/utf8.txt
require ((open --raw /tmp/utf8.txt) == '你好，Nushell') 'UTF-8'
rm /tmp/utf8.txt
require ((which hello | first | get path | path expand) == '/usr/bin/hello') 'hello path'
let message = (^hello)
require ($message == 'Hello, Buildroot!') 'hello output'
print $message
require ((^systemctl is-system-running --wait) == 'running') 'system state'
^systemctl list-units --state=running --type=service --no-legend --plain
let failed = (^systemctl --failed --no-legend --plain)
print $failed
require (($failed | str trim) == '') 'failed units'
let units = [systemd-journald systemd-udevd systemd-networkd systemd-resolved dbus]
for unit in $units {
    require ((^systemctl is-active $unit) == 'active') $unit
}
let pids = ($units | each {|unit| ^systemctl show -p MainPID --value $unit | into int })
let libraries = ($pids | append [1 $nu.pid] | each {|pid|
    open --raw $"/proc/($pid)/maps" | lines | parse -r ' (?P<path>/\S+\.so\S*)$' | get path
} | flatten | uniq | sort)
print ('Mapped: ' + ($libraries | str join ','))
require (($libraries | length) > 0) 'loaded libraries'
^udevadm info --query=property --name=/dev/vda
require ($env.LAST_EXIT_CODE == 0) 'udev'
^systemd-cat -t m1 /usr/bin/hello
^journalctl --sync
require ((^journalctl -b -t m1 -o cat --no-pager) == 'Hello, Buildroot!') 'journal'
let net = (^networkctl status eth0 --no-pager --full)
print $net
require (($net =~ '10\.0\.2\.15') and ($net =~ 'DHCP') and ($net =~ 'Gateway:.*10\.0\.2\.2')) 'DHCP route'
require ((open --raw /proc/net/route) =~ 'eth0\s+00000000\s+0202000A') 'IPv4 default route'
^resolvectl query -4 example.com
require ($env.LAST_EXIT_CODE == 0) 'DNS network'
print (open --raw /proc/meminfo | lines | first 3 | str join (char nl))
for shell in [/bin/sh /bin/ash] {
    let identity = (^systemd-run --quiet --pipe --wait --uid=nobody $shell -c 'test "$(hello)" = "Hello, Buildroot!" && exec /usr/bin/nu -n -c "open --raw /proc/self/status"' | complete)
    require ($identity.exit_code == 0 and $identity.stdout =~ 'Uid:\s+65534\s+65534\s+65534\s+65534\b') $shell
}
print 'M1-PASS'
