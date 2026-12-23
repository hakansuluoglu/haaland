"""Rutin motoru: isimli eylem listeleri (rutinler.json).

Hata bir eylemi dusurur ama rutini durdurmaz — "iyi geceler" dedin,
TV ulasilamaz olsa da isiklar sonmeli. Sonunda tek cumlelik ozet uretilir
ve sesli okunur.

Panelden duzenleme (sunucu.py POST /rutinler...): dogrula() istemciden gelen
rutini cihazlarin eylem bilgisine gore denetler, kaydet() dosyayi atomik
yazar ve onceki surumu rutinler.json.yedek'te birakir. Dosyadaki bicim
degismez: {kimlik: {"baslik", "tetik": [...], "eylemler": [{"cihaz",
"eylem", "deger"?}]}}.

Istege bagli iki ek (olmayan rutin eskisi gibi davranir):

  "zaman"  rutini saate baglar; ev/zamanlayici.py kosturur.
           {"tur": "gun_batimi" | "gun_dogumu" | "saat",
            "kayma_dk": -180..180   yalniz gunes olaylarinda (eksi = once),
            "saat": "HH:MM"         yalniz tur "saat" iken (zorunlu),
            "gunler": ["pzt", ...]  yoksa her gun,
            "gec_kalma_dk": 0..720  kacirilan an ne kadar gec telafi edilir
                                    (yoksa 240; 0 = yalniz zamaninda)}
  "kosul"  {cihaz kimligi: "aciksa" | "kapaliysa"} — o cihazin BU rutindeki
           adimlari yalniz cihaz o haldeyse kosar. Rutin basinda kosullu
           her cihazin durum()'u BIR kez okunur (adimlardan once: ilk adim
           lambayi yakti diye ikincisi atlanmasin). Kosul tutmuyorsa cihaza
           hic komut gitmez — parlaklik adimi kapali lambayi yakmaz. Hali
           OKUNAMAYAN cihaza da komut gitmez; o adim "olmadi" sayilir ve
           nedeni sonucta yazar (bilmeden lamba yakmak/ayarini bozmak yerine
           gorunur bir hata).
           Neden adim basina degil de cihaz basina: karar cihazin rutin
           ONCESI haline bakar, yani zaten cihaz basinadir; ayrica ust
           duzey alan, onu tanimayan bir istemci rutini yeniden kaydedince
           kaybolmaz (adim listesi her kayitta bastan yazilir).

Aktif mod ("film modu"; isleyisi ev/mod.py, hepsi istege bagli):

  "mod_baslat": "film"    rutin kosunca aktif mod bu olur ([a-z0-9_]).
  "mod_en_cok_saat": 6    mod en cok bu kadar surer (0 < x <= 48; yoksa 6),
                          sonra kendiliginden biter.
  "mod_bitis"             {"eylemler": [...], "kosul": {...}} — mod HANGI
                          yolla biterse bitsin (mod_bitir'li rutin, sure
                          dolmasi, baska modun baslamasi) kosan adimlar.
                          Govdede (API) "eylemler" yerine "adimlar".
  "surekli"               mod surerken isleyen kurallar:
                          [{"cihaz", "tur": "sinirli_otomatik",
                            "ust_kademe": 1..3 (yoksa 1),
                            "kirli": PM2.5 esigi (yoksa 35),
                            "temiz": PM2.5 esigi (yoksa 15)}]
  "mod_bitir": true       rutin kosunca aktif mod (hangisiyse) biter.
  "modda_da_kos": true    zamanli rutin, bir mod aktifken de atesler
                          (yoksa mod bitene dek bekler).

Son dordu yalniz "mod_baslat" ile / zamanli rutinde anlamlidir; tek basina
zararsizdir. Dosyadaki bozuk ek GUVENLI tarafa duser: bozuk ad -> mod hic
baslamaz; bozuk sure -> 6 saat; bozuk "surekli" -> dongu yok; bozuk
"mod_bitis" -> bitis adimi yok (mod_al nedenleri doner).
"""
import json
import math
import os
import re
import shutil
import unicodedata
from pathlib import Path

from ev import kimlik as kimlik_

KOK = Path(__file__).resolve().parent
RUTIN_DOSYA = KOK / "rutinler.json"

