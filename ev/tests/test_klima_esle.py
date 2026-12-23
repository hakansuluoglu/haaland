"""Samsung klima eslestirme araci — sahte klima, sahte dinleyici, gecici
dosyalar; gercek ag YOK."""
import errno
import json
import os
import socket
import ssl
import stat

import pytest

from ev import surucu
from ev.arac import klima_esle
from ev.suruculer import samsung_klima as sk

TOKEN = "GIZLI-klima-token-0123456789"
ADRES = "192.0.2.6"
YEREL = "192.0.2.50"
TOKEN_ADI = "samsung_klima_token_192_0_2_6"
PARMAK_IZI = "ab" * 32
DURUM = {"Devices": [{
    "id": "0", "description": "TP6X_RAC_16K",
    "Operation": {"power": "On"},
    "Mode": {"modes": ["Cool"], "options": ["Comode_Off"],
             "supportedModes": ["Cool", "Dry", "Wind", "Auto"]},
    "Temperatures": [{"current": 24.0, "desired": 22.0, "id": "0",
                      "maximum": 30, "minimum": 16, "unit": "Celsius"}],
    "Wind": {"direction": "Fix", "maxSpeedLevel": 4, "speedLevel": 0}}]}

# Klimanin 8889'a yaptigi geri arama (openHAB forumundaki kayitla ayni
# bicim: POST /devicetoken/response, JSON govde, X-API-Version basligi).
GERI_ARAMA = (
    b"POST /devicetoken/response HTTP/1.1\r\n"
    b"Host: 192.0.2.50:8889\r\n"
    b"Content-Type: application/json\r\n"
    b"X-API-Version: v1.0.0\r\n"
    b"Content-Length: %d\r\n\r\n%s")


def geri_arama(token=TOKEN):
    govde = json.dumps({"DeviceToken": token}, separators=(",", ":")).encode()
    return GERI_ARAMA % (len(govde), govde)


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("http.client.HTTPSConnection.connect", patla)
    monkeypatch.setattr("socket.create_connection", patla)
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr("socket.socket.bind", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)
    monkeypatch.setattr(sk, "_baglan", patla)


class SahteKlima:
    """sk.http_istek yerine gecer."""

    def __init__(self, gecerli=(TOKEN,), esle_kodu=200, esle_metni="",
                 durum_hatasi=None, hata=None):
        self.gecerli, self.esle_kodu = set(gecerli), esle_kodu
        self.esle_metni, self.durum_hatasi = esle_metni, durum_hatasi
        self.hata, self.istekler, self.olaylar = hata, [], None

    def __call__(self, adres, yontem, yol, govde=None, token=None,
                 sertifika=None, parmak_izi=None, port=sk.PORT, host=None,
                 basliklar=None, zamanasimi=None, yanitsiz_olur=False):
        assert adres == ADRES
        self.istekler.append({"yontem": yontem, "yol": yol, "govde": govde,
                              "token": token, "sertifika": sertifika,
                              "host": host, "basliklar": basliklar,
                              "zamanasimi": zamanasimi,
                              "yanitsiz_olur": yanitsiz_olur})
        if self.olaylar is not None:
            self.olaylar.append("%s %s" % (yontem, yol))
        if self.hata:
            raise self.hata
        if (yontem, yol) == ("POST", "/devicetoken/request"):
            return sk.Yanit(self.esle_kodu, None, self.esle_metni, True,
                            PARMAK_IZI)
        assert (yontem, yol) == ("GET", "/devices")
        if token not in self.gecerli:
            return sk.Yanit(401, {"errorCode": "0", "errorDescription":
                                  "Token is not valid"}, "", True, PARMAK_IZI)
        if self.durum_hatasi:
            raise self.durum_hatasi
        return sk.Yanit(200, DURUM, json.dumps(DURUM), True, PARMAK_IZI)

    def esleme_istekleri(self):
        return [i for i in self.istekler if i["yol"] == "/devicetoken/request"]


class SahteDinleyici:
    def __init__(self, token, olaylar):
        self.token, self.olaylar = token, olaylar
        self.kapandi, self.beklenen = False, None

    def bekle(self, sure_sn, beklenen_adres=None, saat=None):
        self.olaylar.append("bekle")
        self.beklenen = (sure_sn, beklenen_adres)
        return self.token

    def kapat(self):
        self.kapandi = True


