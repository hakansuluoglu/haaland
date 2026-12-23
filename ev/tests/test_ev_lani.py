"""Ev agi ayari (EV_LANI): "yalniz ev agindan" eylemlerin (kahve baslatmak)
kabul edildigi aglar. Ortamdan okuma, makineden turetme (ag.yerel_adres'in
/24'u), sunucunun baslangic ayari ve satiri. Gercek aga cikilmaz: makinenin
adresi disaridan verilir.
"""
import ipaddress

import pytest

from ev import erisim, sunucu

AG = ipaddress.ip_network


# --- ev_lani_oku: EV_LANI ---

@pytest.mark.parametrize("deger", [None, "", "   ", "\t"])
def test_yoksa_otomatik(deger):
    ortam = {} if deger is None else {"EV_LANI": deger}
    assert erisim.ev_lani_oku(ortam) is None


@pytest.mark.parametrize("deger, beklenen", [
    ("192.168.1.0/24", (AG("192.168.1.0/24"),)),
    ("10.0.0.0/24", (AG("10.0.0.0/24"),)),
    # makine adresiyle yazilan ag da olur (strict degil)
    ("192.168.50.40/24", (AG("192.168.50.0/24"),)),
    (" 192.168.1.0/24 , 192.168.50.0/24 ",
     (AG("192.168.1.0/24"), AG("192.168.50.0/24"))),
    # tekrar ve sondaki virgul zararsiz
    ("10.1.0.0/16,10.1.0.0/16,", (AG("10.1.0.0/16"),)),
    ("172.16.5.0/24", (AG("172.16.5.0/24"),)),
    # onek yazilmazsa tek adres (/32)
    ("192.168.1.40", (AG("192.168.1.40/32"),)),
])
def test_gecerli_deger(deger, beklenen):
    assert erisim.ev_lani_oku({"EV_LANI": deger}) == beklenen


@pytest.mark.parametrize("deger", [
    "bozuk", "192.168.1.0/33", "192.168.1.0/24;10.0.0.0/8", "300.1.1.0/24",
    "fd00::/64",                  # IPv6: kapi yalniz IPv4'e bakar
    "0.0.0.0/0",                  # butun internet
    "192.168.1.0/2",              # yazim hatasi: 192.0.0.0/2 (genel adresler)
    "8.8.8.0/24",                 # genel adres
    "127.0.0.0/8",                # bu makine
    "100.64.0.0/10", "100.64.0.0/24",   # Tailscale araligi
    ",", " , ",                   # bos liste
    "192.168.1.0/24,bozuk",       # bir parca bozuksa hepsi reddedilir
])
def test_gecersiz_deger_hata(deger):
    with pytest.raises(ValueError) as hata:
        erisim.ev_lani_oku({"EV_LANI": deger})
    assert "EV_LANI" in str(hata.value)


# --- ev_lani_turet: bu makinenin /24'u ---

@pytest.mark.parametrize("benim, beklenen", [
    ("192.168.1.50", (AG("192.168.1.0/24"),)),
    ("10.0.0.7", (AG("10.0.0.0/24"),)),
    ("172.20.3.9", (AG("172.20.3.0/24"),)),
    (None, ()),                   # aga bagli degil
    ("", ()),
    ("bozuk", ()),
    ("100.64.0.2", ()),           # Tailscale cikis dugumu: ev agi degil
    ("100.64.0.103", ()),
    ("8.8.4.4", ()),              # genel adres
    ("fe80::1", ()),
])
def test_turet(benim, beklenen):
    assert erisim.ev_lani_turet(lambda: benim) == beklenen


def test_turet_hata_verirse_bos():
    def patla():
        raise OSError("ag yok")
    assert erisim.ev_lani_turet(patla) == ()


def test_turet_varsayilan_ag_yerel_adres(monkeypatch):
    monkeypatch.setattr(erisim.ag, "yerel_adres", lambda: "192.168.7.20")
    assert erisim.ev_lani_turet() == (AG("192.168.7.0/24"),)