# Panelden yazilan rutinin sinirlari (dosya sifresiz ev agindan yaziliyor).
RUTIN_SAYISI = 30
ADIM_SAYISI = 20
TETIK_SAYISI = 8
BASLIK_SINIRI = 40      # karakter
TETIK_SINIRI = 60
DEGER_SINIRI = 100      # metin degeri (uygulama adi, mod ...)
KIMLIK_SINIRI = 32
SAYI_SINIRI = 1e6       # araligi bilinmeyen sayisal deger

# Zamanli rutin (bkz. baslik). GUNLER sirasi date.weekday() ile ayni.
ZAMAN_TURLERI = ("gun_batimi", "gun_dogumu", "saat")
GUNES_TURLERI = ("gun_batimi", "gun_dogumu")
GUNLER = ("pzt", "sal", "car", "per", "cum", "cmt", "paz")
KAYMA_SINIRI = 180              # dakika, iki yone
GEC_KALMA_SINIRI = 720          # dakika; 12 saatten gec telafi olmaz
GEC_KALMA_VARSAYILAN = 240

# Kosullu adim (bkz. baslik) ve atlanan adimin sonuctaki notu.
KOSULLAR = ("aciksa", "kapaliysa")
ATLANDI_ACIK = "atlandı: zaten açık"
ATLANDI_KAPALI = "atlandı: kapalı"
OKUNAMADI = "durumu okunamadı, adım atlandı"    # + ": <neden>"

# Aktif mod (bkz. baslik).
MOD_ANAHTARLARI = ("mod_baslat", "mod_en_cok_saat", "mod_bitis", "surekli",
                   "mod_bitir", "modda_da_kos")
MOD_EN_COK_SAAT = 6             # mod_en_cok_saat verilmezse
MOD_SAAT_SINIRI = 48
SUREKLI_TURLERI = ("sinirli_otomatik",)
SUREKLI_SAYISI = 4
SUREKLI_VARSAYILAN = {"ust_kademe": 1, "kirli": 35, "temiz": 15}
KADEME_SINIRI = 3               # elle modda fan kademesi 1..3
PM_SINIRI = 1000                # µg/m³

_TR_KUCUK = str.maketrans("İI", "iı")
_MOD_ADI = re.compile(r"[a-z0-9_]{1,%d}" % KIMLIK_SINIRI)
_RENK = re.compile(r"^#[0-9a-fA-F]{6}$")
_SAAT = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")


def yukle(dosya=RUTIN_DOSYA):
    dosya = Path(dosya)
    if not dosya.exists():
        return {}
    return json.loads(dosya.read_text(encoding="utf-8"))


def tetik_listesi(rutinler):
    return [(ad, r.get("tetik", [])) for ad, r in rutinler.items()]


def _kosullar(rutin):
    """Rutinin kosullari -> (sozluk, saglam mi). Dosya elle de duzenlenir:
    sozluk olmayan `kosul` kosulsuz SAYILMAZ (hicbir adim kosmaz)."""
    kosullar = rutin.get("kosul")
    if kosullar is None:
        return {}, True
    return (kosullar, True) if isinstance(kosullar, dict) else ({}, False)


def _haller(rutin, suruculer):
    """Kosullu cihazlarin rutin ONCESI hali: {kimlik: True | False | neden
    okunamadigi (metin)}. Kosulsuz cihaz hic okunmaz."""
    kosullar, _ = _kosullar(rutin)
    haller = {}
    for e in rutin.get("eylemler", []):
        kimlik = e["cihaz"]
        kosul = kosullar.get(kimlik)
        if (kimlik in haller or kimlik not in suruculer
                or not isinstance(kosul, str) or kosul not in KOSULLAR):
            continue
        try:
            durum = suruculer[kimlik].eylem("durum")
            acik = durum.get("acik") if isinstance(durum, dict) else None
            haller[kimlik] = (acik if isinstance(acik, bool)
                              else "açık mı kapalı mı bildirmedi")
        except Exception as hata:
            haller[kimlik] = str(hata) or type(hata).__name__
    return haller


