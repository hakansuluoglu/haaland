"""Samsung klima surucusu — sahte soketle (samsung_klima._baglan), gercek
ag YOK. Sahteleme soket duzeyinde: istek baytlari ve yanit cozme gercek
kodla kosar (klimanin HTTP'si standart disi; kirilgan kisim orasi)."""
import json
import socket
import ssl

import pytest

from ev import komut_ev, panel_bilgi, surucu
from ev.suruculer import samsung_klima as sk

TOKEN = "GIZLI-klima-token-0123456789"
ADRES = "192.0.2.6"
TOKEN_ADI = "samsung_klima_token_192_0_2_6"
CIHAZ = {"ad": "Klima", "oda": "salon", "tur": "klima",
         "surucu": "samsung_klima", "adres": ADRES, "takma_adlar": []}
GIZLI = {TOKEN_ADI: TOKEN}
SERTIFIKA_DER = b"klimanin-sunucu-sertifikasi"
PARMAK_IZI = sk.parmak_izi_hesapla(SERTIFIKA_DER)

# GET /devices yanitinin bicimi. Alan adlari klimanin protokolune aittir ve
# SebuZet/samsungrac'taki ornek kayittan ogrenildi; degerler uydurmadir.
CIHAZLAR_YANITI = {"Devices": [{
    "Alarms": [{"alarmType": "Device", "code": "FilterAlarm", "id": "0",
                "triggeredTime": "2026-01-01T12:00:00"}],
    "ConfigurationLink": {"href": "/devices/0/configuration"},
    "Diagnosis": {"diagnosisStart": "Ready"},
    "EnergyConsumption": {"saveLocation": "/files/usage.db"},
    "InformationLink": {"href": "/devices/0/information"},
    "Mode": {"modes": ["Auto"],
             "options": ["Comode_Off", "Sleep_0", "Autoclean_Off", "Spi_Off",
                         "FilterCleanAlarm_0", "OutdoorTemp_65",
                         "CoolCapa_30", "WarmCapa_30", "UsagesDB_100",
                         "FilterTime_9000", "OptionCode_50000",
                         "UpdateAllow_0", "FilterAlarmTime_400",
                         "Function_15", "Volume_100"],
             "supportedModes": ["Cool", "Dry", "Wind", "Auto"]},
    "Operation": {"power": "Off"},
    "Temperatures": [{"current": 21.5, "desired": 24.0, "id": "0",
                      "maximum": 30, "minimum": 16, "unit": "Celsius"}],
    "Wind": {"direction": "Fix", "maxSpeedLevel": 4, "speedLevel": 0},
    "connected": True, "description": "TP6X_RAC_16K", "id": "0",
    "name": "RAC",
    "resources": ["Alarms", "Configuration", "Diagnosis",
                  "EnergyConsumption", "Information", "Mode", "Operation",
                  "Temperatures", "Wind"],
    "type": "Air_Conditioner",
    "uuid": "00000000-0000-0000-0000-000000000000"}]}


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    """Sahtelenmemis bir yol gercek aga cikmasin: baglanti denemesi patlar."""
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("http.client.HTTPSConnection.connect", patla)
    monkeypatch.setattr("socket.create_connection", patla)
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)


def http_yaniti(kod=200, govde=None, cerceve="uzunluk", ham_govde=None):
    """Klimanin yaniti bayt olarak. cerceve: "uzunluk" (Content-Length),
    "cercevesiz" (ne uzunluk ne chunked — bazi yazilimlar boyle),
    "parcali" (Transfer-Encoding: chunked)."""
    if ham_govde is None:
        ham_govde = b"" if govde is None else json.dumps(govde).encode()
    bas = "HTTP/1.1 %d %s\r\nServer: nginx/1.2.7\r\n" % (
        kod, {200: "OK", 204: "No Content"}.get(kod, "Hata"))
    if ham_govde:
        bas += "Content-Type: application/json\r\n"
    if cerceve == "uzunluk":
        return (bas + "Content-Length: %d\r\n\r\n" % len(ham_govde)
                ).encode() + ham_govde
    if cerceve == "parcali":
        yari = len(ham_govde) // 2
        parcalar = b"".join(b"%x\r\n%s\r\n" % (len(p), p)
                            for p in (ham_govde[:yari], ham_govde[yari:])
                            if p)
        return (bas + "Transfer-Encoding: chunked\r\n\r\n"
                ).encode() + parcalar + b"0\r\n\r\n"
    return (bas + "\r\n").encode() + ham_govde


class SahteSoket:
    """TLS soketi yerine gecer. parcalar: recv'in sirayla dondurecekleri
    (bayt ya da firlatilacak exception); bitince b"" (karsi taraf kapatti)."""

    def __init__(self, parcalar, der=SERTIFIKA_DER):
        self.parcalar, self.der = list(parcalar), der
        self.giden, self.kapandi = b"", False

    def sendall(self, veri):
        self.giden += veri

    def recv(self, boyut):
        if not self.parcalar:
            return b""
        parca = self.parcalar.pop(0)
        if isinstance(parca, BaseException):
            raise parca
        return parca

    def getpeercert(self, binary_form=False):
        assert binary_form is True
        return self.der

    def settimeout(self, sn):
        pass

    def close(self):
        self.kapandi = True


class Ag:
    """sk._baglan yerine gecer: her baglantida siradaki yaniti verir."""

    def __init__(self, yanitlar):
        self.yanitlar = list(yanitlar)
        self.soketler, self.baglantilar = [], []

    def __call__(self, adres, port, sertifika, zamanasimi):
        self.baglantilar.append({"adres": adres, "port": port,
                                 "sertifika": sertifika})
        yanit = (self.yanitlar.pop(0) if len(self.yanitlar) > 1
                 else self.yanitlar[0])
        if isinstance(yanit, BaseException):
            raise yanit
        if isinstance(yanit, bytes):
            yanit = [yanit]
        soket = SahteSoket(yanit)
        self.soketler.append(soket)
        return soket

    def istek(self, sira=-1):
        """Gonderilen istek: (ilk satir, {baslik: deger}, govde | None)."""
        bas, _, govde = self.soketler[sira].giden.partition(b"\r\n\r\n")
        satirlar = bas.decode().split("\r\n")
        basliklar = dict(s.split(": ", 1) for s in satirlar[1:])
        return (satirlar[0], basliklar,
                json.loads(govde.decode()) if govde else None)


