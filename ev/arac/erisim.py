"""Panele girebilen cihazlarin listesi (izin listesi) — komut satirindan.

Kullanim (depo kokunden):
    python -m ev.arac.erisim liste
    python -m ev.arac.erisim ekle a4:83:e7:11:22:33 Deniz telefon
    python -m ev.arac.erisim kaldir a4:83:e7:11:22:33
    python -m ev.arac.erisim ekle 100.64.0.22 Deniz Mac
    python -m ev.arac.erisim ekle 3c:22:fb:44:55:66 Ada --ev-halki

Sunucuyla AYNI dosyayi kullanir (ev/erisim.json); calisan sunucu degisikligi
yeniden baslatmadan, bir sonraki istekte gorur. Bu araci calistirabilen
zaten bu bilgisayardadir — panelde "yonetici" olan da odur.

liste   izinli cihazlar + paneli son acan IZINSIZ cihazlar (sunucunun
        ev/erisim-gorulen.json'a yazdigi kadariyla; sunucu onu en sik
        dakikada bir yazar). MAC yazmak gerekmesin diye: telefondan paneli
        ac, burada MAC'ini gor, `ekle` ile adlandir. Hicbir dosyaya yazmaz.
ekle    cihazi listeye ekler; listedeyse adini degistirir. MAC'in yazimi
        serbest (a4:83:.., A4-83-.., a483e7..); ad tirnaksiz da yazilabilir.
        MAC yerine Tailscale adresi (100.x.y.z) yazilirsa o cihaz Tailscale
        uzerinden (ev disindan) gelince izinli sayilir. Tailscale adresini
        cihazin Tailscale uygulamasi ya da `tailscale status` gosterir.
        --ev-halki: cihaz "ev halkı" olur — kamerayi ve `ozel` cihazlari
        GORMEZ (misafir gibi), Haaland'la sesli konusabilir. Bayraksiz
        `ekle` duzeyi her zaman izinli yapar (ev halkini geri yukseltir).
kaldir  cihazi listeden cikarir.

Agda hicbir sey yapmaz (komsu tablosu okunmaz, paket cikmaz).
Ne "izinli" ne demek, sinirlari ne: ev/README.md "Erişim".

Cikis kodu: 0 tamam; 1 kaldirilacak cihaz listede yok; 2 gecersiz girdi /
dosya yazilamadi.
"""
import argparse
import sys
import time

from ev import erisim


def cozumleyici():
    c = argparse.ArgumentParser(
        prog="python -m ev.arac.erisim",
        description="Ev paneline girebilen cihazlar (izin listesi).")
    c.add_argument("--dosya", default=str(erisim.dosya_yolu()),
                   help="izin listesi dosyasi (varsayilan: ev/erisim.json)")
    alt = c.add_subparsers(dest="komut", required=True)
    liste = alt.add_parser("liste", help="izinli ve son gorulen cihazlar")
    liste.add_argument("--simdi", type=int, default=None,
                       help=argparse.SUPPRESS)     # testler icin: epoch sn
    ekle = alt.add_parser("ekle", help="cihaza izin ver / adini degistir")
    ekle.add_argument("mac", help="MAC adresi ya da Tailscale adresi")
    ekle.add_argument("ad", nargs="+")
    ekle.add_argument(
        "--ev-halki", action="store_true",
        help="ev halki: kamerayi ve ozel cihazlari gormez, sesli konusabilir."
             " Bayraksiz ekleme (listede olan cihazda da) duzeyi izinli "
             "yapar.")
    kaldir = alt.add_parser("kaldir", help="cihazin iznini kaldir")
    kaldir.add_argument("mac")
    return c


_DUZEY_ADLARI = {erisim.IZINLI: "izinli", erisim.EV_HALKI: "ev halkı"}


def _duzey_adi(duzey):
    return _DUZEY_ADLARI.get(duzey, duzey)


def _zaman(epoch):
    if epoch is None:
        return "—"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(epoch))


