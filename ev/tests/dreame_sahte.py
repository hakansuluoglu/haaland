"""Sahte Dreamehome bulutu — dreamehome.http_istek'in yerine gecer.

test_dreamehome.py (protokol + surucu) ve test_dreame_giris.py (arac) ortak
kullanir. Gercek sunucunun bicimi acik kaynak istemcilerden (bkz.
ev/suruculer/dreamehome.py basligi) alindi; gercek yanit kaydi YOK.

Lisans notu: sahte kayitli harita dosyasinin bicimi Tasshack/dreame-vacuum
("Copyright (c) 2022 Tasshack") ve Brandawg93/dreame-vacuum-client
("Copyright (c) 2026 Brandon McFarlin") kaynaklarindan uyarlandi; ikisi de
MIT. Ayrinti ve MIT metni: THIRD-PARTY-NOTICES.md (depo koku).
"""
import base64
import hashlib
import json
import math
import zlib
from urllib.parse import parse_qs, urlsplit

from ev.suruculer import dreamehome

EPOSTA = "ev@example.com"
PAROLA = "Cok-Gizli-Parola-42"
PAROLA_OZETI = dreamehome.sifre_ozeti(PAROLA)
ERISIM = "ERISIM-belirteci-GIZLI-0123456789abcdef"
YENILEME = "YENILEME-belirteci-GIZLI-0123456789abcdef"
KOD = "482913"
KOD_ANAHTARI = "KODANAHTARI-GIZLI-0123456789abcdef"
CIHAZ_NO = "987654321012"
MODEL = "dreame.vacuum.r2253b"      # L20 Ultra (yalniz Tasshack kaynakli)
KULLANICI_NO = "9900887766554433"   # giris yanitindaki uid
SIRLAR = (PAROLA, PAROLA_OZETI, ERISIM, YENILEME, KOD, KOD_ANAHTARI)
# Sir degil ama ekrana / tani dosyasina girmemesi gereken kimlikler
KIMLIKLER = (EPOSTA, KULLANICI_NO, CIHAZ_NO)

SUPURGE = {"did": CIHAZ_NO, "model": MODEL, "customName": "Toz",
           "deviceInfo": {"displayName": "L20 Ultra"}, "online": True,
           "bindDomain": "10000.mt.eu.iot.dreame.tech:19973",
           "masterUid": "U1", "mac": "AA:BB:CC:DD:EE:FF",
           "ver": "4.3.9_1252"}


# --- L20 Ultra (r2394a). Ayar anahtarlari, sirasi ve 0/1 degerleri bir L20
# Ultra'nin salt okuma dokumunun bicimini izler (kimlik / konum
# tasimaz). Sayaclar (toplam ve son gorev), sarf yuzdeleri ve rahatsiz etme
# saatleri UYDURMADIR. ---
MODEL_L20 = "dreame.vacuum.r2394a"
# 4.50'nin tamami, cihazdaki sirayla (34 anahtar; sikistirilmis JSON'u
# dokumdeki uzunlukla ayni: 970 karakter)
L20_AYARLAR = [{"k": k, "v": v} for k, v in (
    ("RobotCarpetPressEnable", 1), ("StainIdentify", 1), ("BackWashType", 3),
    ("CleanType", 0), ("MopScalableVersion", 0), ("SuperWash", 0),
    ("SmartAutoMop", -1), ("MeticulousTwist", -7), ("SuctionMax", 0),
    ("MaterialDirectionClean", 0), ("MonitorPromptLevel", 1),
    ("MopEffectState", 2), ("MonitorHumanFollow", 0), ("MopEffectSwitch", 1),
    ("CleanRoute", 3), ("MopFullyScalable", 0), ("LacuneMopScalable", 0),
    ("SmartDrying", 0), ("SmartHost", 2), ("MopScalable", 1),
    ("PetPartClean", 0), ("DetergentNote", 1), ("HotWash", 1), ("AutoDry", 1),
    ("CarpetOnlyClean", 1), ("CarpetFineClean", 0), ("SmartCharge", 1),
    ("MopScalable2", 0), ("LessColl", 1), ("FillinLight", 1), ("UVLight", 1),
    ("SmartAutoWash", 0), ("FluctuationConfirmResult", 0),
    ("FluctuationTestResult", 0),
)]
L20_RE = [{"id": 0, "en": True, "st": "22:00", "et": "07:00", "wk": 127,
           "ss": 0}]


