#!/usr/bin/env python3
"""Read-only health check of a running Haaland home server.

    python3 check_server.py                       # http://127.0.0.1:8757
    python3 check_server.py --url http://192.168.1.50:8757
    python3 check_server.py --as-guest            # what an unlisted device sees
    python3 check_server.py --json                # machine-readable summary

Only sends GET requests to the address you give. It starts nothing, changes
nothing and makes no device do anything: /saglik and /onar return the state
the server already holds. Standard library only; any Python 3.8+.

--as-guest only means something when run ON THE SERVER MACHINE. A request
from the server machine is normally "yonetici" (admin). With a proxy header
the server lowers that request to "misafir" (guest), which is the level of
every device on the home network that is not on the allow list. Headers can
only lower a level, never raise it, so this cannot be used to gain access.

With Docker the script is not in the image. Feed it on standard input:

    docker compose exec -T ev python - --as-guest < check_server.py

That runs it inside the container, where a request is "yonetici". Use it
when the host has no Python, or when a published port does not reach the
host (Docker inside a virtual machine).

Exit code: 0 the server answered every question; 1 nothing answered at that
address; 2 the server answered but refused (lock mode, away from home, host
name not accepted) or returned something unexpected.
"""
import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

LEVELS = {
    "yonetici": "admin: this is the server machine itself",
    "izinli": "allowed: this device is on the allow list",
    "ev_halki": "household: on the allow list, but private devices are hidden",
    "misafir": "guest: not on the allow list; private devices are hidden",
}
HEALTH = {
    "tamam": "ok",
    "bekliyor": "not polled yet",
    "sallantida": "failing, not yet counted as offline",
    "kopuk": "offline",
    "kapali": "off or not answering; not a fault",
}
HOME_NETWORK = {
    "bekliyor": "not checked yet (normal right after a start or with an "
                "empty house)",
    "evde": "on the home network",
    "ogrenilmedi": "home network not learned yet (timed routines wait; "
                   "see the adding-devices skill)",
    "baska_ag": "on a different network: local devices get no traffic",
    "ag_yok": "no network",
    "okunamadi": "could not read the network state",
}
REFUSALS = (
    ("panele erişim izni yok",
     "lock mode (EV_ERISIM_KILIT) is on and this client is not on the "
     "allow list"),
    ("Ev ağında değilim",
     "the server believes it is not on its home network, so it answers "
     "only itself"),
    ("IP adresiyle gir",
     "the host name in the URL is not accepted; use the IP address"),
)


