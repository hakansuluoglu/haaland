#!/usr/bin/env python3
"""Reads a Home Assistant `core.config_entries` file and turns it into
Haaland registry drafts, without ever printing a secret.

Usage (with the Python of the Haaland virtual environment):

    python import_ha_backup.py FILE                    # look only
    python import_ha_backup.py FILE --write-secrets    # also store tokens
    python import_ha_backup.py FILE --repo /path/to/haaland --write-secrets

FILE is Home Assistant's `/config/.storage/core.config_entries` (copied
from the running Home Assistant, or extracted from a backup archive). That
file holds tokens, keys and sometimes account passwords of EVERY
integration in plain JSON: never print it, never paste it into a chat,
delete the copy when done.

What this script does:
  * Xiaomi (`xiaomi_miio`) entries with a host and a token become
    `ev/cihazlar.json` drafts (printed, never written). With
    --write-secrets each token is stored in `ev/gizli.json` under the
    key `miio_token_<id>` (atomic write, file mode 600).
  * Every other integration is listed by name, title and host only, as an
    inventory hint. Their keys are NOT imported: Haaland pairs again with
    its own tools.

How it differs from the repository's `python -m ev.arac.kesfet --ha-yedek
FILE`: both pick the driver from the model and leave out models that no
driver knows, but that tool stores the tokens at once (there is no
look-only run), does not list the other integrations, does not reuse the
id of a device already in cihazlar.json and does not carry the MAC.
Neither prints a token.

The checkout is --repo, else the nearest parent of the current directory
that contains ev/sunucu.py, else the copy this script sits in. With
--write-secrets the last case is refused: a plugin's own copy is not the
home, so run from the checkout root or pass --repo DIR.

Exit code: 0 done (drafts or an inventory were printed), 1 nothing usable
in the file or a write failed, 2 the file or the checkout could not be
read, or --write-secrets without a checkout named by the current directory
or --repo.

Only the standard library and the repository's own `ev` package are used.
"""
import sys

sys.dont_write_bytecode = True

import argparse                     # noqa: E402
import json                         # noqa: E402
import re                           # noqa: E402
from pathlib import Path            # noqa: E402

TOKEN_PATTERN = re.compile(r"^[0-9a-fA-F]{32}$")
# Home Assistant integration -> what to do in Haaland (references/*.md).
HINTS = {
    "hue": "driver hue: pair again, see references/hue.md",
    "webostv": "driver webos: pair again, see references/lg-webos.md",
    "wiz": "driver wiz: no pairing, see references/wiz.md",
    "yeelight": "driver yeelight: no pairing, see references/yeelight.md",
    "cast": "driver cast: no pairing, see references/cast.md",
    "smartthings": "driver smartthings: see references/smartthings.md",
    "home_connect": "coffee machines only, local profile needed: see "
                    "references/home-connect.md",
    "dreame_vacuum": "a Dreame vacuum (custom integration): nothing is "
                     "imported, log in again, see references/dreame.md",
}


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


def new_id(base, taken):
    candidate, number = base, 2
    while candidate in taken:
        candidate = "%s_%d" % (base, number)
        number += 1
    taken.add(candidate)
    return candidate