def l20_ozellikleri():
    """Istasyonda, sarji dolu, gorevsiz L20 Ultra."""
    return {
        (2, 1): 13, (2, 2): 0, (3, 1): 100, (3, 2): 1,
        (4, 1): 14, (4, 2): 80, (4, 3): 40, (4, 4): 2, (4, 6): 1, (4, 7): 0,
        (4, 11): 1, (4, 12): 1, (4, 17): 0, (4, 23): 0, (4, 25): 0,
        (4, 26): 0, (4, 27): 1, (4, 40): 4, (4, 46): 1, (4, 63): 0,
        (4, 50): json.dumps(L20_AYARLAR, separators=(",", ":")),
        (5, 4): json.dumps(L20_RE, separators=(",", ":")),
        (7, 1): 90,
        (9, 1): 40, (9, 2): 15, (10, 1): 140, (10, 2): 70, (11, 1): 30,
        (11, 2): 50, (16, 1): 90, (18, 1): 100, (19, 2): 100, (20, 1): 25,
        (12, 2): 15000, (12, 3): 300, (12, 4): 8000,
        (15, 1): 1, (15, 3): 1, (15, 5): 0,
        (27, 1): 2, (27, 2): 0, (27, 3): 0, (27, 4): 0,
        (28, 1): 29, (28, 2): 0,
    }


def l20_bulutu(bulut):
    """Sahte buluttaki supurgeyi L20 Ultra (r2394a) yapar."""
    bulut.kayitlar = {"eu": [dict(SUPURGE, model=MODEL_L20,
                                  ver="4.3.9_1639")]}
    bulut.ozellikler = l20_ozellikleri()
    return bulut


# --- kayitli harita dosyasi (sahte; bicim Tasshack map.py + Brandawg93) ---
# Dosya adi bilerek cihaz numarasini tasir: adin hicbir ciktiya sizmadigi
# KIMLIKLER uzerinden de sinanir.
HARITA_DOSYASI = "ali_dreame/2026/01/01/AB12CD34/%s_0230.4500.json" % CIHAZ_NO
HARITA_OZETI = "0123456789abcdef0123456789abcdef"
DEPO = "dreame-harita.oss-ap-southeast-1.aliyuncs.com"
IMZA = "IMZA-GIZLI-0123456789abcdef0123456789"
HARITA_IV = "NRwnBj5FsNPgBNbT"
HARITA_ANAHTARI = "HARITA-ANAHTARI-GIZLI-42"
HARITA_SIRLARI = (HARITA_DOSYASI, HARITA_OZETI, IMZA, HARITA_ANAHTARI)


def oda(ad=None, tur=None, sira=None, **ek):
    """seg_inf kaydi; `ad` kullanicinin verdigi ad (base64 yazilir)."""
    kayit = dict({"nei_id": [1, 2], "roomID": 77, "material": 1}, **ek)
    if ad is not None:
        kayit["name"] = base64.b64encode(ad.encode("utf-8")).decode()
    if tur is not None:
        kayit["type"] = tur
    if sira is not None:
        kayit["index"] = sira
    return kayit


def harita_yuku(seg_inf, anahtar=None, iv=HARITA_IV, genislik=5,
                yukseklik=4, dolgusuz=False, ek=None):
    """Tek harita yuku: 27 bayt baslik + piksel + JSON -> zlib -> (anahtar
    varsa AES-256-CBC) -> URL-guvenli base64 [+ ",anahtar"]."""
    bilgi = dict({"timestamp_ms": 1, "robot": [120, -45]}, **(ek or {}))
    if seg_inf is not None:
        bilgi["seg_inf"] = seg_inf
    baslik = bytearray(27)
    baslik[19:21] = genislik.to_bytes(2, "little")
    baslik[21:23] = yukseklik.to_bytes(2, "little")
    ham = (bytes(baslik) + bytes([3]) * (genislik * yukseklik)
           + json.dumps(bilgi).encode("utf-8"))
    veri = zlib.compress(ham)
    if anahtar:
        from cryptography.hazmat.primitives.ciphers import (Cipher,
                                                            algorithms,
                                                            modes)
        dolgu = 16 - len(veri) % 16
        veri += bytes([dolgu]) * dolgu
        ozet = hashlib.sha256(anahtar.encode()).hexdigest()[:32].encode()
        sifrele = Cipher(algorithms.AES(ozet),
                         modes.CBC(iv.encode())).encryptor()
        veri = sifrele.update(veri) + sifrele.finalize()
    metin = base64.b64encode(veri).decode().replace("+", "-").replace(
        "/", "_")
    if dolgusuz:
        metin = metin.rstrip("=")
    return metin + ("," + anahtar if anahtar else "")


def harita_dosyasi(haritalar, guncel=None):
    """Harita listesi dosyasi: haritalar = [(id, yuk)]."""
    sarma = {"mapstr": [{"id": no, "name": "Kat %s" % no, "angle": 0,
                         "map": yuk} for no, yuk in haritalar]}
    if guncel is not None:
        sarma["curr_id"] = guncel
    return json.dumps(sarma).encode("utf-8")


