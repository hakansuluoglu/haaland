"""Cihaza gore erisim (ev/erisim.py): duzey tespiti, izin listesi dosyasi,
komsu tablosu onbellegi, son gorulen cihazlar.

Gercek aga hic cikilmaz: komsu tablosu okuyucusu (tablo_oku) ve saatler
sahtedir; dosyalar tmp_path'te.
"""
import ipaddress
import json
import os
import stat

import pytest

from ev import erisim

BEN = "192.168.1.74"          # sunucunun kendi adresi (soketin yerel ucu)
TELEFON = "192.168.1.25"
TELEFON_MAC = "a4:83:e7:11:22:33"
YABANCI = "192.168.1.77"
YABANCI_MAC = "5c:02:14:aa:bb:cc"

IPHONE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) "
             "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 "
             "Mobile/15E148 Safari/604.1")


class Saat:
    """Hem duvar saati hem tekduze saat: elle ilerletilir."""

    def __init__(self, simdi=1_800_000_000.0):
        self.simdi = simdi

    def __call__(self):
        return self.simdi

    def ilerle(self, sn):
        self.simdi += sn


class Tablo:
    """Sahte komsu tablosu okuyucusu; kac kez okundugunu sayar."""

    def __init__(self, tablo=None):
        self.tablo = dict(tablo or {})
        self.okuma = 0
        self.hata = None

    def __call__(self):
        self.okuma += 1
        if self.hata:
            raise self.hata
        return dict(self.tablo)


def _sade(mac):
    return mac.replace(":", "")


@pytest.fixture()
def ortam(tmp_path):
    saat = Saat()
    tablo = Tablo({TELEFON: _sade(TELEFON_MAC), YABANCI: _sade(YABANCI_MAC)})
    dosya = tmp_path / "erisim.json"
    e = erisim.Erisim(dosya=dosya, tablo_oku=tablo, saat=saat, sayac=saat)
    return e, tablo, saat, dosya


# --- bu makine mi ---

@pytest.mark.parametrize("es,yerel,beklenen", [
    ("127.0.0.1", "127.0.0.1", True),
    ("127.0.0.5", "127.0.0.1", True),          # 127/8'in tamami
    ("::1", "::1", True),
    ("::ffff:127.0.0.1", "::ffff:127.0.0.1", True),
    (BEN, BEN, True),                          # kendi ag adresine baglandi
    ("::ffff:192.168.1.74", BEN, True),
    (TELEFON, BEN, False),
    ("100.64.0.103", "100.64.0.9", False),  # Tailscale
    ("192.168.1.61", "192.168.1.74", False),    # on ek benzerligi yetmez
    ("", BEN, False), (None, None, False), ("localhost", BEN, False),
    (BEN, None, False), ("0.0.0.0", "0.0.0.0", False),
    ("bozuk", "bozuk", False),                 # ayni metin = ayni adres degil
])
def test_yerel_mi(es, yerel, beklenen):
    assert erisim.yerel_mi(es, yerel) is beklenen


# --- duzey ---

def test_bu_makine_yoneticidir_ve_hicbir_seye_dokunmaz(ortam):
    e, tablo, _, dosya = ortam
    assert e.tani("127.0.0.1", "127.0.0.1").duzey == erisim.YONETICI
    assert e.tani(BEN, BEN).duzey == erisim.YONETICI
    assert tablo.okuma == 0                 # komsu tablosu hic okunmadi
    assert not dosya.exists()
    assert list(dosya.parent.iterdir()) == []   # hicbir dosya yazilmadi


def test_izinli_olmayan_cihaz_misafirdir(ortam):
    e, _, _, _ = ortam
    kim = e.tani(TELEFON, BEN)
    assert kim.duzey == erisim.MISAFIR
    assert kim.ad is None and kim.mac is None   # misafire dair kimlik tasinmaz


def test_izin_verilen_cihaz_izinlidir(ortam):
    e, _, _, _ = ortam
    e.izin_ver(TELEFON_MAC, "Deniz telefon")
    kim = e.tani(TELEFON, BEN)
    assert (kim.duzey, kim.ad) == (erisim.IZINLI, "Deniz telefon")
    assert e.tani(YABANCI, BEN).duzey == erisim.MISAFIR


def test_kaldirilan_cihaz_hemen_misafir_olur(ortam):
    e, _, _, _ = ortam
    e.izin_ver(TELEFON_MAC, "Deniz telefon")
    assert e.tani(TELEFON, BEN).duzey == erisim.IZINLI
    assert e.kaldir("A4-83-E7-11-22-33") is True
    assert e.tani(TELEFON, BEN).duzey == erisim.MISAFIR
    assert e.kaldir(TELEFON_MAC) is False       # listede yok


