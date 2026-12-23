#!/usr/bin/env python3
"""Screenshot the Haaland panel at real phone and desktop sizes.

Why this exists: `chrome --headless --window-size=390,844 --screenshot` does
NOT give a 390 px layout (desktop Chrome has a minimum window width near
500 px, so the picture is a wider layout cropped on the right). This script
drives a Chromium-family browser over the DevTools protocol and sets the
viewport itself, so the panel is laid out at exactly the size asked for.

Standard library only. Needs Chrome, Chromium, Edge or Brave installed.

    python3 panel_shots.py --url http://127.0.0.1:8780/ --out shots
    python3 panel_shots.py --url ... --out shots --room mutfak --open demlik
    python3 panel_shots.py --url ... --out shots --scheme light --name light
    python3 panel_shots.py --url ... --out shots --embedded --sizes 880x700

For every size it writes <out>/<name>-<W>x<H>.png and prints one line with
what the page looked like: the real innerWidth, how many tiles (`.kutu`)
were drawn, whether a sheet is open, whether the page overflows sideways,
and every JavaScript error. Exit code 0 = no problem found, 1 = a problem
(JS error, sideways overflow, panel never drew), 2 = cannot run (no
browser, bad arguments).

Only loopback URLs are accepted unless --allow-remote is given: --open and
--js run inside the page, and on a real home that could switch devices.
"""
import argparse
import base64
import json
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

MAC_APPS = [
    "Google Chrome.app/Contents/MacOS/Google Chrome",
    "Chromium.app/Contents/MacOS/Chromium",
    "Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "Brave Browser.app/Contents/MacOS/Brave Browser",
]
PATH_NAMES = ["google-chrome", "google-chrome-stable", "chromium",
              "chromium-browser", "microsoft-edge", "brave-browser", "chrome"]
WIN_APPS = [
    r"Google\Chrome\Application\chrome.exe",
    r"Microsoft\Edge\Application\msedge.exe",
    r"Chromium\Application\chrome.exe",
]


def find_browser():
    """Path of a Chromium-family browser, or None."""
    for var in ("PANEL_SHOTS_BROWSER", "CHROME"):
        chosen = os.environ.get(var)
        if chosen:
            return chosen if os.path.exists(chosen) else shutil.which(chosen)
    for root in ("/Applications", os.path.expanduser("~/Applications")):
        for app in MAC_APPS:
            path = os.path.join(root, app)
            if os.path.exists(path):
                return path
    for name in PATH_NAMES:
        path = shutil.which(name)
        if path:
            return path
    for var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        root = os.environ.get(var)
        for app in WIN_APPS if root else []:
            path = os.path.join(root, app)
            if os.path.exists(path):
                return path
    return None


class BadTarget(Exception):
    """--room or --open named something the panel does not have."""


