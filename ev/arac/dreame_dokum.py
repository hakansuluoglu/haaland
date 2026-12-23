"""Dreame robot supurgenin SALT-OKUMA ozellik dokumu.

    python -m ev.arac.dreame_dokum            # cihazdan oku
    python -m ev.arac.dreame_dokum --tablo    # yalniz tablo

Ne yapar: cihazlar.json'daki bulut (Dreamehome) supurgesine, kayitli
oturumla, ev/suruculer/dreame_ozellik.py'deki ozellikleri BIR kez sorar
(yalniz `get_properties`) ve sirsiz bir JSON dosyasi yazar:
`~/.local/state/haaland/dreame_dokum.json`. Bu dosya "bu modelde hangi
ozellik var, su an degeri ne" sorusunun kesin cevabidir; surucuyu
genisletmeden once bakilir.

Ne YAPMAZ: hicbir ozellik YAZMAZ, hicbir eylem CAGIRMAZ (harita istegi
dahil), supurgeyi hareket ettirmez, ses cikarmaz. Harita verisi (6.1-6.6),
fabrika / hata ayiklama (13, 14, 99) ve kamera (10001) servislerine hic
dokunmaz. Giris yapmaz, sifre sormaz: oturum yoksa ya da dusmusse
`python -m ev.arac.dreame_giris` gerekir. Yan etkisi tek: oturumun suresi
dolmak uzereyse surucunun kendi yoluyla yenilenir ve gizli.json'a geri
yazilir (calisan ev servisi yenisini dosyadan kendisi alir).

Dosyaya ne yazilir: her ozellik icin kimlik, ad, cihazin cevap kodu
(0 = var), degerin turu; degerin KENDISI yalniz tabloda "deger" isaretli
ozelliklerde (sayisal ayarlar, durumlar) ve adsiz kucuk sayilarda. Seri
numarasi, dosya yollari, saat dilimi, sehir, zamanlamalar, kullanicinin
yazdigi adlar icin yalniz "var mi + tur + uzunluk". Belirtec, kullanici
numarasi, cihaz numarasi dosyada da ekranda da gorunmez (son savunma:
metinde gecerlerse yildizlanir).

`--tablo` buluta / cihaza hic gitmez: ozellik ve eylem tablosunu (ad,
kimlik, okunur / yazilir, risk sinifi, "bu modelde var mi" kaniti) basar.

Lisans notu: parti boylari (PARTI, BUYUK_PARTI) Tasshack/dreame-vacuum'dan
("Copyright (c) 2022 Tasshack", MIT) alindi. Ayrinti ve MIT metni:
THIRD-PARTY-NOTICES.md (depo koku).
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from ev import arac, kayit
from ev.arac.dreame_giris import sorun_tanisi_yaz
from ev.suruculer import dreame, dreame_ozellik, dreamehome

SURUM = 1
DOSYA_ADI = "dreame_dokum.json"
KOMUT = arac.komut("dreame_dokum")
PARTI = 15          # tek istekte en cok ozellik (Tasshack max_properties)
BUYUK_PARTI = 10    # icinde buyuk (JSON) ozellik olan istekte (Tasshack)
ARA_SN = 0.5        # istekler arasi bekleme
UST_USTE_HATA = 3   # ust uste bu kadar istek bozulursa birakilir
METIN_SINIRI = 4000
KUCUK_SAYI = 100000     # adsiz ozellikte bundan kucuk sayi yazilir
_RISK = {"a": "(a) okuma", "b": "(b) ayar", "c": "(c) hareket/su/ses",
         None: "—"}


def _ekrana(satir):
    print(satir, flush=True)


def partiler(ozellikler):
    """Okuma isteklerine boler: buyuk ozelliklerin her biri ayri istekte
    (yaninda en cok BUYUK_PARTI - 1 kucuk), kalanlar PARTI'lik."""
    buyukler = [o for o in ozellikler
                if (o["siid"], o["piid"]) in dreame_ozellik.BUYUK]
    kucukler = [o for o in ozellikler
                if (o["siid"], o["piid"]) not in dreame_ozellik.BUYUK]
    sonuc = []
    for buyuk in buyukler:
        sonuc.append([buyuk] + kucukler[:BUYUK_PARTI - 1])
        kucukler = kucukler[BUYUK_PARTI - 1:]
    while kucukler:
        sonuc.append(kucukler[:PARTI])
        kucukler = kucukler[PARTI:]
    return sonuc


