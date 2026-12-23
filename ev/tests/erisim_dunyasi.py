"""Erisim testlerinin ortak sahte evi (test dosyasi degil, yardimci).

Iki dunya:
  A  `ozel` cihazi HIC OLMAMIS ev: lamba + TV, bir rutin, test krokisi.
  B  ayni ev + iki `ozel` cihaz (salonda kamera, kilerde kasa), kamerayi
     kullanan bir rutin, krokide kamera isareti ve krokide `ozel` isaretli
     bir kayit; ayrica /kamera yollarinin arkasinda sahte bir goruntu
     gecidi (SahteKamera — A'da Istek.kamera None'dir).
Misafir icin B'nin her yaniti A'ninkiyle AYNI olmali (bkz.
test_sunucu_erisim_yollar.py); izinli ve yonetici B'de her seyi gorur.

Her sey sahte: suruculer cagrilari yazar, komsu tablosu sozluktur, saatler
sabittir; sunucu 127.0.0.1'de bos bir kapida kosar. Istegin "kimden
geldigi" testte ES basligiyla soylenir — yalniz burada yamalanan
Istek._uclar okur; gercek sunucu hicbir basliga bakmaz (testi var).
"""
import http.client
import json
import threading
from pathlib import Path

from ev import erisim, saglik, sunucu
from ev import kamera as kamera_
from ev.surucu import Surucu

VERI = Path(__file__).resolve().parent / "veri" / "salon"

BEN = "192.168.1.74"                # sunucunun ag adresi
TELEFON = "192.168.1.25"            # izin verilecek cihaz
TELEFON_MAC = "a4:83:e7:11:22:33"
YABANCI = "192.168.1.77"            # izinsiz cihaz
YABANCI_MAC = "5c:02:14:aa:bb:cc"
HALK = "192.168.1.30"               # ev halki (izin listesinde, duzey ev_halki)
HALK_MAC = "3c:22:fb:44:55:66"
ES = "X-Sahte-Es"                   # yalniz testte: istegin geldigi adres

KAMERA_ADRESI = "10.0.0.66"
ZAMAN = 1_800_000_000.0

# B'de olup misafirin HICBIR yanitinda gecmemesi gereken metinler. (Cihaz
# ve rutin kimlikleri, takma adlar burada yok: "bilinmeyen cihaz: kamera"
# gibi yanitlar istemcinin kendi yazdigini yankilar; onlari A/B
# karsilastirmasi yakalar.)
KANARYALAR = ("Bebek kamerası", "Kasa kilidi", "Kiler", KAMERA_ADRESI,
              "10.0.0.67", "Evden çıkış", "Gizli sensör", "gizli_sensor",
              "kamera_isareti", "Kamera köşesi", "kamera_kosesi", "ozel")


class SahteCihaz(Surucu):
    """Gercek Surucu alt sinifi: eylem listesi gercek yoldan cikar."""

    def __init__(self, cihaz, bozuk=False):
        super().__init__(cihaz, {})
        self.cagrilar = []
        self.yoklama = 0
        self._bozuk = bozuk

    def ac(self):
        self.cagrilar.append(("ac", None))

    def kapat(self):
        self.cagrilar.append(("kapat", None))

    def parlaklik(self, deger):
        self.cagrilar.append(("parlaklik", deger))

    def durum(self):
        self.cagrilar.append(("durum", None))
        return {"acik": True}

    def saglik(self):
        self.yoklama += 1
        if self._bozuk:
            raise OSError("%s ulasilamadi (%s)" % (self.cihaz["ad"],
                                                   self.cihaz["adres"]))


class SahteKamera:
    """ev.kamera.Kamera yerine (/kamera yollarinin arkasi): istekleri yazar,
    hazir yanit doner. Yanitlar kanarya tasir: misafire sizarsa A/B
    karsilastirmasi yakalar. Gercek go2rtc / ag / hesap yok."""
    JPEG = b"\xff\xd8\xff\xe0" + b"k" * 64

    def __init__(self, kimlik="kamera"):
        self.kimlik = kimlik
        self.istekler = []      # (yontem, yol, sorgu, govde)
        self.kapatma = 0        # kapat() kac kez cagrildi (go2rtc durdurma)
        self.yanitlar = {
            "/kamera": kamera_.Yanit(200, "application/json", {
                "durum": "hazir", "kamera": {"ad": "Bebek kamerası"}}),
            "/kamera/kare.jpg": kamera_.Yanit(200, "image/jpeg", self.JPEG),
            "/kamera/canli.m3u8": kamera_.Yanit(
                200, "application/vnd.apple.mpegurl", b"#EXTM3U\n"),
            "/kamera/hls/segment.m4s": kamera_.Yanit(
                200, "video/iso.segment", b"\0\0\0\x08moof"),
            "/kamera/eylem/kapat": kamera_.Yanit(200, "application/json",
                                                 {"tamam": True}),
            "/kamera/anons": kamera_.Yanit(200, "application/json",
                                           {"tamam": True}),
        }

    def istek_isle(self, yontem, yol, sorgu=None, govde=b""):
        self.istekler.append((yontem, yol, sorgu, govde))
        return self.yanitlar.get(yol, kamera_.YOK)

    def kapat(self):
        self.kapatma += 1