@pytest.fixture
def ortam(monkeypatch, tmp_path):
    """Her sey sahte: klima, dinleyici, yerel IP, sertifika denetimi."""
    class Ortam:
        pass
    o = Ortam()
    o.satirlar, o.olaylar, o.sorular = [], [], []
    o.gizli = tmp_path / "gizli.json"
    o.sertifika = tmp_path / "ac14k_m.pem"
    o.sertifika.write_text("sahte\n")
    o.dinleyiciler, o.dinleyici_hatasi, o.gelen_token = [], None, TOKEN

    def yaz(satir):
        o.satirlar.append(satir)
        o.olaylar.append("yaz:" + satir)

    def sor(soru):
        o.sorular.append(soru)
        o.olaylar.append("sor")
        return ""

    def klima_kur(**secenekler):
        o.klima = SahteKlima(**secenekler)
        o.klima.olaylar = o.olaylar
        monkeypatch.setattr(sk, "http_istek", o.klima)
        return o.klima

    def dinleyici_ac(sertifika, adres, port):
        o.olaylar.append("dinleyici_ac")
        if o.dinleyici_hatasi:
            raise o.dinleyici_hatasi
        d = SahteDinleyici(o.gelen_token, o.olaylar)
        d.acilis = (sertifika, adres, port)
        o.dinleyiciler.append(d)
        return d

    def calistir(**secenekler):
        secenekler.setdefault("adres", ADRES)
        secenekler.setdefault("sertifika", str(o.sertifika))
        secenekler.setdefault("yaz", yaz)
        secenekler.setdefault("sor", sor)
        return klima_esle.calistir(gizli_dosya=o.gizli, **secenekler)

    monkeypatch.setattr(klima_esle, "dinleyici_ac", dinleyici_ac)
    monkeypatch.setattr(klima_esle, "yerel_ip", lambda hedef: YEREL)
    # sertifika dosyasi sahte: gercek TLS baglami kurulmaz
    monkeypatch.setattr(sk, "tls_baglami", lambda yol, sunucu=False: None)
    monkeypatch.setattr(sk, "sertifika_dogru_dosya_mi", lambda yol: True)
    o.klima_kur, o.calistir = klima_kur, calistir
    o.cikti = lambda: "\n".join(o.satirlar + o.sorular)
    klima_kur()
    return o


def _taslak(cikti):
    bas, son = cikti.index("\n{"), cikti.rindex("\n}")
    return json.loads(cikti[bas:son + 2])


# --- basarili eslestirme ---

def test_basarili_eslestirme_tokeni_yazar_taslak_basar(ortam, capsys):
    ortam.gizli.write_text(json.dumps({"hue_anahtar": "baska-sir"}))
    assert ortam.calistir() == 0
    assert json.loads(ortam.gizli.read_text()) == {
        "hue_anahtar": "baska-sir", TOKEN_ADI: TOKEN}
    assert stat.S_IMODE(os.stat(ortam.gizli).st_mode) == 0o600
    assert TOKEN not in ortam.cikti()      # token hicbir yere yazdirilmaz
    yakalanan = capsys.readouterr()
    assert yakalanan.out + yakalanan.err == ""
    assert ortam.dinleyiciler[0].kapandi
    taslak = _taslak(ortam.cikti())
    assert taslak == {"klima": {
        "ad": "Klima", "takma_adlar": [], "oda": "salon", "tur": "klima",
        "surucu": "samsung_klima", "adres": ADRES, "token_adi": TOKEN_ADI,
        "parmak_izi": PARMAK_IZI}}
    # taslak surucunun kabul ettigi bir kayit
    surucu.olustur(taslak, json.loads(ortam.gizli.read_text()))


