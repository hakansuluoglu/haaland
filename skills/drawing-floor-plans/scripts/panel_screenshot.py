#!/usr/bin/env python3
"""Take a screenshot of the Haaland panel (demo or real server) so an agent
can LOOK at a floor plan the way the panel paints it.

    python3 panel_screenshot.py http://127.0.0.1:8780/ out.png
    python3 panel_screenshot.py URL out.png --room yatak_odasi --width 390 --height 844 --scheme light

It starts a headless Chrome / Chromium with a throw-away profile, opens the
page, optionally selects a room (the panel remembers the selected room in
localStorage under "ev.oda"), waits for the panel to load its data and
writes a PNG. It only reads: it never clicks, so no device is switched.
--width and --height are CSS pixels; the PNG has twice as many pixels
(device scale 2), so small markers stay readable.

Only loopback URLs are accepted unless --allow-remote is given: the panel has
no password, and a screenshot of a real home should stay on this machine.

Browser lookup order: $KROKI_TARAYICI, google-chrome, google-chrome-stable,
chromium, chromium-browser, chrome on PATH, then the macOS application paths.
Exit codes: 0 written, 2 bad arguments, 3 no browser found, 4 browser or page
failed. Standard library only.
"""
import argparse
import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

NAMES = ("google-chrome", "google-chrome-stable", "chromium",
         "chromium-browser", "chrome")
MAC_PATHS = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             "/Applications/Chromium.app/Contents/MacOS/Chromium")
LOOPBACK = ("127.0.0.1", "localhost", "::1")


def find_browser(env=os.environ):
    candidates = [env.get("KROKI_TARAYICI")] + [shutil.which(n) for n in NAMES]
    candidates += list(MAC_PATHS)
    for path in candidates:
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


