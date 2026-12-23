"""Harita cizimi (dreame_harita.cizim / canli / teshis) — yalniz SENTETIK
kareler (tests/dreame_sahte.sentetik_cerceve); gercek harita yok, ag yok."""
import json

import pytest

from ev.suruculer import dreame_harita as h
from ev.tests import dreame_sahte as s


def _ciz(acik, **k):
    c = h.cerceve(acik)
    ciz, ic = h.cizim(c, **k)
    return c, ciz, ic


@pytest.mark.parametrize("bicim", ["v1", "v3", "kare"])
def test_her_bicimde_alti_oda_adlariyla(bicim):
    c, ciz, ic = _ciz(s.sentetik_cerceve(bicim))
    assert ciz["bicim"] == bicim
    adlar = {o["no"]: o["ad"] for o in ciz["odalar"]}
    assert adlar == {1: "Salon", 2: "Mutfak", 3: "Koridor", 4: "Banyo",
                     5: "İkinci yatak odası", 6: "Yatak odası"}
    toplam = sum(o["m2"] for o in ciz["odalar"])
    assert 45 < toplam < 52
    assert ciz["hucre"] == 50
    for o in ciz["odalar"]:
        assert o["d"].startswith("M") and o["d"].endswith("z")
        # etiket odanin icinde
        assert h.oda_bul(ic, *o["yer"]) == o["no"]
    assert ciz["kenar"] and ciz["ayrim"]
    assert ciz["istasyon"] == pytest.approx([86.0, 4.0], abs=0.6)


def test_y_ekseni_bir_kez_cevrilir():
    """Asimetrik ev: resimde ust-sol Salon, alt-sol Yatak odasi. Robot
    dunyada nereye konduysa cizimde o odada cikmali."""
    for (x, y), oda in (((20, 20), 1), ((10, 140), 6), ((160, 20), 2),
                        ((150, 140), 5)):
        c = h.cerceve(s.sentetik_cerceve(robot=(x, y, 0)))
        ciz, ic = h.cizim(c)
        canli = h.canli(c, ic)
        assert canli["oda"] == oda, (x, y)
        assert canli["robot"][:2] == pytest.approx([x, y], abs=1.0)


def test_aci_resim_yonunde():
    # dunyada +y (kuzey) = resimde yukari = -90 derece
    c = h.cerceve(s.sentetik_cerceve(robot=(20, 20, 90)))
    _, ic = h.cizim(c)
    assert h.canli(c, ic)["robot"][2] == pytest.approx(-90, abs=0.5)


def test_donus_90_boyutlari_cevirir_robot_ayni_odada():
    c0, ciz0, _ = _ciz(s.sentetik_cerceve())
    for donus in (90, 180, 270):
        c = h.cerceve(s.sentetik_cerceve(robot=(10, 140, 0), donus=donus))
        ciz, ic = h.cizim(c)
        if donus == 180:
            assert (ciz["en"], ciz["boy"]) == (ciz0["en"], ciz0["boy"])
        else:
            assert (ciz["en"], ciz["boy"]) == (ciz0["boy"], ciz0["en"])
        assert h.canli(c, ic)["oda"] == 6
        for o in ciz["odalar"]:
            assert h.oda_bul(ic, *o["yer"]) == o["no"]


def test_bicim_tahmini_tutmazsa_seg_inf_ile_ortusen_secilir():
    # v3 pikselleri ama JSON'da v3 isareti yok: T'nin tahmini v1 olurdu
    acik = s.sentetik_cerceve("v3")
    bilgi_bas = acik.index(b"{")
    bilgi = json.loads(acik[bilgi_bas:])
    del bilgi["saveMapId"]
    acik = acik[:bilgi_bas] + json.dumps(bilgi).encode()
    c = h.cerceve(acik)
    assert h.bicim_tahmini(c) == "v1"
    ciz, _ = h.cizim(c)
    assert ciz["bicim"] == "v3"
    assert len(ciz["odalar"]) == 6


def test_canli_iz_gorev_alan():
    c = h.cerceve(s.sentetik_cerceve(ilerleme=0.6, odalar=(1, 3)))
    _, ic = h.cizim(c)
    canli = h.canli(c, ic)
    assert canli["iz"].startswith("M86.0 4.0L")
    assert canli["gorevde"] == [1, 3]
    assert canli["temiz_m2"] == 20
    assert canli["oda"] in (1, 3)


