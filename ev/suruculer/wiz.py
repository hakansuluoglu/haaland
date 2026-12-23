"""WiZ ampul surucusu — yerel UDP, bulutsuz.

WiZ ampuller 38899/udp'de JSON dinler. Istek/yanit tek datagram.
Parlaklik (dimming) 10-100 araligi: 10 altini cihaz reddeder.

Eylemler ev/isik.py'deki ortak isik sozlesmesidir. Parlaklik / renk / renk
sicakligi `setPilot` ile ve HEP "state": true ile gider: tek datagram kapali
ampulu hem acar hem ayarlar. Renk "r","g","b" (0-255) kanallariyla, renk
sicakligi "temp" (Kelvin) ile verilir; `renk` yalniz tonu tasir, parlaklik
"dimming"de kalir.

Renk yapamayan ampul: `getSystemConfig` yanitindaki moduleName'in ikinci
parcasi sinifi soyler ("ESP01_SHRGB1C_31" -> RGB renkli; TW yalniz beyaz
tonu; DW yalniz kisilabilir). Bir kez sorulur, hatirlanir. Sinif okunamazsa
"desteklemiyor" denmez, ayar yine gonderilir (ampul reddederse hatasi
gorunur).

Kaynak: WiZ'in yerel UDP protokolu icin acik resmi belge yok; yontem/alan
adlari, araliklar ve moduleName cozumu Home Assistant'in kullandigi
pywizlight kutuphanesinin kaynagindan alindi (bulb.py PilotBuilder /
turn_on, bulblibrary.py BulbType.from_data).

⚠️ Gercek ampulde yalniz setState (ac/kapat) ve getPilot (durum) denendi.
DENENMEYENLER, bakilacak sirayla:
  1. setPilot'un kendisi. pywizlight README: yeni WiZ yazilimi ("env":"pro"
     yanit veren) imzasiz setPilot'u `-32602 Invalid params` ile reddediyor;
     imza anahtari WiZ uygulamasinin "local integration" disa aktarimindan
     gelir. Bu surucu imzalamaz — o hata gelirse imza destegi eklenmeli.
  2. Kelvin araligi 2200-6500 varsayildi (ampul getModelConfig "cctRange" /
     getUserConfig "extRange" ile kendi araligini bildirir; okunmuyor).
  3. Yalniz r/g/b gonderiliyor (beyaz kanallar c/w yok): soluk renkler
     ampulde beklenenden mavimsi durabilir.
  4. moduleName ile sinif tespiti (yanlis "renk desteklemiyor" derse
     _sinif_coz'e bak).
"""
import json
import socket

from ev import isik
from ev.surucu import Surucu, kaydet

PORT = 38899
ZAMANASIMI_SN = 2.0
EN_AZ_PARLAKLIK = 10
KELVIN_ARALIGI = (2200, 6500)
_SORULMADI = object()


def _yanit_kontrol(yanit):
    """Cihazin dondurdugu hatayi exception'a cevirir.

    WiZ hatada "result" yerine "error" doner; sessizce yutulursa
    arizali ampul kapali ampulden ayirt edilemez ve saglik() patlamaz.
    """
    if isinstance(yanit, dict) and "error" in yanit:
        raise RuntimeError("wiz hata: %s" % (yanit["error"],))
    return yanit


def _sinif_coz(modul_adi):
    """moduleName -> "RGB" | "TW" | "DW" | None (taninmadi)."""
    parcalar = modul_adi.split("_") if isinstance(modul_adi, str) else []
    kimlik = parcalar[1].upper() if len(parcalar) > 1 else ""
    for sinif in ("RGB", "TW", "DW"):
        if sinif in kimlik:
            return sinif
    return None


