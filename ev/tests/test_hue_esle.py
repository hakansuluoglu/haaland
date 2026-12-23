"""Hue eslestirme araci — sahte kopru, gecici dosyalar, gercek ag YOK."""
import json
import os
import stat

import pytest

from ev.arac import hue_esle, kesfet
from ev.suruculer import hue

ANAHTAR = "GIZLI-uygulama-anahtari-0123456789"
ADRES = "192.0.2.10"
KOPRU = "001788fffe123456"
AYAR = {"name": "Philips hue", "apiversion": "1.78.0",
        "bridgeid": KOPRU.upper(), "modelid": "BSB002"}

ISIKLAR = [
    {"id": "isik-1", "type": "light", "metadata": {"name": "Koltuk lambası"},
     "owner": {"rid": "cihaz-1", "rtype": "device"}, "on": {"on": True}},
    {"id": "isik-2", "type": "light", "metadata": {"name": "Tavan"},
     "owner": {"rid": "cihaz-2", "rtype": "device"}, "on": {"on": False}},
    {"id": "isik-3", "type": "light", "metadata": {"name": "Tavan"},
     "owner": {"rid": "cihaz-3", "rtype": "device"}, "on": {"on": False}},
]
ODALAR = [
    {"id": "oda-1", "type": "room", "metadata": {"name": "Salon"},
     "children": [{"rid": "cihaz-1", "rtype": "device"},
                  {"rid": "cihaz-2", "rtype": "device"}],
     "services": [{"rid": "grup-1", "rtype": "grouped_light"}]},
    {"id": "oda-2", "type": "room", "metadata": {"name": "Yatak odası"},
     "children": [{"rid": "cihaz-3", "rtype": "device"}],
     "services": [{"rid": "grup-2", "rtype": "grouped_light"}]},
]
BOLGELER = [
    {"id": "bolge-1", "type": "zone", "metadata": {"name": "Alt kat"},
     "children": [{"rid": "isik-1", "rtype": "light"}],
     "services": [{"rid": "grup-3", "rtype": "grouped_light"}]},
]


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("http.client.HTTPSConnection.connect", patla)
    monkeypatch.setattr("socket.create_connection", patla)
    monkeypatch.setattr("socket.socket.sendto", patla)
    monkeypatch.setattr(hue.time, "sleep", lambda sn: None)


class SahteKopru:
    """hue.http_istek yerine gecer. dugme: kacinci eslestirme isteginde
    dugmeye basilmis sayilsin (None = hic basilmaz)."""

    def __init__(self, dugme=1, gecerli=(ANAHTAR,), tls_hatasi=None,
                 esle_yaniti=None):
        self.dugme, self.gecerli = dugme, set(gecerli)
        self.tls_hatasi, self.esle_yaniti = tls_hatasi, esle_yaniti
        self.istekler = []

    def __call__(self, adres, yontem, yol, govde=None, anahtar=None,
                 kopru_kimligi=None, dogrula=True):
        self.istekler.append({"yontem": yontem, "yol": yol, "govde": govde,
                              "anahtar": anahtar, "dogrula": dogrula,
                              "kopru_kimligi": kopru_kimligi})
        assert adres == ADRES
        if self.tls_hatasi and dogrula:
            raise hue.HueSertifikaHatasi(self.tls_hatasi)
        if (yontem, yol) == ("GET", "/api/0/config"):
            return 200, AYAR
        if (yontem, yol) == ("POST", "/api"):
            if self.esle_yaniti is not None:
                return self.esle_yaniti
            deneme = sum(1 for i in self.istekler if i["yol"] == "/api")
            if self.dugme is not None and deneme >= self.dugme:
                return 200, [{"success": {"username": ANAHTAR}}]
            return 200, [{"error": {"type": 101, "address": "",
                                    "description": "link button not pressed"}}]
        if anahtar not in self.gecerli:
            return 403, None
        veri = {"/clip/v2/resource/light": ISIKLAR,
                "/clip/v2/resource/room": ODALAR,
                "/clip/v2/resource/zone": BOLGELER}[yol]
        return 200, {"errors": [], "data": veri}

    def esleme_sayisi(self):
        return sum(1 for i in self.istekler if i["yol"] == "/api")


class Saat:
    """Uyumadan ilerleyen saat: bekle() zamani ileri sarar."""

    def __init__(self):
        self.simdi, self.beklemeler = 1000.0, []

    def saat(self):
        return self.simdi

    def bekle(self, sn):
        self.beklemeler.append(sn)
        self.simdi += sn


