#!/usr/bin/env python3
"""A rehearsal copy of the Haaland home server: no real device, no real secret.

Use it to try device records, room names and routines before the devices can
be paired, or on a machine that is not on the home network.

    python rehearsal_home.py DIR              # make the copy
    python rehearsal_home.py DIR --run        # check it, then start its server
    python rehearsal_home.py DIR --check      # only the check

The checkout to copy from is --repo, else the nearest parent of the current
directory that contains ev/sunucu.py, else the copy this script sits in. The
records of a rehearsal are written into DIR/ev, never into the checkout.

Make: copies the `ev` package of the checkout into DIR/ev WITHOUT the user
data files (devices, rooms, routines, secrets, learned addresses, access
lists, certificates, the coffee machine profile, floor plans), and creates
an empty DIR/ev/cihazlar.json and DIR/ev/gizli.json (mode 600).

Run: refuses to start unless every record is harmless on a real network:
  - every `adres` is a documentation address (192.0.2.x, 198.51.100.x,
    203.0.113.x) or a loopback address;
  - no record is without `adres` (a cloud driver would send whatever is in
    gizli.json to the vendor). A vacuum that lives in the Dreamehome cloud
    can stand in with the local record shape (references/rehearsal.md);
  - gizli.json holds only keys of local drivers.
Then it starts `python -m ev.sunucu` from DIR, in the foreground, bound to
127.0.0.1, with address repair and the scheduler off, its state files in
DIR/state and the voice forwarder off. Stop it with Ctrl+C (or kill the
process when it was started in the background).

Run this script with the Python of the Haaland virtual environment. Only the
standard library is used here; the server needs the repository's packages.

Exit code: 0 done, 1 the rehearsal home was refused, 2 wrong usage or the
checkout was not found.
"""
import sys

sys.dont_write_bytecode = True

import argparse                     # noqa: E402
import fnmatch                      # noqa: E402
import ipaddress                    # noqa: E402
import json                         # noqa: E402
import os                           # noqa: E402
import shutil                       # noqa: E402
from pathlib import Path            # noqa: E402