def _kur(monkeypatch, yanitlar=None, cihaz=None, gizli=None):
    ag = Ag(yanitlar or [http_yaniti(204)])
    monkeypatch.setattr(sk, "_baglan", ag)
    return sk.SamsungKlimaSurucu(dict(cihaz or CIHAZ),
                                 dict(GIZLI if gizli is None else gizli)), ag


# --- kayit / kurulum ---

def test_kayitli_ve_alanlari_denetler():
    surucu._suruculer_yukle()
    assert surucu.SURUCULER["samsung_klima"] is sk.SamsungKlimaSurucu
    with pytest.raises(ValueError, match="adres"):
        sk.SamsungKlimaSurucu({"ad": "Klima"}, GIZLI)


def test_token_yoksa_eslestirme_komutunu_soyler():
    with pytest.raises(ValueError) as hata:
        sk.SamsungKlimaSurucu(dict(CIHAZ), {})
    assert "klima_esle" in str(hata.value)
    assert TOKEN_ADI in str(hata.value)


def test_token_adi_adresten_turer_ya_da_kayittan_gelir(monkeypatch):
    assert sk.token_adi(ADRES) == TOKEN_ADI
    klima, ag = _kur(monkeypatch, cihaz=dict(CIHAZ, token_adi="yatak_klima"),
                     gizli={"yatak_klima": "BASKA-token-123"})
    klima.ac()
    assert ag.istek()[1]["Authorization"] == "Bearer BASKA-token-123"


# --- istek bicimleri ---

def test_ac_istegi_tam_bicim(monkeypatch):
    klima, ag = _kur(monkeypatch)
    klima.ac()
    ilk, basliklar, govde = ag.istek()
    assert ilk == "PUT /devices/0 HTTP/1.1"
    assert govde == {"Operation": {"power": "On"}}
    assert basliklar["Host"] == ADRES + ":8888"
    assert basliklar["Authorization"] == "Bearer " + TOKEN
    assert basliklar["Content-Type"] == "application/json"
    assert basliklar["Connection"] == "close"
    ham_govde = ag.soketler[0].giden.partition(b"\r\n\r\n")[2]
    assert basliklar["Content-Length"] == str(len(ham_govde))
    assert ag.baglantilar[0]["adres"] == ADRES
    assert ag.baglantilar[0]["port"] == 8888
    assert ag.soketler[0].kapandi


def test_kapat(monkeypatch):
    klima, ag = _kur(monkeypatch)
    klima.kapat()
    assert ag.istek()[0] == "PUT /devices/0 HTTP/1.1"
    assert ag.istek()[2] == {"Operation": {"power": "Off"}}


def test_sicaklik_ayarla(monkeypatch):
    klima, ag = _kur(monkeypatch)
    klima.sicaklik_ayarla(24)
    assert ag.istek()[0] == "PUT /devices/0/temperatures/0 HTTP/1.1"
    assert ag.istek()[2] == {"desired": 24}


@pytest.mark.parametrize("verilen, giden", [
    (10, 16), (16, 16), (30, 30), (99, 30), (-5, 16), ("24", 24),
    (23.6, 24), ("21,5", 22), ("22.4", 22)])
def test_sicaklik_araliga_cekilir(monkeypatch, verilen, giden):
    klima, ag = _kur(monkeypatch)
    klima.sicaklik_ayarla(verilen)
    assert ag.istek()[2] == {"desired": giden}


@pytest.mark.parametrize("bozuk", ["sicak", "", None, [], float("nan")])
def test_sayi_olmayan_sicaklik_gonderilmez(monkeypatch, bozuk):
    klima, ag = _kur(monkeypatch)
    with pytest.raises(ValueError, match="sicaklik"):
        klima.sicaklik_ayarla(bozuk)
    assert ag.baglantilar == []


def test_sicaklik_araligi_klimanin_bildirdigine_uyar(monkeypatch):
    dar = json.loads(json.dumps(CIHAZLAR_YANITI))
    dar["Devices"][0]["Temperatures"][0].update(minimum=18, maximum=28)
    klima, ag = _kur(monkeypatch, [http_yaniti(200, dar), http_yaniti(204)])
    klima.durum()
    klima.sicaklik_ayarla(30)
    assert ag.istek()[2] == {"desired": 28}
    klima.sicaklik_ayarla(10)
    assert ag.istek()[2] == {"desired": 18}


def test_sacma_aralik_bildirilirse_varsayilan_kalir(monkeypatch):
    sacma = json.loads(json.dumps(CIHAZLAR_YANITI))
    sacma["Devices"][0]["Temperatures"][0].update(minimum=0, maximum=0)
    klima, ag = _kur(monkeypatch, [http_yaniti(200, sacma), http_yaniti(204)])
    klima.durum()
    klima.sicaklik_ayarla(99)
    assert ag.istek()[2] == {"desired": 30}


@pytest.mark.parametrize("verilen, giden", [
    ("sogutma", "Cool"), ("soğutma", "Cool"), ("Soğutma", "Cool"),
    ("cool", "Cool"), ("isitma", "Heat"), ("ısıtma", "Heat"),
    ("ISITMA", "Heat"), ("heat", "Heat"), ("nem_alma", "Dry"),
    ("nem alma", "Dry"), ("dry", "Dry"), ("fan", "Wind"), ("wind", "Wind"),
    ("otomatik", "Auto"), ("auto", "Auto")])
def test_mod(monkeypatch, verilen, giden):
    klima, ag = _kur(monkeypatch)
    klima.mod(verilen)
    assert ag.istek()[0] == "PUT /devices/0/mode HTTP/1.1"
    assert ag.istek()[2] == {"modes": [giden]}


def test_bilinmeyen_mod_gonderilmez_secenekleri_soyler(monkeypatch):
    klima, ag = _kur(monkeypatch)
    with pytest.raises(ValueError) as hata:
        klima.mod("buz")
    assert "sogutma" in str(hata.value) and "isitma" in str(hata.value)
    assert ag.baglantilar == []


