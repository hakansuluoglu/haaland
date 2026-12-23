"""`python -m ev.arac.gunes` — gun dogumu/batimi cizelgesi + zamanli
rutinlerin bir sonraki ateslemesi. Yalniz OKUR: cihaz kaydi, gizli.json,
surucu ve ag yok; durum dosyasina yazmaz. Saatler almanaklardaki gibi en
yakin dakikaya yuvarlanir (17:38:47 -> 17:39)."""
import datetime as dt
import json
import sys
from zoneinfo import ZoneInfo

from ev import rutin
from ev.tests import ornekler
from ev.arac import gunes as arac

TR = ZoneInfo("Europe/Istanbul")

RUTINLER = {
    "iyi_geceler": {"baslik": "İyi geceler", "tetik": ["iyi geceler"],
                    "eylemler": [{"cihaz": "tv", "eylem": "kapat"}]},
    "aksam_isigi": {"baslik": "Akşam ışığı", "tetik": [],
                    "zaman": {"tur": "gun_batimi", "kayma_dk": -15},
                    "eylemler": [{"cihaz": "sari", "eylem": "ac"}]},
    "gece_kisma": {"baslik": "Gece kısma", "tetik": [],
                   "zaman": {"tur": "saat", "saat": "01:30",
                             "gec_kalma_dk": 180},
                   "eylemler": [{"cihaz": "sari", "eylem": "kapat"}]},
    "bozuk": {"baslik": "Bozuk", "tetik": [],
              "zaman": {"tur": "saat", "saat": "9"}, "eylemler": []},
}


def _an(metin):
    return dt.datetime.fromisoformat(metin).replace(tzinfo=TR).timestamp()


def _kos(tmp_path, argv=(), simdi="2026-12-21 12:00", ortam=None,
         rutinler=RUTINLER, durum=None):
    dosya = tmp_path / "rutinler.json"
    dosya.write_text(json.dumps(rutinler, ensure_ascii=False),
                     encoding="utf-8")
    durum_dosyasi = tmp_path / "durum" / "zamanlayici.json"
    if durum is not None:
        durum_dosyasi.parent.mkdir()
        durum_dosyasi.write_text(json.dumps(durum), encoding="utf-8")
    satirlar = []
    kod = arac.main(list(argv), yaz=satirlar.append, ortam=ortam or {},
                    simdi=_an(simdi), rutin_dosyasi=dosya,
                    durum_dosyasi=durum_dosyasi)
    return kod, "\n".join(satirlar), durum_dosyasi


def test_bugun_ve_yedi_gun(tmp_path):
    kod, cikti, _ = _kos(tmp_path)
    assert kod == 0
    assert "41.01" in cikti and "28.98" in cikti and "Europe/Istanbul" in cikti
    satirlar = [s for s in cikti.splitlines() if s.startswith("2026-12-")]
    assert len(satirlar) == 8                   # bugun + 7 gun
    assert satirlar[0].split()[:4] == ["2026-12-21", "Pzt", "08:25", "17:39"]
    assert "bugün" in satirlar[0]
    assert satirlar[-1].split()[:2] == ["2026-12-28", "Pzt"]


def test_zamanli_rutinlerin_sonraki_ateslemesi(tmp_path):
    kod, cikti, _ = _kos(tmp_path)
    aksam = next(s for s in cikti.splitlines() if "aksam_isigi" in s)
    gece = next(s for s in cikti.splitlines() if "gece_kisma" in s)
    assert "bugün 17:24" in aksam and "gün batımından 15 dk önce" in aksam
    assert "yarın 01:30" in gece and "saat 01:30" in gece
    assert "04:30" in gece                      # en gec
    assert "iyi_geceler" not in cikti           # zamansiz rutin listelenmez
    bozuk = next(s for s in cikti.splitlines() if "bozuk" in s)
    assert "geçersiz" in bozuk


def test_durum_dosyasina_bakar_ama_yazmaz(tmp_path):
    durum = {"surum": 1, "rutinler": {"aksam_isigi": {
        "imza": json.dumps(["gun_batimi", -15, None, None]),
        "atesler": ["2026-12-21"],
        "son": {"gun": "2026-12-21", "planlanan": _an("2026-12-21 17:23"),
                "ates": _an("2026-12-21 17:24")}}}}
    kod, cikti, dosya = _kos(tmp_path, simdi="2026-12-21 18:00", durum=durum)
    aksam = next(s for s in cikti.splitlines() if "aksam_isigi" in s)
    assert "yarın 17:24" in aksam
    assert "son ateşleme 2026-12-21 17:24" in cikti
    assert json.loads(dosya.read_text(encoding="utf-8")) == durum
    assert [p.name for p in dosya.parent.iterdir()] == ["zamanlayici.json"]