def test_mac_bilinmiyorsa_misafir(ortam):
    e, tablo, _, _ = ortam
    e.izin_ver(TELEFON_MAC, "Deniz telefon")
    assert e.tani("192.168.1.99", BEN).duzey == erisim.MISAFIR
    tablo.tablo = {}
    assert e.tani("192.168.1.98", BEN).duzey == erisim.MISAFIR


# 100.64.0.0/10'un son kullanilabilir adresi (araligin ust ucu)
CGNAT_UST = str(ipaddress.ip_network("100.64.0.0/10")[-2])


@pytest.mark.parametrize("es", [
    "100.64.0.1", "100.64.0.103", CGNAT_UST,           # Tailscale / CGNAT
    "fe80::1", "2001:db8::5", "fe80::1%en0",              # IPv6
    "", None, "bozuk", "192.168.1", 7,
])
def test_tailscale_ipv6_ve_bozuk_adres_misafir(tmp_path, es):
    """Komsu tablosunda karsiligi GORUNSE bile bu adresler MAC'e baglanmaz."""
    tablo = Tablo({str(es): _sade(TELEFON_MAC)})
    e = erisim.Erisim(dosya=tmp_path / "erisim.json", tablo_oku=tablo)
    e.izin_ver(TELEFON_MAC, "Deniz telefon")
    assert e.tani(es, "100.64.0.9").duzey == erisim.MISAFIR
    assert tablo.okuma == 0


def test_komsu_tablosu_patlarsa_misafir(ortam, capsys):
    e, tablo, _, _ = ortam
    e.izin_ver(TELEFON_MAC, "Deniz telefon")
    tablo.hata = RuntimeError("arp yok")
    assert e.tani(TELEFON, BEN).duzey == erisim.MISAFIR


@pytest.mark.parametrize("bozuk", [
    None, [], "metin", {TELEFON: None}, {TELEFON: "ff:ff:ff:ff:ff:ff"},
    {TELEFON: "zz"}, {TELEFON: 5}, {TELEFON: ["a4:83:e7:11:22:33"]},
])
def test_komsu_tablosu_sacmalarsa_misafir(tmp_path, bozuk):
    e = erisim.Erisim(dosya=tmp_path / "erisim.json", tablo_oku=lambda: bozuk)
    e.izin_ver(TELEFON_MAC, "Deniz telefon")
    assert e.tani(TELEFON, BEN).duzey == erisim.MISAFIR


def test_komsu_tablosundaki_yazim_farki_onemsiz(tmp_path):
    """macOS `arp` bastaki sifiri atar; okuyucu sade vermese de tanimali."""
    e = erisim.Erisim(dosya=tmp_path / "erisim.json",
                      tablo_oku=lambda: {TELEFON: "A4:83:E7:11:22:33"})
    e.izin_ver("a483.e711.2233", "Deniz telefon")
    assert e.tani(TELEFON, BEN).duzey == erisim.IZINLI


def test_beklenmeyen_hata_misafire_duser(ortam, monkeypatch, capsys):
    e, _, _, _ = ortam
    e.izin_ver(TELEFON_MAC, "Deniz telefon")

    def patla(*a, **k):
        raise RuntimeError("icerde bir sey koptu")

    monkeypatch.setattr(e, "_izinli_guncel", patla)
    assert e.tani(TELEFON, BEN) == erisim.Kimlik(erisim.MISAFIR, None, None)
    assert "icerde bir sey koptu" in capsys.readouterr().err


# --- vekil (proxy) basliklari: yalniz DUSURUR ---

@pytest.mark.parametrize("basliklar,beklenen", [
    ([], False), (["Host", "User-Agent", "Accept"], False),
    (["X-Forwarded-For"], True), (["x-forwarded-host"], True),
    (["X-Forwarded-Proto"], True), (["Forwarded"], True),
    (["X-Real-IP"], True), (["Via"], True),
    (["Tailscale-User-Login"], True), (["Host", "VIA"], True),
])
def test_vekil_basligi_var(basliklar, beklenen):
    assert erisim.vekil_basligi_var(basliklar) is beklenen


def test_vekilden_gelen_yerel_istek_yonetici_olamaz(ortam):
    """`tailscale serve` / ters vekil istegi 127.0.0.1'den getirir: uzaktaki
    kisi bu makineymis gibi gorunmesin."""
    e, _, _, _ = ortam
    assert e.tani("127.0.0.1", "127.0.0.1",
                  vekil=True).duzey == erisim.MISAFIR
    assert e.tani(BEN, BEN, vekil=True).duzey == erisim.MISAFIR


def test_vekil_bayragi_duzeyi_asla_yukseltmez(ortam):
    e, _, _, _ = ortam
    assert e.tani(YABANCI, BEN, vekil=True).duzey == erisim.MISAFIR
    e.izin_ver(TELEFON_MAC, "Deniz telefon")
    # ag uzerinden gelen istekte baslik hicbir seyi degistirmez
    assert e.tani(TELEFON, BEN, vekil=True).duzey == erisim.IZINLI
    assert e.tani(YABANCI, BEN, vekil=True).duzey == erisim.MISAFIR


