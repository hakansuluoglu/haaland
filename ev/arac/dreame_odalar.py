"""Dreame robot supurgenin ODA LISTESI — salt okuma.

    python -m ev.arac.dreame_odalar

Ne yapar: cihazlar.json'daki bulut (Dreamehome) supurgesinin kayitli
haritasindan oda adlarini ve oda numaralarini cikarir; ekrana ve
`~/.local/state/haaland/dreame_odalar.json` dosyasina YALNIZ bunlari yazar
ve cihazlar.json'daki supurge kaydina yapistirilacak hazir `"odalar"`
blogunu basar. Surucu `oda_temizle` eylemini o blok varsa sunar; sesli
"mutfağı süpür" de oda adlarini oradan tanir.

Adimlar (hepsi okuma):
  1) supurgeden 6.8 ozelligi okunur (kayitli harita dosyasinin adi),
  2) Dreame bulutundan o dosyanin imzali indirme adresi istenir (govde
     bicimi kaynaklarda iki turlu; sirayla en cok ikisi denenir),
  3) dosya depolama sunucusundan indirilir (https, yonlendirme yok, Dreame
     belirteci o sunucuya gitmez) ve BELLEKTE cozulur.

Ne YAPMAZ: hicbir ozellik yazmaz, hicbir eylem cagirmaz (harita istegi
6.1 dahil), supurgeyi hareket ettirmez. Harita dosyasini, piksellerini,
koordinat / komsuluk / boyut bilgisini, dosya adini, indirme adresini diske
de ekrana da YAZMAZ — ev plani ozel veridir. Belirtec, kullanici ve cihaz
numarasi gorunmez. Giris yapmaz: oturum yoksa `python -m
ev.arac.dreame_giris`.

Oda adi: uygulamada verdigin ad; vermediysen hazir oda turunun adi (Dreame
uygulamasindaki yazimla bire bir olmayabilir) ya da "Oda <no>". Kayda
yapistirirken adlari istedigin gibi degistirebilirsin: numaralar onemli.
Uygulamada oda bolunur / birlestirilir / harita yeniden cikarilirsa
numaralar degisir — araci yeniden calistir.
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from ev import arac, kayit
from ev.arac.dreame_dokum import _supurge_sec
from ev.arac.dreame_giris import sorun_tanisi_yaz
from ev.suruculer import dreame, dreame_harita, dreamehome

SURUM = 1
DOSYA_ADI = "dreame_odalar.json"
KOMUT = arac.komut("dreame_odalar")
HARITA_LISTESI = (6, 8)


def _ekrana(satir):
    print(satir, flush=True)


def _dosya_al(nesne, ad, yaz):
    """Dosyayi indirir -> (metin, govde bicimi, depolama sunucusunun adi).
    Adres istegi + indirme en cok iki kez (iki govde bicimi) denenir."""
    son = None
    for bicim in dreamehome.DOSYA_BICIMLERI:
        try:
            adres = nesne._dosya_adresi(ad, bicim)
            sunucu = dreamehome.dosya_sunucusu(adres)
            govde = dreamehome.dosya_indir(adres)
        except (dreamehome.OturumDustu, dreamehome.Ulasilamadi):
            raise
        except dreamehome.BulutHatasi as hata:
            son = hata
            yaz("  (adres biçimi %s olmadı: %s)"
                % (bicim, dreamehome._guvenli_metin(str(hata), 160)))
            continue
        return govde.decode("utf-8", "replace"), bicim, sunucu
    raise son


def odalari_al(nesne, model, yaz=_ekrana):
    """Supurgenin guncel haritasindaki odalar -> (oda listesi, bilgi
    sozlugu). Yalniz okuma; hicbir sey diske yazilmaz."""
    yanit = nesne._ozellikleri_oku([("harita_listesi",) + HARITA_LISTESI])
    kayit_ = yanit[0] if isinstance(yanit, list) and len(yanit) == 1 else {}
    if not isinstance(kayit_, dict) or kayit_.get("code") != 0:
        raise dreame_harita.HaritaHatasi(
            "süpürge kayıtlı harita dosyasını bildirmedi (6.8 okunamadı)")
    ad, anahtar = dreame_harita.nesne_adi(kayit_.get("value"))
    iv = dreame_harita.HARITA_IV.get(model)
    metin, bicim, sunucu = _dosya_al(nesne, ad, yaz)
    secilen = dreame_harita.guncel_kayit(metin)
    if "rismobj" in secilen:
        # harita yuku ayri dosyada (T request_map_list, "server": 1)
        ad2, _, anahtar2 = secilen["rismobj"].partition(",")
        metin, bicim, sunucu = _dosya_al(nesne, ad2, yaz)
        bilgi = dreame_harita.yuk_bilgisi(metin, iv, anahtar2 or None)
    else:
        bilgi = dreame_harita.yuk_bilgisi(
            secilen["map"], iv, anahtar if secilen.get("sarmasiz") else None)
    return dreame_harita.odalar(bilgi), {"adres_bicimi": bicim,
                                         "harita_sunucusu": sunucu}


def kayit_blogu(odalar):
    """cihazlar.json'a yapistirilacak `"odalar": {...}` satiri."""
    return '"odalar": ' + json.dumps({o["ad"]: o["no"] for o in odalar},
                                     ensure_ascii=False)


