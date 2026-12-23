"""TV dokunmatik yuzeyi: toplu paket denetimi, yuvarlama + artik tasima,
parcalama, sira, kapali TV. Sahte istemci; gercek TV yok."""
import pytest

from ev import surucu
from ev.suruculer import webos
from ev.tests.test_webos_oturum import kur  # noqa: F401  (fikstur)


def _gonderilen(olaylar):
    return [o for o in olaylar if o[0] not in ("connect", "disconnect")]


def test_kesirli_hareket_yuvarlanir_artik_tasinir(kur):
    s, hal, olaylar, _ = kur()
    s.isaretci([["m", 0.4, 0], ["m", 0.4, 0.3]])
    s.isaretci([["m", 0.4, 0.3]])      # artik bir sonraki pakete de tasinir
    assert _gonderilen(olaylar) == [("move", 1, 0), ("move", 0, 1)]
    assert s._artik[0] == pytest.approx(0.2)
    assert s._artik[1] == pytest.approx(-0.4)


def test_buyuk_adim_esit_parcalara_bolunur_toplam_korunur(kur):
    s, hal, olaylar, _ = kur()
    s.isaretci([["m", 100, -30]])
    assert _gonderilen(olaylar) == [("move", 33, -10), ("move", 33, -10),
                                    ("move", 34, -10)]
    for ix, iy in [(0, 0), (40, 40), (41, 0), (-200, 7), (3999, -3999)]:
        parcalar = list(webos.parcala(ix, iy))
        assert sum(p[0] for p in parcalar) == ix
        assert sum(p[1] for p in parcalar) == iy
        assert all(abs(p[0]) <= 40 and abs(p[1]) <= 40 for p in parcalar)


def test_paket_sirasi_korunur(kur):
    s, hal, olaylar, _ = kur()
    s.isaretci([["m", 3, 4], ["c"], ["s", 0, -12], ["b", "BACK"],
                ["t", "the office"], ["d", 2], ["e"]])
    assert _gonderilen(olaylar) == [
        ("move", 3, 4), ("click",), ("scroll", 0, -12), ("button", "BACK"),
        ("request", webos.IME_YAZ, {"text": "the office", "replace": 0}),
        ("request", webos.IME_SIL, {"count": 2}),
        ("request", webos.IME_ENTER, None)]


def test_bos_paket_baglantiyi_isitir(kur):
    s, hal, olaylar, _ = kur()
    s.isaretci([])
    assert olaylar == [("connect", "192.0.2.26")]
    assert s._oturum.bagli_mi()


@pytest.mark.parametrize("paket", [
    "m",
    {"o": []},
    [["m", 1]],
    [["m", 1, 2, 3]],
    [["m", float("nan"), 0]],
    [["m", float("inf"), 0]],
    [["m", True, 0]],
    [["m", "5", 0]],
    [["m", 4001, 0]],
    [["c", 1]],
    [["x"]],
    [[]],
    [[1, 2]],
    [["b", "POWER"]],                    # listede olmayan tus
    [["b", "UP\ntype:click"]],           # soket mesajina enjeksiyon
    [["b", "up"]],
    [["t", ""]],
    [["t", "a\nb"]],                     # Enter ayri adimdir
    [["t", "x" * 201]],
    [["t", 5]],
    [["d", 0]],
    [["d", True]],
    [["d", 2.5]],
    [["e", 1]],
    [["c"]] * 65,
])
def test_gecersiz_paket_tvye_hic_gitmez(kur, paket):
    s, hal, olaylar, _ = kur()
    with pytest.raises(ValueError):
        s.isaretci(paket)
    assert olaylar == []
    assert s._oturum is None or s._oturum._dongu is None


def test_kapali_tv_birkac_saniye_hatirlanir(kur):
    s, hal, olaylar, saat = kur(ulasilir=False)
    with pytest.raises(webos.TvKapali):
        s.isaretci([["m", 5, 0]])
    with pytest.raises(webos.TvKapali):
        s.isaretci([["m", 5, 0]])          # TV'ye gidilmeden
    assert [o[0] for o in olaylar].count("connect") == 1
    saat.an += webos.KAPALI_HATIRLA_SN + 0.1
    hal["ulasilir"] = True
    s.isaretci([["m", 5, 0]])
    assert _gonderilen(olaylar) == [("move", 5, 0)]


def test_ac_kapali_hatirlamasini_siler(kur, monkeypatch):
    s, hal, olaylar, _ = kur(ulasilir=False)
    monkeypatch.setattr(s, "_uyandir", lambda maclar: None)
    with pytest.raises(webos.TvKapali):
        s.isaretci([["c"]])
    s.ac()
    hal["ulasilir"] = True
    s.isaretci([["c"]])
    assert _gonderilen(olaylar) == [("click",)]


def test_yazi_kutusu_yoksa_anlasilir_hata(kur, monkeypatch):
    s, hal, olaylar, _ = kur()

    def kur_ime_yok(zamanasimi):
        from ev.tests.webos_sahte import SahteIstemci
        return SahteIstemci(s.cihaz["adres"], hal, olaylar, ime_var=False)
    monkeypatch.setattr(s, "_istemci_kur", kur_ime_yok)
    with pytest.raises(RuntimeError, match="yazı kutusu"):
        s.isaretci([["t", "a"]])


def test_isaretci_eylem_degildir():
    """Rutin, ses ve genel yaprak gormez; POST /eylem cagiramaz."""
    s = webos.WebosSurucu({"adres": "192.0.2.26", "mac": []},
                          {"webos_anahtar": "A"})
    adlar = {e["ad"] for e in surucu.eylem_listesi(s)}
    assert not {"isaretci", "logo", "menu"} & adlar
    assert {"ses_arti", "ses_eksi", "ekran", "geri_sar", "ileri_sar"} <= adlar
    for ad in ("isaretci", "logo", "menu"):
        with pytest.raises(KeyError):
            s.eylem(ad, "[]")
