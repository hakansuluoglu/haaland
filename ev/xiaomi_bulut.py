"""Xiaomi bulutu uzerinden MIoT ozellik okuma / yazma — kayitli oturumla.

Neden: bazi cihazlar (Xiaomi C500 Pro kamera) yerel agda MIoT komutlarina
cevap vermiyor (miIO.info cevapliyor, get_properties cevapsiz — gercek
cihazda goruldu). Ayni ozellikler Xiaomi bulutundan okunabiliyor.

Giris YAPMAZ: yalniz `python -m ev.arac.xiaomi_token` aracinin kaydettigi
oturumu (gizli.json -> xiaomi_oturum) kullanir. Oturum dusmusse yeniden
denemez, giris yenilemez; GirisDusmus verir (kullanici araci yeniden
calistirir).

Imza/sifreleme ev/arac/xiaomi_token.py'deki parcalardan (nonce_uret,
sifreli_alanlar, imzali_nonce, rc4, api_adresi, adres_denetle, Oturum).
Oradaki api_cagir kullanilamiyor: "result" sozluk degilse {} donduruyor,
MIoT yaniti ise LISTE. Istek basliklari/cerezleri api_cagir'dakiyle ayni
(test_xiaomi_bulut ikisini karsilastirir).

Bu modul yalniz IKI yola istek atar (OKU, YAZ); bolge sabit listeden, did
bicimi denetlenir. Hata metinlerinde sir/adres/did bulunmaz.

Kaynak ([V] = yalniz acik kaynaktan, gercek cihazda denenmedi):
  [D] /miotspec/prop/get  {"params": [{"did","siid","piid"}]} -> result:
      [{"did","siid","piid","value","code"}]   (gercek kamerada okundu)
  [V] /miotspec/prop/set  {"params": [{"did","siid","piid","value"}]}
  [V] oturum dusmesi: HTTP 401, ya da kod 2/3, ya da mesaj "auth err" /
      "invalid signature" / "SERVICETOKEN_EXPIRED"
      (al-one/hass-xiaomi-miot core/xiaomi_cloud.py is_token_expired)

Lisans notu: istek basliklari / cerezleri ve imza akisi
PiotrMachowski/Xiaomi-cloud-tokens-extractor'dan (MIT, "Copyright (c) 2020
Piotr Machowski") uyarlanan ev/arac/xiaomi_token.py ile ayni; o kisim MIT
kosullarina tabidir. al-one/hass-xiaomi-miot'tan (Apache-2.0) yalniz
oturum dusmesi kodlari / mesajlari alindi. Ayrinti ve MIT metni:
THIRD-PARTY-NOTICES.md (depo koku).
"""
import base64
import json
import os
import re
import time

from ev.arac import xiaomi_token as x

OKU = "/miotspec/prop/get"
YAZ = "/miotspec/prop/set"
ZAMANASIMI_SN = 8
YAZMA_TAMAM = (0, 1)        # MIoT: 1 = istek alindi, islem suruyor
_DID = re.compile(r"[A-Za-z0-9._-]{1,40}\Z")
_DUSMUS_KODLAR = (2, 3)
_DUSMUS_MESAJLAR = ("invalid signature", "SERVICETOKEN_EXPIRED")

# Hata metinleri panele / bildirime gider: makinenin yolu yazilmaz (aracin
# kendi ekranindaki ipucu x.KOMUT calisan Python'u kullanir).
GIRIS_KOMUTU = "python -m ev.arac.xiaomi_token"
GIRIS_DUSMUS = ("Xiaomi girişi düşmüş — `%s` aracını yeniden çalıştır"
                % GIRIS_KOMUTU)
GIRIS_YOK = "kayıtlı Xiaomi oturumu yok — önce `%s` çalıştır" % GIRIS_KOMUTU
ULASILAMADI = "Xiaomi sunucusuna ulaşılamadı — internet var mı?"


class BulutHatasi(x.BulutHatasi):
    """Xiaomi bulutu istegi yerine getirmedi. Metinde sir bulunmaz."""


class GirisDusmus(BulutHatasi):
    """Kayitli oturum yok ya da artik gecerli degil; arac yeniden
    calistirilmali. Yeniden denemek ise yaramaz."""

    def __init__(self, mesaj=GIRIS_DUSMUS):
        super().__init__(mesaj)


class Ulasilamadi(BulutHatasi):
    """Xiaomi sunucusuna baglanilamadi (internet yok / zaman asimi)."""

    def __init__(self, mesaj=ULASILAMADI):
        super().__init__(mesaj)


def _dusmus_mu(cozulmus):
    kod = cozulmus.get("code")
    mesaj = cozulmus.get("message")
    mesaj = mesaj if isinstance(mesaj, str) else ""
    return (kod in _DUSMUS_KODLAR or "auth err" in mesaj
            or mesaj in _DUSMUS_MESAJLAR)