class DevTools:
    """Minimal Chrome DevTools Protocol client over a hand-made WebSocket."""

    def __init__(self, ws_url, timeout=30):
        parts = urllib.parse.urlparse(ws_url)
        self.sock = socket.create_connection((parts.hostname, parts.port),
                                             timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((
            "GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\n"
            "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
            % (parts.path, parts.hostname, parts.port, key)).encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise OSError("browser closed the connection")
            head += chunk
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise OSError("WebSocket upgrade refused: %r" % head[:80])
        self.buffer = head.split(b"\r\n\r\n", 1)[1]
        self.next_id = 0

    def _read(self, count):
        while len(self.buffer) < count:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise OSError("browser closed the connection")
            self.buffer += chunk
        data, self.buffer = self.buffer[:count], self.buffer[count:]
        return data

    def _send_frame(self, opcode, payload):
        mask = os.urandom(4)
        head = bytes([0x80 | opcode])
        if len(payload) < 126:
            head += bytes([0x80 | len(payload)])
        elif len(payload) < 65536:
            head += bytes([0x80 | 126]) + struct.pack(">H", len(payload))
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", len(payload))
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(head + mask + masked)

    def _message(self):
        text = b""
        while True:
            first, second = self._read(2)
            opcode, length = first & 0x0F, second & 0x7F
            if length == 126:
                length = struct.unpack(">H", self._read(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", self._read(8))[0]
            payload = self._read(length)
            if opcode == 9:                      # ping
                self._send_frame(10, payload)
            elif opcode == 8:
                raise OSError("browser closed the WebSocket")
            elif opcode in (0, 1):
                text += payload
                if first & 0x80:
                    return json.loads(text.decode("utf-8"))

    def call(self, method, **params):
        self.next_id += 1
        self._send_frame(1, json.dumps({"id": self.next_id, "method": method,
                                        "params": params}).encode("utf-8"))
        while True:
            message = self._message()
            if message.get("id") == self.next_id:
                if "error" in message:
                    raise OSError("%s: %s" % (method, message["error"]))
                return message.get("result", {})

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def page_socket(port, deadline):
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/json/list" % port, timeout=5) as reply:
                for target in json.loads(reply.read().decode("utf-8")):
                    if target.get("type") == "page":
                        return target["webSocketDebuggerUrl"]
        except (OSError, ValueError):
            pass
        time.sleep(0.2)
    raise OSError("the browser did not open a page")


def shoot(browser, url, out, width, height, scheme, room, wait):
    profile = tempfile.mkdtemp(prefix="haaland-screenshot-")
    process = subprocess.Popen(
        [browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
         "--no-first-run", "--no-default-browser-check",
         "--remote-debugging-port=0", "--user-data-dir=" + profile,
         "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    client = None
    try:
        deadline = time.time() + 30
        port_file = os.path.join(profile, "DevToolsActivePort")
        while not os.path.isfile(port_file):
            if process.poll() is not None or time.time() > deadline:
                raise OSError("the browser did not start")
            time.sleep(0.1)
        time.sleep(0.2)
        with open(port_file, encoding="utf-8") as handle:
            port = int(handle.readline().strip())
        client = DevTools(page_socket(port, deadline))
        client.call("Emulation.setDeviceMetricsOverride", width=width,
                    height=height, deviceScaleFactor=2, mobile=width < 600)
        if scheme:
            client.call("Emulation.setEmulatedMedia", features=[
                {"name": "prefers-color-scheme", "value": scheme}])
        client.call("Page.enable")
        failed = client.call("Page.navigate", url=url).get("errorText")
        if failed:      # nothing answers there: do not photograph the error
            raise OSError("%s did not load (%s)" % (url, failed))
        time.sleep(wait)
        if room:
            client.call("Runtime.evaluate", expression=(
                "localStorage.setItem('ev.oda', %s); location.reload()"
                % json.dumps(room)))
            time.sleep(wait)
        title = client.call("Runtime.evaluate",
                            expression="document.title")["result"].get("value")
        picture = client.call("Page.captureScreenshot", format="png")
        with open(out, "wb") as handle:
            handle.write(base64.b64decode(picture["data"]))
        return title
    finally:
        if client:
            client.close()
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        shutil.rmtree(profile, ignore_errors=True)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Screenshot the Haaland panel with a headless browser.")
    parser.add_argument("url", help="panel address, e.g. http://127.0.0.1:8780/")
    parser.add_argument("out", help="PNG file to write")
    parser.add_argument("--width", type=int, default=1280,
                        help="viewport width in CSS pixels (390 = phone)")
    parser.add_argument("--height", type=int, default=900)
    parser.add_argument("--scheme", choices=("light", "dark"),
                        help="colour scheme the panel should use")
    parser.add_argument("--room", metavar="ID",
                        help="room id to select before the screenshot")
    parser.add_argument("--wait", type=float, default=4.0,
                        help="seconds to let the panel load (default 4)")
    parser.add_argument("--allow-remote", action="store_true",
                        help="accept a URL that is not on this machine")
    args = parser.parse_args(argv)
    parts = urllib.parse.urlparse(args.url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        print("url must start with http:// or https://", file=sys.stderr)
        return 2
    if parts.hostname not in LOOPBACK and not args.allow_remote:
        print("refusing %s: only loopback addresses are opened unless "
              "--allow-remote is given" % parts.hostname, file=sys.stderr)
        return 2
    if not 200 <= args.width <= 4000 or not 200 <= args.height <= 4000:
        print("width and height must be between 200 and 4000", file=sys.stderr)
        return 2
    browser = find_browser()
    if browser is None:
        print("no Chrome or Chromium found; set KROKI_TARAYICI to its path, "
              "use your own browser tool, or ask the human for a screenshot",
              file=sys.stderr)
        return 3
    try:
        title = shoot(browser, args.url, args.out, args.width, args.height,
                      args.scheme, args.room, args.wait)
    except (OSError, ValueError, KeyError) as error:
        print("screenshot failed: %s" % error, file=sys.stderr)
        return 4
    print("%s (%dx%d, page title: %s)" % (args.out, args.width, args.height,
                                          title))      # the file is 2x
    return 0


if __name__ == "__main__":
    sys.exit(main())