def okunacaklar():
    """Dokumde sorulacak ozellikler; yasak servisler ve harita verisi
    (6.7 / 6.8 disinda 6. servis) ASLA listede olmaz."""
    sonuc, gorulen = [], set()
    for o in dreame_ozellik.dokum_listesi():
        kimlik = (o["siid"], o["piid"])
        if (o["siid"] in dreame_ozellik.YASAK_SERVISLER
                or (o["siid"] == 6 and kimlik not in ((6, 7), (6, 8)))
                or kimlik in gorulen):
            continue
        gorulen.add(kimlik)
        sonuc.append(o)
    return sonuc


def _tur(deger):
    if isinstance(deger, bool):
        return "bool"
    for sinif, ad in ((int, "int"), (float, "float"), (str, "str"),
                      (list, "list"), (dict, "dict")):
        if isinstance(deger, sinif):
            return ad
    return "yok" if deger is None else type(deger).__name__


def _yazilabilir(deger):
    """Dokume girecek deger: metin JSON ise cozulur; uzunsa kirpilir."""
    if isinstance(deger, str):
        if deger[:1] in ("[", "{"):
            try:
                return json.loads(deger)
            except ValueError:
                pass
        return deger[:METIN_SINIRI]
    return deger


def ozellik_kaydi(ozellik, yanit):
    """Bir ozelligin dokum satiri (sirsiz)."""
    satir = {"kimlik": "%d.%d" % (ozellik["siid"], ozellik["piid"]),
             "anahtar": ozellik["anahtar"]}
    if ozellik.get("etiket"):
        satir["etiket"] = ozellik["etiket"]
    satir["kanit"] = ozellik["kanit"]
    if not isinstance(yanit, dict) or "code" not in yanit:
        satir["kod"] = None         # yanitta hic yok
        return satir
    kod = yanit.get("code")
    satir["kod"] = kod if isinstance(kod, int) else None
    if kod != 0:
        return satir
    deger = yanit.get("value")
    satir["tur"] = _tur(deger)
    if isinstance(deger, (str, list, dict)):
        satir["uzunluk"] = len(deger)
    if (ozellik["siid"], ozellik["piid"]) == (6, 8):
        satir.update(harita_listesi_ozeti(deger))
    adsiz_kucuk = (ozellik["dokum"] != "deger" and not ozellik.get("etiket")
                   and (isinstance(deger, bool)
                        or (isinstance(deger, (int, float))
                            and abs(deger) < KUCUK_SAYI)))
    if ozellik["dokum"] == "deger" or adsiz_kucuk:
        satir["deger"] = _yazilabilir(deger)
        anlam = dreame_ozellik.deger_metni(ozellik, deger)
        if anlam:
            satir["anlam"] = anlam
    return satir


def harita_listesi_ozeti(deger):
    """6.8'in SIRSIZ ozeti: alan adlari + harita sifreli mi (dosya adinin
    yaninda ",anahtar" var mi). Dosya yolu (kullanici / cihaz numarasi
    tasir) ve anahtar ASLA yazilmaz."""
    if isinstance(deger, str):
        try:
            deger = json.loads(deger)
        except ValueError:
            return {}
    if not isinstance(deger, dict):
        return {}
    ad = deger.get("object_name")
    return {"alanlar": sorted(a for a in deger if isinstance(a, str)
                              and re.fullmatch(r"[A-Za-z0-9_]{1,24}", a)),
            "dosya_var": bool(ad),
            "sifreli": "," in ad if isinstance(ad, str) else None}