@pytest.fixture
def ortam(monkeypatch, tmp_path):
    """(calistir, kopru_kur, cikti, gizli_dosya, saat) — her sey sahte."""
    satirlar, saat = [], Saat()
    gizli = tmp_path / "gizli.json"
    cihaz = tmp_path / "cihazlar.json"

    def kopru_kur(**secenekler):
        kopru = SahteKopru(**secenekler)
        monkeypatch.setattr(hue, "http_istek", kopru)
        return kopru

    def calistir(**secenekler):
        secenekler.setdefault("adres", ADRES)
        secenekler.setdefault("yaz", satirlar.append)
        return hue_esle.calistir(
            gizli_dosya=gizli, cihaz_dosya=cihaz, bekle=saat.bekle,
            saat=saat.saat, **secenekler)

    class Ortam:
        pass
    o = Ortam()
    o.calistir, o.kopru_kur, o.satirlar = calistir, kopru_kur, satirlar
    o.gizli, o.cihaz, o.saat = gizli, cihaz, saat
    o.cikti = lambda: "\n".join(satirlar)
    return o


def _taslak(cikti):
    """Ciktidaki yapistirilabilir JSON blogunu cozer."""
    bas, son = cikti.index("\n{"), cikti.rindex("\n}")
    return json.loads(cikti[bas:son + 2])


# --- eslestirme ---

def test_basarili_eslestirme_anahtari_yazar_taslak_basar(ortam, capsys):
    kopru = ortam.kopru_kur(dugme=3)
    assert ortam.calistir() == 0
    assert json.loads(ortam.gizli.read_text()) == {"hue_anahtar": ANAHTAR}
    assert kopru.esleme_sayisi() == 3
    assert ortam.saat.beklemeler == [hue_esle.ARALIK_SN] * 2
    esle = [i for i in kopru.istekler if i["yol"] == "/api"][0]
    assert esle["yontem"] == "POST" and esle["anahtar"] is None
    assert set(esle["govde"]) == {"devicetype"}
    assert esle["kopru_kimligi"] == KOPRU and esle["dogrula"] is True
    assert "düğme" in ortam.cikti()
    assert ANAHTAR not in ortam.cikti()  # anahtar hicbir yere yazdirilmaz
    yakalanan = capsys.readouterr()
    assert yakalanan.out + yakalanan.err == ""


def test_gercek_ekran_ciktisinda_anahtar_yok(ortam, capsys):
    # varsayilan cikti (ekran) ile: ekrana gidenin tamami
    ortam.kopru_kur()
    assert ortam.calistir(yaz=hue_esle._ekrana) == 0
    yakalanan = capsys.readouterr()
    assert "hue_koltuk_lambasi" in yakalanan.out
    assert ANAHTAR not in yakalanan.out + yakalanan.err


def test_taslak_isiklar_ve_odalar(ortam):
    ortam.kopru_kur()
    ortam.calistir()
    taslak = _taslak(ortam.cikti())
    assert taslak["hue_koltuk_lambasi"] == {
        "ad": "Koltuk lambası", "takma_adlar": [], "oda": "salon",
        "tur": "isik", "surucu": "hue", "adres": ADRES,
        "kopru_kimligi": KOPRU, "hue_tur": "light", "hue_id": "isik-1"}
    # ayni adli iki isik: kimlikler cakismaz, odalari ayirt eder
    assert taslak["hue_tavan"]["hue_id"] == "isik-2"
    assert taslak["hue_tavan"]["oda"] == "salon"
    assert taslak["hue_tavan_2"]["hue_id"] == "isik-3"
    assert taslak["hue_tavan_2"]["oda"] == "yatak"
    # odalar ve bolgeler grup olarak
    assert taslak["hue_salon_isiklari"] == {
        "ad": "Salon ışıkları", "takma_adlar": [], "oda": "salon",
        "tur": "isik", "surucu": "hue", "adres": ADRES,
        "kopru_kimligi": KOPRU, "hue_tur": "grouped_light",
        "hue_id": "grup-1"}
    assert taslak["hue_yatak_odasi_isiklari"]["hue_id"] == "grup-2"
    assert taslak["hue_alt_kat_isiklari"]["hue_id"] == "grup-3"
    assert len(taslak) == 6
    # taslaklar surucunun kabul ettigi kayitlar
    from ev import surucu
    surucu.olustur(taslak, {"hue_anahtar": ANAHTAR})


