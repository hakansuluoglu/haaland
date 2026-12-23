#!/usr/bin/env python3
"""Offline check of a Haaland home registry, before the server is restarted.

Usage (with the Python of the Haaland virtual environment):

    python /path/to/check_home.py                      # from the checkout root
    python /path/to/check_home.py --repo /path/to/haaland
    python /path/to/check_home.py --repo /opt/haaland/app --json
    python /path/to/check_home.py --say "salondaki lambayı kapat"

The checkout is --repo, else the nearest parent of the current directory
that contains ev/sunucu.py, else the copy this script sits in (the report
then says so: a plugin's own copy holds nobody's devices).

What it does: reads ev/cihazlar.json (devices), ev/gizli.json (secrets),
ev/odalar.json (rooms) and ev/rutinler.json (routines) and builds every
driver exactly the way the server does at start-up. It reports, per device,
what would make the server refuse to start (exit code 2 of `python -m
ev.sunucu`) and what would make the device unusable or unrepairable later.
It also marks made-up values (documentation addresses such as 192.0.2.x,
all-zero ids, "placeholder" secrets) as REHEARSAL: fine in a rehearsal copy,
useless on a real device. In a rehearsal copy (made by rehearsal_home.py) a
missing coffee machine profile or air conditioner certificate is a REHEARSAL
line too, not an error.

What it cannot check, because that needs the device: that an address
answers, that a secret is accepted, that a hue_id, st_id or did exists.

--say SENTENCE runs one sentence through the server's built-in (Turkish)
command grammar and prints which devices or routine it WOULD reach. Nothing
is sent.

What it never does: it opens no network connection (socket creation is
blocked while it runs), it changes no file, and it never prints a secret
value (only the NAMES of keys in gizli.json).

Exit code: 0 no errors (warnings allowed), 1 at least one error,
2 the checkout or its Python packages could not be loaded.

Only the standard library and the repository's own `ev` package are used.
"""
import sys

sys.dont_write_bytecode = True      # never leave __pycache__ in the checkout

import argparse                     # noqa: E402
import ipaddress                    # noqa: E402
import json                         # noqa: E402
import re                           # noqa: E402
import socket                       # noqa: E402
import stat                         # noqa: E402
import subprocess                   # noqa: E402
from pathlib import Path            # noqa: E402

PLACEHOLDER = "DOLDUR"              # "fill in" marker of the *.ornek.json files
KNOWN_TYPES = ("isik", "klima", "soundbar", "tv", "supurge", "temizleyici",
               "kahve", "kamera", "priz", "diger")
# Drivers that talk to a LAN address; "dreame" only without baglanti=dreamehome.
LOCAL_DRIVERS = ("wiz", "yeelight", "hue", "cast", "webos", "samsung_klima",
                 "miio", "xiaomi_kamera", "homeconnect_yerel")
# Registry fields that identify a device for address repair (ev/onarim.py).
IDENTITY_FIELDS = {
    "wiz": ("mac",), "yeelight": ("yeelight_id", "mac"),
    "hue": ("kopru_kimligi",), "cast": ("cast_kimligi", "mac"),
    "webos": ("mac",), "samsung_klima": ("parmak_izi", "mac"),
    "miio": ("miio_kimligi", "mac"), "dreame": ("miio_kimligi", "mac"),
    "xiaomi_kamera": ("miio_kimligi", "mac"), "homeconnect_yerel": ("mac",),
}
ID_PATTERN = re.compile(r"^[a-z0-9_]+$")
USER_FILES = ("cihazlar.json", "gizli.json", "odalar.json", "rutinler.json")
REHEARSAL_MARKER = ".haaland-rehearsal"     # written by rehearsal_home.py
FOUND_BY_SCRIPT = ("No Haaland checkout in the current directory: this is "
                   "the copy the script itself sits in. If that is not the "
                   "home you mean, run from the checkout root or pass "
                   "--repo DIR.")
# Addresses no real device can have: the three documentation ranges
# (TEST-NET-1/2/3), loopback and 0.0.0.0.
REHEARSAL_NETS = tuple(ipaddress.ip_network(n) for n in (
    "192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "127.0.0.0/8",
    "0.0.0.0/32"))
# Values only a pairing tool, the device or the vendor account can supply.
DEVICE_GIVEN_FIELDS = ("hue_id", "kopru_kimligi", "parmak_izi", "st_id",
                       "did", "mac")