def test_canli_pikselleri_okumaz():
    """Canli kare pikselleri bozuk / bos olsa da konum gelir."""
    acik = bytearray(s.sentetik_cerceve(ilerleme=0.3))
    en, boy = s.SENTETIK_EN, s.SENTETIK_BOY
    acik[27:27 + en * boy] = bytes(en * boy)
    c = h.cerceve(bytes(acik))
    _, ic = h.cizim(h.cerceve(s.sentetik_cerceve()))
    assert h.canli(c, ic)["robot"] is not None


def test_yok_isaretli_konum_none():
    c = h.cerceve(s.sentetik_cerceve(ek={"nr": 1, "nc": 1}))
    assert c["robot"] is None and c["istasyon"] is None
    ciz, ic = h.cizim(c)
    assert ciz["istasyon"] is None
    assert h.canli(c, ic)["robot"] is None


def test_odasiz_harita_hata():
    acik = s.sentetik_cerceve()
    en, boy = s.SENTETIK_EN, s.SENTETIK_BOY
    bos = acik[:27] + bytes(en * boy) + acik[27 + en * boy:]
    with pytest.raises(h.HaritaHatasi, match="oda bulunamadı"):
        h.cizim(h.cerceve(bos))


def test_boyut_siniri():
    acik = bytearray(s.sentetik_cerceve())
    acik[19:21] = (5000).to_bytes(2, "little")
    with pytest.raises(h.HaritaHatasi, match="boyutu"):
        h.cerceve(bytes(acik))
    acik = bytearray(s.sentetik_cerceve())
    acik[21:23] = (3000).to_bytes(2, "little")
    with pytest.raises(h.HaritaHatasi):
        h.cerceve(bytes(acik))


def test_sifreli_yuk_acilir():
    acik = s.sentetik_cerceve()
    yuk = s.yuk_paketle(acik, s.HARITA_ANAHTARI)
    assert h.yuk_ac(yuk, s.HARITA_IV) == acik
    assert h.yuk_ac(s.yuk_paketle(acik)) == acik
    with pytest.raises(h.HaritaHatasi):
        h.yuk_ac(yuk, "YANLIS-IV-16-KRK")


def test_cizim_ham_veri_tasimaz():
    """Panele giden cizimde ham ad (base64), iz metni, JSON degerleri yok."""
    acik = s.sentetik_cerceve(ilerleme=0.5)
    ciz, ic = h.cizim(h.cerceve(acik))
    metin = json.dumps(ciz, ensure_ascii=False)
    bilgi = json.loads(acik[acik.index(b"{"):])
    for kayit in bilgi["seg_inf"].values():
        if "name" in kayit:
            assert kayit["name"] not in metin
    assert bilgi["tr"][:20] not in metin
    assert set(ciz) == {"en", "boy", "hucre", "odalar", "zemin", "duvar",
                        "kenar", "ayrim", "istasyon", "bicim"}


def test_teshis_yalniz_sayim_ve_anahtar_adlari():
    acik = s.sentetik_cerceve(ilerleme=0.5)
    t = h.teshis(acik, "kayitli")
    assert t["baslik"]["en"] == s.SENTETIK_EN
    assert t["baslik"]["tur"] == 73
    assert "seg_inf" in t["json_anahtarlari"] and "tr" in t["json_anahtarlari"]
    assert t["seg_inf_odalari"] == [1, 2, 3, 4, 5, 6]
    assert sum(t["histogram"].values()) == s.SENTETIK_EN * s.SENTETIK_BOY
    assert t["bicimler"]["v1"]["oda"] == [1, 2, 3, 4, 5, 6]
    metin = json.dumps(t, ensure_ascii=False)
    bilgi = json.loads(acik[acik.index(b"{"):])
    assert bilgi["tr"][:20] not in metin
    for kayit in bilgi["seg_inf"].values():
        if "name" in kayit:
            assert kayit["name"] not in metin
    # bozuk kare: yine baslik doner
    t = h.teshis(acik[:30], "canli")
    assert "cerceve_hatasi" in t
    assert h.teshis(None, "indirme", "ulaşılamadı") == {
        "asama": "indirme", "hata": "ulaşılamadı"}


def test_eski_oda_listesi_degismedi():
    """yuk_bilgisi / odalar eskisi gibi: yalniz seg_inf."""
    yuk = s.yuk_paketle(s.sentetik_cerceve())
    adlar = [o["ad"] for o in h.odalar(h.yuk_bilgisi(yuk))]
    assert adlar == ["Salon", "Mutfak", "Koridor", "Banyo",
                     "İkinci yatak odası", "Yatak odası"]
