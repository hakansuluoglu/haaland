"""Home Connect profil dosyasi (zip) — anahtar + cihaz tarifi.

Profil zip'i bruestel/homeconnect-profile-downloader (1.0.2, hedef
"openHAB - Home Connect Direct Binding" ya da "Home Assistant - Home
Connect Local") ile Home Connect hesabindan BIR KEZ indirilir. Icinde
(main.js, fetchApplianceInformationAndWriteProfile):

  <haId>.json                 haId, type, serialNumber, brand, vib, mac,
                              featureMappingFileName,
                              deviceDescriptionFileName, created,
                              connectionType ("TLS" | "AES"), key (base64url,
                              dolgusuz), iv (yalniz AES)
  <haId>_DeviceDescription.xml  cihazin ozellik tarifi (bulut zip'inden)
  <haId>_FeatureMapping.xml     UID (onaltilik) -> ad, hata ve sayim adlari

Bu modul zip'i okur ve sunlari cikarir:
  * anahtar (bayt) ve varsa iv — Profil'in repr'inde GORUNMEZ;
  * uid <-> ad (XML'de onaltilik, telde ondalik tamsayi);
  * DeviceDescription: programlar (grup + program basina secenek ayari),
    secenekler (min/max/adim/sayim), durumlar, ayarlar, olaylar, komutlar,
    aktif/secili program ogeleri ve erisim bayraklari.

Ayristirma etiket ve nitelik adiyla yapilir, cocuk SIRASIYLA degil: XML'de
xi:include/xi:fallback icinde nitelik tasimayan <error> ogeleri var
(hcpy'nin HCxml2json'u konuma bakar). Sayim (enumeration) adlari
FeatureMapping'dedir; DeviceDescription'daki enumerationTypeList cihazin
gercekte kabul ettigi degerleri listeler ve FeatureMapping'de olmayan
sayimlari `subsetOf` ile ust sayimdan turetir.

Guvenilmeyen girdi: uye boyutu sinirli (AZAMI_UYE); XML stdlib ElementTree
ile (dis varlik cozulmez; expat buyuk-genisleme korumali).
"""
import base64
import binascii
import json
import xml.etree.ElementTree as ET
import zipfile

AZAMI_UYE = 16 * 1024 * 1024
_DD_SONEK = "_DeviceDescription.xml"
_FM_SONEK = "_FeatureMapping.xml"

# refCID (onaltilik) -> icerik turu, kendi adlarimizla. Yalniz bu tarifte
# gorulen ve degeri cozmede gereken turler. Sayisal kodlar cihazin
# protokolunun parcasidir (homeconnect_websocket'in tablosundan ogrenildi;
# adlar oradan alinmadi). Yazma kapisi (yazma.py) bu adlarla karar verir.
ICERIK_TURLERI = {
    0x01: "mantiksal", 0x02: "tamsayi", 0x03: "sayim", 0x04: "ondalik",
    0x05: "metin", 0x06: "tarih_saat", 0x07: "sicaklik_c",
    0x10: "sure", 0x11: "yuzde", 0x12: "sinyal_dbm", 0x13: "agirlik",
    0x14: "hacim", 0x15: "uid", 0x26: "tanimlayici",
}
CID_MANTIKSAL = 0x01
CID_UID = 0x15

# Ogenin turu (Turkce) — XML etiketi
_TURLER = {"status": "durum", "setting": "ayar", "event": "olay",
           "command": "komut", "option": "secenek", "program": "program",
           "activeProgram": "aktif_program",
           "selectedProgram": "secili_program"}
_LISTE_ETIKETLERI = ("statusList", "settingList", "eventList",
                     "commandList", "optionList")
_MANTIKSAL_NITELIKLER = {"available": "mevcut", "liveUpdate":
                         "canli_guncelleme", "fullOptionSet": "tam_secenek",
                         "validate": "dogrula", "notifyOnChange": "bildir",
                         "passwordProtected": "parola_korumali"}
