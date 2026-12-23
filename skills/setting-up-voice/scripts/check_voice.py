#!/usr/bin/env python3
"""Read-only readiness check for the Haaland voice add-on.

Answers "what is still missing before the listener can start?" without
starting it and without printing any secret. It reports only whether a key
or a file is PRESENT, never its value.

Run it with the Python of the install it should check (SKILL_DIR is the
directory of the skill this script belongs to):

  yazilim/.venv/bin/python SKILL_DIR/scripts/check_voice.py

On a box installed with kurulum/kur.sh the data files belong to the service
user, so run the installed copy of this script as that user:

  sudo -u haaland /opt/haaland/app/yazilim/.venv/bin/python \\
      /opt/haaland/app/skills/setting-up-voice/scripts/check_voice.py

Options:
  --repo DIR     the Haaland copy to check. Default, first match: the copy
                 whose environment runs this script (DIR/yazilim/.venv), the
                 current directory or a parent, the copy this script lives
                 in. The first output line names the copy that was chosen.
  --server URL   the home server on this machine, when it is not on port
                 8757 (default http://127.0.0.1:$EV_PORT). Loopback only.
  --talk-test    ALSO send one second of silence through push-to-talk
                 (home server /konus -> listener). With cloud engines this
                 makes one speech-to-text request and may make one
                 text-to-speech request. Ask the human first.

Without --talk-test it contacts nothing but 127.0.0.1 (the home server and
the listener's loopback port). It never contacts the satellite.

Exit code: 0 = nothing required is missing, 1 = something is missing,
2 = usage problem.
"""
import argparse
import ast
import base64
import hashlib
import importlib.util
import io
import json
import os
import stat
import sys
import urllib.error
import urllib.request
import wave
from pathlib import Path

ENV_FILE = Path("/etc/haaland/ortam")          # written by kurulum/kur.sh
SHELL_FILES = (".zshrc", ".zshenv", ".zprofile", ".bashrc", ".bash_profile",
               ".profile")                     # read by ./haaland baslat
REQUIRED = ("numpy", "onnxruntime", "aioesphomeapi", "anthropic", "requests")
OPTIONAL = (("faster_whisper", "local speech-to-text (SES_STT=yerel)"),
            ("sounddevice", "this machine's own microphone"))

LOOPBACK = ("127.0.0.1", "localhost", "::1")

missing = []


def ok(text):
    print("  ok       " + text)


def info(text):
    print("  info     " + text)


def warn(text):
    print("  warn     " + text)


def bad(text):
    missing.append(text)
    print("  MISSING  " + text)


def is_copy(folder):
    try:
        return ((folder / "haaland").is_file()
                and (folder / "yazilim" / "ses").is_dir())
    except OSError:
        return False


def find_repo(given):
    """--repo; else the copy whose environment runs this script; else the
    current directory or a parent; else the copy this script lives in. The
    order matters when the skill is loaded from a plugin: its own folder
    then sits in a second copy of the code that is not the install."""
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


