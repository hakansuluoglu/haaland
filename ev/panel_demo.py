"""Paneli SAHTE cihazlarla acar — gercek hicbir cihaza dokunmaz.

    python3 -m ev.panel_demo                  # depo kokunden; http://127.0.0.1:8780
    python3 -m ev.panel_demo --salon KLASOR   # kendi kroki cizimini dene
                                              # (ev/<oda>/: kendi oda adiyla)

Ne ise yarar: cihaz bagli olmadan (ilk kurulumdan once, ya da gece herkes
uyurken) panelin nasil gorunecegine bakmak ve denemek; README'deki ekran
goruntuleri de buradan alinir. Gercek surucu siniflari kullanilir
(wiz, yeelight, webos, cast, samsung_klima, miio, dreame, xiaomi_kamera),
yalniz aga cikan dikis noktalari (_gonder, _tv, _uyandir, _istek, _kanal,
_ozellikleri_oku, _oku / _yaz) bellekteki sahte cihaza baglanir; boylece eylem listesi, secenekler ve durum
alanlari gercek surucununkiyle aynidir. Kullanicinin hicbir dosyasi
(cihazlar.json, gizli.json, rutinler.json, odalar.json) OKUNMAZ: odalarin
gorunen adlari depodaki ev/odalar.ornek.json'dan gelir. Saglik dongusu
baslatilmaz, hicbir dosyaya yazilmaz (rutinler gecici klasore). Her zaman
yalniz 127.0.0.1'i dinler (EV_HOST'a bakmaz).

Sahte ev (uydurma, dort oda): salon (bes lamba — biri fisi cekilmis —, TV,
soundbar, klima, hava temizleyici, `ozel` isaretli kamera); krokisi olmayan
uc oda: mutfak (robot supurge — bulut cihazi: adresi yok —, kahve makinesi:
gercek homeconnect_yerel surucusu, bellekteki makine; asagida, ve sayfanin
tanimadigi turde bir cihaz: cay makinesi, genel kutucuk + her denetim tipi),
yatak odasi (gece lambasi, ikinci hava temizleyici), calisma odasi (masa
lambasi ve hicbir eylemi calismayan bir tavan isigi). Salon cihazlarinin
"kroki" alani ornek cizimdeki kimliklere baglanir: kimi ayni adla
(`sari_lamba`), kimi farkli adla (`renkli_lamba` -> cizimde `hue_iris`);
cizimdeki `oyun_konsolu`nun kaydi yok ("henuz bagli degil"), kayittaki
kameranin cizimde isareti yok.

Kamera: /kamera yollarina SUNUCUNUN ve ev/kamera.py'nin kendi kodu cevap
verir (ozet, durumlar, yetki, 404 / 503); sahte olan goruntu gecidi (go2rtc
yok, Xiaomi'ye baglanti yok) ve ayarlarin bellekteki hali. Tek kare her
zaman ayni CIZILMIS ornek resimdir (ev/tests/veri/kamera-ornek.jpg); canli
yayin YOKTUR (canli.m3u8 "onizleme" hatasi verir, sayfa tek kareye duser).
Anons hicbir ses cikarmaz.

Salon krokisi: depodaki ornek tarif (ev/salon/salon-kroki-cihazlar.ornek.json,
uydurma L bicimli salon; README'deki ekran goruntulerinin odasi). Acilista
gercek ciziciyle (ev.arac.kroki_ciz) gecici klasore bir kez cizilir; tarif
cizilemezse testlerin kucuk cizimi (ev/tests/veri/salon). --salon KLASOR
ile kendi cizim klasorun (kroki_ciz'in yazdigi <oda>-cihazlar.json +
<oda>-plan.svg; orn. ev/misafir_odasi) sahte cihazlara karsi denenir ve kendi
odasinin adiyla gorunur (salon o zaman krokisiz kalir). Odanin cihazlarini
onizleme bilmez: isaretler "henuz bagli degil" gorunur.

SUNUCUNUN KENDI KODU cevap verir: /saglik, /onar, ev agi denetimi (503,
atlanan rutin adimlari, 403), erisim duzeyleri ve izin listesi gercek
ev/sunucu.py yollarindan gecer; sahte olan yalniz onlarin altindaki
dikislerdir (SahteOnarici, SahteEvAgi, bellekteki erisim.Erisim).

"Cihazlari kontrol et": ilk tur birkac saniye surer, fisi cekilmis salon
lambasini (sari lamba) "baska adreste bulur" (adresler 192.0.2.x, belgeleme araligi) ve
lamba calismaya baslar; diger kopuk isik bulunamaz.

Ortam ayarlari (hepsi istege bagli):
    EV_DEMO_PORT    kapi (varsayilan 8780; 8758 dinleyicinin muzik kumandasidir)
    EV_DEMO_ONAR    sahte (varsayilan) | yok: ESKI sunucu gibi — /onar ve
                    /erisim 404, /saglik yalniz {kopuk, hata}
    EV_DEMO_DUZEY   yonetici (varsayilan) | izinli | misafir — sayfayi acan
                    kim sayilsin (misafir `ozel` kamerayi hic almaz; /kamera
                    ona olmayan bir yol gibi 404)
    EV_DEMO_KILIT   1: kilit kipi (misafire her yol 403)
    EV_DEMO_EV_AGI  evde (varsayilan) | baska_ag | ag_yok | okunamadi |
                    ogrenilmedi | yok (denetim hic yok: ev_agi null)

Calisirken degistirmek icin (yalniz onizlemede var, gercek sunucuda YOK):
    POST /demo  {"ev_agi": "baska_ag", "duzey": "misafir", "kilit": true,
                 "yabanci": true, "supurge": {"durum": 4, "hata": 12},
                 "kamera": "kapali", "kahve": "hazirlaniyor",
                 "kahve_uzak": true, "tv": "kapali",
                 "klima": {"kopuk": true, "gecikme": 0,
                           "dis_sicaklik": false, "oda": 26.5}}
`tv`: acik | kapali | eslesme_yok (ulasilamayan TV: anahtar reddi). Kapali
TV "ac" / uygulama dokunusuyla ~2 sn'de acilir. Yanitta `tv`: sahte TV'nin
hali (imlec konumu, tik / kaydirma sayisi, son tuslar, yazilan metin,
ekrandaki uygulama) — dokunmatik yuzey gercekten gidiyor mu diye bakmak icin.
TV logolari onizlemede URETILMIS duz renkli karelerdir (marka logosu yok;
Smart IPTV bilerek logosuz: sayfa bas harf gosterir), gecici klasorde tutulur.
`yabanci`: istek baska bir cihazdan gelmis sayilir (evde degilken 403).
`supurge`: ham "durum" / "hata" / "pil"; ayrica "yarim": 1 (paspas yikama
dunden beri yarim: durum 21, istasyon 4, gorev 32), "inat": 1 (Gorevi bitir
yarim yikamayi kapatmaz — iptalin durust cumlesi gorunsun), "harita": 0
(robot harita vermez: oda karolari), "baglanti": 0 (Dreame'e ulasilamaz:
son harita soluk). Sahte supurgenin haritasi testlerin SENTETIK evi
(tests/dreame_sahte.sentetik_cerceve); temizlikte robot izde ilerler.
`kahve`: uyku | isiniyor | hazir | hazirlaniyor | uyari | elle |
uzaktan_kapali | baglanti_yok — bellekteki kahve makinesini o hale sokar
(hazirlaniyor: Sabah ~13 sn'de biter; isiniyor 30 sn surer). Ilk hal
EV_DEMO_KAHVE (vars. uyku). `kahve_uzak`: kahve baslatma istegi ev agi
disindan (Tailscale) gelmis sayilir: 403.
`klima`: kopuk (ulasilamayan klima), gecikme (yazma kac sn gec okunur;
gercek cihaz gibi varsayilan 3), dis_sicaklik (false: disari sicakligi
yok), oda (odanin sicakligi). "N dakika sonra kapat" dongusu bellekte calisir (dosya yazmaz).
`kamera`: hazir | kapali | internet_yok | giris_dusmus | ulasilamiyor |
kurulmamis | bilinmiyor (GET /kamera'nin `durum`u). Yanitta
`kamera_istekleri`: kare / canli / anons / durdur kac kez istendi.
"""
import argparse
import datetime
import json
import os
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

from ev import (ag as ag_, erisim as erisim_, evagi, gunes, kamera as kamera_,
                kroki as kroki_, mod as mod_, saglik, sunucu, supurge_harita,
                xiaomi_bulut)
from ev import surucu as surucu_
from ev.surucu import Surucu
from ev.suruculer import (cast, dreame, dreame_harita, dreamehome,
                          kahve_yerel, miio, samsung_klima, webos, wiz,
                          xiaomi_kamera, yeelight)
# sahte supurgenin baslangic degerleri: testlerin gercek dokumden gelen sahtesi
from ev.tests import dreame_sahte

PORT = int(os.environ.get("EV_DEMO_PORT", "8780"))
# testlerin kucuk cizimi: ornek tarif cizilemezse salonun krokisi
ORNEK_SALON = Path(__file__).resolve().parent / "tests" / "veri" / "salon"
ORNEK_KARE = ORNEK_SALON.parent / "kamera-ornek.jpg"    # cizilmis oda resmi
# varsayilan salon krokisi: depodaki ornek tarif (README goruntulerinin odasi)
ORNEK_TARIF = (Path(__file__).resolve().parent / "salon"
               / "salon-kroki-cihazlar.ornek.json")
_ORNEK_KROKI = []      # surecte bir kez cizilen klasor (kur() cok kez cagrilir)


def ornek_kroki():
    """Ornek salon tarifini (ORNEK_TARIF) gercek ciziciyle
    (ev.arac.kroki_ciz, yalniz standart kutuphane) gecici klasore bir kez
    cizer -> klasor (salon-plan.svg + salon-cihazlar.json). Tarif yoksa /
    cizilemezse testlerin kucuk cizimi (ORNEK_SALON)."""
    if not _ORNEK_KROKI:
        from ev.arac import kroki_ciz
        try:
            sonuc = kroki_ciz.uret(json.loads(
                ORNEK_TARIF.read_text(encoding="utf-8")))
            klasor = Path(tempfile.mkdtemp(prefix="onizleme-kroki-"))
            kroki_ciz.dosyalari_yaz(sonuc, klasor, "salon")
        except (OSError, ValueError, kroki_ciz.TarifHatasi) as hata:
            print("onizleme: ornek kroki cizilemedi (%s); testlerin cizimi "
                  "gosterilir" % type(hata).__name__)
            klasor = ORNEK_SALON
        _ORNEK_KROKI.append(klasor)
    return _ORNEK_KROKI[0]


def kroki_odasi(klasor):
    """--salon KLASOR: klasordeki cizimin oda kimligi (<oda>-cihazlar.json
    + <oda>-plan.svg, ev.arac.kroki_ciz'in yazdigi). Tek oda bulunursa o
    — onizleme cizimi o odanin adiyla gosterir —, yoksa ya da birden coksa
    "salon"."""
    ek = "-cihazlar.json"
    try:
        adaylar = sorted(p.name[:-len(ek)] for p in Path(klasor).glob("*" + ek))
    except OSError:
        return "salon"
    adaylar = [a for a in adaylar if kroki_._ODA_KIMLIGI.match(a)
               and (Path(klasor) / (a + "-plan.svg")).is_file()]
    return adaylar[0] if len(adaylar) == 1 else "salon"