# --- komsu tablosu onbellegi ---

def test_komsu_tablosu_kisa_sure_onbellekte(ortam):
    e, tablo, saat, _ = ortam
    for _ in range(5):
        e.tani(TELEFON, BEN)
        e.tani(YABANCI, BEN)
    assert tablo.okuma == 1
    saat.ilerle(erisim.KOMSU_OMRU_SN - 1)
    e.tani(TELEFON, BEN)
    assert tablo.okuma == 1
    saat.ilerle(2)
    e.tani(TELEFON, BEN)
    assert tablo.okuma == 2


def test_onbellekte_olmayan_adres_tabloyu_yeniden_okutur_ama_seyrek(ortam):
    """Yeni baglanan telefon 30 sn beklemesin; ama tanimsiz bir adres her
    istekte `arp` kosturamasin."""
    e, tablo, saat, _ = ortam
    e.izin_ver(TELEFON_MAC, "Deniz telefon")
    yeni = "192.168.1.30"
    e.tani(yeni, BEN)
    assert tablo.okuma == 1
    for _ in range(20):
        assert e.tani(yeni, BEN).duzey == erisim.MISAFIR
    assert tablo.okuma == 1                 # taban sure dolmadan okunmaz
    tablo.tablo[yeni] = _sade(TELEFON_MAC)  # telefon yeni adresle geldi
    saat.ilerle(erisim.KOMSU_YENIDEN_SN + 0.1)
    assert e.tani(yeni, BEN).duzey == erisim.IZINLI
    assert tablo.okuma == 2


def test_onbellek_suresi_dolunca_adresin_yeni_sahibi_gorulur(ortam):
    e, tablo, saat, _ = ortam
    e.izin_ver(TELEFON_MAC, "Deniz telefon")
    assert e.tani(TELEFON, BEN).duzey == erisim.IZINLI
    tablo.tablo[TELEFON] = _sade(YABANCI_MAC)   # adresi baskasi aldi
    saat.ilerle(erisim.KOMSU_OMRU_SN + 1)
    assert e.tani(TELEFON, BEN).duzey == erisim.MISAFIR


def test_tablo_okunurken_bekleyen_istek_sinirli_bekler_ve_misafir_olur(
        tmp_path, monkeypatch):
    import threading
    basladi, birak = threading.Event(), threading.Event()

    def yavas():
        basladi.set()
        birak.wait(5)
        return {TELEFON: _sade(TELEFON_MAC)}

    monkeypatch.setattr(erisim, "KOMSU_BEKLEME_SN", 0.05)
    e = erisim.Erisim(dosya=tmp_path / "erisim.json", tablo_oku=yavas)
    e.izin_ver(TELEFON_MAC, "Deniz telefon")
    sonuc = []
    ilk = threading.Thread(target=lambda: sonuc.append(e.tani(TELEFON, BEN)))
    ilk.start()
    assert basladi.wait(5)
    assert e.tani(TELEFON, BEN).duzey == erisim.MISAFIR   # beklemedi, kapali
    birak.set()
    ilk.join(5)
    assert sonuc[0].duzey == erisim.IZINLI


# --- ad ve MAC denetimi ---

@pytest.mark.parametrize("ad,beklenen", [
    ("Deniz telefon", "Deniz telefon"),
    ("  Deniz   telefon ", "Deniz telefon"),
    ("Deniz'in iPhone'u", "Deniz'in iPhone'u"),
    ("Salon tableti (eski) - 2", "Salon tableti (eski) - 2"),
    ("Öğle_çayı.şüğ", "Öğle_çayı.şüğ"),
])
def test_ad_dogrula_kabul(ad, beklenen):
    assert erisim.ad_dogrula(ad) == beklenen


@pytest.mark.parametrize("ad", [
    "", "   ", None, 5, ["a"], {"a": 1}, "a" * 41, "<script>", "a<b", "a>b",
    'tirnak"li', "a&b", "satir\nsonu", "sekme\tli", "sifir\x00", "a/b",
    "a\\b", "a;b", "a=b", "{x}", "a‮b", "a​b", "😀",
])
def test_ad_dogrula_ret(ad):
    with pytest.raises(erisim.Gecersiz):
        erisim.ad_dogrula(ad)


@pytest.mark.parametrize("mac", [
    "A4:83:E7:11:22:33", "a4-83-e7-11-22-33", "a483e7112233",
    "a483.e711.2233", " a4:83:e7:11:22:33 ",
])
def test_mac_dogrula_kabul(mac):
    assert erisim.mac_dogrula(mac) == "a483e7112233"