def test_eslestirme_istegi_bicimi(ortam):
    ortam.calistir()
    istek, = ortam.klima.esleme_istekleri()
    assert istek["yontem"] == "POST" and istek["token"] is None
    # iki belgelenmis bicim birden: JSON govde + DeviceToken basligi
    assert istek["govde"] == {"DeviceToken": "xxxxxxxxxxx"}
    assert istek["basliklar"] == {"DeviceToken": "xxxxxxxxxxx"}
    assert istek["host"] == YEREL + ":8889"
    # yanit beklenmez: gitmesi yeter (referans entegrasyon gibi)
    assert istek["yanitsiz_olur"] is True
    assert istek["zamanasimi"] == klima_esle.ISTEK_SN
    assert str(istek["sertifika"]) == str(ortam.sertifika)
    assert ortam.dinleyiciler[0].acilis == (ortam.sertifika, YEREL, 8889)
    assert ortam.dinleyiciler[0].beklenen == (klima_esle.SURE_SN, ADRES)


def test_adimlarin_sirasi(ortam):
    # dinleyiciyi ac -> kapali mi diye sor -> istegi yolla -> "simdi ac"
    # de -> bekle. "Simdi ac" dinleyici hazir olmadan soylenirse token
    # kacar; dinleyici sorudan once acilir ki dolu kapi kullanici klimaya
    # dokunmadan ortaya ciksin.
    ortam.calistir()
    olaylar = ortam.olaylar
    simdi_ac = [i for i, o in enumerate(olaylar)
                if o.startswith("yaz:") and "ŞİMDİ" in o][0]
    assert (olaylar.index("dinleyici_ac") < olaylar.index("sor")
            < olaylar.index("POST /devicetoken/request") < simdi_ac
            < olaylar.index("bekle") < olaylar.index("GET /devices"))
    assert "KAPALI" in ortam.sorular[0] and "Enter" in ortam.sorular[0]
    assert "AÇ" in olaylar[simdi_ac] and "kumanda" in olaylar[simdi_ac]
    assert "%d saniye" % klima_esle.SURE_SN in ortam.cikti()


def test_gercek_ekran_ciktisinda_token_yok(ortam, capsys):
    assert ortam.calistir(yaz=klima_esle._ekrana) == 0
    yakalanan = capsys.readouterr()
    assert '"samsung_klima"' in yakalanan.out
    assert TOKEN not in yakalanan.out + yakalanan.err


def test_eslesme_sonrasi_klimayi_tanitir(ortam):
    ortam.calistir()
    cikti = ortam.cikti()
    assert "TP6X_RAC_16K" in cikti and "24" in cikti
    assert "ev/gizli.json" in cikti and "cihazlar.json" in cikti


def test_token_adi_ve_kimlik_secilebilir(ortam):
    assert ortam.calistir(token_adi="yatak_klima_token",
                          kimlik="yatak_klima") == 0
    assert json.loads(ortam.gizli.read_text()) == {"yatak_klima_token": TOKEN}
    taslak = _taslak(ortam.cikti())
    assert taslak["yatak_klima"]["token_adi"] == "yatak_klima_token"


def test_sure_secilebilir(ortam):
    ortam.calistir(sure_sn=120)
    assert ortam.dinleyiciler[0].beklenen[0] == 120
    assert "120 saniye" in ortam.cikti()


def test_soru_yanitlanamazsa_da_devam_eder(ortam):
    def sor(soru):
        raise EOFError
    assert ortam.calistir(sor=sor) == 0


def test_dogrulama_okumasi_olmazsa_token_yine_kayitli(ortam):
    # Klima yeni acilmisken durum okumasi tutmayabilir: eslestirme bosa
    # gitmesin.
    ortam.klima_kur(durum_hatasi=socket.timeout("timed out"))
    assert ortam.calistir() == 0
    assert json.loads(ortam.gizli.read_text())[TOKEN_ADI] == TOKEN
    assert "okuyamadım" in ortam.cikti()
    assert "parmak_izi" not in _taslak(ortam.cikti())["klima"]


# --- zaten eslesmis / gecersiz token ---

def test_zaten_eslesmisse_klimaya_dokunmaz(ortam):
    ortam.gizli.write_text(json.dumps({TOKEN_ADI: TOKEN}))
    assert ortam.calistir() == 0
    assert ortam.klima.esleme_istekleri() == []
    assert ortam.dinleyiciler == [] and ortam.sorular == []
    assert "zaten" in ortam.cikti().lower()
    assert _taslak(ortam.cikti())["klima"]["parmak_izi"] == PARMAK_IZI
    assert TOKEN not in ortam.cikti()


