"""Sesli turda degisen cihazlarin kisa ozeti ("%80", "22°", "Kapalı").

Telefon / Mac bas-konus turunda (POST /konus) dinleyici ev sunucusuna
DEGISEN_BASLIGI ile doner; sunucu o istegin /komut ve /eylem yanitina
`degisen` listesini ekler (bkz. sunucu._degisen_*). Baslik yoksa (ses
dugumu, panel) yanit ve cihaz trafigi bugunku gibidir: ek okuma yok.

Bu dosya saftir (yalniz bicim): girdi eylemin adi + degeri, varsa yazmadan
sonra okunan durum() ve eylemin panel cizim bilgisi (panel_bilgi); cikti
kisa bir Turkce yazi. Markaya ozel bilgi yok — etiketler ve birimler
surucunun kendi EYLEM_BILGI'sinden gelir; kahve gibi bilinmeyen cihazlar
genel yoldan gecer.

Deger nereden okunur:
  - Komut degeri KESIN belirliyorsa (kapat, parlaklik 80, sicaklik_ayarla
    22, ses 15, mod sogutma, uygulama Netflix) komuttan: cihazin durumu
    yazmadan hemen sonra eski kalabiliyor (bulut cihazlari); kesin degeri
    eski durumla ezmek yanlis gosterirdi. Bunlar icin cihaza HIC
    sorulmaz (DURUM_GEREKMEZ).
  - Degilse (ac, kis/parlat, ses +/-, renk, supur ...) yazmadan sonra
    okunan durumdan; durum yoksa / zamaninda gelmediyse komuttan.
"""

OZET_SINIRI = 24
AD_SINIRI = 40
# Bir turda en cok bu kadar kayit (ada yalniz ilkini + "+N" gosterir).
LISTE_SINIRI = 8

# Hicbir seyi degistirmeyen ya da kalici bir degeri olmayan eylemler. Panelde
# "durum" tipli eylemler (ozet, ayrinti ...) de bunlara eklenir.
DEGISTIRMEYENLER = frozenset(("durum", "ozet", "ayrinti", "saglik",
                              "bildirim", "tus"))

# Degeri komuttan kesin bilinmeyen ama ilgili durum alani belli eylemler.
_ILGILI_ALAN = {"parlaklik_kis": "parlaklik", "parlaklik_yukselt": "parlaklik",
                "renk": "parlaklik", "renk_sicakligi": "parlaklik",
                "ses_kis": "ses", "ses_yukselt": "ses", "sesi_ac": "ses"}
# "ac"tan sonra gosterilen ana deger (varsa): isikta parlaklik, klimada
# hedef sicaklik (oda sicakligi DEGIL).
_AC_ALANLARI = ("parlaklik", "hedef_sicaklik")
# Durumdan da komuttan da deger cikmazsa: eylemin sonucu.
_SONUC_SOZU = {"ac": "Açık", "kapat": "Kapalı", "sessiz": "Sessiz",
               "sesi_ac": "Ses açık", "supur": "Süpürüyor",
               "sarja_gonder": "Şarja dönüyor", "duraklat": "Duraklatıldı",
               "durdur": "Durdu", "oynat": "Oynatılıyor"}


def kisalt(metin, sinir=OZET_SINIRI):
    metin = " ".join(str(metin).split())
    return metin if len(metin) <= sinir else metin[:sinir - 1].rstrip() + "…"


def bas_buyuk(metin):
    """Ilk harf buyuk, Turkce: "istasyona dönüyor" -> "İstasyona dönüyor"."""
    if not metin:
        return metin
    ilk = {"i": "İ", "ı": "I"}.get(metin[0], metin[0].upper())
    return ilk + metin[1:]


def degistirir_mi(eylem, bilgi=None):
    """Eylem cihazda bir sey degistirir mi (okuma / tek seferlik degil)?"""
    return (eylem not in DEGISTIRMEYENLER
            and (bilgi or {}).get("tip") != "durum")


def _sayi_mi(deger):
    return isinstance(deger, (int, float)) and not isinstance(deger, bool)


def _sayi(deger):
    """22 -> "22", 22.5 -> "22,5"; sayi degilse None."""
    if isinstance(deger, str):
        try:
            deger = float(deger.strip().replace(",", "."))
        except ValueError:
            return None
    if not _sayi_mi(deger) or deger != deger:     # NaN
        return None
    yuvarlak = round(float(deger), 1)
    if yuvarlak == int(yuvarlak):
        return str(int(yuvarlak))
    return ("%.1f" % yuvarlak).replace(".", ",")


def _birimli(sayi, birim):
    if birim == "%":
        return "%" + sayi
    if birim and birim.startswith("°"):
        return sayi + "°"
    if birim:
        return "%s %s" % (sayi, birim)
    return None


