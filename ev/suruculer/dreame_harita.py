"""Dreame haritasi: oda listesi (no + ad) ve panelin cizecegi sade bicim.

Robotun kendi haritasi panelde CIZILIR. Ev plani ozel veri sayilir; bu
yuzden kurallar:
  - Haritayi yalniz yonetici, izinli ve ev halki gorur; misafir GET
    /harita/... icin bilinmeyen yolla ayni 404'u alir (ev/sunucu.py).
  - Disari verilen yalniz bu dosyanin `cizim()` / `canli()` ciktisidir
    (oda dikdortgenleri, kenar cizgileri, istasyon, robot, iz). Ham harita
    yuku, piksel dizisi, dosya adi, indirme adresi hicbir yanitta yok.
  - Son iyi cizim, bulut yokken gosterilsin diye sunucuda diske yazilir:
    depo DISINDA durum klasorunde (~/.local/state/haaland/), 0600, hicbir
    gunluge yazilmaz (ev/supurge_harita.py).
  - Tani (`teshis()`) yalniz yoneticiye: baslik alanlari, boyutlar, piksel
    degeri histogrami, JSON anahtar adlari — ham harita DEGIL.
Oda listesi (`odalar()`, `yuk_bilgisi()`) eskisi gibi; ev/arac/
dreame_odalar.py yine yalniz oda adlarini yazar. Burada ag yok; indirme
ev/suruculer/dreamehome.py (dosya_adresi, dosya_indir) ve surucu.

--- kaynak ve lisans ---
Cozme adimlari iki acik kaynak projeden UYARLANDI (ikisi de MIT; bildirimleri
asagida, kosul geregi korunur):
  T  Tasshack/dreame-vacuum v2.0.5 — custom_components/dreame_vacuum/
     dreame/map.py (DreameVacuumMapDecoder.decode_map_partial, request_
     map_list, seg_inf okuma), types.py (Segment.set_name,
     SEGMENT_TYPE_CODE_TO_NAME), const.py DEVICE_INFO (modele ozel IV).
     https://github.com/Tasshack/dreame-vacuum
     Copyright (c) 2022 Tasshack
  B  Brandawg93/dreame-vacuum-client — dreame_vacuum.py
     (decode_map_payload, parse_rooms, _saved_map_json; r5025b / L40 Ultra
     Gen 2 ile gercek cihazda dogrulanmis).
     https://github.com/Brandawg93/dreame-vacuum-client
     Copyright (c) 2026 Brandon McFarlin

MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

--- boru (T map.py + B ayni seyi anlatiyor) ---
6.8 (MAP_LIST) = {"object_name", "md5"} -> buluttaki dosya (JSON metni):
  {"mapstr": [{"id", "name", "angle", "map"}], "curr_id": N}
Her "map" bir harita yuku: URL-guvenli base64 [+ ",anahtar"] ->
  (anahtar varsa) AES-256-CBC: anahtar = sha256(anahtar) hex'inin ilk 32
  karakteri, IV = modele ozel 16 karakter (T DEVICE_INFO), PKCS7 dolgu
-> zlib -> 27 baytlik baslik (genislik 19., yukseklik 21. bayt, LE) +
  genislik * yukseklik piksel + JSON.
JSON'daki "seg_inf": {oda no: {"name": base64 UTF-8 ad, "type": hazir oda
turu, "index": ayni turden kacinci, ...}}.
Oda adi kurali (T Segment.set_name): kullanicinin verdigi ad; yoksa hazir
tur adi (+ index > 0 ise " index+1"); o da yoksa "Oda <no>". Ayni ad iki
odada cikarsa sirayla numaralanir (B) — ad tek odayi gostersin.
Guncel harita = id'si curr_id olan kayit (B: metin olarak karsilastir).
Eslesen yoksa liste VERILMEZ: baska katin odalari yanlis odaya temizlik
yollardi. Tek istisna: curr_id yok ve tek harita var.
T, seg_inf'te olup piksellerde gecmeyen odayi atar; burada pikseller
yorumlanmadigi icin seg_inf'teki her oda listelenir (B de boyle) — silinmis
bir odanin kaydi kalmissa listede fazladan gorunebilir.

⚠️ Gercek harita dosyasiyla DENENMEDI: bicim yalniz T ve B
kodundan; testler ayni borudan uretilen sahte dosyayla.

--- cizim (T map.py DreameVacuumMapDecoder) ---
Baslik (27 bayt, LE int16): 0 harita no, 2 kare no, 4 kare turu (bayt;
73 "I", 80 "P", 87 "W"), 5/7/9 robot x, y, aci, 11/13/15 istasyon x, y,
aci, 17 hucre boyu (mm), 19 genislik, 21 yukseklik, 23 sol, 25 ust (mm).
JSON "origin" varsa sol / ust onun. 32767 = "yok". Dunya ekseni yukari
artar; resimde satir 0 en ustte: piksel (x, y) resim satiri boy-1-y'dir
(T render: pixel_type[x, height - y - 1]). "mra" haritanin donusu (0 / 90
/ 180 / 270; PIL ROTATE_* gibi saat yonunun tersine).
Piksel bicimi surume gore (T _get_pixel_type + decode_map_data_from_
partial); r2394a'nin hangisi oldugu gercek kareyle belli olacak:
  v3     JSON'da saveMapId / cover / diff / curtain varsa: oda = p & 0x1F,
         duvar = (p >> 5) & 3 (3 = duvar, 1-2 = odanin kenari), 31 = oda
         disi zemin, hali biti 0x80
  kare   "fsm" == 1: oda = p >> 2 (63 duvar, 62 zemin, 61 bilinmeyen);
         p < 4 ise 1/3 yeni zemin, 2 duvar
  yeni   "ris" 0 / 1 (odalara bolunmemis): p & 0x3F -> 1/3 zemin, 2 duvar
  v1     geri kalan: oda = p & 0x3F, p >> 7 kenar (oda 0 ise duvar), hali
         biti 0x40
Secilen bicim oda bulamazsa ve seg_inf doluysa oteki bicimler denenir;
seg_inf'teki oda numaralariyla en cok ortusen alinir.
Iz (JSON "tr"): "M/S/W x,y" yeni parca (mutlak), "L dx,dy" bir oncekine
gore, "l x,y" mutlak cizgi (T). Gorevdeki odalar "sa" ([[oda, ...]]),
temizlenen alan "cs" (m2), istasyonda mi "oc".
Hucre konumu: T'nin cizim yolu gibi piksel MERKEZI dunya (sol + x*hucre);
yarim hucre (~2,5 cm) kayabilir.
"""
import base64
import binascii
import hashlib
import json
import math
import re
import zlib