class WebSocket:
    """Minimal RFC 6455 client: text frames out (masked), any frames in."""

    def __init__(self, url):
        parts = urllib.parse.urlsplit(url)
        self.sock = socket.create_connection((parts.hostname, parts.port),
                                             timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        request = ("GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\n"
                   "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
                   "Sec-WebSocket-Version: 13\r\n\r\n"
                   % (parts.path, parts.hostname, parts.port, key))
        self.sock.sendall(request.encode())
        self.buffer = b""
        while b"\r\n\r\n" not in self.buffer:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("browser closed the debugging socket")
            self.buffer += chunk
        head, _, self.buffer = self.buffer.partition(b"\r\n\r\n")
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise ConnectionError("websocket handshake refused: %r" % head[:80])

    def _read(self, count):
        while len(self.buffer) < count:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("browser closed the debugging socket")
            self.buffer += chunk
        data, self.buffer = self.buffer[:count], self.buffer[count:]
        return data

    def send(self, text):
        payload = text.encode()
        mask = os.urandom(4)
        size = len(payload)
        if size < 126:
            head = struct.pack("!BB", 0x81, 0x80 | size)
        elif size < 65536:
            head = struct.pack("!BBH", 0x81, 0x80 | 126, size)
        else:
            head = struct.pack("!BBQ", 0x81, 0x80 | 127, size)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(head + mask + masked)

    def receive(self):
        """Next complete text message (control frames are handled here)."""
        message = b""
        while True:
            first, second = self._read(2)
            opcode, size = first & 0x0F, second & 0x7F
            if size == 126:
                size = struct.unpack("!H", self._read(2))[0]
            elif size == 127:
                size = struct.unpack("!Q", self._read(8))[0]
            mask = self._read(4) if second & 0x80 else None
            data = self._read(size)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 8:
                raise ConnectionError("browser closed the debugging socket")
            if opcode == 9:                       # ping -> pong
                self.sock.sendall(struct.pack("!BB", 0x8A, 0x80) + os.urandom(4))
                continue
            if opcode == 10:
                continue
            message += data
            if first & 0x80:
                return message.decode("utf-8", "replace")

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


class Page:
    """One browser tab over the DevTools protocol."""

    def __init__(self, ws_url):
        self.ws = WebSocket(ws_url)
        self.next_id = 0
        self.errors = []

    def call(self, method, **params):
        self.next_id += 1
        wanted = self.next_id
        self.ws.send(json.dumps({"id": wanted, "method": method,
                                 "params": params}))
        while True:
            message = json.loads(self.ws.receive())
            if message.get("id") == wanted:
                if "error" in message:
                    raise RuntimeError("%s: %s" % (method,
                                                   message["error"].get("message")))
                return message.get("result", {})
            self._event(message)

    def _event(self, message):
        method, params = message.get("method"), message.get("params", {})
        if method == "Runtime.exceptionThrown":
            detail = params.get("exceptionDetails", {})
            text = (detail.get("exception", {}).get("description")
                    or detail.get("text") or "exception")
            self.errors.append("exception: " + text.split("\n")[0])
        elif method == "Runtime.consoleAPICalled" and params.get("type") == "error":
            parts = [str(a.get("value", a.get("description", "")))
                     for a in params.get("args", [])]
            # an Error object arrives with its whole stack: keep the message
            # and the first frame (where it was thrown)
            lines = " ".join(parts).split("\n")
            self.errors.append("console.error: " + " ".join(
                line.strip() for line in lines[:2]))
        elif method == "Log.entryAdded":
            entry = params.get("entry", {})
            # "network" entries are HTTP statuses: an unreachable device
            # answers 502 by design (the demo has two), so they are not bugs.
            if entry.get("level") == "error" and entry.get("source") != "network":
                self.errors.append("%s: %s" % (entry.get("source", "log"),
                                               entry.get("text", "")))

    def evaluate(self, expression):
        """Value of a JS expression (promises are awaited)."""
        result = self.call("Runtime.evaluate", expression=expression,
                           returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in result:
            detail = result["exceptionDetails"]
            text = (detail.get("exception", {}).get("description")
                    or detail.get("text") or "exception")
            raise RuntimeError("page script failed: " + text.split("\n")[0])
        return result.get("result", {}).get("value")

    def wait_for(self, expression, seconds):
        """Poll until the expression is truthy. Returns whether it became so."""
        end = time.time() + seconds
        while time.time() < end:
            if self.evaluate(expression):
                return True
            time.sleep(0.15)
        return False


def launch(binary, profile, seconds):
    """Start the browser; return (process, debugging port) or (None, why)."""
    command = [binary, "--headless=new", "--remote-debugging-port=0",
               "--user-data-dir=" + profile, "--no-first-run",
               "--no-default-browser-check", "--disable-gpu",
               "--hide-scrollbars", "--mute-audio", "about:blank"]
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        command.insert(1, "--no-sandbox")      # root in a container
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL,
                               start_new_session=(os.name == "posix"))
    port_file = os.path.join(profile, "DevToolsActivePort")
    end = time.time() + seconds
    while time.time() < end:
        if process.poll() is not None and end - time.time() > 5:
            end = time.time() + 5      # it may have handed over; wait briefly
        try:
            with open(port_file) as handle:
                return process, int(handle.readline().strip())
        except (OSError, ValueError):
            time.sleep(0.1)
    stop_browser(process, profile)
    if process.returncode not in (None, -signal.SIGTERM, -signal.SIGKILL):
        return None, "the browser exited at start (code %s)" % process.returncode
    return None, "the browser did not open a debugging port"


def stop_browser(process, profile):
    """Stop the browser and everything it started, then drop its profile.

    A browser can hand over to a second process at start (after an update);
    killing only the first one would leave the second running. The process
    group and the unique profile path cover both.
    """
    if os.name == "posix":
        for sign, pause in ((signal.SIGTERM, 5), (signal.SIGKILL, 5)):
            try:
                os.killpg(process.pid, sign)
            except (ProcessLookupError, PermissionError):
                break
            try:
                process.wait(timeout=pause)
            except subprocess.TimeoutExpired:
                continue
        if shutil.which("pkill"):
            subprocess.run(["pkill", "-f", "--", "--user-data-dir=" + profile],
                           stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, check=False)
    else:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
    for _ in range(10):
        shutil.rmtree(profile, ignore_errors=True)
        if not os.path.exists(profile):
            break
        time.sleep(0.3)


def start_browser(binary, profile):
    # A cold first start can be slow (the OS checks the app): try twice.
    for seconds in (25, 45):
        process, port = launch(binary, profile, seconds)
        if process is not None:
            break
        shutil.rmtree(profile, ignore_errors=True)
        os.makedirs(profile, exist_ok=True)
    else:
        raise RuntimeError(port)
    end = time.time() + 10
    while True:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % port,
                                        timeout=5) as answer:
                tabs = json.loads(answer.read().decode())
            pages = [t for t in tabs if t.get("type") == "page"]
            if pages:
                return process, pages[0]["webSocketDebuggerUrl"]
        except OSError:
            pass
        if time.time() > end:
            stop_browser(process, profile)
            raise RuntimeError("no page target in the browser")
        time.sleep(0.2)