@pytest.mark.parametrize("verilen, giden", [
    ("otomatik", 0), ("dusuk", 1), ("düşük", 1), ("orta", 2), ("yuksek", 3),
    ("yüksek", 3), ("turbo", 4), ("çok yüksek", 4), (0, 0), (2, 2), ("3", 3),
    (4, 4), ("auto", 0), ("low", 1), ("high", 3)])
def test_fan_hizi(monkeypatch, verilen, giden):
    klima, ag = _kur(monkeypatch)
    klima.fan_hizi(verilen)
    assert ag.istek()[0] == "PUT /devices/0/wind HTTP/1.1"
    assert ag.istek()[2] == {"speedLevel": giden}


@pytest.mark.parametrize("bozuk", ["firtina", 5, -1, "9", 2.5])
def test_bilinmeyen_fan_hizi_gonderilmez(monkeypatch, bozuk):
    klima, ag = _kur(monkeypatch)
    with pytest.raises(ValueError, match="fan"):
        klima.fan_hizi(bozuk)
    assert ag.baglantilar == []


@pytest.mark.parametrize("verilen, giden", [
    ("kapali", "Fix"), ("kapalı", "Fix"), ("dikey", "Up_And_Low"),
    ("yatay", "Left_And_Right"), ("hepsi", "All")])
def test_salinim(monkeypatch, verilen, giden):
    klima, ag = _kur(monkeypatch)
    klima.salinim(verilen)
    assert ag.istek()[0] == "PUT /devices/0/wind HTTP/1.1"
    assert ag.istek()[2] == {"direction": giden}


@pytest.mark.parametrize("verilen, giden", [
    ("kapali", "Comode_Off"), ("sessiz", "Comode_Quiet"),
    ("uyku", "Comode_Sleep"), ("hizli", "Comode_Speed"),
    ("hızlı", "Comode_Speed"), ("turbo", "Comode_Speed"),
    ("konfor", "Comode_Comfort")])
def test_ozel_mod(monkeypatch, verilen, giden):
    klima, ag = _kur(monkeypatch)
    klima.ozel_mod(verilen)
    assert ag.istek()[0] == "PUT /devices/0/mode HTTP/1.1"
    assert ag.istek()[2] == {"options": [giden]}


def test_bilinmeyen_salinim_ve_ozel_mod_gonderilmez(monkeypatch):
    klima, ag = _kur(monkeypatch)
    with pytest.raises(ValueError):
        klima.salinim("capraz")
    with pytest.raises(ValueError):
        klima.ozel_mod("kis")
    assert ag.baglantilar == []


def test_baska_cihaz_numarasi(monkeypatch):
    klima, ag = _kur(monkeypatch, cihaz=dict(CIHAZ, cihaz_no="2"))
    klima.sicaklik_ayarla(22)
    assert ag.istek()[0] == "PUT /devices/2/temperatures/0 HTTP/1.1"


# --- durum ---

BEKLENEN_DURUM = {
    "acik": False, "sicaklik": 21.5, "hedef_sicaklik": 24.0,
    "mod": "otomatik", "fan_hizi": "otomatik", "salinim": "kapali",
    "ozel_mod": "kapali", "dis_sicaklik": 10, "filtre_uyarisi": True,
    "bip": True, "oto_kurutma": False, "hava_temizleme": False,
    "fan_basamak": 4, "model": "TP6X_RAC_16K"}


@pytest.mark.parametrize("cerceve", ["uzunluk", "cercevesiz", "parcali"])
def test_durum_kayitli_yanittan(monkeypatch, cerceve):
    klima, ag = _kur(monkeypatch,
                     [http_yaniti(200, CIHAZLAR_YANITI, cerceve)])
    assert klima.durum() == BEKLENEN_DURUM
    ilk, basliklar, govde = ag.istek()
    assert ilk == "GET /devices HTTP/1.1" and govde is None
    assert basliklar["Authorization"] == "Bearer " + TOKEN
    assert "Content-Type" not in basliklar


def test_durum_parca_parca_gelen_yanit(monkeypatch):
    ham = http_yaniti(200, CIHAZLAR_YANITI)
    parcalar = [ham[i:i + 97] for i in range(0, len(ham), 97)]
    klima, _ = _kur(monkeypatch, [parcalar])
    assert klima.durum() == BEKLENEN_DURUM


def test_cercevesiz_yanit_karsi_taraf_kapatmasa_da_biter(monkeypatch):
    # Uzunluk yok, baglanti da kapanmiyor: tam JSON gelince okuma biter;
    # sonraki recv (zaman asimi) hic cagrilmamali.
    ham = http_yaniti(200, CIHAZLAR_YANITI, "cercevesiz")
    klima, ag = _kur(monkeypatch, [[ham[:300], ham[300:],
                                    AssertionError("fazladan recv")]])
    assert klima.durum()["hedef_sicaklik"] == 24.0


def test_yanit_ortasinda_zaman_asimi_eldekini_kullanir(monkeypatch):
    ham = http_yaniti(200, CIHAZLAR_YANITI, "cercevesiz")
    klima, _ = _kur(monkeypatch, [[ham, socket.timeout("timed out")]])
    assert klima.durum()["mod"] == "otomatik"


def test_kapanis_bildirimsiz_kopan_baglanti_eof_sayilir(monkeypatch):
    # Eski cihazlar TLS close_notify gondermeden kapatir.
    ham = http_yaniti(200, CIHAZLAR_YANITI, "cercevesiz")
    klima, _ = _kur(monkeypatch, [[ham[:50], ham[50:-1],
                                   ssl.SSLEOFError("EOF occurred")]])
    with pytest.raises(sk.SamsungKlimaHatasi):
        klima.durum()  # govde yarim kaldi -> anlasilmayan yanit
    klima, _ = _kur(monkeypatch, [[ham, ssl.SSLEOFError("EOF occurred")]])
    assert klima.durum()["acik"] is False


