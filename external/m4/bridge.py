"""Loopback-only acceptance endpoint for one known hello.c change."""
import base64
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import subprocess
import threading

SOURCE = (Path(__file__).resolve().parents[2] / "external/package/hello/src/hello.c").read_bytes()
SOURCE = SOURCE.replace(b"Hello, Buildroot!", b"Hello, M4!")


class Build(BaseHTTPRequestHandler):
    def do_POST(self):
        self.connection.settimeout(5)
        if (self.path != "/hello" or self.headers.get("Content-Length") != str(len(SOURCE))
                or self.rfile.read(len(SOURCE)) != SOURCE):
            self.send_error(403)
            return
        # The guest supplies no shell fragments, pathnames, flags or build scripts.
        script = """set -eu
d=$(mktemp -d "$PWD/m4/test.XXXXXXXX")
trap 'rm -f "$d/hello"; rmdir "$d"' EXIT
echo %s | base64 -d | m4/host/bin/x86_64-linux-gcc -Wall -Werror -x c - -o "$d/hello"
output=$(m4/target/lib/ld-linux-x86-64.so.2 --library-path m4/target/usr/lib "$d/hello")
test "$output" = "Hello, M4!"
echo "$output"
""" % base64.b64encode(SOURCE).decode()
        if os.environ.get("BR_REMOTE"):
            sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
            import remote
            script = script.replace("$PWD/m4/test.", "/tmp/test.").replace("m4/", "m51/")
            result = remote.hello(script)
        else:
            # Retry only agent connection failures, never a failed guest build.
            for attempt in range(3):
                result = subprocess.run(["smolvm", "machine", "exec", "--name", "buildroot",
                                         "-u", "brhello", "-w", "/storage/brhello",
                                         "--timeout", "30s", "--", "bash", "-c", script],
                                        capture_output=True, timeout=40)
                if not result.returncode or b"agent operation failed: connect:" not in result.stderr:
                    break
                self.log_error("smolvm connection failed on attempt %d", attempt + 1)
        if result.returncode or result.stdout.strip() != b"Hello, M4!":
            self.send_error(500)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(result.stdout.strip())


def start():
    server = HTTPServer(("127.0.0.1", 0), Build)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
