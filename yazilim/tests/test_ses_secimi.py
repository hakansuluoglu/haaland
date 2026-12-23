import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import komut, ses_secimi, tts

def _secim(tmp_path, ortam=None, **kw):
    return ses_secimi.SesSecimi(
        durum_dosyasi=tmp_path / "ses_secimi.json", ortam=ortam or {}, **kw)


# --- veri dosyasi -----------------------------------------------------------

def test_liste_turkce_sekiz_ses_once_gelir_sonra_cok_dilliler():
    sesler = ses_secimi.sesleri_yukle()
    diller = [s.dil for s in sesler]
    assert diller[:8] == ["tr"] * 8
    assert "tr" not in diller[8:]
    assert 2 <= len(diller[8:]) <= 6


def test_varsayilan_ses_listede_ve_tts_sabitiyle_ayni():
    sesler = ses_secimi.sesleri_yukle()
    varsayilanlar = [s for s in sesler if s.varsayilan]
    assert len(varsayilanlar) == 1
    assert varsayilanlar[0].kimlik == tts.VARSAYILAN_SES_ID
    assert sesler[0].varsayilan  # "ilk sesine don" = listenin basi


def test_kimlikler_takma_adlar_ve_soylenisler_tekil():
    sesler = ses_secimi.sesleri_yukle()
    kimlikler = [s.kimlik for s in sesler]
    assert len(set(kimlikler)) == len(kimlikler)
    adlar = [s.takma_ad for s in sesler]
    assert len(set(adlar)) == len(adlar)
    hepsi = [y for s in sesler for y in s.soylenis]
    assert len(set(hepsi)) == len(hepsi)
    for s in sesler:
        assert s.cinsiyet in ("kadin", "erkek")
        # takma adin kendisi de soylenislerde (indirilmis haliyle) olmali
        assert s.takma_ad.translate(komut._TR_INDIR).lower() in s.soylenis
        for y in s.soylenis:
            assert y == y.translate(komut._TR_INDIR).lower()
            assert y.isalpha()  # tek kelime: kelime kelime aranir


def test_her_cinsiyetten_ses_var():
    cinsiyetler = {s.cinsiyet for s in ses_secimi.sesleri_yukle()}
    assert cinsiyetler == {"kadin", "erkek"}


# --- baslangic onceligi: ortam > durum dosyasi > varsayilan -----------------

def test_durum_yokken_varsayilan_ses(tmp_path):
    s = _secim(tmp_path)
    assert s.kimlik() == tts.VARSAYILAN_SES_ID
    assert s.aktif().takma_ad == "Ahmet"


def test_secim_kalicidir_yeni_nesne_ayni_sesi_okur(tmp_path):
    s = _secim(tmp_path)
    fusun = s.bul("füsun")
    s.sec(fusun)
    assert s.kimlik() == fusun.kimlik
    assert _secim(tmp_path).kimlik() == fusun.kimlik


def test_ortam_degiskeni_durum_dosyasini_ezer(tmp_path):
    s = _secim(tmp_path)
    s.sec(s.bul("adil"))
    yeni = _secim(tmp_path, ortam={"SES_TTS_SES": "ORTAMDANGELEN"})
    assert yeni.kimlik() == "ORTAMDANGELEN"
    assert yeni.aktif() is None  # listede olmayan kimlik: ad bilinmez


def test_durumdaki_bilinmeyen_kimlik_varsayilana_duser(tmp_path):
    (tmp_path / "ses_secimi.json").write_text(json.dumps({"ses": "SILINMIS"}))
    assert _secim(tmp_path).kimlik() == tts.VARSAYILAN_SES_ID


def test_bozuk_durum_dosyasi_varsayilana_duser(tmp_path):
    (tmp_path / "ses_secimi.json").write_text("{bozuk")
    assert _secim(tmp_path).kimlik() == tts.VARSAYILAN_SES_ID