def test_durum_acik_ve_dolu_alanlar(monkeypatch):
    acik = json.loads(json.dumps(CIHAZLAR_YANITI))
    c = acik["Devices"][0]
    c["Operation"]["power"] = "On"
    c["Mode"]["modes"] = ["Heat"]
    c["Mode"]["options"][0] = "Comode_Quiet"
    c["Wind"].update(direction="Up_And_Low", speedLevel=3)
    c["Temperatures"][0].update(current=19.5, desired=23)
    klima, _ = _kur(monkeypatch, [http_yaniti(200, acik)])
    d = klima.durum()
    assert d["acik"] is True and d["mod"] == "isitma"
    assert d["sicaklik"] == 19.5 and d["hedef_sicaklik"] == 23
    assert d["fan_hizi"] == "yuksek" and d["salinim"] == "dikey"
    assert d["ozel_mod"] == "sessiz"


def test_durum_bilinmeyen_degerleri_oldugu_gibi_verir(monkeypatch):
    garip = json.loads(json.dumps(CIHAZLAR_YANITI))
    c = garip["Devices"][0]
    c["Mode"]["modes"] = ["Ozel"]
    c["Mode"]["options"] = ["Comode_Nano"]
    c["Wind"] = {"speedLevel": 7}
    klima, _ = _kur(monkeypatch, [http_yaniti(200, garip)])
    d = klima.durum()
    assert d["mod"] == "Ozel" and d["ozel_mod"] == "Comode_Nano"
    assert d["fan_hizi"] == 7 and d["salinim"] is None


def test_durum_dogru_cihaz_numarasini_secer(monkeypatch):
    iki = json.loads(json.dumps(CIHAZLAR_YANITI))
    ikinci = json.loads(json.dumps(iki["Devices"][0]))
    ikinci["id"] = "1"
    ikinci["Operation"]["power"] = "On"
    iki["Devices"].append(ikinci)
    klima, _ = _kur(monkeypatch, [http_yaniti(200, iki)],
                    cihaz=dict(CIHAZ, cihaz_no="1"))
    assert klima.durum()["acik"] is True
    klima, _ = _kur(monkeypatch, [http_yaniti(200, iki)],
                    cihaz=dict(CIHAZ, cihaz_no="9"))
    with pytest.raises(sk.SamsungKlimaHatasi, match="cihaz_no"):
        klima.durum()


@pytest.mark.parametrize("govde", [
    {}, {"Devices": []}, {"Devices": [{"id": "0"}]},
    {"Devices": [{"id": "0", "Operation": {}}]}, [1, 2], "metin"])
def test_durum_anlasilmayan_yanitta_hata(monkeypatch, govde):
    # Sessizce "kapali" demek arizali klimayi kapali klimadan ayirt
    # edilemez kilar; saglik() da patlamaz.
    klima, _ = _kur(monkeypatch, [http_yaniti(200, govde)])
    with pytest.raises(sk.SamsungKlimaHatasi):
        klima.durum()


def test_saglik_durumu_sinar(monkeypatch):
    klima, ag = _kur(monkeypatch, [http_yaniti(200, CIHAZLAR_YANITI)])
    klima.saglik()
    assert ag.istek()[0] == "GET /devices HTTP/1.1"
    klima, _ = _kur(monkeypatch, [OSError("No route to host")])
    with pytest.raises(OSError):
        klima.saglik()


# --- hata yollari ---

def test_401_yetki_hatasi_yeniden_eslestirmeyi_soyler(monkeypatch):
    klima, _ = _kur(monkeypatch, [http_yaniti(401, {
        "errorCode": "0", "errorDescription": "Token is not valid"})])
    with pytest.raises(sk.SamsungKlimaYetkiHatasi) as hata:
        klima.ac()
    assert "klima_esle" in str(hata.value)
    assert TOKEN not in str(hata.value)


def test_token_gecersiz_govdesi_baska_kodla_gelse_de_yetki_hatasi(
        monkeypatch):
    klima, _ = _kur(monkeypatch, [http_yaniti(400, {
        "errorCode": "0", "errorDescription": "Token is not valid"})])
    with pytest.raises(sk.SamsungKlimaYetkiHatasi):
        klima.durum()


def test_istemci_sertifikasi_istenirse_sertifika_hatasi(monkeypatch):
    # Sertifikasiz istege klimanin (nginx) verdigi gercek yanit.
    html = (b"<html><head><title>400 No required SSL certificate was sent"
            b"</title></head><body>nginx/1.2.7</body></html>")
    klima, _ = _kur(monkeypatch, [http_yaniti(400, ham_govde=html)])
    with pytest.raises(sk.SamsungKlimaSertifikaHatasi) as hata:
        klima.ac()
    assert "ac14k_m.pem" in str(hata.value)


def test_diger_http_hatasi_kodu_soyler_tokeni_sizdirmaz(monkeypatch):
    klima, _ = _kur(monkeypatch, [http_yaniti(500, {
        "errorDescription": "bozuldum, token %s" % TOKEN})])
    with pytest.raises(sk.SamsungKlimaHatasi) as hata:
        klima.sicaklik_ayarla(22)
    assert "500" in str(hata.value)
    assert TOKEN not in str(hata.value) and "***" in str(hata.value)
    assert not isinstance(hata.value, sk.SamsungKlimaYetkiHatasi)


@pytest.mark.parametrize("ham", [b"", b"bu http degil\r\n\r\n",
                                 b"\x16\x03\x01\x00\x02\x02\x28"])
def test_anlasilmayan_yanit(monkeypatch, ham):
    klima, ag = _kur(monkeypatch, [[ham]])
    with pytest.raises(sk.SamsungKlimaHatasi):
        klima.ac()
    assert ag.soketler[0].kapandi


def test_ulasilamayan_klima_oserror_olarak_cikar(monkeypatch):
    klima, _ = _kur(monkeypatch, [socket.timeout("timed out")])
    with pytest.raises(OSError):
        klima.ac()


def test_yanit_hic_gelmezse_zaman_asimi(monkeypatch):
    klima, ag = _kur(monkeypatch, [[socket.timeout("timed out")]])
    with pytest.raises(OSError):
        klima.durum()
    assert ag.soketler[0].kapandi


