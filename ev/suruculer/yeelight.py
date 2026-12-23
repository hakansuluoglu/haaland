r"""Yeelight surucusu — yerel TCP (LAN Control acik olmali).

55443/tcp'ye \r\n sonlu JSON satirlari yazilir. "smooth"/300ms gecisler
ampulun ani parlamasini engeller (goze daha yumusak).

Eylemler ev/isik.py'deki ortak isik sozlesmesidir. Yeelight set_bright /
set_rgb / set_ct_abx komutlarini yalniz ampul ACIKKEN kabul eder; bu yuzden
parlaklik / renk / renk sicakligi once set_power "on" yollar, sonra asil
komutu — ikisi AYNI TCP baglantisinda (_tek_baglanti), baglanti basina bir
kez beklenerek. Ampul durum degisince acik baglantilara "props" bildirimi
de yazar; yanit okunurken bu satirlar atlanir, komutun kendi "id"si beklenir.

Kaynak: Yeelight WiFi Light Inter-Operation Specification (resmi PDF,
yeelight.com/download/Yeelight_Inter-Operation_Spec.pdf):
  set_rgb     [r*65536+g*256+b, effect, duration]   yalniz acikken
  set_ct_abx  [Kelvin 1700-6500, effect, duration]  yalniz acikken
  set_bright  [1-100, effect, duration]             yalniz acikken
  get_prop    taninmayan ozellik icin "" doner; tum degerler metindir
  color_mode  1 = rgb, 2 = renk sicakligi, 3 = hsv
  desteklenmeyen komut: {"error": {"code": -1, "message": "unsupported method"}}
  bildirim: {"method": "props", "params": {...}} ("id" yok)
  kota: baglanti basina dakikada 60 komut

⚠️ Gercek ampulde yalniz set_power (ac/kapat) ve iki ozellikli get_prop
denendi. DENENMEYENLER, bakilacak sirayla:
  1. Ayni baglantida art arda iki komut (set_power + asil komut). colorb
     baglantidan hemen sonraki satiri yutuyordu; ikinci komut ilkinin
     yaniti okunduktan sonra yazilir ama aralarinda ek bekleme yok.
  2. Yanitin "id" ile eslenmesi: ampul id'yi geri yazmazsa da yanit kabul
     edilir, BASKA bir id yazarsa atlanir (zaman asimina kadar beklenir).
  3. set_rgb / set_ct_abx'in kendisi ve 7 ozellikli get_prop.
  4. Model aralik farki: 1700-6500 K belgedeki genel aralik; model daha dar
     ise ampul reddeder ("yeelight hata: ..." gorunur).
"""
import colorsys
import contextlib
import json
import socket
import threading
import time

from ev import isik
from ev.surucu import Surucu, kaydet

PORT = 55443
ZAMANASIMI_SN = 3.0
BAGLANTI_BEKLEME_SN = 0.3
GECIS = ["smooth", 300]
KELVIN_ARALIGI = (1700, 6500)
# Bir yanit beklenirken en cok kac ilgisiz satir (bildirim) atlanir.
ATLANACAK_SATIR = 20
DURUM_OZELLIKLERI = ["power", "bright", "color_mode", "ct", "rgb", "hue",
                     "sat"]


def _yanit_kontrol(yanit):
    """Cihazin dondurdugu hatayi exception'a cevirir.

    Yeelight hatada "result" yerine "error" doner; sessizce yutulursa
    arizali ampul kapali ampulden ayirt edilemez ve saglik() patlamaz.
    """
    if isinstance(yanit, dict) and "error" in yanit:
        raise RuntimeError("yeelight hata: %s" % (yanit["error"],))
    return yanit


def _desteklenmiyor_mu(hata):
    metin = str(hata).lower()
    return "unsupported" in metin or "not support" in metin


def _tam(deger):
    """Ampulun metin degerini tam sayiya cevirir; bos/bozuksa None."""
    try:
        return int(deger)
    except (TypeError, ValueError):
        return None


class _Baglanti:
    """Tek TCP baglantisi: baglaninca bir kez bekler, komutlari sirayla
    (her biri kendi id'siyle) yazar ve o komutun yanitini okur."""

    def __init__(self, adres):
        self._soket = socket.create_connection((adres, PORT),
                                               timeout=ZAMANASIMI_SN)
        try:
            # Bazi ampuller (colorb, fw 10) baglantidan hemen sonra gelen
            # satiri yutuyor ve hic cevap vermiyor; canli olcum: 0 sn ->
            # zaman asimi, 0.2 sn -> cevap. Pay birakildi.
            time.sleep(BAGLANTI_BEKLEME_SN)
            self._dosya = self._soket.makefile("rb")
        except BaseException:
            self._soket.close()
            raise
        self._id = 0

    def istek(self, metot, params):
        self._id += 1
        istek = {"id": self._id, "method": metot, "params": params}
        self._soket.sendall((json.dumps(istek) + "\r\n").encode("utf-8"))
        for _ in range(ATLANACAK_SATIR):
            satir = self._dosya.readline()
            if not satir:
                raise OSError("yeelight baglantiyi yanit vermeden kapatti")
            try:
                yanit = json.loads(satir.decode("utf-8"))
            except ValueError:
                continue
            if not isinstance(yanit, dict) or not (
                    "result" in yanit or "error" in yanit):
                continue  # "props" bildirimi: durum degisti haberi
            if yanit.get("id", self._id) != self._id:
                continue  # baska bir komutun gecikmis yaniti
            return _yanit_kontrol(yanit)
        raise OSError("yeelight: %s komutunun yaniti gelmedi" % metot)

    def kapat(self):
        try:
            self._dosya.close()
        finally:
            self._soket.close()


