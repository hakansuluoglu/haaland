#!/usr/bin/env python3
"""Check one Haaland device driver against the contract, without a device.

    python SKILL_DIR/scripts/check_driver.py NAME
    python SKILL_DIR/scripts/check_driver.py NAME --repo /path/to/haaland

SKILL_DIR is the directory of this skill: skills/writing-device-drivers in
a checkout, somewhere else when the skill is installed as a plugin. The
Haaland checkout to check is the current directory, or --repo.

NAME is the registered driver name, the string in @kaydet("NAME") and in the
"surucu" field of ev/cihazlar.json.

Run it with the Python that has the repository's requirements installed (it
imports every module in ev/suruculer). It sends nothing to the network: the
driver is built with the record from ev/cihazlar.ornek.json while sockets
are blocked, and no action is called.

Lines start with:
    ok    the check passed
    note  something to look at; not necessarily wrong
    FIX   the driver or the tree must change

Exit code: 0 when there is no FIX line, 1 otherwise, 2 for a usage problem.
Standard library and the repository's own modules only.
"""
import argparse
import contextlib
import inspect
import ipaddress
import json
import re
import sys
from pathlib import Path

TIPLER = ("dugme", "aralik", "renk", "metin", "secenek", "durum")
# Addresses that are safe to publish: documentation ranges, loopback,
# broadcast, multicast.
_ACIK_AGLAR = [ipaddress.ip_network(a) for a in (
    "192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "127.0.0.0/8",
    "0.0.0.0/32", "255.255.255.255/32", "224.0.0.0/4")]
_IP = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.])")
_MAC = re.compile(r"\b[0-9a-fA-F]{2}(?:[:-][0-9a-fA-F]{2}){5}\b")
# 00:00:5e:00:53:xx is reserved for documents; aa:bb:cc:... is the obvious
# placeholder the repository's older tests use.
_YER_TUTUCU_MAC = ("00005e0053", "aabbcc")
_EPOSTA = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")


class Rapor:
    def __init__(self):
        self.duzelt = 0

    def ok(self, metin):
        print("ok    " + metin)

    def note(self, metin):
        print("note  " + metin)

    def fix(self, metin):
        self.duzelt += 1
        print("FIX   " + metin)


class _HerSir(dict):
    """A secrets dict that has every key. Lets any driver be built without
    knowing the name of its secret, and records which names were read."""

    def __init__(self):
        super().__init__()
        self.okunan = []

    def _ver(self, ad):
        if ad not in self.okunan:
            self.okunan.append(ad)
        return "0" * 32

    def get(self, ad, varsayilan=None):
        return self._ver(ad)

    def __getitem__(self, ad):
        return self._ver(ad)

    def __contains__(self, ad):
        return True


class AgDenemesi(Exception):
    pass


@contextlib.contextmanager
def ag_yasak():
    """Any attempt to open a connection raises AgDenemesi."""
    import socket
    import urllib.request

    def patla(*a, **k):
        raise AgDenemesi()

    hedefler = [(socket, "create_connection"), (socket.socket, "connect"),
                (socket.socket, "connect_ex"), (socket.socket, "sendto"),
                (socket.socket, "send"), (socket.socket, "sendall"),
                (socket, "getaddrinfo"), (urllib.request, "urlopen")]
    eskiler = [(nesne, ad, getattr(nesne, ad)) for nesne, ad in hedefler]
    try:
        for nesne, ad in hedefler:
            setattr(nesne, ad, patla)
        yield
    finally:
        for nesne, ad, eski in eskiler:
            setattr(nesne, ad, eski)


def kok_bul(verilen):
    adaylar = [Path(verilen)] if verilen else [
        Path.cwd(), Path(__file__).resolve().parents[3]]
    for aday in adaylar:
        if (aday / "ev" / "surucu.py").is_file():
            return aday.resolve()
    return None


def ornek_kayit(kok, ad):
    veri = json.loads((kok / "ev" / "cihazlar.ornek.json").read_text(
        encoding="utf-8"))
    for kimlik, cihaz in veri.items():
        if isinstance(cihaz, dict) and cihaz.get("surucu") == ad:
            return kimlik, cihaz
    return None, None