def _cihaz(ad, oda, tur, adres, **ek):
    return dict({"ad": ad, "oda": oda, "tur": tur, "surucu": "sahte",
                 "adres": adres, "takma_adlar": []}, **ek)


def cihazlar(ozelli):
    kayit = {
        "lamba": _cihaz("Lamba", "Salon", "isik", "10.0.0.5",
                        kroki="tv_sol_lamba"),
        "tv": _cihaz("Televizyon", "Salon", "tv", "10.0.0.6", kroki="tv")}
    if ozelli:
        kayit["kamera"] = _cihaz(
            "Bebek kamerası", "Salon", "kamera", KAMERA_ADRESI, ozel=True,
            kroki="kamera_isareti", takma_adlar=["gözcü"])
        kayit["kasa"] = _cihaz("Kasa kilidi", "Kiler", "diger", "10.0.0.67",
                               ozel=True)
    return kayit


def rutinler(ozelli):
    kayit = {"iyi_geceler": {
        "baslik": "İyi geceler", "tetik": ["iyi geceler"],
        "eylemler": [{"cihaz": "lamba", "eylem": "kapat"}]}}
    if ozelli:
        kayit["evden_cikis"] = {
            "baslik": "Evden çıkış", "tetik": ["evden çıkıyorum"],
            "eylemler": [{"cihaz": "lamba", "eylem": "kapat"},
                         {"cihaz": "kamera", "eylem": "ac"}]}
    return kayit


def kroki_klasoru(hedef, ozelli):
    """Test krokisinin kopyasi; ozelli ise kamera isareti ve krokinin
    kendisinde `ozel` isaretli (kayitta karsiligi olmayan) bir cihaz eklenir."""
    hedef = Path(hedef)
    hedef.mkdir(parents=True)
    veri = json.loads((VERI / "salon-cihazlar.json").read_text(
        encoding="utf-8"))
    svg = (VERI / "salon-plan.svg").read_text(encoding="utf-8")
    if ozelli:
        veri["cihazlar"] += [
            {"no": 10, "id": "kamera_isareti", "ad": "Bebek kamerası",
             "tur": "kamera", "x": 30, "y": 30},
            {"no": 11, "id": "gizli_sensor", "ad": "Gizli sensör",
             "tur": "diger", "x": 50, "y": 50, "ozel": True}]
        veri["bolgeler"][-1]["cihazlar"] += ["kamera_isareti", "gizli_sensor"]
        # yalniz `ozel` cihazlari tutan bolge: adi bile misafire gitmemeli
        veri["bolgeler"].insert(1, {
            "id": "kamera_kosesi", "ad": "Kamera köşesi", "duvar": "masa",
            "cihazlar": ["kamera_isareti", "gizli_sensor"]})
        svg = svg.replace("</svg>", (
            '<g id="cihaz-kamera_isareti"><circle cx="30" cy="30" r="9"/></g>'
            '<g id="cihaz-gizli_sensor"><circle cx="50" cy="50" r="9"/></g>'
            "</svg>"))
    (hedef / "salon-cihazlar.json").write_text(
        json.dumps(veri, ensure_ascii=False), encoding="utf-8")
    (hedef / "salon-plan.svg").write_text(svg, encoding="utf-8")
    return hedef


