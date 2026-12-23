#!/usr/bin/env python3
"""Dry run: which layer of the Haaland voice listener would handle a sentence?

The listener (yazilim/ses/dinleyici.py, Dinleyici._yonlendir) tries four
layers in this order and stops at the first match:

  1. music   "müzik modunu aç"           ses/muzik_modu.py  komut_coz
  2. voice   "sesini değiştir"           ses/ses_komut.py   eslestir
  3. home    "salon ışığını kapat"       ev/komut_ev.py     eslestir
  4. chat    everything else             the language model (Claude)

This script calls the same three pure matchers with the text you give and
prints the result. It executes NOTHING: no device acts, no speech-to-text,
no language model, no paid API. It only reads the device and routine lists,
with two GET requests to the home server on this machine, or from files.

Usage (run with the Python that has the voice add-on installed; SKILL_DIR
is the directory of the skill this script belongs to):

  yazilim/.venv/bin/python SKILL_DIR/scripts/route_sentence.py \\
      "salon ışığını kapat" "bana bir fıkra anlat"

  --server URL     home server to read devices from
                   (default http://127.0.0.1:$EV_PORT, port 8757)
  --devices FILE   read devices from a cihazlar.json style file instead
  --routines FILE  with --devices: a rutinler.json style file for triggers
  --repo DIR       the Haaland copy whose matchers are used. Default, first
                   match: the copy whose environment runs this script
                   (DIR/yazilim/.venv), the current directory or a parent,
                   the copy this script lives in

Exit code: 0 = every sentence was evaluated, 2 = usage or setup problem.

Limits: it starts from TEXT, so it says nothing about how speech-to-text
will spell a spoken sentence. Room-cleaning sentences for a vacuum
need the vacuum's room map, which only --devices carries.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path


def is_copy(folder):
    try:
        return ((folder / "haaland").is_file()
                and (folder / "ev" / "komut_ev.py").is_file())
    except OSError:
        return False


def find_repo(given):
    """--repo; else the copy whose environment runs this script; else the
    current directory or a parent; else the copy this script lives in."""
    if given:
        folder = Path(given).expanduser().resolve()
        return folder if is_copy(folder) else None
    starts = [Path(sys.prefix)]
    try:
        starts.append(Path.cwd())
    except OSError:
        pass
    starts.append(Path(__file__).resolve().parent)
    for start in starts:
        for folder in [start] + list(start.parents):
            if is_copy(folder):
                return folder
    return None


def fail(message):
    print("route_sentence: " + message, file=sys.stderr)
    sys.exit(2)


def get_json(url):
    request = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(request, timeout=5) as answer:
        return json.loads(answer.read().decode("utf-8"))


def load_from_server(base):
    host = urllib.request.urlparse(base).hostname or ""
    if host not in ("127.0.0.1", "localhost", "::1"):
        fail("--server must be this machine (127.0.0.1): the listener also "
             "talks to the home server over loopback")
    try:
        devices = get_json(base + "/cihazlar")
        routines = get_json(base + "/rutinler")
    except (urllib.error.URLError, OSError, ValueError) as error:
        fail("home server not reachable at %s (%s). If it runs on another "
             "port, pass --server http://127.0.0.1:PORT (the demo uses 8780). "
             "Without a server, pass --devices ev/cihazlar.json"
             % (base, error))
    return devices, routines


def load_from_files(devices_file, routines_file):
    try:
        devices = json.loads(Path(devices_file).read_text(encoding="utf-8"))
        routines = (json.loads(Path(routines_file).read_text(encoding="utf-8"))
                    if routines_file else {})
    except (OSError, ValueError) as error:
        fail("cannot read %s" % error)
    return devices, routines


def normalise(devices):
    """The matcher needs ad (name), tur (kind), oda (room), takma_adlar."""
    clean = {}
    for key, device in devices.items():
        if not isinstance(device, dict) or "ad" not in device or "tur" not in device:
            continue
        entry = dict(device)
        entry.setdefault("takma_adlar", [])
        entry.setdefault("oda", "")
        clean[key] = entry
    return clean


def main():
    parser = argparse.ArgumentParser(
        description="Dry run of the Haaland voice routing order. Executes nothing.")
    parser.add_argument("sentences", nargs="+", metavar="SENTENCE")
    parser.add_argument("--server", default=None,
                        help="home server on this machine to read devices "
                             "from (default http://127.0.0.1:$EV_PORT, port 8757)")
    parser.add_argument("--devices", default=None,
                        help="read devices from a cihazlar.json style file "
                             "instead of a server")
    parser.add_argument("--routines", default=None,
                        help="with --devices: a rutinler.json style file")
    parser.add_argument("--repo", default=None,
                        help="the Haaland copy whose matchers are used "
                             "(default: the copy whose yazilim/.venv runs "
                             "this script, else the current directory)")
    args = parser.parse_args()

    repo = find_repo(args.repo)
    if repo is None:
        fail("no Haaland copy found (a folder with the haaland launcher and "
             "ev/komut_ev.py); cd into it or pass --repo DIR")
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(repo), str(repo / "yazilim")]
    try:
        from ev import komut_ev
        from ses import dokum_suzgeci, muzik_modu, ses_komut, ses_secimi
    except ImportError as error:
        fail("cannot import the voice modules (%s). Run this script with the "
             "environment that has requirements-ses.txt installed, for "
             "example yazilim/.venv/bin/python" % error)

    if args.devices:
        devices, routines = load_from_files(args.devices, args.routines)
        source = args.devices
    else:
        base = (args.server or "http://127.0.0.1:%s" % os.environ.get("EV_PORT", "8757")).rstrip("/")
        devices, routines = load_from_server(base)
        source = base
    devices = normalise(devices)
    triggers = [(name, r.get("tetik") or []) for name, r in routines.items()
                if isinstance(r, dict)]
    # The listener teaches these names to the voice-command matcher so that
    # "televizyonun sesini kıs" stays a home command (ses/ev_koprusu.py).
    names = []
    for device in devices.values():
        for name in [device["ad"]] + list(device["takma_adlar"]):
            if name and name not in names:
                names.append(name)
    voice_choice = ses_secimi.SesSecimi(durum_dosyasi=None, ortam={})

    print("devices: %d, routines: %d (from %s); rules from %s"
          % (len(devices), len(routines), source, repo))
    if not args.devices and any(d["tur"] == "supurge" for d in devices.values()):
        print("note: vacuum room-cleaning sentences are not evaluated without --devices")
    for sentence in args.sentences:
        print()
        print('"%s"' % sentence)
        dropped = dokum_suzgeci.neden(sentence)
        if dropped:
            print("  -> dropped before routing when heard on the satellite: not "
                  "speech (%s). The turn keeps listening." % dropped)
            continue
        music = muzik_modu.komut_coz(sentence)
        if music:
            print("  -> music mode (no cloud): %s%s. Needs the listener started with --ev."
                  % (music[0], " style " + music[1] if music[1] else ""))
            continue
        voice = ses_komut.eslestir(sentence, voice_choice, names)
        if voice:
            detail = " ".join(getattr(part, "takma_ad", str(part)) for part in voice)
            print("  -> assistant's own voice or volume (no cloud): %s" % detail)
            continue
        home = komut_ev.eslestir(sentence, devices, triggers)
        if home:
            if home["tur"] == "rutin":
                print("  -> home, fast path (no cloud): routine %s" % home["ad"])
            elif home["tur"] == "hava":
                print("  -> home, fast path (no cloud): weather question (%s)" % home["gun"])
            else:
                value = "" if home.get("deger") is None else " value %s" % home["deger"]
                print("  -> home, fast path (no cloud): action %s%s on %s"
                      % (home["eylem"], value, ", ".join(home["cihazlar"])))
            continue
        words = len(sentence.split())
        why = (" (longer than %d words: the home matcher never matches)" % komut_ev.MAKS_KELIME
               if words > komut_ev.MAKS_KELIME else "")
        print("  -> chat: no rule matched%s. Goes to the language model, which "
              "may still act through its ev_kontrol tool. Without --sohbet "
              "nothing happens." % why)
    return 0


if __name__ == "__main__":
    sys.exit(main())
