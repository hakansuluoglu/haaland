"""Siemens kahve makinesinin YEREL, SALT-OKUMA dokumu (Home Connect, bulutsuz).

    python -m ev.arac.kahve_dokum \\
        --profil <profil.zip> --adres 192.168.1.40 [--sure 30] [--cikti <json>]

Ne yapar: profil zip'indeki (homeconnect-profile-downloader ciktisi)
anahtarla makineye ev aginda TLS-PSK + websocket ile baglanir, el sikisir
(ev/homeconnect_yerel/oturum.py), servisleri, cihaz bilgisini ve butun
degerleri adlariyla basar; `--sure` saniye boyunca makinenin kendiliginden
yolladigi bildirimleri (NOTIFY) dinler ve bir JSON dokumu yazar (vars.
`~/.local/state/haaland/kahve_dokum.json`). Dokum, faz 2 surucusunu
yazmadan once "bu makinede ne var, su an degeri ne" sorusunun cevabidir.

Ne YAPMAZ: hicbir ayar, program, secenek ya da komut YAZMAZ; kahve
yapmaz, makineyi acip kapatmaz. Bu kodla da guvencededir: oturumun tek
yazma kapisi izin listesi disindaki her mesaji (butun POST'lar)
gondermeden reddeder. Bulut / internet kullanilmaz.

Sirlar: anahtar hicbir yere (ekran, dosya, gunluk) yazilmaz. haId, seri
numarasi, MAC, cihaz kimligi ve shipSki icin yalniz "var mi + tur +
uzunluk" yazilir; son savunma olarak ekrana ve dosyaya giden metinde
gecerlerse yildizlanir.
"""
import argparse
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

from ev import arac
from ev.homeconnect_yerel import oturum as oturum_
from ev.homeconnect_yerel import profil as profil_
from ev.homeconnect_yerel import websoket

SURUM = 1
DOSYA_ADI = "kahve_dokum.json"
KOMUT = arac.komut("kahve_dokum")
HAZIR_BEKLEME_SN = 60.0
# Cihaz bilgisinde (/iz/info, /ci/info) oldugu gibi yazilan alanlar;
# digerleri (deviceID, serialNumber, mac, shipSki, fdString...) yalniz
# "var mi + tur + uzunluk".
BILGI_GORUNUR = ("brand", "vib", "eNumber", "haVersion", "swVersion",
                 "hwVersion", "deviceType", "deviceInfo", "customerIndex")
_KISA = (("ConsumerProducts.CoffeeMaker.", ""), ("BSH.Common.", ""))
_TUR_SIRASI = ("durum", "ayar", "olay", "secenek", "aktif_program",
               "secili_program", "program", "komut", "liste",
               "program_grubu")
_TUR_BASLIK = {"durum": "Durumlar", "ayar": "Ayarlar", "olay": "Olaylar",
               "secenek": "Seçenekler", "aktif_program": "Programlar",
               "secili_program": "Programlar", "program": "Programlar",
               "komut": "Komutlar", "liste": "Diğer",
               "program_grubu": "Diğer", None: "Profilde olmayan UID'ler"}


def _ekrana(satir):
    print(satir, flush=True)


def kisa_ad(ad):
    if not ad:
        return ad
    for onek, yerine in _KISA:
        if ad.startswith(onek):
            return yerine + ad[len(onek):]
    return ad


def maskele(metin, gizlenecekler):
    for gizli in gizlenecekler:
        if gizli and len(gizli) >= 6 and gizli in metin:
            metin = metin.replace(gizli, "***")
    return metin


def bilgi_sirsiz(bilgi):
    """Cihaz bilgisi -> dokume yazilabilir hali."""
    cikti = {}
    for anahtar, deger in sorted((bilgi or {}).items()):
        if anahtar in BILGI_GORUNUR and isinstance(deger, (str, int, float,
                                                           bool)):
            cikti[anahtar] = deger
        else:
            cikti[anahtar] = {"var": deger not in (None, ""),
                              "tur": type(deger).__name__,
                              "uzunluk": len(str(deger))}
    return cikti


def _json_uyumlu(deger):
    if isinstance(deger, (str, int, float, bool)) or deger is None:
        return deger
    if isinstance(deger, list):
        return [_json_uyumlu(d) for d in deger]
    if isinstance(deger, dict):
        return {str(k): _json_uyumlu(v) for k, v in deger.items()}
    return str(deger)