def test_dugmeye_basilmazsa_sure_dolar(ortam):
    kopru = ortam.kopru_kur(dugme=None)
    assert ortam.calistir() == 1
    assert not ortam.gizli.exists()
    # ~30 sn boyunca yokladi, sonra birakti
    toplam = sum(ortam.saat.beklemeler)
    assert hue_esle.SURE_SN <= toplam < hue_esle.SURE_SN + hue_esle.ARALIK_SN
    assert kopru.esleme_sayisi() == len(ortam.saat.beklemeler) + 1
    assert "düğme" in ortam.cikti() and "yeniden" in ortam.cikti()
    assert "\n{" not in ortam.cikti()  # taslak yok


def test_baska_kopru_hatasi_beklemeden_durur(ortam):
    ortam.kopru_kur(esle_yaniti=(200, [{"error": {
        "type": 7, "description": "invalid value for parameter"}}]))
    assert ortam.calistir() == 1
    assert ortam.saat.beklemeler == []
    assert "invalid value" in ortam.cikti()
    assert not ortam.gizli.exists()


@pytest.mark.parametrize("yanit", [(200, None), (500, None), (200, {}),
                                   (200, [{"success": {}}])])
def test_anlasilmayan_eslestirme_yaniti(ortam, yanit):
    ortam.kopru_kur(esle_yaniti=yanit)
    assert ortam.calistir() == 1
    assert not ortam.gizli.exists()


def test_kopruye_ulasilamazsa(ortam, monkeypatch):
    def zaman_asimi(*a, **k):
        raise TimeoutError("timed out")
    monkeypatch.setattr(hue, "http_istek", zaman_asimi)
    assert ortam.calistir() == 1
    assert "ulaş" in ortam.cikti()
    assert not ortam.gizli.exists()


def test_eslestirme_sirasinda_baglanti_koparsa(ortam, monkeypatch):
    kopru = SahteKopru(dugme=None)

    def kopan(adres, yontem, yol, **k):
        if yol == "/api" and kopru.esleme_sayisi() >= 2:
            raise OSError("connection reset")
        return kopru(adres, yontem, yol, **k)

    monkeypatch.setattr(hue, "http_istek", kopan)
    assert ortam.calistir() == 1
    assert "ulaş" in ortam.cikti()


def test_adreste_hue_yoksa(ortam, monkeypatch):
    monkeypatch.setattr(hue, "http_istek",
                        lambda *a, **k: (200, {"name": "yazici"}))
    assert ortam.calistir() == 1
    assert ADRES in ortam.cikti()


# --- TLS ---

def test_sertifika_dogrulanamazsa_durur_ve_anahtar_istemez(ortam):
    kopru = ortam.kopru_kur(tls_hatasi="self-signed certificate")
    assert ortam.calistir() == 1
    assert kopru.esleme_sayisi() == 0
    assert "self-signed certificate" in ortam.cikti()
    assert "--tls-dogrulamasiz" in ortam.cikti()
    assert not ortam.gizli.exists()


def test_kimlik_uyusmazligi_eslestirmede_cikarsa(ortam, monkeypatch):
    # Yoklama yalniz zinciri sinar; kopru kimligi denetimi ilk kimlikli
    # istekte patlayabilir — o da ayni sade mesajla bitmeli.
    kopru = SahteKopru()

    def kimlik_tutmaz(adres, yontem, yol, **k):
        if k.get("kopru_kimligi"):
            raise hue.HueSertifikaHatasi("baska bir kopruye ait")
        return kopru(adres, yontem, yol, **k)

    monkeypatch.setattr(hue, "http_istek", kimlik_tutmaz)
    assert ortam.calistir() == 1
    assert "--tls-dogrulamasiz" in ortam.cikti()
    assert not ortam.gizli.exists()


def test_dogrulamasiz_acikca_istenirse_taslaga_islenir(ortam):
    kopru = ortam.kopru_kur(tls_hatasi="self-signed certificate")
    assert ortam.calistir(dogrula=False) == 0
    assert all(i["dogrula"] is False for i in kopru.istekler[1:])
    taslak = _taslak(ortam.cikti())
    assert all(k["tls_dogrulama"] is False for k in taslak.values())
    assert "doğrulama" in ortam.cikti()  # uyari satiri


# --- kopruyu bulma ---

def test_adres_verilmezse_kesifle_bulur(ortam, monkeypatch):
    ortam.kopru_kur()
    monkeypatch.setattr(kesfet, "_mdns_yayin",
                        lambda paket: [(ADRES, b"..\x04_hue\x04_tcp..")])
    assert ortam.calistir(adres=None) == 0
    assert _taslak(ortam.cikti())["hue_tavan"]["adres"] == ADRES