NOT_CHECKED = ("Not checked, because it needs the device: that each address "
               "answers, that each secret is accepted, and that ids taken "
               "from a device or account (hue_id, kopru_kimligi, parmak_izi, "
               "st_id, did) exist there. Verify each device against the "
               "running server.")


class Report:
    def __init__(self):
        self.errors, self.warnings, self.notes = [], [], []
        self.rehearsal = []
        self.devices = {}

    def error(self, where, text):
        self.errors.append((where, text))

    def warn(self, where, text):
        self.warnings.append((where, text))

    def note(self, where, text):
        self.notes.append((where, text))

    def made_up(self, where, text):
        self.rehearsal.append((where, text))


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


class _Offline(socket.socket):
    """Stands in for socket.socket while drivers are built: the check must
    stay offline even if a driver tried to connect in its constructor."""

    def __init__(self, *args, **kwargs):
        raise OSError("check_home.py is offline: a driver tried to open a "
                      "network connection while being built")


def read_json(path, report, where):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except PermissionError:
        report.error(where, "cannot read %s (permission denied): run this "
                            "check as the user that owns the file" % path.name)
    except (OSError, ValueError) as problem:
        report.error(where, "%s is not valid JSON: %s" % (path.name, problem))
    return None


def is_ipv4(value):
    try:
        return ipaddress.ip_address(value).version == 4
    except (ValueError, TypeError):
        return False


def is_rehearsal_address(value):
    try:
        address = ipaddress.ip_address(value)
    except (ValueError, TypeError):
        return False
    return any(address in net for net in REHEARSAL_NETS)


def looks_made_up(value):
    """A value somebody invented to get past a check: the word placeholder,
    or one character repeated (00000000-0000-…, aaaa…)."""
    if isinstance(value, list):
        return any(looks_made_up(item) for item in value)
    if not isinstance(value, str):
        return False
    if "placeholder" in value.lower():
        return True
    bare = re.sub(r"[^0-9a-z]", "", value.lower())
    return len(bare) >= 6 and len(set(bare)) == 1


def redact(text, secrets):
    """Driver messages name keys, never values; this is the last line of
    defence in case a value ever ends up in an exception text."""
    text = str(text)
    for value in secrets:
        if isinstance(value, str) and len(value) >= 6:
            text = text.replace(value, "***")
    return text


def secret_values(node):
    if isinstance(node, dict):
        for value in node.values():
            yield from secret_values(value)
    elif isinstance(node, list):
        for value in node:
            yield from secret_values(value)
    elif isinstance(node, str):
        yield node


def check_secrets(data_dir, repo, report):
    path = data_dir / "gizli.json"
    secrets = read_json(path, report, "gizli.json")
    if secrets is None:
        if not path.exists():
            report.note("gizli.json", "missing: fine while no device needs a "
                                      "secret; pairing tools create it")
        return {}
    if not isinstance(secrets, dict):
        report.error("gizli.json", "top level must be a JSON object")
        return {}
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        report.warn("gizli.json", "file mode is %o, readable by other users: "
                                  "run `chmod 600 %s`" % (mode, path))
    example = read_json(repo / "ev" / "gizli.ornek.json", Report(), "") or {}
    for key, value in secrets.items():
        if key.startswith("_"):
            continue
        if isinstance(value, str) and value and value == example.get(key):
            report.error("gizli.json", "key %r still holds the explanatory "
                                       "text copied from gizli.ornek.json. "
                                       "Drivers would send that text as a "
                                       "real secret: delete the key and run "
                                       "the pairing tool" % key)
        elif isinstance(value, str) and PLACEHOLDER in value:
            report.error("gizli.json", "key %r holds the placeholder %s"
                         % (key, PLACEHOLDER))
        elif key == "smartthings_token" and (
                not isinstance(value, str) or not value.strip()
                or any(c.isspace() for c in value)):
            report.error("gizli.json", "key 'smartthings_token' is not a "
                                       "token (empty, or it has spaces): "
                                       "the driver refuses it and every "
                                       "SmartThings request fails")
        elif looks_made_up(value):
            report.made_up("gizli.json", "key %r holds a made-up value, not "
                                         "one stored by a pairing tool" % key)
    # Key NAMES only: lets an agent confirm that a pairing tool stored its
    # secret without ever opening the file.
    report.secret_names = sorted(k for k in secrets if not k.startswith("_"))
    return secrets