@pytest.mark.parametrize("mac", [
    "", None, 5, "a4:83:e7:11:22", "a4:83:e7:11:22:33:44", "zz:83:e7:11:22:33",
    "ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00", "01:00:5e:00:00:fb",
    "a4:83:e7:11:22:33; rm -rf /", ["a4:83:e7:11:22:33"], "*",
])
def test_mac_dogrula_ret(mac):
    with pytest.raises(erisim.Gecersiz):
        erisim.mac_dogrula(mac)


def test_izin_ver_gecersiz_girdiyi_yazmaz(ortam):
    e, _, _, dosya = ortam
    with pytest.raises(erisim.Gecersiz):
        e.izin_ver("bozuk", "Deniz telefon")
    with pytest.raises(erisim.Gecersiz):
        e.izin_ver(TELEFON_MAC, "<b>")
    assert not dosya.exists()
    assert e.liste()["izinli"] == []


# --- izin listesi dosyasi ---

def test_dosya_bicimi_600_ve_atomik(ortam):
    e, _, saat, dosya = ortam
    kayit = e.izin_ver("A4-83-E7-11-22-33", "  Deniz   telefon ")
    assert kayit == {"mac": TELEFON_MAC, "ad": "Deniz telefon",
                     "eklendi": int(saat.simdi), "duzey": "izinli"}
    veri = json.loads(dosya.read_text(encoding="utf-8"))
    assert veri["izinli"] == {TELEFON_MAC: {"ad": "Deniz telefon",
                                            "eklendi": int(saat.simdi)}}
    assert "_not" in veri
    assert stat.S_IMODE(dosya.stat().st_mode) == 0o600
    assert [p.name for p in dosya.parent.iterdir()] == ["erisim.json"]


def test_yeniden_izin_adi_degistirir_eklenme_ani_kalir(ortam):
    e, _, saat, dosya = ortam
    ilk = e.izin_ver(TELEFON_MAC, "Telefon")
    saat.ilerle(500)
    sonra = e.izin_ver(TELEFON_MAC, "Deniz telefon")
    assert sonra["eklendi"] == ilk["eklendi"]
    assert [c["ad"] for c in e.liste()["izinli"]] == ["Deniz telefon"]


def test_yazma_hatasinda_eski_dosya_durur(ortam, monkeypatch):
    e, _, _, dosya = ortam
    e.izin_ver(TELEFON_MAC, "Deniz telefon")
    onceki = dosya.read_bytes()

    def patla(*a, **k):
        raise OSError("disk dolu")

    monkeypatch.setattr(os, "replace", patla)
    with pytest.raises(OSError):
        e.izin_ver(YABANCI_MAC, "Yabanci")
    assert dosya.read_bytes() == onceki
    assert [p.name for p in dosya.parent.iterdir()] == ["erisim.json"]
    # bellekteki liste de degismedi: yazilamayan izin verilmis sayilmaz
    assert e.tani(YABANCI, BEN).duzey == erisim.MISAFIR


def test_yeni_nesne_dosyadan_okur(ortam):
    e, tablo, _, dosya = ortam
    e.izin_ver(TELEFON_MAC, "Deniz telefon")
    baska = erisim.Erisim(dosya=dosya, tablo_oku=tablo)
    assert baska.tani(TELEFON, BEN).duzey == erisim.IZINLI


def test_dosya_disaridan_degisince_calisan_sunucu_gorur(ortam):
    """Komut satiri araci (ev.arac.erisim) ayni dosyayi yazar."""
    e, tablo, saat, dosya = ortam
    assert e.tani(TELEFON, BEN).duzey == erisim.MISAFIR
    arac = erisim.Erisim(dosya=dosya, tablo_oku=tablo)
    arac.izin_ver(TELEFON_MAC, "Deniz telefon")
    assert e.tani(TELEFON, BEN).duzey == erisim.IZINLI
    arac.kaldir(TELEFON_MAC)
    assert e.tani(TELEFON, BEN).duzey == erisim.MISAFIR
    dosya.unlink()
    assert e.tani(TELEFON, BEN).duzey == erisim.MISAFIR


@pytest.mark.parametrize("icerik", [
    "{bozuk", "", "[]", "null", '{"izinli": []}', '{"izinli": "x"}',
    '{"baska": {}}', "\xff\xfe",
])
def test_bozuk_dosya_bos_liste_sayilir(tmp_path, capsys, icerik):
    dosya = tmp_path / "erisim.json"
    dosya.write_bytes(icerik.encode("latin-1"))
    tablo = Tablo({TELEFON: _sade(TELEFON_MAC)})
    e = erisim.Erisim(dosya=dosya, tablo_oku=tablo)
    assert e.tani(TELEFON, BEN).duzey == erisim.MISAFIR
    assert e.liste()["izinli"] == []
    assert "erisim.json" in capsys.readouterr().err