EV_ODALARI = {"3": oda("Mutfak", 4), "1": oda(tur=1), "2": oda("Çalışma"),
              "4": oda()}


def haritali_bulut(bulut, dosya=None):
    """L20 bulutuna kayitli harita dosyasi ekler (6.8 + depolama)."""
    l20_bulutu(bulut)
    bulut.ozellikler[(6, 8)] = json.dumps(
        {"object_name": HARITA_DOSYASI, "md5": HARITA_OZETI})
    bulut.dosyalar[HARITA_DOSYASI] = (
        dosya if dosya is not None
        else harita_dosyasi([(11, harita_yuku(EV_ODALARI))], 11))
    return bulut


def _rlc_coz(deger):
    """Dreame-Rlc basligini cozer -> "bolge|dil|ulke"."""
    from cryptography.hazmat.primitives.ciphers import (Cipher, algorithms,
                                                        modes)
    coz = Cipher(algorithms.AES(dreamehome.ISTEMCI_ANAHTARI),
                 modes.ECB()).decryptor()
    ham = coz.update(base64.b64decode(deger)) + coz.finalize()
    return ham[:-ham[-1]].decode("utf-8")


class SahteBulut:
    """Belirtec ucu, kod ucu, cihaz listesi ve komut ucu. Her istegi
    `istekler`e yazar; imzali govdelerin imzasini dogrular."""

    def __init__(self):
        self.bolge = "eu"               # hesabin (ve cihazlarin) bolgesi
        self.yanit_bolgesi = "eu"       # giris yanitindaki "region"
        self.kayitlar = {"eu": [dict(SUPURGE)]}
        self.ozellikler = {(2, 1): 6, (2, 2): 0, (3, 1): 87}
        self.erisimler = {ERISIM}       # gecerli erisim belirtecleri
        self.yenilemeler = {YENILEME}
        self.sayac = 0
        self.omur = 7200
        self.istekler = []
        self.ag_yok = False             # her istek Ulasilamadi
        self.giris_durumu = None        # belirtec ucu bu HTTP koduyla doner
        self.giris_govdesi = None
        self.yenileme_durumu = None
        self.kod_govdesi = None         # kod istegine ozel yanit
        self.kalan = 4
        self.komut_yaniti = None        # komuta ozel (durum, govde)
        self.komut_hatasi = None        # komutta firlatilacak istisna
        self.eylem_kodu = 0
        self.yazma_kodu = 0             # set_properties kayit kodu
        self.yazma_yaniti = None        # set_properties'e ozel "result"
        self.yazilanlar = []            # [((siid, piid), deger)] sirayla
        # eylem (siid, aiid) -> {(siid, piid): yeni deger}: cihazin hali
        # eylemden sonra boyle olur (iptal testleri)
        self.eylem_etkisi = {}
        self.eylem_ciktisi = {}         # eylem (siid, aiid) -> "out" listesi
        # --- dosya (kayitli harita) ---
        self.dosyalar = {}              # dosya adi -> icerik (bayt)
        self.dosya_bicimleri = ("T", "B")   # sunucunun kabul ettigi govde
        self.adres_nesne = False        # adres {"url": …} olarak doner
        self.adres_yaniti = None        # adres istegine ozel govde
        self.adres_istekleri = []       # [(bicim, filename)]
        self.indirilenler = []          # indirilen dosya adlari
        self.indirme_durumu = {}        # dosya adi -> HTTP kodu
        self.indirme_hatasi = None
        self.okuma_kodlari = {}         # (siid, piid) -> kod
        # ozellikler'de olmayan okuma: None = test hatasi (KeyError);
        # sayi = cihaz bu kodla "boyle bir ozellik yok" der
        self.eksik_kodu = None
        self.yetki_reddi = 0            # siradaki N yetkili istek 401
        self.yetkisiz_bolgeler = set()  # bu sunucular belirteci tanimaz
        self.liste_hatali_bolgeler = set()   # cihaz listesi HTTP 500
        self.ters_sira = False          # get_properties sonucu ters sirada
        self.dusur = set()              # (siid, piid): sonucta hic yok
        self.kiraci = "000000"          # giris yanitindaki tenant_id
        self.yanit_alani = "eu.iot.dreame.tech"     # yanittaki "domain"
        self.bilinmeyen_bolgeler = set()    # e-posta bu sunucuda kayitsiz
        self.kalan_deneme = 4           # yanlis sifrede "remains"
        self.yalniz_homey_bicimi = set()    # liste yalniz o bicimle dolu

    # --- yardimcilar ---

    def _yeni_belirtecler(self):
        self.sayac += 1
        erisim = "%s-%d" % (ERISIM, self.sayac)
        yenileme = "%s-%d" % (YENILEME, self.sayac)
        self.erisimler = {erisim}       # eskiler olur (donen belirtec)
        self.yenilemeler = {yenileme}
        return erisim, yenileme

    def _belirtec_yaniti(self):
        erisim, yenileme = self._yeni_belirtecler()
        return 200, {"access_token": erisim, "refresh_token": yenileme,
                     "expires_in": self.omur, "uid": KULLANICI_NO,
                     "region": self.yanit_bolgesi, "country": "TR",
                     "lang": "tr", "tenant_id": self.kiraci,
                     "domain": self.yanit_alani, "token_type": "bearer"}

    def gecen(self, yol_parcasi):
        return [i for i in self.istekler if yol_parcasi in i["yol"]]

    def komutlar(self):
        return [i["json"]["data"] for i in self.gecen("sendCommand")]

    def eylemler(self):
        """Yollanan eylemler: [((siid, aiid), girdi listesi)]."""
        return [((k["params"]["siid"], k["params"]["aiid"]),
                 k["params"]["in"])
                for k in self.komutlar() if k["method"] == "action"]

    def _yaz(self, anahtar, deger):
        """Kabul edilen yazma cihazin durumuna islenir. 4.50 (otomatik
        ayarlar) gercek cihazdaki gibi tek {"k", "v"} ile guncellenir."""
        if anahtar == (4, 50) and anahtar in self.ozellikler:
            tek = json.loads(deger)
            liste = json.loads(self.ozellikler[anahtar])
            for kayit in liste:
                if kayit["k"] == tek["k"]:
                    kayit["v"] = tek["v"]
                    break
            else:
                liste.append(tek)
            deger = json.dumps(liste, separators=(",", ":"))
        self.ozellikler[anahtar] = deger

    # --- http_istek ---

    def __call__(self, yontem, url, basliklar, govde=None, zamanasimi=None):
        dreamehome.adres_denetle(url)
        parca = urlsplit(url)
        istek = {"yontem": yontem, "ana": parca.hostname,
                 "bolge": parca.hostname.split(".")[0], "yol": parca.path,
                 "sorgu": {k: v[0] for k, v in parse_qs(parca.query).items()},
                 "basliklar": dict(basliklar), "govde": govde or b"",
                 "ham_govde": govde,
                 "form": {}, "json": None}
        tur = basliklar.get("Content-Type")
        if tur == "application/x-www-form-urlencoded":
            istek["form"] = {k: v[0] for k, v in
                             parse_qs(istek["govde"].decode()).items()}
        elif tur == "application/json" and istek["govde"]:
            istek["json"] = json.loads(istek["govde"])
        self.istekler.append(istek)
        assert yontem == "POST"
        if self.ag_yok:
            raise dreamehome.Ulasilamadi("Dreame sunucusuna ulaşılamadı — "
                                         "internet var mı? (gaierror)")
        durum, yanit = self._yanitla(istek)
        return durum, json.dumps(yanit).encode("utf-8")

    def _yanitla(self, istek):
        b = istek["basliklar"]
        assert b["Authorization"] == "Basic " + dreamehome.UYGULAMA_KIMLIGI
        assert b["User-Agent"] == dreamehome.AJAN
        # Tenant-Id: giristen once 000000, sonra yanittaki tenant_id
        assert b["Tenant-Id"] in ("000000", self.kiraci)
        yol = istek["yol"]
        homey = "Dreame-Meta" not in b
        if homey:
            # Homey istemcisinin bicimi: yalniz cihaz listesinde, govde {},
            # Dreame-Rlc yok, Dreame-Auth "bearer" on eksiz.
            assert yol == dreamehome.YOL_CIHAZLAR
            assert istek["govde"] == b"{}" and "Dreame-Rlc" not in b
            assert b["Tenant-Id"] == self.kiraci
            b = dict(b, **{"Dreame-Auth": "bearer " + b["Dreame-Auth"]})
        else:
            assert b["Dreame-Meta"] == dreamehome.META
            # B, M: Dreame-Rlc giris dahil her istekte; bolgesi = sunucu
            istek["rlc"] = _rlc_coz(b["Dreame-Rlc"])
            assert istek["rlc"].split("|")[0] == istek["bolge"]
        if yol == dreamehome.YOL_BELIRTEC:
            return self._belirtec(istek)
        if yol == dreamehome.YOL_KOD_ISTE:
            return self._kod_iste(istek)
        # --- yetkili uclar ---
        if self.yetki_reddi:
            self.yetki_reddi -= 1
            return 401, {"code": 401, "msg": "token expired"}
        yetki = b.get("Dreame-Auth", "")
        if (not yetki.startswith("bearer ")
                or yetki[7:] not in self.erisimler
                or istek["bolge"] in self.yetkisiz_bolgeler):
            return 401, {"code": 401, "msg": "token expired"}
        if yol == dreamehome.YOL_CIHAZLAR:
            assert homey or istek["govde"] == b""
            assert b["Tenant-Id"] == self.kiraci
            if istek["bolge"] in self.liste_hatali_bolgeler:
                return 500, {"code": 500, "msg": "internal error"}
            kayitlar = self.kayitlar.get(istek["bolge"], [])
            if istek["bolge"] in self.yalniz_homey_bicimi and not homey:
                kayitlar = []
            return 200, {"code": 0, "success": True, "data": {"page": {
                "records": kayitlar, "total": str(len(kayitlar)),
                "size": "20", "current": "1", "pages": "1"}}}
        if yol.endswith("/device/sendCommand"):
            return self._komut(istek)
        if yol == dreamehome.YOL_DOSYA_ADRESI:
            return self._dosya_adresi(istek)
        return 404, {"code": 404}

    def _dosya_adresi(self, istek):
        govde = istek["json"]
        imzasiz = {k: v for k, v in govde.items()
                   if k not in ("sign", "timestamp")}
        assert govde["sign"] == dreamehome.imza(imzasiz, govde["timestamp"])
        assert imzasiz["did"] == CIHAZ_NO
        if set(imzasiz) == {"did", "model", "filename", "region"}:
            bicim = "T"
            assert imzasiz["region"] == istek["bolge"]
        else:
            assert set(imzasiz) == {"did", "uid", "model", "filename",
                                    "country"}
            bicim = "B"
            assert not imzasiz["filename"].startswith("/")
            assert imzasiz["country"] == "TR" and imzasiz["uid"]
        self.adres_istekleri.append((bicim, imzasiz["filename"]))
        if self.adres_yaniti is not None:
            return 200, self.adres_yaniti
        ad = imzasiz["filename"].lstrip("/")
        if bicim not in self.dosya_bicimleri:
            return 200, {"code": 10007, "success": False,
                         "msg": "param error " + ad}     # ad sizmamali
        if ad not in self.dosyalar:
            return 200, {"code": 30404, "success": False,
                         "msg": "file not exist"}
        adres = "https://%s/%s?Expires=1797800000&Signature=%s" % (
            DEPO, ad, IMZA)
        return 200, {"code": 0, "success": True,
                     "data": {"url": adres} if self.adres_nesne else adres}

    def indir(self, url, zamanasimi=None):
        """dreamehome._ham_indir'in yerine gecer (depolama sunucusu)."""
        parca = urlsplit(url)
        assert parca.scheme == "https" and parca.hostname == DEPO
        assert IMZA in parca.query
        ad = parca.path.lstrip("/")
        self.indirilenler.append(ad)
        if self.indirme_hatasi is not None:
            raise self.indirme_hatasi
        if self.indirme_durumu.get(ad, 200) != 200:
            return self.indirme_durumu[ad], b""
        return 200, self.dosyalar[ad]

    def _belirtec(self, istek):
        assert "Dreame-Auth" not in istek["basliklar"]
        form, sorgu = istek["form"], istek["sorgu"]
        tur = form.get("grant_type") or sorgu.get("grant_type")
        if tur == "refresh_token":
            assert list(form) == ["grant_type", "refresh_token"]
            if self.yenileme_durumu:
                return self.yenileme_durumu, {
                    "error": "invalid_grant",
                    "error_description": "Invalid refresh token: "
                                         + form["refresh_token"]}
            if form["refresh_token"] not in self.yenilemeler:
                return 400, {"error": "invalid_grant",
                             "error_description": "Invalid refresh token: "
                                                  + form["refresh_token"]}
            return self._belirtec_yaniti()
        if self.giris_durumu:
            return self.giris_durumu, (self.giris_govdesi
                                       or {"code": self.giris_durumu})
        if tur == "password":
            # B ile bire bir: yalniz bu uc alan, bu sirayla
            assert list(form) == ["grant_type", "username", "password"]
            # Ret bicimleri Homey istemcisinin belgeledigi gibi
            if (form.get("username") != EPOSTA
                    or istek["bolge"] in self.bilinmeyen_bolgeler):
                return 400, {"error": "invalid_user",
                             "error_description": "username or password "
                                                  "error"}
            if form.get("password") != PAROLA_OZETI:
                return 401, {"error": "limit_attempts_unauthorized",
                             "error_description": "user password not match",
                             "remains": self.kalan_deneme,
                             "refresh_token": YENILEME}   # sizmamali
            return self._belirtec_yaniti()
        if tur == "email":
            assert istek["ham_govde"] is None       # govdesiz istek
            if (sorgu.get("email") != EPOSTA
                    or istek["basliklar"].get("Sms-Key") != KOD_ANAHTARI
                    or istek["basliklar"].get("Sms-Code") != KOD):
                return 401, {"code": 401, "msg": "verification code error"}
            return self._belirtec_yaniti()
        return 400, {"error": "unsupported_grant_type"}

    def _kod_iste(self, istek):
        govde = istek["json"]
        imzasiz = {k: v for k, v in govde.items()
                   if k not in ("sign", "timestamp")}
        assert set(imzasiz) == {"email", "lang"}
        assert isinstance(govde["timestamp"], str)
        assert govde["timestamp"].endswith("000")
        assert govde["sign"] == dreamehome.imza(imzasiz, govde["timestamp"])
        if self.kod_govdesi is not None:
            return 200, self.kod_govdesi
        self.kalan -= 1
        return 200, {"code": 0, "success": True,
                     "data": {"codeKey": KOD_ANAHTARI,
                              "remains": self.kalan}}

    def _komut(self, istek):
        govde = istek["json"]
        imzasiz = {k: v for k, v in govde.items()
                   if k not in ("sign", "timestamp")}
        assert isinstance(govde["timestamp"], int)
        assert govde["sign"] == dreamehome.imza(imzasiz, govde["timestamp"])
        assert "Dreame-Rlc" in istek["basliklar"]
        if self.komut_hatasi is not None:
            raise self.komut_hatasi
        if self.komut_yaniti is not None:
            return self.komut_yaniti
        veri = govde["data"]
        assert govde["did"] == veri["did"] and govde["id"] == veri["id"]
        if veri["method"] == "get_properties":
            sonuc = []
            for p in veri["params"]:
                anahtar = (p["siid"], p["piid"])
                if anahtar in self.dusur:
                    continue
                kod = self.okuma_kodlari.get(anahtar, 0)
                if (kod == 0 and anahtar not in self.ozellikler
                        and self.eksik_kodu is not None):
                    kod = self.eksik_kodu
                kayit = dict(p, code=kod)
                if kod == 0:
                    kayit["value"] = self.ozellikler[anahtar]
                sonuc.append(kayit)
            if self.ters_sira:
                sonuc.reverse()
        elif veri["method"] == "set_properties":
            sonuc = []
            for p in veri["params"]:
                assert p["did"] == veri["did"]      # gercek cihaz numarasi
                anahtar = (p["siid"], p["piid"])
                self.yazilanlar.append((anahtar, p["value"]))
                if self.yazma_kodu == 0:
                    self._yaz(anahtar, p["value"])
                sonuc.append({"did": p["did"], "siid": p["siid"],
                              "piid": p["piid"], "code": self.yazma_kodu})
            if self.yazma_yaniti is not None:
                sonuc = self.yazma_yaniti
        else:
            assert veri["method"] == "action"
            p = veri["params"]
            assert isinstance(p["in"], list)
            anahtar = (p["siid"], p["aiid"])
            if self.eylem_kodu == 0:
                self.ozellikler.update(self.eylem_etkisi.get(anahtar, {}))
            sonuc = {"did": p["did"], "siid": p["siid"], "aiid": p["aiid"],
                     "code": self.eylem_kodu,
                     "out": self.eylem_ciktisi.get(anahtar, [])}
        return 200, {"code": 0, "success": True,
                     "data": {"id": veri["id"], "result": sonuc}}


