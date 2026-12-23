"""Xiaomi kamera surucusu — AYARLAR (ac/kapat, gece gorusu, gosterge isigi,
hareket algilama). Ayarlar Xiaomi BULUTU uzerinden (kayitli oturumla,
ev/xiaomi_bulut.py); "kamera agda mi" sorusu yerel miIO selamiyla.

Neden bulut: bu model yerel agda MIoT komutlarina CEVAP VERMIYOR. Gercek
kamerada token'la miIO.info cevaplandi, get_properties ise
hic cevap almadi. Ayni ozellikler buluttan okundu. Goruntu de zaten her
baglantida buluttan anahtar istiyor; yani internet bu kameranin on kosulu.

GORUNTU bu surucude DEGIL: goruntu/ses ev/kamera.py'deki gecit (go2rtc)
uzerinden gelir. Bu surucu go2rtc baslatmaz.

cihazlar.json kaydi (bkz. ev/README.md "Kamera"):
  surucu     "xiaomi_kamera"
  adres      kameranin IP'si (modemden sabit IP ver) — saglik selami ve
             goruntu icin
  model      "chuangmi.camera.061a03" (ZORUNLU; tabloda — MODELLER —
             olmayan modele hicbir sey yazilmaz)
  did        Xiaomi cihaz kimligi (token aracinin listesinde)
  bolge      Xiaomi sunucu bolgesi ("sg", "de", ...)
  ozel       true -> kayit genel listeye girmez (ev/kamera.py ozel_ayir)
  token_adi  (bu surucu KULLANMIYOR: yerel miIO token'i; ileride yerel bir
             yol bulunursa diye kayitta kalabilir)
  did/bolge eksikse surucu yine kurulur (ev servisi acilista durmaz);
  ayar eylemleri Turkce nedenle reddedilir.

Oturum: `python -m ev.arac.xiaomi_token` aracinin gizli.json'a yazdigi
xiaomi_oturum. Her cagrida dosyadan TAZE okunur (arac yeniden calistirilinca
servisi yeniden baslatmak gerekmez). Oturum dusmusse surucu "Xiaomi girişi
düşmüş — aracı yeniden çalıştır" der ve AYNI oturumla buluta bir daha
gitmez (her yoklamada reddedilecek istek yollamamak icin); arac yeni oturum
yazinca kendiliginden duzelir. Surucu giris yapmaz/yenilemez.

Eylemler: ac, kapat (kapali = "uyku": mercek kapanir, yayin vermez),
gece_gorusu(otomatik/acik/kapali), gosterge(ac/kapat),
hareket_algilama(ac/kapat), don(sol/sag/yukari/asagi — HENUZ YOK), durum,
saglik. durum() -> {"acik", "gece_gorusu", "gosterge", "hareket_algilama"};
cihazin okuyamadigi alan None. Yoklama seyrek olmali (bulut): panel_bilgi
YAVAS_SURUCULER.

--- kimlikler ve kaynagi ---
Resmi tanim, model adiyla bulundu:
https://miot-spec.org/miot-spec-v2/instance?type=urn:miot-spec-v2:device:camera:0000A01C:chuangmi-061a03:1
  2.1  camera-control / on              bool                    -> ac, kapat
  2.3  camera-control / night-shot      0 On, 1 Off, 2 Auto     -> gece_gorusu
  3.1  indicator-light / on             bool                    -> gosterge
  5.1  motion-detection / motion-detection  bool          -> hareket_algilama
[D] OKUMA: bu dort kimlik gercek kamerada buluttan okundu (kod 0).
[V] YAZMA: hicbiri gercek kamerada denenmedi (tanimda "write" erisimi var).
Tanimda motor/yon servisi ya da eylemi YOK (servisler: 1 device-information,
2 camera-control, 3 indicator-light, 4 memory-card-management, 5
motion-detection, 6 speaker, 8 ai-detection, 9 p2p-stream, 10
camera-fav-area, 11 cruise, 13 smart-care, 14/15 Google/Alexa yayini).
Dondurme icin bilinen yollar ve neden yapilmadigi: ev/README.md "Kamera".

saglik() yalniz miIO selami yollar (UDP 54321): token istemez, internet
istemez, komut gondermez, kamera uykudayken de cevap alir (uykuda != bozuk).
[D] kamera selama cevap veriyor.
"""
import threading

