#!/usr/bin/env python3
"""Write the two files that pair a voice satellite with the Haaland listener,
without ever showing the shared key.

The satellite firmware and the listener must hold the same 32-byte key:

  secrets.yaml  (ESPHome build folder)       api_anahtari: "<key>"
  cihaz.json    (yazilim/ses-dugumu/)        {"adres", "port", "anahtar": "<key>"}

Copying it by hand is where pairing breaks, and pasting it into a chat leaks
it. This script creates the key once, when it creates secrets.yaml, and
afterwards only carries it from one file to the other.

Run it from the root of the Haaland copy whose cihaz.json it should write
(SKILL_DIR is the directory of the skill this script belongs to):

  # before flashing: create secrets.yaml (the address is not known yet)
  python3 SKILL_DIR/scripts/satellite_files.py --esphome-dir ~/home-assistant-voice-pe

  # after the satellite joined the Wi-Fi: create cihaz.json with its address
  python3 SKILL_DIR/scripts/satellite_files.py --esphome-dir ~/home-assistant-voice-pe \\
      --address 192.168.1.50

  # later, when the satellite got another address: only adres changes
  python3 SKILL_DIR/scripts/satellite_files.py --address 192.168.1.51

  # no satellite, push-to-talk from the app only: a placeholder file
  python3 SKILL_DIR/scripts/satellite_files.py --new-key --address 127.0.0.1

Where the key comes from, in this order:
  1. an existing cihaz.json in this copy of Haaland;
  2. the secrets.yaml in --esphome-dir, or the file given with --secrets;
  3. a new random key, ONLY while creating secrets.yaml in --esphome-dir
     (nothing is flashed yet, so nothing can disagree), or with --new-key.
With --address alone and no cihaz.json the script stops: a key invented at
that point would match no flashed satellite.

Rules it follows:
  - An existing key is never replaced. If the two files disagree it changes
    nothing and exits 1.
  - Existing files are never overwritten, except the adres and port fields
    of cihaz.json.
  - New files get mode 600. The key is never printed.
  - secrets.yaml is created with placeholder Wi-Fi values. The human fills
    them in with their own editor; the Wi-Fi password does not go in a chat.

Options:
  --esphome-dir DIR  the home-assistant-voice-pe clone; secrets.yaml is
                     read there, and created there when missing
  --secrets FILE     read the key from this secrets.yaml (never created)
  --address A        write or update cihaz.json with this address
  --port N           default 6053
  --repo DIR         the Haaland copy to write cihaz.json into. Default:
                     the current directory or a parent. The copy this
                     script lives in is never guessed: with a plugin install
                     that is not the checkout. The output names the file.
  --new-key          make a key although no secrets.yaml is involved. No
                     satellite holds it yet: for a placeholder cihaz.json
                     (push-to-talk without a satellite). A satellite flashed
                     later from a secrets.yaml made by this script gets the
                     same key.

Standard library only. Contacts nothing.
Exit code: 0 = done, 1 = the two files hold different keys, 2 = usage, or
no key available.
"""
import argparse
import base64
import ipaddress
import json
import os
import re
import sys
from pathlib import Path

PLACEHOLDER = "CHANGE_ME"
KEY_LINE = re.compile(r"""^\s*api_anahtari\s*:\s*["']?([A-Za-z0-9+/=]+)["']?\s*(#.*)?$""")


def fail(message, code=2):
    print("satellite_files: " + message, file=sys.stderr)
    sys.exit(code)


def is_copy(folder):
    try:
        return ((folder / "haaland").is_file()
                and (folder / "yazilim" / "ses-dugumu").is_dir())
    except OSError:
        return False


def find_repo(given):
    """--repo; else the current directory or a parent. This script writes,
    so the copy is chosen by where it is run, never by which Python runs it
    and never by where the script lives (with a plugin install that is a
    second copy of the code, not the checkout)."""
    if given:
        folder = Path(given).expanduser().resolve()
        return folder if is_copy(folder) else None
    try:
        start = Path.cwd()
    except OSError:
        return None
    for folder in [start] + list(start.parents):
        if is_copy(folder):
            return folder
    return None


def valid(key):
    try:
        return len(base64.b64decode(key, validate=True)) == 32
    except ValueError:
        return False


def write_private(path, text):
    descriptor = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as out:
        out.write(text)


def key_in_secrets(path):
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        fail("cannot read %s (%s)" % (path, error.strerror))
    for line in lines:
        match = KEY_LINE.match(line)
        if match and valid(match.group(1)):
            return match.group(1)
    fail("%s has no usable api_anahtari line. Fix or remove it first" % path)