def test_yanitsiz_olur_istek_gittiyse_yanit_gelmese_de_hata_degil(
        monkeypatch):
    # Eslestirme istegi icin: onemli olan istegin gitmesi.
    for parcalar in ([socket.timeout("timed out")], [b""], [b"cop\r\n"],
                     [ssl.SSLError(1, "bozuk kayit")]):
        ag = Ag([parcalar])
        monkeypatch.setattr(sk, "_baglan", ag)
        yanit = sk.http_istek(ADRES, "POST", "/devicetoken/request",
                              govde={"DeviceToken": "x"}, yanitsiz_olur=True)
        assert yanit.kod is None and yanit.parmak_izi == PARMAK_IZI
        assert ag.soketler[0].giden.startswith(b"POST /devicetoken/request")
        assert ag.soketler[0].kapandi
    # yanit gelirse oldugu gibi doner
    monkeypatch.setattr(sk, "_baglan", Ag([http_yaniti(200)]))
    assert sk.http_istek(ADRES, "POST", "/x", yanitsiz_olur=True).kod == 200
    # baglanamamak yine hata
    monkeypatch.setattr(sk, "_baglan", Ag([OSError("No route to host")]))
    with pytest.raises(OSError):
        sk.http_istek(ADRES, "POST", "/x", yanitsiz_olur=True)


def test_tls_el_sikisma_hatasi_anlasilir_mesaj(monkeypatch):
    klima, _ = _kur(monkeypatch, [ssl.SSLError(
        1, "[SSL: SSLV3_ALERT_HANDSHAKE_FAILURE] sslv3 alert handshake")])
    with pytest.raises(sk.SamsungKlimaHatasi) as hata:
        klima.ac()
    assert "TLS" in str(hata.value)


@pytest.mark.parametrize("bozuk", [
    "token buraya yazilir", "satir\r\nX-Enjeksiyon: 1", "tökén", "", 12345])
def test_bicimsiz_token_hic_gonderilmez(monkeypatch, bozuk):
    klima, ag = _kur(monkeypatch, gizli={TOKEN_ADI: bozuk or "x"})
    klima.gizli[TOKEN_ADI] = bozuk
    with pytest.raises(sk.SamsungKlimaYetkiHatasi, match="klima_esle"):
        klima.ac()
    assert ag.baglantilar == []


# --- sertifika / TLS ---

def test_parmak_izi_tutarsa_gider_tutmazsa_token_gonderilmez(monkeypatch):
    klima, ag = _kur(monkeypatch, cihaz=dict(CIHAZ, parmak_izi=PARMAK_IZI))
    klima.ac()
    assert ag.soketler[0].giden
    # iki noktali / buyuk harfli yazim da ayni parmak izidir
    iki_noktali = ":".join(PARMAK_IZI[i:i + 2]
                           for i in range(0, len(PARMAK_IZI), 2)).upper()
    klima, ag = _kur(monkeypatch, cihaz=dict(CIHAZ, parmak_izi=iki_noktali))
    klima.ac()
    assert ag.soketler[0].giden
    klima, ag = _kur(monkeypatch, cihaz=dict(CIHAZ, parmak_izi="ab" * 32))
    with pytest.raises(sk.SamsungKlimaSertifikaHatasi, match="parmak"):
        klima.ac()
    assert ag.soketler[0].giden == b"" and ag.soketler[0].kapandi


def test_sertifika_yolu_onceligi(tmp_path):
    kayit = {"sertifika": str(tmp_path / "kayit.pem")}
    ortam = {sk.SERTIFIKA_ORTAM: str(tmp_path / "ortam.pem")}
    assert sk.sertifika_yolu(kayit, ortam) == tmp_path / "kayit.pem"
    assert sk.sertifika_yolu({}, ortam) == tmp_path / "ortam.pem"
    varsayilan = sk.sertifika_yolu({}, {})
    assert varsayilan.name == "ac14k_m.pem" and varsayilan.is_absolute()
    assert "~" not in str(varsayilan)


def test_surucu_kayittaki_sertifikayi_kullanir(monkeypatch, tmp_path):
    yol = tmp_path / "benim.pem"
    klima, ag = _kur(monkeypatch, cihaz=dict(CIHAZ, sertifika=str(yol)))
    klima.ac()
    assert ag.baglantilar[0]["sertifika"] == yol


def test_sertifika_dosyasi_yoksa_nereye_konacagini_soyler(tmp_path):
    yol = tmp_path / "yok" / "ac14k_m.pem"
    with pytest.raises(sk.SamsungKlimaSertifikaHatasi) as hata:
        sk.tls_baglami(yol)
    assert str(yol) in str(hata.value) and "README" in str(hata.value)


def test_bozuk_sertifika_dosyasi(tmp_path):
    yol = tmp_path / "ac14k_m.pem"
    yol.write_text("bu bir sertifika degil\n")
    with pytest.raises(sk.SamsungKlimaSertifikaHatasi) as hata:
        sk.tls_baglami(yol)
    assert str(yol) in str(hata.value)


def test_beklenen_sertifika_taninmaz_dosyada_bulunmaz(tmp_path):
    # Dogru dosyanin kendisi depoda yok (ozel anahtar iceriyor); burada
    # yalniz "yanlis dosya" yollari sinanir.
    assert sk.sertifika_dogru_dosya_mi(tmp_path / "yok.pem") is False
    bos = tmp_path / "bos.pem"
    bos.write_text("sertifika yok\n")
    assert sk.sertifika_dogru_dosya_mi(bos) is False
    baska = tmp_path / "baska.pem"
    baska.write_text("-----BEGIN CERTIFICATE-----\nQUJD\n"
                     "-----END CERTIFICATE-----\n")
    assert sk.sertifika_dogru_dosya_mi(baska) is False
    bozuk = tmp_path / "bozuk.pem"
    bozuk.write_text("-----BEGIN CERTIFICATE-----\n!!!\n"
                     "-----END CERTIFICATE-----\n")
    assert sk.sertifika_dogru_dosya_mi(bozuk) is False
    assert len(sk.AC14K_M_SHA256) == 64


@pytest.mark.parametrize("sunucu", [False, True])
def test_tls_ayarlari_eski_cihaza_gore(sunucu):
    baglam = sk._temel_baglam(sunucu)
    assert baglam.minimum_version == ssl.TLSVersion.TLSv1
    assert baglam.verify_mode == ssl.CERT_NONE
    assert baglam.check_hostname is False
    assert baglam.security_level == 0
    if hasattr(ssl, "OP_LEGACY_SERVER_CONNECT") and not sunucu:
        assert baglam.options & ssl.OP_LEGACY_SERVER_CONNECT