READY = ('(function(){var o=document.getElementById("odalar"),'
         'k=document.getElementById("kapali");'
         'return !!(o&&o.childElementCount>0)||!!(k&&!k.hidden);})()')
SETTLED = 'document.querySelectorAll(".kutu.bekliyor").length===0'
REPORT = """(function(){
  var k=document.getElementById("kapali"), y=document.getElementById("yaprak");
  var d=document.documentElement;
  return JSON.stringify({innerWidth:innerWidth, innerHeight:innerHeight,
    scrollWidth:d.scrollWidth, tiles:document.querySelectorAll(".kutu").length,
    rooms:document.querySelectorAll(".oda").length,
    sheet:!!(y&&!y.hidden), closed:!!(k&&!k.hidden), title:document.title});
})()"""


def shoot(page, url, width, height, options):
    mobile = width < 700
    page.call("Emulation.setDeviceMetricsOverride", width=width, height=height,
              deviceScaleFactor=options.scale or (2 if mobile else 1),
              mobile=mobile)
    page.call("Emulation.setTouchEmulationEnabled", enabled=mobile)
    page.call("Emulation.setEmulatedMedia", features=[
        {"name": "prefers-color-scheme", "value": options.scheme}])
    page.errors.clear()
    page.call("Page.navigate", url=url)
    problems = []
    drawn = page.wait_for(READY, options.timeout)
    if not drawn:
        if page.evaluate('!!document.getElementById("odalar")'):
            problems.append("the panel never drew its rooms (a script error, "
                            "listed below, or /cihazlar did not answer)")
        else:
            problems.append(
                "this page is not the panel (no #odalar element). The server "
                "is down, or it is locked and this client is a guest: then it "
                "sends its static lock page instead of panel.html")
    page.wait_for(SETTLED, 8)
    time.sleep(options.wait_ms / 1000.0)
    if not drawn:
        options = argparse.Namespace(**dict(vars(options), room=None,
                                            open=None, js=None))
    if options.room:
        found = page.evaluate(
            "odaBul(%s) ? (odaSec(%s), true) : odaListesi.map(function(o){"
            "return o.kimlik;}).join(', ')"
            % (json.dumps(options.room), json.dumps(options.room)))
        if found is not True:
            raise BadTarget("no room %r. Room ids: %s" % (options.room, found))
        page.wait_for(SETTLED, 8)
    if options.open:
        found = page.evaluate(
            "kartlar[%s] ? (cihazAc(kartlar[%s]), true) : Object.keys(kartlar)"
            ".join(', ')" % (json.dumps(options.open), json.dumps(options.open)))
        if found is not True:
            raise BadTarget("no device %r. Device ids: %s"
                            % (options.open, found))
    if options.js:
        page.evaluate(options.js)
    if options.room or options.open or options.js:
        time.sleep(max(0.7, options.wait_ms / 1000.0))
    report = json.loads(page.evaluate(REPORT))
    capture = {"format": "png"}
    if options.full:
        size = page.call("Page.getLayoutMetrics")["cssContentSize"]
        capture.update(captureBeyondViewport=True, clip={
            "x": 0, "y": 0, "width": width,
            "height": min(size["height"], 6000), "scale": 1})
    image = page.call("Page.captureScreenshot", **capture)["data"]
    target = os.path.join(options.out, "%s-%dx%d.png"
                          % (options.name, width, height))
    with open(target, "wb") as handle:
        handle.write(base64.b64decode(image))
    if report["innerWidth"] > width:
        problems.append("page overflows sideways: something is %d px wide on "
                        "a %d px screen, so the browser zoomed the page out"
                        % (report["innerWidth"], width))
    elif report["innerWidth"] != width:
        problems.append("viewport is %d px wide, not %d"
                        % (report["innerWidth"], width))
    elif report["scrollWidth"] > report["innerWidth"] + 1:
        problems.append("page overflows sideways (%d > %d px)"
                        % (report["scrollWidth"], report["innerWidth"]))
    for error in page.errors:          # a watcher repeats on every poll
        if error not in problems:
            problems.append(error)
    print("%s  innerWidth=%d tiles=%d rooms=%d sheet=%s closed=%s title=%r"
          % (target, report["innerWidth"], report["tiles"], report["rooms"],
             "open" if report["sheet"] else "no",
             "yes" if report["closed"] else "no", report["title"]))
    for problem in problems:
        print("  PROBLEM: " + problem)
    return problems


