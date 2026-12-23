"""Surucu sozlesmesi — evin `hal`'i.

Her marka dosyasi (wiz.py, yeelight.py, ...) Surucu'yu miras alir ve
@kaydet("ad") ile kendini tanitir. Ust katmanlar (sunucu, rutin, komut)
yalnizca bu arayuzu bilir; markaya ozel hicbir sey disari sizmasin.

Sozlesme:
  ac() / kapat()        temel anahtar
  durum() -> dict       en az {"acik": bool}; markaya gore ekstra alan serbest
  saglik() -> None      cihaza gercekten ulasir; ulasamazsa exception.
                        Istisna: "sessiz" suruculer (webos, cast) kapali
                        TV / soundbar'i ariza saymaz — hata yerine KAPALI
                        doner; saglik takibi o cihazi "kapali" (cevap yok,
                        ariza degil) gosterir, vurus saymaz. Cevap yokken
                        durum()'lari da {"acik": False, "ulasiliyor":
                        False} der: kapali cihaz ile yanlis adres ayirt
                        edilemez.
  (tipe ozel ekstralar: parlaklik(deger), ses_kis(), sicaklik_ayarla(deger)...)
  menu() -> dict        ops. — cihazin SABIT secenek tarifi (kahve: icecek
                        listesi; TV: uygulama + giris listesi, diskten);
                        eylem degil, GET /menu/<kimlik> okur
  isaretci(liste)       ops. — TV dokunmatik yuzeyi, POST /isaretci/<kimlik>
  logo(uygulama)        ops. — (bayt, tur) | None, GET /logo/<kimlik>/<uyg>
  Isik suruculerinin ortak eylemleri (parlaklik, renk, renk_sicakligi,
  parlaklik_kis/yukselt) ve deger bicimleri: ev/isik.py basligi.
"""

SURUCULER = {}

# Sessiz surucunun saglik()'i cihaz cevap vermeyince bunu doner (bkz. ustte)
KAPALI = "kapali"


class DegerGerekli(TypeError):
    """Deger isteyen eylem degersiz cagrildi (sunucu 400 der; ham Python
    "missing 1 required positional argument" metni yerine)."""


def kaydet(ad):
    def sarici(sinif):
        SURUCULER[ad] = sinif
        return sinif
    return sarici


class Surucu:
    def __init__(self, cihaz, gizli):
        self.cihaz = cihaz
        self.gizli = gizli

    def eylem(self, ad, deger=None):
        """Eylem adini metoda cevirir; bilinmeyen ad -> KeyError.

        Ust katman (rutin, komut, HTTP) eylemleri metinle tasir; tek
        cevirme noktasi burasi. Alt cizgiyle baslayan ve sozlesme disi
        adlar kabul edilmez. Deger isteyen eylem degersiz -> DegerGerekli.
        Eylemin ICINDEN kacan KeyError RuntimeError olur: ust katman
        KeyError'u "boyle eylem yok" (404) diye okur, ic hata oyle
        gorunmesin.
        """
        if ad.startswith("_") or ad in ("eylem", "cihaz", "gizli", "menu",
                                        "isaretci", "logo"):
            raise KeyError(ad)
        metot = getattr(self, ad, None)
        if metot is None or not callable(metot):
            raise KeyError(ad)
        if deger is None and _deger_ister(metot):
            raise DegerGerekli("'%s' bir değer ister" % ad)
        try:
            return metot(deger) if deger is not None else metot()
        except KeyError as hata:
            raise RuntimeError("%s: sürücü iç hatası (anahtar %s)"
                               % (ad, hata)) from hata

    def ac(self):
        raise NotImplementedError

    def kapat(self):
        raise NotImplementedError

    def durum(self):
        raise NotImplementedError

    def saglik(self):
        raise NotImplementedError


# Eylem olmayan sozlesme parcalari: rutin, ses ve genel yaprak gormez,
# POST /eylem cagiramaz. menu: GET /menu; isaretci: POST /isaretci (TV'nin
# dokunmatik yuzeyi); logo: GET /logo (uygulama logosu, diskten).
_LISTE_DISI = ("eylem", "saglik", "menu", "isaretci", "logo")


def _deger_ister(metot):
    """Metodun varsayilansiz bir parametresi var mi (deger zorunlu mu)?"""
    import inspect
    try:
        parametreler = inspect.signature(metot).parameters.values()
    except (TypeError, ValueError):
        return False
    return any(p.default is p.empty and p.kind in (
        p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) for p in parametreler)


def eylem_listesi(nesne):
    """Surucunun disaridan cagrilabilir eylemleri:
    [{"ad", "deger": deger ister mi, "not": docstring'in ilk satiri}].

    Claude araci neyi cagirabilecegini buradan ogrenir; liste surucunun
    kendisinden turetildigi icin elle tutulan ikinci bir tablo yok.
    """
    import inspect

    liste = []
    for ad in sorted(dir(nesne)):
        if ad.startswith("_") or ad in _LISTE_DISI:
            continue
        metot = getattr(nesne, ad, None)
        if not inspect.ismethod(metot):
            continue
        try:
            parametreler = inspect.signature(metot).parameters
        except (TypeError, ValueError):
            continue
        aciklama = (inspect.getdoc(metot) or "").split("\n")[0]
        liste.append({"ad": ad, "deger": len(parametreler) > 0,
                      "not": aciklama})
    return liste


def olustur(cihazlar, gizli):
    """{kimlik: Surucu} kurar; bilinmeyen surucu adi -> ValueError."""
    _suruculer_yukle()
    nesneler = {}
    for kimlik, cihaz in cihazlar.items():
        ad = cihaz["surucu"]
        if ad not in SURUCULER:
            raise ValueError("bilinmeyen surucu: %s (cihaz: %s)" % (ad, kimlik))
        nesneler[kimlik] = SURUCULER[ad](cihaz, gizli)
    return nesneler


def _suruculer_yukle():
    """ev/suruculer/ altindaki tum marka modullerini import eder ki
    @kaydet dekoratorleri SURUCULER'i doldursun.

    Dongusel import olmasin diye fonksiyon icinde; marka modulleri
    ev.surucu'yu import ediyor.
    """
    import importlib
    import pkgutil

    import ev.suruculer
    for bilgi in pkgutil.iter_modules(ev.suruculer.__path__):
        importlib.import_module("ev.suruculer." + bilgi.name)
