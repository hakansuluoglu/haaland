"""Gun dogumu / gun batimi cizelgesi + zamanli rutinler ne zaman atesler.

Kullanim (depo kokunden):
    python -m ev.arac.gunes            # bugun + 7 gun
    python -m ev.arac.gunes --gun 30

Yalniz OKUR ve hesaplar: internet, ag, cihaz yok; cihaz listesi ve
sifreler yuklenmez; hicbir dosyaya yazmaz. Okudugu dosyalar: rutinler.json
(zamanli rutinler), zamanlayicinin durum dosyasi (hangi gun ateslendi —
yoksa "hic ateslenmedi" sayilir) ve yanindaki mod.json (aktif mod: "film
modu" surerken zamanli rutinler bekler; ev/mod.py).

Konum ve saat dilimi servisle ayni yerden: EV_KONUM, EV_SAAT_DILIMI
(ev/gunes.py). Saatler almanaklardaki gibi en yakin dakikaya yuvarlanir.

"Sonraki atesleme", ev servisi O AN calisiyorsa (ve makine uyanik, evdeyse)
gerceklesir: bu arac servisin calisip calismadigina bakmaz.
"""
import argparse
import datetime as dt
import os
import sys
import time

from ev import gunes, mod, rutin, zamanlayici

GUN_ADLARI = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")
_OLAY = {"gun_batimi": "gün batımı", "gun_dogumu": "gün doğumu"}


def _yuvarla(an):
    """En yakin dakika (almanak gelenegi)."""
    return (an + dt.timedelta(seconds=30)).replace(second=0, microsecond=0)


def _saat(an):
    return _yuvarla(an).strftime("%H:%M")


def zaman_yazisi(zaman):
    """Denetlenmis `zaman` -> "gün batımından 15 dk önce" gibi."""
    if zaman["tur"] == "saat":
        metin = "saat " + zaman["saat"]
    else:
        kayma, olay = zaman.get("kayma_dk", 0), _OLAY[zaman["tur"]]
        metin = (olay + "nda" if not kayma else "%sndan %d dk %s" % (
            olay, abs(kayma), "önce" if kayma < 0 else "sonra"))
    if zaman.get("gunler"):
        metin += " (%s)" % ", ".join(zaman["gunler"])
    return metin


def _gun_yazisi(an, bugun):
    fark = (an.date() - bugun).days
    gun = {-1: "dün", 0: "bugün", 1: "yarın"}.get(fark) or "%s %s" % (
        an.date().isoformat(), GUN_ADLARI[an.weekday()])
    return "%s %s" % (gun, _saat(an))