def test_bozuk_dosyanin_ustune_yazilirken_eskisi_saklanir(tmp_path, capsys):
    dosya = tmp_path / "erisim.json"
    dosya.write_text("{bozuk ama belki kurtarilir", encoding="utf-8")
    e = erisim.Erisim(dosya=dosya, tablo_oku=Tablo())
    e.izin_ver(TELEFON_MAC, "Deniz telefon")
    assert json.loads(dosya.read_text(encoding="utf-8"))["izinli"]
    assert (tmp_path / "erisim.json.bozuk").read_text(
        encoding="utf-8") == "{bozuk ama belki kurtarilir"


def test_dosyadaki_gecersiz_girisler_atlanir(tmp_path, capsys):
    dosya = tmp_path / "erisim.json"
    dosya.write_text(json.dumps({"izinli": {
        TELEFON_MAC: {"ad": "Deniz telefon", "eklendi": 5},
        "bozuk-mac": {"ad": "x"},
        "ff:ff:ff:ff:ff:ff": {"ad": "yayin"},
        YABANCI_MAC: {"ad": "<script>"},
        "5c:02:14:aa:bb:01": "metin",
        "5c:02:14:aa:bb:02": {"ad": "Zamansiz", "eklendi": "dun"},
    }}), encoding="utf-8")
    e = erisim.Erisim(dosya=dosya, tablo_oku=Tablo(
        {TELEFON: _sade(TELEFON_MAC), YABANCI: _sade(YABANCI_MAC)}))
    adlar = {c["ad"]: c for c in e.liste()["izinli"]}
    assert set(adlar) == {"Deniz telefon", "Zamansiz"}
    assert adlar["Zamansiz"]["eklendi"] is None
    assert e.tani(YABANCI, BEN).duzey == erisim.MISAFIR


def test_izinli_sayisi_sinirli(ortam):
    e, _, _, _ = ortam
    for i in range(erisim.IZINLI_SINIRI):
        e.izin_ver("5c:02:14:00:00:%02x" % i, "Cihaz %d" % i)
    with pytest.raises(erisim.Gecersiz):
        e.izin_ver(TELEFON_MAC, "Fazla")
    e.izin_ver("5c:02:14:00:00:00", "Yeni ad")   # var olani guncellemek olur


def test_dosyasiz_nesne_yalniz_bellekte_calisir(tmp_path):
    e = erisim.Erisim(tablo_oku=Tablo({TELEFON: _sade(TELEFON_MAC)}))
    assert e.tani(TELEFON, BEN).duzey == erisim.MISAFIR
    e.izin_ver(TELEFON_MAC, "Deniz telefon")
    assert e.tani(TELEFON, BEN).duzey == erisim.IZINLI
    assert len(e.liste()["izinli"]) == 1


def test_dosya_yollari_cihaz_kaydinin_yaninda(tmp_path):
    assert erisim.dosya_yolu(tmp_path / "cihazlar.json") == (
        tmp_path / "erisim.json")
    assert erisim.gorulen_yolu(tmp_path / "erisim.json") == (
        tmp_path / "erisim-gorulen.json")
    assert erisim.dosya_yolu().parent == erisim.KOK


# --- son gorulenler ---

@pytest.mark.parametrize("ua,beklenen", [
    (IPHONE_UA, "iPhone"),
    ("Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X)", "iPad"),
    ("Mozilla/5.0 (Linux; Android 14; Pixel 8) Chrome/120 Mobile", "Android"),
    ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Safari/605", "Mac"),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120", "Windows"),
    ("Mozilla/5.0 (X11; Linux x86_64) Firefox/120", "Linux"),
    ("curl/8.4.0", None), ("", None), (None, None), (5, None),
    ("<script>alert(1)</script>", None),
])
def test_ipucu(ua, beklenen):
    assert erisim.ipucu(ua) == beklenen


def test_gorulen_cihaz_kaydedilir(ortam):
    e, _, saat, _ = ortam
    basla = int(saat.simdi)
    e.tani(TELEFON, BEN, ua=IPHONE_UA)
    saat.ilerle(90)
    e.tani(TELEFON, BEN, ua=IPHONE_UA)
    liste = e.liste()
    assert liste["izinli"] == []
    assert liste["gorulen"] == [{"mac": TELEFON_MAC, "ipucu": "iPhone",
                                 "ilk": basla, "son": basla + 90,
                                 "son_adres": TELEFON}]


def test_ham_user_agent_hicbir_yere_yazilmaz(ortam):
    e, _, _, dosya = ortam
    e.tani(TELEFON, BEN, ua="<script>alert('x')</script> iPhone SIZINTI")
    metin = json.dumps(e.liste()) + erisim.gorulen_yolu(dosya).read_text(
        encoding="utf-8")
    assert "SIZINTI" not in metin and "script" not in metin
    assert e.liste()["gorulen"][0]["ipucu"] == "iPhone"


