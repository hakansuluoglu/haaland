"""Xiaomi miIO/MIoT surucusu — hava temizleyiciler; yerel ag + token,
bulutsuz, HA'siz, python-miio'suz.

cihazlar.json kaydi:
  adres      cihazin IP'si (modemden sabit IP ver)
  token_adi  gizli.json'daki token'in adi (32 hex karakter). Token'i
             `python -m ev.arac.xiaomi_token` alir ve yazar; elle yazilmaz.
  model      ops. — "zhimi.airp.meb1" gibi; yoksa cihaza bir kez sorulur
             (miIO.info). Tabloda (MODELLER) olmayan modele HICBIR SEY
             yazilmaz: ayni kimlikler baska modelde baska anlama geliyor
             (orn. xiaomi.airp.mb5'te uyku modu 1 degil 3).

Eylemler: ac, kapat, mod(otomatik/uyku/favori/elle), fan_hizi(1-3),
favori_hiz(0-14), ekran(kapali/kisik/parlak), cocuk_kilidi(ac/kapat),
uyari_sesi(ac/kapat), durum, saglik. durum() -> {"acik", "hava_kalitesi"
(PM2.5, µg/m³ — panel bu adi taniyor), "mod", "filtre_omru" (%),
"sicaklik", "nem", "fan_hizi", "favori_hiz", "ekran", "cocuk_kilidi",
"uyari_sesi"}; modelde olmayan alan hic yer almaz.

Yeni model = MODELLER'e bir satir (kod degil). Kimlikler (siid, piid) ve
deger listeleri https://miot-spec.org/miot-spec-v2/instance?type=<urn>
adresindeki resmi tanimdan alinir; urn'ler satirlarin ustunde.

Tasima (miIO, UDP 54321) — python-miio'nun protocol.py / miioprotocol.py
kaynagindan dogrulandi:
  paket   = baslik(16) + saglama(16) + govde
  baslik  = 0x2131, toplam boy(2), 0(4), cihaz kimligi(4), zaman damgasi(4)
  selam   = 0x21310020 + 28 x 0xff; yanitinda cihaz kimligi ve cihaz saati
  govde   = AES-128-CBC(PKCS7(json + NUL)); anahtar = md5(token),
            iv = md5(anahtar + token)
  saglama = md5(baslik + token + govde)
  komut   = {"id", "method", "params"}; damga = cihaz saati + 1
  MIoT    = get_properties [{"did","siid","piid"}] ->
            [{"did","siid","piid","code","value"}],
            set_properties [{"did","siid","piid","value"}] -> [{... "code"}],
            action {"did","siid","aiid","in":[...]} -> {"code","out":[...]}
            (params burada liste degil SOZLUK; python-miio miot_device.py
            call_action_by ve Tasshack/dreame-vacuum protocol.py action)
Cihaz yanlis token'la sifrelenmis paketi SESSIZCE dusurur (hata donmez);
bu yuzden "selama cevap var, komuta yok" = token suphesi.

Tasima (selam, token, sifreli komut, MIoT action) MiioTasima sinifinda;
hava temizleyici (MiioSurucu, bu dosya) ve robot supurge
(ev/suruculer/dreame.py) onu miras alir.

AES standart kutuphanede yok: `cryptography` paketi kullanilir (venv'de
zaten var, aioesphomeapi ile geliyor; python-miio da ayni paketi
kullaniyor). Import bilerek fonksiyon icinde: paket eksikse yalniz bu
surucunun eylemi Turkce hatayla durur, diger suruculer yuklenmeye devam
eder.

Gercek cihaz: tasima + zhimi.airp.meb1 satiri denenen tek Elite'te
calisti (durumun butun alanlari okundu; guc acikken `ac` kabul edildi).
⚠️ Henuz denenmeyenler: (1) fan_hizi/favori_hiz'in modla birlikte tek
istekte yazilmasi (cihaz sirayi kabul ediyor mu), (2) vb4 ve cpa4 satirlari
(yalniz resmi tanimdan), (3) MIoT action (yalniz supurge kullanir).
"""
import hashlib
import json
import random
import socket
import threading