# --- sentetik ev haritasi (cizim testleri + panel onizlemesi) ---
# GERCEK HARITA DEGIL: alti odali uydurma bir ev (panel taslagindaki ev),
# 5 cm'lik izgara. Mobilya alti (yatak, koltuk) bos, kenarlar tirtikli.
# Bicim T map.py'den (bkz. ev/suruculer/dreame_harita.py basligi).
SENTETIK_HUCRE = 50                 # mm
SENTETIK_EN, SENTETIK_BOY = 180, 160    # hucre (9,0 x 8,0 m)
SENTETIK_SOL, SENTETIK_UST = -4500, -4000   # mm: (0, 0) dunyada nerede
SENTETIK_ODALAR = {1: ("Salon", 1), 2: ("Mutfak", 4), 3: ("Koridor", 8),
                   4: ("Banyo", 6), 5: ("İkinci yatak odası", 2),
                   6: ("Yatak odası", 2)}
# resimde (satir 0 en ustte) istasyon: Salon'un ust duvarinda
SENTETIK_ISTASYON = (86.0, 4.0)


def _sentetik_resim():
    """Resim yonunde (satir 0 en ustte) oda numaralari: 0 bos."""
    en, boy = SENTETIK_EN, SENTETIK_BOY
    izgara = [[0] * en for _ in range(boy)]

    def doldur(no, x0, y0, x1, y1):      # metre
        for y in range(round(y0 * 20), round(y1 * 20)):
            for x in range(round(x0 * 20), round(x1 * 20)):
                if 0 <= x < en and 0 <= y < boy:
                    izgara[y][x] = no

    doldur(1, 0, 0, 5.0, 4.2)
    doldur(2, 5.2, 0, 9.0, 3.0)
    doldur(3, 5.2, 3.2, 6.4, 8.0)
    doldur(3, 1.8, 4.4, 5.2, 5.4)
    doldur(4, 6.6, 3.2, 9.0, 5.2)
    doldur(5, 6.6, 5.4, 9.0, 8.0)
    doldur(6, 0, 5.6, 5.0, 8.0)
    for kapi in ((2, 5.0, 1.0, 5.2, 2.0), (3, 5.4, 3.0, 6.2, 3.2),
                 (3, 3.0, 4.2, 3.9, 4.4), (4, 6.4, 3.7, 6.6, 4.5),
                 (5, 6.4, 6.0, 6.6, 6.9), (6, 2.4, 5.4, 3.3, 5.6)):
        doldur(*kapi)
    for bos in ((0.3, 2.9, 2.7, 3.9), (1.2, 0, 3.4, 0.35),
                (4.55, 3.65, 5.0, 4.2), (5.2, 0, 9.0, 0.6),
                (8.4, 0.6, 9.0, 2.2), (7.9, 3.2, 9.0, 4.3),
                (6.6, 4.6, 7.1, 5.2), (7.4, 4.85, 8.6, 5.2),
                (8.1, 5.4, 9.0, 7.4), (1.0, 6.1, 3.0, 8.0),
                (0.5, 6.1, 0.95, 6.55), (3.05, 6.1, 3.5, 6.55),
                (4.4, 5.6, 5.0, 7.6), (1.8, 4.4, 2.4, 4.75)):
        doldur(0, *bos)
    for x, y in ((6.5, 1.5), (7.6, 1.5), (6.5, 2.4), (7.6, 2.4),
                 (6.2, 1.9), (7.9, 1.9)):
        doldur(0, x, y, x + 0.1, y + 0.1)
    tohum = 7
    for y in range(boy):
        for x in range(en):
            if not izgara[y][x]:
                continue
            kenar = (x in (0, en - 1) or y in (0, boy - 1)
                     or not izgara[y][x - 1] or not izgara[y][x + 1]
                     or not izgara[y - 1][x] or not izgara[y + 1][x])
            tohum = (tohum * 16807) % 2147483647
            if kenar and tohum / 2147483647 < 0.05:
                izgara[y][x] = 0
    return izgara