def calistir(rutin, suruculer):
    """Adimlari sirayla kosturur -> adim basina (kimlik, iyi, not).

    not: hata metni (iyi False) | None | kosul geregi atlanan adimda
    ATLANDI_ACIK / ATLANDI_KAPALI (iyi True: yapilacak is yoktu)."""
    kosullar, saglam = _kosullar(rutin)
    haller = _haller(rutin, suruculer)
    sonuclar = []
    for e in rutin.get("eylemler", []):
        kimlik = e["cihaz"]
        if kimlik not in suruculer:
            # Yapilandirma hatasi — ag sorunu degil, ayri raporlanir.
            sonuclar.append((kimlik, False, "cihaz tanimli degil: %s" % kimlik))
            continue
        kosul = kosullar.get(kimlik) if saglam else "?"
        if kosul is not None:
            if not isinstance(kosul, str) or kosul not in KOSULLAR:
                sonuclar.append((kimlik, False,
                                 "bilinmeyen koşul, adım atlandı"))
                continue
            hal = haller[kimlik]
            if not isinstance(hal, bool):
                sonuclar.append((kimlik, False, "%s: %s" % (OKUNAMADI, hal)))
                continue
            if hal != (kosul == "aciksa"):
                sonuclar.append((kimlik, True,
                                 ATLANDI_ACIK if hal else ATLANDI_KAPALI))
                continue
        try:
            suruculer[kimlik].eylem(e["eylem"], e.get("deger"))
            sonuclar.append((kimlik, True, None))
        except Exception as hata:
            sonuclar.append((kimlik, False, str(hata)))
    return sonuclar


def hal_okunamadi(not_):
    """Adim, cihazin hali okunamadigi icin mi kosmadi (kosul hic
    degerlendirilemedi)? Zamanlayici yeniden denerken buna bakar."""
    return isinstance(not_, str) and not_.startswith(OKUNAMADI)


def ozet(ad, sonuclar, cihazlar, baslik=None):
    """Sesli okunan tek cumle. Baslik varsa o soylenir (kimlik ASCII'dir:
    "calisma_modu" diye okunmasin), yoksa kimlik."""
    baslik = (baslik.translate(_TR_KUCUK).lower() if baslik
              else ad.replace("_", " "))
    kotu = [kimlik for kimlik, iyi, _ in sonuclar if not iyi]
    if not kotu:
        return "%s — tamam" % baslik
    adlar = " ve ".join(
        cihazlar.get(k, {}).get("ad", k) for k in kotu)
    return "%s — ama %s'a ulaşamadım" % (baslik, adlar)


# --- panelden duzenleme ---

class Gecersiz(ValueError):
    """Rutin kabul edilmedi; mesaj kullaniciya gosterilir."""


def _metin(deger, sinir, ne, en_az=1):
    """Tek satirlik duz metin: boslugu sadelesmis, denetim/bicim karakteri
    (satir sonu, sifir genislik, yon degistirici ...) icermeyen."""
    if not isinstance(deger, str):
        raise Gecersiz("%s metin olmalı" % ne)
    if any(unicodedata.category(h)[0] == "C" and h not in " \t"
           for h in deger):
        raise Gecersiz("%s yazılamayan karakter içeriyor" % ne)
    deger = " ".join(deger.split())
    if not en_az <= len(deger) <= sinir:
        raise Gecersiz("%s %d–%d karakter olmalı" % (ne, en_az, sinir))
    return deger


def _sayi(deger):
    return (isinstance(deger, (int, float)) and not isinstance(deger, bool)
            and math.isfinite(deger))


