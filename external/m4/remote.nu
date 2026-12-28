def check [ok: bool, msg: string] { if not $ok { error make {msg: $msg} } }
cd /home/desktop/buildroot
let src = 'external/package/hello/src/hello.c'
print 'REMOTE-BUILD-START'
let built = (^curl -fsS --max-time 100 --data-binary $'@($src)' http://10.0.2.2:BUILD_PORT/hello)
check ($built == 'Hello, M4!') 'remote SDK build and execution'
print 'REMOTE-BUILD-PASS'