def cagir(giris, bolge, yol, veri, oturum=None, rastgele=os.urandom,
          simdi=time.time):
    """Bolge sunucusuna imzali istek -> cozulmus yanitin "result" alani,
    OLDUGU GIBI (liste de olabilir). Tek deneme; yeniden denemez."""
    if bolge not in x.BOLGELER:
        raise BulutHatasi("kayıtta bolge eksik ya da bilinmiyor (%s)"
                          % ", ".join(x.BOLGELER))
    if yol not in (OKU, YAZ):
        raise BulutHatasi("bu yol kapalı")
    try:
        nonce = x.nonce_uret(rastgele, simdi)
        alanlar = x.sifreli_alanlar(yol, json.dumps(veri), giris.ssecurity,
                                    nonce)
        anahtar = base64.b64decode(x.imzali_nonce(giris.ssecurity, nonce))
    except (ValueError, TypeError, AttributeError):
        raise GirisDusmus("kayıtlı Xiaomi oturumu bozuk — `%s` aracını "
                          "yeniden çalıştır" % GIRIS_KOMUTU) from None
    adres = x.api_adresi(bolge, yol)
    x.adres_denetle(adres)
    if oturum is None:
        oturum = x.Oturum(ZAMANASIMI_SN)
    try:
        yanit = oturum.istek(
            "POST", adres, form=alanlar,
            basliklar={"Accept-Encoding": "identity",
                       "User-Agent": giris.ajan,
                       "Content-Type": "application/x-www-form-urlencoded",
                       "x-xiaomi-protocal-flag-cli": "PROTOCAL-HTTP2",
                       "MIOT-ENCRYPT-ALGORITHM": "ENCRYPT-RC4"},
            cerezler={"userId": giris.kullanici_no,
                      "yetAnotherServiceToken": giris.servis_token,
                      "serviceToken": giris.servis_token, "locale": "en_GB",
                      "timezone": "GMT+02:00", "is_daylight": "1",
                      "dst_offset": "3600000", "channel": "MI_APP_STORE"})
    except x.BulutHatasi as hata:
        raise BulutHatasi(str(hata)) from None
    except OSError:                       # TimeoutError dahil
        raise Ulasilamadi() from None
    if yanit.durum == 401:
        raise GirisDusmus()
    if yanit.durum != 200:
        raise BulutHatasi("Xiaomi sunucusu hata verdi (HTTP %d)"
                          % yanit.durum)
    try:
        if yanit.govde.lstrip()[:1] == b"{":
            # sunucu hatayi sifrelemeden doner: {"code": 3, "message": ...}
            cozulmus = json.loads(yanit.metin)
        else:
            cozulmus = json.loads(x.rc4(
                anahtar, base64.b64decode(yanit.govde)).decode("utf-8"))
    except ValueError:
        raise BulutHatasi("Xiaomi sunucusundan anlaşılmayan yanıt") from None
    if not isinstance(cozulmus, dict):
        raise BulutHatasi("Xiaomi sunucusundan anlaşılmayan yanıt")
    if _dusmus_mu(cozulmus):
        raise GirisDusmus()
    kod = cozulmus.get("code")
    if kod not in (None, 0):
        raise BulutHatasi("Xiaomi sunucusu isteği reddetti (kod %s)"
                          % (kod if isinstance(kod, int) else "?"))
    return cozulmus.get("result")


def _did(did):
    did = str(did if did is not None else "")
    if not _DID.match(did):
        raise BulutHatasi("kayıtta did eksik ya da biçimi yanlış")
    return did


def _kayitlar(sonuc, beklenen):
    if (not isinstance(sonuc, list) or len(sonuc) != beklenen
            or not all(isinstance(k, dict) for k in sonuc)):
        raise BulutHatasi("Xiaomi sunucusundan anlaşılmayan yanıt")
    return sonuc


def ozellik_oku(giris, bolge, did, kimlikler, **secenekler):
    """kimlikler: [(siid, piid), ...] -> {(siid, piid): deger}; cihazin
    okuyamadigi (kod != 0) ya da yanitta olmayan ozellik None."""
    did = _did(did)
    kimlikler = [(int(s), int(p)) for s, p in kimlikler]
    sonuc = _kayitlar(cagir(giris, bolge, OKU, {"params": [
        {"did": did, "siid": s, "piid": p} for s, p in kimlikler]},
        **secenekler), len(kimlikler))
    degerler = dict.fromkeys(kimlikler)
    for kayit in sonuc:
        anahtar = (kayit.get("siid"), kayit.get("piid"))
        if anahtar in degerler and kayit.get("code") == 0:
            degerler[anahtar] = kayit.get("value")
    return degerler


def ozellik_yaz(giris, bolge, did, siid, piid, deger, **secenekler):
    """Tek ozellik yazar; cihaz kabul etmezse BulutHatasi."""
    did = _did(did)
    [kayit] = _kayitlar(cagir(giris, bolge, YAZ, {"params": [
        {"did": did, "siid": int(siid), "piid": int(piid), "value": deger}]},
        **secenekler), 1)
    kod = kayit.get("code")
    if kod not in YAZMA_TAMAM:
        raise BulutHatasi("cihaz ayarı kabul etmedi (%d.%d, kod %s)" % (
            siid, piid, kod if isinstance(kod, int) else "?"))