# Modele ozel IV (T const.py DEVICE_INFO: model kaydinin 4. alani -> anahtar
# tablosu). r2394 ailesinin hepsinde ve B'nin dogruladigi r5025b'de ayni
# dizgi. Sir degil: acik kaynakta duran, modele (kisiye degil) ozel sabit.
HARITA_IV = {"dreame.vacuum." + kod: "NRwnBj5FsNPgBNbT" for kod in (
    "r2394a", "r2394f", "r2394j", "r2394k", "r2394l", "r2394s", "r2394u")}

BASLIK = 27
ACIK_SINIRI = 32 * 1024 * 1024      # zlib acilinca en cok (bomba onlemi)
AD_SINIRI = 40
ODA_NO_ARALIGI = (1, 63)            # T get_segments: oda numarasi < 64

# hazir oda turu -> ad (T SEGMENT_TYPE_CODE_TO_NAME'in cevirisi; Dreame'in
# Turkce uygulamasindaki yazimla bire bir olmayabilir — kayittaki ad
# serbesttir, istenirse orada degistirilir)
ODA_TURLERI = {
    1: "Salon", 2: "Yatak odası", 3: "Çalışma odası", 4: "Mutfak",
    5: "Yemek odası", 6: "Banyo", 7: "Balkon", 8: "Koridor",
    9: "Çamaşır odası", 10: "Giyinme odası", 11: "Toplantı odası",
    12: "Ofis", 13: "Spor alanı", 14: "Oyun alanı",
    15: "İkinci yatak odası",
}


class HaritaHatasi(ValueError):
    """Harita dosyasi cozulemedi. Metinde dosya icerigi bulunmaz."""


def nesne_adi(deger):
    """6.8 ozelliginin degeri -> (object_name, anahtar | None). Deger JSON
    metni ya da sozluk olabilir; object_name ",anahtar" tasiyabilir."""
    if isinstance(deger, str):
        try:
            deger = json.loads(deger)
        except ValueError:
            deger = None
    ad = deger.get("object_name") if isinstance(deger, dict) else None
    if not isinstance(ad, str) or not ad.strip():
        raise HaritaHatasi("süpürge kayıtlı harita dosyası bildirmedi — "
                           "uygulamada kayıtlı harita var mı?")
    ad, _, anahtar = ad.strip().partition(",")
    return ad, anahtar or None


def _ac(veri):
    """Sinirli zlib acma."""
    acici = zlib.decompressobj()
    try:
        acik = acici.decompress(veri, ACIK_SINIRI)
    except zlib.error:
        raise HaritaHatasi("harita verisi açılamadı (sıkıştırma bozuk ya "
                           "da şifre çözülemedi)") from None
    if acici.unconsumed_tail:
        raise HaritaHatasi("harita verisi beklenenden büyük")
    return acik