def test_durum_dosyasi_verilmezse_diske_yazilmaz(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    s = ses_secimi.SesSecimi(ortam={})
    s.sec(s.bul("adil"))
    assert s.aktif().takma_ad == "Adil"
    assert list(tmp_path.iterdir()) == []


# --- atomik yazma -----------------------------------------------------------

def test_yazma_atomik_gecici_dosya_kalmaz_ve_klasor_olusur(tmp_path):
    hedef = tmp_path / "yok" / "haaland" / "ses_secimi.json"
    s = ses_secimi.SesSecimi(durum_dosyasi=hedef, ortam={})
    s.sec(s.bul("ümit"))
    assert json.loads(hedef.read_text())["ses"] == s.bul("ümit").kimlik
    assert [p.name for p in hedef.parent.iterdir()] == ["ses_secimi.json"]


def test_yazilamazsa_secim_bellekte_kalir_cokmez(tmp_path, capsys):
    engel = tmp_path / "dosya"
    engel.write_text("klasor degil")
    s = ses_secimi.SesSecimi(durum_dosyasi=engel / "ses_secimi.json", ortam={})
    s.sec(s.bul("adil"))
    assert s.aktif().takma_ad == "Adil"
    assert "kaydedilemedi" in capsys.readouterr().out


# --- gezinme ----------------------------------------------------------------

def test_siradaki_liste_sirasiyla_doner_ve_basa_sarar(tmp_path):
    s = _secim(tmp_path)
    sesler = s.sesler()
    gorulen = []
    for _ in range(len(sesler)):
        gorulen.append(s.siradaki().kimlik)
        s.sec(s.siradaki())
    assert gorulen == [x.kimlik for x in sesler[1:]] + [sesler[0].kimlik]


def test_siradaki_cinsiyete_gore_suzer_ve_su_ankini_atlar(tmp_path):
    s = _secim(tmp_path)
    ilk_kadin = s.siradaki("kadin")
    assert ilk_kadin.takma_ad == "Füsun"  # Turkce olan once
    s.sec(ilk_kadin)
    ikinci = s.siradaki("kadin")
    assert ikinci.cinsiyet == "kadin" and ikinci.kimlik != ilk_kadin.kimlik
    assert s.siradaki("erkek").cinsiyet == "erkek"


def test_varsayilan_ve_onceki(tmp_path):
    s = _secim(tmp_path)
    assert s.onceki() is None
    s.sec(s.bul("füsun"))
    s.sec(s.bul("adil"))
    assert s.onceki().takma_ad == "Füsun"
    assert s.varsayilan().takma_ad == "Ahmet"
    # onceki de kalici
    assert _secim(tmp_path).onceki().takma_ad == "Füsun"


def test_geri_al_son_secimi_ve_dosyayi_eski_haline_dondurur(tmp_path):
    s = _secim(tmp_path)
    s.sec(s.bul("füsun"))
    geri = s.sec(s.bul("adil"))
    geri()
    assert s.aktif().takma_ad == "Füsun"
    assert _secim(tmp_path).aktif().takma_ad == "Füsun"


def test_bul_soylenisle_ve_buyuk_harfle(tmp_path):
    s = _secim(tmp_path)
    assert s.bul("FÜSUN").takma_ad == "Füsun"
    assert s.bul("george").takma_ad == "Corc"
    assert s.bul("yok") is None


# --- durum klasoru (arac/servis.durum_dizini ile ayni oncelik) --------------

def test_durum_dizini_onceligi(tmp_path):
    ev = tmp_path / "ev"
    assert ses_secimi.durum_dizini(
        {"HAALAND_DURUM_DIZINI": "/ozel", "XDG_STATE_HOME": "/xdg"},
        ev) == Path("/ozel")
    assert ses_secimi.durum_dizini(
        {"XDG_STATE_HOME": "/xdg"}, ev) == Path("/xdg/haaland")
    assert ses_secimi.durum_dizini({}, ev) == ev / ".local/state/haaland"


def test_durum_dizini_servis_baslaticisiyla_ayni(tmp_path):
    from arac import servis
    for ortam in ({}, {"XDG_STATE_HOME": "/x"}, {"HAALAND_DURUM_DIZINI": "/o"}):
        assert (ses_secimi.durum_dizini(ortam, tmp_path)
                == servis.durum_dizini(ortam, tmp_path))


def test_modul_gercek_durum_klasorune_kendiliginden_dokunmaz():
    # Ice aktarmak / listeyi yuklemek disk yazmaz; yol yalniz hesaplanir.
    yol = ses_secimi.durum_dosyasi({"HAALAND_DURUM_DIZINI": "/hic/yok"})
    assert yol == Path("/hic/yok/ses_secimi.json")
    assert not os.path.exists("/hic/yok")