def convert(entries, existing, modules):
    """-> (drafts {id: record}, tokens {key: value}, skipped [text],
    others [(domain, title, host)])."""
    kimlik, miio, dreame, kamera = modules
    drafts, tokens, skipped, others = {}, {}, [], []
    taken = set(existing)
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        domain = str(entry.get("domain") or "")
        title = str(entry.get("title") or domain or "device")
        data = entry.get("data") if isinstance(entry.get("data"), dict) else {}
        host = data.get("host") if isinstance(data.get("host"), str) else None
        if domain != "xiaomi_miio":
            others.append((domain, title, host))
            continue
        token = data.get("token")
        if not host or not isinstance(token, str):
            skipped.append("%s: no host or no token in the entry (a cloud-"
                           "only or gateway entry)" % title)
            continue
        if not TOKEN_PATTERN.match(token):
            skipped.append("%s: the token is not 32 hex characters" % title)
            continue
        model = data.get("model") if isinstance(data.get("model"), str) \
            else None
        if model in miio.MODELLER:
            driver, kind, prefix = "miio", "temizleyici", "temizleyici"
        elif model in dreame.MODELLER:
            driver, kind, prefix = "dreame", "supurge", "supurge"
        elif model in kamera.MODELLER:
            skipped.append("%s (%s): the camera driver does not use the "
                           "local token; see references/xiaomi.md" % (title,
                                                                      model))
            continue
        elif model:
            skipped.append("%s: no driver knows the model %s. Token not "
                           "imported. See references/drivers.md and the "
                           "writing-device-drivers skill" % (title, model))
            continue
        else:
            driver, kind, prefix = "miio", "diger", "xiaomi"
        already = next((i for i, r in existing.items()
                        if isinstance(r, dict) and r.get("surucu") == driver
                        and r.get("adres") == host), None)
        ident = already or new_id(kimlik.sade(title) or prefix, taken)
        key = (existing.get(ident) or {}).get("token_adi") \
            or "miio_token_" + ident
        tokens[key] = token
        if already:
            skipped.append("%s: already in cihazlar.json as %s (only its "
                           "token is offered)" % (title, ident))
            continue
        record = {"ad": title, "takma_adlar": [], "oda": "DOLDUR",
                  "tur": kind, "surucu": driver, "adres": host,
                  "token_adi": key}
        if model:
            record["model"] = model
        mac = data.get("mac")
        if isinstance(mac, str) and mac:
            record["mac"] = mac
        drafts[ident] = record
    return drafts, tokens, skipped, others


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Home Assistant core.config_entries -> Haaland drafts. "
                    "Never prints a secret.")
    parser.add_argument("file", metavar="FILE",
                        help="Home Assistant's .storage/core.config_entries")
    parser.add_argument("--repo", metavar="DIR",
                        help="the Haaland checkout (folder containing ev/)")
    parser.add_argument("--data-dir", metavar="DIR",
                        help="folder of the user data files, if not "
                             "<repo>/ev")
    parser.add_argument("--write-secrets", action="store_true",
                        help="store the found tokens in gizli.json "
                             "(mode 600); without it nothing is written")
    parser.add_argument("--replace", action="store_true",
                        help="with --write-secrets: overwrite keys that "
                             "already exist in gizli.json")
    args = parser.parse_args(argv)

    repo, found_by = find_repo(args.repo)
    if repo is None:
        print("No Haaland checkout found (a folder containing ev/sunucu.py). "
              "Run from the checkout root or pass --repo DIR.",
              file=sys.stderr)
        return 2
    if found_by == "script" and args.write_secrets and not args.data_dir:
        print("No Haaland checkout in the current directory; the only one "
              "found is the copy this script sits in (%s). Secrets are not "
              "written there by guess: run from the checkout root or pass "
              "--repo DIR." % repo, file=sys.stderr)
        return 2
    sys.path.insert(0, str(repo))
    try:
        from ev import kimlik
        from ev.arac import hue_esle
        from ev.suruculer import dreame, miio, xiaomi_kamera
    except Exception as problem:
        print("Could not import the Haaland code from %s (%s: %s).\nRun "
              "this script with the Python of the Haaland virtual "
              "environment." % (repo, type(problem).__name__, problem),
              file=sys.stderr)
        return 2
    data_dir = (Path(args.data_dir).expanduser().resolve() if args.data_dir
                else repo / "ev")
    try:
        backup = json.loads(Path(args.file).expanduser().read_text(
            encoding="utf-8"))
        entries = backup["data"]["entries"]
        if not isinstance(entries, list):
            raise TypeError("entries is not a list")
    except (OSError, ValueError, KeyError, TypeError) as problem:
        # the exception text of a JSON error can quote file content: keep
        # only its type
        print("Cannot read %s as a core.config_entries file (%s). Expected "
              "JSON with data.entries." % (args.file,
                                           type(problem).__name__),
              file=sys.stderr)
        return 2
    try:
        existing = json.loads((data_dir / "cihazlar.json").read_text(
            encoding="utf-8"))
        if not isinstance(existing, dict):
            existing = {}
    except (OSError, ValueError):
        existing = {}

    drafts, tokens, skipped, others = convert(
        entries, existing, (kimlik, miio, dreame, xiaomi_kamera))

    print("Home Assistant import (%d entries read)" % len(entries))
    print("  checkout: %s" % repo)
    if others:
        print("\nOther integrations found (inventory only; nothing imported):")
        for domain, title, host in sorted(others, key=lambda o: o[0]):
            print("  %-18s %-28s %-15s %s" % (
                domain, title[:28], host or "-",
                HINTS.get(domain, "")))
    for line in skipped:
        print("skipped: " + line)
    if drafts:
        print("\nDrafts for ev/cihazlar.json (review, fill in every DOLDUR, "
              "then merge by hand):")
        print(json.dumps(drafts, indent=2, ensure_ascii=False))
    if not tokens:
        print("\nNo usable Xiaomi token found.")
        return 1 if not others else 0

    names = sorted(tokens)
    if not args.write_secrets:
        print("\n%d token(s) found for: %s" % (len(names), ", ".join(names)))
        print("Nothing was written. Re-run with --write-secrets to store "
              "them in %s." % (data_dir / "gizli.json"))
        return 0
    target = data_dir / "gizli.json"
    try:
        present = hue_esle.gizli_oku(target)
    except ValueError:
        print("%s is not valid JSON; fix it first. Nothing written."
              % target, file=sys.stderr)
        return 1
    written, kept = [], []
    for name in names:
        if present.get(name) and present[name] != tokens[name] \
                and not args.replace:
            kept.append(name)
            continue
        try:
            hue_esle.gizli_yaz(tokens[name], target, ad=name)
        except OSError as problem:
            print("Could not write %s (%s). Stopped." % (
                target, type(problem).__name__), file=sys.stderr)
            return 1
        written.append(name)
    print("\nStored in %s (mode 600): %s" % (target,
                                              ", ".join(written) or "nothing"))
    if kept:
        print("Kept the existing value of: %s (use --replace to overwrite)"
              % ", ".join(kept))
    print("Now delete your copy of the Home Assistant file.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