from ev.surucu import Surucu, kaydet

PORT = 54321
ZAMANASIMI_SN = 2.0
MERHABA_DENEME = 2      # UDP kayipli: selam bir kez daha denenir
KOMUT_DENEME = 2        # cevapsiz komut yeni selam + yeni numarayla bir kez
OKUMA_SINIRI = 15       # tek get_properties'te en cok ozellik (python-miio)
TOKEN_KOMUTU = "python -m ev.arac.xiaomi_token"
MERHABA = bytes.fromhex("21310020" + "ff" * 28)
_SIHIR = b"\x21\x31"
_GECICI_HATALAR = (-30001, -9999)   # python-miio: yeniden denenebilir
_YAZMA_TAMAM = (0, 1)               # MIoT: 1 = istek alindi, islem suruyor

# --- model tablosu ---
# ozellikler: ad -> (siid, piid). modlar: ad -> cihazdaki numara.
# araliklar: sayisal ayarlarin (en az, en cok) siniri. ekran: ad -> numara.

MOD_ETIKETLERI = {"otomatik": "Otomatik", "uyku": "Uyku", "favori": "Favori",
                  "elle": "Elle"}
_EKRAN = {"kapali": 0, "kisik": 1, "parlak": 2}  # 0:Close 1:Bright 2:Brightest
_EKRAN_ETIKETLERI = {"kapali": "Kapalı", "kisik": "Kısık", "parlak": "Parlak"}