from ev import xiaomi_bulut as bulut
from ev.surucu import Surucu, kaydet
from ev.suruculer import miio

_GECE = {"otomatik": 2, "acik": 0, "kapali": 1}
_GECE_ETIKETLERI = {"otomatik": "Otomatik", "acik": "Açık", "kapali": "Kapalı"}
_GECE_ESANLAMLARI = {"auto": "otomatik", "oto": "otomatik", "ac": "acik",
                     "on": "acik", "kapat": "kapali", "off": "kapali"}
YONLER = ("sol", "sag", "yukari", "asagi")

# ozellikler: ad -> (siid, piid). Tam model adiyla eslesir; "benzer" ada
# gore tahmin yok (ayni kimlik baska modelde baska anlama gelebilir).
MODELLER = {
    "chuangmi.camera.061a03": {
        "ad": "Xiaomi Smart Camera C500 Pro",
        "ozellikler": {"guc": (2, 1), "gece_gorusu": (2, 3),
                       "gosterge": (3, 1), "hareket_algilama": (5, 1)},
        "gece": _GECE,
    },
}


class Desteklenmiyor(miio.MiioHatasi):
    """Kameranin bu ozelligi icin henuz bir yol yok (cihaza gidilmez)."""


def oturum_oku():
    """Kayitli Xiaomi oturumu (gizli.json'dan taze) -> Giris | None."""
    from ev.arac import xiaomi_token
    return xiaomi_token.oturum_oku()


def _tabloda_yok(model):
    return ("xiaomi_kamera: %s modeli tabloda yok — "
            "ev/suruculer/xiaomi_kamera.py MODELLER'e bu modelin satırı "
            "eklenmeli (kimlikler resmi tanımından alınır)" % model)


def _mantik_ya_da_yok(deger):
    return deger if isinstance(deger, bool) else None