_SAYISAL_NITELIKLER = {"min": "min", "max": "max", "stepSize": "adim"}
_METIN_NITELIKLER = {"default": "varsayilan", "initValue": "baslangic",
                     "execution": "calistirma", "handling": "ele_alma",
                     "level": "seviye"}


class ProfilHatasi(ValueError):
    """Profil zip'i okunamadi / eksik / bu surumde desteklenmiyor."""


def _etiket(oge):
    return oge.tag.rsplit("}", 1)[-1] if isinstance(oge.tag, str) else None


def _onaltilik(metin):
    try:
        return int(metin, 16)
    except (TypeError, ValueError):
        return None


def _sayi(metin):
    try:
        return int(metin)
    except (TypeError, ValueError):
        pass
    try:
        return float(metin)
    except (TypeError, ValueError):
        return None


def _mantiksal(metin):
    return str(metin).strip().lower() in ("true", "1")


def anahtar_coz(metin):
    """base64url (dolgulu ya da dolgusuz) -> bayt. Hata metninde anahtar
    GECMEZ."""
    if not isinstance(metin, str) or not metin.strip():
        raise ProfilHatasi("profilde anahtar yok")
    temiz = metin.strip().rstrip("=")
    # urlsafe_b64decode gecersiz karakteri sessizce atar; siki denetim:
    # yalniz base64url alfabesi, sonra standart alfabeye cevirip validate.
    standart = temiz.replace("-", "+").replace("_", "/")
    try:
        anahtar = base64.b64decode(standart + "=" * (-len(standart) % 4),
                                   validate=True)
    except (binascii.Error, ValueError):
        raise ProfilHatasi("profildeki anahtar base64url degil") from None
    if not anahtar:
        raise ProfilHatasi("profildeki anahtar bos")
    return anahtar


def nesne_coz(deger):
    """Nesne (JSON metni) tasiyan deger -> Python nesnesi; cozulemezse
    metnin kendisi. Bilinen cihaz kusuru: dizi kapanisindan sonra fazladan
    tirnak (`]"`) — homeconnect_websocket helpers.load_object'in eski
    gecici cozumu; yalniz bu kusur onarilir, genel "JSON tamiri" yok."""
    if not isinstance(deger, str):
        return deger
    bas = deger.lstrip()[:1]
    if bas not in ("[", "{"):
        return deger
    try:
        return json.loads(deger)
    except ValueError:
        pass
    try:
        return json.loads(deger.replace(']"', "]"))
    except ValueError:
        return deger


# --- FeatureMapping ---

def _fm_oku(kok):
    adlar, hatalar, sayimlar = {}, {}, {}
    for bolum in kok:
        ad = _etiket(bolum)
        if ad == "featureDescription":
            for oge in bolum:
                uid = _onaltilik(oge.get("refUID"))
                if _etiket(oge) == "feature" and uid is not None:
                    adlar[uid] = (oge.text or "").strip()
        elif ad == "errorDescription":
            for oge in bolum:
                eid = _onaltilik(oge.get("refEID"))
                if _etiket(oge) == "error" and eid is not None:
                    hatalar[eid] = (oge.text or "").strip()
        elif ad == "enumDescriptionList":
            for oge in bolum:
                enid = _onaltilik(oge.get("refENID"))
                if _etiket(oge) != "enumDescription" or enid is None:
                    continue
                uyeler = {}
                for uye in oge:
                    deger = _sayi(uye.get("refValue"))
                    if _etiket(uye) == "enumMember" and deger is not None:
                        uyeler[deger] = (uye.text or "").strip()
                sayimlar[enid] = {"ad": oge.get("enumKey"),
                                  "uyeler": uyeler}
    if not adlar:
        raise ProfilHatasi("FeatureMapping'de hic ozellik yok")
    return adlar, hatalar, sayimlar


# --- DeviceDescription ---

