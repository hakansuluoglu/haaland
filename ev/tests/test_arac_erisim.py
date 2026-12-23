"""Komut satirindan izin listesi: python -m ev.arac.erisim liste | ekle |
kaldir. Sunucuyla AYNI dosyayi kullanir; hicbir aga cikmaz."""
import json
import stat

import pytest

from ev import ag, erisim
from ev.arac import erisim as arac

TELEFON = "192.168.1.25"
TELEFON_MAC = "a4:83:e7:11:22:33"
YABANCI = "192.168.1.77"
YABANCI_MAC = "5c:02:14:aa:bb:cc"
BEN = "192.168.1.74"
ZAMAN = 1_800_000_000.0


@pytest.fixture(autouse=True)
def agsiz(monkeypatch):
    def yasak(*a, **k):
        raise AssertionError("arac komsu tablosunu okudu")

    monkeypatch.setattr(ag, "komsu_tablosu", yasak)
    monkeypatch.setattr(ag, "_calistir", yasak)


def _kos(dosya, *argumanlar):
    satirlar = []
    kod = arac.ana(["--dosya", str(dosya)] + list(argumanlar),
                   yaz=satirlar.append)
    return kod, "\n".join(satirlar)


def _sunucu(dosya, saat=None):
    """Calisan sunucudaki nesnenin esi: sahte komsu tablosu, elle saat."""
    tablo = {TELEFON: TELEFON_MAC.replace(":", ""),
             YABANCI: YABANCI_MAC.replace(":", "")}
    saat = saat if saat is not None else [ZAMAN]
    return erisim.Erisim(dosya=dosya, tablo_oku=lambda: dict(tablo),
                         saat=lambda: saat[0], sayac=lambda: saat[0])


def test_bos_liste_hicbir_sey_yazmaz(tmp_path):
    dosya = tmp_path / "erisim.json"
    kod, cikti = _kos(dosya, "liste")
    assert kod == 0 and "İzinli cihaz yok" in cikti
    assert list(tmp_path.iterdir()) == []


def test_ekle_dosyaya_yazar(tmp_path):
    dosya = tmp_path / "erisim.json"
    kod, cikti = _kos(dosya, "ekle", "A4-83-E7-11-22-33", "Deniz", "telefon")
    assert kod == 0
    assert "Deniz telefon" in cikti and TELEFON_MAC in cikti
    veri = json.loads(dosya.read_text(encoding="utf-8"))
    assert list(veri["izinli"]) == [TELEFON_MAC]
    assert veri["izinli"][TELEFON_MAC]["ad"] == "Deniz telefon"
    assert stat.S_IMODE(dosya.stat().st_mode) == 0o600
    assert [p.name for p in tmp_path.iterdir()] == ["erisim.json"]
    kod, cikti = _kos(dosya, "liste")
    assert kod == 0 and "Deniz telefon" in cikti and TELEFON_MAC in cikti


def test_ekle_tirnakli_tek_arguman_ad(tmp_path):
    dosya = tmp_path / "erisim.json"
    assert _kos(dosya, "ekle", TELEFON_MAC, "Deniz'in telefonu")[0] == 0
    assert erisim.izinli_oku(dosya)["a483e7112233"]["ad"] == (
        "Deniz'in telefonu")


@pytest.mark.parametrize("argumanlar", [
    ("ekle", "bozuk-mac", "Telefon"),
    ("ekle", "ff:ff:ff:ff:ff:ff", "Telefon"),
    ("ekle", TELEFON_MAC, "<script>"),
    ("ekle", TELEFON_MAC, "a" * 41),
    ("kaldir", "bozuk-mac"),
])
def test_gecersiz_girdi_yazmaz(tmp_path, argumanlar):
    dosya = tmp_path / "erisim.json"
    kod, cikti = _kos(dosya, *argumanlar)
    assert kod == 2 and cikti
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("argumanlar", [
    (), ("ekle",), ("ekle", TELEFON_MAC), ("kaldir",), ("sil", TELEFON_MAC),
    ("liste", "fazla"),
])
def test_eksik_ya_da_bilinmeyen_komut(tmp_path, argumanlar, capsys):
    with pytest.raises(SystemExit) as cikis:
        _kos(tmp_path / "erisim.json", *argumanlar)
    assert cikis.value.code == 2
    assert list(tmp_path.iterdir()) == []


def test_kaldir(tmp_path):
    dosya = tmp_path / "erisim.json"
    _kos(dosya, "ekle", TELEFON_MAC, "Deniz telefon")
    _kos(dosya, "ekle", YABANCI_MAC, "Tablet")
    kod, cikti = _kos(dosya, "kaldir", "A483.E711.2233")
    assert kod == 0 and "Deniz telefon" in cikti
    assert list(erisim.izinli_oku(dosya)) == [YABANCI_MAC.replace(":", "")]
    kod, cikti = _kos(dosya, "kaldir", TELEFON_MAC)
    assert kod == 1 and "listede yok" in cikti


def test_calisan_sunucu_aracin_yazdigini_gorur(tmp_path):
    dosya = tmp_path / "erisim.json"
    sunucu = _sunucu(dosya)
    assert sunucu.tani(TELEFON, BEN).duzey == erisim.MISAFIR
    assert _kos(dosya, "ekle", TELEFON_MAC, "Deniz telefon")[0] == 0
    kim = sunucu.tani(TELEFON, BEN)
    assert (kim.duzey, kim.ad) == (erisim.IZINLI, "Deniz telefon")
    assert _kos(dosya, "kaldir", TELEFON_MAC)[0] == 0
    assert sunucu.tani(TELEFON, BEN).duzey == erisim.MISAFIR