def test_ayni_adrese_istekler_siraya_girer():
    assert sk._kilit(ADRES) is sk._kilit(ADRES)
    assert sk._kilit(ADRES) is not sk._kilit("192.0.2.7")


# --- saf yardimcilar: istek baytlari / yanit cozme ---

def test_istek_baytlari_govdesiz_ve_govdeli():
    ham = sk.istek_baytlari("GET", "/devices", "192.0.2.6:8888", token="T")
    assert ham == (b"GET /devices HTTP/1.1\r\nHost: 192.0.2.6:8888\r\n"
                   b"Connection: close\r\nAuthorization: Bearer T\r\n\r\n")
    ham = sk.istek_baytlari("POST", "/x", "h:1", govde={"a": "ş"},
                            basliklar={"DeviceToken": "xx"})
    bas, _, govde = ham.partition(b"\r\n\r\n")
    assert json.loads(govde.decode("utf-8")) == {"a": "ş"}
    assert ("Content-Length: %d" % len(govde)).encode() in bas
    assert b"Content-Type: application/json" in bas
    assert b"DeviceToken: xx" in bas and b"Authorization" not in bas


def test_yanit_coz_uzunluklu():
    ham = http_yaniti(200, {"a": 1})
    y = sk.yanit_coz(ham)
    assert (y.kod, y.veri, y.bitti) == (200, {"a": 1}, True)
    yarim = sk.yanit_coz(ham[:-3])
    assert yarim.kod == 200 and yarim.bitti is False and yarim.veri is None


def test_yanit_coz_cercevesiz_ve_parcali():
    y = sk.yanit_coz(http_yaniti(200, {"a": [1, 2]}, "cercevesiz"))
    assert (y.kod, y.veri, y.bitti) == (200, {"a": [1, 2]}, True)
    yarim = sk.yanit_coz(http_yaniti(200, {"a": [1, 2]}, "cercevesiz")[:-2])
    assert yarim.bitti is False
    y = sk.yanit_coz(http_yaniti(200, {"a": "b" * 40}, "parcali"))
    assert (y.kod, y.veri, y.bitti) == (200, {"a": "b" * 40}, True)
    yarim = sk.yanit_coz(http_yaniti(200, {"a": "b" * 40}, "parcali")[:-5])
    assert yarim.bitti is False