MARKER = ".haaland-rehearsal"
DEFAULT_PORT = 8790
SAFE_NETS = tuple(ipaddress.ip_network(n) for n in (
    "192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "127.0.0.0/8"))
# Top-level entries of ev/ that are user data (the repository's .gitignore).
USER_DATA = ("*.json", "*.json.*", "*.pem", "*.zip", "*.yeni", "*.yedek",
             "*.bozuk", "gizli-yedek")
# One level down (ev/<room>/): the home's floor plans.
ROOM_DATA = ("*-cihazlar.json", "*.svg", "*-ustten.png", "*-duvarlar.png",
             "*-plan.png", "ekran-taslagi.png")
KEPT = ("*.ornek.*",)
SKIPPED_EVERYWHERE = ("__pycache__", "tests", ".DS_Store")
# gizli.json keys of drivers that only talk to the record's own address.
LOCAL_SECRET_KEYS = ("hue_anahtar", "webos_anahtar")
LOCAL_SECRET_PREFIXES = ("miio_token_", "samsung_klima_token_", "_")


def find_repo(given):
    """-> (checkout, found_by). The checkout is --repo, else the nearest
    parent of the current directory that contains ev/sunucu.py, else the
    nearest such parent of this script. found_by is "option", "cwd" or
    "script"; (None, None) when there is none."""
    if given:
        candidates = [("option", Path(given).expanduser())]
    else:
        here = Path.cwd()
        candidates = [("cwd", f) for f in [here] + list(here.parents)]
        candidates += [("script", f)
                       for f in Path(__file__).resolve().parents]
    for found_by, folder in candidates:
        if (folder / "ev" / "sunucu.py").is_file():
            return folder.resolve(), found_by
    return None, None


def _skip(source_ev):
    def chooser(folder, names):
        skipped = [n for n in names if n in SKIPPED_EVERYWHERE]
        here = Path(folder).resolve()
        patterns = (USER_DATA if here == source_ev
                    else ROOM_DATA if here.parent == source_ev else ())
        for name in names:
            if any(fnmatch.fnmatch(name, p) for p in KEPT):
                continue
            if any(fnmatch.fnmatch(name, p) for p in patterns):
                skipped.append(name)
        return skipped
    return chooser


def make(target, repo):
    if target.exists() and any(target.iterdir()):
        print("%s exists and is not empty. Choose a new directory."
              % target, file=sys.stderr)
        return 2
    if target == repo or repo in target.parents:
        print("The rehearsal copy must live outside the checkout (%s)."
              % repo, file=sys.stderr)
        return 2
    target.mkdir(parents=True, exist_ok=True)
    source_ev = repo / "ev"
    shutil.copytree(source_ev, target / "ev", ignore=_skip(source_ev))
    (target / "state").mkdir()
    (target / MARKER).write_text("rehearsal copy of %s\n" % repo,
                                 encoding="utf-8")
    (target / "ev" / "cihazlar.json").write_text("{}\n", encoding="utf-8")
    secrets = target / "ev" / "gizli.json"
    handle = os.open(secrets, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        out.write("{}\n")
    print("Rehearsal copy made: %s" % target)
    print("  code:    copied from %s" % repo)
    print("  devices: %s (empty)" % (target / "ev" / "cihazlar.json"))
    print("  secrets: %s (empty, mode 600)" % secrets)
    print("No user data file was copied.")
    print("Next: write records with documentation addresses (192.0.2.x), "
          "then")
    print("  %s %s %s --run" % (sys.executable, Path(__file__).resolve(),
                                target))
    return 0


def _load(path, problems):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as problem:
        problems.append("%s is not readable JSON: %s" % (path.name, problem))
        return {}
    if not isinstance(data, dict):
        problems.append("%s: top level must be a JSON object" % path.name)
        return {}
    return data


def _safe_address(value):
    try:
        address = ipaddress.ip_address(value)
    except (ValueError, TypeError):
        return False
    return any(address in net for net in SAFE_NETS)


def check(target):
    """-> list of reasons why this home must not be started as a rehearsal."""
    problems = []
    if not (target / MARKER).is_file():
        return ["%s was not made by this script (no %s file). A real "
                "install is never started as a rehearsal." % (target, MARKER)]
    devices = _load(target / "ev" / "cihazlar.json", problems)
    secrets = _load(target / "ev" / "gizli.json", problems)
    for ident, record in devices.items():
        if not isinstance(record, dict):
            problems.append("%s: the record must be a JSON object" % ident)
            continue
        address = record.get("adres")
        if not address:
            problems.append(
                "%s: no adres. A record without an address is a cloud "
                "device; its driver would contact the vendor. Leave cloud "
                "devices out of a rehearsal (a Dreamehome vacuum can stand "
                "in with the local record shape: references/rehearsal.md)."
                % ident)
        elif not _safe_address(address):
            problems.append(
                "%s: adres %s is not a documentation address. The server "
                "would contact whatever answers there. Use 192.0.2.x."
                % (ident, address))
    for key in secrets:
        if key in LOCAL_SECRET_KEYS or key.startswith(LOCAL_SECRET_PREFIXES):
            continue
        problems.append(
            "gizli.json: key %r belongs to a cloud driver or to phone "
            "notifications; the server would send it out. Remove it." % key)
    return problems


def run(target, port):
    problems = check(target)
    if problems:
        print("Refused: this home is not safe to start as a rehearsal.",
              file=sys.stderr)
        for line in problems:
            print("  - " + line, file=sys.stderr)
        return 1
    env = dict(os.environ)
    env.update({
        "EV_HOST": "127.0.0.1", "EV_PORT": str(port),
        "EV_ONARIM": "0", "EV_ZAMANLAYICI": "0", "SES_KONUS_PORT": "0",
        "HAALAND_DURUM_DIZINI": str(target / "state"),
        "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1",
    })
    env.pop("EV_ERISIM_KILIT", None)
    print("Rehearsal server: http://127.0.0.1:%d  (fake home, Ctrl+C stops)"
          % port, flush=True)
    os.chdir(target)
    os.execve(sys.executable, [sys.executable, "-m", "ev.sunucu"], env)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Make, check or start a rehearsal copy of the Haaland "
                    "home server: documentation addresses only, no cloud "
                    "driver, bound to 127.0.0.1.")
    parser.add_argument("dir", metavar="DIR",
                        help="the rehearsal directory, outside the checkout")
    parser.add_argument("--repo", metavar="DIR",
                        help="the Haaland checkout to copy from. Default: "
                             "found from the current directory or this "
                             "script's location")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--run", action="store_true",
                      help="check the rehearsal home, then start its server "
                           "in the foreground")
    mode.add_argument("--check", action="store_true",
                      help="only say whether --run would start it")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help="port for --run (default %d; never the live "
                             "server's port)" % DEFAULT_PORT)
    args = parser.parse_args(argv)
    target = Path(args.dir).expanduser().resolve()
    if args.check:
        problems = check(target)
        for line in problems:
            print("  - " + line)
        print("Refused: fix the lines above." if problems
              else "Safe to start with --run.")
        return 1 if problems else 0
    if args.run:
        return run(target, args.port)
    repo, _ = find_repo(args.repo)
    if repo is None:
        print("No Haaland checkout found (a folder containing ev/sunucu.py). "
              "Run from the checkout root or pass --repo DIR.",
              file=sys.stderr)
        return 2
    return make(target, repo)


if __name__ == "__main__":
    sys.exit(main())
