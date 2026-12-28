require (not ($logs | str contains 'failed to load platform TLS certificate verifier')) 'Zed TLS verifier'
if $phase == READ {
    print 'TERMINAL-READY'
    for i in 1..120 {
        sleep 250ms
        if ('/home/desktop/m3-project/terminal.txt' | path exists) {
            if (open --raw /home/desktop/m3-project/terminal.txt) == '终端终端' { break }
        }
    }
    require ((open --raw /home/desktop/m3-project/terminal.txt) == '终端终端') 'terminal restart'
    desktop-run 'cd /home/desktop/m3-project; git --no-pager status --short; git --no-pager diff -- sample.txt'
    print 'ACP-READY'
    for i in 1..160 {
        sleep 250ms
        if ('/home/desktop/response' | path exists) {
            if ((open --raw /home/desktop/response) | str contains 'Authentication required') { break }
        }
    }
    print 'AGENT-REPLIED'
    if not ('/home/desktop/response' | path exists) {
        print (open --raw /home/desktop/.local/share/zed/logs/Zed.log | lines | last 20 | str join (char nl))
    }
    let req = (open --raw /home/desktop/request | lines | each {from json})
    let res = (open --raw /home/desktop/response | lines | each {from json})
    let init = ($req | where method? == initialize | first)
    let session = ($req | where method? == 'session/new' | first)
    let answer = ($res | where id? == $init.id | first | get result)
    require ($answer.protocolVersion == 1 and $answer.agentInfo.name == 'codex-acp' and $answer.agentInfo.version == '0.16.0') 'ACP negotiation'
    require (($res | where id? == $session.id | first | get error.code) == -32000) 'ACP auth required'
    print 'ACP initialize protocolVersion=1 agent=codex-acp version=0.16.0 session/new error=-32000'
    sleep 5sec
    print (ps | where name =~ 'codex' | select pid name | to json -r)
    let agent = (ps | where name =~ 'codex-acp' | first | get pid)
    let info = (open --raw $'/proc/($agent)/status')
    print ($info | lines | where {|l| $l =~ '^(Name|Uid|VmRSS|State):'} | str join (char nl))
    require ($info =~ 'Uid:\s+1000\s+1000\s+1000\s+1000\b') 'ACP uid'
    let libs = (open --raw $'/proc/($agent)/maps' | lines | parse -r ' (?P<path>/\S+\.so\S*)$' | get path | uniq | sort | str join ',')
    print ('ACPMapped: ' + $libs)
    ^systemd-run --quiet --pipe --wait --uid=desktop -E $sock /usr/bin/niri msg action screenshot-window --path /home/desktop/agent-window.png
    for i in 1..20 {
        sleep 150ms
        if ('/home/desktop/agent-window.png' | path exists) { break }
    }
    print 'ACP-V1-AUTH-REQUIRED'
}
