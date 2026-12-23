#!/usr/bin/env python3
"""Create, check and back up the user data files of a Haaland checkout.

    python3 data_files.py --repo ~/haaland init          # empty house
    python3 data_files.py --repo ~/haaland check
    python3 data_files.py --repo ~/haaland backup ~/haaland-backup-1

User data is everything a home owner creates and git must never see:
ev/cihazlar.json (devices), ev/odalar.json (rooms), ev/rutinler.json
(routines), ev/gizli.json (secrets and tokens), the allow list, floor plans
and the voice add-on's files. The list is read from kurulum/ortak.sh (the
VERI block the installer itself uses), so it cannot drift from the installer.
The two Docker settings files at the checkout root, .env and
compose.override.yaml, are checked and backed up with it.

init    creates ev/cihazlar.json and ev/gizli.json as {} (an empty house,
        no secrets) with mode 600, only where they do not exist yet. It
        never overwrites. Then runs check.
check   for every user data file that exists: is it ignored by git and not
        tracked, does the JSON parse, are secrets closed to other users, are
        "DOLDUR" (= "fill in") placeholders left, does ev/gizli.json
        still carry the example file's text. For ev/odalar.json also:
        is every key a room id, will the server use every entry, and how
        many of the named rooms hold a device. Prints names, modes and
        counts only.
backup  copies every existing user data file, and the Docker settings
        files, into a NEW directory, keeping relative paths; directories
        700, files 600. `cp -R BACKUP/. CHECKOUT/` puts them back.

File CONTENTS are never printed. Without --repo the checkout is searched
upwards from the current directory, never from this script: a copy of the
skill inside a plugin cache or under /opt/haaland/app sits in a tree that
looks like a checkout and is not the one that holds the home's data.
Standard library only; Python 3.8+.

Exit code: 0 fine; 1 check found problems; 2 wrong usage / no checkout /
backup target exists.
"""
import argparse
import glob
import json
import os
import re
import shutil
import stat
import subprocess
import sys

# Used only if kurulum/ortak.sh cannot be read.
FALLBACK_PATTERNS = (
    "ev/cihazlar.json", "ev/odalar.json", "ev/rutinler.json",
    "ev/gizli.json", "ev/gizli-yedek", "ev/ogrenilen.json",
    "ev/erisim.json", "ev/erisim-gorulen.json", "ev/kahve_profil.zip",
    "ev/*.pem", "ev/*/*-cihazlar.json", "ev/*/*-plan.svg",
    "yazilim/ses-dugumu/cihaz.json", "yazilim/sohbet/hafiza.md",
    "yazilim/sohbet/arsiv",
)
# Settings of the Docker path (compose reads both from the checkout root).
# Not in the installer's list; git-ignored like the user data.
SETTINGS = (".env", "compose.override.yaml")
# Files that hold tokens, keys or MAC addresses: no access for other users.
SECRET = ("ev/gizli.json", "ev/gizli-yedek", "ev/erisim.json",
          "ev/erisim-gorulen.json", "ev/kahve_profil.zip")
MEANING = {
    "ev/cihazlar.json": "devices",
    "ev/odalar.json": "room names and order",
    "ev/rutinler.json": "routines",
    "ev/gizli.json": "secrets and tokens",
    "ev/gizli-yedek": "old copies of secrets",
    "ev/ogrenilen.json": "addresses the server learned",
    "ev/erisim.json": "allow list",
    "ev/erisim-gorulen.json": "recent visitors",
    "ev/kahve_profil.zip": "coffee machine profile",
    "yazilim/ses-dugumu/cihaz.json": "voice node address",
    "yazilim/sohbet/hafiza.md": "assistant memory",
    "yazilim/sohbet/arsiv": "assistant conversation archive",
    ".env": "Docker settings",
    "compose.override.yaml": "Docker settings",
}
PLACEHOLDER = "DOLDUR"
# Same folding as ev/kimlik.py (sade): Turkish letters to ASCII, lower case,
# everything else becomes "_". The server compares rooms in this form.
FOLD = str.maketrans("\u00e7\u011f\u0131\u00f6\u015f\u00fc\u00e2\u00ee\u00fb"
                     "\u00c7\u011e\u0130\u00d6\u015e\u00dc\u00c2\u00ce\u00db",
                     "cgiosuaiucgiosuaiu")
ROOM_NOTE = ("  rooms: ev/odalar.json only gives display names and an order "
             "to rooms. A room\n  shows in the panel once a device record "
             "has that room id in \"oda\" (or the\n  room has a floor plan).")


def is_checkout(path):
    return (os.path.isfile(os.path.join(path, "haaland"))
            and os.path.isfile(os.path.join(path, "ev", "sunucu.py")))


def find_checkout(given):
    if given:
        path = os.path.abspath(os.path.expanduser(given))
        return path if is_checkout(path) else None
    path = os.getcwd()
    while True:
        if is_checkout(path):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            return None
        path = parent