# Xiaomi Smart Air Purifier Elite.
# urn:miot-spec-v2:device:air-purifier:0000A007:zhimi-meb1:1 (ve
# xiaomi-meb1:1:0000D050, xiaomi-meb2:1:0000D050, zhimi-meb2:1 — dordunun
# tanimi karsilastirildi: asagidaki kimlikler ve deger listeleri ayni).
# Urun adi resmi tanimda yazmaz; home.miot-spec.com'dan: zhimi/xiaomi
# .airp.meb1 = "Xiaomi Smart Air Purifier Elite", xiaomi.airp.meb2 = "Mijia
# Smart Air Purifier Elite"; zhimi.airp.meb2 adsiz (gelistirme kaydi).
_ELITE = {
    "ad": "Xiaomi Smart Air Purifier Elite",
    "ozellikler": {
        "guc": (2, 1), "mod": (2, 4), "fan_hizi": (2, 5), "nem": (3, 1),
        "pm25": (3, 4), "sicaklik": (3, 7), "filtre_omru": (4, 1),
        "uyari_sesi": (6, 1), "cocuk_kilidi": (8, 1), "ekran": (13, 2),
        "favori_hiz": (14, 1)},
    "modlar": {"otomatik": 0, "uyku": 1, "favori": 2, "elle": 3},
    "araliklar": {"fan_hizi": (1, 3), "favori_hiz": (0, 14)},
    "ekran": _EKRAN,
}
# Xiaomi Smart Air Purifier 4 — ...:zhimi-mb5:1 (python-miio _MAPPING_VA2 ile
# ayni). Favori hiz ozel serviste (9.5); 14.1 bu modelde sicaklik birimi.
_DORT = {
    "ad": "Xiaomi Smart Air Purifier 4",
    "ozellikler": {
        "guc": (2, 1), "mod": (2, 4), "fan_hizi": (2, 5), "nem": (3, 1),
        "pm25": (3, 4), "sicaklik": (3, 7), "filtre_omru": (4, 1),
        "uyari_sesi": (6, 1), "cocuk_kilidi": (8, 1), "ekran": (13, 2),
        "favori_hiz": (9, 5)},
    "modlar": {"otomatik": 0, "uyku": 1, "favori": 2, "elle": 3},
    "araliklar": {"fan_hizi": (1, 3), "favori_hiz": (0, 11)},
    "ekran": _EKRAN,
}
# Xiaomi Smart Air Purifier 4 Lite — ...:zhimi-rmb1:2 (python-miio
# _MAPPING_RMB1 ile ayni). Fan hizi ve elle mod yok.
_DORT_LITE = {
    "ad": "Xiaomi Smart Air Purifier 4 Lite",
    "ozellikler": {
        "guc": (2, 1), "mod": (2, 4), "nem": (3, 1), "pm25": (3, 4),
        "sicaklik": (3, 7), "filtre_omru": (4, 1), "uyari_sesi": (6, 1),
        "cocuk_kilidi": (8, 1), "ekran": (13, 2), "favori_hiz": (9, 11)},
    "modlar": {"otomatik": 0, "uyku": 1, "favori": 2},
    "araliklar": {"favori_hiz": (0, 14)},
    "ekran": _EKRAN,
}
# Xiaomi Smart Air Purifier 4 Pro — ...:zhimi-vb4:1 ve :2 (ikisi de
# indirildi). Asagidaki kimlikler ve deger listeleri 4 (mb5) ile birebir
# ayni; favori hiz iki surumde de 9.5 (0-11). (:2 ayrica 15.1'i ekliyor;
# eski yazilimda olmadigi icin kullanilmiyor.)
_DORT_PRO = dict(_DORT, ad="Xiaomi Smart Air Purifier 4 Pro")
# Xiaomi Smart Air Purifier 4 Compact — ...:xiaomi-cpa4:1 ve :2. Fan
# kademesi, elle mod, sicaklik ve nem YOK; favori hiz 9.11 (0-14). Ekran
# listesi "Close / Bright / Brightness" (0/1/2).
_DORT_COMPACT = {
    "ad": "Xiaomi Smart Air Purifier 4 Compact",
    "ozellikler": {
        "guc": (2, 1), "mod": (2, 4), "pm25": (3, 4),
        "filtre_omru": (4, 1), "uyari_sesi": (6, 1), "cocuk_kilidi": (8, 1),
        "ekran": (13, 2), "favori_hiz": (9, 11)},
    "modlar": {"otomatik": 0, "uyku": 1, "favori": 2},
    "araliklar": {"favori_hiz": (0, 14)},
    "ekran": _EKRAN,
}
# Tam model adiyla eslesir; "benzer" ada gore tahmin YOK (bkz. baslik).
# Gercek cihazda dogrulanan: zhimi.airp.meb1 (durum okundu,
# ayni-deger yazma kabul edildi). Digerleri yalniz resmi tanimdan.
MODELLER = {
    "zhimi.airp.meb1": _ELITE, "xiaomi.airp.meb1": _ELITE,
    "xiaomi.airp.meb2": _ELITE, "zhimi.airp.meb2": _ELITE,
    "zhimi.airp.mb5": _DORT,
    "zhimi.airp.vb4": _DORT_PRO,
    "zhimi.airp.rmb1": _DORT_LITE,
    "xiaomi.airp.cpa4": _DORT_COMPACT,
}

_MOD_ESANLAMLARI = {"auto": "otomatik", "oto": "otomatik", "sleep": "uyku",
                    "sessiz": "uyku", "gece": "uyku", "favorite": "favori",
                    "favourite": "favori", "manual": "elle", "manuel": "elle"}
_EKRAN_ESANLAMLARI = {"kapat": "kapali", "ac": "parlak", "acik": "parlak"}
_EVET = ("ac", "acik", "true", "1", "evet", "on")
_HAYIR = ("kapat", "kapali", "false", "0", "hayir", "off")
_TR_INDIR = str.maketrans("İIÇĞÖŞÜ", "iıçğöşü")
_TR_DUZ = str.maketrans("ıçğöşü", "icgosu")