class SahteWiz(wiz.WizSurucu):
    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        self._hal = {"state": True, "dimming": 70, "temp": 2700}
        self._hal.update(cihaz.get("_sahte_hal") or {})

    def _gonder(self, mesaj):
        params = mesaj.get("params", {})
        if mesaj["method"] == "getPilot":
            return {"result": dict(self._hal)}
        if mesaj["method"] == "getSystemConfig":
            return {"result": {"moduleName": "ESP01_SHRGB_03"}}
        if "temp" in params:          # ampul ya beyaz ya renk modundadir
            for k in "rgb":
                self._hal.pop(k, None)
        if "r" in params:
            self._hal.pop("temp", None)
        self._hal.update(params)
        return {"result": {"success": True}}


class SahteYeelight(yeelight.YeelightSurucu):
    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        self._hal = {"power": "on", "bright": 18, "color_mode": 2,
                     "ct": 2700, "rgb": 0}
        self._hal.update(cihaz.get("_sahte_hal") or {})

    def _gonder(self, metot, params):
        if metot == "get_prop":
            return {"result": [str(self._hal.get(ad, "")) if ad in
                               ("power",) else self._hal.get(ad)
                               for ad in params]}
        if metot == "set_power":
            self._hal["power"] = params[0]
        elif metot == "set_bright":
            self._hal["bright"] = params[0]
        elif metot == "set_ct_abx":
            self._hal.update(color_mode=2, ct=params[0])
        elif metot == "set_rgb":
            self._hal.update(color_mode=1, rgb=params[0])
        return {"result": ["ok"]}


class SahteKopukIsik(SahteYeelight):
    """Fisi cekilmis LAMBA: gercek isik eylemleri listelenir (grup komutu
    ona da gider), hepsi zaman asimina duser. Sahte onarim "baska adreste
    bulunca" (`fis = True`) siradan bir lamba gibi calisir."""

    fis = False

    def _gonder(self, metot, params):
        if not self.fis:
            raise OSError("zaman asimi: cihaz cevap vermiyor")
        return super()._gonder(metot, params)


def _yer_tutucu_png(renk, boy=64):
    """Uretilmis duz renkli kare logo (PNG; marka logosu DEGIL): koseden
    koseye acik bir serit. Gercek TV logolarinin yerine onizlemede."""
    import struct
    import zlib
    r, g, b = renk
    satirlar = []
    for y in range(boy):
        satir = bytearray([0])
        for x in range(boy):
            if abs(x - y) < boy // 6:
                satir += bytes((min(255, r + 60), min(255, g + 60),
                                min(255, b + 60)))
            else:
                satir += bytes((r, g, b))
        satirlar.append(bytes(satir))

    def parca(tur, veri):
        return (struct.pack(">I", len(veri)) + tur + veri
                + struct.pack(">I", zlib.crc32(tur + veri) & 0xffffffff))
    return (b"\x89PNG\r\n\x1a\n"
            + parca(b"IHDR", struct.pack(">IIBBBBB", boy, boy, 8, 2, 0, 0, 0))
            + parca(b"IDAT", zlib.compress(b"".join(satirlar)))
            + parca(b"IEND", b""))


class _SahteTvHal:
    """Onizlemenin bellekteki TV'si (tek; yapragin her istemcisi bunu
    gorur). `ozet()` /demo yanitinda: imlec nerede, kac tik, ne yazildi."""

    ADRES = "192.0.2.1"
    # (kimlik, ad, logo rengi ya da None: logosuz -> sayfada bas harf)
    UYGULAMALAR = [
        ("plex", "Plex", (229, 160, 13)),
        ("com.smartiptv.app", "Smart IPTV", None),
        ("youtube.leanback.v4", "YouTube", (204, 32, 32)),
        ("netflix", "Netflix", (20, 20, 20)),
        ("amazon", "Prime Video", (0, 120, 190)),
        ("com.disney.disneyplus-prod", "Disney+", (20, 40, 110)),
        ("spotify-beehive", "Spotify", (30, 160, 80)),
        ("com.webos.app.browser", "Web Tarayıcı", (90, 90, 140)),
    ]
    GIRISLER = [
        {"id": "HDMI_1", "label": "HDMI 1", "appId": "com.webos.app.hdmi1"},
        {"id": "HDMI_2", "label": "HDMI 2", "appId": "com.webos.app.hdmi2"},
        {"id": "HDMI_3", "label": "HDMI 3", "appId": "com.webos.app.hdmi3"},
    ]
    ACILIS_GECIKME_SN = 2.0

    def __init__(self):
        self.kip = "acik"            # acik | kapali | eslesme_yok
        self.acilis_ani = 0.0
        self.ekran, self.ses, self.sessiz = True, 12, False
        self.uygulama, self.cikis = "netflix", "external_arc"
        self.oynuyor = True
        self.imlec = [960, 540]
        self.tik = self.kaydirma = 0
        self.tuslar, self.yazi, self.aranan = [], "", None

    def uygulama_kayitlari(self):
        kayitlar = {}
        for kimlik, ad, renk in self.UYGULAMALAR:
            u = {"id": kimlik, "title": ad}
            if renk:
                u["largeIcon"] = "http://%s:3000/resources/%s/logo.png" % (
                    self.ADRES, kimlik.replace(".", "-"))
            kayitlar[kimlik] = u
        return kayitlar

    def acik(self):
        if self.kip == "kapali" and self.acilis_ani and \
                time.monotonic() >= self.acilis_ani:
            self.kip, self.acilis_ani, self.ekran = "acik", 0.0, True
        return self.kip == "acik"

    def uyandir(self):
        if self.kip == "kapali" and not self.acilis_ani:
            self.acilis_ani = time.monotonic() + self.ACILIS_GECIKME_SN

    def logo(self, url):
        for kimlik, _, renk in self.UYGULAMALAR:
            if renk and "/%s/" % kimlik.replace(".", "-") in url:
                return _yer_tutucu_png(renk)
        raise OSError("404")

    def ozet(self):
        return {"kip": "acik" if self.acik() else self.kip,
                "ekran": self.ekran, "ses": self.ses, "sessiz": self.sessiz,
                "uygulama": self.uygulama, "cikis": self.cikis,
                "oynuyor": self.oynuyor, "imlec": list(self.imlec),
                "tik": self.tik, "kaydirma": self.kaydirma,
                "tuslar": self.tuslar[-10:], "yazi": self.yazi,
                "aranan": self.aranan}


class _SahteTvIstemci:
    """aiowebostv.WebOsClient'in surucunun kullandigi yuzu (bellekte)."""

    def __init__(self, hal):
        self.hal, self._bagli = hal, False

    async def connect(self):
        import aiowebostv
        if self.hal.kip == "eslesme_yok":
            raise aiowebostv.WebOsTvPairError("onizleme: eslesme reddi")
        if not self.hal.acik():
            raise aiowebostv.WebOsTvConnectionError("onizleme: TV kapali")
        self._bagli = True
        return True

    async def disconnect(self):
        self._bagli = False

    def is_connected(self):
        return self._bagli and self.hal.acik()

    @property
    def tv_state(self):
        from aiowebostv.models import WebOsTvState
        h, st = self.hal, WebOsTvState()
        st.is_on = h.acik()
        st.is_screen_on = st.is_on and h.ekran
        st.power_state = {"state": "Active" if st.is_screen_on else
                          "Screen Off"}
        st.current_app_id = h.uygulama
        st.volume, st.muted, st.sound_output = h.ses, h.sessiz, h.cikis
        st.apps = h.uygulama_kayitlari()
        st.inputs = {g["appId"]: dict(g) for g in h.GIRISLER}
        return st

    def _gerek(self):
        import aiowebostv
        if not self.is_connected():
            raise aiowebostv.WebOsTvCommandError("Not connected")

    async def power_off(self):
        self._gerek()
        self.hal.kip, self.hal.acilis_ani = "kapali", 0.0
        self._bagli = False

    async def get_apps(self):
        self._gerek()
        return list(self.hal.uygulama_kayitlari().values())

    async def get_inputs(self):
        self._gerek()
        return [dict(g) for g in self.hal.GIRISLER]

    async def get_volume(self):
        self._gerek()
        return self.hal.ses

    async def set_volume(self, seviye):
        self._gerek()
        self.hal.ses = seviye

    async def volume_up(self):
        self._gerek()
        self.hal.ses = min(100, self.hal.ses + 1)

    async def volume_down(self):
        self._gerek()
        self.hal.ses = max(0, self.hal.ses - 1)

    async def set_mute(self, deger):
        self._gerek()
        self.hal.sessiz = bool(deger)

    async def launch_app(self, kimlik):
        self._gerek()
        self.hal.uygulama, self.hal.ekran, self.hal.oynuyor = kimlik, True, True

    async def set_input(self, kimlik):
        self._gerek()
        for g in self.hal.GIRISLER:
            if g["id"] == kimlik:
                self.hal.uygulama = g["appId"]

    async def change_sound_output(self, cikis):
        self._gerek()
        self.hal.cikis = cikis

    async def set_screen_state(self, acik):
        self._gerek()
        self.hal.ekran = bool(acik)

    async def move(self, dx, dy, down=0):
        self._gerek()
        h = self.hal
        h.imlec = [max(0, min(1919, h.imlec[0] + dx)),
                   max(0, min(1079, h.imlec[1] + dy))]

    async def click(self):
        self._gerek()
        self.hal.tik += 1

    async def scroll(self, dx, dy):
        self._gerek()
        self.hal.kaydirma += 1

    async def button(self, ad):
        self._gerek()
        self.hal.tuslar.append(ad)
        if ad == "HOME":
            self.hal.uygulama = "com.webos.app.home"

    async def request(self, uri, payload=None):
        self._gerek()
        payload = payload or {}
        if uri == webos.IME_YAZ:
            self.hal.yazi += str(payload.get("text", ""))
        elif uri == webos.IME_SIL:
            self.hal.yazi = self.hal.yazi[:max(0, len(self.hal.yazi)
                                               - int(payload.get("count", 1)))]
        elif uri == webos.IME_ENTER:
            self.hal.aranan, self.hal.yazi = self.hal.yazi, ""
        return {"returnValue": True}

    async def _oynat(self, oynuyor):
        self._gerek()
        self.hal.oynuyor = oynuyor

    def play(self):
        return self._oynat(True)

    def pause(self):
        return self._oynat(False)

    def stop(self):
        return self._oynat(False)

    async def rewind(self):
        self._gerek()

    async def fast_forward(self):
        self._gerek()

    async def send_message(self, metin):
        self._gerek()