def test_kesif_bulamazsa_adres_ister(ortam, monkeypatch):
    kopru = ortam.kopru_kur()
    monkeypatch.setattr(kesfet, "_mdns_yayin", lambda paket: [])
    assert ortam.calistir(adres=None) == 1
    assert "--adres" in ortam.cikti()
    assert kopru.istekler == []


def test_birden_fazla_kopru_varsa_sectirir(ortam, monkeypatch):
    monkeypatch.setattr(kesfet, "hue_tara", lambda: [
        {"adres": "192.0.2.10", "kopru_kimligi": "a", "model": "BSB002",
         "ad": "x", "api": "1", "tls_sorunu": None},
        {"adres": "192.0.2.20", "kopru_kimligi": "b", "model": "BSB002",
         "ad": "y", "api": "1", "tls_sorunu": None}])
    assert ortam.calistir(adres=None) == 1
    assert "192.0.2.10" in ortam.cikti() and "192.0.2.20" in ortam.cikti()


# --- yeniden kosma ---

def test_zaten_eslesmisse_dugme_istemez(ortam):
    ortam.gizli.write_text(json.dumps({"hue_anahtar": ANAHTAR,
                                       "ntfy_konu": "x"}))
    kopru = ortam.kopru_kur(dugme=None)
    assert ortam.calistir() == 0
    assert kopru.esleme_sayisi() == 0
    assert json.loads(ortam.gizli.read_text()) == {"hue_anahtar": ANAHTAR,
                                                   "ntfy_konu": "x"}
    assert len(_taslak(ortam.cikti())) == 6
    assert ANAHTAR not in ortam.cikti()


def test_eski_anahtar_reddedilirse_yeniden_esler(ortam):
    ortam.gizli.write_text(json.dumps({"hue_anahtar": "ESKI-anahtar-000"}))
    kopru = ortam.kopru_kur(dugme=1)
    assert ortam.calistir() == 0
    assert kopru.esleme_sayisi() == 1
    assert json.loads(ortam.gizli.read_text()) == {"hue_anahtar": ANAHTAR}
    assert "ESKI-anahtar-000" not in ortam.cikti()


def test_kayitli_isiklar_taslakta_tekrarlanmaz(ortam):
    ortam.cihaz.write_text(json.dumps({
        "hue_tavan": {"ad": "Salon tavan", "oda": "salon", "tur": "isik",
                      "surucu": "hue", "adres": ADRES, "hue_id": "isik-2"},
        "lamba": {"ad": "Lamba", "oda": "salon", "tur": "isik",
                  "surucu": "wiz", "adres": "192.0.2.50"}}))
    ortam.kopru_kur()
    assert ortam.calistir() == 0
    taslak = _taslak(ortam.cikti())
    assert "isik-2" not in [k["hue_id"] for k in taslak.values()]
    # var olan kimlikle cakisan ad yeni bir kimlik alir (yapistirinca ezmesin)
    assert taslak["hue_tavan_2"]["hue_id"] == "isik-3"
    assert len(taslak) == 5


def test_hepsi_kayitliysa_taslak_basmaz(ortam):
    idler = ["isik-1", "isik-2", "isik-3", "grup-1", "grup-2", "grup-3"]
    ortam.cihaz.write_text(json.dumps({
        "k%d" % n: {"ad": "x", "oda": "salon", "tur": "isik",
                    "surucu": "hue", "adres": ADRES, "hue_id": kimlik}
        for n, kimlik in enumerate(idler)}))
    ortam.kopru_kur()
    assert ortam.calistir() == 0
    assert "\n{" not in ortam.cikti()


def test_bozuk_gizli_dosyasi_eslestirmeden_once_durdurur(ortam):
    # Anahtar alinip dosyaya yazilamazsa kopruye bos yere kayit acilmis
    # olur; dosya sorunu dugmeden ONCE yakalanir.
    ortam.gizli.write_text("{bozuk json")
    kopru = ortam.kopru_kur()
    assert ortam.calistir() == 1
    assert kopru.istekler == []
    assert ortam.gizli.read_text() == "{bozuk json"


def test_listeleme_patlarsa_anahtar_yine_kayitli_ve_sizmaz(ortam, monkeypatch):
    kopru = SahteKopru()

    def liste_bozuk(adres, yontem, yol, **k):
        if yol.startswith("/clip/"):
            return 500, {"errors": [{"description": "oops " + ANAHTAR}]}
        return kopru(adres, yontem, yol, **k)

    monkeypatch.setattr(hue, "http_istek", liste_bozuk)
    assert ortam.calistir() == 1
    assert json.loads(ortam.gizli.read_text()) == {"hue_anahtar": ANAHTAR}
    assert ANAHTAR not in ortam.cikti()
    assert "oops" in ortam.cikti()