def _liste(dosya, simdi, yaz):
    liste = erisim.dosyadan_liste(dosya, simdi)
    if not liste["izinli"]:
        yaz("İzinli cihaz yok. (Bu bilgisayar her zaman girer.)")
    else:
        yaz("İzinli cihazlar (%d):" % len(liste["izinli"]))
        for c in liste["izinli"]:
            yaz("  %-24s %s  %-8s %-8s son görülme: %s%s" % (
                c["ad"], c["mac"], _duzey_adi(c["duzey"]), c["ipucu"] or "",
                _zaman(c["son_gorulme"]),
                " (%s)" % c["son_adres"] if c["son_adres"] else ""))
    if liste["tailscale"]:
        yaz("")
        yaz("Tailscale'den izinli (%d):" % len(liste["tailscale"]))
        for c in liste["tailscale"]:
            yaz("  %-24s %s  %-8s eklendi: %s" % (
                c["ad"], c["adres"], _duzey_adi(c["duzey"]),
                _zaman(c["eklendi"])))
    yaz("")
    if not liste["gorulen"]:
        yaz("Son görülen izinsiz cihaz yok (son bir hafta; sunucu dosyaya "
            "en sık dakikada bir yazar).")
        return
    yaz("Son görülen, izinsiz cihazlar (%d):" % len(liste["gorulen"]))
    for g in liste["gorulen"]:
        yaz("  %s  %-8s %-15s son: %s  ilk: %s" % (
            g["mac"], g["ipucu"] or "?", g["son_adres"] or "",
            _zaman(g["son"]), _zaman(g["ilk"])))
    yaz("İzin vermek için:")
    yaz('  python -m ev.arac.erisim ekle %s "Ad"' % liste["gorulen"][0]["mac"])


def ana(argv=None, yaz=print):
    secenekler = cozumleyici().parse_args(argv)
    if secenekler.komut == "liste":
        _liste(secenekler.dosya, secenekler.simdi, yaz)
        return 0
    liste = erisim.Erisim(dosya=secenekler.dosya)
    try:
        if secenekler.komut == "ekle":
            ad = " ".join(secenekler.ad)
            duzey = erisim.EV_HALKI if secenekler.ev_halki else erisim.IZINLI
            if erisim.tailscale_mi(secenekler.mac):
                c = liste.tailscale_izin_ver(secenekler.mac, ad, duzey)
                yaz("izin verildi (Tailscale): %s (%s) — %s" % (
                    c["ad"], c["adres"], _duzey_adi(c["duzey"])))
                return 0
            c = liste.izin_ver(secenekler.mac, ad, duzey)
            yaz("izin verildi: %s (%s) — %s" % (c["ad"], c["mac"],
                                                _duzey_adi(c["duzey"])))
            return 0
        if erisim.tailscale_mi(secenekler.mac):
            adres = erisim.tailscale_dogrula(secenekler.mac)
            ad = (erisim.dosyadan_tailscale(secenekler.dosya).get(adres)
                  or {}).get("ad")
            if not liste.tailscale_kaldir(adres):
                yaz("bu Tailscale adresi listede yok: %s" % adres)
                return 1
            yaz("izin kaldırıldı (Tailscale): %s (%s)" % (ad, adres))
            return 0
        mac = erisim.mac_dogrula(secenekler.mac)
        ad = (erisim.izinli_oku(secenekler.dosya).get(mac) or {}).get("ad")
        if not liste.kaldir(mac):
            yaz("bu cihaz listede yok: %s" % secenekler.mac)
            return 1
        yaz("izin kaldırıldı: %s (%s)" % (ad, erisim.ag.mac_yaz(mac)))
        return 0
    except erisim.Gecersiz as hata:
        yaz("olmadı: %s" % hata)
        return 2
    except OSError as hata:
        yaz("izin listesi yazılamadı (%s): %s"
            % (secenekler.dosya, type(hata).__name__))
        return 2


if __name__ == "__main__":
    sys.exit(ana())