class SahteWebos(webos.WebosSurucu):
    """Gercek surucu (kalici oturum, imlec paketi, logo deposu dahil);
    yalniz istemci, uyandirma ve logo indirme bellekteki TV'ye gider. Logo
    deposu gecici klasorde (gercek ~/.local/state'e yazilmaz)."""

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        self._sahte = _SahteTvHal()

    def _istemci_kur(self, zamanasimi):
        return _SahteTvIstemci(self._sahte)

    def _uyandir(self, maclar):
        self._sahte.uyandir()

    def _simge_indir(self, url):
        return self._sahte.logo(url)

    def _depo_kur(self):
        return webos.SimgeDeposu(
            Path(tempfile.mkdtemp(prefix="onizleme-tv-simge-")))


class SahteRenkliIsik(Surucu):
    """Renk + beyaz tonu olan isik. Gercek renkli suruculerle ayni sozlesme:
    durum()'da "renk" ("#rrggbb") ve "renk_sicakligi" (Kelvin) alanlarindan
    TAM BIRI doludur — isik ya renk ya beyaz modundadir. Hazir tonlar
    (`oneriler`) gercekte panel_bilgi.py'den gelir; burada ayni bicimde
    EYLEM_BILGI ile verilir ki onizleme o dosyaya bagli kalmasin."""

    EYLEM_BILGI = {
        "renk": {"oneriler": [
            ("Kırmızı", "#ff3b30"), ("Turuncu", "#ff9500"),
            ("Sarı", "#ffcc00"), ("Yeşil", "#34c759"),
            ("Turkuaz", "#30b0c7"), ("Mavi", "#007aff"),
            ("Mor", "#af52de"), ("Pembe", "#ff2d55")]},
        "renk_sicakligi": {"etiket": "Beyaz tonu", "oneriler": [
            ("Sıcak beyaz", 2700), ("Doğal beyaz", 4000),
            ("Soğuk beyaz", 6500)]},
    }

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        # 3000 K: hazir tonlarin hicbirine uymayan bir baslangic
        self._hal = {"acik": True, "parlaklik": 80, "renk_sicakligi": 3000,
                     "renk": None}

    def ac(self):
        self._hal["acik"] = True

    def kapat(self):
        self._hal["acik"] = False

    def parlaklik(self, deger):
        self._hal["parlaklik"] = max(1, min(100, int(deger)))

    def renk_sicakligi(self, deger):
        self._hal.update(renk_sicakligi=int(deger), renk=None)

    def renk(self, deger):
        self._hal.update(renk=str(deger), renk_sicakligi=None)

    def durum(self):
        return dict(self._hal)

    def saglik(self):
        pass


class SahteKopuk(Surucu):
    """Fisi cekilmis cihaz: her eylem hata verir."""

    def _yok(self):
        raise OSError("zaman asimi: cihaz cevap vermiyor")

    def ac(self):
        self._yok()

    def kapat(self):
        self._yok()

    def durum(self):
        self._yok()

    def saglik(self):
        self._yok()


class SahteKlima(samsung_klima.SamsungKlimaSurucu):
    """Gercek Samsung klima surucusu; yalniz HTTP dikisi (_istek) bellekteki
    klimaya bakar — eylem listesi, secenekler ve durum alanlari gercegiyle
    ayni. Gercek cihazda gorulenler taklit edilir:
      - yazma hemen "tutar" ama okuma GECIKME_SN (~3 sn) eski kalir;
      - kapaliyken mod istegi "tamam" deyip yok sayilir;
      - Sleep_1 ve Comode_WindFree sessizce tutmaz (hata yok, degismez);
      - Comode_Speed / Comode_2Step fan hizini 0'a (otomatik) ceker;
      - supportedModes isitirken bile Heat icermez; filtre alarmi acik;
        disaridaki sicaklik OutdoorTemp_N (yaklasik N-55 °C).
    `kopuk` True iken her istek OSError verir (ulasilamayan klima)."""

    GECIKME_SN = 3.0
    _saat = staticmethod(time.monotonic)
    TUTMAYAN = ("Sleep_1", "Comode_WindFree")
    FANI_SIFIRLAYAN = ("Comode_Speed", "Comode_2Step")
    ONEKLER = ("Comode_", "Sleep_", "Autoclean_", "Spi_", "Volume_")

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        self.kopuk = False
        self._k = {"id": "0", "description": "Sahte klima",
                   "Operation": {"power": "On"},
                   "Temperatures": [{"current": 22.5, "desired": 23,
                                     "minimum": 16, "maximum": 30}],
                   "Mode": {"modes": ["Heat"],
                            "options": ["Comode_Off", "Sleep_0",
                                        "Autoclean_Off", "Spi_Off",
                                        "FilterCleanAlarm_0",
                                        "OutdoorTemp_63", "FilterTime_10000",
                                        "FilterAlarmTime_300", "Volume_100"],
                            "supportedModes": ["Cool", "Dry", "Wind",
                                               "Auto"]},
                   "Wind": {"speedLevel": 0, "direction": "Fix",
                            "maxSpeedLevel": 4},
                   "Alarms": [{"alarmType": "Device", "code": "FilterAlarm",
                               "triggeredTime": "2026-01-01T12:00:00"}]}
        self._gecmis = [(float("-inf"), json.loads(json.dumps(self._k)))]
        self._kilit = threading.Lock()

    def _simdiden(self):
        """Gecmisi unutur: su anki hal hemen okunur."""
        with self._kilit:
            self._gecmis = [(float("-inf"), json.loads(json.dumps(self._k)))]

    def _oda_ayarla(self, derece):
        """Onizleme dugmesi: odanin sicakligi (hemen gorunur)."""
        with self._kilit:
            for hal in [self._k] + [h for _, h in self._gecmis]:
                hal["Temperatures"][0]["current"] = derece

    def _dis_ayarla(self, var):
        """Onizleme dugmesi: OutdoorTemp_ secenegi var / yok (hemen)."""
        with self._kilit:
            for hal in [self._k] + [h for _, h in self._gecmis]:
                secenekler = [o for o in hal["Mode"]["options"]
                              if not o.startswith("OutdoorTemp_")]
                if var:
                    secenekler.append("OutdoorTemp_63")
                hal["Mode"]["options"] = secenekler

    def _gorunen(self):
        """GECIKME_SN once yazilmis hal (en yeni ama yeterince eski)."""
        sinir = self._saat() - self.GECIKME_SN
        uygun = [hal for an, hal in self._gecmis if an <= sinir]
        return uygun[-1] if uygun else self._gecmis[0][1]

    def _istek(self, yontem, alt_yol="", govde=None, cihaza=True):
        if self.kopuk:
            raise OSError("klima cevap vermedi (onizleme)")
        with self._kilit:
            if yontem == "GET":
                return {"Devices": [json.loads(json.dumps(self._gorunen()))]}
            self._son_yazma = time.monotonic()    # surucunun kisa onbellegi
            self._yaz(alt_yol, govde or {})
            simdi = self._saat()
            # bugun gorunen halden eskisi gerekmez
            sinir = simdi - self.GECIKME_SN
            ilk = max((i for i, (an, _) in enumerate(self._gecmis)
                       if an <= sinir), default=0)
            self._gecmis = self._gecmis[ilk:]
            self._gecmis.append((simdi, json.loads(json.dumps(self._k))))
        return {}

    def _yaz(self, alt_yol, govde):
        k = self._k
        if alt_yol == "":
            k["Operation"].update(govde.get("Operation", {}))
        elif alt_yol.startswith("/temperatures"):
            k["Temperatures"][0]["desired"] = govde["desired"]
        elif alt_yol == "/mode" and "modes" in govde:
            if k["Operation"]["power"] == "On":    # kapaliyken yok sayilir
                k["Mode"]["modes"] = list(govde["modes"])
        elif alt_yol == "/mode":
            for secenek in govde.get("options", []):
                onek = next((o for o in self.ONEKLER
                             if secenek.startswith(o)), None)
                if onek is None or secenek in self.TUTMAYAN:
                    continue
                k["Mode"]["options"] = [
                    o for o in k["Mode"]["options"]
                    if not o.startswith(onek)] + [secenek]
                if secenek in self.FANI_SIFIRLAYAN:
                    k["Wind"]["speedLevel"] = 0
        elif alt_yol == "/wind":
            k["Wind"].update(govde)


class SahteTemizleyici(miio.MiioSurucu):
    """Gercek miIO/MIoT surucusu; yalniz UDP dikisi (_gonder) sahte."""

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        self._d = {"guc": True, "mod": 0, "fan_hizi": 1, "nem": 41,
                   "pm25": 8, "sicaklik": 22, "filtre_omru": 82,
                   "uyari_sesi": True, "cocuk_kilidi": False, "ekran": 2,
                   "favori_hiz": 5}
        self._d.update(cihaz.get("_sahte_hal") or {})

    def _gonder(self, metot, params):
        if metot == "miIO.info":
            return {"model": self._model}
        if metot == "get_properties":
            return [{"did": p["did"], "code": 0, "value": self._d[p["did"]]}
                    for p in params]
        for p in params:
            self._d[p["did"]] = p["value"]
        return [{"did": p["did"], "code": 0} for p in params]


class _SahteCastKanali:
    def __init__(self, hal, calan):
        self._hal, self._calan = hal, calan

    def istek(self, yuk):
        if yuk["type"] == "SET_VOLUME":
            self._hal.update(yuk["volume"])
        if yuk["type"] == "STOP":
            self._calan.clear()
        uygulamalar = [{"displayName": ad, "sessionId": "oturum-1",
                        "isIdleScreen": False} for ad in self._calan]
        return {"status": {"volume": dict(self._hal, controlType="master"),
                           "isStandBy": False, "applications": uygulamalar}}


class SahteSoundbar(cast.CastSurucu):
    """Gercek Cast surucusu (ac/kapat YOK, ses tavani kayittan); yalniz
    baglanti dikisi (_kanal) sahte."""

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        self._hal = {"level": 0.24, "muted": False}
        # Cast ile yayin yapan uygulama: "Yayını durdur" (STOP) bosaltir
        self._calan = ["Spotify"]

    def _kanal(self, islem):
        return islem(_SahteCastKanali(self._hal, self._calan))