def kip_cozumu(paket):
    """4.23 paketi -> {"kip", "anlam", "yikama_araligi", "nem"} (T
    split_group_value, paspas kaldirabilen model: dusuk 2 bit kip)."""
    if not isinstance(paket, int) or isinstance(paket, bool) or paket < 0:
        return None
    kip = paket & 0x03
    return {"kip": kip, "anlam": dreame_ozellik.DEGERLER["kip"].get(kip),
            "yikama_araligi": (paket >> 8) & 0xFF,
            "nem": (paket >> 16) & 0xFF}


def otomatik_ayar_cozumu(deger):
    """4.50 -> [{"anahtar", "ad", "etiket", "deger", "anlam", "kanit"}]."""
    if isinstance(deger, str):
        try:
            deger = json.loads(deger)
        except ValueError:
            return None
    if isinstance(deger, dict):
        deger = [deger]
    if not isinstance(deger, list):
        return None
    sonuc = []
    for kayit_ in deger:
        if not isinstance(kayit_, dict) or not isinstance(
                kayit_.get("k"), str):
            continue
        anahtar = kayit_["k"][:40]
        v = kayit_.get("v")
        satir = {"anahtar": anahtar,
                 "deger": v if isinstance(v, (int, float, bool)) else None}
        bilinen = dreame_ozellik.OTOMATIK_AYARLAR.get(anahtar)
        if bilinen:
            ad, etiket, degerler, kanit = bilinen
            satir.update(ad=ad, etiket=etiket, kanit=kanit)
            if degerler and v in degerler and not isinstance(v, bool):
                satir["anlam"] = degerler[v]
        sonuc.append(satir)
    return sonuc


def surum_no(surum):
    """ "4.3.9_1252" -> 1252 (T DreameVacuumDeviceInfo); yoksa None."""
    parcalar = str(surum or "").split("_")
    if len(parcalar) == 2 and parcalar[1].isdigit():
        return int(parcalar[1])
    return None


def bayraklar(surum):
    """r2394a yetenek bayraklari -> {ad: bu surumde gecerli mi | None}."""
    no = surum_no(surum)
    return {ad: (True if esik <= 1 else (no >= esik if no else None))
            for ad, esik in dreame_ozellik.YETENEKLER_R2394A.items()}


def tablo_bas(yaz):
    """Ozellik + eylem tablosu (buluta gitmez)."""
    yaz("Dreame L20 Ultra (dreame.vacuum.r2394a) — özellikler")
    yaz("  kimlik  erişim  yazma riski         ad — kanıt")
    for o in dreame_ozellik.OZELLIKLER:
        yaz("  %-7s %-7s %-19s %s — %s" % (
            "%d.%d" % (o["siid"], o["piid"]),
            {"o": "okunur", "oy": "oku/yaz"}.get(o["erisim"], "?"),
            _RISK[o["risk"]], o["etiket"], o["kanit"]))
        tablo = dreame_ozellik.DEGERLER.get(o["degerler"] or "")
        if tablo:
            yaz("            değerler: " + ", ".join(
                "%s=%s" % (k, v) for k, v in tablo.items()))
    yaz("")
    yaz("Otomatik ayarlar (4.50 içindeki anahtarlar)")
    for anahtar, (ad, etiket, degerler, kanit) in \
            dreame_ozellik.OTOMATIK_AYARLAR.items():
        yaz("  %-24s %s — %s%s" % (anahtar, etiket, kanit, "" if not degerler
                                   else " — " + ", ".join(
                                       "%s=%s" % (k, v)
                                       for k, v in degerler.items())))
    yaz("")
    yaz("Eylemler")
    for e in dreame_ozellik.EYLEMLER:
        yaz("  %-8s %-19s %s — %s" % ("%d.%d" % (e["siid"], e["aiid"]),
                                      _RISK[e["risk"]], e["etiket"],
                                      e["kanit"]))
        if e["girdi"]:
            yaz("            girdi: " + e["girdi"])
    yaz("")
    yaz("Ayrıca %d özellik yalnız \"var mı\" diye sorulur (adları "
        "ev/suruculer/dreame_ozellik.py DIGER_ADLAR)."
        % len(dreame_ozellik.diger_ozellikler()))
    return 0