class MiioHatasi(RuntimeError):
    """Cihaz komutu reddetti ya da yaniti anlasilmadi."""


class MiioUlasilamadi(MiioHatasi):
    """Cihaz selama bile cevap vermiyor (kapali, fisi cekik, agda yok)."""


class MiioTokenHatasi(MiioHatasi):
    """Token yok, bicimsiz ya da cihazinkiyle tutmuyor."""


def _token_mesaji(neden):
    return "%s — `%s` ile yenile" % (neden, TOKEN_KOMUTU)


# --- kripto ---

def anahtar_iv(token):
    anahtar = hashlib.md5(token).digest()
    return anahtar, hashlib.md5(anahtar + token).digest()


def _aes_cbc(anahtar, iv, veri, sifrele):
    """Dolgusuz AES-128-CBC; veri 16'nin kati olmali."""
    try:
        from cryptography.hazmat.primitives.ciphers import (
            Cipher, algorithms, modes)
    except ImportError as hata:
        raise MiioHatasi(
            "miio sürücüsü için `cryptography` paketi gerekli: "
            "python -m pip install cryptography") from hata
    sifre = Cipher(algorithms.AES(anahtar), modes.CBC(iv))
    islem = sifre.encryptor() if sifrele else sifre.decryptor()
    return islem.update(veri) + islem.finalize()


def sifrele(duz, token):
    anahtar, iv = anahtar_iv(token)
    dolgu = 16 - len(duz) % 16                      # PKCS7
    return _aes_cbc(anahtar, iv, duz + bytes([dolgu]) * dolgu, True)


def coz(sifreli, token):
    if not sifreli or len(sifreli) % 16:
        raise MiioHatasi("miio: anlaşılmayan yanıt (şifreli gövde bozuk)")
    anahtar, iv = anahtar_iv(token)
    duz = _aes_cbc(anahtar, iv, sifreli, False)
    dolgu = duz[-1]
    if not 1 <= dolgu <= 16 or duz[-dolgu:] != bytes([dolgu]) * dolgu:
        raise MiioHatasi("miio: anlaşılmayan yanıt (dolgu bozuk)")
    return duz[:-dolgu]


# --- paket ---

def paket_kur(token, cihaz_kimligi, damga, govde):
    """Komut/yanit paketi. govde: JSON'a cevrilecek sozluk."""
    sifreli = sifrele(json.dumps(govde).encode("utf-8") + b"\x00", token)
    baslik = (_SIHIR + (32 + len(sifreli)).to_bytes(2, "big") + bytes(4)
              + cihaz_kimligi + (damga & 0xFFFFFFFF).to_bytes(4, "big"))
    return baslik + hashlib.md5(baslik + token + sifreli).digest() + sifreli


def paket_coz(veri, token=None):
    """-> {"cihaz_kimligi", "damga", "govde"}; govde selam yanitinda None.

    Govdeli pakette saglama token'la dogrulanir; tutmazsa MiioTokenHatasi
    (token asla hata metnine girmez).
    """
    if len(veri) < 32 or veri[:2] != _SIHIR:
        raise MiioHatasi("miio: anlaşılmayan yanıt (miIO paketi değil)")
    if int.from_bytes(veri[2:4], "big") != len(veri):
        raise MiioHatasi("miio: anlaşılmayan yanıt (paket boyu tutmuyor)")
    sonuc = {"cihaz_kimligi": veri[8:12],
             "damga": int.from_bytes(veri[12:16], "big"), "govde": None}
    sifreli = veri[32:]
    if not sifreli:
        return sonuc
    if token is None:
        raise MiioHatasi("miio: gövdeli paket token olmadan çözülemez")
    if hashlib.md5(veri[:16] + token + sifreli).digest() != veri[16:32]:
        raise MiioTokenHatasi(_token_mesaji(
            "cihazın yanıtı kayıtlı token'la doğrulanamadı; token yanlış "
            "olabilir"))
    try:
        sonuc["govde"] = json.loads(
            coz(sifreli, token).rstrip(b"\x00").decode("utf-8"))
    except ValueError as hata:
        raise MiioHatasi("miio: anlaşılmayan yanıt (JSON değil)") from hata
    if not isinstance(sonuc["govde"], dict):
        raise MiioHatasi("miio: anlaşılmayan yanıt (JSON nesnesi değil)")
    return sonuc