class SahteDemlik(Surucu):
    """Sayfanin ozel kutucugu OLMAYAN turde cihaz (cay makinesi): kutucugu ve ayrinti
    sayfasi yalniz eylem bilgisinden cizilir. Her denetim tipinden bir tane
    var; `not_birak` tabloda da EYLEM_BILGI'de de yok (genel yazi kutusu),
    durumda sayfanin tanimadigi alanlar var."""

    EYLEM_BILGI = {
        "fincan": {"etiket": "Fincan", "tip": "aralik", "en_az": 1,
                   "en_cok": 4, "durum_alani": "fincan"},
        "sertlik": {"etiket": "Sertlik", "tip": "secenek",
                    "durum_alani": "sertlik",
                    "oneriler": [("Hafif", "hafif"), ("Orta", "orta"),
                                 ("Sert", "sert")]},
        "sicak_tut": {"etiket": "Sıcak tut", "tip": "secenek",
                      "grup": "diger",
                      "oneriler": [("Aç", "ac"), ("Kapat", "kapat")]},
        "su_sertligi": {"etiket": "Su sertliği", "tip": "aralik",
                        "grup": "diger", "en_az": 0, "en_cok": 50,
                        "birim": "dH"},
    }

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        self._hal = {"acik": False, "fincan": 2, "sertlik": "orta",
                     "sicak_tut": True, "su_sertligi": 12, "su_seviyesi": 60,
                     "son_demleme": "08.10"}

    def ac(self):
        self._hal["acik"] = True

    def kapat(self):
        self._hal["acik"] = False

    def demle(self):
        self._hal["son_demleme"] = "şimdi"

    def fincan(self, deger):
        self._hal["fincan"] = max(1, min(4, int(deger)))

    def sertlik(self, deger):
        self._hal["sertlik"] = str(deger)

    def sicak_tut(self, deger):
        self._hal["sicak_tut"] = str(deger) == "ac"

    def su_sertligi(self, deger):
        self._hal["su_sertligi"] = max(0, min(50, int(deger)))

    def not_birak(self, deger):
        """ekranina kisa bir not yazar"""
        if "hata" in str(deger):
            raise ValueError("not yazılamadı: ekran meşgul")

    def durum(self):
        return dict(self._hal)

    def saglik(self):
        pass

class _SahteKahveOturumu:
    """Kahve surucusunun oturumu (ev/homeconnect_yerel/oturum.py Oturum)
    yerine: aga cikmaz, degerler bellekte. Durulama ve icecek zamanla
    ilerler (her degerler() cagrisinda vakti gelen adimlar uygulanir; is
    parcacigi yok). Degerler gercek dokumun bicimi (tests/hc_sahte)."""

    DURULAMA_SN = 4.0
    ADIM_SN = 1.2           # icecek ilerlemesi: her adimda %10

    def __init__(self, aciklama):
        from ev.tests import hc_sahte
        self._h = hc_sahte
        self._aciklama = aciklama
        # sayaclar, bakima kalanlar ve favori 1-3'un adlari testlerin
        # uydurma degerleri (tests/hc_sahte.kahve_degerleri)
        self._d = hc_sahte.kahve_degerleri()
        self._plan = []             # [(an, {uid: deger})]
        self._kilit = threading.Lock()
        self.durum = "bagli"
        self.son_hata = None
        self.son_guncelleme = time.time()

    # -- Oturum arayuzu (surucunun kullandigi kadari) --

    def degerler(self):
        with self._kilit:
            simdi = time.monotonic()
            while self._plan and self._plan[0][0] <= simdi:
                self._d.update(self._plan.pop(0)[1])
            return dict(self._d)

    def taze_mi(self):
        return self.durum == "bagli"

    def aciklama_degisiklikleri(self):
        return {}

    def simdi_dene(self):
        pass

    def guc_yaz(self, acik, zaman_asimi=None):
        h = self._h
        with self._kilit:
            if not acik:
                self._plan = []
                self._d.update({h.GUC: h.BEKLEME, h.CALISMA: h.INAKTIF,
                                h.EVRE: 0})
                return
            if self._d[h.GUC] == h.ACIK:
                return
            self._d.update({h.GUC: h.ACIK, h.CALISMA: h.CALISIYOR,
                            h.EVRE: h.DURULAMA})
            self._plan = [(time.monotonic() + self.DURULAMA_SN,
                           {h.CALISMA: h.HAZIR, h.EVRE: 0})]

    def program_baslat(self, program, secenekler=(), yontem="birlikte",
                       zaman_asimi=None):
        from ev.homeconnect_yerel import oturum as ot
        h = self._h
        ot.baslatma_on_denetimi(self._aciklama, self.degerler(), True)
        with self._kilit:
            self._d.update({h.SECILI: program, h.AKTIF: program,
                            h.CALISMA: h.CALISIYOR, h.ILERLEME: 0,
                            h.EVRE: h.OGUTME})
            an = time.monotonic()
            self._plan = [(an + self.ADIM_SN * i,
                           {h.ILERLEME: 10 * i, h.EVRE: h.DEMLEME})
                          for i in range(1, 11)]
            self._plan.append((an + self.ADIM_SN * 11, {
                h.AKTIF: 0, h.CALISMA: h.HAZIR, h.EVRE: 0, h.ILERLEME: 0,
                h.SAYAC_KAHVE: self._d[h.SAYAC_KAHVE] + 1}))

    # -- onizleme dugmesi --

    def hal_ver(self, hal):
        """Makineyi bir hale sokar (POST /demo {"kahve": hal})."""
        h = self._h
        with self._kilit:
            self._plan = []
            self.durum = "bagli"
            self._d.update({h.GUC: h.ACIK, h.CALISMA: h.HAZIR, h.EVRE: 0,
                            h.AKTIF: 0, h.ILERLEME: 0, h.UZAKTAN: True,
                            h.ELLE: False, 4611: 0, 4615: 0})
        if hal == "uyku":
            self.guc_yaz(False)
        elif hal == "isiniyor":
            with self._kilit:
                self._d[h.GUC] = h.BEKLEME
            self.guc_yaz(True)
            with self._kilit:      # onizlemede uzun dursun (ekran goruntusu)
                self._plan = [(time.monotonic() + 30, self._plan[0][1])]
        elif hal == "hazirlaniyor":
            self.program_baslat(h.AMERICANO)
        elif hal == "uyari":
            with self._kilit:
                self._d[4611] = 1               # su tanki bos
        elif hal == "elle":
            with self._kilit:
                self._d.update({h.ELLE: True, h.AKTIF: h.CAPPUCCINO,
                                h.CALISMA: h.CALISIYOR, h.ILERLEME: 60})
        elif hal == "uzaktan_kapali":
            with self._kilit:
                self._d[h.UZAKTAN] = False
        elif hal == "baglanti_yok":
            self.durum = "bekliyor"
        elif hal != "hazir":
            raise ValueError("kahve: " + ", ".join(KAHVE_HALLERI))


KAHVE_HALLERI = ("uyku", "isiniyor", "hazir", "hazirlaniyor", "uyari",
                 "elle", "uzaktan_kapali", "baglanti_yok")


class SahteKahveMakinesi(kahve_yerel.KahveYerelSurucu):
    """Gercek kahve surucusu; profil testlerin sentetik fiksturu (elle
    yazilmis ORNEK01 tarifi, tests/veri/homeconnect; anahtar YOK), oturum
    bellekte (_SahteKahveOturumu). hal, menu, favoriler ve hata cumleleri
    gercek koddan gelir."""

    def _profil_yukle(self):
        if self._profil is None:
            from types import SimpleNamespace

            from ev.homeconnect_yerel import profil as profil_
            from ev.homeconnect_yerel.yazma import YazmaIzni
            from ev.tests import hc_sahte
            aciklama = profil_.aciklama_oku(hc_sahte.PROFIL_DD.read_bytes(),
                                            hc_sahte.PROFIL_FM.read_bytes())
            self._profil = SimpleNamespace(aciklama=aciklama)
            self._izin = YazmaIzni(aciklama)
        return self._profil

    def _oturum_al(self):
        if self._oturum is None:
            self._profil_yukle()
            self._oturum = _SahteKahveOturumu(self._profil.aciklama)
            ilk = os.environ.get("EV_DEMO_KAHVE") or "uyku"
            self._oturum.hal_ver(ilk if ilk in KAHVE_HALLERI else "uyku")
        return self._oturum

    def _hazir(self, sure):
        oturum = self._oturum_al()
        if not oturum.taze_mi():
            raise self._baglanti_hatasi(oturum)
        return oturum

    def _baglanma_izni(self):
        return True

    def saglik(self):
        if self._oturum_al().durum != "bagli":
            raise ConnectionError("Kahve makinesine bağlanılamadı (onizleme)")


