# Loaded from the serial test disk only. Read from the initial PID/user
# namespaces so UID mappings and NSpid reflect the guest's view.
def browser-ticks [] {
    open --raw /proc/stat | lines | first | split row ' ' | where {|s| $s != ''} | skip 1 | first 8 | each {into int}
}

def browser-cpu [] {
    open --raw /sys/fs/cgroup/system.slice/m51-browser.service/cpu.stat | lines
        | where {|s| $s =~ '^usage_usec '} | first | split row ' ' | last | into int
}

def sample-browser [pid: int, phase: string] {
    mut idle = null
    mut chromium_cpu = null
    let members = '/sys/fs/cgroup/system.slice/m51-browser.service/cgroup.procs'
    if $phase == 'blank' {
        sleep 1sec
        let before = (browser-ticks)
        let start = (date now | into int)
        let usage = if ($members | path exists) { browser-cpu } else { null }
        sleep 2sec
        if $usage != null {
            let delta = ((browser-cpu) - $usage)
            $chromium_cpu = (100000 * $delta / ((date now | into int) - $start) | math round --precision 2)
        }
        let after = (browser-ticks)
        let total = (($after | math sum) - ($before | math sum))
        $idle = (100 * (1 - (($after.3 - $before.3) / $total)) | math round --precision 2)
    }

    # Include the entire transient service and any reparented Chromium
    # helpers. A short-lived process may disappear during sampling.
    let group = if ($members | path exists) { open --raw $members | lines | each {into int} } else { [] }
    let pids = (ps | where name =~ '^(chrom|zed$|niri$)' | get pid | append $group | uniq)
    let processes = ($pids | each {|id|
        let proc = $"/proc/($id)"
        try {
            let status = (open --raw $"($proc)/status" | lines | where {|line|
                $line =~ '^(Uid|Gid|PPid|NSpid|CapEff|Seccomp|Seccomp_filters|NoNewPrivs|State):'
            })
            if ($status | any {|line| $line =~ '^State:\s+Z'}) { return null }
            let exe = (^readlink $"($proc)/exe" | str trim)
            # Chromium can rewrite argv into a single space-separated process title.
            let flags = (open --raw $"($proc)/cmdline" | ^tr '\0 ' '\n' | lines | where {|arg|
                $arg =~ '^--(type|utility-sub-type|service-sandbox-type|no-sandbox|disable-sandbox|disable-gpu-sandbox|disable-seccomp-filter-sandbox|disable-namespace-sandbox|ignore-certificate-errors|disable-gpu|single-process|in-process-gpu|ozone-platform|use-gl|use-angle|use-vulkan|remote-debugging-port|remote-debugging-pipe)(=|$)'
            })
            let status_mem = (open --raw $"($proc)/smaps_rollup" | lines | where {|line| $line =~ '^(Rss|Pss):'})
            let libs = (open --raw $"($proc)/maps" | lines | parse -r ' (?P<lib>/\S+\.so(?:\.\d+)*)(?: \(deleted\))?$' | get lib | uniq | sort)
            let user_ns = (^readlink $"($proc)/ns/user" | str trim)
            let pid_ns = (^readlink $"($proc)/ns/pid" | str trim)
            {pid: $id, exe: $exe, flags: $flags, status: ($status | append $status_mem), user_ns: $user_ns, pid_ns: $pid_ns, libraries: $libs}
        } catch {|err|
            if ($"($proc)/status" | path exists) { error make {msg: $err.msg} }
            null
        }
    })
    let display = if $phase == 'exit' { [] } else {
        open --raw $"/proc/($pid)/environ" | ^tr '\0' '\n' | lines | where {|line|
            $line =~ '^(DISPLAY|WAYLAND_DISPLAY|XDG_RUNTIME_DIR|MESA_VK_WSI_DEBUG|LIBGL_ALWAYS_SOFTWARE)='
        }
    }
    let wayland = (open --raw /proc/net/unix | lines | where {|s| $s =~ ' /run/user/1000/wayland-1$'})
    let sample = {phase: $phase, pid: $pid, guest_idle_busy_pct: $idle, chromium_cpu_pct_one_core: $chromium_cpu, display: $display, wayland: $wayland, processes: $processes}
    print ('BROWSER-SAMPLE ' + ($sample | to json -r))
}