def _deger(deger, bilgi):
    """Adimin degerini eylemin cizim bilgisine (panel_bilgi) gore denetler;
    kaydedilecek degeri dondurur (deger almayan eylemde None)."""
    etiket = bilgi.get("etiket") or "değer"
    if not bilgi.get("deger_ister"):
        if deger is not None:
            raise Gecersiz("%s değer almaz" % etiket)
        return None
    if deger is None:
        raise Gecersiz("%s için değer gerekli" % etiket)
    tip = bilgi.get("tip")
    if tip == "aralik":
        en_az, en_cok = bilgi.get("en_az"), bilgi.get("en_cok")
        if not _sayi(deger):
            raise Gecersiz("%s sayı olmalı" % etiket)
        alt = en_az if _sayi(en_az) else -SAYI_SINIRI
        ust = en_cok if _sayi(en_cok) else SAYI_SINIRI
        if not alt <= deger <= ust:
            raise Gecersiz("%s %s–%s arasında olmalı" % (etiket, alt, ust))
        return deger
    if tip == "renk":
        if not isinstance(deger, str) or not _RENK.match(deger):
            raise Gecersiz("%s #rrggbb biçiminde olmalı" % etiket)
        return deger
    if tip == "secenek":
        secenekler = [o.get("deger") for o in bilgi.get("oneriler") or []]
        if isinstance(deger, bool) or deger not in secenekler:
            raise Gecersiz("%s listedeki seçeneklerden biri olmalı" % etiket)
        return deger
    if _sayi(deger):
        if abs(deger) > SAYI_SINIRI:
            raise Gecersiz("%s çok büyük" % etiket)
        return deger
    return _metin(deger, DEGER_SINIRI, etiket)


def _tam(deger, en_az, en_cok, ne):
    if (not isinstance(deger, int) or isinstance(deger, bool)
            or not en_az <= deger <= en_cok):
        raise Gecersiz("%s %d–%d arasında tam sayı olmalı"
                       % (ne, en_az, en_cok))
    return deger


def zaman_dogrula(deger):
    """Rutinin "zaman" alanini denetler -> sade sozluk (yalniz verilen
    alanlar; gunler hafta sirasinda). Bicim: dosya basligi."""
    if not isinstance(deger, dict):
        raise Gecersiz("zaman bir JSON nesnesi olmalı")
    fazla = set(deger) - {"tur", "kayma_dk", "saat", "gunler",
                          "gec_kalma_dk"}
    if fazla:
        raise Gecersiz("zaman: bilinmeyen alan: %s" % ", ".join(
            sorted(str(a)[:20] for a in fazla)))
    tur = deger.get("tur")
    if not isinstance(tur, str) or tur not in ZAMAN_TURLERI:
        raise Gecersiz("zaman türü %s olmalı" % " / ".join(ZAMAN_TURLERI))
    sade = {"tur": tur}
    if tur in GUNES_TURLERI:
        if "saat" in deger:
            raise Gecersiz("saat yalnız zaman türü “saat” iken verilir")
        if "kayma_dk" in deger:
            sade["kayma_dk"] = _tam(deger["kayma_dk"], -KAYMA_SINIRI,
                                    KAYMA_SINIRI, "Kayma (dakika)")
    else:
        if "kayma_dk" in deger:
            raise Gecersiz("kayma yalnız gün doğumu / gün batımında verilir")
        saat = deger.get("saat")
        if not isinstance(saat, str) or not _SAAT.fullmatch(saat):
            raise Gecersiz("saat HH:MM biçiminde olmalı (örn. 07:30)")
        sade["saat"] = saat
    if "gunler" in deger:
        gunler = deger["gunler"]
        if (not isinstance(gunler, list) or not gunler
                or not all(isinstance(g, str) and g in GUNLER
                           for g in gunler)
                or len(set(gunler)) != len(gunler)):
            raise Gecersiz("günler şunlardan en az biri olmalı, tekrarsız: "
                           + ", ".join(GUNLER))
        sade["gunler"] = [g for g in GUNLER if g in gunler]
    if "gec_kalma_dk" in deger:
        sade["gec_kalma_dk"] = _tam(deger["gec_kalma_dk"], 0,
                                    GEC_KALMA_SINIRI, "Geç kalma (dakika)")
    return sade


def zaman_al(rutin):
    """Kayitli rutinin zamani -> (sade zaman | None, neden | None).
    Dosya elle de duzenlenir: bozuk `zaman` rutini zamansiz yapar, neden
    ayrica doner (zamanlayici bir kez yazar)."""
    ham = rutin.get("zaman") if isinstance(rutin, dict) else None
    if ham is None:
        return None, None
    try:
        return zaman_dogrula(ham), None
    except Gecersiz as hata:
        return None, str(hata)


def gec_kalma_dk(zaman):
    return zaman.get("gec_kalma_dk", GEC_KALMA_VARSAYILAN)