class SahteSupurge(dreame._SupurgeEylemleri, Surucu):
    """Gercek Dreame surucusunun ortak yuzu (eylemler, durum metinleri,
    panel karti, L20 Ultra'nin gelismis ayarlari); yalniz ozellik okuma /
    yazma / eylem cagirma dikisleri bellekteki supurgeye bakar. Bulut
    baglantisi KURULMAZ (DreamehomeSupurge'a hic girilmez). Baslangic
    degerleri testlerin gercek dokumden gelen sahtesiyle ayni
    (tests/dreame_sahte.l20_ozellikleri). Sarja gonderilince birkac saniye
    "istasyona doner", sonra sarj olur; calisirken pili yavasca azalir."""

    MODEL = dreame_sahte.MODEL_L20          # denenen model: gelismis yuz
    DONUS_SN = 6.0
    TUR_SN = 90.0                           # sahte temizlik bu kadar surer
    _TEMEL = {(2, 1): "durum", (2, 2): "hata", (3, 1): "pil"}
    _HARITA_VAR = True
    _RIHTIM_HALLERI = (6, 8, 9, 13, 16, 19, 21, 22, 30, 32, 33, 34, 35, 36)

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        self._oz = dict(dreame_sahte.l20_ozellikleri())     # (siid, piid)
        self._d = {"durum": 13, "hata": 0, "pil": 100}
        self._d.update(cihaz.get("_sahte_hal") or {})
        self._an = time.monotonic()
        self.cagrilar = []                  # (siid, aiid, girdi): gorulen eylemler
        self._yetenek_kur(self.MODEL)
        self._ilerleme = 0.0                # temizlik izinde nerede (0-1)
        self._gorev_odalari = (1, 3, 2)
        self._ayar = {"yarim": 0, "inat": 0, "harita": 1, "baglanti": 1}

    def _ayarla(self, **hal):
        """Onizleme dugmesi (POST /demo): ham durum / hata / pil + yarim /
        inat / harita / baglanti (bkz. baslik)."""
        self._ilerle()
        for ad in ("inat", "harita", "baglanti"):
            if ad in hal:
                self._ayar[ad] = hal.pop(ad)
        if hal.pop("yarim", 0):
            hal.setdefault("durum", 21)
            self._ayar["yarim"] = 1
            self._ilerleme = 0.3
            self._gorev_odalari = (2, 1)
            # "dunden beri": sunucu hali ilk gordugu ani tutar
            self._son_hal = ("yarim", int(time.time()) - 26 * 3600)
        elif "durum" in hal:
            self._ayar["yarim"] = 0
        if "durum" in hal and self._ilerleme >= 1.0:     # biten tur yeniden
            self._ilerleme = 0.0
        if hal.get("durum") in (3, 4) and not self._ilerleme:
            self._ilerleme = 0.48 if hal["durum"] == 3 else 0.6
        self._d.update(hal)
        self._yavas = None

    def _satir(self):
        return dreame.MODELLER[self.MODEL]

    def _ilerle(self):
        simdi = time.monotonic()
        gecen, self._an = simdi - self._an, simdi
        durum = self._d["durum"]
        if durum == 5:
            self._donus = getattr(self, "_donus", 0.0) + gecen
            if self._donus >= self.DONUS_SN:
                self._d["durum"], self._donus = 6, 0.0
        elif dreame.durum_metni(durum)[1]:
            self._d["pil"] = max(15, self._d["pil"] - gecen / 20.0)
            self._ilerleme = min(1.0, self._ilerleme + gecen / self.TUR_SN)
            if self._ilerleme >= 1.0:       # bitti: eve doner
                self._d["durum"], self._donus = 5, 0.0
        elif durum == 6:
            self._d["pil"] = min(100, self._d["pil"] + gecen / 4.0)
            if self._d["pil"] >= 100:
                self._d["durum"] = 13
        # gorev alanlari durumu izler (surucu "mesgul mu / duraklatildi mi"yi
        # bunlardan okur): 1 = standart gorev, 2 = duraklatilmis, 0 = yok
        durum = self._d["durum"]
        calisiyor = dreame.durum_metni(durum)[1] and durum != 5
        yarim = durum == 21 and self._ayar["yarim"]
        self._oz[dreame._KIMLIK["gorev"]] = (
            32 if yarim else 1 if calisiyor else 2 if durum in (3, 4) else 0)
        self._oz[dreame._KIMLIK["temizlik_duraklatildi"]] = int(durum == 3)
        self._oz[dreame._KIMLIK["istasyon"]] = (
            4 if yarim else 2 if durum == 8 else 1 if durum == 9 else 0)
        self._oz[dreame._KIMLIK["sarj"]] = (
            5 if durum == 5 else
            (3 if self._d["pil"] >= 100 else 1)
            if durum in self._RIHTIM_HALLERI else 2)
        gorevde = calisiyor or durum in (3, 4) or yarim
        self._oz[dreame._KIMLIK["ilerleme"]] = (
            round(self._ilerleme * 100) if gorevde else 0)
        self._oz[dreame._KIMLIK["alan_m2"]] = round(self._ilerleme * 34)
        self._oz[dreame._KIMLIK["sure_dk"]] = round(self._ilerleme * 55)

    def _ozellikleri_oku(self, istek):
        if not self._ayar["baglanti"]:
            raise dreamehome.Ulasilamadi(
                "Dreame sunucusuna ulaşılamadı (önizleme)")
        self._ilerle()
        sonuc = []
        for ad, siid, piid in istek:
            temel = self._TEMEL.get((siid, piid))
            if temel:
                deger = self._d[temel]
                deger = round(deger) if temel == "pil" else deger
            elif (siid, piid) in self._oz:
                deger = self._oz[(siid, piid)]
            else:                           # bu sahtede olmayan ozellik
                sonuc.append({"did": ad, "code": -1})
                continue
            sonuc.append({"did": ad, "code": 0, "value": deger})
        return sonuc

    def _ozellik_yaz(self, siid, piid, deger):
        if (siid, piid) == dreame._KIMLIK["otomatik_ayarlar"]:
            # cihaz gibi: tek {"k", "v"} yazilir, listedeki anahtar degisir
            tek = json.loads(deger)
            liste = json.loads(self._oz[(siid, piid)])
            for kayit_ in liste:
                if kayit_["k"] == tek["k"]:
                    kayit_["v"] = tek["v"]
            deger = json.dumps(liste, separators=(",", ":"))
        self._oz[(siid, piid)] = deger

    def _eylem_cagir(self, siid, aiid, girdi=()):
        if not self._ayar["baglanti"]:
            raise dreamehome.Ulasilamadi(
                "Dreame sunucusuna ulaşılamadı (önizleme)")
        self._ilerle()
        self.cagrilar.append((siid, aiid, girdi))
        e = dreame._EYLEM_KIMLIK
        durum = self._d["durum"]
        if (siid, aiid) == e["istasyon_isi"]:
            kod = girdi[0]["value"] if girdi else None
            if kod == "3,0" and durum == 8:
                self._d["durum"] = 13
            elif kod == "1,1" and durum == 21:     # yikamayi surdur
                self._ayar["yarim"] = 0
                self._d["durum"] = 9
            return
        if (siid, aiid) == e["bitir"] and durum == 21:
            if not self._ayar["inat"]:
                self._ayar["yarim"] = 0
                self._d["durum"] = 13
            return
        if (siid, aiid) == e["sarja_don"] and durum in self._RIHTIM_HALLERI:
            return                          # zaten istasyonda
        yeni = {e["baslat"]: 12, e["duraklat"]: 3, e["bitir"]: 2,
                e["sarja_don"]: 5, e["ozel_baslat"]: 12}.get((siid, aiid))
        if yeni is None:                    # istasyon isi, "yerini soylet"...
            return                          # yalniz not edilir
        if (siid, aiid) == e["ozel_baslat"]:
            secim = json.loads(girdi[1]["value"])["selects"]
            self._gorev_odalari = tuple(s[0] for s in secim)
            self._ilerleme = 0.0
        elif (siid, aiid) == e["baslat"] and durum not in (3, 4):
            self._gorev_odalari = (1, 3, 2, 4, 5, 6)
            self._ilerleme = 0.0
        self._d["hata"] = 0
        self._donus = 0.0
        self._d["durum"] = yeni

    # --- harita: testlerin sentetik evi (gercek harita DEGIL) ---

    def _harita_kaydi(self):
        if not self._ayar["baglanti"]:
            raise dreamehome.Ulasilamadi("ulaşılamadı (önizleme)")
        if not self._ayar["harita"]:
            raise dreame_harita.HaritaHatasi("harita yok (önizleme)")
        return "onizleme-harita", None, "onizleme-md5"

    def _harita_iv(self):
        return None

    def _dosya_metni(self, ad):
        return dreame_sahte.harita_dosyasi([(11, dreame_sahte.yuk_paketle(
            dreame_sahte.sentetik_cerceve()))], 11).decode()

    def _harita_cercevesi_iste(self):
        if not self._ayar["baglanti"] or not self._ayar["harita"]:
            raise dreamehome.Ulasilamadi("ulaşılamadı (önizleme)")
        self._ilerle()
        durum = self._d["durum"]
        rihtimda = durum in self._RIHTIM_HALLERI
        robot = None
        if rihtimda:
            robot = (dreame_sahte.SENTETIK_ISTASYON[0],
                     dreame_sahte.SENTETIK_ISTASYON[1] + 5, -90)
        acik = dreame_sahte.sentetik_cerceve(
            ilerleme=max(0.02, self._ilerleme), odalar=self._gorev_odalari,
            robot=robot, oc=int(rihtimda))
        return [{"piid": 1, "value": dreame_sahte.yuk_paketle(acik)}]


KAMERA_KIMLIGI = "kamera_salon"       # ornek kayittaki kimlik
KAMERA_HALLERI = ("hazir", "kapali", "internet_yok", "giris_dusmus",
                  "ulasilamiyor", "kurulmamis", "bilinmiyor")


class SahteXiaomiKamera(xiaomi_kamera.XiaomiKamera):
    """Gercek kamera surucusunun yuzu (eylemler, panel bilgisi, `don`un
    "henuz desteklenmiyor"u); ayarlar bellekte durur. Xiaomi bulutuna
    GIDILMEZ ve kayitli oturum (gizli.json) OKUNMAZ: ikisi de _bulut'tan
    gecer, o da burada bir tuzaktir. `_hal` onizleme dugmesidir (POST /demo
    {"kamera": ...}): bulut / ag hatalarini gercek istisnalarla taklit eder."""

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        self._d = {"guc": True, "gece_gorusu": 2, "gosterge": True,
                   "hareket_algilama": False}
        self._hal = "hazir"

    def _bulut(self, islev, *parametreler):
        raise AssertionError("onizleme Xiaomi bulutuna gitmeye calisti")

    def _hal_denetle(self):
        if self._hal in ("internet_yok", "ulasilamiyor"):
            raise xiaomi_bulut.Ulasilamadi()
        if self._hal == "giris_dusmus":
            raise xiaomi_bulut.GirisDusmus()
        if self._hal == "bilinmiyor":
            raise xiaomi_bulut.BulutHatasi("kamera durumunu bildirmedi")

    def _yaz(self, ad, deger):
        self._hal_denetle()
        self._d[ad] = deger
        if self._yazinca is not None:     # gercek surucudeki gibi: gecide haber
            try:
                self._yazinca(ad, deger)
            except Exception:
                pass

    def _oku(self):
        self._hal_denetle()
        return dict(self._d)

    def saglik(self):
        if self._hal == "ulasilamiyor":
            raise miio.MiioUlasilamadi(self._ULASILAMADI)


class SahteGecit:
    """ev.kamera.Gecit'in yerine: go2rtc baslatilmaz, kameraya ya da
    Xiaomi'ye baglanti kurulmaz, ses cikmaz. Tek kare hep ayni cizilmis
    ornek resim; canli yayin yok. `sayac` sayfanin ne zaman goruntu
    istedigini gosterir (arka planda kare cekilmedigi buradan denenir)."""

    KURULMAMIS = "go2rtc kurulu değil (önizleme)"

    def __init__(self):
        self.neden = None           # doluysa GET /kamera "kurulmamis" der
        self.sayac = {"kare": 0, "canli": 0, "anons": 0, "durdur": 0}
        self.son_anons = None

    def hazirlik(self):
        return self.neden

    def anons_hazirligi(self):
        return self.neden

    def calisiyor(self):
        return False

    def ozet(self):
        return {"kurulu": self.neden is None, "neden": self.neden,
                "calisiyor": False, "izleyici": 0,
                "izleyici_siniri": kamera_.IZLEYICI_SINIRI, "ses": True,
                "bosta_kapanma_sn": kamera_.BOSTA_SN}

    def _kurulu_olmali(self):
        if self.neden:
            raise kamera_.GecitHatasi(503, "kurulmamis", self.neden)

    def kare(self):
        self.sayac["kare"] += 1
        self._kurulu_olmali()
        return ORNEK_KARE.read_bytes()

    def canli_baslat(self):
        self.sayac["canli"] += 1
        self._kurulu_olmali()
        raise kamera_.GecitHatasi(503, "onizleme", "önizlemede canlı yayın "
                                  "yok — örnek kare gösteriliyor")

    def hls(self, ad, kimlik, sira=None):
        raise kamera_.GecitHatasi(404, "bitti", "yayın kapandı")

    def anons(self, metin):
        """Gercek gecidin metin denetimi; ses uretilmez, hicbir yere
        gonderilmez."""
        if not isinstance(metin, str):
            raise kamera_.GecitHatasi(400, "gecersiz", "anons metni yazı "
                                      "olmalı")
        metin = " ".join(metin.split())
        if not metin or len(metin) > kamera_.ANONS_SINIRI or any(
                ord(h) < 0x20 or ord(h) == 0x7f for h in metin):
            raise kamera_.GecitHatasi(
                400, "gecersiz", "anons metni 1-%d karakter olmalı"
                % kamera_.ANONS_SINIRI)
        self._kurulu_olmali()
        self.sayac["anons"] += 1
        self.son_anons = metin

    def durdur(self):
        self.sayac["durdur"] += 1


def _cihaz(ad, oda, tur, surucu_adi, kroki=None, **ek):
    cihaz = {"ad": ad, "oda": oda, "tur": tur, "surucu": surucu_adi,
             "adres": "192.0.2.1", "takma_adlar": []}
    if kroki:
        cihaz["kroki"] = kroki
    cihaz.update(ek)
    return cihaz