def _supurge_sec(cihazlar, kimlik):
    """Kayittaki bulut supurgesi -> (kimlik, kayit) | (None, hata sozu)."""
    adaylar = {k: c for k, c in cihazlar.items()
               if c.get("surucu") == "dreame"
               and c.get("baglanti") == dreame.BULUT}
    if kimlik:
        if kimlik not in adaylar:
            return None, ("`%s` kayıtlı bir Dreamehome süpürgesi değil "
                          "(olanlar: %s)" % (kimlik, ", ".join(adaylar)
                                             or "yok"))
        return kimlik, adaylar[kimlik]
    if not adaylar:
        return None, ("cihazlar.json'da Dreamehome süpürgesi yok — önce "
                      "`%s`" % arac.komut("dreame_giris"))
    if len(adaylar) > 1:
        return None, ("birden fazla süpürge var; hangisi: --cihaz %s"
                      % " | ".join(adaylar))
    return next(iter(adaylar.items()))


def calistir(cihaz=None, cihaz_dosya=None, gizli_dosya=None, cikti=None,
             yaz=_ekrana, bekle=time.sleep):
    """Dokumu alir, `cikti`ya yazar; cikis kodu (0 = hepsi soruldu)."""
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
    liste = okunacaklar()
    dokum = {"surum": SURUM, "an": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
             "cihaz": kimlik, "model": model,
             "urun": dreame.MODELLER[model]["ad"], "yazilim": None,
             "yazilim_no": None, "tamam": False, "ozet": {},
             "ozellikler": [], "hatalar": []}
    yaz("%s (%s) özellikleri okunuyor — yalnız okuma, %d özellik..."
        % (secilen.get("ad") or kimlik, model, len(liste)))
    kod = 0
    ust_uste = 0
    for sira, parti in enumerate(partiler(liste)):
        if sira:
            bekle(ARA_SN)
        try:
            yanitlar = nesne._ozellikleri_oku(
                [(o["anahtar"], o["siid"], o["piid"]) for o in parti])
        except dreamehome.OturumDustu:
            dokum["hatalar"].append({"parti": sira, "hata": "oturum_dustu"})
            yaz("Dreame oturumu düşmüş — önce yeniden giriş: `%s`"
                % arac.komut("dreame_giris"))
            kod = 1
            break
        except dreamehome.BulutHatasi as hata:
            dokum["hatalar"].append({
                "parti": sira, "hata": type(hata).__name__,
                "ozellikler": ["%d.%d" % (o["siid"], o["piid"])
                               for o in parti]})
            kod = 1
            ust_uste += 1
            if (isinstance(hata, dreamehome.CihazCevrimdisi)
                    or ust_uste >= UST_USTE_HATA):
                yaz("Okuma yarıda kaldı: %s"
                    % dreamehome._guvenli_metin(str(hata), 200))
                break
            continue
        ust_uste = 0
        if not isinstance(yanitlar, list) or len(yanitlar) != len(parti):
            yanitlar = [None] * len(parti)
        dokum["ozellikler"].extend(
            ozellik_kaydi(o, y) for o, y in zip(parti, yanitlar))
    else:
        dokum["tamam"] = kod == 0
    kayit_ = nesne._kayit or {}
    dokum["yazilim"] = kayit_.get("surum")
    dokum["yazilim_no"] = surum_no(kayit_.get("surum"))
    dokum["bayraklar"] = (bayraklar(kayit_.get("surum"))
                          if model in dreame_ozellik.YETENEK_MODELLERI
                          else None)
    satirlar = {s["kimlik"]: s for s in dokum["ozellikler"]}
    dokum["ozet"] = {
        "istenen": len(liste), "soruldu": len(satirlar),
        "var": sum(1 for s in satirlar.values() if s["kod"] == 0),
        "yok": sum(1 for s in satirlar.values() if s["kod"] != 0)}
    dokum["kip"] = kip_cozumu(satirlar.get("4.23", {}).get("deger"))
    dokum["otomatik_ayarlar"] = otomatik_ayar_cozumu(
        satirlar.get("4.50", {}).get("deger"))
    oturum = gizli.get(nesne._oturum_adi)
    oturum = oturum if isinstance(oturum, dict) else {}
    gizlenecek = [oturum.get(a) for a in ("erisim", "yenileme",
                                          "kullanici_no")]
    gizlenecek.append(kayit_.get("cihaz_no"))
    if cikti:
        sorun_tanisi_yaz(dokum, cikti, gizlenecek)
    _ozet_bas(dokum, satirlar, cikti, yaz)
    return kod