def check_record_shape(ident, record, report):
    """Checks that do not need the driver. Returns False when the record is
    too broken to build a driver from."""
    if not isinstance(record, dict):
        report.error(ident, "the entry must be a JSON object")
        return False
    if not ID_PATTERN.match(ident):
        report.warn(ident, "id should use only a-z, 0-9 and _ (it appears in "
                           "URLs and routine steps)")
    usable = True
    for field in ("ad", "oda", "tur", "surucu"):
        if field not in record:
            report.error(ident, "required field missing: %s" % field)
            usable = False
        elif not isinstance(record[field], str) or not record[field].strip():
            report.error(ident, "field %s must be a non-empty string" % field)
            usable = False
    for field, value in record.items():
        if PLACEHOLDER in json.dumps(value, ensure_ascii=False):
            report.error(ident, "field %s still holds the placeholder %s"
                         % (field, PLACEHOLDER))
    names = record.get("takma_adlar", [])
    if not isinstance(names, list) or not all(isinstance(n, str)
                                              for n in names):
        report.error(ident, "takma_adlar must be a list of strings")
    if isinstance(record.get("tur"), str) and record["tur"] not in KNOWN_TYPES:
        report.warn(ident, "tur %r is not one of %s: the panel gives it "
                           "the generic card and Turkish voice commands by "
                           "device type will not find it"
                    % (record["tur"], ", ".join(KNOWN_TYPES)))
    room = record.get("oda")
    if isinstance(room, str) and len(room.split()) > 1:
        report.warn(ident, "oda %r has more than one word: Turkish voice "
                           "commands match the room as ONE word. Use one "
                           "word here and put the display name into "
                           "odalar.json" % room)
    if "ozel" in record and record["ozel"] not in (True, False, None):
        report.warn(ident, "ozel should be true or false; any other value "
                           "hides the device from guests")
    if "kroki" in record and not isinstance(record["kroki"], str):
        report.warn(ident, "kroki must be the id of a marker in the room's "
                           "floor-plan file (a string)")
    return usable