KLIMA_TOKENI = samsung_klima.token_adi("192.0.2.1")
# Uydurma bir ev; turler ve suruculer gercek kayit bicimindedir: bes salon
# lambasi (biri fisi cekilmis; `simge`leri farkli lamba bicimleri), TV,
# soundbar ("tur": "diger"), klima, hava temizleyici. Ornek cizimde
# (ev/salon/salon-kroki-cihazlar.ornek.json) kamera yok (kayitta olup
# cizimde olmayan cihaz); cizimdeki oyun konsolunun kaydi yok ("henuz bagli
# degil").
TANIMLAR = {
    "tv": (dict(_cihaz("Televizyon", "salon", "tv", "webos", "tv"),
                mac=["00:00:5e:00:53:01"]), SahteWebos),
    "sol_lambader": (_cihaz("Sol lambader", "salon", "isik", "wiz",
                            "tv_sol_lamba", simge="lambader"), SahteWiz),
    "sag_lambader": (_cihaz("Sağ lambader", "salon", "isik", "wiz",
                            "tv_sag_lamba", simge="lambader"), SahteWiz),
    "renkli_lamba": (_cihaz("Renkli lamba", "salon", "isik", "hue",
                            "hue_iris", simge="iris"), SahteRenkliIsik),
    "ayna_lambasi": (_cihaz("Ayna lambası", "salon", "isik", "yeelight",
                            "ayna_lambasi", simge="abajur"), SahteYeelight),
    "sari_lamba": (_cihaz("Sarı lamba", "salon", "isik", "yeelight",
                          "sari_lamba", simge="masalamba"), SahteKopukIsik),
    "soundbar": (_cihaz("Soundbar", "salon", "diger", "cast", "soundbar",
                        ses_tavani=40), SahteSoundbar),
    "klima": (_cihaz("Klima", "salon", "klima", "samsung_klima", "klima"),
              SahteKlima),
    "temizleyici": (_cihaz("Hava temizleyici", "salon", "temizleyici",
                           "miio", "temizleyici_salon",
                           token_adi="sahte_miio_token",
                           model="zhimi.airp.mb5"), SahteTemizleyici),
    "gece_lambasi": (_cihaz("Gece lambası", "yatak", "isik", "yeelight",
                            _sahte_hal={"power": "off", "bright": 25}),
                     SahteYeelight),
    "temizleyici_yatak": (_cihaz("Hava temizleyici", "yatak",
                                 "temizleyici", "miio",
                                 token_adi="sahte_miio_token",
                                 model="zhimi.airp.rmb1",
                                 _sahte_hal={"guc": False, "pm25": 21}),
                          SahteTemizleyici),
    "demlik": (_cihaz("Çay makinesi", "mutfak", "demlik", "sahte"),
               SahteDemlik),
    # Gercek kahve surucusu (homeconnect_yerel), bellekteki makineyle
    "kahve": (_cihaz("Kahve makinesi", "mutfak", "kahve",
                     "homeconnect_yerel", mac="aa:bb:cc:00:53:14"),
              SahteKahveMakinesi),
    "masa_lambasi": (_cihaz("Masa lambası", "calisma", "isik", "wiz",
                            _sahte_hal={"state": False, "dimming": 40}),
                     SahteWiz),
    "tavan_isigi": (_cihaz("Tavan ışığı", "calisma", "isik", "wiz"),
                    SahteKopuk),
    # Bulut cihazi (adresi yok): ev aginda degilken de calisir.
    "supurge": (_cihaz("Süpürge", "mutfak", "supurge", "dreame", adres=None,
                       model=dreame_sahte.MODEL_L20,
                       # sentetik haritanin odalari (tests/dreame_sahte)
                       odalar={"Salon": 1, "Mutfak": 2, "Koridor": 3,
                               "Banyo": 4, "İkinci yatak odası": 5,
                               "Yatak odası": 6}),
                SahteSupurge),
    # Salonda, `ozel` (misafir hicbir yanitta gormez). did / bolge yok:
    # buluta hic gidilmiyor.
    KAMERA_KIMLIGI: (_cihaz("Salon kamerası", "salon", "kamera",
                            "xiaomi_kamera", ozel=True,
                            model="chuangmi.camera.061a03"),
                     SahteXiaomiKamera),
}
RUTINLER = {
    "iyi_geceler": {"baslik": "İyi geceler", "tetik": ["iyi geceler"],
                    "mod_bitir": True, "eylemler": [
        {"cihaz": "tv", "eylem": "kapat"},
        {"cihaz": "sol_lambader", "eylem": "kapat"},
        {"cihaz": "sag_lambader", "eylem": "kapat"},
        {"cihaz": "renkli_lamba", "eylem": "kapat"},
        {"cihaz": "tavan_isigi", "eylem": "kapat"},
        {"cihaz": "ayna_lambasi", "eylem": "parlaklik", "deger": 1}]},
    "film_keyfi": {"baslik": "Film keyfi", "tetik": ["film keyfi"],
                   "eylemler": [
        {"cihaz": "sol_lambader", "eylem": "parlaklik", "deger": 20},
        {"cihaz": "sag_lambader", "eylem": "parlaklik", "deger": 20},
        {"cihaz": "tv", "eylem": "uygulama", "deger": "Netflix"}]},
    # Ornek rutinlerin (ev/rutinler.ornek.json) bicimleri, sahte cihazlarla:
    # aktif mod (film modu baslatir, "film bitti" / "iyi geceler" bitirir;
    # bitis adimi rutin sonucuna "mod_bitis" isaretiyle eklenir) ve zamanli
    # + kosullu rutinler. Onizlemede hicbiri kendiliginden KOSMAZ: yalniz
    # elle kosar; "sonraki" ani yalniz etiket icin hesaplanir.
    "film_modu": {"baslik": "Film modu", "tetik": ["film modu"],
                  "mod_baslat": "film",
                  "kosul": {"temizleyici": "aciksa"},
                  "mod_bitis": {
                      "eylemler": [{"cihaz": "temizleyici", "eylem": "mod",
                                    "deger": "otomatik"}],
                      "kosul": {"temizleyici": "aciksa"}},
                  "eylemler": [
        {"cihaz": "sol_lambader", "eylem": "kapat"},
        {"cihaz": "sag_lambader", "eylem": "kapat"},
        {"cihaz": "renkli_lamba", "eylem": "parlaklik", "deger": 5},
        {"cihaz": "temizleyici", "eylem": "mod", "deger": "uyku"}]},
    "film_bitti": {"baslik": "Film bitti", "tetik": ["film bitti"],
                   "mod_bitir": True, "eylemler": [
        {"cihaz": "renkli_lamba", "eylem": "renk_sicakligi", "deger": 2700},
        {"cihaz": "renkli_lamba", "eylem": "parlaklik", "deger": 60}]},
    "aksam_isigi": {"baslik": "Akşam ışığı", "tetik": [],
                    "zaman": {"tur": "gun_batimi", "kayma_dk": -15},
                    "kosul": {"ayna_lambasi": "kapaliysa",
                              "renkli_lamba": "kapaliysa"},
                    "eylemler": [
        {"cihaz": "ayna_lambasi", "eylem": "parlaklik", "deger": 60},
        {"cihaz": "renkli_lamba", "eylem": "parlaklik", "deger": 60}]},
    "gece_kisma": {"baslik": "Gece kısma", "tetik": [],
                   "zaman": {"tur": "saat", "saat": "01:30",
                             "gec_kalma_dk": 180},
                   "kosul": {"sol_lambader": "aciksa",
                             "gece_lambasi": "aciksa"},
                   "eylemler": [
        {"cihaz": "sol_lambader", "eylem": "parlaklik", "deger": 10},
        {"cihaz": "gece_lambasi", "eylem": "parlaklik", "deger": 10}]},
}
# Odalarin gorunen adlari ve sirasi: depodaki ORNEK oda dosyasi (salt
# okunur; kullanicinin ev/odalar.json'u degil). Demo odalari onunla ayni.
ODA_DOSYASI = Path(__file__).resolve().parent / "odalar.ornek.json"


def _gecici_dosya(ad):
    """Onizlemenin gecici klasordeki, bu surece ozel dosyasi; onceki bir
    surecten kalmissa silinir."""
    dosya = Path(tempfile.gettempdir()) / ("ev-onizleme-%s-%d.json"
                                           % (ad, os.getpid()))
    for eski in (dosya, dosya.with_name(dosya.name + ".yedek")):
        try:
            eski.unlink()
        except OSError:
            pass
    return dosya


def _gecici_rutin_dosyasi():
    """Onizlemenin rutin dosyasi (onizleme hep RUTINLER ile baslar)."""
    return _gecici_dosya("rutinler")


EV_AGI_KODLARI = (evagi.EVDE, evagi.BASKA_AG, evagi.AG_YOK, evagi.OKUNAMADI,
                  evagi.OGRENILMEDI)


class SahteEvAgi:
    """evagi.EvAgi'nin sunucunun ve takibin kullandigi yuzu (denetle, ozet);
    aga bakmaz, `kod` ne denirse onu soyler. kod None: denetim hic yok."""

    def __init__(self, kod=evagi.EVDE):
        self.kod = kod

    def denetle(self, taze=False, durt=True):
        if self.kod is None:
            return None
        return evagi.Durum(self.kod, evagi._EVDE_DEGERI[self.kod],
                           evagi.MESAJLAR[self.kod])

    def ozet(self):
        d = self.denetle()
        if d is None:
            return None
        return {"evde": d.evde, "durum": d.kod, "mesaj": d.mesaj,
                "zaman": int(time.time())}


