#!/usr/bin/env python3
"""Show a room description the way the Haaland panel paints it, without a
real server: draw it, load it into the fake-device demo, take screenshots,
stop the demo. One command, nothing left running.

    cd <checkout root>
    python3 <this folder>/demo_preview.py ev/misafir_odasi/misafir_odasi-kroki-cihazlar.json

What it does, in order:
  1. draws the description into a temporary folder; the files under
     ev/<oda>/ are not touched;
  2. starts `python -m ev.panel_demo --salon <that folder>` on 127.0.0.1
     (port: --port, else $EV_DEMO_PORT, else 8780); the demo shows the plan
     as a room of its own, under the room's id and name;
  3. writes panel-phone.png (390x844, dark) and panel-wide.png (1280x900,
     light) into --out, or into a new private temporary folder; the files
     are twice that size in pixels;
  4. stops the demo and deletes the temporary plan copy, also on failure.

It prints the two picture paths. The pictures show the layout of a home:
delete them when the human has seen them.

The room id comes from the file name (<oda>-kroki-cihazlar.json). The demo
has four fake rooms of its own: salon, mutfak, yatak, calisma. A plan with
one of those ids is shown inside that fake room, among its fake devices; the
script says so when it happens.

Run it with the same Python as the drawing tool (3.13 or newer). The demo has
only fake devices and never contacts a real one.

Exit codes: 0 pictures written, 2 bad arguments or the description was
rejected (the drawing tool's messages are printed), 3 no Chrome or Chromium,
4 the demo or the browser failed, 5 the port is already in use.
"""
import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panel_screenshot  # noqa: E402  (same folder)

SHOTS = (("panel-phone.png", 390, 844, "dark"),
         ("panel-wide.png", 1280, 900, "light"))
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))
MARKER_FILE = "-cihazlar.json"      # the tool writes <oda>-cihazlar.json


def port_in_use(port):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
    except OSError:
        return False
    return True


def fetch(url):
    """-> (status, body bytes) or (None, b"") when nothing answers."""
    try:
        with LOCAL.open(url, timeout=5) as reply:
            return reply.status, reply.read()
    except urllib.error.HTTPError as error:
        return error.code, b""
    except (OSError, ValueError):
        return None, b""


def stop(process):
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=10)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Draw a room description, load it into the fake-device "
                    "demo, take a phone and a wide screenshot, stop the demo.")
    parser.add_argument("description",
                        help="ev/<oda>/<oda>-kroki-cihazlar.json; the file "
                             "name gives the room id")
    parser.add_argument("--out", metavar="DIR",
                        help="folder for the pictures (default: a new "
                             "temporary folder)")
    parser.add_argument("--port", type=int,
                        default=int(os.environ.get("EV_DEMO_PORT") or 8780),
                        help="demo port on 127.0.0.1 (default $EV_DEMO_PORT "
                             "or 8780)")
    parser.add_argument("--repo", metavar="DIR", default=".",
                        help="checkout root (default: current directory)")
    parser.add_argument("--wait", type=float, default=4.0,
                        help="seconds to let the panel load (default 4)")
    args = parser.parse_args(argv)

    def fail(code, text):
        print(text, file=sys.stderr)
        return code

    if sys.version_info < (3, 13):
        return fail(2, "this Python is %s; the demo needs 3.13 or newer. Run "
                       "the script with the checkout's Python."
                    % sys.version.split()[0])
    repo = os.path.abspath(args.repo)
    if not os.path.isfile(os.path.join(repo, "ev", "panel_demo.py")):
        return fail(2, "%s is not a Haaland checkout root (no ev/panel_demo.py)"
                       "; cd there or pass --repo" % repo)
    description = os.path.abspath(args.description)
    if not os.path.isfile(description):
        return fail(2, "no such file: %s" % args.description)
    if not 1024 <= args.port <= 65535:
        return fail(2, "--port must be between 1024 and 65535")
    browser = panel_screenshot.find_browser()
    if browser is None:
        return fail(3, "no Chrome or Chromium found; set KROKI_TARAYICI to "
                       "its path, or follow \"No screenshot\" in "
                       "references/troubleshooting.md")
    if port_in_use(args.port):
        return fail(5, "port %d on 127.0.0.1 is already in use; pass another "
                       "one with --port" % args.port)

    copy = tempfile.mkdtemp(prefix="haaland-plan-copy-")
    demo = None
    try:
        drawn = subprocess.run(
            [sys.executable, "-m", "ev.arac.kroki_ciz", description,
             "--cikti", copy],
            cwd=repo, capture_output=True, text=True)
        if drawn.returncode != 0:
            sys.stderr.write(drawn.stderr or drawn.stdout)
            return fail(2, "the description was not drawn; fix it and run "
                           "again")
        written = [name[:-len(MARKER_FILE)] for name in os.listdir(copy)
                   if name.endswith(MARKER_FILE)]
        if len(written) != 1:
            return fail(4, "the drawing tool wrote no marker list into %s"
                        % copy)
        room = written[0]
        with open(os.path.join(copy, room + MARKER_FILE),
                  encoding="utf-8") as handle:
            markers = [c["id"] for c in json.load(handle)["cihazlar"]]

        log = open(os.path.join(copy, "demo.log"), "w", encoding="utf-8")
        demo = subprocess.Popen(
            [sys.executable, "-m", "ev.panel_demo", "--salon", copy],
            cwd=repo, env=dict(os.environ, EV_DEMO_PORT=str(args.port)),
            stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        log.close()
        base = "http://127.0.0.1:%d" % args.port
        deadline = time.time() + 40
        served = None
        while time.time() < deadline and demo.poll() is None:
            status, body = fetch(base + "/kroki/" + room)
            if status == 200:
                served = [c["id"] for c in json.loads(body)["cihazlar"]]
                break
            time.sleep(0.5)
        status, body = fetch(base + "/odalar")
        fake_devices = 0
        if status == 200:
            fake_devices = sum(len(o.get("cihazlar") or ())
                               for o in json.loads(body)
                               if o.get("kimlik") == room)
        if served is None or sorted(served) != sorted(markers):
            with open(os.path.join(copy, "demo.log"), encoding="utf-8",
                      errors="replace") as handle:
                sys.stderr.write(handle.read()[-2000:])
            return fail(4, "the demo did not serve the plan on %s (its last "
                           "output is above)" % base)

        out = os.path.abspath(args.out) if args.out else tempfile.mkdtemp(
            prefix="haaland-plan-preview-")
        os.makedirs(out, exist_ok=True)
        for name, width, height, scheme in SHOTS:
            path = os.path.join(out, name)
            try:
                panel_screenshot.shoot(browser, base + "/", path, width,
                                       height, scheme, room, args.wait)
            except (OSError, ValueError, KeyError) as error:
                return fail(4, "screenshot failed: %s" % error)
            print("%s (%dx%d, %s)" % (path, width, height, scheme))
        print("%d marker(s) on the plan, shown as room \"%s\". Demo stopped."
              % (len(markers), room))
        if fake_devices:
            print("note: \"%s\" is also a room of the demo; the tiles under "
                  "the plan (%d) are the demo's fake devices, and a marker "
                  "whose id a fake device claims shows that device."
                  % (room, fake_devices))
        else:
            print("Markers are dashed (\"henüz bağlı değil\"): the demo's "
                  "fake devices are not bound to them.")
        return 0
    finally:
        if demo is not None and demo.poll() is None:
            stop(demo)
        shutil.rmtree(copy, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