def check_driver_fields(ident, record, secrets, data_dir, report,
                        rehearsal=False):
    driver = record.get("surucu")
    cloud_vacuum = driver == "dreame" and record.get("baglanti") == "dreamehome"
    local = driver in LOCAL_DRIVERS or (driver == "dreame" and not cloud_vacuum)
    address = record.get("adres")
    if local:
        if not address:
            report.error(ident, "driver %s needs adres (the device's IPv4 "
                                "address)" % driver)
        elif not is_ipv4(address) and PLACEHOLDER not in str(address):
            report.warn(ident, "adres %r is not an IPv4 address; address "
                               "repair only handles IPv4" % (address,))
        elif is_rehearsal_address(address):
            report.made_up(ident, "adres %s is a documentation or loopback "
                                  "address: no real device answers there"
                           % address)
    elif address:
        report.warn(ident, "driver %s is a cloud driver and ignores adres; "
                           "a record with adres is treated as a local device "
                           "by the home-network check" % driver)
    for field in DEVICE_GIVEN_FIELDS:
        if looks_made_up(record.get(field)):
            report.made_up(ident, "%s looks made up; the real value comes "
                                  "from the pairing tool or the device"
                           % field)
    if driver == "webos":
        macs = record.get("mac")
        if isinstance(macs, str):
            report.error(ident, "mac must be a LIST of strings for webos "
                                "(the pairing tool writes it); a plain "
                                "string breaks wake-on-LAN")
        elif not macs:
            report.warn(ident, "mac is empty: `ac` (wake-on-LAN) cannot turn "
                               "the TV on. Run the pairing tool while the TV "
                               "is on")
    if driver == "smartthings" and not record.get("st_id"):
        report.error(ident, "driver smartthings needs st_id (list them with "
                            "`python -m ev.arac.kesfet --smartthings`)")
    if driver == "homeconnect_yerel":
        if not record.get("mac"):
            report.warn(ident, "mac missing: address repair can only find "
                               "the coffee machine by MAC")
        profile = Path(record.get("profil") or "kahve_profil.zip")
        if not profile.is_absolute():
            profile = data_dir / profile
        if not profile.is_file() and rehearsal:
            report.made_up(ident, "no profile zip (%s): expected in a "
                                  "rehearsal; state reads and actions answer "
                                  "with an error" % profile.name)
        elif not profile.is_file():
            report.error(ident, "profile zip not found at %s: the driver "
                                "builds but every action fails" % profile)
    if driver == "samsung_klima":
        try:
            from ev.suruculer import samsung_klima
            cert = samsung_klima.sertifika_yolu(record)
            if not cert.is_file() and rehearsal:
                report.made_up(ident, "no client certificate (%s): expected "
                                      "in a rehearsal; state reads and "
                                      "actions answer with an error"
                               % cert.name)
            elif not cert.is_file():
                report.error(ident, "client certificate not found at %s: "
                                    "every request to the AC fails" % cert)
        except Exception as problem:     # never let a helper break the check
            report.note(ident, "certificate path not checked (%s)"
                        % type(problem).__name__)
        if not record.get("parmak_izi"):
            report.warn(ident, "parmak_izi missing: the token is not pinned "
                               "to this AC and address repair cannot "
                               "identify it. The pairing tool prints it")
    if driver == "xiaomi_kamera":
        if record.get("ozel") is not True:
            report.warn(ident, "camera without \"ozel\": true: guests on the "
                               "LAN find the camera in the device list, read its settings "
                               "and can call every camera action (sleep, "
                               "night vision, status light, motion "
                               "detection)")
        for field in ("did", "bolge"):
            if not record.get(field):
                report.warn(ident, "%s missing: camera settings and video "
                                   "will not work" % field)
        if not secrets.get("xiaomi_oturum"):
            report.warn(ident, "gizli.json has no xiaomi_oturum: run "
                               "`python -m ev.arac.xiaomi_token` in a real "
                               "terminal")
    if cloud_vacuum and not secrets.get(record.get("oturum_adi")
                                        or "dreame_oturum"):
        report.warn(ident, "gizli.json has no Dreame session: the server "
                           "starts but the vacuum card shows an error until "
                           "`python -m ev.arac.dreame_giris` is run")
    if local and not has_identity(record):
        report.note(ident, "no identity field (%s) in the registry yet: the "
                           "server learns one while the device answers at "
                           "this address; until then an address change "
                           "cannot be repaired"
                    % " / ".join(IDENTITY_FIELDS.get(driver, ("mac",))))
    return local


def has_identity(record):
    fields = IDENTITY_FIELDS.get(record.get("surucu"), ()) + ("ag_mac",)
    return any(record.get(f) and PLACEHOLDER not in json.dumps(record[f])
               for f in fields)


def build_driver(ident, record, secrets, surucu, report):
    surucu._suruculer_yukle()
    name = record.get("surucu")
    if name not in surucu.SURUCULER:
        report.error(ident, "unknown driver %r. Known: %s. If the device has "
                            "no driver, use the writing-device-drivers skill"
                     % (name, ", ".join(sorted(surucu.SURUCULER))))
        return None
    try:
        return surucu.SURUCULER[name](record, secrets)
    except Exception as problem:
        report.error(ident, "driver %s refuses this entry (the server would "
                            "exit with code 2): %s"
                     % (name, redact(problem, list(secret_values(secrets)))))
        return None


def check_rooms(data_dir, devices, kimlik, report):
    rooms = {}
    for ident, record in devices.items():
        raw = record.get("oda") if isinstance(record, dict) else None
        if isinstance(raw, str):
            rooms.setdefault(kimlik.sade(raw, 30) or "diger", set()).add(raw)
    for room, spellings in sorted(rooms.items()):
        if len(spellings) > 1:
            report.warn("rooms", "room %r is written in %d ways (%s): pick "
                                 "one spelling"
                        % (room, len(spellings), ", ".join(sorted(spellings))))
    path = data_dir / "odalar.json"
    table = read_json(path, report, "odalar.json")
    if table is None:
        return rooms
    if not isinstance(table, dict):
        report.error("odalar.json", "top level must be a JSON object")
        return rooms
    for key, entry in table.items():
        if key not in rooms:
            hint = kimlik.sade(key, 30)
            if hint != key and hint in rooms:
                report.warn("odalar.json", "key %r matches no room; the room "
                                           "id is %r (lower case, ASCII, _ "
                                           "for spaces)" % (key, hint))
            else:
                report.note("odalar.json", "key %r has no device yet" % key)
        if not isinstance(entry, dict):
            report.warn("odalar.json", "entry %r must be an object like "
                                       "{\"ad\": \"Living room\", \"sira\": 1}"
                        % key)
    return rooms