def _ozet_bas(dokum, satirlar, cikti, yaz):
    ozet = dokum["ozet"]
    yaz("Soruldu: %d / %d — cihazda var: %d, yok: %d%s"
        % (ozet["soruldu"], ozet["istenen"], ozet["var"], ozet["yok"],
           "" if dokum["tamam"] else "  (YARIM: bkz. hatalar)"))
    if dokum["yazilim"]:
        yaz("Yazılım sürümü: %s" % dokum["yazilim"])

    def goster(kimlik, ad):
        s = satirlar.get(kimlik)
        if s and s["kod"] == 0 and "deger" in s and not isinstance(
                s["deger"], (list, dict, str)):
            yaz("  %-22s %s%s" % (ad + ":", s["deger"],
                                  " (%s)" % s["anlam"] if s.get("anlam")
                                  else ""))
    if "2.1" in satirlar and satirlar["2.1"]["kod"] == 0:
        metin, _ = dreame.durum_metni(satirlar["2.1"].get("deger"))
        yaz("  %-22s %s" % ("Durum:", metin))
    for kimlik, ad in (("3.1", "Pil (%)"), ("4.4", "Emiş"),
                       ("28.1", "Nem (1-32)"), ("4.25", "İstasyon"),
                       ("7.1", "Ses"), ("9.2", "Ana fırça (%)"),
                       ("11.1", "Filtre (%)"), ("18.1", "Paspas bezi (%)")):
        goster(kimlik, ad)
    if dokum.get("kip"):
        yaz("  %-22s %s (yıkama aralığı %s, nem %s)"
            % ("Kip:", dokum["kip"]["anlam"], dokum["kip"]["yikama_araligi"],
               dokum["kip"]["nem"]))
    for ayar in dokum.get("otomatik_ayarlar") or []:
        if ayar.get("etiket") and ayar.get("anlam"):
            yaz("  %-22s %s" % (ayar["etiket"][:21] + ":", ayar["anlam"]))
    if cikti:
        yaz("Döküm yazıldı (şifre, belirteç, cihaz numarası içermez): %s"
            % cikti)


def main(argv=None):
    ayristirici = argparse.ArgumentParser(
        description="Dreame robot süpürgenin özelliklerini bir kez okur "
                    "(yalnız okuma; hiçbir ayarı değiştirmez, süpürgeyi "
                    "hareket ettirmez) ve sırsız bir döküm dosyası yazar.")
    ayristirici.add_argument(
        "--cihaz", help="cihazlar.json'daki kimlik (tek süpürge varsa "
                        "gerekmez)")
    ayristirici.add_argument(
        "--tablo", action="store_true",
        help="cihaza gitmeden özellik ve eylem tablosunu bas")
    args = ayristirici.parse_args(argv)
    if args.tablo:
        return tablo_bas(_ekrana)
    if args.cihaz and not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", args.cihaz):
        _ekrana("--cihaz: cihazlar.json'daki kimlik olmalı")
        return 2
    durum_kok = Path(os.environ.get("XDG_STATE_HOME")
                     or Path.home() / ".local" / "state")
    return calistir(cihaz=args.cihaz,
                    cikti=durum_kok / "haaland" / DOSYA_ADI)


if __name__ == "__main__":
    sys.exit(main())