def sentetik_dunya(x, y):
    """Resim hucresi (ondalikli, satir 0 en ustte) -> dunya mm (y yukari).
    dreame_harita.donustur'un tersi (kirpma / donus yokken)."""
    wx = SENTETIK_SOL + (x - 0.5) * SENTETIK_HUCRE
    wy = SENTETIK_UST + (SENTETIK_BOY - y - 0.5) * SENTETIK_HUCRE
    return round(wx), round(wy)


def _piksel(no, kenar, bicim):
    if not no:
        return 0
    if bicim == "v3":
        return no | (0x20 if kenar else 0)
    if bicim == "kare":
        return no << 2
    return no | (0x80 if kenar else 0)          # v1


def sentetik_iz(odalar=(1, 3, 2), adim=12):
    """Istasyondan cikip verilen odalarda zikzak: resim hucresi noktalari."""
    resim = _sentetik_resim()
    noktalar = [SENTETIK_ISTASYON, (SENTETIK_ISTASYON[0],
                                    SENTETIK_ISTASYON[1] + 6)]
    for no in odalar:
        satirlar = [y for y in range(SENTETIK_BOY) if no in resim[y]]
        yon = 1
        for y in range(satirlar[0] + 3, satirlar[-1] - 2, adim):
            xs = [x for x in range(SENTETIK_EN) if resim[y][x] == no]
            if len(xs) < 8:
                continue
            a, b = xs[0] + 3, xs[-1] - 3
            if yon < 0:
                a, b = b, a
            noktalar += [(a + 0.5, y + 0.5), (b + 0.5, y + 0.5)]
            yon = -yon
    return noktalar


