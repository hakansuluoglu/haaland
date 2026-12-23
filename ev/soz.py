"""POST /soz — bas-konus istemcileri icin /komut'un "hep 200" hali.

Metin gonderen bas-konus istemcileri (Haaland uygulamasi, curl) soyleneni
buraya yollar, donen `cevap`'i seslendirir. /komut'tan farki yalniz bicim:

  govde    JSON {"metin": "…"} ya da duz metin (asagida `metin_coz`)
  yanit    HER ZAMAN 200 ve {"eslesti": true | false, "cevap": "…"}:
           eslesirse /komut'un urettigi sesli cevap metni (cihaz komutu ya da
           rutin tetigi), eslesmezse eslesti: false + sakin bir cumle.
           Istemci 404'le ugrasmaz; `cevap` her durumda soylenebilir.

Eslestirme ve calistirma sunucudadir (sunucu._komut_calistir, istegin kendi
gorunumuyle): kapilar, erisim duzeyi, `ozel` cihaz suzmesi, "ev aginda
degilim" cevabi /komut ile AYNIDIR; burada tekrar edilmez. Bu modul saftir:
ag yok, bulut yok, LLM yok, sunucuyu ice aktarmaz — yalniz govdeyi metne,
sonucu yanita cevirir. Sohbete dusme (eslesmeyen cumleyi Claude'a sorma)
bilerek yok.

Kabul edilen govdeler (Content-Type'a gore):
  application/json                    {"metin": "…"} — baska bicim 400
  multipart/…                         415 (form yerine JSON yolla)
  application/x-www-form-urlencoded   metin=… alani varsa o
  geri kalan (text/plain, baslik yok) govdenin kendisi; "{" ile baslayip
                                      {"metin": "…"} olarak cozulurse o
                                      (JSON yollayip basligi unutan istemci)
Metin: UTF-8, bastaki / sondaki bosluk atilir, aradaki bosluk dizileri (satir
sonu dahil) tek bosluga iner; bos ya da METIN_SINIRI'ndan uzunsa 400. Buyuk /
kucuk harf ve noktalama oldugu gibi kalir (komut_ev zaten ayiklar: telefon
diktesinin "Işıkları kapat." bicimi eslesir).
"""
import json
from urllib.parse import parse_qs

METIN_SINIRI = 500      # karakter; soylenen bir cumle bunun cok altindadir
ANLASILMADI = "Bunu anlayamadım."


class Gecersiz(ValueError):
    """Govde kabul edilmedi. `kod`: istemciye donecek HTTP kodu (400 / 415);
    mesaj istemciye gosterilir ve govdeden hicbir sey yankilamaz."""

    def __init__(self, mesaj, kod=400):
        super().__init__(mesaj)
        self.kod = kod


def _tur(baslik):
    return (baslik or "").split(";")[0].strip().lower()


def _json_metni(yazi, zorunlu):
    """{"metin": "…"} -> metin. zorunlu degilse (baslik JSON demiyorsa) ve
    yazi boyle bir nesne degilse None: govde duz metin sayilir."""
    try:
        nesne = json.loads(yazi)
    except ValueError:
        if zorunlu:
            raise Gecersiz("geçersiz JSON")
        return None
    if isinstance(nesne, dict) and isinstance(nesne.get("metin"), str):
        return nesne["metin"]
    if zorunlu:
        raise Gecersiz('gövde {"metin": "…"} biçiminde olmalı')
    return None


def metin_coz(govde, tur=None):
    """Istek govdesi (bayt) + Content-Type basligi -> soylenen metin.
    Kabul edilmeyen govdede Gecersiz."""
    tur = _tur(tur)
    if tur.startswith("multipart/"):
        raise Gecersiz("gövde JSON ya da düz metin olmalı", 415)
    try:
        yazi = govde.decode("utf-8")
    except UnicodeDecodeError:
        raise Gecersiz("gövde utf-8 değil")
    if tur == "application/json":
        metin = _json_metni(yazi, zorunlu=True)
    else:
        metin = None
        if tur == "application/x-www-form-urlencoded":
            alan = parse_qs(yazi, keep_blank_values=True).get("metin")
            if alan:
                metin = alan[0]
        if metin is None and yazi.lstrip().startswith("{"):
            metin = _json_metni(yazi, zorunlu=False)
        if metin is None:
            metin = yazi
    metin = " ".join(metin.split())
    if not metin:
        raise Gecersiz("metin boş")
    if len(metin) > METIN_SINIRI:
        raise Gecersiz("metin çok uzun (en çok %d karakter)" % METIN_SINIRI)
    return metin


def anlasilmadi_satiri(metin, sinir=120):
    """Eslesmeyen cumlenin gunluk satiri (dikte ne yazdi, gorulsun).
    repr: kontrol karakteri ve satir sonu kacisli yazilir."""
    return "soz: anlasilmadi: %r" % metin[:sinir]


def yanit(cevap):
    """sunucu._komut_calistir'in sonucu (sesli cevap metni | None) -> /soz
    yanit govdesi."""
    if cevap is None:
        return {"eslesti": False, "cevap": ANLASILMADI}
    return {"eslesti": True, "cevap": cevap}