def check_names(devices, report):
    """Two devices answering to the same spoken name make voice commands and
    the chat tool ambiguous."""
    seen = {}
    for ident, record in devices.items():
        if not isinstance(record, dict):
            continue
        names = [record.get("ad")] + list(record.get("takma_adlar") or [])
        for name in names:
            if isinstance(name, str) and name.strip():
                seen.setdefault(name.strip().lower(), set()).add(ident)
    for name, owners in sorted(seen.items()):
        if len(owners) > 1:
            report.warn("names", "the name %r is used by %s: a command with "
                                 "that name reaches all of them"
                        % (name, ", ".join(sorted(owners))))


def check_routines(data_dir, objects, modules, report):
    path = data_dir / "rutinler.json"
    routines = read_json(path, report, "rutinler.json")
    if routines is None:
        return 0
    if not isinstance(routines, dict):
        report.error("rutinler.json", "top level must be a JSON object")
        return 0
    surucu, panel_bilgi, rutin = modules
    info = {}
    for ident, obj in objects.items():
        actions = surucu.eylem_listesi(obj)
        drawing = panel_bilgi.eylem_bilgisi(obj, actions)
        blocked = getattr(obj, "YALNIZ_EV_AGINDAN", ()) or ()
        info[ident] = {a["ad"]: dict(drawing[a["ad"]],
                                     deger_ister=bool(a.get("deger")))
                       for a in actions if a["ad"] not in blocked}
    for ident, entry in routines.items():
        where = "routine " + str(ident)
        if not isinstance(entry, dict):
            report.error(where, "the entry must be a JSON object")
            continue
        if "adimlar" in entry:
            report.error(where, "the FILE uses the key eylemler for the "
                                "steps; adimlar is only the HTTP body's name")
            continue
        missing = sorted({str(step.get("cihaz"))
                          for step in entry.get("eylemler") or []
                          if isinstance(step, dict)
                          and step.get("cihaz") not in info})
        if missing:
            report.error(where, "step(s) name a device that is not in the "
                                "registry or failed above: %s"
                         % ", ".join(missing))
            continue
        body = {k: v for k, v in entry.items() if k != "eylemler"}
        body["adimlar"] = entry.get("eylemler")
        ending = body.get("mod_bitis")
        if isinstance(ending, dict) and "eylemler" in ending:
            ending = dict(ending)
            ending["adimlar"] = ending.pop("eylemler")
            body["mod_bitis"] = ending
        try:
            rutin.dogrula(body, info)
        except rutin.Gecersiz as problem:
            report.error(where, "rejected by the server's own validator: %s"
                         % problem)
        except Exception as problem:
            report.warn(where, "could not be validated (%s: %s)"
                        % (type(problem).__name__, problem))
    return len(routines)