def sozlesme(r, sinif, Surucu):
    for metot in ("durum", "saglik"):
        if getattr(sinif, metot, None) is getattr(Surucu, metot):
            r.fix("%s() is not implemented (the base raises "
                  "NotImplementedError)" % metot)
        else:
            r.ok("%s() implemented" % metot)
    for metot in ("ac", "kapat"):
        deger = getattr(sinif, metot, None)
        if deger is None:
            r.ok("%s = None: the device has no power control, so the panel "
                 "draws no on/off button" % metot)
        elif deger is getattr(Surucu, metot):
            r.fix("%s() is inherited from the base and would fail when "
                  "pressed: implement it, or write `%s = None` in the class "
                  "body if the device cannot do it" % (metot, metot))
        else:
            r.ok("%s() implemented" % metot)


def eylemler(r, nesne, surucu, panel_bilgi):
    liste = surucu.eylem_listesi(nesne)
    cizim = panel_bilgi.eylem_bilgisi(nesne, liste)
    ozel = getattr(nesne, "EYLEM_BILGI", None)
    ozel = ozel if isinstance(ozel, dict) else {}
    adlar = [e["ad"] for e in liste]
    print()
    print("      actions reachable over HTTP, by voice chat and from "
          "routines:")
    print("      %-20s %-6s %-8s %-22s %s"
          % ("name", "value", "control", "label", "description"))
    for e in liste:
        b = cizim[e["ad"]]
        print("      %-20s %-6s %-8s %-22s %s"
              % (e["ad"], "yes" if e["deger"] else "no", b["tip"],
                 b["etiket"], e["not"] or "-"))
    print()
    fazla = sorted(set(ozel) - set(adlar))
    if fazla:
        # Not always wrong: a driver may hide actions for some models.
        r.note("EYLEM_BILGI entries with no matching action for this "
               "record (a typo, or an action this model does not have): %s"
               % ", ".join(fazla))
    for e in liste:
        ad, b = e["ad"], cizim[e["ad"]]
        bilinen = ad in panel_bilgi.VARSAYILAN or ad in ozel
        if b["tip"] not in TIPLER:
            r.fix("%s: unknown control type %r (one of %s)"
                  % (ad, b["tip"], ", ".join(TIPLER)))
        if b["tip"] == "aralik":
            az, cok = b.get("en_az"), b.get("en_cok")
            sayi = all(isinstance(x, (int, float))
                       and not isinstance(x, bool) for x in (az, cok))
            if not sayi or az >= cok:
                r.fix("%s: a slider needs numeric en_az < en_cok" % ad)
        if b["tip"] == "secenek" and not b.get("oneriler"):
            r.fix("%s: control type secenek needs `oneriler`" % ad)
        if b["tip"] != "durum" and bool(e["deger"]) != (
                b["tip"] not in ("dugme",)):
            r.fix("%s: the method %s a value but the control type is %r"
                  % (ad, "takes" if e["deger"] else "takes no", b["tip"]))
        if not bilinen:
            r.note("%s: not in panel_bilgi's table and not in EYLEM_BILGI; "
                   "the panel shows a generic %s labelled %r"
                   % (ad, "text box" if e["deger"] else "button",
                      b["etiket"]))
        if e["deger"] and not e["not"]:
            r.note("%s: no docstring; the voice assistant gets no "
                   "description of the value format" % ad)
    # eylem() dispatches to ANY public callable attribute, listed or not.
    gizlenen = set(adlar) | {"eylem", "cihaz", "gizli", "menu", "isaretci",
                             "logo", "saglik"}
    for ad in sorted(dir(nesne)):
        if ad.startswith("_") or ad in gizlenen:
            continue
        if callable(getattr(nesne, ad, None)):
            r.fix("%s: public callable attribute, reachable through "
                  "POST /eylem/<id>/%s although it is not a listed action; "
                  "rename it with a leading underscore" % (ad, ad))
    return adlar


def kisisel_veri(r, dosyalar, kok):
    """One note per file and kind; the human decides whether it is real."""
    for dosya in dosyalar:
        metin = dosya.read_text(encoding="utf-8", errors="replace")
        bulunan = {"address": [], "MAC": [], "e-mail": []}
        for satir in metin.splitlines():
            for ham in _IP.findall(satir):
                try:
                    adres = ipaddress.ip_address(ham)
                except ValueError:
                    continue
                if not any(adres in ag for ag in _ACIK_AGLAR):
                    bulunan["address"].append(ham)
            for ham in _MAC.findall(satir):
                sade = re.sub(r"[:-]", "", ham).lower()
                if not sade.startswith(_YER_TUTUCU_MAC):
                    bulunan["MAC"].append(ham)
            for ham in _EPOSTA.findall(satir):
                if not ham.endswith(("example.com", "example.org")):
                    bulunan["e-mail"].append(ham)
        for tur, degerler in bulunan.items():
            if not degerler:
                continue
            tekil = sorted(set(degerler))
            ornek = ", ".join(tekil[:4]) + (" ..." if len(tekil) > 4 else "")
            r.note("%s contains %d %s value(s): %s. Make sure none is real "
                   "(tests use 192.0.2.x and 00:00:5e:00:53:xx)"
                   % (dosya.relative_to(kok), len(degerler), tur, ornek))