def _sifre_coz(veri, anahtar, iv):
    from cryptography.hazmat.primitives.ciphers import (Cipher, algorithms,
                                                        modes)
    if not isinstance(iv, str) or len(iv.encode("utf-8")) != 16:
        raise HaritaHatasi("bu modelin harita şifresi için IV bilinmiyor")
    if not veri or len(veri) % 16:
        raise HaritaHatasi("harita verisi bozuk (şifreli blok boyu)")
    ozet = hashlib.sha256(anahtar.encode("utf-8")).hexdigest()[:32]
    coz = Cipher(algorithms.AES(ozet.encode("utf-8")),
                 modes.CBC(iv.encode("utf-8"))).decryptor()
    acik = coz.update(veri) + coz.finalize()
    dolgu = acik[-1]
    if not 1 <= dolgu <= 16 or acik[-dolgu:] != bytes([dolgu]) * dolgu:
        raise HaritaHatasi("harita şifresi çözülemedi (anahtar ya da IV "
                           "tutmuyor)")
    return acik[:-dolgu]


def yuk_bilgisi(yuk, iv=None, anahtar=None):
    """Tek harita yuku (metin) -> sonundaki JSON sozlugu. Piksel verisi
    okunmaz. `anahtar`: yukun kendi ",anahtar"i yoksa kullanilacak olan
    (dosya adiyla gelen)."""
    if not isinstance(yuk, str) or len(yuk) < 3:
        raise HaritaHatasi("harita kaydı boş")
    metin, _, kendi_anahtari = yuk.strip().partition(",")
    anahtar = kendi_anahtari or anahtar
    metin = metin.replace("_", "/").replace("-", "+")
    metin += "=" * (-len(metin) % 4)
    try:
        veri = base64.b64decode(metin, validate=True)
    except (binascii.Error, ValueError):
        raise HaritaHatasi("harita verisi bozuk (base64 değil)") from None
    if anahtar:
        veri = _sifre_coz(veri, anahtar, iv)
    acik = _ac(veri)
    if len(acik) < BASLIK:
        raise HaritaHatasi("harita verisi bozuk (başlık eksik)")
    genislik = int.from_bytes(acik[19:21], "little")
    yukseklik = int.from_bytes(acik[21:23], "little")
    bas = BASLIK + genislik * yukseklik
    if bas >= len(acik):
        raise HaritaHatasi("haritada oda bilgisi bölümü yok")
    try:
        bilgi = json.loads(acik[bas:].decode("utf-8"))
    except ValueError:      # UnicodeDecodeError da ValueError'dur
        raise HaritaHatasi("haritanın oda bilgisi okunamadı") from None
    if not isinstance(bilgi, dict):
        raise HaritaHatasi("haritanın oda bilgisi okunamadı")
    return bilgi


def guncel_kayit(dosya_metni):
    """Harita listesi dosyasi (metin) -> guncel haritanin kaydi:
    {"map": yuk} ya da {"rismobj": ayri dosya adi} (T: "server": 1 ise yuk
    ayri dosyada). Liste bicimi degilse dosyanin kendisi tek yuk sayilir
    (B) ve {"map": yuk, "sarmasiz": True} doner: o zaman sifre anahtari
    dosya adiyla gelendir. Guncel harita secilemiyorsa HaritaHatasi."""
    try:
        sarma = json.loads(dosya_metni)
    except ValueError:
        sarma = None
    if not (isinstance(sarma, dict) and isinstance(sarma.get("mapstr"),
                                                   list)):
        if sarma is not None:
            raise HaritaHatasi("harita dosyası beklenen biçimde değil")
        return {"map": dosya_metni, "sarmasiz": True}
    kayitlar = [k for k in sarma["mapstr"] if isinstance(k, dict)
                and (isinstance(k.get("map"), str) and k["map"]
                     or isinstance(k.get("rismobj"), str) and k["rismobj"])]
    if not kayitlar:
        raise HaritaHatasi("süpürgede kayıtlı harita yok")
    guncel = sarma.get("curr_id")
    secilen = [k for k in kayitlar if str(k.get("id")) == str(guncel)]
    if len(secilen) != 1:
        tek_harita = len(kayitlar) == 1 and len(
            [k for k in sarma["mapstr"] if isinstance(k, dict)]) == 1
        if tek_harita:
            # Listede TEK harita var: curr_id onun id'siyle tutmasa da
            # (gercek L20 Ultra'da tutmuyor) baska kat olamaz, o guncel.
            secilen = kayitlar
        else:
            raise HaritaHatasi(
                "kayıtlı haritalardan (%d tane) hangisinin güncel olduğu "
                "belli değil; yanlış katın odalarını listelememek için "
                "durdum — uygulamada kullanılan haritayı seç, yeniden dene"
                % len(kayitlar))
    kayit = secilen[0]
    if isinstance(kayit.get("map"), str) and kayit["map"]:
        return {"map": kayit["map"]}
    return {"rismobj": kayit["rismobj"]}