@kaydet("wiz")
class WizSurucu(Surucu):
    EYLEM_BILGI = {
        "parlaklik": {"en_az": EN_AZ_PARLAKLIK},
        "renk_sicakligi": {"en_az": KELVIN_ARALIGI[0],
                           "en_cok": KELVIN_ARALIGI[1]},
    }

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        self._sinif_bilgisi = _SORULMADI

    def _gonder(self, mesaj):
        """Tek UDP istek/yanit. Testler bu metodu sahteler."""
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(ZAMANASIMI_SN)
        try:
            s.sendto(json.dumps(mesaj).encode("utf-8"),
                     (self.cihaz["adres"], PORT))
            veri, _ = s.recvfrom(4096)
        finally:
            s.close()
        return _yanit_kontrol(json.loads(veri.decode("utf-8")))

    def _ayarla(self, **params):
        """setPilot + "state": true — ayarlar ve (kapaliysa) acar."""
        mesaj = {"method": "setPilot", "params": dict(state=True, **params)}
        try:
            self._gonder(mesaj)
        except RuntimeError as hata:
            if "-32602" in str(hata):
                raise RuntimeError(
                    "%s — ampul ayari kabul etmedi: deger aralik disi olabilir "
                    "ya da yeni WiZ yazilimi imzali istek istiyor (bkz. "
                    "suruculer/wiz.py basligi)" % hata) from hata
            raise

    def _sinif(self):
        """Ampulun sinifi ("RGB"/"TW"/"DW") ya da None; bir kez sorulur.

        Ulasilamazsa (OSError) hata yukari cikar ve yeniden sorulur; ampul
        soruyu tanimiyorsa/yanit anlasilmiyorsa None hatirlanir.
        """
        if self._sinif_bilgisi is _SORULMADI:
            try:
                yanit = self._gonder({"method": "getSystemConfig",
                                      "params": {}})
            except RuntimeError:
                yanit = None
            sonuc = yanit.get("result") if isinstance(yanit, dict) else None
            self._sinif_bilgisi = _sinif_coz(
                sonuc.get("moduleName") if isinstance(sonuc, dict) else None)
        return self._sinif_bilgisi

    def ac(self):
        self._gonder({"method": "setState", "params": {"state": True}})

    def kapat(self):
        self._gonder({"method": "setState", "params": {"state": False}})

    def parlaklik(self, deger):
        """Parlakligi ayarlar (10-100); kapaliysa acar."""
        self._ayarla(dimming=isik.sinirla(deger, EN_AZ_PARLAKLIK, 100,
                                          "parlaklik"))

    def parlaklik_kis(self):
        """Parlakligi bir adim (20 puan) kisar; kapali isiga dokunmaz."""
        isik.adim_at(self, -1, EN_AZ_PARLAKLIK)

    def parlaklik_yukselt(self):
        """Parlakligi bir adim (20 puan) yukseltir; kapali isigi yalniz acar."""
        isik.adim_at(self, +1, EN_AZ_PARLAKLIK)

    def renk(self, deger):
        """Rengi ayarlar: "#rrggbb" (yalniz ton; parlaklik ayri). Kapaliysa acar."""
        r, g, b = isik.renk_coz(deger)
        sinif = self._sinif()
        if sinif in ("TW", "DW"):
            raise isik.DesteklenmiyorHatasi(
                "bu WiZ ampul renk desteklemiyor (yalniz beyaz, sinif %s)"
                % sinif)
        self._ayarla(r=r, g=g, b=b)

    def renk_sicakligi(self, deger):
        """Beyazin tonunu ayarlar: Kelvin, 2200 (sicak) - 6500 (soguk). Kapaliysa acar."""
        kelvin = isik.sinirla(deger, KELVIN_ARALIGI[0], KELVIN_ARALIGI[1],
                              "renk sicakligi")
        if self._sinif() == "DW":
            raise isik.DesteklenmiyorHatasi(
                "bu WiZ ampul renk sicakligi desteklemiyor (yalniz "
                "kisilabilir beyaz)")
        self._ayarla(temp=kelvin)

    def durum(self):
        yanit = self._gonder({"method": "getPilot", "params": {}})
        sonuc = yanit.get("result", {})
        renk = None
        try:
            renk = isik.hex_yaz(*isik.ton(tuple(sonuc[k] for k in "rgb")))
        except (KeyError, TypeError, ValueError):
            pass  # renk modunda degil (beyaz/sahne) ya da r=g=b=0
        sicaklik = sonuc.get("temp")
        if not isinstance(sicaklik, (int, float)) or sicaklik <= 0:
            sicaklik = None
        return {"acik": bool(sonuc.get("state")),
                "parlaklik": sonuc.get("dimming"),
                "renk": renk,
                "renk_sicakligi": int(sicaklik) if sicaklik else None}

    def saglik(self):
        self.durum()  # ulasamazsa OSError/timeout yukari cikar