def _kosul(deger, adim_cihazlari):
    """Govdedeki "kosul" -> {cihaz: kosul} | None (bos = kosulsuz)."""
    if not isinstance(deger, dict):
        raise Gecersiz("koşul bir JSON nesnesi olmalı: {cihaz: %s}"
                       % " | ".join(KOSULLAR))
    sade = {}
    for cihaz, kosul in deger.items():
        if not isinstance(cihaz, str) or cihaz not in adim_cihazlari:
            raise Gecersiz("koşul: bu rutinde adımı olmayan cihaz")
        if not isinstance(kosul, str) or kosul not in KOSULLAR:
            raise Gecersiz("koşul %s olmalı" % " / ".join(KOSULLAR))
        sade[cihaz] = kosul
    return sade or None


# --- aktif mod ekleri ---

def mod_adi_mi(deger):
    return isinstance(deger, str) and bool(_MOD_ADI.fullmatch(deger))


def _mod_adi(deger):
    if not mod_adi_mi(deger):
        raise Gecersiz("mod adı küçük harf, rakam ve alt çizgiden oluşmalı "
                       "(en çok %d karakter)" % KIMLIK_SINIRI)
    return deger


def _mod_saat(deger):
    if not _sayi(deger) or not 0 < deger <= MOD_SAAT_SINIRI:
        raise Gecersiz("mod süresi 0’dan büyük, en çok %d saat olmalı"
                       % MOD_SAAT_SINIRI)
    return deger


def _evet(deger, ne):
    """true -> True; false -> None ("kaldir"); baskasi ret."""
    if not isinstance(deger, bool):
        raise Gecersiz("%s true ya da false olmalı" % ne)
    return True if deger else None


def surekli_dogrula(deger, eylem_bilgileri=None):
    """ "surekli" kurallari -> sade liste (yalniz verilen alanlar, sabit
    sirada). eylem_bilgileri verilirse cihaz bilinmeli ve `mod` + `fan_hizi`
    eylemleri olmali (dosyadan okurken verilmez: surucu o an yok olabilir)."""
    if not isinstance(deger, list) or not 1 <= len(deger) <= SUREKLI_SAYISI:
        raise Gecersiz("sürekli: 1–%d kural olmalı" % SUREKLI_SAYISI)
    sade, gorulen = [], set()
    for kural in deger:
        if not isinstance(kural, dict):
            raise Gecersiz("sürekli: kural bir JSON nesnesi olmalı")
        fazla = set(kural) - {"cihaz", "tur", "ust_kademe", "kirli", "temiz"}
        if fazla:
            raise Gecersiz("sürekli: bilinmeyen alan: %s" % ", ".join(
                sorted(str(a)[:20] for a in fazla)))
        cihaz, tur = kural.get("cihaz"), kural.get("tur")
        if (not isinstance(cihaz, str)
                or not 1 <= len(cihaz) <= KIMLIK_SINIRI * 2):
            raise Gecersiz("sürekli: cihaz gerekli")
        if eylem_bilgileri is not None and not {"mod", "fan_hizi"} <= set(
                eylem_bilgileri.get(cihaz) or ()):
            raise Gecersiz("sürekli: bu cihazda mod + fan hızı yok")
        if cihaz in gorulen:
            raise Gecersiz("sürekli: aynı cihaz iki kuralda")
        gorulen.add(cihaz)
        if not isinstance(tur, str) or tur not in SUREKLI_TURLERI:
            raise Gecersiz("sürekli: tür %s olmalı"
                           % " / ".join(SUREKLI_TURLERI))
        temiz = {"cihaz": cihaz, "tur": tur}
        if "ust_kademe" in kural:
            temiz["ust_kademe"] = _tam(kural["ust_kademe"], 1, KADEME_SINIRI,
                                       "Üst kademe")
        for alan in ("kirli", "temiz"):
            if alan in kural:
                if (not _sayi(kural[alan])
                        or not 0 <= kural[alan] <= PM_SINIRI):
                    raise Gecersiz("sürekli: %s 0–%d arasında sayı olmalı"
                                   % (alan, PM_SINIRI))
                temiz[alan] = kural[alan]
        tam = surekli_tam(temiz)
        if not tam["temiz"] < tam["kirli"]:
            raise Gecersiz("sürekli: temiz eşiği kirli eşiğinden küçük "
                           "olmalı")
        sade.append(temiz)
    return sade


