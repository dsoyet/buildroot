# Runs only on the disposable home disk as desktop.
def check [ok: bool, msg: string] { if not $ok { error make {msg: $msg} } }
cd /home/desktop
let identity = (^sh -c 'cat /proc/self/status')
check ($identity =~ 'Uid:\s+1000\s+1000\s+1000\s+1000\b') 'unprivileged shell'
mkdir .config/git
"[init]\n    defaultBranch = main\n" | save .config/git/config
^curl --head --retry 2 --retry-all-errors --max-time 15 -fsS -o /dev/null https://github.com/
check ($env.LAST_EXIT_CODE == 0) 'GitHub TLS'
let bad = (^curl --max-time 30 -sS -o /dev/null https://wrong.host.badssl.com/ | complete)
check ($bad.exit_code == 60) 'invalid certificate accepted or unreachable'
print 'TLS-PASS'
^ssh -V
check ($env.LAST_EXIT_CODE == 0) 'SSH client'
for i in 1..3 {
    ^git clone -q --depth=1 https://github.com/dsoyet/buildroot.git buildroot
    if $env.LAST_EXIT_CODE == 0 { break }
}
check ('buildroot/.git' | path exists) 'clone'
cd buildroot
check ((open --raw SPEC.md | str contains 'Buildroot') and (open --raw external/package/hello/src/hello.c | str contains 'Hello, Buildroot!')) 'project files'
^git rev-parse HEAD
let src = 'external/package/hello/src/hello.c'
let modified = (open --raw $src | str replace 'Hello, Buildroot!' 'Hello, M4!')
$modified | save -f $src
^git diff -- $src
check ($env.LAST_EXIT_CODE == 0) 'git diff'
cd ..
mkdir m3-project
cd m3-project
^git init -q
'seed' | save sample.txt
'Run nu test.nu and check the Git diff.' | save AGENTS.md
'if (open --raw sample.txt | str trim) != "xzedzed" { exit 1 }' | save test.nu
^git add .
^git -c user.name=Acceptance -c user.email=acceptance@example.invalid commit -qm seed
check ($env.LAST_EXIT_CODE == 0) 'git commit'
print 'GIT-COMMIT-PASS'
check ((^nu -n test.nu | complete).exit_code == 1) 'test must initially fail'
print 'RED-PASS'
^/usr/bin/codex-resources/bwrap --unshare-user --unshare-pid --unshare-net --ro-bind / / --dev /dev --proc /proc --bind $env.PWD $env.PWD /bin/sh -c 'echo ok > writable && ! echo forbidden > ../outside'
check (($env.LAST_EXIT_CODE == 0) and (open --raw writable | str trim) == 'ok' and not ('../outside' | path exists)) 'sandbox'
rm writable
print 'SANDBOX-PASS'