class SahteOnarici:
    """onarim.Onarici'nin SaglikTakibi'nin kullandigi yuzu (kos,
    eski_adresler, ev_agi_durumu, ev_agi_denetle). Hicbir sey aranmaz, aga
    cikilmaz; sonuc sozlukleri gercek Onarici.kos ile ayni bicimdedir.

    Senaryo: elle baslatilan (zorla) ilk tur ONARILAN lambayi "baska adreste
    bulur" (lamba calismaya baslar); bulunamayan cihazlar kopuk kalir.
    Kesin ev aginda degilken yerel cihazlar yoklanmaz (ag_yok)."""

    ONARILAN = "sari_lamba"
    ESKI_ADRES, YENI_ADRES = "192.0.2.17", "192.0.2.23"
    SURE_SN = 2.5

    def __init__(self, suruculer, cihazlar, ev_agi, bekle=time.sleep):
        self._suruculer, self._cihazlar = suruculer, cihazlar
        self._ev_agi, self._bekle = ev_agi, bekle

    def eski_adresler(self):
        return set()

    def ev_agi_durumu(self):
        return self._ev_agi.ozet()

    def ev_agi_denetle(self):
        return self._ev_agi.denetle()

    def _sonuc(self, durum, mesaj, **ek):
        return dict({"durum": durum, "mesaj": mesaj, "hata": None,
                     "istisna": None, "cevap": None, "eski_adres": None,
                     "yeni_adres": None, "ogrenilen": [],
                     "onarilabilir": True, "kimlik_turu": "MAC adresi",
                     "kimlik_var": True, "kalici": None}, **ek)

    def _tek(self, kimlik, zorla, disarida):
        nesne = self._suruculer[kimlik]
        if disarida and ag_.yerel_cihaz(self._cihazlar.get(kimlik)):
            return self._sonuc("ag_yok", "%s; cihaz yoklanmadı" % disarida)
        try:
            sessiz = nesne.saglik()
        except Exception as hata:
            if zorla and kimlik == self.ONARILAN and hasattr(nesne, "fis"):
                nesne.fis = True        # "yeni adreste" cevap veriyor
                return self._sonuc(
                    "onarildi", "yeni adreste bulundu, adres güncellendi",
                    cevap=True, kalici=True, eski_adres=self.ESKI_ADRES,
                    yeni_adres=self.YENI_ADRES)
            return self._sonuc("kopuk", "cevap vermiyor, ağda da bulunamadı",
                               hata=str(hata), istisna=hata, cevap=False)
        if sessiz == surucu_.KAPALI:      # kapali TV: gercek onarici gibi
            return self._sonuc("kapali", "cevap vermiyor — kapalı olabilir",
                               cevap=False)
        return self._sonuc("tamam", "cevap veriyor", cevap=True)

    def kos(self, kimlikler=None, zorla=False, uygula=True, evde_say=False):
        if zorla:
            self._bekle(self.SURE_SN)   # elle tur "ariyor" gibi surer
        d = self._ev_agi.denetle()
        disarida = d.mesaj if d is not None and d.evde is False else None
        hedef = list(self._suruculer) if kimlikler is None else kimlikler
        sonuclar = {k: self._tek(k, zorla, disarida) for k in hedef}
        if zorla:
            sunucu._durum_unut()        # onarilan cihaz hemen sorulsun
        return sonuclar


# --- erisim: bellekte izin listesi + son gorulenler (hepsi uydurma) ---

SUNUCU_ADRESI = "192.0.2.2"
_IPAD = "Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X)"
_ANDROID = "Mozilla/5.0 (Linux; Android 14; Pixel 8)"
_IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)"
_WINDOWS = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
# (adres, MAC, kac saniye once goruldu | None, User-Agent, izinli adi | None)
ZIYARETLER = [
    ("192.0.2.33", "3c:22:fb:00:53:03", None, None, "Eski dizüstü"),
    ("192.0.2.1", "f0:9f:c2:00:53:09", 3 * 86400 + 4000, None, None),
    ("192.0.2.32", "d0:17:c2:00:53:02", 3 * 86400, _ANDROID,
     "Mutfak telefonu"),
    ("192.0.2.42", "8c:16:45:00:53:42", 26 * 3600, _WINDOWS, None),
    ("192.0.2.31", "a4:83:e7:00:53:01", 2 * 3600, _IPAD, "Salon tableti"),
    ("192.0.2.41", "5c:02:14:00:53:41", 5 * 60, _IPHONE, None),
]
IZINLI_ORNEK = ("a4:83:e7:00:53:01", "Salon tableti")   # EV_DEMO_DUZEY=izinli


def erisim_kur(kilit=False):
    """Gercek erisim.Erisim, dosyasiz (hicbir sey yazilmaz) ve sahte komsu
    tablosuyla; izin listesi ve "son gorulenler" ZIYARETLER'den doldurulur."""
    geri = [0.0]
    tablo = {adres: mac.replace(":", "") for adres, mac, *_ in ZIYARETLER}
    e = erisim_.Erisim(dosya=None, tablo_oku=lambda: dict(tablo),
                       kilit=kilit, saat=lambda: time.time() - geri[0])
    geri[0] = 9 * 86400
    for _, mac, _, _, ad in ZIYARETLER:
        if ad:
            e.izin_ver(mac, ad)
    for adres, _, once, ua, _ in ZIYARETLER:    # eskiden yeniye
        if once is not None:
            geri[0] = once
            e.tani(adres, SUNUCU_ADRESI, ua=ua)
    geri[0] = 0.0
    return e


TAKIP = None                 # kur() doldurur
ONARICI = None
EV_AGI = None
KAMERA = None                # ev.kamera.Kamera (sahte gecit + sahte surucu)
ONAR_KIPI = "sahte"
AYAR = {"duzey": "yonetici", "yabanci": False, "kahve_uzak": False}
DUZEYLER = (erisim_.YONETICI, erisim_.IZINLI, erisim_.MISAFIR)
ESKI_SUNUCUDA_OLMAYAN = ("/onar", "/erisim", "/erisim/cihazlar",
                         "/erisim/izin", "/erisim/kaldir")
def sonraki_an(zaman, simdi=None):
    """Zamanli rutinin GOSTERILECEK bir sonraki ani (epoch sn) | None.
    Onizlemede hicbir rutin kendiliginden kosmaz (sunucuya zaman isleyicisi
    takilmaz, "sonraki" null gelir); bu yalniz etiket icindir. Gun batimi /
    dogumu ev.gunes'in internetsiz hesabindan."""
    dilim = gunes.dilim_oku({})
    simdi = simdi or datetime.datetime.now(dilim)
    try:
        for fark in range(9):
            tarih = (simdi + datetime.timedelta(days=fark)).date()
            gunler = zaman.get("gunler")
            if gunler and ("pzt", "sal", "car", "per", "cum", "cmt",
                           "paz")[tarih.weekday()] not in gunler:
                continue
            if zaman.get("tur") == "saat":
                saat, dakika = zaman["saat"].split(":")
                an = datetime.datetime(tarih.year, tarih.month, tarih.day,
                                       int(saat), int(dakika), tzinfo=dilim)
            else:
                an = gunes.hesapla(tarih, None, dilim)[
                    "batis" if zaman.get("tur") == "gun_batimi" else "dogus"]
                if an is None:
                    continue
                an += datetime.timedelta(minutes=zaman.get("kayma_dk", 0))
            if an > simdi:
                return int(an.timestamp())
    except (KeyError, TypeError, ValueError):
        pass
    return None


def mod_tak():
    """Aktif mod takibini (ev/mod.py, GERCEK kod) sunucuya takar: "film
    modu" bayragi ve bitis adimlari ("mod_bitis" satirlari) onizlemede de
    gorunur. Surekli dongu burada islemez (onu tetikleyen saat yok). Durum
    dosyasi gecici klasorde. kur() bunu KENDILIGINDEN yapmaz: calistir()
    cagirir (testler sunucunun mod durumunu kendileri yonetir)."""
    sunucu._MOD = mod_.ModTakibi(
        lambda: sunucu._RUTINLER, sunucu._rutin_ev, sunucu._cihaz_eylem,
        durum_dosyasi=_gecici_dosya("mod"), izin=lambda *_: True,
        gunluk=lambda satir: None)
    return sunucu._MOD


def kamera_tak():
    """/kamera yollarini acar: sunucunun istek isleyicisine kur()'un
    hazirladigi kamerayi (GERCEK ev.kamera.Kamera; altinda SahteGecit ve
    SahteXiaomiKamera) takar. Sunucu kamerayi sinif ozelliginde tuttugu icin
    kur() bunu KENDILIGINDEN yapmaz: calistir() cagirir (testler kendileri
    takar ve geri alir). Gercek servisteki acilista_kur() KULLANILMAZ: o
    gercek gecidi kurar ve cikis isleyicileri kaydeder."""
    sunucu.Istek.kamera = KAMERA
    return KAMERA


def _kamera_yolu(yol):
    return yol == "/kamera" or yol.startswith("/kamera/")


class DemoIstek(sunucu.Istek):
    """Sunucunun kendi istek isleyicisi (kapilar, CSP, butun yollar). Ekler:
    onizleme dugmeleri (POST /demo), secilen erisim duzeyi ve "eski sunucu"
    kipi."""

    def _kimlik(self):
        duzey = AYAR["duzey"]
        if duzey == erisim_.IZINLI:
            return erisim_.Kimlik(erisim_.IZINLI,
                                  IZINLI_ORNEK[0].replace(":", ""),
                                  IZINLI_ORNEK[1])
        if duzey == erisim_.MISAFIR:
            return erisim_.Kimlik(erisim_.MISAFIR, None, None)
        return super()._kimlik()

    def _bu_makineden(self):
        return (not AYAR["yabanci"] and not AYAR["kahve_uzak"]
                and super()._bu_makineden())

    def _ev_lanindan(self):
        # Onizleme 127.0.0.1'de: kahve baslatma kapisi ev agindaki bir
        # telefon gibi gecer; "kahve_uzak" Tailscale'den gelmis gibi (403).
        return not AYAR["kahve_uzak"]

    def do_POST(self):
        if self.path == "/demo":
            self._isle_demo()
        else:
            super().do_POST()

    def _isle_demo(self):
        """Onizleme dugmeleri — kapilardan ONCE (yabanci / kilit acikken de
        geri alinabilsin); yine de Host / Origin denetimi uygulanir."""
        try:
            self._kapi(post=True)
            govde = self._json_govde(1024)
            if not isinstance(govde, dict):
                raise sunucu.IstekHatasi(400, "nesne bekleniyor")
            self._gonder(200, ayarla(**govde))
        except sunucu.IstekHatasi as hata:
            self._gonder(hata.kod, {"hata": hata.mesaj})
        except (TypeError, ValueError) as hata:
            self._gonder(400, {"hata": str(hata)})

    def _get(self, yol):
        if ONAR_KIPI == "yok" and (yol in ESKI_SUNUCUDA_OLMAYAN
                                   or _kamera_yolu(yol)):
            raise sunucu.IstekHatasi(404, "boyle bir yol yok")
        elif ONAR_KIPI == "yok" and yol == "/saglik":
            self._gonder(200, {kimlik: {"kopuk": s.get("kopuk"),
                                        "hata": s.get("hata")}
                               for kimlik, s in
                               sunucu._saglik_ozeti(self.g).items()})
        elif yol == "/rutinler":
            # sunucuda "sonraki" null (zaman isleyicisi yok): etiket icin
            # onizleme kendi hesabini koyar
            ozet = sunucu._rutin_ozeti(self.g)
            for kayit in ozet.values():
                if "zaman" in kayit:
                    kayit["sonraki"] = sonraki_an(kayit["zaman"])
            self._gonder(200, ozet)
        else:
            super()._get(yol)

    def _post(self, yol):
        if ONAR_KIPI == "yok" and (yol in ESKI_SUNUCUDA_OLMAYAN
                                   or _kamera_yolu(yol)):
            self._govde()
            raise sunucu.IstekHatasi(404, "boyle bir yol yok")
        super()._post(yol)


def onar_kipi(ortam=os.environ):
    kip = (ortam.get("EV_DEMO_ONAR") or "sahte").strip().lower()
    return kip if kip in ("sahte", "yok") else "sahte"


def _secenek(ortam, ad, gecerli, varsayilan):
    deger = (ortam.get(ad) or "").strip().lower()
    return deger if deger in gecerli else varsayilan


