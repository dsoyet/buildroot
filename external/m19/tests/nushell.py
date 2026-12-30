"""Exercise an ordinary login with the same controlling terminal as a user."""
import os
import pty
import select
import signal
import termios
import time

pid, fd = pty.fork()
if not pid:
    termios.tcsetwinsize(0, (36, 120))
    os.environ["TERM"] = "xterm-256color"
    os.execl("/usr/bin/desktop-shell", "desktop-shell")

output = bytearray()
start = time.monotonic()
sent = False
try:
    while time.monotonic() - start < 30:
        if not sent and time.monotonic() - start > 2:
            os.write(fd, b"mise --version; go version; go env GOROOT GOPATH; cargo --version; uv --version; deno --version; exit\r")
            sent = True
        if select.select([fd], [], [], 0.2)[0]:
            try:
                part = os.read(fd, 8192)
            except OSError:
                break
            if not part:
                break
            if b"\033[6n" in part:
                os.write(fd, b"\033[1;1R")
            output.extend(part)
finally:
    os.close(fd)
    if not os.waitpid(pid, os.WNOHANG)[0]:
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
for expected in [b"linux-x64", b"go version go", b"/home/share/.local/share/mise/installs/go/",
                 b"/home/share/go", b"cargo 1.", b"uv 0.", b"deno 2."]:
    if expected not in output or b"Error:" in output:
        raise SystemExit(f"Failed Nu integration check: {expected!r}\n{output[-1500:]!r}")
print("M19-interactive-Nu-PASS")