class Ev:
    """Kurulu sahte ev + calisan sunucu."""

    def __init__(self, tmp_path, monkeypatch, ozelli=True, kilit=False,
                 erisimli=True, ev_halkli=False):
        """ev_halkli: HALK cihazi izin listesine "ev_halki" duzeyiyle girer
        (verilmezse HALK da misafirdir)."""
        tmp_path = Path(tmp_path)
        tmp_path.mkdir(parents=True, exist_ok=True)
        (tmp_path / "panel.html").write_text("<!doctype html>PANEL",
                                             encoding="utf-8")
        monkeypatch.setattr(sunucu, "KOK", tmp_path)
        # ES basligi yoksa GERCEK _uclar calisir (o da karsi ucu
        # Istek._istemci'den okur): gercek dikisler testte de devrede.
        gercek_uclar = sunucu.Istek._uclar
        monkeypatch.setattr(
            sunucu.Istek, "_uclar",
            lambda istek: ((istek.headers.get(ES), BEN)
                           if istek.headers.get(ES)
                           else gercek_uclar(istek)))
        self.cihazlar = cihazlar(ozelli)
        # /kamera yollarinin arkasi: B'de sahte gecit, A'da hic yok.
        self.kamera = SahteKamera() if ozelli else None
        monkeypatch.setattr(sunucu.Istek, "kamera", self.kamera)
        self.suruculer = {
            kimlik: SahteCihaz(c, bozuk=(kimlik == "kamera"))
            for kimlik, c in self.cihazlar.items()}
        self.rutin_dosyasi = tmp_path / "rutinler.json"
        self.rutin_dosyasi.write_text(
            json.dumps(rutinler(ozelli), ensure_ascii=False), encoding="utf-8")
        self.takip = saglik.SaglikTakibi(
            self.suruculer, self.cihazlar, esik=1, saat=lambda: ZAMAN,
            sayac=lambda: ZAMAN, arkada=lambda islev: islev())
        self.takip.kontrol_turu()       # /saglik dolu olsun
        self.takip.elle_baslat()        # GET /onar'da son tur olsun
        self.tablo = {TELEFON: TELEFON_MAC.replace(":", ""),
                      YABANCI: YABANCI_MAC.replace(":", ""),
                      HALK: HALK_MAC.replace(":", "")}
        self.erisim_dosyasi = tmp_path / "erisim.json"
        self.erisim = None
        if erisimli:
            self.erisim = erisim.Erisim(
                dosya=self.erisim_dosyasi, tablo_oku=lambda: dict(self.tablo),
                kilit=kilit, saat=lambda: ZAMAN, sayac=lambda: ZAMAN)
            self.erisim.izin_ver(TELEFON_MAC, "Deniz telefon")
            if ev_halkli:
                self.erisim.izin_ver(HALK_MAC, "Ev arkadaşı",
                                     duzey=erisim.EV_HALKI)
        sunucu.kur(self.cihazlar, {"bir_token": "COK-GIZLI"}, self.suruculer,
                   rutinler(ozelli), self.takip,
                   krokiler={"salon": kroki_klasoru(tmp_path / "kroki",
                                                    ozelli)},
                   rutin_dosyasi=self.rutin_dosyasi, erisim=self.erisim)
        self._sunucu = sunucu.sunucu_olustur(port=0)
        self.port = self._sunucu.server_address[1]
        threading.Thread(target=self._sunucu.serve_forever, daemon=True,
                         kwargs={"poll_interval": 0.02}).start()

    def kapat(self):
        self._sunucu.shutdown()
        self._sunucu.server_close()

    def ham(self, yontem, yol, govde=None, es=None, basliklar=None):
        """(kod, govde metni, yanit). es: istegin geldigi adres; None =
        gercekten bu makine (127.0.0.1)."""
        basliklar = dict(basliklar or {})
        if es:
            basliklar[ES] = es
        if isinstance(govde, (dict, list)):
            govde = json.dumps(govde).encode("utf-8")
            basliklar.setdefault("Content-Type", "application/json")
        elif isinstance(govde, str):
            govde = govde.encode("utf-8")
        baglanti = http.client.HTTPConnection("127.0.0.1", self.port,
                                              timeout=5)
        try:
            baglanti.request(yontem, yol, body=govde, headers=basliklar)
            yanit = baglanti.getresponse()
            # (ikili yanit — kamera karesi — de metne cevrilebilsin)
            return (yanit.status, yanit.read().decode("utf-8", "replace"),
                    yanit)
        finally:
            baglanti.close()

    def json(self, yontem, yol, govde=None, es=None, basliklar=None):
        kod, metin, _ = self.ham(yontem, yol, govde, es, basliklar)
        return kod, json.loads(metin)

    def ozel_cagrilar(self):
        """`ozel` cihazlarin suruculerine gelen eylemler (saglik yoklamasi
        haric — o eylem degil) + goruntu gecidine (/kamera) ulasan her sey."""
        return [(kimlik, cagri) for kimlik in ("kamera", "kasa")
                if kimlik in self.suruculer
                for cagri in self.suruculer[kimlik].cagrilar] + (
            [("kamera", ("gecit",) + istek[:2])
             for istek in self.kamera.istekler]
            + [("kamera", ("gecit", "kapat"))] * self.kamera.kapatma
            if self.kamera is not None else [])