def constant(path, name):
    """A module-level string constant, read without importing the module."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                getattr(t, "id", None) == name for t in node.targets):
            return ast.literal_eval(node.value)
    return None


def check_python():
    print("Python and packages")
    version = "%d.%d" % sys.version_info[:2]
    if sys.version_info >= (3, 13):
        ok("Python %s (%s)" % (version, sys.executable))
    else:
        bad("Python %s is too old; Haaland needs 3.13 or newer. Run this "
            "script with the environment's own interpreter" % version)
    for name in REQUIRED:
        if importlib.util.find_spec(name) is None:
            bad("package %s (install requirements-ses.txt into this "
                "environment)" % name)
    if not any(m.startswith("package ") for m in missing):
        ok("voice packages: " + ", ".join(REQUIRED))
    for name, purpose in OPTIONAL:
        if importlib.util.find_spec(name) is None:
            info("%s not installed: needed only for %s" % (name, purpose))
        else:
            ok("%s installed (%s)" % (name, purpose))


def check_vad(repo):
    print("Speech boundary model (yazilim/ses/silero_vad.onnx)")
    model = repo / "yazilim" / "ses" / "silero_vad.onnx"
    wanted = constant(repo / "yazilim" / "ses" / "vad.py", "MODEL_SHA256")
    try:
        found = hashlib.sha256(model.read_bytes()).hexdigest()
    except FileNotFoundError:
        warn("not downloaded. The listener still starts (log line \"VAD'siz "
             "devam\") and finds the end of speech by loudness alone")
        return
    except OSError as error:
        bad("cannot read the model file (%s)" % error.strerror)
        return
    if found == wanted:
        ok("present, checksum matches ses/vad.py MODEL_SHA256")
    else:
        bad("checksum differs from ses/vad.py MODEL_SHA256: delete the file "
            "and download it again")


def check_satellite(repo):
    print("Satellite settings (yazilim/ses-dugumu/cihaz.json)")
    path = repo / "yazilim" / "ses-dugumu" / "cihaz.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        bad("file not found. The service and --kaynak ag need it; a local "
            "microphone run does not. It comes from pairing a satellite, or "
            "for push-to-talk without one from: satellite_files.py "
            "--new-key --address 127.0.0.1")
        return
    except PermissionError:
        bad("no permission to read it: run this script as the user that "
            "runs the listener (see the top of this script)")
        return
    except (OSError, ValueError):
        bad("not valid JSON")
        return
    absent = [k for k in ("adres", "port", "anahtar") if not data.get(k)] \
        if isinstance(data, dict) else ["adres", "port", "anahtar"]
    if absent:
        bad("missing field(s): " + ", ".join(absent))
        return
    try:
        key_ok = len(base64.b64decode(str(data["anahtar"]), validate=True)) == 32
    except ValueError:
        key_ok = False
    if key_ok:
        ok("adres, port and anahtar are set; the key has the right shape "
           "(value not shown)")
    else:
        bad("anahtar is not a base64 string of 32 bytes; it must equal "
            "api_anahtari in the satellite's secrets.yaml")
    if str(data["adres"]).strip().lower() in LOOPBACK:
        info("adres points at this machine: a placeholder file for "
             "push-to-talk without a satellite. The listener will keep "
             "logging that it cannot reach the satellite; it does not "
             "switch to this machine's microphone for a satellite it never "
             "reached")
    if path.stat().st_mode & (stat.S_IRGRP | stat.S_IROTH):
        warn("the file is readable by other users of this machine and holds "
             "the satellite key: chmod 600 it")


def names_in_env_file():
    names = set()
    for line in ENV_FILE.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            name, value = line.split("=", 1)
            if value.strip().strip("'\""):
                names.add(name.strip())
    return names


def check_keys():
    print("Accounts (presence only, values are never read out)")
    places = {"ELEVENLABS_API_KEY": [], "Claude login": []}
    if os.environ.get("ELEVENLABS_API_KEY"):
        places["ELEVENLABS_API_KEY"].append("this shell's environment")
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        if os.environ.get(name):
            places["Claude login"].append("%s in this shell's environment" % name)
    env_file_unreadable = False
    if ENV_FILE.exists():
        try:
            names = names_in_env_file()
        except OSError:
            env_file_unreadable = True
        else:
            if "ELEVENLABS_API_KEY" in names:
                places["ELEVENLABS_API_KEY"].append(str(ENV_FILE))
            for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
                if name in names:
                    places["Claude login"].append("%s in %s" % (name, ENV_FILE))
    home = Path(os.environ.get("HOME") or Path.home())
    for name in SHELL_FILES:
        try:
            text = (home / name).read_text(errors="replace")
        except OSError:
            continue
        if any(line.lstrip().startswith("export ELEVENLABS_API_KEY=")
               for line in text.splitlines()):
            places["ELEVENLABS_API_KEY"].append("~/%s (read by ./haaland baslat)" % name)
    profile = home / ".config" / "anthropic" / "credentials"
    if profile.is_dir() and any(profile.glob("*.json")):
        places["Claude login"].append("ant auth login profile in ~/.config/anthropic")
    if env_file_unreadable:
        info("%s exists but only root can read it. Ask for the output of: "
             "sudo kurulum/anahtar-gir.sh --durum" % ENV_FILE)
    usable = False
    for what, found in places.items():
        if found:
            ok("%s: found in %s" % (what, "; ".join(found)))
            usable = True
        elif env_file_unreadable:
            info("%s: not visible from here (see the line above)" % what)
        else:
            purpose = ("cloud speech-to-text and text-to-speech"
                       if what == "ELEVENLABS_API_KEY" else "chat (--sohbet)")
            bad("%s: not found. Needed for %s" % (what, purpose))
    if usable:
        info("a key that is already on this machine is not permission to use "
             "it: a started listener bills every spoken turn to these "
             "accounts. Ask the human before starting it")


def get(url, timeout=4):
    request = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            return answer.status, answer.headers, answer.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read()


def check_running(base):
    print("Running services on this machine")
    try:
        _, _, body = get(base + "/cihazlar")
        devices = json.loads(body.decode("utf-8"))
        ok("home server answers on %s with %d device(s)" % (base, len(devices)))
    except (OSError, ValueError):
        warn("home server does not answer on %s. Home commands and "
             "push-to-talk need it. If it runs on another port, pass "
             "--server http://127.0.0.1:PORT" % base)
    talk_port = (os.environ.get("SES_KONUS_PORT") or "8759").strip().lower()
    if talk_port in ("0", "kapali"):
        info("SES_KONUS_PORT turns the push-to-talk port off in this shell")
        return
    try:
        _, headers, _ = get("http://127.0.0.1:%s/" % talk_port)
        server = headers.get("Server", "")
    except OSError:
        warn("no listener on 127.0.0.1:%s: it is not running, or it runs "
             "with SES_KONUS_PORT=0" % talk_port)
        return
    if "haaland-dinleyici" in server:
        ok("listener is running: its push-to-talk port answers on "
           "127.0.0.1:%s" % talk_port)
    else:
        warn("something else than the listener answers on 127.0.0.1:%s"
             % talk_port)


def silence():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(16000)
        out.writeframes(b"\x00\x00" * 16000)
    return buffer.getvalue()


TALK_CODES = {
    404: "this caller counts as a guest (misafir): not expected from 127.0.0.1",
    409: "the listener is busy with another turn; try again in a moment",
    503: "the home server cannot reach the listener: it is not running, or "
         "the two disagree on SES_KONUS_PORT",
    504: "the listener took too long; read its log before trying again",
}


def talk_test(base):
    print("Push-to-talk round trip (one second of silence)")
    request = urllib.request.Request(
        base + "/konus", data=silence(), method="POST",
        headers={"Content-Type": "audio/wav"})
    try:
        with urllib.request.urlopen(request, timeout=100) as answer:
            reply = json.loads(answer.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        bad("HTTP %d: %s" % (error.code, TALK_CODES.get(
            error.code, error.read().decode("utf-8", "replace")[:200])))
        return
    except (OSError, ValueError) as error:
        bad("no answer from %s/konus (%s)" % (base, error))
        return
    state = reply.get("durum")
    spoken = "with audio" if reply.get("ses") else "text only, no audio"
    if state == "bos":
        ok("round trip works: speech-to-text ran and heard nothing, as "
           "expected (reply %s)" % spoken)
    elif state == "sinir":
        warn("the listener answered, but the daily limit "
             "(SOHBET_GUNLUK_SINIR) is used up until midnight or a restart")
    elif state == "hata":
        bad("the listener answered with an error (durum hata): the "
            "speech-to-text engine failed; read the listener log")
    else:
        warn("unexpected answer: durum=%s, heard=%r" % (state, reply.get("duyulan")))


def main():
    parser = argparse.ArgumentParser(
        description="Read-only readiness check for the Haaland voice add-on.")
    parser.add_argument("--repo", default=None,
                        help="the Haaland copy to check (default: the copy "
                             "whose yazilim/.venv runs this script, else "
                             "the current directory, else this script's)")
    parser.add_argument("--server", default=None,
                        help="home server on this machine (default "
                             "http://127.0.0.1:$EV_PORT, port 8757)")
    parser.add_argument("--talk-test", action="store_true",
                        help="also send one second of silence through "
                             "push-to-talk (a paid request with cloud engines)")
    args = parser.parse_args()
    base = (args.server or "http://127.0.0.1:%s"
            % os.environ.get("EV_PORT", "8757")).rstrip("/")
    if urllib.request.urlparse(base).hostname not in LOOPBACK:
        print("check_voice: --server must be this machine (127.0.0.1): the "
              "listener and the home server meet on loopback", file=sys.stderr)
        return 2
    repo = find_repo(args.repo)
    if repo is None or not (repo / "yazilim" / "ses" / "vad.py").is_file():
        print("check_voice: no Haaland copy found (a folder with the haaland "
              "launcher and yazilim/ses); cd into it or pass --repo DIR",
              file=sys.stderr)
        return 2
    print("Checking %s" % repo)
    check_python()
    check_vad(repo)
    check_satellite(repo)
    check_keys()
    check_running(base)
    if args.talk_test:
        talk_test(base)
    print()
    if missing:
        print("%d line(s) marked MISSING above. For reference, the service "
              "(./haaland baslat dinleyici, haaland-dinleyici.service) needs "
              "all of: voice packages, cihaz.json, ELEVENLABS_API_KEY and a "
              "Claude login." % len(missing))
        return 1
    print("Nothing required is missing. Lines marked warn or info need a "
          "decision, not a fix.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