def surekli_tam(kural):
    """Sade kural + varsayilanlar (ust_kademe, kirli, temiz)."""
    return dict(SUREKLI_VARSAYILAN, **kural)


def _mod_bitis_govde(deger, eylem_bilgileri):
    """Govdedeki "mod_bitis" ({"adimlar", "kosul"?}) -> dosya bicimi."""
    if not isinstance(deger, dict) or set(deger) - {"adimlar", "kosul"}:
        raise Gecersiz("mod bitişi {adimlar, kosul} biçiminde olmalı")
    adimlar = deger.get("adimlar")
    if not isinstance(adimlar, list) or not 1 <= len(adimlar) <= ADIM_SAYISI:
        raise Gecersiz("mod bitişi: 1–%d adım olmalı" % ADIM_SAYISI)
    eylemler = []
    for sira, adim in enumerate(adimlar, 1):
        try:
            eylemler.append(_adim(adim, eylem_bilgileri))
        except Gecersiz as hata:
            raise Gecersiz("mod bitişi %d. adım: %s" % (sira, hata)) from None
    sade = {"eylemler": eylemler}
    if deger.get("kosul") is not None:
        kosul = _kosul(deger["kosul"], {e["cihaz"] for e in eylemler})
        if kosul:
            sade["kosul"] = kosul
    return sade


def _mod_bitis_dosya(deger):
    """Dosyadaki "mod_bitis"in BICIMI (cihaz/eylem var mi bilinmez; o,
    kosarken adim hatasi olur). Kosulu bozuksa hepsi reddedilir: kosulsuz
    kosmasin."""
    if not isinstance(deger, dict) or set(deger) - {"eylemler", "kosul"}:
        raise Gecersiz("mod_bitis {eylemler, kosul} biçiminde olmalı")
    eylemler = deger.get("eylemler")
    if (not isinstance(eylemler, list)
            or not 1 <= len(eylemler) <= ADIM_SAYISI
            or not all(isinstance(e, dict) and isinstance(e.get("cihaz"), str)
                       and isinstance(e.get("eylem"), str)
                       and not set(e) - {"cihaz", "eylem", "deger"}
                       for e in eylemler)):
        raise Gecersiz("mod_bitis: eylemler [{cihaz, eylem, deger?}] olmalı")
    sade = {"eylemler": [dict(e) for e in eylemler]}
    if deger.get("kosul") is not None:
        kosul = _kosul(deger["kosul"], {e["cihaz"] for e in eylemler})
        if kosul:
            sade["kosul"] = kosul
    return sade


def _mod_coz(rutin):
    """Dosyadaki rutinin mod ekleri -> (sade ekler | None, nedenler).
    None: rutin mod baslatmiyor (ek yok ya da adi bozuk). Bozuk alt ek
    sozlukte yer almaz, nedeni listeye girer."""
    ham = rutin.get("mod_baslat") if isinstance(rutin, dict) else None
    if ham is None:
        return None, []
    try:
        sade = {"mod_baslat": _mod_adi(ham)}
    except Gecersiz as hata:
        return None, [str(hata)]
    nedenler = []
    for alan, denetle in (("mod_en_cok_saat", _mod_saat),
                          ("mod_bitis", _mod_bitis_dosya),
                          ("surekli", surekli_dogrula)):
        if rutin.get(alan) is None:
            continue
        try:
            sade[alan] = denetle(rutin[alan])
        except Gecersiz as hata:
            nedenler.append("%s yok sayıldı: %s" % (alan, hata))
    return sade, nedenler


def mod_al(rutin):
    """Kayitli rutinin baslattigi mod -> (ayar | None, nedenler).
    ayar: {"ad", "en_cok_saat", "bitis": {"eylemler", "kosul"?} | None,
    "surekli": [tam kural]} — varsayilanlar dolu. Bozuk ekler guvenli
    tarafa duser (bkz. baslik); nedenler bir kez yazilsin diye doner."""
    sade, nedenler = _mod_coz(rutin)
    if sade is None:
        return None, nedenler
    return {"ad": sade["mod_baslat"],
            "en_cok_saat": sade.get("mod_en_cok_saat", MOD_EN_COK_SAAT),
            "bitis": sade.get("mod_bitis"),
            "surekli": [surekli_tam(k) for k in sade.get("surekli", [])]
            }, nedenler