def check_git(repo, data_dir, report):
    """User data must stay out of git. Only checked for a checkout whose
    data lives in its own ev/ folder."""
    if not (repo / ".git").exists() or data_dir != repo / "ev":
        return
    for name in USER_FILES:
        if not (data_dir / name).exists():
            continue
        try:
            done = subprocess.run(
                ["git", "-C", str(repo), "check-ignore", "-q", "ev/" + name],
                capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return
        if done.returncode == 1:
            report.error("git", "ev/%s is NOT ignored by git: it could be "
                                "committed. Restore the repository's "
                                ".gitignore before going on" % name)


def run(repo, data_dir):
    report = Report()
    rehearsal = (repo / REHEARSAL_MARKER).is_file()
    sys.path.insert(0, str(repo))
    try:
        from ev import kayit, kimlik, panel_bilgi, rutin, surucu
    except Exception as problem:
        print("Could not import the Haaland code from %s (%s: %s).\n"
              "Run this script with the Python of the Haaland virtual "
              "environment, after `pip install -r requirements.txt`."
              % (repo, type(problem).__name__, problem), file=sys.stderr)
        return None
    device_file = data_dir / "cihazlar.json"
    raw = read_json(device_file, report, "cihazlar.json")
    secrets = check_secrets(data_dir, repo, report)
    if raw is None:
        if not device_file.exists():
            report.note("cihazlar.json", "missing: the server starts with an "
                                         "empty home")
        return report
    if not isinstance(raw, dict):
        report.error("cihazlar.json", "top level must be a JSON object "
                                      "{id: entry}")
        return report
    # The registry as the server sees it: learned addresses are applied.
    effective = raw
    try:
        effective, _ = kayit.yukle(device_file, data_dir / "gizli.json")
    except Exception:
        pass        # the per-record checks below say what is wrong
    real_socket = socket.socket
    socket.socket = _Offline
    objects, local_ids, with_identity = {}, [], 0
    try:
        for ident, record in raw.items():
            usable = check_record_shape(ident, record, report)
            if not usable:
                continue
            seen = effective.get(ident, record)
            record.setdefault("takma_adlar", [])
            local = check_driver_fields(ident, seen, secrets, data_dir,
                                        report, rehearsal)
            obj = build_driver(ident, seen, secrets, surucu, report)
            if obj is not None:
                objects[ident] = obj
            if local:
                local_ids.append(ident)
                with_identity += has_identity(seen)
            learned = seen.get("adres")
            if learned and learned != record.get("adres"):
                report.note(ident, "in use: learned address %s (cihazlar.json "
                                   "says %s; see ev/ogrenilen.json)"
                            % (learned, record.get("adres")))
            report.devices[ident] = {
                "surucu": seen.get("surucu"), "oda": seen.get("oda"),
                "tur": seen.get("tur"), "yerel": bool(local),
                "kuruldu": obj is not None}
        cameras = [i for i, r in raw.items()
                   if isinstance(r, dict) and r.get("tur") == "kamera"]
        if len(cameras) > 1:
            report.warn("cameras", "%d entries have tur kamera (%s): only "
                        "the first one gets live video"
                        % (len(cameras), ", ".join(cameras)))
        check_rooms(data_dir, raw, kimlik, report)
        check_names(raw, report)
        report.routine_count = check_routines(
            data_dir, objects, (surucu, panel_bilgi, rutin), report)
    finally:
        socket.socket = real_socket
    if local_ids and with_identity < 2:
        report.warn("home network", "%d local device(s) carry an identity "
                    "field; the server needs at least 2 verified ones to "
                    "learn the home network by itself. Until it is learned, "
                    "timed routines never fire. See references/"
                    "address-repair.md (`onar --ev-agi-ogren`)"
                    % with_identity)
    check_git(repo, data_dir, report)
    return report


def say(repo, data_dir, sentences):
    """What would these sentences reach? Uses the server's own grammar
    (ev/komut_ev.py) on the registry and the routine triggers. Sends
    nothing: no driver is built and no socket is opened."""
    sys.path.insert(0, str(repo))
    try:
        from ev import komut_ev, rutin
    except Exception as problem:
        print("Could not import the Haaland code from %s (%s: %s)."
              % (repo, type(problem).__name__, problem), file=sys.stderr)
        return 2
    quiet = Report()
    devices = read_json(data_dir / "cihazlar.json", quiet, "cihazlar.json")
    routines = read_json(data_dir / "rutinler.json", quiet, "rutinler.json")
    for where, text in quiet.errors:
        print("ERROR [%s] %s" % (where, text), file=sys.stderr)
    if quiet.errors:
        return 2
    devices = {ident: dict(record, takma_adlar=record.get("takma_adlar") or [])
               for ident, record in (devices or {}).items()
               if isinstance(record, dict)}
    routines = routines if isinstance(routines, dict) else {}
    triggers = [(ident, entry.get("tetik") or [])
                for ident, entry in routines.items()
                if isinstance(entry, dict)]
    print("What each sentence would reach (nothing is sent):")
    for sentence in sentences:
        real_socket = socket.socket
        socket.socket = _Offline
        try:
            found = komut_ev.eslestir(sentence, devices, triggers)
        except Exception as problem:
            found = {"tur": "?", "problem": "%s: %s" % (
                type(problem).__name__, problem)}
        finally:
            socket.socket = real_socket
        if found is None:
            verdict = ("no match (POST /komut would answer "
                       "{\"hata\": \"eslesme yok\"})")
        elif found.get("tur") == "eylem":
            targets = list(found.get("cihazlar") or [])
            value = found.get("deger")
            verdict = "action %s%s on %d device(s): %s" % (
                found.get("eylem"),
                "" if value is None else " (deger %r)" % (value,),
                len(targets), ", ".join(targets))
        elif found.get("tur") == "rutin":
            steps = (routines.get(found.get("ad")) or {}).get("eylemler") or []
            verdict = "routine %s, %d step(s): %s" % (
                found.get("ad"), len(steps), ", ".join(
                    "%s %s" % (step.get("cihaz"), step.get("eylem"))
                    for step in steps if isinstance(step, dict)))
        elif found.get("tur") == "hava":
            verdict = "weather question (no device)"
        else:
            verdict = "could not be evaluated: %s" % (found.get("problem")
                                                       or found)
        print("  %r -> %s" % (sentence, verdict))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Offline check of ev/cihazlar.json, gizli.json, "
                    "odalar.json and rutinler.json. Opens no network "
                    "connection, changes no file, prints no secret value.")
    parser.add_argument("--repo", metavar="DIR",
                        help="the Haaland checkout or install (the folder "
                             "that contains ev/). Default: found from the "
                             "current directory or this script's location")
    parser.add_argument("--data-dir", metavar="DIR",
                        help="folder holding the user data files, if it is "
                             "not <repo>/ev")
    parser.add_argument("--json", action="store_true",
                        help="print the result as JSON")
    parser.add_argument("--say", metavar="SENTENCE", action="append",
                        help="instead of the check: print which devices or "
                             "routine this spoken sentence WOULD reach, by "
                             "the server's own Turkish grammar. Sends "
                             "nothing. May be given several times")
    args = parser.parse_args(argv)
    repo, found_by = find_repo(args.repo)
    if repo is None:
        print("No Haaland checkout found (a folder containing ev/sunucu.py). "
              "Run from the checkout root or pass --repo DIR.",
              file=sys.stderr)
        return 2
    data_dir = (Path(args.data_dir).expanduser().resolve() if args.data_dir
                else repo / "ev")
    if found_by == "script" and (args.say or args.json):
        print("note: %s (%s)" % (FOUND_BY_SCRIPT, repo), file=sys.stderr)
    if args.say:
        return say(repo, data_dir, args.say)
    report = run(repo, data_dir)
    if report is None:
        return 2
    if args.json:
        print(json.dumps({
            "repo": str(repo), "repo_found_by": found_by,
            "data_dir": str(data_dir), "devices": report.devices,
            "routines": getattr(report, "routine_count", 0),
            "secret_names": getattr(report, "secret_names", []),
            "errors": [{"where": w, "text": t} for w, t in report.errors],
            "warnings": [{"where": w, "text": t} for w, t in report.warnings],
            "notes": [{"where": w, "text": t} for w, t in report.notes],
            "rehearsal": [{"where": w, "text": t}
                          for w, t in report.rehearsal],
            "not_checked": NOT_CHECKED,
        }, indent=2, ensure_ascii=False))
    else:
        print("Haaland registry check (offline)")
        print("  checkout: %s" % repo)
        print("  data:     %s" % data_dir)
        if found_by == "script":
            print("  note:     %s" % FOUND_BY_SCRIPT)
        print()
        for ident, d in report.devices.items():
            print("  %-4s %-24s %-18s %-6s room=%s type=%s" % (
                "ok" if d["kuruldu"] else "FAIL", ident, d["surucu"],
                "local" if d["yerel"] else "cloud", d["oda"], d["tur"]))
        if report.devices:
            print()
        print("secrets (key names only): %s"
              % (", ".join(getattr(report, "secret_names", [])) or "none"))
        for title, rows in (("ERROR", report.errors),
                            ("REHEARSAL", report.rehearsal),
                            ("warning", report.warnings),
                            ("note", report.notes)):
            for where, text in rows:
                print("%s [%s] %s" % (title, where, text))
        print()
        print("%d device(s), %d routine(s): %d error(s), %d warning(s)."
              % (len(report.devices), getattr(report, "routine_count", 0),
                 len(report.errors), len(report.warnings)))
        if report.errors:
            print("Fix the errors before restarting the home server.")
        if report.rehearsal:
            print("%d REHEARSAL value(s): this home cannot control a real "
                  "device. Use it only in a rehearsal copy "
                  "(references/rehearsal.md); never in a live install."
                  % len(report.rehearsal))
        if report.devices:
            print(NOT_CHECKED)
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