def test_gecersiz_kayitli_token_yeniden_eslestirir(ortam):
    ortam.gizli.write_text(json.dumps({TOKEN_ADI: "ESKI-token-0000"}))
    assert ortam.calistir() == 0
    assert len(ortam.klima.esleme_istekleri()) == 1
    assert json.loads(ortam.gizli.read_text())[TOKEN_ADI] == TOKEN
    assert "ESKI-token-0000" not in ortam.cikti()


def test_bicimsiz_kayitli_token_yeniden_eslestirir(ortam):
    ortam.gizli.write_text(json.dumps({TOKEN_ADI: "token buraya yazilir"}))
    assert ortam.calistir() == 0
    assert len(ortam.klima.esleme_istekleri()) == 1
    assert ortam.klima.istekler[0]["yol"] == "/devicetoken/request"


# --- hata yollari ---

def test_sure_dolarsa_yardimci_mesaj(ortam):
    ortam.gelen_token = None
    assert ortam.calistir() == 1
    assert not ortam.gizli.exists()
    assert ortam.dinleyiciler[0].kapandi
    cikti = ortam.cikti()
    assert "Süre doldu" in cikti
    # sik gorulen nedenler: klima basta kapali degildi, guvenlik duvari,
    # kumanda yerine unitenin dugmesi
    assert "kapalı" in cikti and "8889" in cikti and "düğme" in cikti
    assert "yeniden" in cikti


def test_sertifika_yoksa_agdan_once_durur(ortam, monkeypatch, tmp_path):
    yol = tmp_path / "yok" / "ac14k_m.pem"

    def yok(sertifika, sunucu=False):
        raise sk.SamsungKlimaSertifikaHatasi("dosya yok: %s" % sertifika)
    monkeypatch.setattr(sk, "tls_baglami", yok)
    assert ortam.calistir(sertifika=str(yol)) == 1
    assert ortam.klima.istekler == [] and ortam.dinleyiciler == []
    assert ortam.sorular == []
    cikti = ortam.cikti()
    assert str(yol) in cikti and "ac14k_m.pem" in cikti
    assert "README" in cikti


def test_varsayilan_sertifika_yolu_kullanilir(ortam, monkeypatch):
    gorulen = []
    monkeypatch.setattr(sk, "tls_baglami",
                        lambda yol, sunucu=False: gorulen.append(yol))
    assert klima_esle.calistir(adres=ADRES, gizli_dosya=ortam.gizli,
                               yaz=ortam.satirlar.append,
                               sor=lambda s: "") == 0
    assert gorulen[0] == sk.sertifika_yolu()


def test_beklenmeyen_sertifika_dosyasi_uyarir_ama_dener(ortam, monkeypatch):
    monkeypatch.setattr(sk, "sertifika_dogru_dosya_mi", lambda yol: False)
    assert ortam.calistir() == 0
    assert "AC14K_M" in ortam.cikti()


def test_bozuk_gizli_dosyasi_agdan_once_durur(ortam):
    ortam.gizli.write_text("{bozuk")
    assert ortam.calistir() == 1
    assert ortam.klima.istekler == [] and ortam.dinleyiciler == []
    assert "gizli.json" in ortam.cikti()


def test_yerel_adres_bulunamazsa(ortam, monkeypatch):
    monkeypatch.setattr(klima_esle, "yerel_ip", lambda hedef: None)
    assert ortam.calistir() == 1
    assert ortam.klima.istekler == [] and ortam.dinleyiciler == []
    assert "Wi-Fi" in ortam.cikti()


def test_dinleme_portu_doluysa(ortam):
    ortam.dinleyici_hatasi = OSError(errno.EADDRINUSE,
                                     "Address already in use")
    assert ortam.calistir() == 1
    assert ortam.klima.istekler == [] and ortam.sorular == []
    assert "8889" in ortam.cikti() and "kullanıyor" in ortam.cikti()


def test_klimaya_ulasilamazsa(ortam):
    ortam.klima_kur(hata=OSError(errno.EHOSTUNREACH, "No route to host"))
    assert ortam.calistir() == 1
    assert ortam.dinleyiciler[0].kapandi
    assert not ortam.gizli.exists()
    assert ADRES in ortam.cikti() and "ulaşamadım" in ortam.cikti()