def calistir(cihaz=None, cihaz_dosya=None, gizli_dosya=None, cikti=None,
             yaz=_ekrana):
    """Oda listesini alir, basar, `cikti`ya yazar; cikis kodu (0 = tamam)."""
    cihazlar, gizli = kayit.yukle(cihaz_dosya or kayit.CIHAZ_DOSYA,
                                  gizli_dosya or kayit.GIZLI_DOSYA)
    kimlik, secilen = _supurge_sec(cihazlar, cihaz)
    if kimlik is None:
        yaz(secilen)
        return 2
    try:
        nesne = dreame.DreameSupurge(secilen, gizli)
    except ValueError as hata:
        yaz(str(hata))
        return 2
    model = secilen.get("model")
    yaz("%s (%s) oda listesi okunuyor — yalnız okuma..."
        % (secilen.get("ad") or kimlik, model))
    oturum = gizli.get(nesne._oturum_adi)
    oturum = oturum if isinstance(oturum, dict) else {}

    def gizlenecekler():
        yeni = gizli.get(nesne._oturum_adi)
        yeni = yeni if isinstance(yeni, dict) else {}
        return ([o.get(a) for o in (oturum, yeni)
                 for a in ("erisim", "yenileme", "kullanici_no")]
                + [(nesne._kayit or {}).get("cihaz_no")])
    sonuc = {"surum": SURUM, "an": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
             "cihaz": kimlik, "model": model, "tamam": False,
             "adres_bicimi": None, "harita_sunucusu": None, "odalar": [],
             "hata": None}
    kod = 1
    try:
        odalar, bilgi = odalari_al(nesne, model, yaz)
        sonuc.update(bilgi, odalar=odalar, tamam=True)
        kod = 0
    except dreamehome.OturumDustu:
        sonuc["hata"] = "oturum_dustu"
        yaz("Dreame oturumu düşmüş — önce yeniden giriş: `%s`"
            % arac.komut("dreame_giris"))
    except (dreamehome.BulutHatasi, dreame_harita.HaritaHatasi) as hata:
        sonuc["hata"] = type(hata).__name__
        yaz("Oda listesi alınamadı: %s"
            % dreamehome._guvenli_metin(str(hata), 300))
    if cikti:
        sorun_tanisi_yaz(sonuc, cikti, gizlenecekler())
        os.chmod(cikti, 0o600)      # oda adlari: yalniz sahibi okusun
    if kod:
        return kod
    if sonuc["harita_sunucusu"]:
        yaz("Harita sunucusu: %s (adres biçimi %s)"
            % (sonuc["harita_sunucusu"], sonuc["adres_bicimi"]))
    if not sonuc["odalar"]:
        yaz("Haritada oda bilgisi yok — uygulamada harita odalara "
            "bölünmüş mü?")
        return 1
    yaz("Odalar (%d):" % len(sonuc["odalar"]))
    _KAYNAK = {"kullanici": "", "tur": "  (hazır tür adı)",
               "numara": "  (adsız)"}
    for oda in sonuc["odalar"]:
        yaz("  %2d  %s%s" % (oda["no"], oda["ad"],
                             _KAYNAK.get(oda["ad_kaynagi"], "")))
    yaz("cihazlar.json'daki süpürge kaydına eklenecek satır (adları "
        "istediğin gibi değiştirebilirsin):")
    yaz("  " + kayit_blogu(sonuc["odalar"]))
    if cikti:
        yaz("Liste yazıldı (yalnız oda adı + numarası): %s" % cikti)
    return 0


def main(argv=None):
    ayristirici = argparse.ArgumentParser(
        description="Dreame robot süpürgenin kayıtlı haritasındaki oda "
                    "adlarını ve numaralarını okur (yalnız okuma; haritayı "
                    "diske yazmaz, süpürgeyi hareket ettirmez).")
    ayristirici.add_argument(
        "--cihaz", help="cihazlar.json'daki kimlik (tek süpürge varsa "
                        "gerekmez)")
    args = ayristirici.parse_args(argv)
    if args.cihaz and not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", args.cihaz):
        _ekrana("--cihaz: cihazlar.json'daki kimlik olmalı")
        return 2
    durum_kok = Path(os.environ.get("XDG_STATE_HOME")
                     or Path.home() / ".local" / "state")
    return calistir(cihaz=args.cihaz,
                    cikti=durum_kok / "haaland" / DOSYA_ADI)


if __name__ == "__main__":
    sys.exit(main())