class Aciklama:
    """Ayristirilmis cihaz tarifi. Butun sozlukler tamsayi UID anahtarli.

    bilgi            {"tur", "marka", "model", "surum", "revizyon"}
    adlar            {uid: ad}   (FeatureMapping'in tamami)
    hatalar          {eid: ad}
    sayimlar         {enid: {"ad", "uyeler": {deger: ad}}} (FM + subsetOf)
    durumlar, ayarlar, olaylar, komutlar, secenekler, programlar
                     {uid: kayit}
    gruplar          {uid: {"uid", "ad", "ust": uid | None, "mevcut"}}
    aktif_program, secili_program   kayit | None
    listeler         {uid: {"uid", "ad", "etiket", "erisim", "mevcut"}}
    ogeler           {uid: kayit} — yukaridakilerin hepsi (ad cozme icin)

    kayit: {"uid", "ad", "tur", ...} + XML'de olan nitelikler: "erisim"
    (kucuk harf: read, readwrite, writeonly, readstatic, none), "mevcut",
    "cid"/"did" + "icerik", "sayim" (enid) + "degerler" {deger: ad}
    (cihazin kabul ettigi degerler), "min"/"max"/"adim", "varsayilan",
    "baslangic", "canli_guncelleme", "seviye", "ele_alma", "calistirma".
    Programda ayrica "grup" (ad), "grup_uid", "secenekler": [kayit] —
    seceneklerin genel tarifi program icindeki ayarla birlestirilmis hali.
    """

    def __init__(self):
        self.bilgi = {}
        self.adlar, self.hatalar, self.sayimlar = {}, {}, {}
        self.durumlar, self.ayarlar, self.olaylar = {}, {}, {}
        self.komutlar, self.secenekler, self.programlar = {}, {}, {}
        self.gruplar, self.listeler, self.ogeler = {}, {}, {}
        self.aktif_program = None
        self.secili_program = None
        self._dd_sayimlari = {}     # enid -> [deger] (cihazin listesi)
        self._uid_ad = None

    # -- sorgu --

    def ad(self, uid):
        try:
            return self.adlar.get(int(uid))
        except (TypeError, ValueError):
            return None

    def uid(self, ad):
        if self._uid_ad is None:
            self._uid_ad = {a: u for u, a in self.adlar.items()}
        return self._uid_ad.get(ad)

    def deger_coz(self, uid, ham):
        """Teldeki ham deger -> okunur deger. Bilinmeyen UID'de ham deger
        oldugu gibi doner.

          sayim        -> uye adi (bilinmeyen deger: ham)
          boolean      -> True / False
          uidValue, aktif/secili program -> UID'nin adi (0 -> None)
          JSON metni   -> nesne (nesne_coz; bilinen kusur onarilir)
        """
        try:
            kayit = self.ogeler.get(int(uid))
        except (TypeError, ValueError):
            kayit = None
        if kayit is None or ham is None:
            return nesne_coz(ham)
        if "degerler" in kayit:
            sayi = _sayi(ham) if isinstance(ham, str) else ham
            if isinstance(sayi, (int, float)) and not isinstance(sayi, bool):
                return kayit["degerler"].get(int(sayi), ham)
            return ham
        if kayit.get("cid") == CID_MANTIKSAL:
            if isinstance(ham, bool):
                return ham
            if isinstance(ham, (int, float)):
                return bool(ham)
            if isinstance(ham, str) and ham.lower() in ("true", "false",
                                                         "1", "0"):
                return ham.lower() in ("true", "1")
            return ham
        if (kayit.get("cid") == CID_UID
                or kayit["tur"] in ("aktif_program", "secili_program")):
            sayi = _sayi(ham) if isinstance(ham, str) else ham
            if isinstance(sayi, int) and not isinstance(sayi, bool):
                if sayi == 0:
                    return None
                return self.adlar.get(sayi, ham)
            return ham
        return nesne_coz(ham)

    # -- kurulum --

    def _kayit(self, oge, tur):
        uid = _onaltilik(oge.get("uid") or oge.get("refUID"))
        kayit = {"uid": uid, "ad": self.adlar.get(uid), "tur": tur}
        self._nitelikler(kayit, oge)
        return kayit

    def _nitelikler(self, kayit, oge):
        for nitelik, deger in oge.attrib.items():
            if nitelik == "access":
                kayit["erisim"] = deger.lower()
            elif nitelik in _MANTIKSAL_NITELIKLER:
                kayit[_MANTIKSAL_NITELIKLER[nitelik]] = _mantiksal(deger)
            elif nitelik in _SAYISAL_NITELIKLER:
                kayit[_SAYISAL_NITELIKLER[nitelik]] = _sayi(deger)
            elif nitelik in _METIN_NITELIKLER:
                kayit[_METIN_NITELIKLER[nitelik]] = deger
            elif nitelik == "refCID":
                cid = _onaltilik(deger)
                kayit["cid"] = cid
                kayit["icerik"] = ICERIK_TURLERI.get(cid, "bilinmiyor")
            elif nitelik == "refDID":
                kayit["did"] = _onaltilik(deger)
            elif nitelik == "enumerationType":
                enid = _onaltilik(deger)
                kayit["sayim"] = enid
                kayit["degerler"] = self._sayim_degerleri(enid)

    def _sayim_degerleri(self, enid):
        uyeler = self.sayimlar.get(enid, {}).get("uyeler", {})
        izinli = self._dd_sayimlari.get(enid)
        if izinli is None:
            return dict(uyeler)
        return {d: uyeler.get(d, str(d)) for d in izinli}

    def _sayim_listesi(self, kok):
        """enumerationTypeList: cihazin kabul ettigi degerler + FM'de
        olmayan alt sayimlar (subsetOf)."""
        for liste in kok:
            if _etiket(liste) != "enumerationTypeList":
                continue
            for tur in liste:
                enid = _onaltilik(tur.get("enid"))
                if _etiket(tur) != "enumerationType" or enid is None:
                    continue
                degerler = [_sayi(e.get("value")) for e in tur
                            if _etiket(e) == "enumeration"
                            and _sayi(e.get("value")) is not None]
                self._dd_sayimlari[enid] = degerler
                ust = _onaltilik(tur.get("subsetOf"))
                if enid not in self.sayimlar and ust is not None:
                    ust_uyeler = self.sayimlar.get(ust, {}).get("uyeler", {})
                    self.sayimlar[enid] = {
                        "ad": self.sayimlar.get(ust, {}).get("ad"),
                        "alt_kume": ust,
                        "uyeler": {d: ust_uyeler.get(d, str(d))
                                   for d in degerler}}

    def _ekle(self, sozluk, kayit):
        if kayit["uid"] is None:
            return
        sozluk[kayit["uid"]] = kayit
        self.ogeler[kayit["uid"]] = kayit

    def _program_grubu(self, oge, ust):
        uid = _onaltilik(oge.get("uid"))
        grup = {"uid": uid, "ad": self.adlar.get(uid), "ust": ust,
                "mevcut": _mantiksal(oge.get("available", "true"))}
        if uid is not None:
            self.gruplar[uid] = grup
        for cocuk in oge:
            etiket = _etiket(cocuk)
            if etiket == "programGroup":
                self._program_grubu(cocuk, uid)
            elif etiket == "program":
                program = self._kayit(cocuk, "program")
                program["grup"] = grup["ad"]
                program["grup_uid"] = uid
                program["secenekler"] = [self._program_secenegi(s)
                                         for s in cocuk
                                         if _etiket(s) == "option"]
                self._ekle(self.programlar, program)

    def _program_secenegi(self, oge):
        """Program icindeki <option refUID=..> + optionList'teki genel
        tarif (program ayari genelin ustune yazar)."""
        uid = _onaltilik(oge.get("refUID"))
        genel = self.secenekler.get(uid, {})
        kayit = {k: v for k, v in genel.items()}
        kayit.update({"uid": uid, "ad": self.adlar.get(uid),
                      "tur": "secenek"})
        self._nitelikler(kayit, oge)
        return kayit

    def _kur(self, kok):
        for oge in kok:
            if _etiket(oge) == "description":
                for alt in oge:
                    ad = _etiket(alt)
                    if ad in ("type", "brand", "model", "version",
                              "revision"):
                        self.bilgi[{"type": "tur", "brand": "marka",
                                    "model": "model", "version": "surum",
                                    "revision": "revizyon"}[ad]] = (
                            (alt.text or "").strip())
        self._sayim_listesi(kok)
        # once secenek tarifleri (programlar bunlari birlestirir)
        for oge in kok:
            etiket = _etiket(oge)
            if etiket in _LISTE_ETIKETLERI:
                uid = _onaltilik(oge.get("uid"))
                if uid is not None:
                    self.listeler[uid] = {
                        "uid": uid, "ad": self.adlar.get(uid),
                        "etiket": etiket,
                        "erisim": (oge.get("access") or "").lower() or None,
                        "mevcut": _mantiksal(oge.get("available", "true"))}
                hedef = {"statusList": self.durumlar,
                         "settingList": self.ayarlar,
                         "eventList": self.olaylar,
                         "commandList": self.komutlar,
                         "optionList": self.secenekler}[etiket]
                for cocuk in oge:
                    tur = _TURLER.get(_etiket(cocuk))
                    if tur is not None:
                        self._ekle(hedef, self._kayit(cocuk, tur))
        for oge in kok:
            etiket = _etiket(oge)
            if etiket == "programGroup":
                self._program_grubu(oge, None)
            elif etiket in ("activeProgram", "selectedProgram"):
                kayit = self._kayit(oge, _TURLER[etiket])
                if kayit["uid"] is not None:
                    self.ogeler[kayit["uid"]] = kayit
                if etiket == "activeProgram":
                    self.aktif_program = kayit
                else:
                    self.secili_program = kayit
        for uid, grup in self.gruplar.items():
            self.ogeler.setdefault(uid, {"uid": uid, "ad": grup["ad"],
                                         "tur": "program_grubu"})
        for uid, liste in self.listeler.items():
            self.ogeler.setdefault(uid, {"uid": uid, "ad": liste["ad"],
                                         "tur": "liste"})