@kaydet("xiaomi_kamera")
class XiaomiKamera(miio.MiioTasima):
    _CIHAZ = "kamera"
    _ULASILAMADI = ("kameraya ulaşılamadı — fişi takılı ve Wi-Fi'a bağlı "
                    "mı? (adresi değişmiş de olabilir)")

    def __init__(self, cihaz, gizli):
        # MiioTasima.__init__ token ister; bu surucu tasimadan yalniz
        # token'siz selami (_merhaba) kullanir. O yuzden ust sinifin
        # kurucusu cagrilmaz.
        Surucu.__init__(self, cihaz, gizli)
        if not cihaz.get("adres"):
            raise ValueError("kamera icin adres gerekli")
        model = cihaz.get("model")
        if not model:
            raise ValueError("kamera icin model gerekli")
        if model not in MODELLER:
            raise ValueError(_tabloda_yok(model))
        self._satir = MODELLER[model]
        self._kilit = threading.Lock()
        self._dusmus = None     # reddedilen oturumun servis_token'i
        self._yazinca = None    # goruntu gecidi dinler (bkz. _yazinca_bagla)

    def _yazinca_bagla(self, islev):
        """islev(ad, deger): her BASARILI ayar yazisindan sonra cagrilir.
        Goruntu gecidi (ev/kamera.py) baglar: kamera hangi yoldan kapatilirsa
        kapatilsin (kart, rutin, sesli komut) acik yayin da kapansin."""
        self._yazinca = islev

    # --- bulut ---

    def _bulut(self, islev, *parametreler):
        """Bulut cagrisi, tek deneme. Oturum reddedilirse ayni oturumla bir
        daha gidilmez (arac yeni oturum yazana kadar)."""
        bolge, did = self.cihaz.get("bolge"), self.cihaz.get("did")
        if not bolge or not did:
            raise bulut.BulutHatasi(
                "kameranın kaydında did ve bolge yok — `%s` listesindeki "
                "değerleri kayda ekle" % miio.TOKEN_KOMUTU)
        with self._kilit:
            giris = oturum_oku()
            if giris is None:
                raise bulut.GirisDusmus(bulut.GIRIS_YOK)
            if self._dusmus is not None and (
                    self._dusmus == giris.servis_token):
                raise bulut.GirisDusmus()
            try:
                return islev(giris, bolge, did, *parametreler)
            except bulut.GirisDusmus:
                self._dusmus = giris.servis_token
                raise

    def _yaz(self, ad, deger):
        siid, piid = self._satir["ozellikler"][ad]
        self._bulut(bulut.ozellik_yaz, siid, piid, deger)
        if self._yazinca is not None:
            try:
                self._yazinca(ad, deger)
            except Exception:       # dinleyicinin hatasi eylemi bozmaz
                pass

    def _oku(self):
        """{ad: deger}; cihazin okuyamadigi (kod != 0) alan None."""
        ozellikler = self._satir["ozellikler"]
        degerler = self._bulut(bulut.ozellik_oku, list(ozellikler.values()))
        return {ad: degerler.get(kimlik)
                for ad, kimlik in ozellikler.items()}

    # --- eylemler (alt cizgisiz her metot disaridan cagrilabilir) ---

    def ac(self):
        """uykudan cikarir: mercek acilir, goruntu alinabilir"""
        self._yaz("guc", True)

    def kapat(self):
        """uyutur: mercek kapanir, goruntu ve ses durur"""
        self._yaz("guc", False)

    def gece_gorusu(self, deger):
        """kizilotesi gece gorusu: otomatik / acik / kapali"""
        tablo = self._satir["gece"]
        ad = miio._sade(deger)
        ad = _GECE_ESANLAMLARI.get(ad, ad)
        if ad not in tablo:
            raise ValueError("gece görüşü %r olamaz; seçenekler: %s"
                             % (str(deger)[:20], ", ".join(tablo)))
        self._yaz("gece_gorusu", tablo[ad])

    def gosterge(self, deger):
        """kameranin ustundeki durum isigi: ac / kapat"""
        self._yaz("gosterge", miio._mantik(deger, "gösterge ışığı"))

    def hareket_algilama(self, deger):
        """hareket algilayinca Xiaomi Home'a bildirim: ac / kapat"""
        self._yaz("hareket_algilama",
                  miio._mantik(deger, "hareket algılama"))

    def don(self, deger):
        """kafayi dondurur: sol / sag / yukari / asagi (henuz yok)"""
        raise Desteklenmiyor(
            "kamerayı döndürme henüz desteklenmiyor (bu modelin resmi "
            "ayarlarında motor komutu yok; yön Xiaomi Home'dan değiştirilir)")

    def durum(self):
        d = self._oku()
        if not isinstance(d.get("guc"), bool):
            raise bulut.BulutHatasi("kamera durumunu bildirmedi")
        tablo = self._satir["gece"]
        return {"acik": d["guc"],
                "gece_gorusu": (None if d["gece_gorusu"] is None
                                else miio._adlandir(tablo, d["gece_gorusu"])),
                "gosterge": _mantik_ya_da_yok(d["gosterge"]),
                "hareket_algilama": _mantik_ya_da_yok(d["hareket_algilama"])}

    def saglik(self):
        # Yalniz selam: token, internet, oturum istemez; komut yollamaz;
        # kamera uykudayken de gecer.
        self._merhaba()

    # --- panel ---

    EYLEM_BILGI = {
        "ac": {"etiket": "Aç (uyandır)"},
        "kapat": {"etiket": "Kapat (uyut)"},
        "gece_gorusu": {"etiket": "Gece görüşü", "tip": "secenek",
                        "grup": "diger", "durum_alani": "gece_gorusu",
                        "oneriler": [(_GECE_ETIKETLERI[ad], ad)
                                     for ad in _GECE]},
        "gosterge": {"etiket": "Gösterge ışığı", "tip": "secenek",
                     "grup": "diger", "durum_alani": "gosterge",
                     "oneriler": [("Aç", "ac"), ("Kapat", "kapat")]},
        "hareket_algilama": {"etiket": "Hareket algılama", "tip": "secenek",
                             "grup": "diger",
                             "durum_alani": "hareket_algilama",
                             "oneriler": [("Aç", "ac"), ("Kapat", "kapat")]},
        "don": {"etiket": "Yön", "tip": "secenek", "grup": "diger",
                "desteklenmiyor": True,
                "oneriler": [("◀", "sol"), ("▶", "sag"), ("▲", "yukari"),
                             ("▼", "asagi")]},
    }