def _temiz_ad(ham):
    """Kullanicinin verdigi oda adi (base64 UTF-8) -> gosterilebilir metin
    ya da None."""
    if not isinstance(ham, str) or not ham:
        return None
    try:
        ad = base64.b64decode(ham).decode("utf-8")
    except (binascii.Error, ValueError):
        return None
    ad = " ".join("".join(h if h.isprintable() else " "
                          for h in ad).split())
    return ad[:AD_SINIRI] or None


def odalar(bilgi):
    """Harita JSON'u -> [{"no", "ad", "ad_kaynagi": "kullanici" | "tur" |
    "numara", "tur": hazir tur kodu | None}], numaraya gore sirali; adlar
    tekil. Koordinat, komsuluk, zemin gibi baska hicbir alan alinmaz."""
    ham = bilgi.get("seg_inf")
    if not isinstance(ham, dict):
        return []
    liste = []
    for no, kayit in ham.items():
        try:
            no = int(no)
        except (TypeError, ValueError):
            continue
        if (not isinstance(kayit, dict)
                or not ODA_NO_ARALIGI[0] <= no <= ODA_NO_ARALIGI[1]):
            continue
        tur = kayit.get("type")
        tur = tur if isinstance(tur, int) and not isinstance(tur, bool) \
            else None
        sira = kayit.get("index")
        ad = _temiz_ad(kayit.get("name"))
        kaynak = "kullanici"
        if ad is None and tur in ODA_TURLERI:
            ad, kaynak = ODA_TURLERI[tur], "tur"
            if isinstance(sira, int) and not isinstance(sira, bool) \
                    and 0 < sira < 50:
                ad = "%s %d" % (ad, sira + 1)
        if ad is None:
            ad, kaynak = "Oda %d" % no, "numara"
        liste.append({"no": no, "ad": ad, "ad_kaynagi": kaynak, "tur": tur})
    liste.sort(key=lambda o: o["no"])
    gorulen = {}
    for oda in liste:
        temel, ad, sayi = oda["ad"], oda["ad"], 1
        while ad.casefold() in gorulen:
            sayi += 1
            ad = "%s %d" % (temel, sayi)
        gorulen[ad.casefold()] = True
        oda["ad"] = ad
    return liste


# =====================================================================
# Cizim (bkz. baslik "--- cizim ---"). Ham pikseller bu dosyadan disari
# cikmaz: cizim() oda dikdortgenleri + kenar cizgileri verir.
# =====================================================================

KARE_I, KARE_P, KARE_W = 73, 80, 87
YOK = 32767                     # baslikta "konum yok"
DUVAR, ZEMIN = 255, 254         # etiketler: 0 bos, 1-63 oda
BICIMLER = ("v3", "kare", "yeni", "v1")
KENAR_SINIRI = 4000             # en / boy hucre
PIKSEL_SINIRI = 4_000_000
IZ_SINIRI = 20000               # izde en cok nokta
_IZ = re.compile(r"([MWSLl])(-?\d+),(-?\d+)")


def _i16(veri, yer):
    return int.from_bytes(veri[yer:yer + 2], "little", signed=True)


def yuk_ac(yuk, iv=None, anahtar=None):
    """Tek harita yuku (metin) -> acilmis bayt dizisi (baslik + piksel +
    JSON). `anahtar`: yukun kendi ",anahtar"i yoksa kullanilacak olan."""
    if not isinstance(yuk, str) or len(yuk) < 3:
        raise HaritaHatasi("harita kaydı boş")
    metin, _, kendi_anahtari = yuk.strip().partition(",")
    anahtar = kendi_anahtari or anahtar
    metin = metin.replace("_", "/").replace("-", "+")
    metin += "=" * (-len(metin) % 4)
    try:
        veri = base64.b64decode(metin, validate=True)
    except (binascii.Error, ValueError):
        raise HaritaHatasi("harita verisi bozuk (base64 değil)") from None
    if anahtar:
        veri = _sifre_coz(veri, anahtar, iv)
    acik = _ac(veri)
    if len(acik) < BASLIK:
        raise HaritaHatasi("harita verisi bozuk (başlık eksik)")
    return acik