def aciklama_oku(dd_xml, fm_xml):
    """DeviceDescription + FeatureMapping (bayt ya da metin) -> Aciklama."""
    try:
        fm_kok = ET.fromstring(fm_xml)
        dd_kok = ET.fromstring(dd_xml)
    except ET.ParseError as hata:
        raise ProfilHatasi("XML okunamadi: %s" % hata) from None
    if _etiket(fm_kok) != "featureMappingFile":
        raise ProfilHatasi("FeatureMapping dosyasi degil")
    if _etiket(dd_kok) != "device":
        raise ProfilHatasi("DeviceDescription dosyasi degil")
    aciklama = Aciklama()
    aciklama.adlar, aciklama.hatalar, aciklama.sayimlar = _fm_oku(fm_kok)
    aciklama._kur(dd_kok)
    return aciklama


# --- zip ---

class Profil:
    """Bir cihazin profili. `anahtar` / `iv` bayttir; repr ve str'de
    GORUNMEZ (yanlislikla gunluge / ekrana dusmesin)."""

    def __init__(self, bilgi, anahtar, iv, aciklama):
        self.ha_id = bilgi.get("haId")
        self.marka = bilgi.get("brand")
        self.tur = bilgi.get("type")
        self.vib = bilgi.get("vib")
        self.baglanti = bilgi["connectionType"]
        self.anahtar = anahtar
        self.iv = iv
        self.aciklama = aciklama
        # Ekrana / dokume girmemesi gereken metinler (son savunma icin):
        # anahtarin her yazilisi + cihaz kimlikleri.
        self.gizlenecekler = _gizlenecekler(bilgi, anahtar, iv)

    def __repr__(self):
        return ("Profil(marka=%r, tur=%r, vib=%r, baglanti=%r, "
                "anahtar=<%d bayt, gizli>)" % (self.marka, self.tur, self.vib,
                                               self.baglanti,
                                               len(self.anahtar or b"")))

    __str__ = __repr__