def patterns(repo):
    """The installer's own list of user data (kurulum/ortak.sh, VERI)."""
    try:
        with open(os.path.join(repo, "kurulum", "ortak.sh"),
                  encoding="utf-8") as f:
            found = re.search(r'^VERI="\n(.*?)\n"$', f.read(),
                              re.MULTILINE | re.DOTALL)
    except OSError:
        found = None
    lines = found.group(1).split() if found else []
    return tuple(lines) or FALLBACK_PATTERNS


def existing(repo):
    """Relative paths of the user data that exists (links are skipped)."""
    paths = []
    for pattern in patterns(repo):
        for full in sorted(glob.glob(os.path.join(repo, pattern))):
            if os.path.islink(full):
                continue
            relative = os.path.relpath(full, repo).replace(os.sep, "/")
            if relative not in paths:
                paths.append(relative)
    for relative in SETTINGS:
        full = os.path.join(repo, relative)
        if os.path.isfile(full) and not os.path.islink(full):
            paths.append(relative)
    return paths


def git(repo, *arguments):
    """-> exit code, or None when git or the .git directory is missing."""
    if not os.path.exists(os.path.join(repo, ".git")):
        return None
    try:
        return subprocess.run(
            ("git", "-C", repo) + arguments, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL).returncode
    except OSError:
        return None


def room_id(text, limit=30):
    """The room id the server derives from a device's "oda" value."""
    if not isinstance(text, str):
        return ""
    letters = []
    for letter in text.translate(FOLD).lower():
        if letter.isascii() and letter.isalnum():
            letters.append(letter)
        elif letters and letters[-1] != "_":
            letters.append("_")
    return "".join(letters)[:limit].strip("_")


def rooms_in_use(repo):
    """Room ids used by devices in ev/cihazlar.json; None if unreadable."""
    try:
        with open(os.path.join(repo, "ev", "cihazlar.json"),
                  encoding="utf-8") as f:
            devices = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(devices, dict):
        return None
    return {room_id(d.get("oda")) or "diger"
            for d in devices.values() if isinstance(d, dict)}


def room_notes(data, used):
    """Notes for ev/odalar.json, mirroring what ev/sunucu.py accepts."""
    if not isinstance(data, dict):
        return ["PROBLEM: must be a JSON object, room id to "
                "{\"ad\": name, \"sira\": number}"]
    notes = ["%d room name(s)" % len(data)]
    bad_keys = [k for k in data if not k or room_id(k) != k]
    ignored = 0
    for key, entry in data.items():
        name = entry.get("ad") if isinstance(entry, dict) else None
        order = entry.get("sira") if isinstance(entry, dict) else None
        icon = entry.get("simge") if isinstance(entry, dict) else None
        has_name = isinstance(name, str) and name.strip()
        has_icon = isinstance(icon, str) and icon.strip()
        has_order = (isinstance(order, int) and not isinstance(order, bool)
                     and 0 <= order <= 999)
        if not (has_name or has_icon or has_order):
            ignored += 1
    if used is not None:
        notes.append("%d of them hold a device so far" % len(
            [k for k in data if k in used]))
    if bad_keys:
        notes.append("PROBLEM: %d key(s) are not a room id (lower-case a-z, "
                     "0-9 and _ only); the server never matches them"
                     % len(bad_keys))
    if ignored:
        notes.append("PROBLEM: %d entry(ies) the server ignores (each needs "
                     "at least one of \"ad\": text, \"sira\": 0-999, "
                     "\"simge\": icon name)" % ignored)
    return notes


def example_values_left(repo, data):
    """How many values of ev/gizli.json are still the explanatory text of
    ev/gizli.ornek.json (the example holds sentences, not tokens)."""
    try:
        with open(os.path.join(repo, "ev", "gizli.ornek.json"),
                  encoding="utf-8") as f:
            example = json.load(f)
    except (OSError, ValueError):
        return 0
    if not isinstance(example, dict) or not isinstance(data, dict):
        return 0
    return sum(1 for key, value in data.items()
               if not key.startswith("_") and isinstance(value, str)
               and value and example.get(key) == value)


def count_placeholders(value):
    if isinstance(value, dict):
        return sum(count_placeholders(v) for v in value.values())
    if isinstance(value, list):
        return sum(count_placeholders(v) for v in value)
    return 1 if value == PLACEHOLDER else 0