def test_durum_dosyasi_yoksa_olusturmaz(tmp_path):
    kod, cikti, dosya = _kos(tmp_path)
    assert kod == 0 and not dosya.parent.exists()


def test_telafi_penceresindeki_rutin(tmp_path):
    kod, cikti, _ = _kos(tmp_path, simdi="2026-12-21 19:00")
    aksam = next(s for s in cikti.splitlines() if "aksam_isigi" in s)
    assert "bugün 17:24" in aksam and "telafi" in aksam


def test_gun_sayisi_konum_ve_dilim_ortamdan(tmp_path):
    kod, cikti, _ = _kos(tmp_path, ["--gun", "2"], ortam={
        "EV_KONUM": "52.52,13.405", "EV_SAAT_DILIMI": "Europe/Berlin"},
        simdi="2026-06-21 12:00")
    satirlar = [s for s in cikti.splitlines() if s.startswith("2026-06-")]
    assert len(satirlar) == 3
    assert satirlar[0].split()[2:4] == ["04:43", "21:33"]
    assert "Europe/Berlin" in cikti


def test_kutupta_gunes_olayi_yok_yazilir(tmp_path):
    kod, cikti, _ = _kos(tmp_path, ortam={
        "EV_KONUM": "78.22,15.65", "EV_SAAT_DILIMI": "Europe/Oslo"},
        simdi="2026-06-21 12:00")
    assert kod == 0 and "batmıyor" in cikti
    aksam = next(s for s in cikti.splitlines() if "aksam_isigi" in s)
    assert "ateşleme yok" in aksam


def test_bozuk_ortam_hata_kodu(tmp_path):
    kod, cikti, _ = _kos(tmp_path, ortam={"EV_KONUM": "istanbul"})
    assert kod == 2 and "EV_KONUM" in cikti


def test_zamanlayici_kapaliysa_soyler(tmp_path):
    kod, cikti, _ = _kos(tmp_path, ortam={"EV_ZAMANLAYICI": "0"})
    assert kod == 0 and "EV_ZAMANLAYICI" in cikti


def test_aktif_modu_soyler_dosyaya_dokunmaz(tmp_path):
    kod, cikti, durum = _kos(tmp_path)
    assert "Aktif mod" not in cikti
    mod_dosyasi = durum.with_name("mod.json")
    mod_dosyasi.parent.mkdir(exist_ok=True)
    mod_dosyasi.write_text(json.dumps({"surum": 1, "mod": {
        "ad": "film", "rutin": "film_modu",
        "basladi": _an("2026-12-21 11:00"),
        "bitis": _an("2026-12-21 17:00")}}), encoding="utf-8")
    once = mod_dosyasi.read_bytes()
    kod, cikti, _ = _kos(tmp_path)
    satir = [s for s in cikti.splitlines() if "Aktif mod" in s]
    assert kod == 0 and len(satir) == 1
    assert "film" in satir[0] and "film_modu" in satir[0]
    assert "bugün 17:00" in satir[0] and "bekler" in satir[0]
    kod, cikti, _ = _kos(tmp_path, simdi="2026-12-21 18:00")
    assert "süresi doldu" in [s for s in cikti.splitlines()
                              if "Aktif mod" in s][0]
    assert mod_dosyasi.read_bytes() == once
    mod_dosyasi.write_text("{bozuk", encoding="utf-8")
    assert "Aktif mod" not in _kos(tmp_path)[1]


def test_cihaz_kaydi_gizli_ve_surucu_yuklenmez(tmp_path, monkeypatch):
    """Arac yalniz rutinler.json + durum dosyasi + hesap ister."""
    for ad in ("ev.kayit", "ev.surucu", "ev.sunucu"):
        monkeypatch.delitem(sys.modules, ad, raising=False)
    monkeypatch.delitem(sys.modules, "ev.arac.gunes", raising=False)
    import importlib
    modul = importlib.import_module("ev.arac.gunes")
    assert modul.main is not None
    for ad in ("ev.kayit", "ev.surucu", "ev.sunucu"):
        assert ad not in sys.modules


def test_ornek_rutinlerle_calisir(tmp_path):
    satirlar = []
    kod = arac.main([], yaz=satirlar.append, ortam={},
                    simdi=_an("2026-12-21 12:00"),
                    rutin_dosyasi=ornekler.RUTINLER,
                    durum_dosyasi=tmp_path / "yok.json")
    cikti = "\n".join(satirlar)
    assert kod == 0
    assert all(ad in cikti for ad in ("aksam_isigi", "gece_kisma",
                                      "gunaydin"))