def cerceve(acik):
    """Acilmis yuk -> {"harita_no", "kare_no", "tur", "robot", "istasyon",
    "hucre", "en", "boy", "sol", "ust", "pikseller", "bilgi"}. robot /
    istasyon (x, y, aci) ya da None; bilgi JSON sozlugu ({} okunamazsa)."""
    if len(acik) < BASLIK:
        raise HaritaHatasi("harita verisi bozuk (başlık eksik)")
    en, boy = _i16(acik, 19), _i16(acik, 21)
    if en < 0 or boy < 0 or en > KENAR_SINIRI or boy > KENAR_SINIRI \
            or en * boy > PIKSEL_SINIRI:
        raise HaritaHatasi("harita boyutu anlaşılmadı")
    bas = BASLIK + en * boy
    if len(acik) < bas:
        raise HaritaHatasi("harita pikselleri eksik")
    bilgi = {}
    if len(acik) > bas:
        try:
            bilgi = json.loads(acik[bas:].decode("utf-8"))
        except ValueError:
            bilgi = {}
        if not isinstance(bilgi, dict):
            bilgi = {}
    sol, ust = _i16(acik, 23), _i16(acik, 25)
    koken = bilgi.get("origin")
    if isinstance(koken, list) and len(koken) > 1 and all(
            _sayi(k) for k in koken[:2]):
        sol, ust = koken[0], koken[1]

    def konum(yer, anahtar):
        x, y, a = _i16(acik, yer), _i16(acik, yer + 2), _i16(acik, yer + 4)
        j = bilgi.get(anahtar)
        if isinstance(j, list) and len(j) > 1 and _sayi(j[0]) and _sayi(j[1]):
            x, y = j[0], j[1]
        if a == YOK or (x == YOK and y == YOK):
            return None
        return (x, y, a)

    robot = None if bilgi.get("nr") else konum(5, "robot")
    istasyon = None if bilgi.get("nc") else konum(11, "charger")
    return {"harita_no": _i16(acik, 0), "kare_no": _i16(acik, 2),
            "tur": acik[4], "robot": robot, "istasyon": istasyon,
            "hucre": _i16(acik, 17), "en": en, "boy": boy, "sol": sol,
            "ust": ust, "pikseller": bytes(acik[BASLIK:bas]), "bilgi": bilgi}