def main():
    parser = argparse.ArgumentParser(
        description="Create or update secrets.yaml and cihaz.json for the "
                    "voice satellite. Never prints the key.")
    parser.add_argument("--esphome-dir", default=None,
                        help="the home-assistant-voice-pe clone")
    parser.add_argument("--secrets", default=None,
                        help="an existing secrets.yaml to read the key from")
    parser.add_argument("--address", default=None,
                        help="the satellite's address on the home network")
    parser.add_argument("--port", type=int, default=6053)
    parser.add_argument("--repo", default=None,
                        help="the Haaland copy to write cihaz.json into "
                             "(default: the copy the current directory is in)")
    parser.add_argument("--new-key", action="store_true",
                        help="generate a key although no secrets.yaml is "
                             "involved (placeholder file, no satellite yet)")
    args = parser.parse_args()
    if args.esphome_dir and args.secrets:
        fail("give --esphome-dir or --secrets, not both")
    if not args.esphome_dir and not args.address:
        fail("give --esphome-dir (to write secrets.yaml), --address (to "
             "write cihaz.json) or both")

    repo = find_repo(args.repo)
    if repo is None:
        fail("the current directory is not inside a Haaland copy (a folder "
             "with the haaland launcher and yazilim/ses-dugumu). cd to the "
             "checkout root, or pass --repo DIR. Nothing was changed")
    device_file = repo / "yazilim" / "ses-dugumu" / "cihaz.json"

    secrets_file, create_secrets = None, False
    if args.esphome_dir:
        folder = Path(args.esphome_dir).expanduser().resolve()
        if not (folder / "home-assistant-voice.yaml").is_file():
            fail("%s is not a home-assistant-voice-pe clone (no "
                 "home-assistant-voice.yaml in it)" % folder)
        secrets_file = folder / "secrets.yaml"
        create_secrets = not secrets_file.exists()
    elif args.secrets:
        secrets_file = Path(args.secrets).expanduser().resolve()
        if not secrets_file.is_file():
            fail("%s does not exist" % secrets_file)

    device = None
    if device_file.exists():
        try:
            device = json.loads(device_file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            fail("cannot read %s (%s). Fix or remove it first" % (device_file, error))
        if not isinstance(device, dict) or not valid(str(device.get("anahtar", ""))):
            fail("%s has no usable anahtar. Fix or remove it first" % device_file)
    secrets_key = None
    if secrets_file is not None and not create_secrets:
        secrets_key = key_in_secrets(secrets_file)

    if device is not None and secrets_key is not None and device["anahtar"] != secrets_key:
        fail("cihaz.json and secrets.yaml hold DIFFERENT keys. Nothing was "
             "changed. The key in the secrets.yaml the satellite was flashed "
             "with is the right one: if this is that file, remove %s and run "
             "this again" % device_file, code=1)
    have_key = device is not None or secrets_key is not None
    if args.new_key and have_key:
        fail("--new-key refused: a key already exists (%s). An existing key "
             "is never replaced" % ("cihaz.json" if device is not None else "secrets.yaml"))
    if device is not None:
        key, origin = device["anahtar"], "from cihaz.json"
    elif secrets_key is not None:
        key, origin = secrets_key, "from secrets.yaml"
    elif create_secrets:
        key, origin = None, "newly generated for the new secrets.yaml"
    elif args.new_key:
        key, origin = None, "newly generated (--new-key): no satellite holds it yet"
    else:
        fail("no key to write: there is no cihaz.json in %s and no "
             "secrets.yaml was given. Pass --esphome-dir DIR or --secrets "
             "FILE (the secrets.yaml the satellite was flashed with), or "
             "copy the existing cihaz.json here. Nothing was changed"
             % device_file.parent)
    if key is None:
        key = base64.b64encode(os.urandom(32)).decode("ascii")
    print("key: %s (not shown)" % origin)

    if args.esphome_dir:
        if create_secrets:
            write_private(secrets_file,
                          '# Used by haaland-voice.yaml. Keep this file out of git and out of chats.\n'
                          'api_anahtari: "%s"\n'
                          'wifi_ssid: "%s"\n'
                          'wifi_sifre: "%s"\n' % (key, PLACEHOLDER, PLACEHOLDER))
            print("created: %s" % secrets_file)
        else:
            print("kept:    %s" % secrets_file)
        if PLACEHOLDER in secrets_file.read_text(encoding="utf-8"):
            print("todo:    the human sets wifi_ssid and wifi_sifre in that "
                  "file with their own editor before flashing")

    if args.address:
        try:
            ipaddress.ip_address(args.address)
        except ValueError:
            print("warning: %r is a name, not an IP address. Names ending in "
                  ".local do not resolve on every network" % args.address)
        if device is None:
            write_private(device_file, json.dumps(
                {"adres": args.address, "port": args.port, "anahtar": key},
                indent=1) + "\n")
            print("created: %s" % device_file)
        elif device.get("adres") == args.address and device.get("port") == args.port:
            print("kept:    %s (address unchanged)" % device_file)
        else:
            device["adres"], device["port"] = args.address, args.port
            temporary = device_file.with_name(device_file.name + ".new")
            if temporary.exists():
                temporary.unlink()
            write_private(temporary, json.dumps(device, indent=1) + "\n")
            os.replace(str(temporary), str(device_file))
            print("updated: %s (adres and port only, same key)" % device_file)
    elif device is None:
        print("todo:    run again with --address once the satellite is on "
              "the Wi-Fi, to create cihaz.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