def check(repo, write=print):
    """-> number of problems."""
    paths = existing(repo)
    problems = 0
    write("User data in %s" % repo)
    if not paths:
        write("  none yet. The server starts with an empty house; "
              "`init` creates the two base files.")
    has_git = git(repo, "rev-parse", "--git-dir") == 0
    has_rooms = False
    for relative in paths:
        full = os.path.join(repo, relative)
        notes = []
        try:
            mode = stat.S_IMODE(os.lstat(full).st_mode)
        except OSError as error:
            write("  %-34s cannot stat: %s" % (relative, error))
            problems += 1
            continue
        if has_git:
            if git(repo, "ls-files", "--error-unmatch", "--", relative) == 0:
                notes.append("PROBLEM: tracked by git; run `git rm --cached "
                             "%s` and never commit it" % relative)
            elif git(repo, "check-ignore", "-q", "--", relative) != 0:
                notes.append("PROBLEM: not ignored by git (.gitignore was "
                             "changed?)")
        if relative in SECRET and mode & 0o077:
            notes.append("PROBLEM: readable by other users; run `chmod %s "
                         "%s`" % ("700" if os.path.isdir(full) else "600",
                                  relative))
        if relative.endswith(".json") and os.path.isfile(full):
            try:
                with open(full, encoding="utf-8") as f:
                    data = json.load(f)
            except PermissionError:
                notes.append("cannot read (owned by the service user: run "
                             "this with sudo)")
                data = None
            except (OSError, ValueError) as error:
                notes.append("PROBLEM: not valid JSON (%s)"
                             % type(error).__name__)
                data = None
            if data is not None:
                if relative == "ev/cihazlar.json":
                    if not isinstance(data, dict):
                        notes.append("PROBLEM: must be a JSON object")
                    else:
                        notes.append("%d device(s)" % len(data))
                if relative == "ev/gizli.json":
                    copied = example_values_left(repo, data)
                    if copied:
                        notes.append("PROBLEM: %d value(s) are still the "
                                     "example's explanatory text, not a "
                                     "secret; remove those keys" % copied)
                if relative == "ev/odalar.json":
                    notes.extend(room_notes(data, rooms_in_use(repo)))
                    has_rooms = True
                left = count_placeholders(data)
                if left:
                    notes.append("PROBLEM: %d value(s) still say %s (\"fill "
                                 "in\")" % (left, PLACEHOLDER))
        problems += sum(1 for n in notes if n.startswith("PROBLEM"))
        write("  %-34s %04o  %-28s %s" % (
            relative, mode, MEANING.get(relative, ""), "; ".join(notes)))
    if has_rooms:
        write(ROOM_NOTE)
    if not has_git:
        write("  (not a git checkout, or git is missing: the git checks "
              "were skipped)")
    write("%d problem(s)." % problems)
    return problems


def init(repo, write=print):
    for relative, mode in (("ev/cihazlar.json", 0o600),
                           ("ev/gizli.json", 0o600)):
        full = os.path.join(repo, relative)
        if os.path.lexists(full):
            write("kept (already there): %s" % relative)
            continue
        fd = os.open(full, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("{}\n")
        os.chmod(full, mode)
        write("created: %s (%04o, empty)" % (relative, mode))
    return check(repo, write)


def backup(repo, target, write=print):
    target = os.path.abspath(os.path.expanduser(target))
    if os.path.lexists(target):
        write("The target exists already: %s (give a new name)" % target)
        return 2
    paths = existing(repo)
    if not paths:
        write("There is no user data to back up in %s." % repo)
        return 0
    os.makedirs(target, mode=0o700)
    for relative in paths:
        source = os.path.join(repo, relative)
        destination = os.path.join(target, relative)
        os.makedirs(os.path.dirname(destination), mode=0o700, exist_ok=True)
        if os.path.isdir(source):
            shutil.copytree(source, destination, symlinks=True)
        else:
            shutil.copy2(source, destination)
        write("copied: %s" % relative)
    for folder, _, files in os.walk(target):
        os.chmod(folder, 0o700)
        for name in files:
            full = os.path.join(folder, name)
            if not os.path.islink(full):
                os.chmod(full, 0o600)
    write("Backup of %d item(s) from %s: %s (directories 700, files 600). "
          "It holds secrets: keep it off shared drives and out of git. It "
          "protects against a dead disk only once it is copied to another "
          "disk or machine." % (len(paths), repo, target))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Create, check and back up Haaland user data files. "
                    "Never prints file contents.")
    parser.add_argument("--repo", help="path of the Haaland checkout "
                        "(default: searched upwards from the current "
                        "directory)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="create empty ev/cihazlar.json and "
                        "ev/gizli.json where missing, then check")
    commands.add_parser("check", help="check ignore rules, modes, JSON and "
                        "placeholders")
    copy = commands.add_parser("backup", help="copy user data to a new "
                               "directory")
    copy.add_argument("target")
    options = parser.parse_args(argv)
    repo = find_checkout(options.repo)
    if repo is None:
        print("No Haaland checkout found %s. A checkout holds the `haaland` "
              "launcher and ev/sunucu.py; pass --repo PATH." % (
                  "at %s" % options.repo if options.repo
                  else "at or above the current directory"),
              file=sys.stderr)
        return 2
    if options.command == "init":
        return 1 if init(repo) else 0
    if options.command == "check":
        return 1 if check(repo) else 0
    return backup(repo, options.target)


if __name__ == "__main__":
    sys.exit(main())