def test_ipucu_bos_gelen_istekle_silinmez(ortam):
    e, _, _, _ = ortam
    e.tani(TELEFON, BEN, ua=IPHONE_UA)
    e.tani(TELEFON, BEN, ua=None)
    assert e.liste()["gorulen"][0]["ipucu"] == "iPhone"


def test_mac_bilinmeyen_ve_bu_makine_kaydedilmez(ortam):
    e, _, _, _ = ortam
    e.tani("127.0.0.1", "127.0.0.1", ua=IPHONE_UA)
    e.tani(BEN, BEN, ua=IPHONE_UA)
    e.tani("192.168.1.99", BEN, ua=IPHONE_UA)       # komsu tablosunda yok
    e.tani("100.64.0.103", BEN, ua=IPHONE_UA)    # Tailscale
    assert e.liste()["gorulen"] == []


def test_izinli_cihaz_gorulenlerde_degil_listede_son_gorulmeyle(ortam):
    e, _, saat, _ = ortam
    e.tani(TELEFON, BEN, ua=IPHONE_UA)
    e.izin_ver(TELEFON_MAC, "Deniz telefon")
    saat.ilerle(30)
    e.tani(TELEFON, BEN, ua=IPHONE_UA)
    liste = e.liste()
    assert liste["gorulen"] == []
    assert liste["izinli"] == [{
        "mac": TELEFON_MAC, "ad": "Deniz telefon", "duzey": "izinli",
        "eklendi": int(saat.simdi) - 30, "son_gorulme": int(saat.simdi),
        "son_adres": TELEFON, "ipucu": "iPhone"}]
    e.kaldir(TELEFON_MAC)
    assert [g["mac"] for g in e.liste()["gorulen"]] == [TELEFON_MAC]


def test_hic_gorulmemis_izinli_cihaz(ortam):
    e, _, _, _ = ortam
    e.izin_ver(YABANCI_MAC, "Elle eklenen")
    c = e.liste()["izinli"][0]
    assert (c["son_gorulme"], c["son_adres"], c["ipucu"]) == (None, None,
                                                               None)


def test_gorulenler_sinirli_en_eski_duser(tmp_path):
    saat = Saat()
    tablo = Tablo()
    e = erisim.Erisim(dosya=tmp_path / "erisim.json", tablo_oku=tablo,
                      saat=saat, sayac=saat)
    for i in range(erisim.GORULEN_SINIRI + 10):
        adres = "192.168.1.%d" % (30 + i)
        tablo.tablo = {adres: "5c0214%06x" % i}
        saat.ilerle(erisim.KOMSU_OMRU_SN + 1)
        e.tani(adres, BEN)
    gorulen = e.liste()["gorulen"]
    assert len(gorulen) == erisim.GORULEN_SINIRI
    assert gorulen[0]["mac"] == "5c:02:14:00:00:%02x" % (
        erisim.GORULEN_SINIRI + 9)           # en yeni en ustte
    assert "5c:02:14:00:00:00" not in {g["mac"] for g in gorulen}


def test_bir_haftadan_eski_gorulen_listeden_duser(ortam):
    e, _, saat, _ = ortam
    e.tani(TELEFON, BEN)
    saat.ilerle(erisim.GORULEN_OMRU_SN - 60)
    e.tani(YABANCI, BEN)
    assert len(e.liste()["gorulen"]) == 2
    saat.ilerle(120)
    assert [g["mac"] for g in e.liste()["gorulen"]] == [YABANCI_MAC]


def test_gorulenler_ayri_dosyaya_seyrek_yazilir(ortam):
    """Misafir trafigi izin listesi dosyasina HIC dokunmaz; gorulenler
    dosyasina en sik GORULEN_YAZMA_SN'de bir yazar."""
    e, tablo, saat, dosya = ortam
    gorulen = erisim.gorulen_yolu(dosya)
    e.tani(TELEFON, BEN, ua=IPHONE_UA)
    assert not dosya.exists()
    assert stat.S_IMODE(gorulen.stat().st_mode) == 0o600
    ilk = gorulen.read_bytes()
    saat.ilerle(5)
    e.tani(YABANCI, BEN)                       # yeni cihaz ama sure dolmadi
    for _ in range(50):
        e.tani(TELEFON, BEN, ua=IPHONE_UA)
    assert gorulen.read_bytes() == ilk
    saat.ilerle(erisim.GORULEN_YAZMA_SN)
    e.tani(TELEFON, BEN, ua=IPHONE_UA)
    veri = json.loads(gorulen.read_text(encoding="utf-8"))
    assert set(veri["gorulen"]) == {TELEFON_MAC, YABANCI_MAC}
    assert not dosya.exists()
    assert sorted(p.name for p in dosya.parent.iterdir()) == [
        "erisim-gorulen.json"]