def main():
    parser = argparse.ArgumentParser(
        description="Screenshot the Haaland panel at exact viewport sizes.")
    parser.add_argument("--url", required=True,
                        help="panel address, e.g. http://127.0.0.1:8780/")
    parser.add_argument("--out", required=True, help="folder for the PNG files")
    parser.add_argument("--name", default="panel", help="file name prefix")
    parser.add_argument("--sizes", default="390x844,1280x860",
                        help="comma separated WxH list (default: phone, desktop)")
    parser.add_argument("--room", help="room id (`kimlik`) to switch to first")
    parser.add_argument("--open", help="device id whose detail sheet to open")
    parser.add_argument("--js", help="JS expression to run before the shot")
    parser.add_argument("--scheme", choices=("dark", "light"), default="dark",
                        help="prefers-color-scheme to emulate (default dark)")
    parser.add_argument("--embedded", action="store_true",
                        help="load the in-app variant (?gomulu=1)")
    parser.add_argument("--full", action="store_true",
                        help="capture the whole page height, not one screen")
    parser.add_argument("--scale", type=float, default=0,
                        help="device pixel ratio (default 2 below 700 px, else 1)")
    parser.add_argument("--wait-ms", type=int, default=800,
                        help="settle time before each shot (default 800)")
    parser.add_argument("--timeout", type=float, default=15,
                        help="seconds to wait for the first draw (default 15)")
    parser.add_argument("--allow-remote", action="store_true",
                        help="allow a non-loopback URL (a real home: be careful)")
    options = parser.parse_args()

    parts = urllib.parse.urlsplit(options.url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        parser.error("--url must look like http://127.0.0.1:8780/")
    if (parts.hostname not in ("127.0.0.1", "localhost", "::1")
            and not options.allow_remote):
        parser.error("refusing a non-loopback URL without --allow-remote: "
                     "--open and --js run inside the page")
    try:
        sizes = [tuple(int(n) for n in item.lower().split("x"))
                 for item in options.sizes.split(",") if item.strip()]
        assert sizes and all(len(s) == 2 and s[0] >= 200 and s[1] >= 200
                             for s in sizes)
    except (ValueError, AssertionError):
        parser.error("--sizes must look like 390x844,1280x860")
    url = options.url
    if options.embedded and "gomulu=1" not in url:
        url += ("&" if parts.query else "?") + "gomulu=1"

    binary = find_browser()
    if not binary:
        print("No Chrome, Chromium, Edge or Brave found. Install one, or set "
              "PANEL_SHOTS_BROWSER to its executable. Without a browser, ask "
              "the human to open the URL and send screenshots.",
              file=sys.stderr)
        return 2
    os.makedirs(options.out, exist_ok=True)
    profile = tempfile.mkdtemp(prefix="panel-shots-")
    process = None
    problems = []
    try:
        process, ws_url = start_browser(binary, profile)
        page = Page(ws_url)
        for domain in ("Page", "Runtime", "Log"):
            page.call(domain + ".enable")
        for width, height in sizes:
            problems += shoot(page, url, width, height, options)
        page.ws.close()
    except BadTarget as error:
        print(error, file=sys.stderr)
        return 2
    except (RuntimeError, ConnectionError, OSError) as error:
        print("could not take the screenshots: %s" % error, file=sys.stderr)
        return 2
    finally:
        if process is not None:
            stop_browser(process, profile)
        shutil.rmtree(profile, ignore_errors=True)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