def mod_bitir_al(rutin):
    """Rutin kosunca aktif modu bitirir mi? (Mod baslatan rutin bitirmez:
    baslatmak zaten oncekini bitirir.)"""
    return (isinstance(rutin, dict) and rutin.get("mod_bitir") is True
            and rutin.get("mod_baslat") is None)


def modda_da_kos(rutin):
    return isinstance(rutin, dict) and rutin.get("modda_da_kos") is True


def modsuz(rutin):
    """Rutinin mod anahtarlari atilmis kopyasi (yeniden deneme / bitis
    adimlari modu yeniden baslatmasin, bitirmesin)."""
    return {alan: deger for alan, deger in rutin.items()
            if alan not in MOD_ANAHTARLARI}


def mod_ekleri(rutin):
    """GET /rutinler'e eklenen mod alanlari (govdede geri yollanabilir
    bicimde); bozuk ek gosterilmez."""
    ek = {}
    sade, _ = _mod_coz(rutin)
    if sade is not None:
        ek.update(sade)
        if "mod_bitis" in ek:
            bitis = {"adimlar": ek["mod_bitis"]["eylemler"]}
            if ek["mod_bitis"].get("kosul"):
                bitis["kosul"] = ek["mod_bitis"]["kosul"]
            ek["mod_bitis"] = bitis
    elif mod_bitir_al(rutin):
        ek["mod_bitir"] = True
    if modda_da_kos(rutin):
        ek["modda_da_kos"] = True
    return ek


def dogrula(govde, eylem_bilgileri):
    """Istemciden gelen rutini denetler -> {"baslik", "tetik", "eylemler"}
    (+ govdede varsa "zaman", "kosul" ve mod ekleri: sade deger ya da
    None = "kaldir").

    govde            {"baslik": str, "tetik": [str], "adimlar": [{"cihaz",
                     "eylem", "deger"?}], "zaman"?: {...} | null,
                     "kosul"?: {cihaz: kosul} | null} — GET /rutinler'deki
                     bicim; oradaki hesaplanmis "sonraki" yok sayilir
    eylem_bilgileri  {cihaz kimligi: {eylem adi: cizim bilgisi +
                     "deger_ister"}} — yalniz bunlardaki cihaz/eylem gecer
    Tetik sozlerinin SESLE cakisma denetimi burada degil (cihaz kaydini ve
    komut_ev'i bilen sunucuda); burada yalniz bicim ve boy.
    """
    if not isinstance(govde, dict):
        raise Gecersiz("gövde bir JSON nesnesi olmalı")
    fazla = set(govde) - {"baslik", "tetik", "adimlar", "zaman", "kosul",
                          "sonraki"} - set(MOD_ANAHTARLARI)
    if fazla:
        raise Gecersiz("bilinmeyen alan: %s" % ", ".join(
            sorted(str(a)[:20] for a in fazla)))
    baslik = _metin(govde.get("baslik"), BASLIK_SINIRI, "Ad")
    tetikler = govde.get("tetik", [])
    if not isinstance(tetikler, list) or len(tetikler) > TETIK_SAYISI:
        raise Gecersiz("en çok %d tetik sözü olabilir" % TETIK_SAYISI)
    tetikler = [_metin(t, TETIK_SINIRI, "Tetik sözü", en_az=2)
                for t in tetikler]
    adimlar = govde.get("adimlar")
    if not isinstance(adimlar, list) or not 1 <= len(adimlar) <= ADIM_SAYISI:
        raise Gecersiz("1–%d adım olmalı" % ADIM_SAYISI)
    eylemler = []
    for sira, adim in enumerate(adimlar, 1):
        try:
            eylemler.append(_adim(adim, eylem_bilgileri))
        except Gecersiz as hata:
            raise Gecersiz("%d. adım: %s" % (sira, hata)) from None
    kayit = {"baslik": baslik, "tetik": tetikler, "eylemler": eylemler}
    if "zaman" in govde:
        kayit["zaman"] = (None if govde["zaman"] is None
                          else zaman_dogrula(govde["zaman"]))
    if "kosul" in govde:
        kayit["kosul"] = (None if govde["kosul"] is None else _kosul(
            govde["kosul"], {e["cihaz"] for e in eylemler}))
    for alan, denetle in (
            ("mod_baslat", _mod_adi), ("mod_en_cok_saat", _mod_saat),
            ("mod_bitis", lambda d: _mod_bitis_govde(d, eylem_bilgileri)),
            ("surekli", lambda d: surekli_dogrula(d, eylem_bilgileri)),
            ("mod_bitir", lambda d: _evet(d, "mod_bitir")),
            ("modda_da_kos", lambda d: _evet(d, "modda_da_kos"))):
        if alan in govde:
            kayit[alan] = None if govde[alan] is None else denetle(
                govde[alan])
    if kayit.get("mod_baslat") and kayit.get("mod_bitir"):
        raise Gecersiz("bir rutin modu hem başlatıp hem bitiremez")
    return kayit