def udp_alisveris(adres, paket, zamanasimi):
    """Tek UDP istek/yanit, her seferinde yeni soket. Testler bu fonksiyonu
    sahteler. connect(): yalniz bu cihazdan gelen yanit kabul edilir."""
    soket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        soket.settimeout(zamanasimi)
        soket.connect((adres, PORT))
        soket.send(paket)
        return soket.recv(4096)
    finally:
        soket.close()


# --- deger cevirme ---

def _sade(deger):
    """ "Kapalı" -> "kapali": kucuk harf, Turkce harfler duzlestirilmis."""
    return str(deger).strip().translate(_TR_INDIR).lower().translate(_TR_DUZ)


def _mantik(deger, ne):
    if isinstance(deger, bool):
        return deger
    sade = _sade(deger)
    if sade in _EVET:
        return True
    if sade in _HAYIR:
        return False
    raise ValueError("%s için 'ac' ya da 'kapat' bekleniyordu" % ne)


def _sayi(deger, ne, en_az, en_cok):
    try:
        sayi = int(round(float(str(deger).strip().replace(",", "."))))
    except (TypeError, ValueError, OverflowError):
        raise ValueError("%s %d-%d arası bir sayı olmalı"
                         % (ne, en_az, en_cok)) from None
    return max(en_az, min(en_cok, sayi))


def _adlandir(tablo, deger):
    """Cihazdaki numarayi tablodaki ada cevirir; tabloda yoksa numara."""
    for ad, numara in tablo.items():
        if numara == deger:
            return ad
    return deger


def _tam(deger):
    """12.0 -> 12; sayi degilse oldugu gibi."""
    if isinstance(deger, float) and deger == int(deger):
        return int(deger)
    return deger