def kimlik_alani(r, strateji, cihaz, ornek_var, ogrenilenler):
    """The registry field that holds the repair identity (Strateji.ALAN)."""
    alan = getattr(strateji, "ALAN", None)
    if not alan:
        r.ok("address repair: MAC only (the strategy has no ALAN)")
        return
    if alan in ogrenilenler:
        r.ok("address repair: the identity field %r is in "
             "OGRENILEN_ALANLAR; the server learns and saves it" % alan)
    else:
        r.fix("address repair: the identity field %r is not in "
              "OGRENILEN_ALANLAR (ev/kayit.py), so a learned value is lost "
              "at the next restart and ev/tests/test_onarim_stratejiler.py "
              "fails. Append the field name to that tuple" % alan)
    if strateji.sade("DOLDUR") is not None:
        r.fix("address repair: the strategy's sade() reads the placeholder "
              "DOLDUR as an identity; return None for "
              "kayit.yer_tutucu_mu(deger)")
    if ornek_var and alan in cihaz and strateji.kayitli(cihaz) is not None:
        r.fix("the example record carries %r = %r, which address repair "
              "reads as a real identity. Leave the field out of "
              "ev/cihazlar.ornek.json (the server learns it) or write "
              "DOLDUR" % (alan, cihaz[alan]))


ISIK_EYLEMLERI = ("parlaklik", "parlaklik_kis", "parlaklik_yukselt")


def isik_sozlesmesi(r, cihaz, adlar):
    """A light (tur isik) follows ev/isik.py; only names can be checked
    without a device."""
    if cihaz.get("tur") != "isik":
        return
    eksik = [ad for ad in ISIK_EYLEMLERI if ad not in adlar]
    if eksik:
        r.note("light contract: no %s. A dimmable light has all three "
               "(the voice grammar's \"kıs\" / \"parlat\" use the step "
               "actions); see references/contract.md" % ", ".join(eksik))
    else:
        r.ok("light contract: parlaklik and both step actions present")
    for ad in ("renk", "renk_sicakligi"):
        if ad not in adlar:
            r.note("light contract: no %s action; the panel draws no "
                   "control for it. Right for a device that cannot do it"
                   % ad)