# --- ev_lani_mi: ag listesi ---

def test_ev_lani_mi_ag_listesi():
    aglar = (AG("192.168.1.0/24"), AG("10.0.0.0/24"))
    ben = "192.168.1.50"
    assert erisim.ev_lani_mi("10.0.0.5", ben, ag=aglar) is True
    assert erisim.ev_lani_mi("192.168.1.25", ben, ag=aglar) is True
    assert erisim.ev_lani_mi("192.168.2.5", ben, ag=aglar) is False
    # bos liste: hicbir adres evden degil
    assert erisim.ev_lani_mi("192.168.1.25", ben, ag=()) is False
    # tek ag da verilebilir (eski bicim)
    assert erisim.ev_lani_mi("10.0.0.5", ben, ag=AG("10.0.0.0/24")) is True
    # listede olsa da bu makine, vekil ve Tailscale yine hayir
    assert erisim.ev_lani_mi(ben, ben, ag=aglar) is False
    assert erisim.ev_lani_mi("10.0.0.5", ben, vekil=True, ag=aglar) is False
    assert erisim.ev_lani_mi("100.64.0.9", "100.64.0.2",
                             ag=(AG("100.64.0.0/24"),)) is False


# --- sunucu: baslangic ayari ---

def test_sunucu_ayari_ortamdan():
    assert sunucu.ev_lani_ayari({"EV_LANI": "10.0.0.0/24"}) == (
        AG("10.0.0.0/24"),)


def test_sunucu_ayari_yoksa_turetir():
    turet = lambda: (AG("10.0.0.0/24"),)       # noqa: E731
    assert sunucu.ev_lani_ayari({}, turet=turet) is turet
    assert sunucu.ev_lani_ayari({}) is erisim.ev_lani_turet


def test_sunucu_ayari_bozuksa_hata():
    with pytest.raises(ValueError):
        sunucu.ev_lani_ayari({"EV_LANI": "0.0.0.0/0"})


def test_kur_sabit_varsayilana_doner():
    """kur() makineye / ortama bakmaz (testler, onizleme): ev_lani
    verilmezse sabit erisim.EV_LANI."""
    sunucu.kur({}, {}, {}, {}, None, ev_lani=(AG("10.0.0.0/24"),))
    assert sunucu._ev_aglari() == (AG("10.0.0.0/24"),)
    sunucu.kur({}, {}, {}, {}, None)
    assert sunucu._ev_aglari() == (erisim.EV_LANI,)


def test_ev_aglari_islevi_her_istekte_cagirir():
    adresler = iter([(AG("10.0.0.0/24"),), (AG("10.0.1.0/24"),)])
    sunucu.kur({}, {}, {}, {}, None, ev_lani=lambda: next(adresler))
    try:
        assert sunucu._ev_aglari() == (AG("10.0.0.0/24"),)
        assert sunucu._ev_aglari() == (AG("10.0.1.0/24"),)
    finally:
        sunucu.kur({}, {}, {}, {}, None)


def test_ev_aglari_islev_patlarsa_bos(capsys):
    def patla():
        raise RuntimeError("x")
    sunucu.kur({}, {}, {}, {}, None, ev_lani=patla)
    try:
        assert sunucu._ev_aglari() == ()
    finally:
        sunucu.kur({}, {}, {}, {}, None)


def test_baslangic_satiri():
    assert sunucu.ev_lani_satiri(
        (AG("192.168.1.0/24"), AG("10.0.0.0/24"))) == (
        "ev agi (yalniz evden eylemler): 192.168.1.0/24, 10.0.0.0/24 "
        "(EV_LANI)")
    satir = sunucu.ev_lani_satiri(lambda: (AG("192.168.7.0/24"),))
    assert "192.168.7.0/24" in satir and "EV_LANI" in satir
    assert "bulunamadi" in sunucu.ev_lani_satiri(lambda: ())