class MiioTasima(Surucu):
    """miIO tasimasi: selam, token, sifreli komut, MIoT action. Cihaz
    turunu bilmez; alt sinif hata metinlerindeki adi (_CIHAZ) ve
    "ulasilamadi" cumlesini verir."""

    _CIHAZ = "cihaz"
    _ULASILAMADI = "cihaza ulaşılamadı — açık ve Wi-Fi'a bağlı mı?"

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        for alan in ("adres", "token_adi"):
            if not cihaz.get(alan):
                raise ValueError("miio cihazi icin %s gerekli" % alan)
        self._token_adi = cihaz["token_adi"]
        if not gizli.get(self._token_adi):
            raise ValueError(
                "ev/gizli.json'da %s gerekli: once `%s` calistir"
                % (self._token_adi, TOKEN_KOMUTU))
        self._model = cihaz.get("model") or None
        self._kilit = threading.Lock()   # panel yoklamasi + eylem + saglik
        self._no = random.randint(1, 9000)

    def _token(self):
        """Kayitli token (bayt). Her seferinde yeniden okunur: arac token'i
        yenileyebilir. Bicimsiz deger hata metnine YAZILMAZ."""
        deger = self.gizli.get(self._token_adi)
        try:
            token = bytes.fromhex(deger)
        except (TypeError, ValueError):
            token = b""
        if len(token) != 16:
            raise MiioTokenHatasi(_token_mesaji(
                "ev/gizli.json'daki %s geçerli bir token değil (32 hex "
                "karakter olmalı)" % self._token_adi))
        return token

    def _merhaba(self):
        """Selam -> (cihaz kimligi, cihaz saati); cevap yoksa
        MiioUlasilamadi."""
        for _ in range(MERHABA_DENEME):
            try:
                ham = udp_alisveris(self.cihaz["adres"], MERHABA,
                                    ZAMANASIMI_SN)
            except OSError:   # zaman asimi dahil
                continue
            yanit = paket_coz(ham)
            return yanit["cihaz_kimligi"], yanit["damga"]
        raise MiioUlasilamadi(self._ULASILAMADI)

    def _gonder(self, metot, params):
        """Tek komut -> yanitin "result" alani. Testler bu metodu ya da
        udp_alisveris'i sahteler."""
        token = self._token()
        with self._kilit:
            hata = None
            for deneme in range(KOMUT_DENEME):
                kimlik, damga = self._merhaba()
                # Cihaz son gordugu numarayi yeniden kabul etmez; yeniden
                # denemede aradaki numaralar atlanir (python-miio: +100).
                self._no = (self._no + (100 if deneme else 1) - 1) % 9999 + 1
                paket = paket_kur(token, kimlik, damga + 1, {
                    "id": self._no, "method": metot, "params": params})
                try:
                    ham = udp_alisveris(self.cihaz["adres"], paket,
                                        ZAMANASIMI_SN)
                except OSError:
                    hata = MiioTokenHatasi(_token_mesaji(
                        "%s ağda ama komuta cevap vermedi; token yanlış "
                        "olabilir" % self._CIHAZ))
                    continue
                govde = paket_coz(ham, token)["govde"] or {}
                if "error" in govde:
                    bilgi = govde["error"]
                    kod = (bilgi.get("code") if isinstance(bilgi, dict)
                           else None)
                    hata = MiioHatasi(
                        "%s komutu reddetti (%s, kod %s)"
                        % (self._CIHAZ, metot, kod))
                    if kod in _GECICI_HATALAR:
                        continue
                    raise hata
                return govde.get("result")
            raise hata

    def _model_ogren(self):
        """Kayittaki model; yoksa cihaza bir kez sorulur (miIO.info)."""
        if not self._model:
            bilgi = self._gonder("miIO.info", [])
            self._model = (bilgi or {}).get("model") or None
            if not self._model:
                raise MiioHatasi("miio: cihaz modelini bildirmedi")
        return self._model

    def _eylem_cagir(self, siid, aiid, girdiler=()):
        """MIoT `action` -> eylemin "out" listesi. Cihaz kabul etmezse
        (kod 0/1 degil) MiioHatasi."""
        sonuc = self._gonder("action", {
            "did": "eylem-%d-%d" % (siid, aiid), "siid": siid, "aiid": aiid,
            "in": list(girdiler)})
        kod = sonuc.get("code") if isinstance(sonuc, dict) else None
        if kod not in _YAZMA_TAMAM:
            raise MiioHatasi("%s komutu kabul etmedi (eylem %d.%d, kod %s)"
                             % (self._CIHAZ, siid, aiid, kod))
        return sonuc.get("out") or []


