# The test disk is always a new copy of empty-home.ext4.
def cpu [] { open --raw /proc/stat | lines | first | split row ' ' | where {|x| $x != ''} | skip 1 | each {into int} }
let ticks = (cpu)
sleep 3sec
let after = (cpu)
print $'Idle busy percent: ((100 * (1 - (($after.3 - $ticks.3) / (($after | math sum) - ($ticks | math sum))))) | math round --precision 2)'
print (open --raw /proc/meminfo | lines | first 3 | str join (char nl))
print (ps | select pid name | to json -r)
print (date now)
require (((((date now | into int) // 1000000000) - HOST_EPOCH) | math abs) < 300) 'UTC clock'

require ((open --raw /proc/mounts) =~ ' /home/desktop ext4 ') 'home volume'
def desktop-run [code: string] {
    let result = (^systemd-run --quiet --pipe --wait --uid=desktop -E HOME=/home/desktop -E LANG=C.UTF-8 -E SHELL=/usr/bin/nu /usr/bin/nu -n -c $code | complete)
    print $result.stdout
    print $result.stderr
    require ($result.exit_code == 0) $'desktop command exit ($result.exit_code)'
}
desktop-run 'nu -n /tmp/project.nu'
desktop-run 'cp /tmp/term.nu /home/desktop/m3-project/term.nu'
# Temporary pipes observe real traffic only in this unauthenticated fixture.
desktop-run 'cp /home/desktop/.config/zed/settings.json /home/desktop/original.json'
desktop-run 'let path = "/home/desktop/.config/zed/settings.json"; let cfg = (open $path | update agent_servers."Codex ACP".command "/bin/sh" | update agent_servers."Codex ACP".args ["-c" "tee /home/desktop/request | /usr/bin/codex-acp | tee /home/desktop/response"]); $cfg | to json | save -f $path'