def test_yanit_coz_govdesiz_ve_bozuk_basliklar():
    y = sk.yanit_coz(b"HTTP/1.1 204 No Content\r\n\r\n")
    assert (y.kod, y.veri, y.bitti) == (204, None, True)
    y = sk.yanit_coz(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n")
    assert (y.kod, y.veri, y.bitti) == (200, None, True)
    # RFC disi baslik satirlari (TP6X_RAC_17K) cozmeyi bozmaz
    y = sk.yanit_coz(b"HTTP/1.1 200 OK\r\nbozuk satir\r\ncontent-length:7"
                     b"\r\n: bos\r\n\r\n{\"a\":1}")
    assert (y.kod, y.veri, y.bitti) == (200, {"a": 1}, True)
    # yalniz \n ile biten satirlar
    y = sk.yanit_coz(b"HTTP/1.0 200 OK\nContent-Length: 2\n\n{}")
    assert (y.kod, y.veri, y.bitti) == (200, {}, True)


def test_yanit_coz_durum_satiri_yoksa_kod_yok():
    assert sk.yanit_coz(b"").kod is None
    assert sk.yanit_coz(b"HTT").kod is None
    assert sk.yanit_coz(b"selam\r\n\r\n{}").kod is None
    y = sk.yanit_coz(b"HTTP/1.1 200 OK\r\nContent-Le")
    assert y.kod == 200 and y.bitti is False


# --- panel ve sesli komutla uyum ---

def test_eylem_listesi_yalniz_gercek_eylemler(monkeypatch):
    klima, _ = _kur(monkeypatch)
    eylemler = surucu.eylem_listesi(klima)
    assert {e["ad"] for e in eylemler} == {
        "ac", "kapat", "durum", "sicaklik_ayarla", "mod", "fan_hizi",
        "salinim", "ozel_mod", "bip", "oto_kurutma", "hava_temizleme"}
    deger_isteyen = {e["ad"] for e in eylemler if e["deger"]}
    # "ac" deger ISTEMEZ (rutin adimi ve Claude araci degismesin); panelin
    # "bu modda ac" istegi eylem() uzerinden gelir
    assert deger_isteyen == {"sicaklik_ayarla", "mod", "fan_hizi",
                             "salinim", "ozel_mod", "bip", "oto_kurutma",
                             "hava_temizleme"}
    # Claude araci secenekleri aciklamanin ilk satirindan ogrenir
    notlar = {e["ad"]: e["not"] for e in eylemler}
    assert "sogutma" in notlar["mod"] and "cok_yuksek" in notlar["fan_hizi"]
    assert "hizli" in notlar["ozel_mod"] and "turbo" not in notlar["ozel_mod"]
    assert "16" in notlar["sicaklik_ayarla"]


def test_panel_bilgisi_durum_alanlari_ve_secenekler(monkeypatch):
    klima, ag = _kur(monkeypatch)
    bilgi = panel_bilgi.eylem_bilgisi(klima, surucu.eylem_listesi(klima))
    sicaklik = bilgi["sicaklik_ayarla"]
    assert sicaklik["tip"] == "aralik"
    assert (sicaklik["en_az"], sicaklik["en_cok"]) == (16, 30)
    assert sicaklik["durum_alani"] == "hedef_sicaklik"
    for ad in ("mod", "fan_hizi", "salinim", "ozel_mod", "bip",
               "oto_kurutma", "hava_temizleme"):
        assert bilgi[ad]["tip"] == "secenek" and bilgi[ad]["oneriler"]
        # panelin gonderecegi her deger surucunun kabul ettigi bir deger
        for oneri in bilgi[ad]["oneriler"]:
            klima.eylem(ad, oneri["deger"])
    assert bilgi["salinim"]["grup"] == "diger"
    assert bilgi["ozel_mod"]["grup"] == "diger"
    # durum() alan adlari panelin okudugu adlarla ayni
    assert set(BEKLENEN_DURUM) >= {bilgi[ad]["durum_alani"]
                                   for ad in ("mod", "fan_hizi", "bip",
                                              "oto_kurutma", "hava_temizleme")}
    for ad in ("bip", "oto_kurutma", "hava_temizleme"):
        assert bilgi[ad]["grup"] == "diger"
    etiketler = {o["deger"]: o["etiket"] for o in bilgi["ozel_mod"]["oneriler"]}
    assert etiketler["hizli"] == "Hızlı" and "turbo" not in etiketler
    fan = {o["deger"]: o["etiket"] for o in bilgi["fan_hizi"]["oneriler"]}
    assert fan["cok_yuksek"] == "Çok yüksek" and "turbo" not in fan
    assert bilgi["ac"]["tip"] == "dugme"


def test_sesli_komut_eylemleri_surucude_var(monkeypatch):
    cihazlar = {"klima": dict(CIHAZ)}
    klima, ag = _kur(monkeypatch)
    for cumle, beklenen in (("klimayı 24 yap", {"desired": 24}),
                            ("klimayı aç", {"Operation": {"power": "On"}}),
                            ("klimayı kapat",
                             {"Operation": {"power": "Off"}})):
        komut = komut_ev.eslestir(cumle, cihazlar)
        assert komut["cihazlar"] == ["klima"]
        klima.eylem(komut["eylem"], komut["deger"])
        assert ag.istek()[2] == beklenen


# --- acilis modu ---

def _acilis_kur(monkeypatch, durumdaki_mod, cihaz_ek=None):
    import copy
    durum = copy.deepcopy(CIHAZLAR_YANITI)
    durum["Devices"][0]["Mode"]["modes"] = [durumdaki_mod]
    klima, ag = _kur(monkeypatch,
                     [http_yaniti(204), http_yaniti(204),
                      http_yaniti(200, durum)],
                     cihaz=dict(CIHAZ, **(cihaz_ek or {"acilis_modu": "isitma"})))
    monkeypatch.setattr(klima, "_arkada", lambda islev: islev())
    monkeypatch.setattr(klima, "_uyu", lambda sn: None)
    return klima, ag


def test_ac_acilis_modu_varsa_acildiktan_sonra_o_moda_gecer(monkeypatch):
    klima, ag = _acilis_kur(monkeypatch, "Heat")
    klima.ac()
    assert ag.istek(0)[2] == {"Operation": {"power": "On"}}
    assert ag.istek(1)[0] == "PUT /devices/0/mode HTTP/1.1"
    assert ag.istek(1)[2] == {"modes": ["Heat"]}
    assert len(ag.soketler) == 3          # ac + mod + durum; tuttu, tekrar yok


def test_ac_acilis_modu_tutmazsa_sinirli_dener_hata_firlatmaz(monkeypatch):
    klima, ag = _acilis_kur(monkeypatch, "Wind")   # klima isitmayi kabul etmiyor
    klima.ac()                                      # "ac" yine basarili
    mod_istekleri = [s for s in ag.soketler
                     if b"/mode " in s.giden.split(b"\r\n", 1)[0]]
    assert 1 <= len(mod_istekleri) <= klima.ACILIS_DENEME


def test_ac_acilis_modu_yanlis_yazilmissa_klima_acilmaz(monkeypatch):
    klima, ag = _acilis_kur(monkeypatch, "Heat", {"acilis_modu": "ılık"})
    with pytest.raises(ValueError, match="secenekler"):
        klima.ac()
    assert ag.soketler == []


def test_ac_acilis_modu_yoksa_tek_istek(monkeypatch):
    klima, ag = _kur(monkeypatch)
    monkeypatch.setattr(klima, "_arkada", lambda islev: pytest.fail("arka is"))
    klima.ac()
    assert len(ag.soketler) == 1


# --- seçenekler önekten (gercek cihaz: TP6X_RAC_17K okumasi) ---

# Gercek klimanin Mode.options listesi (sira modelden modele kayar: once
# ExtendOptionCode_1 gibi yeni ogeler araya giriyor; sira numarasi YOK).
GERCEK_SECENEKLER = [
    "Comode_Off", "Sleep_0", "Autoclean_Off", "Spi_Off", "FilterCleanAlarm_0",
    "OutdoorTemp_71", "CoolCapa_35", "WarmCapa_35", "UsagesDB_254",
    "FilterTime_10000", "ExtendOptionCode_1", "OptionCode_56506",
    "UpdateAllow_NotAllowed", "FilterAlarmTime_300", "Function_15",
    "Volume_100"]


def _yanit_ile(**degisen):
    """CIHAZLAR_YANITI'nin kopyasi; options / Alarms / Wind degistirilebilir."""
    veri = json.loads(json.dumps(CIHAZLAR_YANITI))
    c = veri["Devices"][0]
    if "secenekler" in degisen:
        c["Mode"]["options"] = degisen["secenekler"]
    if "alarmlar" in degisen:
        if degisen["alarmlar"] is None:
            c.pop("Alarms")
        else:
            c["Alarms"] = degisen["alarmlar"]
    if "ruzgar" in degisen:
        c["Wind"] = degisen["ruzgar"]
    return veri


def test_secenekler_onekten_okunur_sira_onemsiz(monkeypatch):
    klima, _ = _kur(monkeypatch, [http_yaniti(200, _yanit_ile(
        secenekler=list(reversed(GERCEK_SECENEKLER))))])
    d = klima.durum()
    assert d["dis_sicaklik"] == 16           # 71 - 55 (yaklasik)
    assert d["bip"] is True and d["oto_kurutma"] is False
    assert d["hava_temizleme"] is False and d["ozel_mod"] == "kapali"


@pytest.mark.parametrize("secenek, bip", [
    ("Volume_100", True), ("Volume_Mute", False), ("Volume_50", True),
    ("Volume_0", False)])
def test_bip_durumu(monkeypatch, secenek, bip):
    klima, _ = _kur(monkeypatch, [http_yaniti(200, _yanit_ile(
        secenekler=["Comode_Off", secenek]))])
    assert klima.durum()["bip"] is bip


def test_secenek_yoksa_alan_bos(monkeypatch):
    # Bu modelde olmayan ozellik panelde hic gorunmesin: None
    klima, _ = _kur(monkeypatch, [http_yaniti(200, _yanit_ile(
        secenekler=["Comode_Off"], alarmlar=None,
        ruzgar={"speedLevel": 1, "direction": "Fix"}))])
    d = klima.durum()
    for alan in ("dis_sicaklik", "bip", "oto_kurutma", "hava_temizleme",
                 "fan_basamak"):
        assert d[alan] is None, alan
    assert d["filtre_uyarisi"] is False


@pytest.mark.parametrize("secenek", ["OutdoorTemp_", "OutdoorTemp_abc",
                                     "OutdoorTemp_200", "OutdoorTemp_-90"])
def test_dis_sicaklik_anlamsizsa_bos(monkeypatch, secenek):
    klima, _ = _kur(monkeypatch, [http_yaniti(200, _yanit_ile(
        secenekler=["Comode_Off", secenek]))])
    assert klima.durum()["dis_sicaklik"] is None


def test_acik_secenekler_ve_filtre(monkeypatch):
    klima, _ = _kur(monkeypatch, [http_yaniti(200, _yanit_ile(
        secenekler=["Comode_Speed", "Autoclean_On", "Spi_On", "Volume_Mute",
                    "OutdoorTemp_55"],
        alarmlar=[]))])
    d = klima.durum()
    assert d["ozel_mod"] == "hizli"
    assert d["oto_kurutma"] is True and d["hava_temizleme"] is True
    assert d["bip"] is False and d["dis_sicaklik"] == 0
    assert d["filtre_uyarisi"] is False


def test_filtre_uyarisi_alarm_ya_da_secenekten(monkeypatch):
    klima, _ = _kur(monkeypatch, [http_yaniti(200, _yanit_ile(
        secenekler=["Comode_Off", "FilterCleanAlarm_1"], alarmlar=[]))])
    assert klima.durum()["filtre_uyarisi"] is True
    klima, _ = _kur(monkeypatch, [http_yaniti(200, _yanit_ile(
        secenekler=["Comode_Off"],
        alarmlar=[{"code": "OtherAlarm"}, "bozuk"]))])
    assert klima.durum()["filtre_uyarisi"] is False


def test_desteklenen_modlar_durumda_yok(monkeypatch):
    # Cihazin listesi Heat'i soylemiyor ama klima isitiyor: liste hicbir
    # yerde kullanilmaz, durumda da tasinmaz.
    klima, _ = _kur(monkeypatch, [http_yaniti(200, CIHAZLAR_YANITI)])
    assert "desteklenen_modlar" not in klima.durum()


# --- yeni eylemler: tek anahtar, durumu gosteren ---

@pytest.mark.parametrize("eylem, deger, giden", [
    ("bip", "ac", "Volume_100"), ("bip", "kapat", "Volume_Mute"),
    ("bip", True, "Volume_100"), ("bip", False, "Volume_Mute"),
    ("bip", "aç", "Volume_100"), ("bip", "kapalı", "Volume_Mute"),
    ("oto_kurutma", "ac", "Autoclean_On"),
    ("oto_kurutma", "kapat", "Autoclean_Off"),
    ("oto_kurutma", 1, "Autoclean_On"), ("oto_kurutma", 0, "Autoclean_Off"),
    ("hava_temizleme", "acik", "Spi_On"),
    ("hava_temizleme", "kapat", "Spi_Off")])
def test_anahtar_eylemleri_govde(monkeypatch, eylem, deger, giden):
    klima, ag = _kur(monkeypatch)
    klima.eylem(eylem, deger)
    assert ag.istek()[0] == "PUT /devices/0/mode HTTP/1.1"
    assert ag.istek()[2] == {"options": [giden]}


@pytest.mark.parametrize("eylem", ["bip", "oto_kurutma", "hava_temizleme"])
@pytest.mark.parametrize("bozuk", ["belki", "", 2, None])
def test_anahtar_eylemi_anlamsiz_degerde_gitmez(monkeypatch, eylem, bozuk):
    klima, ag = _kur(monkeypatch)
    with pytest.raises((ValueError, TypeError)):
        getattr(klima, eylem)(bozuk)
    assert ag.baglantilar == []


# --- "bu modda ac" (panel: kapaliyken moda dokunmak) ---

def test_ac_modla_acar_sonra_o_moda_gecer(monkeypatch):
    klima, ag = _acilis_kur(monkeypatch, "Cool", {})
    klima.eylem("ac", "sogutma")
    assert ag.istek(0)[2] == {"Operation": {"power": "On"}}
    assert ag.istek(1)[2] == {"modes": ["Cool"]}
    assert len(ag.soketler) == 3


def test_ac_modu_acilis_modunu_ezer(monkeypatch):
    klima, ag = _acilis_kur(monkeypatch, "Dry", {"acilis_modu": "isitma"})
    klima.eylem("ac", "nem_alma")
    assert ag.istek(1)[2] == {"modes": ["Dry"]}


def test_ac_yanlis_modla_klima_acilmaz(monkeypatch):
    klima, ag = _acilis_kur(monkeypatch, "Heat", {})
    with pytest.raises(ValueError, match="secenekler"):
        klima.eylem("ac", "buz")
    assert ag.soketler == []


def test_ac_degersiz_eski_gibi(monkeypatch):
    klima, ag = _acilis_kur(monkeypatch, "Heat")     # acilis_modu isitma
    klima.eylem("ac")
    assert ag.istek(1)[2] == {"modes": ["Heat"]}


# --- yazmadan sonra durum kisa sure onbellege girmesin ---

def test_yazmadan_sonra_onbellek_kisa(monkeypatch):
    klima, ag = _kur(monkeypatch)
    saat = [1000.0]
    monkeypatch.setattr(sk.time, "monotonic", lambda: saat[0])
    assert klima.DURUM_ONBELLEK_SN is None          # sunucunun varsayilani
    klima.sicaklik_ayarla(25)
    assert klima.DURUM_ONBELLEK_SN == pytest.approx(1.0)
    saat[0] += klima.TAZE_PENCERE_SN + 1
    assert klima.DURUM_ONBELLEK_SN is None