def test_liste_son_gorulenleri_gosterir_ama_dosyasina_dokunmaz(tmp_path):
    dosya = tmp_path / "erisim.json"
    saat = [ZAMAN]
    sunucu = _sunucu(dosya, saat)
    sunucu.izin_ver(TELEFON_MAC, "Deniz telefon")
    sunucu.tani(TELEFON, BEN, ua="Mozilla/5.0 (iPhone; CPU iPhone OS 18_1)")
    saat[0] += erisim.GORULEN_YAZMA_SN + 1      # sunucu dakikada bir yazar
    sunucu.tani(YABANCI, BEN, ua="Mozilla/5.0 (Linux; Android 14)")
    gorulen = erisim.gorulen_yolu(dosya)
    onceki = (gorulen.read_bytes(), gorulen.stat().st_ino)
    kod, cikti = _kos(dosya, "liste", "--simdi", str(int(saat[0]) + 60))
    assert kod == 0
    izinli, gorulenler = cikti.split("Son görülen")
    assert "Deniz telefon" in izinli and TELEFON_MAC in izinli
    assert TELEFON in izinli and "iPhone" in izinli
    assert YABANCI_MAC in gorulenler and YABANCI in gorulenler
    assert "Android" in gorulenler and TELEFON_MAC not in gorulenler
    assert "ekle %s" % YABANCI_MAC in gorulenler     # kopyalanacak komut
    assert (gorulen.read_bytes(), gorulen.stat().st_ino) == onceki


def test_liste_bir_haftadan_eskiyi_gostermez(tmp_path):
    dosya = tmp_path / "erisim.json"
    sunucu = _sunucu(dosya)
    sunucu.tani(YABANCI, BEN)
    kod, cikti = _kos(dosya, "liste", "--simdi",
                      str(int(ZAMAN) + erisim.GORULEN_OMRU_SN + 5))
    assert kod == 0 and YABANCI_MAC not in cikti


def test_bozuk_dosyada_liste_bos_ve_uyarili(tmp_path, capsys):
    dosya = tmp_path / "erisim.json"
    dosya.write_text("{bozuk", encoding="utf-8")
    kod, cikti = _kos(dosya, "liste")
    assert kod == 0 and "İzinli cihaz yok" in cikti
    assert "erisim.json" in capsys.readouterr().err
    assert dosya.read_text(encoding="utf-8") == "{bozuk"   # liste dokunmaz


def test_yazilamazsa_cikis_kodu_2(tmp_path, monkeypatch):
    def patla(*a, **k):
        raise OSError("disk dolu")

    monkeypatch.setattr(erisim.os, "replace", patla)
    kod, cikti = _kos(tmp_path / "erisim.json", "ekle", TELEFON_MAC, "Telefon")
    assert kod == 2 and "yazılamadı" in cikti


def test_varsayilan_dosya_sunucununkiyle_ayni():
    secenekler = arac.cozumleyici().parse_args(["liste"])
    assert secenekler.dosya == str(erisim.dosya_yolu())


# --- Tailscale adresiyle izin ---

def test_tailscale_adresi_eklenir_listelenir_kaldirilir(tmp_path):
    dosya = tmp_path / "erisim.json"
    kod, cikti = _kos(dosya, "ekle", "100.64.0.22", "Deniz", "Mac", "(TS)")
    assert kod == 0, cikti
    assert "100.64.0.22" in cikti and "Tailscale" in cikti
    veri = json.loads(dosya.read_text())
    assert veri["tailscale"]["100.64.0.22"]["ad"] == "Deniz Mac (TS)"
    kod, cikti = _kos(dosya, "liste")
    assert kod == 0 and "Deniz Mac (TS)" in cikti and "100.64.0.22" in cikti
    kod, cikti = _kos(dosya, "kaldir", "100.64.0.22")
    assert kod == 0 and "Deniz Mac (TS)" in cikti
    kod, _ = _kos(dosya, "kaldir", "100.64.0.22")
    assert kod == 1


def test_ev_agi_ip_adresi_eklenemez(tmp_path):
    kod, cikti = _kos(tmp_path / "erisim.json", "ekle", "192.168.1.25", "X")
    assert kod == 2
    assert not (tmp_path / "erisim.json").exists()


def test_ekle_ev_halki_ve_bayraksiz_yeniden_ekleme_izinliye_dondurur(
        tmp_path):
    dosya = tmp_path / "erisim.json"
    kod, cikti = _kos(dosya, "ekle", TELEFON_MAC, "Ada", "--ev-halki")
    assert kod == 0 and "ev halkı" in cikti
    assert json.loads(dosya.read_text())["izinli"][TELEFON_MAC][
        "duzey"] == "ev_halki"
    kod, cikti = _kos(dosya, "liste")
    assert "ev halkı" in cikti
    kod, cikti = _kos(dosya, "ekle", "100.64.0.22", "Ada", "Mac",
                      "--ev-halki")
    assert kod == 0
    assert json.loads(dosya.read_text())["tailscale"]["100.64.0.22"][
        "duzey"] == "ev_halki"
    kod, cikti = _kos(dosya, "ekle", TELEFON_MAC, "Ada")
    assert kod == 0 and "izinli" in cikti
    assert "duzey" not in json.loads(dosya.read_text())["izinli"][TELEFON_MAC]


def test_yardim_bayraksiz_eklemenin_izinli_yaptigini_soyler(capsys):
    with pytest.raises(SystemExit):
        arac.cozumleyici().parse_args(["ekle", "--help"])
    assert "--ev-halki" in capsys.readouterr().out