def _gizlenecekler(bilgi, anahtar, iv):
    metinler = []
    for ad in ("key", "iv", "haId", "serialNumber", "mac"):
        deger = bilgi.get(ad)
        if isinstance(deger, str) and len(deger.strip()) >= 4:
            metinler.append(deger.strip())
    for bayt in (anahtar, iv):
        if bayt:
            metinler += [bayt.hex(), bayt.hex().upper(),
                         base64.b64encode(bayt).decode("ascii"),
                         base64.urlsafe_b64encode(bayt).decode("ascii"),
                         base64.urlsafe_b64encode(bayt).decode(
                             "ascii").rstrip("=")]
    return sorted(set(metinler), key=len, reverse=True)


def _uye_oku(arsiv, ad):
    try:
        bilgi = arsiv.getinfo(ad)
    except KeyError:
        raise ProfilHatasi("zip'te %s yok" % ad) from None
    if bilgi.file_size > AZAMI_UYE:
        raise ProfilHatasi("%s cok buyuk" % ad)
    with arsiv.open(bilgi) as dosya:
        veri = dosya.read(AZAMI_UYE + 1)
    if len(veri) > AZAMI_UYE:
        raise ProfilHatasi("%s cok buyuk" % ad)
    return veri


def _sonekle_bul(adlar, sonek):
    adaylar = [a for a in adlar if a.endswith(sonek)]
    if len(adaylar) != 1:
        raise ProfilHatasi("zip'te tek bir *%s bekleniyordu (%d var)"
                           % (sonek, len(adaylar)))
    return adaylar[0]