def test_klima_sertifikayi_reddederse(ortam):
    ortam.klima_kur(esle_kodu=400, esle_metni=(
        "<html><title>400 No required SSL certificate was sent</title>"))
    assert ortam.calistir() == 1
    assert ortam.dinleyiciler[0].kapandi
    assert "sertifika" in ortam.cikti().lower()
    assert [o for o in ortam.olaylar if o == "bekle"] == []


@pytest.mark.parametrize("kod, not_metni", [
    (503, "503"), (404, "404"), (401, "401"), (None, "yanıt vermedi")])
def test_istek_yaniti_beklenmedikse_de_dinlemeye_gecer(ortam, kod,
                                                      not_metni):
    # Referans entegrasyon istegin yanitini yok sayip token'i bekliyor;
    # yanit tuhaf diye eslestirmeyi kesmek calisan klimayi da keser.
    ortam.klima_kur(esle_kodu=kod)
    assert ortam.calistir() == 0
    assert not_metni in ortam.cikti()
    assert json.loads(ortam.gizli.read_text())[TOKEN_ADI] == TOKEN
    assert any("ŞİMDİ" in s for s in ortam.satirlar)


def test_tls_kurulamazsa_anlasilir_mesaj(ortam):
    ortam.klima_kur(hata=sk.SamsungKlimaHatasi(
        "klimayla guvenli baglanti (TLS) kurulamadi: NO_CIPHERS"))
    assert ortam.calistir() == 1
    assert "TLS" in ortam.cikti() and ortam.dinleyiciler[0].kapandi


def test_gizli_dosyasina_yazilamazsa(ortam, monkeypatch):
    def yazilamaz(*a, **k):
        raise PermissionError(13, "Permission denied: %s" % TOKEN)
    monkeypatch.setattr(klima_esle.hue_esle, "gizli_yaz", yazilamaz)
    assert ortam.calistir() == 1
    cikti = ortam.cikti()
    assert "yazamadım" in cikti and TOKEN not in cikti


# --- token ayiklama / dinleyici ---

def test_token_ayikla_kayitli_geri_aramadan():
    assert klima_esle.token_ayikla(geri_arama()) == TOKEN
    # Content-Length 28 olan gercek kayit: 10 karakterlik token
    kisa = geri_arama("AbCdEf1234")
    assert b"Content-Length: 28" in kisa
    assert klima_esle.token_ayikla(kisa) == "AbCdEf1234"


@pytest.mark.parametrize("ham, beklenen", [
    (b'POST /x HTTP/1.1\r\n\r\n{ "DeviceToken" : "abc-123" }', "abc-123"),
    (b'POST /x HTTP/1.1\n\n{"DeviceToken":"abc123"}\n', "abc123"),
    (b'{"DeviceToken":"abc123"}', "abc123"),
    (b"POST /x HTTP/1.1\r\n\r\nDeviceToken=abc123", "abc123"),
    (b"POST /devicetoken/response HTTP/1.1\r\nContent-Length: 28\r\n\r\n",
     None),
    (b'POST /x HTTP/1.1\r\n\r\n{"DeviceToken":"abc', None),   # yarim
    (b'POST /x HTTP/1.1\r\n\r\n{"DeviceToken":""}', None),
    (b'POST /x HTTP/1.1\r\n\r\n{"DeviceToken":"xxxxxxxxxxx"}', None),
    (b'POST /x HTTP/1.1\r\n\r\n{"baska":"sey"}', None),
    (b"GET / HTTP/1.1\r\nHost: a\r\n\r\n", None),
    (b"", None), (b"\x16\x03\x01\x02\x00", None)])
def test_token_ayikla_bicimler(ham, beklenen):
    assert klima_esle.token_ayikla(ham) == beklenen


class SahteBaglanti:
    def __init__(self, parcalar):
        self.parcalar, self.giden, self.kapandi = list(parcalar), b"", False

    def recv(self, boyut):
        if not self.parcalar:
            return b""
        parca = self.parcalar.pop(0)
        if isinstance(parca, BaseException):
            raise parca
        return parca

    def sendall(self, veri):
        self.giden += veri

    def settimeout(self, sn):
        pass

    def close(self):
        self.kapandi = True