def _sayi(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def bicim_tahmini(c):
    """T'nin secimi: JSON'a bakarak piksel bicimi."""
    b = c["bilgi"]
    if any(k in b for k in ("saveMapId", "cover", "diff", "curtain")):
        return "v3"
    if b.get("fsm") == 1:
        return "kare"
    if b.get("ris") in (0, 1):
        return "yeni"
    return "v1"


def _etiket(p, bicim):
    if p == 0:
        return 0
    if bicim == "v3":
        oda, duvar = p & 0x1F, (p >> 5) & 3
        if oda == 0:
            return 0
        if duvar == 3:
            return DUVAR
        if oda == 31:
            return DUVAR if duvar else ZEMIN
        return oda
    if bicim == "kare":
        oda = p >> 2
        if 0 < oda < 64:
            return {63: DUVAR, 62: ZEMIN, 61: 0}.get(oda, oda)
        return ZEMIN if p in (1, 3) else DUVAR if p == 2 else 0
    if bicim == "yeni":
        oda = p & 0x3F
        return ZEMIN if oda in (1, 3) else DUVAR if oda == 2 else 0
    oda = p & 0x3F
    if p >> 7:
        return oda or DUVAR
    return oda


def etiketler(c, bicim):
    """Pikseller -> etiket dizisi (0 bos, 1-63 oda, ZEMIN, DUVAR); veride
    oldugu sirada (satir 0 = en alt)."""
    tablo = bytes(_etiket(p, bicim) for p in range(256))
    return c["pikseller"].translate(tablo)


def bicim_sec(c):
    """-> (bicim, etiketler). T'nin tahmini seg_inf'teki odalarin hepsini
    bulmazsa ya da seg_inf'te olmayan oda numaralari uretirse (yanlis bicim
    belirtisi), oteki bicimlerden en cok ortusen / en az yabanci olan."""
    tahmin = bicim_tahmini(c)
    et = etiketler(c, tahmin)
    beklenen = _seg_numaralari(c["bilgi"])
    if not beklenen:
        return tahmin, et
    puan = _puan(et, beklenen)
    if puan == (len(beklenen), 0):
        return tahmin, et
    en_iyi = (puan, tahmin, et)
    for bicim in BICIMLER:
        if bicim == tahmin:
            continue
        aday = etiketler(c, bicim)
        puan = _puan(aday, beklenen)
        if puan > en_iyi[0]:
            en_iyi = (puan, bicim, aday)
    return en_iyi[1], en_iyi[2]


def _puan(et, beklenen):
    """(seg_inf'ten bulunan oda sayisi, -yabanci oda hucresi)."""
    yabanci = 0
    for no in range(1, 64):
        if no not in beklenen:
            yabanci += et.count(no)
    return _ortusme(et, beklenen), -yabanci


def _seg_numaralari(bilgi):
    ham = bilgi.get("seg_inf")
    if not isinstance(ham, dict):
        return set()
    sonuc = set()
    for no in ham:
        try:
            no = int(no)
        except (TypeError, ValueError):
            continue
        if ODA_NO_ARALIGI[0] <= no <= ODA_NO_ARALIGI[1]:
            sonuc.add(no)
    return sonuc


def _ortusme(et, beklenen):
    gorulen = set(et)
    return len(beklenen & gorulen)


def piksel_bicimi_sayimlari(c):
    """Tani: her bicim kac oda / zemin / duvar hucresi buluyor."""
    sonuc = {}
    for bicim in BICIMLER:
        et = etiketler(c, bicim)
        odalar_ = sorted({e for e in set(et) if 0 < e < 64})
        sonuc[bicim] = {"oda": odalar_, "zemin": et.count(ZEMIN),
                        "duvar": et.count(DUVAR), "bos": et.count(0)}
    return sonuc


# --- izgara: resim yonu, kirpma, donus ---

def _izgara(c, et):
    """Veri sirasindaki etiketler -> resim satirlari (satir 0 = en ust)."""
    en, boy = c["en"], c["boy"]
    return [bytes(et[(boy - 1 - r) * en:(boy - r) * en]) for r in range(boy)]


def _kirp(satirlar):
    """Bos olmayan kutu -> (x0, y0, satirlar). Hepsi bossa (0, 0, [])."""
    dolu = [r for r, s in enumerate(satirlar) if any(s)]
    if not dolu:
        return 0, 0, []
    y0, y1 = dolu[0], dolu[-1] + 1
    x0 = min(next(i for i, v in enumerate(s) if v)
             for s in satirlar[y0:y1] if any(s))
    x1 = max(len(s) - next(i for i, v in enumerate(reversed(s)) if v)
             for s in satirlar[y0:y1] if any(s))
    return x0, y0, [s[x0:x1] for s in satirlar[y0:y1]]


def _dondur(satirlar, donus):
    """PIL ROTATE_90/180/270 gibi (saat yonunun tersine derece)."""
    if not satirlar or donus not in (90, 180, 270):
        return satirlar
    en, boy = len(satirlar[0]), len(satirlar)
    if donus == 180:
        return [bytes(reversed(s)) for s in reversed(satirlar)]
    if donus == 90:     # (x, y) -> (y, en-1-x)
        return [bytes(satirlar[y][en - 1 - r] for y in range(boy))
                for r in range(en)]
    return [bytes(satirlar[boy - 1 - x][r] for x in range(boy))   # 270
            for r in range(en)]


def _donus_al(bilgi, donus):
    if donus is None:
        donus = bilgi.get("mra", 0)
    try:
        donus = int(donus) % 360
    except (TypeError, ValueError):
        donus = 0
    return donus if donus in (0, 90, 180, 270) else 0


def donustur(ic, wx, wy):
    """Dunya (mm) -> cizim hucresi (ondalikli). `ic`: cizim()'in ikinci
    dondurdugu."""
    x = (wx - ic["sol"]) / ic["hucre"] + 0.5 - ic["kx"]
    y = ic["boy0"] - ((wy - ic["ust"]) / ic["hucre"] + 0.5) - ic["ky"]
    en, boy, d = ic["en_k"], ic["boy_k"], ic["donus"]
    if d == 90:
        return y, en - x
    if d == 180:
        return en - x, boy - y
    if d == 270:
        return boy - y, x
    return x, y


def _konum(ic, nokta, aci_ver=False):
    x, y = donustur(ic, nokta[0], nokta[1])
    if not aci_ver:
        return [round(x, 2), round(y, 2)]
    a = math.radians(nokta[2] if _sayi(nokta[2]) else 0)
    x2, y2 = donustur(ic, nokta[0] + 100 * math.cos(a),
                      nokta[1] + 100 * math.sin(a))
    aci = math.degrees(math.atan2(y2 - y, x2 - x))
    return [round(x, 2), round(y, 2), round(aci, 1)]


# --- sekiller ---

def _dikdortgenler(satirlar):
    """Satir kosulari, alt alta ayni olanlar birlesik -> {etiket: [(x, y,
    en, boy)]}."""
    sonuc = {}
    acik = {}           # (etiket, x0, x1) -> [x, y, en, boy]
    for y, s in enumerate(satirlar):
        yeni = {}
        x, n = 0, len(s)
        while x < n:
            e = s[x]
            b = x
            while x < n and s[x] == e:
                x += 1
            if not e:
                continue
            anahtar = (e, b, x)
            r = acik.get(anahtar)
            if r is not None:
                r[3] += 1
            else:
                r = [b, y, x - b, 1]
                sonuc.setdefault(e, []).append(r)
            yeni[anahtar] = r
        acik = yeni
    return {e: [tuple(r) for r in liste] for e, liste in sonuc.items()}


def _yol(dikdortgenler):
    return "".join("M%d %dh%dv%dh-%dz" % (x, y, w, h, w)
                   for x, y, w, h in dikdortgenler)


def _kenarlar(satirlar, dolu):
    """Hucre kenarlari -> (kenar: dolu/bos arasi, ayrim: iki ayri oda
    arasi), "M x y h n" / "M x y v n" bicimli yollar."""
    boy = len(satirlar)
    en = len(satirlar[0]) if boy else 0

    def hucre(x, y):
        return satirlar[y][x] if 0 <= x < en and 0 <= y < boy else 0

    kenar, ayrim = [], []
    for y in range(boy + 1):          # yatay
        tur, bas = None, 0
        for x in range(en + 1):
            a, b = hucre(x, y - 1), hucre(x, y)
            yeni = _kenar_turu(a, b, dolu) if x < en else None
            if yeni != tur:
                if tur:
                    (kenar if tur == "k" else ayrim).append(
                        "M%d %dh%d" % (bas, y, x - bas))
                tur, bas = yeni, x
    for x in range(en + 1):           # dikey
        tur, bas = None, 0
        for y in range(boy + 1):
            a, b = hucre(x - 1, y), hucre(x, y)
            yeni = _kenar_turu(a, b, dolu) if y < boy else None
            if yeni != tur:
                if tur:
                    (kenar if tur == "k" else ayrim).append(
                        "M%d %dv%d" % (x, bas, y - bas))
                tur, bas = yeni, y
    return "".join(kenar), "".join(ayrim)


def _kenar_turu(a, b, dolu):
    if a == b:
        return None
    da, db = a in dolu, b in dolu
    if da != db:
        return "k"
    if da and db and 0 < a < 64 and 0 < b < 64:
        return "a"
    return None


def _etiket_yeri(satirlar, oda, kutu):
    """Odanin icinde kenarlardan en uzak hucrenin merkezi (satranc tahtasi
    uzakligi, iki gecis). kutu: odanin (x0, y0, x1, y1) siniri."""
    x0, y0, x1, y1 = kutu
    sonsuz = len(satirlar) + len(satirlar[0])
    u = [[0] * (x1 - x0 + 2) for _ in range(y1 - y0 + 2)]

    def al(xx, yy):
        if xx < x0 or yy < y0 or xx >= x1 or yy >= y1:
            return 0
        return u[yy - y0][xx - x0]

    for y in range(y0, y1):
        for x in range(x0, x1):
            if satirlar[y][x] != oda:
                continue
            m = sonsuz
            for dx, dy in ((-1, 0), (-1, -1), (0, -1), (1, -1)):
                m = min(m, al(x + dx, y + dy))
            u[y - y0][x - x0] = m + 1
    en_iyi = (-1, 0, 0)
    for y in range(y1 - 1, y0 - 1, -1):
        for x in range(x1 - 1, x0 - 1, -1):
            if satirlar[y][x] != oda:
                continue
            m = u[y - y0][x - x0]
            for dx, dy in ((1, 0), (1, 1), (0, 1), (-1, 1)):
                m = min(m, al(x + dx, y + dy) + 1)
            u[y - y0][x - x0] = m
            if m >= en_iyi[0]:
                en_iyi = (m, x, y)
    return [en_iyi[1] + 0.5, en_iyi[2] + 0.5]


def _ad_tablosu(bilgi):
    return {o["no"]: o["ad"] for o in odalar(bilgi)}


def cizim(c, adlar=None, donus=None):
    """Cerceve -> (cizim, ic).

    cizim (panele gider): {"en", "boy" (hucre), "hucre" (mm), "odalar":
    [{"no", "ad", "d" (dikdortgen yolu), "yer" [x, y], "m2"}], "zemin"
    (odasiz zemin yolu), "duvar" (duvar hucreleri yolu), "kenar" (dis
    cizgi), "ayrim" (oda sinirlari), "istasyon" [x, y] | None, "bicim"}.
    ic (sunucuda kalir, diske de yazilir): donusum (sol, ust, hucre, boy0,
    kx, ky, en_k, boy_k, donus) + oda dikdortgenleri (robotun odasi icin).
    Oda bulunamazsa HaritaHatasi."""
    if c["hucre"] <= 0 or not c["en"] or not c["boy"]:
        raise HaritaHatasi("haritada çizilecek bir şey yok")
    bicim, et = bicim_sec(c)
    donus = _donus_al(c["bilgi"], donus)
    kx, ky, satirlar = _kirp(_izgara(c, et))
    if not any(0 < e < 64 for s in satirlar for e in set(s)):
        raise HaritaHatasi("haritada oda bulunamadı (biçim %s)" % bicim)
    en_k, boy_k = (len(satirlar[0]), len(satirlar))
    satirlar = _dondur(satirlar, donus)
    ic = {"sol": c["sol"], "ust": c["ust"], "hucre": c["hucre"],
          "boy0": c["boy"], "kx": kx, "ky": ky, "en_k": en_k,
          "boy_k": boy_k, "donus": donus}
    dd = _dikdortgenler(satirlar)
    if adlar is None:
        adlar = _ad_tablosu(c["bilgi"])
    alan = c["hucre"] * c["hucre"] / 1e6
    oda_listesi = []
    for no in sorted(e for e in dd if 0 < e < 64):
        hucre_sayisi = sum(w * h for _, _, w, h in dd[no])
        oda_listesi.append({
            "no": no, "ad": adlar.get(no) or "Oda %d" % no,
            "d": _yol(dd[no]), "yer": _etiket_yeri(satirlar, no, (
                min(r[0] for r in dd[no]), min(r[1] for r in dd[no]),
                max(r[0] + r[2] for r in dd[no]),
                max(r[1] + r[3] for r in dd[no]))),
            "m2": round(hucre_sayisi * alan, 1)})
    dolu = set(range(1, 64)) | {ZEMIN}
    kenar, ayrim = _kenarlar(satirlar, dolu)
    istasyon = c["istasyon"]
    ciz = {"en": len(satirlar[0]), "boy": len(satirlar),
           "hucre": c["hucre"], "odalar": oda_listesi,
           "zemin": _yol(dd.get(ZEMIN, ())), "duvar": _yol(dd.get(DUVAR, ())),
           "kenar": kenar, "ayrim": ayrim,
           "istasyon": _konum(ic, istasyon) if istasyon else None,
           "bicim": bicim}
    ic["odalar"] = {str(no): dd[no] for no in dd if 0 < no < 64}
    return ciz, ic


def oda_bul(ic, x, y):
    """Cizim hucresindeki oda numarasi; yoksa None."""
    for no, liste in (ic.get("odalar") or {}).items():
        for rx, ry, w, h in liste:
            if rx <= x < rx + w and ry <= y < ry + h:
                return int(no)
    return None


def iz(bilgi, ic):
    """JSON "tr" -> cizim hucresinde SVG yolu ("M x y L x y ..."); yoksa
    ""."""
    ham = bilgi.get("tr")
    if not isinstance(ham, str) or not ham:
        return ""
    parcalar = []
    x = y = 0
    sayac = 0
    son = None
    for m in _IZ.finditer(ham):
        sayac += 1
        if sayac > IZ_SINIRI:
            break
        op, a, b = m.group(1), int(m.group(2)), int(m.group(3))
        if op == "L":
            x, y = x + a, y + b
        else:
            x, y = a, b
        cx, cy = donustur(ic, x, y)
        nokta = "%s%.1f %.1f" % ("L" if op in "Ll" else "M", cx, cy)
        if op in "Ll" and nokta == son:
            continue
        son = nokta
        parcalar.append(nokta)
    return "".join(parcalar)


def canli(c, ic):
    """Canli kare (yalniz baslik + JSON; pikseller OKUNMAZ) + kayitli
    haritanin donusumu -> {"robot" [x, y, aci] | None, "oda", "iz",
    "gorevde" [oda no], "temiz_m2", "rihtimda"}."""
    b = c["bilgi"]
    robot = _konum(ic, c["robot"], aci_ver=True) if c["robot"] else None
    gorevde = []
    for kayit in b.get("sa") or []:
        if isinstance(kayit, list) and kayit and isinstance(kayit[0], int) \
                and not isinstance(kayit[0], bool):
            gorevde.append(kayit[0])
    cs = b.get("cs")
    return {"robot": robot,
            "oda": oda_bul(ic, robot[0], robot[1]) if robot else None,
            "iz": iz(b, ic), "gorevde": gorevde,
            "temiz_m2": cs if _sayi(cs) else None,
            "rihtimda": bool(b.get("oc")) if "oc" in b else None}


def teshis(acik=None, asama=None, hata=None):
    """Yalniz yoneticiye tani: baslik alanlari, boyut, piksel degeri
    histogrami, JSON anahtar adlari (degerleri degil), her bicimin buldugu.
    Ham harita / piksel dizisi / JSON degerleri DONMEZ."""
    t = {"asama": asama, "hata": str(hata)[:200] if hata else None}
    if acik is None:
        return t
    t["bayt"] = len(acik)
    try:
        c = cerceve(acik)
    except HaritaHatasi as h:
        t["cerceve_hatasi"] = str(h)
        if len(acik) >= BASLIK:
            t["baslik"] = {"en": _i16(acik, 19), "boy": _i16(acik, 21),
                           "hucre": _i16(acik, 17), "tur": acik[4]}
        return t
    sayim = [0] * 256
    for p in c["pikseller"]:
        sayim[p] += 1
    t["baslik"] = {k: c[k] for k in ("harita_no", "kare_no", "tur", "hucre",
                                     "en", "boy", "sol", "ust")}
    t["baslik"]["robot_var"] = c["robot"] is not None
    t["baslik"]["istasyon_var"] = c["istasyon"] is not None
    t["histogram"] = {str(i): n for i, n in enumerate(sayim) if n}
    t["json_anahtarlari"] = sorted(c["bilgi"])[:200]
    t["json_turleri"] = {k: type(v).__name__ for k, v in
                         sorted(c["bilgi"].items())[:200]}
    t["seg_inf_odalari"] = sorted(_seg_numaralari(c["bilgi"]))
    t["tahmin"] = bicim_tahmini(c)
    t["bicimler"] = piksel_bicimi_sayimlari(c)
    return t