def deger_kaydi(aciklama, uid, ham):
    kayit = aciklama.ogeler.get(uid) or {}
    satir = {"uid": uid, "ad": kayit.get("ad"), "tur": kayit.get("tur"),
             "ham": _json_uyumlu(ham),
             "deger": _json_uyumlu(aciklama.deger_coz(uid, ham))}
    if kayit.get("erisim"):
        satir["erisim"] = kayit["erisim"]
    return satir


def profil_ozeti(aciklama):
    """Profilden (cihaza gitmeden) programlar, ayarlar ve komutlar."""
    def secenek(s):
        cikti = {k: s[k] for k in ("uid", "ad", "erisim", "mevcut", "min",
                                   "max", "adim", "varsayilan",
                                   "canli_guncelleme") if k in s}
        if s.get("degerler"):
            cikti["degerler"] = {str(k): v for k, v in s["degerler"].items()}
        return cikti

    return {
        "programlar": [
            {"uid": p["uid"], "ad": p["ad"], "grup": p.get("grup"),
             "mevcut": p.get("mevcut"), "calistirma": p.get("calistirma"),
             "secenekler": [secenek(s) for s in p.get("secenekler", [])]}
            for p in sorted(aciklama.programlar.values(),
                            key=lambda p: (p.get("grup") or "", p["ad"]
                                           or ""))],
        "ayarlar": [secenek(a) for a in sorted(
            aciklama.ayarlar.values(), key=lambda a: a["ad"] or "")],
        "komutlar": [{k: c[k] for k in ("uid", "ad", "erisim", "mevcut")
                      if k in c} for c in aciklama.komutlar.values()],
        "sayilar": {"durum": len(aciklama.durumlar),
                    "ayar": len(aciklama.ayarlar),
                    "olay": len(aciklama.olaylar),
                    "komut": len(aciklama.komutlar),
                    "secenek": len(aciklama.secenekler),
                    "program": len(aciklama.programlar)},
    }


def _gorunur(deger):
    if isinstance(deger, (dict, list)):
        metin = json.dumps(deger, ensure_ascii=False)
        return metin if len(metin) <= 80 else metin[:79] + "…"
    return str(deger)


def _degerleri_bas(satirlar, yaz):
    gruplar = {}
    for satir in satirlar:
        gruplar.setdefault(satir["tur"] if satir["tur"] in _TUR_SIRASI
                           else None, []).append(satir)
    basilan = set()
    for tur in _TUR_SIRASI + (None,):
        if tur not in gruplar:
            continue
        baslik = _TUR_BASLIK[tur]
        if baslik not in basilan:
            yaz("  — %s" % baslik)
            basilan.add(baslik)
        for satir in sorted(gruplar[tur], key=lambda s: (s["ad"] or "",
                                                         s["uid"])):
            ad = kisa_ad(satir["ad"]) or "? uid %d" % satir["uid"]
            yaz("    %-48s %s" % (ad, _gorunur(satir["deger"])))


def _yaz_json(yol, veri, gizlenecekler):
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    metin = maskele(json.dumps(veri, ensure_ascii=False, indent=2),
                    gizlenecekler)
    gecici = yol.with_name(yol.name + ".yeni")
    gecici.write_text(metin + "\n", encoding="utf-8")
    gecici.replace(yol)