def test_anahtar_kaydedilemezse_kopruyu_suclamaz(ortam, monkeypatch):
    ortam.kopru_kur()

    def yazilamaz(*a, **k):
        raise PermissionError("salt okunur dosya sistemi")

    monkeypatch.setattr(hue_esle, "gizli_yaz", yazilamaz)
    assert ortam.calistir() == 1
    cikti = ortam.cikti()
    assert "yazamadım" in cikti and "ulaş" not in cikti
    assert ANAHTAR not in cikti
    assert "\n{" not in cikti


# --- gizli.json yazimi ---

def _kip(dosya):
    return stat.S_IMODE(os.stat(dosya).st_mode)


def test_gizli_yaz_yeni_dosya_600(tmp_path):
    dosya = tmp_path / "gizli.json"
    hue_esle.gizli_yaz(ANAHTAR, dosya)
    assert json.loads(dosya.read_text()) == {"hue_anahtar": ANAHTAR}
    assert _kip(dosya) == 0o600
    assert os.listdir(tmp_path) == ["gizli.json"]  # gecici dosya kalmaz


def test_gizli_yaz_digerlerini_korur_ve_kipi_daraltir(tmp_path):
    dosya = tmp_path / "gizli.json"
    dosya.write_text(json.dumps({"ntfy_konu": "x", "hue_anahtar": "eski",
                                 "homeconnect": {"client_id": "c"}}))
    os.chmod(dosya, 0o644)
    hue_esle.gizli_yaz(ANAHTAR, dosya)
    assert json.loads(dosya.read_text()) == {
        "ntfy_konu": "x", "hue_anahtar": ANAHTAR,
        "homeconnect": {"client_id": "c"}}
    assert _kip(dosya) == 0o600


def test_gizli_yaz_sembolik_bagi_ezmez(tmp_path):
    # Worktree'de gizli.json ana dizindeki dosyaya bagdir.
    gercek = tmp_path / "ana" / "gizli.json"
    gercek.parent.mkdir()
    gercek.write_text(json.dumps({"baska": 1}))
    bag = tmp_path / "gizli.json"
    bag.symlink_to(gercek)
    hue_esle.gizli_yaz(ANAHTAR, bag)
    assert bag.is_symlink()
    assert json.loads(gercek.read_text()) == {"baska": 1,
                                              "hue_anahtar": ANAHTAR}
    assert _kip(gercek) == 0o600


def test_gizli_yaz_yarida_kalirsa_eski_dosya_saglam(tmp_path, monkeypatch):
    dosya = tmp_path / "gizli.json"
    dosya.write_text(json.dumps({"ntfy_konu": "x"}))

    def patla(*a, **k):
        raise OSError("disk dolu")

    monkeypatch.setattr(hue_esle.os, "replace", patla)
    with pytest.raises(OSError):
        hue_esle.gizli_yaz(ANAHTAR, dosya)
    assert json.loads(dosya.read_text()) == {"ntfy_konu": "x"}
    assert os.listdir(tmp_path) == ["gizli.json"]  # anahtarli artik kalmaz


def test_gizli_yaz_eski_gecici_dosyanin_kipini_devralmaz(tmp_path):
    dosya = tmp_path / "gizli.json"
    artik = tmp_path / "gizli.json.yeni"
    artik.write_text("yarim")
    os.chmod(artik, 0o644)
    hue_esle.gizli_yaz(ANAHTAR, dosya)
    assert _kip(dosya) == 0o600
    assert json.loads(dosya.read_text()) == {"hue_anahtar": ANAHTAR}


# --- komut satiri ---

def test_main_argumanlari_iletir(monkeypatch):
    gelen = {}
    monkeypatch.setattr(hue_esle, "calistir",
                        lambda **k: gelen.update(k) or 0)
    assert hue_esle.main(["--adres", ADRES]) == 0
    assert gelen == {"adres": ADRES, "dogrula": True}
    assert hue_esle.main(["--tls-dogrulamasiz"]) == 0
    assert gelen == {"adres": None, "dogrula": False}


def test_kimlik_uret():
    assert hue_esle.kimlik_uret("Çalışma Odası / Işık №2") == \
        "calisma_odasi_isik_2"
    assert hue_esle.kimlik_uret("İÇ ŞÖĞÜ") == "ic_sogu"
    assert hue_esle.kimlik_uret("!!!") == ""