class Refused(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def fetch(base, path, timeout, guest):
    """-> parsed JSON. Raises Refused (HTTP error) or OSError (no answer)."""
    request = urllib.request.Request(base + path)
    if guest:
        # 192.0.2.1 is a documentation address; the value is never used,
        # the presence of the header is what lowers the level.
        request.add_header("X-Forwarded-For", "192.0.2.1")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            return json.loads(answer.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", "replace")
        try:
            message = json.loads(body).get("hata") or body
        except (ValueError, AttributeError):
            message = body[:200]
        raise Refused(error.code, message)


def is_loopback(base):
    host = urllib.parse.urlsplit(base).hostname or ""
    return host == "localhost" or host == "::1" or host.startswith("127.")


def explain(message):
    for needle, meaning in REFUSALS:
        if needle in message:
            return meaning
    return None


def collect(base, timeout, guest):
    """-> (summary dict, list of problem strings)."""
    summary, problems = {"url": base, "as_guest": guest}, []

    def get(path):
        if summary.get("refused"):
            return None     # the server refuses this client on every path
        try:
            return fetch(base, path, timeout, guest)
        except Refused as refusal:
            meaning = explain(refusal.message)
            if refusal.status == 403 and meaning:
                summary["refused"] = meaning
                problems.append("the server refuses this client on every "
                                "path (HTTP 403, \"%s\"): %s" % (
                                    refusal.message, meaning))
                return None
            problems.append("GET %s -> HTTP %d: %s%s" % (
                path, refusal.status, refusal.message,
                " (%s)" % meaning if meaning else ""))
        except ValueError:
            problems.append("GET %s did not return JSON: is this a Haaland "
                            "server?" % path)
        return None

    version = get("/surum")
    if isinstance(version, dict):
        summary["panel_version"] = version.get("panel")
    access = get("/erisim")
    if isinstance(access, dict):
        summary["level"] = access.get("duzey")
        summary["name"] = access.get("ad")
        if "kilit" in access:           # only the admin is told
            summary["lock_mode"] = bool(access["kilit"])
    devices = get("/cihazlar")
    if isinstance(devices, dict):
        summary["devices"] = {
            key: {"name": d.get("ad"), "room": d.get("oda"),
                  "driver": d.get("surucu"), "private": bool(d.get("ozel"))}
            for key, d in devices.items() if isinstance(d, dict)}
    rooms = get("/odalar")
    if isinstance(rooms, list):
        summary["rooms"] = [
            {"id": r.get("kimlik"), "name": r.get("ad"),
             "floor_plan": bool(r.get("kroki")),
             "devices": len(r.get("cihazlar") or [])}
            for r in rooms if isinstance(r, dict)]
    routines = get("/rutinler")
    if isinstance(routines, dict):
        summary["routines"] = sorted(routines)
    health = get("/saglik")
    if isinstance(health, dict):
        summary["health"] = {
            key: {"state": h.get("durum"), "error": h.get("hata_ozeti")}
            for key, h in health.items() if isinstance(h, dict)}
    repair = get("/onar")
    if isinstance(repair, dict):
        summary["address_repair"] = bool(repair.get("onarim"))
        network = repair.get("ev_agi")
        if isinstance(network, dict):
            summary["home_network"] = network.get("durum")
    return summary, problems


def report(summary, problems, write=print):
    write("Haaland server at %s%s" % (
        summary["url"], "  (asked as a guest)" if summary["as_guest"] else ""))
    if "panel_version" in summary:
        write("  panel version: %s" % summary["panel_version"])
    level = summary.get("level")
    if level:
        name = summary.get("name")
        write("  this client is: %s%s — %s" % (
            level, " (%s)" % name if name else "",
            LEVELS.get(level, "unknown level")))
    if "lock_mode" in summary:
        write("  lock mode (EV_ERISIM_KILIT): %s" % (
            "ON: guests get 403 on every path" if summary["lock_mode"]
            else "off: any device on the home network can use the panel"))
    devices = summary.get("devices")
    if devices is not None:
        private = [k for k, d in devices.items() if d["private"]]
        write("  devices visible to this client: %d%s" % (
            len(devices),
            " (%d marked private, \"ozel\")" % len(private) if private
            else ""))
        for key in sorted(devices):
            d = devices[key]
            write("    %-22s %-12s %-16s %s%s" % (
                key, d["room"] or "-", d["driver"] or "-", d["name"] or "",
                "  [private]" if d["private"] else ""))
        if not devices and level == "yonetici":
            write("    none: the house is empty. Next: the adding-devices "
                  "skill.")
    rooms = summary.get("rooms")
    if rooms is not None:
        write("  rooms: %s" % (", ".join(
            "%s (%d)" % (r["name"] or r["id"], r["devices"])
            for r in rooms) or "none (a room appears once a device is in "
            "it; ev/odalar.json only names and orders rooms)"))
    if "routines" in summary:
        write("  routines: %d" % len(summary["routines"]))
    health = summary.get("health")
    if health:
        counts = {}
        for h in health.values():
            counts[h["state"]] = counts.get(h["state"], 0) + 1
        write("  device health: %s" % ", ".join(
            "%d %s (%s)" % (n, HEALTH.get(state, "?"), state)
            for state, n in sorted(counts.items(), key=lambda p: str(p[0]))))
        for key in sorted(health):
            h = health[key]
            if h["state"] not in ("tamam", "bekliyor", "kapali"):
                write("    %-22s %s%s" % (
                    key, HEALTH.get(h["state"], h["state"]),
                    ": %s" % h["error"] if h["error"] else ""))
    if "home_network" in summary:
        state = summary["home_network"]
        write("  home network check: %s (%s)" % (
            HOME_NETWORK.get(state, "unknown"), state))
    if "address_repair" in summary:
        write("  address repair (EV_ONARIM): %s" % (
            "on" if summary["address_repair"] else "off"))
    for problem in problems:
        write("  PROBLEM: %s" % problem)
    if (not summary["as_guest"] and is_loopback(summary["url"])
            and (level == "misafir" or (
                not level and "lock mode" in summary.get("refused", "")))):
        write("  note: this request went to a loopback address and was still "
              "treated as a guest. Either it reached the server through a "
              "published Docker port (bridge network) or a proxy, not from "
              "the server's own machine (references/docker.md, \"Bridge "
              "network\"), or this is the demo started with "
              "EV_DEMO_DUZEY=misafir.")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Read-only health check of a Haaland home server.")
    parser.add_argument("--url", default="http://127.0.0.1:8757",
                        help="server address (default: %(default)s)")
    parser.add_argument("--as-guest", action="store_true",
                        help="on the server machine: show what a device "
                             "that is not on the allow list would see")
    parser.add_argument("--timeout", type=float, default=5.0)
    parser.add_argument("--json", action="store_true",
                        help="print the summary as JSON")
    options = parser.parse_args(argv)
    base = options.url.rstrip("/")
    if not base.startswith(("http://", "https://")):
        parser.error("--url must start with http:// (example: "
                     "http://127.0.0.1:8757)")
    try:
        summary, problems = collect(base, options.timeout, options.as_guest)
    except OSError as error:
        print("No answer from %s: %s" % (base, error), file=sys.stderr)
        print("Is the server running, and is this the right address and "
              "port? With Docker inside a virtual machine a published port "
              "may not reach this computer: run the check inside the "
              "container (references/docker.md). Other causes: "
              "references/troubleshooting.md.", file=sys.stderr)
        return 1
    if options.json:
        summary["problems"] = problems
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        report(summary, problems)
    return 2 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