def calistir(profil_yolu, adres, sure=30.0, cikti=None, port=websoket.PORT,
             yaz=_ekrana, oturum_ayarlari=None, hazir_bekleme=HAZIR_BEKLEME_SN):
    """Dokumu alir; cikis kodu: 0 tamam, 1 baglanti/el sikisma olmadi,
    2 profil / kullanim hatasi."""
    try:
        profil = profil_.oku(profil_yolu)
    except profil_.ProfilHatasi as hata:
        yaz("Profil okunamadı: %s" % hata)
        return 2
    gizlenecekler = list(profil.gizlenecekler)
    ham_yaz = yaz

    def yaz(satir):     # noqa: F811 — son savunma: ekrana giden her satir
        ham_yaz(maskele(satir, gizlenecekler))

    aciklama = profil.aciklama
    b = aciklama.bilgi
    yaz("Profil: %s %s %s (tarif %s.%s) — %s, anahtar okundu (gösterilmez)"
        % (profil.marka or b.get("marka"), b.get("tur"),
           b.get("model") or profil.vib, b.get("surum"), b.get("revizyon"),
           profil.baglanti))
    if profil.baglanti != "TLS":
        yaz("Bu makine %s kipinde; bu araç yalnız TLS-PSK (443) "
            "destekliyor." % profil.baglanti)
        return 2

    kilit = threading.Lock()
    bildirimler = []
    baslangic = [None]

    def dinleyici(mesaj):
        an = time.monotonic()
        for oge in mesaj.get("data") or []:
            if not isinstance(oge, dict):
                continue
            uid = oge.get("uid")
            try:
                uid = int(uid)
            except (TypeError, ValueError):
                continue
            satir = {"t": round(an - (baslangic[0] or an), 2),
                     "kaynak": mesaj["resource"]}
            if mesaj["resource"] == "/ro/values" and "value" in oge:
                satir.update(deger_kaydi(aciklama, uid, oge["value"]))
                metin = "%s = %s" % (kisa_ad(satir["ad"])
                                     or "? uid %d" % uid,
                                     _gorunur(satir["deger"]))
            else:
                satir.update({"uid": uid, "ad": aciklama.ad(uid),
                              "degisiklik": _json_uyumlu(
                                  {k: v for k, v in oge.items()
                                   if k != "uid"})})
                metin = "%s tarifi değişti: %s" % (
                    kisa_ad(satir["ad"]) or "? uid %d" % uid,
                    _gorunur(satir["degisiklik"]))
            with kilit:
                bildirimler.append(satir)
                if baslangic[0] is not None:
                    yaz("  +%5.1f sn  %s" % (satir["t"], metin))

    ayarlar = dict(oturum_ayarlari or {})
    ayarlar.setdefault("yeniden_baglan", False)
    ayarlar.setdefault("cihaz_adi", oturum_.ARAC_CIHAZ_ADI)
    ayarlar.setdefault("cihaz_kimligi", oturum_.ARAC_CIHAZ_KIMLIGI)
    oturum = oturum_.Oturum(adres, profil.anahtar, port=port,
                            dinleyici=dinleyici,
                            gunluk=lambda satir: yaz("  (oturum) " + satir),
                            **ayarlar)
    dokum = {"surum": SURUM, "an": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
             "adres": adres,
             "profil": {"marka": profil.marka, "tur": b.get("tur"),
                        "model": b.get("model"), "vib": profil.vib,
                        "tarif_surumu": "%s.%s" % (b.get("surum"),
                                                   b.get("revizyon")),
                        "baglanti": profil.baglanti},
             "tamam": False, "durum": None, "hata": None, "servisler": {},
             "bilgi": {}, "degerler": [], "aciklama_degisiklikleri": [],
             "el_sikisma_hatalari": [], "gonderilenler": [],
             "dinleme_sn": sure,
             "bildirimler": [], "profil_ozeti": profil_ozeti(aciklama)}
    yaz("%s:%s bağlanılıyor — yalnız okuma..." % (adres, port))
    oturum.baslat()
    try:
        hazir = oturum.hazir_bekle(hazir_bekleme)
        if not hazir:
            dokum["durum"], dokum["hata"] = oturum.durum, oturum.son_hata
            # El sikisma nerede kaldi: dokum kendini anlatsin.
            dokum["servisler"] = oturum.servisler()
            dokum["bilgi"] = bilgi_sirsiz(oturum.bilgi())
            dokum["el_sikisma_hatalari"] = oturum.el_sikisma_hatalari()
            dokum["gonderilenler"] = [list(c) for c in
                                      oturum.gonderilenler()]
            if dokum["servisler"]:
                yaz("Servisler: " + ", ".join(
                    "%s v%s" % (k, v)
                    for k, v in sorted(dokum["servisler"].items())))
            if dokum["gonderilenler"]:
                yaz("Cihaza giden: " + ", ".join(
                    "%s %s" % tuple(c) for c in dokum["gonderilenler"]))
            if oturum.durum == "anahtar_hatasi":
                yaz("Makine anahtarı REDDETTİ: profil bu makinenin değil ya "
                    "da makine yeniden eşlenmiş (profili yeniden indir).")
            else:
                yaz("Bağlanılamadı (%s): %s" % (oturum.durum,
                                                oturum.son_hata or "zaman aşımı"))
            return 1
        servisler = oturum.servisler()
        dokum["servisler"] = servisler
        yaz("Servisler: " + ", ".join("%s v%s" % (k, v) for k, v in
                                       sorted(servisler.items())))
        bilgi = oturum.bilgi()
        for anahtar in ("deviceID", "serialNumber", "mac", "shipSki",
                        "fdString"):
            if isinstance(bilgi.get(anahtar), str):
                gizlenecekler.append(bilgi[anahtar])
        dokum["bilgi"] = bilgi_sirsiz(bilgi)
        if bilgi:
            yaz("Cihaz: %s %s, yazılım %s, donanım %s"
                % (bilgi.get("brand"), bilgi.get("vib"),
                   bilgi.get("swVersion"), bilgi.get("hwVersion")))
        degerler = oturum.degerler()
        satirlar = [deger_kaydi(aciklama, uid, ham)
                    for uid, ham in sorted(degerler.items())]
        yaz("Değerler (%d):" % len(satirlar))
        _degerleri_bas(satirlar, yaz)
        degisiklikler = oturum.aciklama_degisiklikleri()
        for hata in oturum.el_sikisma_hatalari():
            yaz("  ! %s okunamadı: %s" % (hata["kaynak"], hata["hata"]))
        yaz("Tarif değişiklikleri (allDescriptionChanges): %d UID"
            % len(degisiklikler))
        with kilit:
            baslangic[0] = time.monotonic()
        yaz("%.0f sn bildirim dinleniyor (makinede bir şey yaparsan burada "
            "görünür)..." % sure)
        son = time.monotonic() + sure
        while time.monotonic() < son and oturum.durum == "bagli":
            time.sleep(min(0.2, max(0.0, son - time.monotonic())))
        if oturum.durum != "bagli":
            yaz("Bağlantı dinleme sırasında koptu: %s" % oturum.son_hata)
        degerler = oturum.degerler()
        dokum["degerler"] = [deger_kaydi(aciklama, uid, ham)
                             for uid, ham in sorted(degerler.items())]
        dokum["aciklama_degisiklikleri"] = [
            dict({"uid": uid, "ad": aciklama.ad(uid)}, **_json_uyumlu(d))
            for uid, d in sorted(oturum.aciklama_degisiklikleri().items())]
        dokum["el_sikisma_hatalari"] = oturum.el_sikisma_hatalari()
        dokum["gonderilenler"] = [list(c) for c in oturum.gonderilenler()]
        yaz("Cihaza giden (hepsi okuma / el sıkışma): " + ", ".join(
            "%s %s" % c for c in oturum.gonderilenler()))
        with kilit:
            dokum["bildirimler"] = list(bildirimler)
        dokum["durum"], dokum["hata"] = oturum.durum, oturum.son_hata
        dokum["tamam"] = True
        dokum["bilinmeyen_uidler"] = sorted(
            uid for uid in degerler if uid not in aciklama.ogeler)
        yaz("Bildirim: %d, profilde olmayan UID: %d"
            % (len(dokum["bildirimler"]), len(dokum["bilinmeyen_uidler"])))
        return 0
    finally:
        oturum.durdur()
        if cikti:
            _yaz_json(cikti, dokum, gizlenecekler)
            yaz("Döküm yazıldı (anahtar, seri no, MAC içermez): %s" % cikti)