def oku(yol):
    """Profil zip'i -> Profil. Anahtar hata metinlerinde de gecmez."""
    try:
        arsiv = zipfile.ZipFile(yol)
    except (OSError, zipfile.BadZipFile) as hata:
        raise ProfilHatasi("profil zip'i acilamadi: %s"
                           % type(hata).__name__) from None
    with arsiv:
        adlar = [b.filename for b in arsiv.infolist() if not b.is_dir()]
        profiller = []
        for ad in adlar:
            if not ad.lower().endswith(".json"):
                continue
            try:
                veri = json.loads(_uye_oku(arsiv, ad).decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                raise ProfilHatasi("%s JSON degil" % ad) from None
            if isinstance(veri, dict) and "key" in veri:
                profiller.append(veri)
        if not profiller:
            raise ProfilHatasi("zip'te anahtarli profil JSON'u yok "
                               "(homeconnect-profile-downloader ciktisi mi?)")
        if len(profiller) > 1:
            raise ProfilHatasi("zip'te birden cok cihaz profili var (%d)"
                               % len(profiller))
        bilgi = dict(profiller[0])
        if bilgi.get("connectionType") not in ("TLS", "AES"):
            bilgi["connectionType"] = "AES" if bilgi.get("iv") else "TLS"
        anahtar = anahtar_coz(bilgi.get("key"))
        iv = anahtar_coz(bilgi["iv"]) if bilgi.get("iv") else None
        if bilgi["connectionType"] == "AES" and iv is None:
            raise ProfilHatasi("AES profilinde iv yok")
        dd_adi = bilgi.get("deviceDescriptionFileName")
        fm_adi = bilgi.get("featureMappingFileName")
        if dd_adi not in adlar:
            dd_adi = _sonekle_bul(adlar, _DD_SONEK)
        if fm_adi not in adlar:
            fm_adi = _sonekle_bul(adlar, _FM_SONEK)
        aciklama = aciklama_oku(_uye_oku(arsiv, dd_adi),
                                _uye_oku(arsiv, fm_adi))
    return Profil(bilgi, anahtar, iv, aciklama)