@kaydet("yeelight")
class YeelightSurucu(Surucu):
    EYLEM_BILGI = {
        "renk_sicakligi": {"en_az": KELVIN_ARALIGI[0],
                           "en_cok": KELVIN_ARALIGI[1]},
    }

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        # Sunucu cok is parcacikli (panel yoklamasi + eylem ayni anda):
        # acik tutulan baglanti is parcacigina ozeldir.
        self._yerel = threading.local()
        self._yapamaz = set()  # ampulun "unsupported" dedigi eylemler

    def _gonder(self, metot, params):
        """Tek TCP istek/yanit. Testler bu metodu sahteler.

        _tek_baglanti() icindeyse ayni baglantiyi kullanir (ilk komutta
        acilir); degilse baglanir, sorar, kapatir.
        """
        if getattr(self._yerel, "tut", False):
            if self._yerel.baglanti is None:
                self._yerel.baglanti = _Baglanti(self.cihaz["adres"])
            return self._yerel.baglanti.istek(metot, params)
        baglanti = _Baglanti(self.cihaz["adres"])
        try:
            return baglanti.istek(metot, params)
        finally:
            baglanti.kapat()

    @contextlib.contextmanager
    def _tek_baglanti(self):
        """Icindeki _gonder cagrilari tek TCP baglantisini paylasir.

        Kendisi aga cikmaz (baglanti ilk gercek _gonder'de acilir); _gonder'i
        sahteleyen testler/onizleme icin etkisizdir.
        """
        if getattr(self._yerel, "tut", False):  # ic ice: distaki yonetir
            yield
            return
        self._yerel.tut, self._yerel.baglanti = True, None
        try:
            yield
        finally:
            baglanti = self._yerel.baglanti
            self._yerel.tut, self._yerel.baglanti = False, None
            if baglanti is not None:
                baglanti.kapat()

    def _acik_ayarla(self, eylem, metot, params):
        """Once acar, sonra ayarlar — ikisi tek baglantida.

        Ampul komutu desteklemiyorsa (beyaz ampulde set_rgb) Turkce
        DesteklenmiyorHatasi; bunu ogrendikten sonra ampulu bir daha
        acmadan reddeder.
        """
        if eylem in self._yapamaz:
            raise isik.DesteklenmiyorHatasi(
                "bu Yeelight ampul %s desteklemiyor" % eylem)
        with self._tek_baglanti():
            self._gonder("set_power", ["on"] + GECIS)
            try:
                self._gonder(metot, params + GECIS)
            except RuntimeError as hata:
                if not _desteklenmiyor_mu(hata):
                    raise
                self._yapamaz.add(eylem)
                raise isik.DesteklenmiyorHatasi(
                    "bu Yeelight ampul %s desteklemiyor (%s)"
                    % (eylem, hata)) from hata

    def ac(self):
        self._gonder("set_power", ["on"] + GECIS)

    def kapat(self):
        self._gonder("set_power", ["off"] + GECIS)

    def parlaklik(self, deger):
        """Parlakligi ayarlar (1-100); kapaliysa acar."""
        deger = isik.sinirla(deger, 1, 100, "parlaklik")
        self._acik_ayarla("parlaklik", "set_bright", [deger])

    def parlaklik_kis(self):
        """Parlakligi bir adim (20 puan) kisar; kapali isiga dokunmaz."""
        with self._tek_baglanti():
            isik.adim_at(self, -1)

    def parlaklik_yukselt(self):
        """Parlakligi bir adim (20 puan) yukseltir; kapali isigi yalniz acar."""
        with self._tek_baglanti():
            isik.adim_at(self, +1)

    def renk(self, deger):
        """Rengi ayarlar: "#rrggbb" (yalniz ton; parlaklik ayri). Kapaliysa acar."""
        r, g, b = isik.renk_coz(deger)
        self._acik_ayarla("renk", "set_rgb", [r * 65536 + g * 256 + b])

    def renk_sicakligi(self, deger):
        """Beyazin tonunu ayarlar: Kelvin, 1700 (sicak) - 6500 (soguk). Kapaliysa acar."""
        kelvin = isik.sinirla(deger, KELVIN_ARALIGI[0], KELVIN_ARALIGI[1],
                              "renk sicakligi")
        self._acik_ayarla("renk sicakligi", "set_ct_abx", [kelvin])

    def durum(self):
        yanit = self._gonder("get_prop", DURUM_OZELLIKLERI)
        sonuc = list(yanit.get("result") or [])
        sonuc += [None] * (len(DURUM_OZELLIKLERI) - len(sonuc))
        guc, parlaklik, mod, sicaklik, rgb, ton, doygunluk = sonuc[:7]
        mod, rgb = _tam(mod), _tam(rgb)
        renk = renk_sicakligi = None
        if mod == 1 and rgb:
            renk = isik.hex_yaz(*isik.ton((rgb >> 16 & 255, rgb >> 8 & 255,
                                           rgb & 255)))
        elif mod == 2:
            renk_sicakligi = _tam(sicaklik)
        elif mod == 3 and _tam(ton) is not None and _tam(doygunluk) is not None:
            renk = isik.hex_yaz(*(k * 255 for k in colorsys.hsv_to_rgb(
                _tam(ton) % 360 / 360, min(100, _tam(doygunluk)) / 100, 1)))
        return {"acik": guc == "on",
                "parlaklik": _tam(parlaklik),
                "renk": renk,
                "renk_sicakligi": renk_sicakligi}

    def saglik(self):
        self.durum()  # ulasamazsa OSError/timeout yukari cikar