@kaydet("miio")
class MiioSurucu(MiioTasima):
    _CIHAZ = "temizleyici"
    _ULASILAMADI = ("temizleyiciye ulaşılamadı — fişi takılı ve Wi-Fi'a "
                    "bağlı mı?")

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        if self._model and self._model not in MODELLER:
            raise ValueError(
                "miio: %s modeli tabloda yok (ev/suruculer/miio.py "
                "MODELLER); bilinenler: %s"
                % (self._model, ", ".join(sorted(MODELLER))))

    # --- model + MIoT ---

    def _satir(self):
        """Bu cihazin tablo satiri; model kayitta yoksa cihaza bir kez
        sorulur. Tabloda olmayan modelde hata — hicbir sey yazilmaz."""
        self._model_ogren()
        if self._model not in MODELLER:
            raise MiioHatasi(
                "miio: %s modeli tabloda yok — ev/suruculer/miio.py "
                "MODELLER'e bu modelin satırı eklenmeli" % self._model)
        return MODELLER[self._model]

    def _kimlik(self, satir, ad, ne):
        if ad not in satir["ozellikler"]:
            raise MiioHatasi("bu modelde %s yok (%s)" % (ne, satir["ad"]))
        return satir["ozellikler"][ad]

    def _yaz(self, ciftler):
        """[(ozellik adi, deger)] tek set_properties'te, verilen sirayla."""
        satir = self._satir()
        params = []
        for ad, deger in ciftler:
            siid, piid = satir["ozellikler"][ad]
            params.append({"did": ad, "siid": siid, "piid": piid,
                           "value": deger})
        sonuc = self._gonder("set_properties", params)
        if not isinstance(sonuc, list) or len(sonuc) != len(params):
            raise MiioHatasi("miio: anlaşılmayan yanıt (set_properties)")
        for (ad, _), kayit in zip(ciftler, sonuc):
            kod = kayit.get("code") if isinstance(kayit, dict) else None
            if kod not in _YAZMA_TAMAM:
                raise MiioHatasi(
                    "temizleyici ayarı kabul etmedi (%s, kod %s)" % (ad, kod))

    def _oku(self, adlar):
        """{ad: deger}; cihazin okuyamadigi (kod != 0) alan None."""
        satir = self._satir()
        degerler = {}
        for bas in range(0, len(adlar), OKUMA_SINIRI):
            parca = adlar[bas:bas + OKUMA_SINIRI]
            params = [{"did": ad, "siid": satir["ozellikler"][ad][0],
                       "piid": satir["ozellikler"][ad][1]} for ad in parca]
            sonuc = self._gonder("get_properties", params)
            if not isinstance(sonuc, list) or len(sonuc) != len(params):
                raise MiioHatasi("miio: anlaşılmayan yanıt (get_properties)")
            for ad, kayit in zip(parca, sonuc):
                tamam = isinstance(kayit, dict) and kayit.get("code") == 0
                degerler[ad] = kayit.get("value") if tamam else None
        return degerler

    def _hiz_yaz(self, ad, ne, mod_adi, deger):
        satir = self._satir()
        self._kimlik(satir, ad, ne)
        en_az, en_cok = satir["araliklar"][ad]
        sayi = _sayi(deger, ne, en_az, en_cok)
        ciftler = [(ad, sayi)]
        if mod_adi in satir["modlar"]:
            # Hiz yalniz kendi modunda etkili; once mod, sonra hiz.
            ciftler.insert(0, ("mod", satir["modlar"][mod_adi]))
        self._yaz(ciftler)

    # --- eylemler (alt cizgisiz her metot panelde/HTTP'de eylemdir) ---

    def ac(self):
        self._yaz([("guc", True)])

    def kapat(self):
        self._yaz([("guc", False)])

    def mod(self, deger):
        """otomatik / uyku / favori / elle"""
        satir = self._satir()
        ad = _sade(deger)
        ad = _MOD_ESANLAMLARI.get(ad, ad)
        if ad not in satir["modlar"]:
            raise ValueError("mod %r olamaz; seçenekler: %s"
                             % (str(deger)[:20], ", ".join(satir["modlar"])))
        self._yaz([("mod", satir["modlar"][ad])])

    def fan_hizi(self, deger):
        """elle modda fan kademesi (1-3)"""
        self._hiz_yaz("fan_hizi", "fan hızı", "elle", deger)

    def favori_hiz(self, deger):
        """favori modun hizi (0-14)"""
        self._hiz_yaz("favori_hiz", "favori hız", "favori", deger)

    def ekran(self, deger):
        """ekran parlakligi: kapali / kisik / parlak"""
        satir = self._satir()
        self._kimlik(satir, "ekran", "ekran ayarı")
        tablo = satir["ekran"]
        ad = _sade(deger)
        ad = _EKRAN_ESANLAMLARI.get(ad, ad)
        if ad in tablo:
            numara = tablo[ad]
        elif ad.isdigit() and int(ad) in tablo.values():
            numara = int(ad)
        else:
            raise ValueError("ekran %r olamaz; seçenekler: %s"
                             % (str(deger)[:20], ", ".join(tablo)))
        self._yaz([("ekran", numara)])

    def cocuk_kilidi(self, deger):
        """ustundeki tuslari kilitler: ac / kapat"""
        satir = self._satir()
        self._kimlik(satir, "cocuk_kilidi", "çocuk kilidi")
        self._yaz([("cocuk_kilidi", _mantik(deger, "çocuk kilidi"))])

    def uyari_sesi(self, deger):
        """cihazin bip sesi: ac / kapat"""
        satir = self._satir()
        self._kimlik(satir, "uyari_sesi", "uyarı sesi")
        self._yaz([("uyari_sesi", _mantik(deger, "uyarı sesi"))])

    def durum(self):
        satir = self._satir()
        d = self._oku(list(satir["ozellikler"]))
        if d.get("guc") is None:
            raise MiioHatasi("temizleyici durumunu bildirmedi")
        sonuc = {"acik": bool(d["guc"]), "hava_kalitesi": _tam(d["pm25"]),
                 "mod": _adlandir(satir["modlar"], d["mod"]),
                 "filtre_omru": _tam(d["filtre_omru"])}
        for ad in ("sicaklik", "nem", "fan_hizi", "favori_hiz"):
            if ad in d:
                sonuc[ad] = _tam(d[ad])
        if "ekran" in d:
            sonuc["ekran"] = _adlandir(satir["ekran"], d["ekran"])
        for ad in ("cocuk_kilidi", "uyari_sesi"):
            if ad in d:
                sonuc[ad] = None if d[ad] is None else bool(d[ad])
        return sonuc

    def saglik(self):
        # Selam + token + okuma birlikte sinanir; MiioUlasilamadi /
        # MiioTokenHatasi yukari cikar.
        self.durum()

    # --- panel ---

    @property
    def EYLEM_BILGI(self):
        """Kart cizim bilgisi (bkz. ev/panel_bilgi.py). Secenekler ve
        araliklar modelin satirindan gelir; model henuz bilinmiyorsa aga
        cikilmaz, yalniz etiketler doner."""
        bilgi = {
            "mod": {"etiket": "Mod"},
            # yalniz o modda gecerli: panel ayari yalniz o modda gosterir
            "fan_hizi": {"etiket": "Fan hızı", "yalniz_mod": "elle"},
            "favori_hiz": {"etiket": "Favori hız", "yalniz_mod": "favori"},
            "ekran": {"etiket": "Ekran", "grup": "diger"},
            "cocuk_kilidi": {"etiket": "Çocuk kilidi", "grup": "diger"},
            "uyari_sesi": {"etiket": "Uyarı sesi", "grup": "diger"},
        }
        ac_kapat = [("Aç", "ac"), ("Kapat", "kapat")]
        bilgi["cocuk_kilidi"].update(tip="secenek", oneriler=ac_kapat)
        bilgi["uyari_sesi"].update(tip="secenek", oneriler=ac_kapat)
        satir = MODELLER.get(self._model)
        if not satir:
            return bilgi
        bilgi["mod"].update(tip="secenek", oneriler=[
            (MOD_ETIKETLERI[ad], ad) for ad in satir["modlar"]])
        for ad in ("fan_hizi", "favori_hiz"):
            if ad in satir["araliklar"]:
                en_az, en_cok = satir["araliklar"][ad]
                bilgi[ad].update(tip="aralik", en_az=en_az, en_cok=en_cok,
                                 durum_alani=ad)
        bilgi["ekran"].update(tip="secenek", oneriler=[
            (_EKRAN_ETIKETLERI[ad], ad) for ad in satir["ekran"]])
        return bilgi