def main(argv=None, yaz=print, ortam=os.environ, simdi=None,
         rutin_dosyasi=None, durum_dosyasi=None):
    """Testler icin dikisler: ortam, simdi (epoch sn), dosya yollari."""
    ayristirici = argparse.ArgumentParser(
        prog="python -m ev.arac.gunes",
        description="Gun dogumu/batimi cizelgesi ve zamanli rutinlerin bir "
                    "sonraki ateslemesi. Yalniz okur; cihazlara dokunmaz.")
    ayristirici.add_argument("--gun", type=int, default=7, metavar="N",
                             help="bugunden sonra kac gun (varsayilan 7)")
    secenekler = ayristirici.parse_args(argv)
    try:
        konum, dilim = gunes.konum_oku(ortam), gunes.dilim_oku(ortam)
    except ValueError as hata:
        yaz("Hata: %s" % hata)
        return 2
    simdi = time.time() if simdi is None else simdi
    bugun = dt.datetime.fromtimestamp(simdi, dilim).date()

    yaz("Konum: %s, %s   Saat dilimi: %s" % (konum[0], konum[1], dilim.key))
    yaz("")
    yaz("Tarih           Doğuş  Batış")
    for fark in range(max(0, min(secenekler.gun, 366)) + 1):
        tarih = bugun + dt.timedelta(days=fark)
        sonuc = gunes.hesapla(tarih, konum, dilim)
        if sonuc["kutup"]:
            saatler = ("güneş batmıyor" if sonuc["kutup"] == "gunduz"
                       else "güneş doğmuyor")
        else:
            saatler = "%s  %s" % (_saat(sonuc["dogus"]), _saat(sonuc["batis"]))
        yaz("%s %s  %s%s" % (tarih.isoformat(), GUN_ADLARI[tarih.weekday()],
                             saatler, "  ← bugün" if fark == 0 else ""))

    rutinler = rutin.yukle(rutin_dosyasi or rutin.RUTIN_DOSYA)
    dosya = durum_dosyasi or zamanlayici.durum_dosyasi(ortam)
    izleyen = zamanlayici.Zamanlayici(
        lambda: rutinler, lambda ad, r: None, durum_dosyasi=dosya,
        konum=konum, dilim=dilim, saat=lambda: simdi,
        gunluk=lambda satir: None)      # baslatilmaz: yalniz `sonraki` sorulur
    son_atesler = izleyen.son_atesler()
    yaz("")
    yaz("Zamanlı rutinler:")
    zamanli = 0
    for ad, r in rutinler.items():
        if not isinstance(r, dict) or r.get("zaman") is None:
            continue
        zamanli += 1
        zaman, neden = rutin.zaman_al(r)
        if zaman is None:
            yaz("  %s — zaman alanı geçersiz, ateşlemez: %s" % (ad, neden))
            continue
        sonraki = izleyen.sonraki(ad, r)
        if sonraki is None:
            ne_zaman = "önümüzdeki %d günde ateşleme yok" % (
                zamanlayici.SONRAKI_UFUK_GUN)
        else:
            an = dt.datetime.fromtimestamp(sonraki, dilim)
            ne_zaman = _gun_yazisi(an, bugun)
            if sonraki <= simdi:
                ne_zaman += " (geçti; telafi penceresinde — servis " \
                            "çalışıyorsa şimdi ateşler)"
        pencere = rutin.gec_kalma_dk(zaman)
        ek = ("yalnız zamanında" if pencere == 0 else
              "en geç %d dk sonra" % pencere)
        if sonraki is not None and pencere:
            ek = "en geç %s" % _saat(dt.datetime.fromtimestamp(
                sonraki + pencere * 60, dilim))
        yaz("  %s — %s: %s → %s; %s" % (
            ad, r.get("baslik") or ad, zaman_yazisi(zaman), ne_zaman, ek))
        son = son_atesler.get(ad)
        if isinstance(son, dict) and isinstance(son.get("ates"), (int, float)):
            yaz("      son ateşleme %s" % dt.datetime.fromtimestamp(
                son["ates"], dilim).strftime("%Y-%m-%d %H:%M"))
    if not zamanli:
        yaz("  (yok)")
    aktif = mod.oku(os.path.join(os.path.dirname(str(dosya)),
                                 mod.DOSYA_ADI))
    if aktif:
        bitis = dt.datetime.fromtimestamp(aktif["bitis"], dilim)
        yaz("")
        yaz("Aktif mod: %s (%s) — %s" % (
            aktif["ad"], aktif["rutin"],
            "süresi doldu; servis çalışınca bitirilecek"
            if aktif["bitis"] <= simdi else
            "en geç %s kendiliğinden biter; zamanlı rutinler o ana dek "
            "bekler (modda_da_kos olanlar hariç)" % _gun_yazisi(bitis, bugun)))
    yaz("")
    if not zamanlayici.acik(ortam):
        yaz("DİKKAT: EV_ZAMANLAYICI kapalı — zamanlı rutinler ateşlemez.")
    yaz("Not: ateşleme için ev servisi o an çalışıyor, makine uyanık ve evde "
        "olmalı; kaçan an yalnız \"en geç\" saatine kadar telafi edilir.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