def denetle(kok, ad, r):
    sys.path.insert(0, str(kok))
    sys.dont_write_bytecode = True
    from ev import kayit, onarim, panel_bilgi, surucu

    try:
        surucu._suruculer_yukle()
    except Exception as hata:
        r.fix("a module in ev/suruculer failed to import: %s: %s"
              % (type(hata).__name__, hata))
        return
    sinif = surucu.SURUCULER.get(ad)
    if sinif is None:
        gercek = sorted(a for a, s in surucu.SURUCULER.items()
                        if s.__module__.startswith("ev.suruculer."))
        r.fix("no driver is registered as %r. Registered: %s"
              % (ad, ", ".join(gercek)))
        return
    if not sinif.__module__.startswith("ev.suruculer."):
        r.fix("%r is registered by %s, not by a module in ev/suruculer"
              % (ad, sinif.__module__))
        return
    if not (inspect.isclass(sinif) and issubclass(sinif, surucu.Surucu)):
        r.fix("%s does not subclass ev.surucu.Surucu" % sinif.__name__)
        return
    modul_dosyasi = Path(inspect.getfile(sinif)).resolve()
    r.ok("registered: %s -> %s.%s"
         % (ad, sinif.__module__, sinif.__name__))
    sozlesme(r, sinif, surucu.Surucu)

    kimlik, cihaz = ornek_kayit(kok, ad)
    kaynak = "the example record"
    if cihaz is None:
        kaynak = "a made-up record"
        r.fix("ev/cihazlar.ornek.json has no record with \"surucu\": %r "
              "(ev/tests/test_ornek_dosyalar.py requires one per driver)"
              % ad)
        cihaz = {"ad": "X", "oda": "salon", "tur": "diger", "surucu": ad,
                 "adres": "192.0.2.1", "takma_adlar": []}
        r.note("building the driver with a minimal made-up record instead")
    else:
        r.ok("example record: ev/cihazlar.ornek.json -> %s" % kimlik)
        for alan in ("ad", "oda", "tur", "surucu"):
            if alan not in cihaz:
                r.fix("example record %s lacks the required field %r"
                      % (kimlik, alan))
        cihaz = dict(cihaz)
    cihaz.setdefault("takma_adlar", [])

    gizli = _HerSir()
    nesne = None
    try:
        with ag_yasak():
            nesne = sinif(cihaz, gizli)
    except AgDenemesi:
        r.fix("the constructor tried to open a network connection; the "
              "server builds every driver at start-up and must not depend "
              "on a device being reachable")
    except ValueError as hata:
        if kimlik is not None:
            r.fix("the constructor rejects %s: %s" % (kaynak, hata))
        else:
            # A made-up record cannot know the driver's own required fields.
            r.note("the constructor rejects %s: %s. Add the driver's record "
                   "to ev/cihazlar.ornek.json and run this again; the "
                   "remaining checks need a driver object" % (kaynak, hata))
    except Exception as hata:
        r.fix("the constructor raised %s: %s (only ValueError gives the "
              "user a one-line start-up message)"
              % (type(hata).__name__, hata))
    if nesne is None:
        return
    r.ok("constructor builds from %s without network" % kaynak)
    if gizli.okunan:
        r.note("secrets read at construction: %s (each must be written by "
               "a pairing tool or documented in ev/gizli.ornek.json)"
               % ", ".join(str(a) for a in gizli.okunan))

    adlar = eylemler(r, nesne, surucu, panel_bilgi)
    isik_sozlesmesi(r, cihaz, adlar)

    yerel = bool(cihaz.get("adres"))
    if ad in onarim.STRATEJILER:
        r.ok("address repair: a strategy is registered in ev/onarim.py")
        kimlik_alani(r, onarim.STRATEJILER[ad], cihaz, kimlik is not None,
                     kayit.OGRENILEN_ALANLAR)
    elif yerel:
        r.note("address repair: no strategy in ev/onarim.py STRATEJILER; "
               "the device is not found again after its IP changes")
    else:
        r.ok("cloud device (the example record has no adres): no address "
             "repair needed")
    if not yerel and ad not in panel_bilgi.YAVAS_SURUCULER:
        r.note("cloud device polled every %d s by an open panel; add %r to "
               "YAVAS_SURUCULER in ev/panel_bilgi.py and ARALIKLAR_SN in "
               "ev/saglik.py if the API is rate-limited"
               % (panel_bilgi.YOKLAMA_SN, ad))

    testler = kok / "ev" / "tests"
    test_dosyasi = testler / ("test_%s.py" % modul_dosyasi.stem)
    if test_dosyasi.is_file():
        r.ok("tests: %s" % test_dosyasi.relative_to(kok))
    else:
        r.fix("no test file %s" % test_dosyasi.relative_to(kok))
    taranan = [modul_dosyasi]
    taranan += sorted(testler.glob("test_%s*.py" % modul_dosyasi.stem))
    taranan += sorted((kok / "ev" / "arac").glob("%s*.py"
                                                % modul_dosyasi.stem))
    kisisel_veri(r, [d for d in taranan if d.is_file()], kok)


def main(argv=None):
    ayristirici = argparse.ArgumentParser(
        description="Check a Haaland device driver against the contract "
                    "(no network, no device).")
    ayristirici.add_argument("name", help="registered driver name, e.g. wiz")
    ayristirici.add_argument("--repo", help="path of the Haaland checkout "
                             "(default: current directory, then the "
                             "checkout this script lives in)")
    args = ayristirici.parse_args(argv)
    kok = kok_bul(args.repo)
    if kok is None:
        print("cannot find a Haaland checkout (no ev/surucu.py); run from "
              "the repository root or pass --repo", file=sys.stderr)
        return 2
    print("checkout: %s" % kok)
    r = Rapor()
    try:
        denetle(kok, args.name, r)
    except ImportError as hata:
        print("cannot import the repository's modules (%s). Use the Python "
              "of the virtual environment that has requirements.txt "
              "installed." % hata, file=sys.stderr)
        return 2
    print()
    if r.duzelt:
        print("%d FIX line(s). Fix them and run this again." % r.duzelt)
        return 1
    print("No FIX lines. Read the notes, then run the test suites.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