def test_istekten_token_oku_parca_parca_ve_yanitlar():
    ham = geri_arama()
    baglanti = SahteBaglanti([ham[:40], ham[40:90], ham[90:],
                              AssertionError("token geldi, okuma bitmeli")])
    assert klima_esle.istekten_token_oku(baglanti) == TOKEN
    assert baglanti.giden.startswith(b"HTTP/1.1 200 OK\r\n")
    assert TOKEN.encode() not in baglanti.giden


@pytest.mark.parametrize("parcalar", [
    [b"GET / HTTP/1.1\r\nHost: a\r\n\r\n"],
    [b"POST /devicetoken/response HTTP/1.1\r\n\r\n", socket.timeout()],
    [ssl.SSLEOFError("EOF")], [ConnectionResetError()], []])
def test_istekten_token_oku_token_yoksa(parcalar):
    baglanti = SahteBaglanti(parcalar)
    assert klima_esle.istekten_token_oku(baglanti) is None
    assert baglanti.giden == b"" or baglanti.giden.startswith(b"HTTP/1.1 400")


class SahteSaat:
    def __init__(self):
        self.simdi = 1000.0

    def __call__(self):
        return self.simdi


class SahteDinlemeSoketi:
    """accept(): sirayla (baglanti, kimden) ya da zaman asimi."""

    def __init__(self, gelenler, saat):
        self.gelenler, self.saat = list(gelenler), saat
        self.sure, self.kapandi = None, False

    def settimeout(self, sn):
        self.sure = sn

    def accept(self):
        if not self.gelenler:
            self.saat.simdi += self.sure
            raise socket.timeout("timed out")
        return self.gelenler.pop(0)

    def close(self):
        self.kapandi = True


class SahteBaglam:
    """TLS baglami: el sikisma ya tutar (ayni sahte baglanti) ya patlar."""

    def wrap_socket(self, ham, server_side=False):
        assert server_side is True
        if getattr(ham, "tls_hatasi", None):
            raise ham.tls_hatasi
        return ham


def test_dinleyici_yabancilari_ve_bozuk_baglantilari_atlar():
    saat = SahteSaat()
    yabanci = SahteBaglanti([geri_arama("YABANCI-token-1")])
    bozuk = SahteBaglanti([])
    bozuk.tls_hatasi = ssl.SSLError(1, "wrong version number")
    bos = SahteBaglanti([b"GET / HTTP/1.1\r\n\r\n"])
    dogru = SahteBaglanti([geri_arama()])
    soket = SahteDinlemeSoketi([(yabanci, ("192.0.2.99", 5)),
                                (bozuk, (ADRES, 6)), (bos, (ADRES, 7)),
                                (dogru, (ADRES, 8))], saat)
    dinleyici = klima_esle.Dinleyici(SahteBaglam(), soket)
    assert dinleyici.bekle(60, ADRES, saat=saat) == TOKEN
    assert yabanci.kapandi and yabanci.giden == b""   # hic okunmadi
    assert bozuk.kapandi and bos.kapandi and dogru.kapandi
    dinleyici.kapat()
    assert soket.kapandi


def test_dinleyici_sure_dolunca_bos_doner():
    saat = SahteSaat()
    soket = SahteDinlemeSoketi([], saat)
    dinleyici = klima_esle.Dinleyici(SahteBaglam(), soket)
    assert dinleyici.bekle(60, ADRES, saat=saat) is None
    assert 60 <= saat.simdi - 1000.0 < 62


# --- komut satiri ---

def test_main_adresi_zorunlu_tutar_ve_secenekleri_iletir(monkeypatch):
    with pytest.raises(SystemExit):
        klima_esle.main([])
    gorulen = {}

    def sahte(**secenekler):
        gorulen.update(secenekler)
        return 0
    monkeypatch.setattr(klima_esle, "calistir", sahte)
    assert klima_esle.main(["--adres", ADRES]) == 0
    assert gorulen == {"adres": ADRES, "sertifika": None, "token_adi": None,
                       "kimlik": "klima", "sure_sn": klima_esle.SURE_SN}
    klima_esle.main(["--adres", ADRES, "--sertifika", "/x/a.pem",
                     "--token-adi", "t", "--kimlik", "yatak_klima",
                     "--sure", "90"])
    assert gorulen == {"adres": ADRES, "sertifika": "/x/a.pem",
                       "token_adi": "t", "kimlik": "yatak_klima",
                       "sure_sn": 90}