def main(argv=None):
    ayristirici = argparse.ArgumentParser(
        description="Siemens kahve makinesini ev ağında (Home Connect, "
                    "bulutsuz) YALNIZ OKUR: değerleri adlarıyla basar, "
                    "bildirimleri dinler, döküm yazar. Hiçbir şey yazmaz.")
    ayristirici.add_argument("--profil", required=True,
                             help="homeconnect-profile-downloader zip'i")
    ayristirici.add_argument("--adres", required=True,
                             help="makinenin IP'si (örn. 192.168.1.40)")
    ayristirici.add_argument("--sure", type=float, default=30.0,
                             help="bildirim dinleme süresi, sn (vars. 30)")
    ayristirici.add_argument("--cikti", help="döküm JSON'u (vars. "
                             "~/.local/state/haaland/%s)" % DOSYA_ADI)
    ayristirici.add_argument("--port", type=int, default=websoket.PORT,
                             help=argparse.SUPPRESS)    # testler icin
    args = ayristirici.parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9.:\-]{1,64}", args.adres):
        _ekrana("--adres: IP adresi olmalı")
        return 2
    if not 0 <= args.sure <= 3600:
        _ekrana("--sure: 0-3600 sn")
        return 2
    cikti = args.cikti
    if not cikti:
        durum_kok = Path(os.environ.get("XDG_STATE_HOME")
                         or Path.home() / ".local" / "state")
        cikti = durum_kok / "haaland" / DOSYA_ADI
    return calistir(args.profil, args.adres, sure=args.sure, cikti=cikti,
                    port=args.port)


if __name__ == "__main__":
    sys.exit(main())