def kamera_hali():
    """Onizleme dugmesinin su anki konumu (KAMERA_HALLERI'nden biri)."""
    surucu = sunucu._SURUCULER[KAMERA_KIMLIGI]
    if KAMERA.gecit.neden:
        return "kurulmamis"
    if surucu._hal != "hazir":
        return surucu._hal
    return "hazir" if surucu._d["guc"] else "kapali"


def ayarla(ev_agi=None, duzey=None, kilit=None, yabanci=None, supurge=None,
           kamera=None, kahve=None, kahve_uzak=None, tv=None, klima=None):
    """Onizlemenin calisirken degisen dugmeleri -> son hal. Verilmeyen
    dugme oldugu gibi kalir; bilinmeyen deger ValueError."""
    if ev_agi is not None:
        if ev_agi != "yok" and ev_agi not in EV_AGI_KODLARI:
            raise ValueError("ev_agi: " + ", ".join(EV_AGI_KODLARI) + ", yok")
        EV_AGI.kod = None if ev_agi == "yok" else ev_agi
        TAKIP.kontrol_turu()    # dongu yok: etiketler (ag_yok) simdi yenilensin
        sunucu._durum_unut()
    if duzey is not None:
        if duzey not in DUZEYLER:
            raise ValueError("duzey: " + ", ".join(DUZEYLER))
        AYAR["duzey"] = duzey
    if kilit is not None:
        sunucu._ERISIM.kilit = bool(kilit)
    if yabanci is not None:
        AYAR["yabanci"] = bool(yabanci)
    if supurge is not None:
        sunucu._SURUCULER["supurge"]._ayarla(
            **{alan: int(deger) for alan, deger in dict(supurge).items()
               if alan in ("durum", "hata", "pil", "yarim", "inat", "harita",
                           "baglanti")})
        sunucu._durum_unut(["supurge"])
        if "harita" in supurge:
            # harita ayari hemen gorunsun (servisin bekleme suresi beklenmez);
            # "harita yok"ta diskteki son harita da gider
            supurge_harita.unut()
            dosya = supurge_harita.durum_dizini() / "dreame_harita_supurge.json"
            if not int(supurge["harita"]) and dosya.exists():
                dosya.unlink()
    if kahve is not None:
        if kahve not in KAHVE_HALLERI:
            raise ValueError("kahve: " + ", ".join(KAHVE_HALLERI))
        sunucu._SURUCULER["kahve"]._oturum_al().hal_ver(kahve)
        sunucu._durum_unut(["kahve"])
    if kahve_uzak is not None:
        AYAR["kahve_uzak"] = bool(kahve_uzak)
    tv_hal = sunucu._SURUCULER["tv"]._sahte
    if tv is not None:
        if tv not in TV_HALLERI:
            raise ValueError("tv: " + ", ".join(TV_HALLERI))
        tv_hal.kip, tv_hal.acilis_ani = tv, 0.0
        sunucu._SURUCULER["tv"]._kapali_bitis = 0.0
        sunucu._durum_unut(["tv"])
    if klima is not None:
        klima_ayarla(dict(klima))
    if kamera is not None:
        if kamera not in KAMERA_HALLERI:
            raise ValueError("kamera: " + ", ".join(KAMERA_HALLERI))
        surucu = sunucu._SURUCULER[KAMERA_KIMLIGI]
        surucu._hal = kamera if kamera in (
            "internet_yok", "giris_dusmus", "ulasilamiyor",
            "bilinmiyor") else "hazir"
        surucu._d["guc"] = kamera != "kapali"
        KAMERA.gecit.neden = (SahteGecit.KURULMAMIS
                              if kamera == "kurulmamis" else None)
        KAMERA._ayar = None         # ozet 30 sn onbellekli: simdi tazelensin
        TAKIP.kontrol_turu()
        sunucu._durum_unut([KAMERA_KIMLIGI])
    return {"ev_agi": EV_AGI.kod or "yok", "duzey": AYAR["duzey"],
            "kilit": bool(sunucu._ERISIM.kilit), "yabanci": AYAR["yabanci"],
            "kahve_uzak": AYAR["kahve_uzak"],
            "kamera": kamera_hali(),
            "kamera_istekleri": dict(KAMERA.gecit.sayac),
            "tv": tv_hal.ozet(),
            "klima": klima_hali()}


def klima_ayarla(ayar):
    """POST /demo {"klima": {...}}: kopuk (ulasilamayan klima), gecikme
    (yazmanin okunmasi kac sn gec; gercekte ~3), dis_sicaklik (False:
    klima disarinin sicakligini bildirmiyor), oda (odanin sicakligi, °C)."""
    k = sunucu._SURUCULER["klima"]
    bilinmeyen = set(ayar) - {"kopuk", "gecikme", "dis_sicaklik", "oda"}
    if bilinmeyen:
        raise ValueError("klima: kopuk, gecikme, dis_sicaklik, oda")
    if "oda" in ayar:
        oda = ayar["oda"]
        if (not isinstance(oda, (int, float)) or isinstance(oda, bool)
                or not 0 <= oda <= 40):
            raise ValueError("klima.oda: 0-40 °C")
        k._oda_ayarla(float(oda))
    if "gecikme" in ayar:
        gecikme = ayar["gecikme"]
        if (not isinstance(gecikme, (int, float)) or isinstance(gecikme, bool)
                or not 0 <= gecikme <= 30):
            raise ValueError("klima.gecikme: 0-30 sn")
        k.GECIKME_SN = float(gecikme)
        k._simdiden()       # yeni gecikme gecmise uygulanmaz: su anki hal gorunur
    if "kopuk" in ayar:
        k.kopuk = bool(ayar["kopuk"])
    if "dis_sicaklik" in ayar:
        k._dis_ayarla(bool(ayar["dis_sicaklik"]))
    sunucu._durum_unut(["klima"])


def klima_hali():
    k = sunucu._SURUCULER["klima"]
    return {"kopuk": k.kopuk, "gecikme": k.GECIKME_SN}


def kapanma_tak(tik_sn=None):
    """"N dakika sonra kapat" dongusu (ev/kapanma.py, GERCEK kod): kayitlar
    bellekte (kur() oyle kurar, dosya yazilmaz); vakti gelince sahte cihazi
    sunucunun kendi yolundan kapatir. kur() KENDILIGINDEN baslatmaz:
    calistir() cagirir (testler kendileri baslatip durdurur)."""
    from ev import kapanma as kapanma_
    return kapanma_.baslat(
        sunucu._KAPANMA, sunucu._kapanma_kapat, sunucu._kapanma_durum,
        izin=lambda kimlik: not sunucu._ulasilamayanlar([kimlik]),
        **({"tik_sn": tik_sn} if tik_sn is not None else {}))


TV_HALLERI = ("acik", "kapali", "eslesme_yok")


def kur(salon=None, onar=None, ortam=os.environ):
    global TAKIP, ONARICI, EV_AGI, ONAR_KIPI, KAMERA
    gizli = {"webos_anahtar": "sahte-anahtar", KLIMA_TOKENI: "sahte-token",
             "sahte_miio_token": "0" * 32}
    cihazlar = {kimlik: cihaz for kimlik, (cihaz, _) in TANIMLAR.items()}
    suruculer = {kimlik: sinif(cihaz, gizli)
                 for kimlik, (cihaz, sinif) in TANIMLAR.items()}
    # Saglik dongusu baslatilmaz; gecmis burada, saati geri alinmis birkac
    # turla bir kez kurulur (ag yok): ONARILAN lamba 14 dk once cevap
    # vermis, 12 dakikadir kopuk; oteki kopuk hic cevap vermemis.
    geri = [14 * 60]
    KAMERA = kamera_.Kamera(cihazlar[KAMERA_KIMLIGI],
                            suruculer[KAMERA_KIMLIGI], SahteGecit(), gizli,
                            kimlik=KAMERA_KIMLIGI)
    EV_AGI = SahteEvAgi()
    ONARICI = SahteOnarici(suruculer, cihazlar, EV_AGI)
    TAKIP = saglik.SaglikTakibi(suruculer, cihazlar, onarici=ONARICI,
                                saat=lambda: time.time() - geri[0])
    onarilan = suruculer[SahteOnarici.ONARILAN]
    onarilan.fis = True
    TAKIP.kontrol_turu()
    onarilan.fis = False
    geri[0] = 12 * 60
    for _ in range(3):
        TAKIP.kontrol_turu()
    geri[0] = 0
    TAKIP.kontrol_turu()
    sunucu.kur(cihazlar, gizli, suruculer,
               {ad: dict(r) for ad, r in RUTINLER.items()}, TAKIP,
               krokiler=({kroki_odasi(salon): Path(salon)} if salon
                         else {"salon": ornek_kroki()}),
               rutin_dosyasi=_gecici_rutin_dosyasi(),
               erisim=erisim_kur(erisim_.kilit_acik(
                   {"EV_ERISIM_KILIT": ortam.get("EV_DEMO_KILIT")})),
               oda_dosyasi=ODA_DOSYASI)
    # supurge haritasi: diske yazilirsa gecici klasore; iptal beklemesi kisa
    if supurge_harita.DURUM_DIZINI is None:
        supurge_harita.DURUM_DIZINI = tempfile.mkdtemp(
            prefix="onizleme-harita-")
    supurge_harita.unut()
    dreame.IPTAL_BEKLEME_SN = 0.6
    ONAR_KIPI = onar or onar_kipi(ortam)
    AYAR.update(duzey=_secenek(ortam, "EV_DEMO_DUZEY", DUZEYLER,
                               erisim_.YONETICI), yabanci=False,
                kahve_uzak=False)
    ev_agi = _secenek(ortam, "EV_DEMO_EV_AGI", EV_AGI_KODLARI + ("yok",),
                      evagi.EVDE)
    if ev_agi != evagi.EVDE:    # once evdeydik (gecmis dolu), sonra bu hal
        ayarla(ev_agi=ev_agi)


def sunucu_olustur(port=PORT):
    """Yalniz 127.0.0.1; isleyici DemoIstek (sahte /onar dahil)."""
    return ThreadingHTTPServer(("127.0.0.1", port), DemoIstek)


def calistir(port=PORT, salon=None):
    kur(salon)
    mod_tak()
    kamera_tak()
    kapanma_tak()
    s = sunucu_olustur(port)
    print("Panel onizleme (SAHTE cihazlar): http://127.0.0.1:%d/  "
          "(Ctrl+C ile durdur)" % s.server_address[1])
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        s.shutdown()


if __name__ == "__main__":
    secenekler = argparse.ArgumentParser(
        description="Ev panelini sahte cihazlarla acar (yalniz 127.0.0.1).")
    secenekler.add_argument(
        "--salon", metavar="KLASOR",
        help="kroki klasoru (<oda>-cihazlar.json + <oda>-plan.svg, "
             "ev.arac.kroki_ciz yazar); cizim kendi odasinin adiyla "
             "gorunur. Verilmezse ornek salon "
             "(ev/salon/salon-kroki-cihazlar.ornek.json)")
    calistir(salon=secenekler.parse_args().salon)