def sentetik_cerceve(bicim="v1", ilerleme=None, odalar=(1, 3, 2),
                     robot=None, oc=None, donus=0, ek=None,
                     seg_inf=True):
    """Sentetik ev -> acilmis harita yuku (baslik + piksel + JSON).
    ilerleme (0-1) verilirse iz o kadar cizilir, robot izin ucundadir;
    robot=(x, y, aci) resim hucresi olarak da verilebilir."""
    resim = _sentetik_resim()
    en, boy = SENTETIK_EN, SENTETIK_BOY
    veri = bytearray(en * boy)
    for r in range(boy):
        y = boy - 1 - r                       # veri satiri (0 en altta)
        for x in range(en):
            no = resim[r][x]
            kenar = no and any(
                not (0 <= x + dx < en and 0 <= r + dy < boy)
                or resim[r + dy][x + dx] != no
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            veri[y * en + x] = _piksel(no, kenar, bicim)
    bilgi = {"timestamp_ms": 1766400000000, "mra": donus}
    if seg_inf:
        bilgi["seg_inf"] = {str(no): oda(ad if tur in (6, 8) else None,
                                         tur if tur not in (6, 8) else None)
                            for no, (ad, tur) in SENTETIK_ODALAR.items()}
        bilgi["seg_inf"]["1"] = oda("Salon")
        bilgi["seg_inf"]["2"] = oda("Mutfak")
        bilgi["seg_inf"]["5"] = oda("İkinci yatak odası")
        bilgi["seg_inf"]["6"] = oda("Yatak odası")
    if bicim == "v3":
        bilgi["saveMapId"] = 11
    elif bicim == "kare":
        bilgi["fsm"] = 1
    ist = sentetik_dunya(*SENTETIK_ISTASYON)
    rob = None
    if ilerleme is not None:
        noktalar = sentetik_iz(odalar)
        k = max(2, int(len(noktalar) * min(1.0, max(0.0, ilerleme))))
        kesit = noktalar[:k]
        dunya = [sentetik_dunya(x, y) for x, y in kesit]
        tr = "M%d,%d" % dunya[0]
        for (ax, ay), (bx, by) in zip(dunya, dunya[1:]):
            tr += "L%d,%d" % (bx - ax, by - ay)
        bilgi["tr"] = tr
        bilgi["sa"] = [[no, 1, 2, 2, 1] for no in odalar]
        bilgi["cs"] = round(34 * ilerleme)
        (x1, y1), (x2, y2) = kesit[-2], kesit[-1]
        # dunya acisi: resimde y asagi, dunyada yukari
        aci = math.degrees(math.atan2(-(y2 - y1), x2 - x1))
        rob = sentetik_dunya(x2, y2) + (round(aci),)
    if robot is not None:
        rob = sentetik_dunya(robot[0], robot[1]) + (robot[2],)
    if rob is None:
        rob = sentetik_dunya(SENTETIK_ISTASYON[0], SENTETIK_ISTASYON[1] + 5) \
            + (-90,)
    if oc is not None:
        bilgi["oc"] = oc
    bilgi.update(ek or {})
    baslik = bytearray(27)
    baslik[0:2] = (11).to_bytes(2, "little")
    baslik[4] = 73                                  # "I"
    for yer, deger in ((5, rob[0]), (7, rob[1]), (9, rob[2]),
                       (11, ist[0]), (13, ist[1]), (15, 90),
                       (17, SENTETIK_HUCRE), (19, en), (21, boy),
                       (23, SENTETIK_SOL), (25, SENTETIK_UST)):
        baslik[yer:yer + 2] = int(deger).to_bytes(2, "little", signed=True)
    return bytes(baslik) + bytes(veri) + json.dumps(bilgi).encode("utf-8")


def yuk_paketle(acik, anahtar=None, iv=HARITA_IV):
    """Acilmis yuk -> zlib -> (anahtar varsa AES) -> URL-guvenli base64
    [+ ",anahtar"] (harita_yuku ile ayni boru)."""
    veri = zlib.compress(acik)
    if anahtar:
        from cryptography.hazmat.primitives.ciphers import (Cipher,
                                                            algorithms,
                                                            modes)
        dolgu = 16 - len(veri) % 16
        veri += bytes([dolgu]) * dolgu
        ozet = hashlib.sha256(anahtar.encode()).hexdigest()[:32].encode()
        sifrele = Cipher(algorithms.AES(ozet),
                         modes.CBC(iv.encode())).encryptor()
        veri = sifrele.update(veri) + sifrele.finalize()
    metin = base64.b64encode(veri).decode().replace("+", "-").replace(
        "/", "_")
    return metin + ("," + anahtar if anahtar else "")
