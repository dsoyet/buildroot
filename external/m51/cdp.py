"""CDP over the disposable VM's virtio channel, using Chromium pipe FDs 3/4."""

from collections import deque
from contextlib import contextmanager
import json
from pathlib import Path
import runpy
import socket
import time


def require(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def wait(test, detail, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = test()
        if value:
            return value
        time.sleep(0.1)
    raise TimeoutError(detail)


class Client:
    def __init__(self, wire):
        self.wire = wire
        self.pending = bytearray()
        self.events = deque(maxlen=512)
        self.sequence = 0

    def call(self, method, params=None, session=None):
        self.sequence += 1
        packet = dict(id=self.sequence, method=method, params=params or {})
        if session:
            packet["sessionId"] = session
        self.wire.sendall(json.dumps(packet).encode() + b"\0")
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if 0 not in self.pending:
                self.wire.settimeout(max(0.01, deadline - time.monotonic()))
                block = self.wire.recv(65536)
                if not block:
                    raise EOFError(method)
                self.pending.extend(block)
                continue
            end = self.pending.index(0)
            response = json.loads(self.pending[:end])
            del self.pending[:end + 1]
            if response.get("id") == self.sequence:
                if "error" in response:
                    raise RuntimeError(method, response["error"])
                return response["result"]
            if response.get("method") in {
                "Network.responseReceived", "Network.webSocketFrameReceived",
                "Browser.downloadWillBegin", "Browser.downloadProgress",
            }:
                self.events.append(response)
        raise TimeoutError(method)

    def event(self, method, test):
        for entry in reversed(self.events):
            if entry["method"] == method and test(entry["params"]):
                return entry["params"]
        # Drain notifications even when no other command is in flight.
        self.call("Browser.getVersion")

    def page(self, method, **params):
        return self.call(method, params, self.session)

    def evaluate(self, expression, *, gesture=False):
        reply = self.page("Runtime.evaluate", expression=expression, awaitPromise=True,
                          returnByValue=True, userGesture=gesture)
        if "exceptionDetails" in reply:
            raise RuntimeError(reply["exceptionDetails"])
        return reply["result"].get("value")

    def navigate(self, url):
        response = self.page("Page.navigate", url=url)
        require("errorText" not in response, (url, response))
        wait(lambda: self.evaluate("document.readyState==='complete' && location.href===" +
                                   json.dumps(url)), url, 30)

    def response(self, url):
        params = wait(lambda: self.event("Network.responseReceived",
                                         lambda p: p["response"]["url"] == url), url)
        response = params["response"]
        require(response["status"] == 200, (url, response["status"]))
        return {key: response.get(key) for key in ("url", "status", "remoteIPAddress", "securityState")}


@contextmanager
def keyboard(port):
    with socket.create_connection(("127.0.0.1", port), timeout=5) as qmp, qmp.makefile("rb") as stream:
        require("QMP" in json.loads(stream.readline()), "QMP greeting")

        def command(name, **args):
            qmp.sendall(json.dumps(dict(execute=name, arguments=args)).encode() + b"\n")
            while True:
                result = json.loads(stream.readline())
                require("error" not in result, result)
                if "return" in result:
                    return

        def press(*keys):
            command("send-key", keys=[dict(type="qcode", data=k) for k in keys],
                    **{"hold-time": 75})
            time.sleep(0.3)

        command("qmp_capabilities")
        yield press


def inputs(c, port):
    root = c.page("DOM.getDocument")["root"]
    require(c.page("DOM.querySelector", nodeId=root["nodeId"], selector="#field")["nodeId"],
            "DOM query")
    for action in ("mousePressed", "mouseReleased"):
        c.page("Input.dispatchMouseEvent", type=action, x=8, y=8, button="left", clickCount=1)
    c.page("Input.dispatchKeyEvent", type="char", text="x")
    require(c.evaluate("document.querySelector('#field').value") == "x", "Input")
    for _ in range(4):
        c.page("Input.dispatchMouseEvent", type="mouseWheel", x=100, y=80,
               deltaX=0, deltaY=120)
    wait(lambda: c.evaluate("scrollY>50"), "scroll")
    c.evaluate("""window.scrollTo(0,0);
        const field=document.querySelector('#field'); field.value='about:version'; field.select()""")

    # Real guest keyboard shortcuts exercise Chromium's Wayland clipboard and omnibox.
    with keyboard(port) as press:
        press("ctrl", "c")
        c.evaluate("document.querySelector('#field').value=''")
        press("ctrl", "v")
        wait(lambda: c.evaluate("document.querySelector('#field').value==='about:version'"),
             "Wayland clipboard")

        def tabs():
            return {t["targetId"]: t["url"] for t in c.call("Target.getTargets")["targetInfos"]
                    if t["type"] == "page"}

        original = set(tabs())
        press("ctrl", "t")
        wait(lambda: set(tabs()) - original, "new tab")
        press("ctrl", "l")
        press("ctrl", "v")
        press("ret")
        version = wait(lambda: next((key for key, url in tabs().items()
                                     if key not in original and url == "chrome://version/"), None),
                       "omnibox navigation")
        press("ctrl", "shift", "tab")
        wait(lambda: c.evaluate("!document.hidden"), "switch to test page")
        press("ctrl", "tab")
        wait(lambda: c.evaluate("document.hidden"), "switch back")
        press("ctrl", "w")
        wait(lambda: version not in tabs() and c.evaluate("!document.hidden"), "close tab")


def storage(c, origin, resume):
    # Keep the fixture's origin constant across WHPX boots. Never seed the read test.
    c.navigate(origin)
    wait(lambda: c.evaluate("window.answer===42"), "ES modules")
    actual = c.evaluate("""(async resume=>{
        const db=await new Promise((resolve,reject)=>{
            const r=indexedDB.open("m51",1);
            r.onupgradeneeded=()=>r.result.createObjectStore("values");
            r.onerror=()=>reject(r.error); r.onsuccess=()=>resolve(r.result);
        });
        if(!resume){
            document.cookie="session=M51; Max-Age=86400; SameSite=Lax; Path=/";
            localStorage.setItem("saved","M51");
            await new Promise((resolve,reject)=>{
                const t=db.transaction("values","readwrite");
                t.oncomplete=resolve; t.onabort=()=>reject(t.error);
                t.objectStore("values").put(7301,"value");
            });
        }
        const value=await new Promise((resolve,reject)=>{
            const r=db.transaction("values").objectStore("values").get("value");
            r.onerror=()=>reject(r.error); r.onsuccess=()=>resolve(r.result);
        });
        db.close();
        return [document.cookie,localStorage.getItem("saved"),value];
    })(""" + json.dumps(resume) + ")")
    require(actual == ["session=M51", "M51", 7301], actual)
    return actual


def preference(c, origin, resume):
    c.navigate("chrome://settings/")
    wait(lambda: c.evaluate("!!chrome.settingsPrivate"), "settings API")
    if not resume:
        changed = c.evaluate("new Promise(resolve=>chrome.settingsPrivate.setPref('homepage'," +
                             json.dumps(origin) + ",'',resolve))")
        require(changed, "setting homepage")
    value = c.evaluate("""new Promise(resolve=>chrome.settingsPrivate.getPref(
                            "homepage", pref=>resolve(pref.value)))""")
    require(value == origin, ("homepage", value, origin))
    return value


def web(c, origin, untrusted, report):
    report["http"] = c.response(origin)
    report["layout"] = c.page("Page.getLayoutMetrics")
    actual = c.evaluate("""(async()=>{
        const data=await (await fetch('/fetch')).json();
        const echo=await new Promise((resolve,reject)=>{
            const ws=new WebSocket('ws://'+location.host+'/socket');
            ws.onopen=()=>ws.send('M51'); ws.onerror=()=>reject(Error('WebSocket'));
            ws.onmessage=e=>resolve(e.data);
        });
        const wasm=await WebAssembly.instantiate(Uint8Array.of(
            0,97,115,109,1,0,0,0,1,5,1,96,0,1,127,3,2,1,0,7,5,1,1,102,0,0,10,6,1,4,0,65,42,11));
        return [document.title,getComputedStyle(document.body).backgroundColor,
                window.answer,data.value,echo,wasm.instance.exports.f()];
    })()""")
    require(actual == ["M51", "rgb(70, 110, 150)", 42, 73, "M51", 42], actual)
    report["htmlCssModuleFetchSocketWasm"] = actual
    report["fetch"] = c.response(origin + "fetch")
    report["webSocket"] = wait(lambda: c.event("Network.webSocketFrameReceived",
        lambda p: p["response"]["payloadData"] == "M51"), "WebSocket event")["response"]

    c.call("Browser.setDownloadBehavior", {"behavior": "allow", "eventsEnabled": True,
                                          "downloadPath": "/home/desktop/Downloads"})
    c.evaluate("document.getElementById('download').click()", gesture=True)
    download = wait(lambda: c.event("Browser.downloadWillBegin",
                    lambda p: p["url"] == origin + "download"), "download start")
    done = wait(lambda: c.event("Browser.downloadProgress",
                lambda p: p["guid"] == download["guid"] and p["state"] != "inProgress"),
                "download completion", 30)
    require(done["state"] == "completed" and done["receivedBytes"] == 20, done)
    report["download"] = done
    bad = c.page("Page.navigate", url=untrusted)
    require(bad.get("errorText") == "net::ERR_CERT_AUTHORITY_INVALID", bad)
    report["untrusted"] = bad["errorText"]
    public = "https://example.com/"
    c.navigate(public)
    report["https"] = c.response(public)
    require(report["https"]["securityState"] == "secure" and report["https"]["remoteIPAddress"]
            and c.evaluate("isSecureContext && document.title.includes('Example Domain')"),
            report["https"])


def verify(wire, services, vm_pid, qmp_port, output, resume, core=False):
    origin = f"http://10.0.2.2:{services[0].server_port}/"
    untrusted = f"https://10.0.2.2:{services[1].server_port}/"
    filename = output / ("cdp-resume.json" if resume else "cdp.json")
    report = {"resume": resume, "passed": False}
    c = Client(wire)
    try:
        report["version"] = c.call("Browser.getVersion")
        args = c.call("Browser.getBrowserCommandLine")["arguments"]
        report["command"] = args
        blocked = {"--disable-gpu", "--disable-gpu-sandbox", "--no-sandbox",
                   "--ignore-certificate-errors", "--remote-debugging-port", "--headless"}
        require("--remote-debugging-pipe" in args and not blocked.intersection(
                option.split("=", 1)[0] for option in args), args)
        report["system"] = c.call("SystemInfo.getInfo")
        target = c.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        c.session = c.call("Target.attachToTarget", dict(targetId=target, flatten=True))["sessionId"]
        c.call("Target.activateTarget", {"targetId": target})
        c.page("Network.enable")
        if not core:
            report["homepage"] = preference(c, origin, resume)
            report["cookieLocalStorageIndexedDB"] = storage(c, origin, resume)
        if not resume:
            if core:
                public = "https://example.com/"
                c.navigate(public)
                report["https"] = c.response(public)
                require(report["https"]["securityState"] == "secure" and
                        c.evaluate("isSecureContext && document.title.includes('Example Domain')"),
                        report["https"])
            else:
                inputs(c, qmp_port)
                report["keyboardMouseClipboardTabs"] = True
                web(c, origin, untrusted, report)
            c.navigate("file:///tmp/m51.html")
            require(c.evaluate("isSecureContext"), "WebGPU test context")
            graphics = runpy.run_path(str(Path(__file__).with_name("graphics.py")))
            try:
                report["graphics"] = graphics["verify"](c.call, c.page, c.evaluate, target,
                                                          c.session, vm_pid, output, core)
            except Exception as exc:
                report["graphics_error"] = str(exc)
                c.evaluate("document.title='M51-DIAG'")
                time.sleep(5)
        c.call("Target.closeTarget", {"targetId": target})
        wait(lambda: not any(t["targetId"] == target for t in c.call("Target.getTargets")["targetInfos"]),
             "CDP target close")
        report["systemAfter"] = c.call("SystemInfo.getInfo")
        c.call("Browser.close")
        report["passed"] = "graphics_error" not in report
        return report.get("graphics_error")
    except Exception as exc:
        report["error"] = str(exc)
        # Preserve process and driver evidence even if no WebGPU adapter is exposed.
        if not resume and hasattr(c, "session"):
            try:
                c.evaluate("document.title='M51-DIAG'")
                time.sleep(5)
            except Exception as detail:
                report["diagnosticError"] = str(detail)
        raise
    finally:
        filename.write_text(json.dumps(report, indent=2), encoding="utf-8")