def _adim(adim, eylem_bilgileri):
    if not isinstance(adim, dict):
        raise Gecersiz("cihaz ve eylem gerekli")
    if set(adim) - {"cihaz", "eylem", "deger", "ad"}:   # "ad": GET'teki ad
        raise Gecersiz("bilinmeyen alan")
    cihaz, eylem = adim.get("cihaz"), adim.get("eylem")
    if not isinstance(cihaz, str) or cihaz not in eylem_bilgileri:
        raise Gecersiz("bilinmeyen cihaz")
    bilgi = (eylem_bilgileri[cihaz].get(eylem)
             if isinstance(eylem, str) else None)
    if bilgi is None or bilgi.get("tip") == "durum":
        raise Gecersiz("bu cihazda böyle bir eylem yok")
    if bilgi.get("rutin") is False:          # yalniz cihaz yapraginda
        raise Gecersiz("bu eylem rutine eklenmez")
    kayit = {"cihaz": cihaz, "eylem": eylem}
    deger = _deger(adim.get("deger"), bilgi)
    if deger is not None:
        kayit["deger"] = deger
    return kayit


def kimlik_uret(baslik, var_olanlar):
    """Basliktan yeni, bos bir rutin kimligi: [a-z0-9_], en cok
    KIMLIK_SINIRI + sira eki. Kimlik yalniz sozluk anahtaridir; dosya yolu
    olarak hic kullanilmaz."""
    taban = kimlik_.sade(baslik, KIMLIK_SINIRI) or "rutin"
    aday, sira = taban, 2
    while aday in var_olanlar:
        aday = "%s_%d" % (taban, sira)
        sira += 1
    return aday


def kaydet(rutinler, dosya=RUTIN_DOSYA):
    """Rutinleri atomik yazar: once yandaki gecici dosyaya (diske kadar),
    sonra tek adimda yerine. Yarida kesilirse eski dosya oldugu gibi kalir.
    Onceki surum <dosya>.yedek'e kopyalanir. Degeri null olan "zaman" /
    "kosul" / mod eki ("kaldirildi" demek) dosyaya yazilmaz."""
    dosya = Path(dosya)
    ekler = ("zaman", "kosul") + MOD_ANAHTARLARI
    sade = {ad: ({alan: deger for alan, deger in r.items()
                  if not (alan in ekler and deger is None)}
                 if isinstance(r, dict) else r)
            for ad, r in rutinler.items()}
    metin = json.dumps(sade, ensure_ascii=False, indent=2) + "\n"
    gecici = dosya.with_name(dosya.name + ".yeni")
    try:
        with open(gecici, "w", encoding="utf-8") as f:
            f.write(metin)
            f.flush()
            os.fsync(f.fileno())
        if dosya.exists():
            shutil.copy2(dosya, dosya.with_name(dosya.name + ".yedek"))
        os.replace(gecici, dosya)
    finally:
        try:
            gecici.unlink()
        except OSError:
            pass    # yerine tasindi (olagan) ya da hic olusmadi
