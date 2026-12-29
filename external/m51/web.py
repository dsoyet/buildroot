"""Loopback-only page, WebSocket and invalid TLS fixture for the WHPX guest."""

import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
import threading


PAGE = b"""<!doctype html><meta charset=utf-8><title>M51</title>
<style>body{height:320vh;margin:0;background:rgb(70,110,150)}</style>
<input id="field"><a href="/download" download id="download">download</a>
<script type=module>
import { answer } from '/module.js';
window.answer = answer;
</script>"""
DOWNLOAD = b"M51 browser download"


class Fixture(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 10

    def handle(self):
        if isinstance(self.request, ssl.SSLSocket):
            try:
                self.request.do_handshake()
            except (ConnectionError, ssl.SSLError, TimeoutError):
                # Chromium must refuse this certificate. CDP checks the precise error.
                return
        super().handle()

    def do_GET(self):
        if self.path == "/socket" and self.headers.get("Upgrade", "").lower() == "websocket":
            return self.socket_message()
        resources = {
            "/": ("text/html", PAGE),
            "/module.js": ("text/javascript", b"export const answer = 6 * 7"),
            "/fetch": ("application/json", b'{"value":73}'),
            "/download": ("application/octet-stream", DOWNLOAD),
        }
        if self.path not in resources:
            self.send_error(404)
            return
        mime, body = resources[self.path]
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if self.path == "/download":
            self.send_header("Content-Disposition", "attachment; filename=m51.txt")
        self.end_headers()
        self.wfile.write(body)

    def socket_message(self):
        # One fixed masked text frame, with no arbitrary payload echo.
        self.connection.settimeout(5)
        key = self.headers["Sec-WebSocket-Key"]
        digest = hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode())
        self.send_response(101)
        self.send_header("Connection", "Upgrade")
        self.send_header("Upgrade", "websocket")
        self.send_header("Sec-WebSocket-Accept", base64.b64encode(digest.digest()).decode())
        self.end_headers()
        self.close_connection = True
        if self.rfile.read(2) != b"\x81\x83":
            return
        mask = self.rfile.read(4)
        if bytes(a ^ b for a, b in zip(self.rfile.read(3), mask)) == b"M51":
            self.wfile.write(b"\x81\x03M51\x88\x02\x03\xe8")


def start(output):
    openssl = shutil.which("openssl")
    if not openssl:
        git = subprocess.check_output(["git", "--exec-path"], text=True).strip()
        openssl = Path(git).parents[1] / "bin/openssl.exe"
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    # The ephemeral certificate has the correct address but no trusted issuer.
    with tempfile.TemporaryDirectory(dir=output) as directory:
        subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-subj", "/CN=M51", "-addext", "subjectAltName=IP:10.0.2.2",
                        "-days", "1", "-keyout", "key.pem", "-out", "cert.pem"],
                       cwd=directory, check=True, stderr=subprocess.DEVNULL, timeout=20)
        tls.load_cert_chain(Path(directory) / "cert.pem", Path(directory) / "key.pem")
    http, invalid = (ThreadingHTTPServer(("127.0.0.1", 0), Fixture) for _ in range(2))
    invalid.socket = tls.wrap_socket(invalid.socket, server_side=True, do_handshake_on_connect=False)
    for service in (http, invalid):
        threading.Thread(target=service.serve_forever, daemon=True).start()
    return http, invalid