def test_degisiklik_yoksa_gorulenler_dosyasi_yeniden_yazilmaz(ortam):
    e, _, saat, dosya = ortam
    gorulen = erisim.gorulen_yolu(dosya)
    e.tani(TELEFON, BEN)
    dugum = gorulen.stat().st_ino   # her yazma yeni dosya (yeniden adlandirma)
    saat.ilerle(20)                # son gorulme az ilerledi: yazmaya degmez
    e.tani(TELEFON, BEN)
    saat.ilerle(erisim.GORULEN_YAZMA_SN)
    e.liste()
    assert gorulen.stat().st_ino == dugum
    e.tani(TELEFON, BEN)           # son gorulme epey ilerledi: yazilir
    assert gorulen.stat().st_ino != dugum


def test_gorulenler_yeniden_baslatmada_geri_gelir(ortam):
    e, tablo, saat, dosya = ortam
    e.tani(TELEFON, BEN, ua=IPHONE_UA)
    baska = erisim.Erisim(dosya=dosya, tablo_oku=tablo, saat=saat, sayac=saat)
    assert baska.liste()["gorulen"] == e.liste()["gorulen"]


def test_bozuk_gorulenler_dosyasi_yok_sayilir(ortam, capsys):
    e, tablo, saat, dosya = ortam
    gorulen = erisim.gorulen_yolu(dosya)
    gorulen.write_text(json.dumps({"gorulen": {
        TELEFON_MAC: {"ilk": 1, "son": int(saat.simdi), "son_adres": TELEFON,
                      "ipucu": "<img src=x onerror=alert(1)>"},
        "bozuk": {"ilk": 1, "son": 2},
        YABANCI_MAC: {"ilk": "dun", "son": "bugun"},
        "5c:02:14:aa:bb:01": {"ilk": 1, "son": int(saat.simdi),
                              "son_adres": "evil.example.com"},
    }}), encoding="utf-8")
    liste = erisim.Erisim(dosya=dosya, tablo_oku=tablo, saat=saat,
                          sayac=saat).liste()["gorulen"]
    assert {g["mac"]: (g["ipucu"], g["son_adres"]) for g in liste} == {
        TELEFON_MAC: (None, TELEFON), "5c:02:14:aa:bb:01": (None, None)}
    gorulen.write_text("{bozuk", encoding="utf-8")
    yeni = erisim.Erisim(dosya=dosya, tablo_oku=tablo, saat=saat, sayac=saat)
    assert yeni.liste()["gorulen"] == []
    assert yeni.tani(TELEFON, BEN).duzey == erisim.MISAFIR   # istek bozulmaz


def test_gorulenler_yazilamazsa_istek_bozulmaz(ortam, monkeypatch, capsys):
    e, _, _, _ = ortam
    e.izin_ver(TELEFON_MAC, "Deniz telefon")

    def patla(*a, **k):
        raise OSError("disk dolu")

    monkeypatch.setattr(os, "replace", patla)
    assert e.tani(TELEFON, BEN).duzey == erisim.IZINLI
    assert len(e.liste()["izinli"]) == 1


# --- kilit anahtari ---

@pytest.mark.parametrize("deger,beklenen", [
    (None, False), ("", False), ("0", False), ("hayir", False),
    ("false", False), ("sacma", False),
    ("1", True), ("evet", True), ("acik", True), ("true", True),
    (" ON ", True),
])
def test_kilit_acik(deger, beklenen):
    ortam = {} if deger is None else {"EV_ERISIM_KILIT": deger}
    assert erisim.kilit_acik(ortam) is beklenen


def test_kilit_varsayilan_kapali_ve_nesnede_tasinir():
    assert erisim.Erisim(tablo_oku=dict).kilit is False
    assert erisim.Erisim(tablo_oku=dict, kilit=True).kilit is True


# --- Tailscale adresiyle izin ---
# Tailscale'den gelen istegin MAC'i yoktur; izin listesindeki "tailscale"
# bolumundeki ADRESTEN geliyorsa izinli sayilir. Adres taklit edilemez:
# sunucunun yaniti tailnet uzerinden gercek cihaza gider, TCP kurulamaz.

TS_MAC_ADRESI = "100.64.0.22"
TS_YABANCI = "100.64.25.41"


def test_tailscale_adresi_listedeyse_izinli(ortam):
    e, tablo, _, _ = ortam
    e.tailscale_izin_ver(TS_MAC_ADRESI, "Deniz Mac (Tailscale)")
    k = e.tani(TS_MAC_ADRESI, "100.64.0.2")
    assert k.duzey == erisim.IZINLI
    assert k.ad == "Deniz Mac (Tailscale)"
    assert k.mac is None
    assert tablo.okuma == 0          # komsu tablosuna hic bakilmaz