def _aralik_yazisi(eylem, deger, bilgi):
    """Surgu (aralik) eyleminin degeri: "%80", "22°", "Ses 15", "Kademe 2"."""
    sayi = _sayi(deger)
    if sayi is None:
        return None
    birimli = _birimli(sayi, bilgi.get("birim"))
    if birimli:
        return birimli
    if eylem == "ses":
        return "Ses " + sayi
    if eylem.endswith("_hizi") or eylem.endswith("_hiz"):
        return "Kademe " + sayi
    return "%s %s" % (bilgi.get("etiket") or eylem, sayi)


def _oneri_etiketi(deger, bilgi):
    for oneri in bilgi.get("oneriler") or []:
        if isinstance(oneri, dict) and _ayni(oneri.get("deger"), deger):
            return oneri.get("etiket")
    return None


def _ayni(a, b):
    if a == b:
        return True
    return (isinstance(a, str) and isinstance(b, str)
            and a.strip().lower() == b.strip().lower())


def komuttan(eylem, deger, bilgi):
    """Komut degeri kesin belirliyorsa ozet, degilse None."""
    bilgi = bilgi or {}
    if eylem == "kapat":
        return "Kapalı"
    if eylem == "sessiz":
        return "Sessiz"
    if deger is None or eylem in _ILGILI_ALAN:
        return None
    tip = bilgi.get("tip")
    if tip == "aralik":
        return _aralik_yazisi(eylem, deger, bilgi)
    if tip in ("secenek", "metin"):
        etiket = _oneri_etiketi(deger, bilgi)
        if etiket:
            return str(etiket)
        if isinstance(deger, str) and deger.strip():
            return deger.strip().replace("_", " ").capitalize() \
                if deger.islower() else deger.strip()
        sayi = _sayi(deger)
        if sayi is not None and eylem.endswith(("_hizi", "_hiz")):
            return "Kademe " + sayi
    return None


def durum_gerekir_mi(eylem, deger, bilgi):
    """Ozet icin yazmadan sonra cihazin durumu okunmali mi?"""
    return komuttan(eylem, deger, bilgi) is None


def _durumdan(eylem, durum, bilgiler):
    if not isinstance(durum, dict):
        return None
    metin = durum.get("durum")
    metin = bas_buyuk(metin.strip()) if isinstance(metin, str) else ""
    if durum.get("acik") is False:
        # "ac" dedik ve basarili dendi: durum henuz eski (bulut gecikmesi).
        # Kendi durum yazisi olan cihaz (supurge "istasyona dönüyor") onu.
        if eylem == "ac":
            return None
        return metin or "Kapalı"
    alanlar = []
    if eylem in _ILGILI_ALAN:
        alanlar.append(_ILGILI_ALAN[eylem])
    if eylem == "ac":
        alanlar.extend(_AC_ALANLARI)
    for alan in alanlar:
        if not _sayi_mi(durum.get(alan)):
            continue
        # alani gosteren eylemin bilgisi (birim): durum_alani ya da ayni ad
        bilgi = next((b for ad, b in (bilgiler or {}).items()
                      if (b.get("durum_alani") or ad) == alan
                      and b.get("tip") == "aralik"), None)
        if bilgi is None:
            bilgi = {"tip": "aralik",
                     "birim": {"parlaklik": "%",
                               "hedef_sicaklik": "°C"}.get(alan)}
        yazi = _aralik_yazisi(alan, durum[alan], bilgi)
        if yazi:
            return yazi
    if metin and eylem != "ac":
        # surucunun kendi Turkce durumu ("süpürüp paspas yapıyor")
        return metin
    if durum.get("acik") is True and eylem == "ac":
        return "Açık"
    return None


def ozet(eylem, deger=None, durum=None, bilgiler=None):
    """Eylemden sonra cihazin kisa degeri. bilgiler: cihazin
    panel_bilgi.eylem_bilgisi()'si ({eylem: cizim bilgisi}); durum: yazmadan
    sonra okunan durum() (yoksa None). HER zaman bos olmayan bir yazi."""
    bilgiler = bilgiler or {}
    bilgi = bilgiler.get(eylem) or {}
    yazi = komuttan(eylem, deger, bilgi)
    if yazi is None:
        yazi = _durumdan(eylem, durum, bilgiler)
    if yazi is None:
        yazi = _SONUC_SOZU.get(eylem) or bilgi.get("etiket") or \
            eylem.replace("_", " ").capitalize()
    return kisalt(yazi)


def rutin_ozeti(cihaz_sayisi):
    return "%d cihaz" % cihaz_sayisi


def birlestir(liste, yeni):
    """Ayni cihaz (ya da rutin) iki kez degistiyse son deger, ILK yerinde
    kalir; liste LISTE_SINIRI'ni gecmez. `liste` yerinde degisir."""
    for kayit in yeni or []:
        if not isinstance(kayit, dict):
            continue
        anahtar = (kayit.get("tur") == "rutin", kayit.get("kimlik"))
        for i, eski in enumerate(liste):
            if (eski.get("tur") == "rutin", eski.get("kimlik")) == anahtar:
                liste[i] = kayit
                break
        else:
            if len(liste) < LISTE_SINIRI:
                liste.append(kayit)
    return liste