def test_listede_olmayan_tailscale_adresi_misafir(ortam):
    e, tablo, _, _ = ortam
    e.tailscale_izin_ver(TS_MAC_ADRESI, "Deniz Mac")
    assert e.tani(TS_YABANCI, "100.64.0.2").duzey == erisim.MISAFIR
    assert tablo.okuma == 0


def test_tailscale_izni_ev_agi_adresine_gecmez(ortam):
    """Ayni metin ev agindan gelirse (adres taklidi) izin vermez: yalniz
    100.64.0.0/10'dan gelen istege bakilir; ev agindaki adres MAC ile tanilir."""
    e, _, _, _ = ortam
    e.tailscale_izin_ver(TS_MAC_ADRESI, "Deniz Mac")
    assert e.tani(YABANCI, BEN).duzey == erisim.MISAFIR


@pytest.mark.parametrize("bozuk", [
    "192.168.1.25", "100.63.255.255", "100.128.0.1", "fd7a:115c:a1e0::1",
    "bozuk", "", "100.64.0.1/10", None, 7])
def test_tailscale_disi_adres_eklenemez(ortam, bozuk):
    e, _, _, _ = ortam
    with pytest.raises(erisim.Gecersiz):
        e.tailscale_izin_ver(bozuk, "Deniz Mac")


def test_tailscale_girisi_dosyaya_yazilir_ve_mac_listesiyle_birlikte_durur(ortam):
    e, _, _, dosya = ortam
    e.izin_ver(TELEFON_MAC, "Deniz telefon")
    e.tailscale_izin_ver(TS_MAC_ADRESI, "Deniz Mac")
    e.izin_ver(YABANCI_MAC, "Misafir tablet")     # MAC eklemek TS'yi silmez
    veri = json.loads(dosya.read_text())
    assert set(veri["izinli"]) == {TELEFON_MAC, YABANCI_MAC}
    assert veri["tailscale"][TS_MAC_ADRESI]["ad"] == "Deniz Mac"
    assert stat.S_IMODE(os.stat(dosya).st_mode) == 0o600
    yeni = erisim.Erisim(dosya=dosya, tablo_oku=Tablo())
    assert yeni.tani(TS_MAC_ADRESI, "100.64.0.2").duzey == erisim.IZINLI
    assert yeni.kaldir(TELEFON_MAC)               # MAC kaldirmak da silmez
    assert TS_MAC_ADRESI in json.loads(dosya.read_text())["tailscale"]


def test_tailscale_izni_kaldirilir(ortam):
    e, _, _, _ = ortam
    e.tailscale_izin_ver(TS_MAC_ADRESI, "Deniz Mac")
    assert e.tailscale_kaldir(TS_MAC_ADRESI) is True
    assert e.tailscale_kaldir(TS_MAC_ADRESI) is False
    assert e.tani(TS_MAC_ADRESI, "100.64.0.2").duzey == erisim.MISAFIR


def test_listede_tailscale_bolumu(ortam):
    e, _, saat, _ = ortam
    e.tailscale_izin_ver(TS_MAC_ADRESI, "Deniz Mac")
    liste = e.liste()
    assert liste["tailscale"] == [{"adres": TS_MAC_ADRESI, "ad": "Deniz Mac",
                                   "eklendi": int(saat()), "duzey": "izinli"}]
    assert liste["izinli"] == []


def test_dosyadaki_gecersiz_tailscale_girisi_atlanir(tmp_path, capsys):
    dosya = tmp_path / "erisim.json"
    dosya.write_text(json.dumps({"izinli": {}, "tailscale": {
        "192.168.1.25": {"ad": "Ev adresi"},
        "100.64.1.2": {"ad": "<script>"},
        "100.64.1.3": "ad degil",
        TS_MAC_ADRESI: {"ad": "Deniz Mac"}}}))
    e = erisim.Erisim(dosya=dosya, tablo_oku=Tablo())
    assert e.tani(TS_MAC_ADRESI, "100.64.0.2").duzey == erisim.IZINLI
    for adres in ("192.168.1.25", "100.64.1.2", "100.64.1.3"):
        assert e.tani(adres, "100.64.0.2").duzey == erisim.MISAFIR
    assert "gecersiz" in capsys.readouterr().err


def test_tailscale_bolumu_bozuksa_mac_listesi_yine_calisir(ortam, capsys):
    e, _, _, dosya = ortam
    dosya.write_text(json.dumps({"izinli": {TELEFON_MAC: {"ad": "Deniz"}},
                                 "tailscale": ["liste", "degil"]}))
    assert e.tani(TELEFON, BEN).duzey == erisim.IZINLI
    assert e.tani(TS_MAC_ADRESI, "100.64.0.2").duzey == erisim.MISAFIR
