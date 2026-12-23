import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from arac import anahtar_ekle


def test_var_olan_satir_degistirilir_digerleri_kalir():
    eski = 'export PATH="/x:$PATH"\nexport ELEVENLABS_API_KEY="eski"\nalias a=b\n'
    yeni = anahtar_ekle.zshrc_guncelle(eski, "ELEVENLABS_API_KEY", "sk_yeni")
    assert yeni == ('export PATH="/x:$PATH"\n'
                    "export ELEVENLABS_API_KEY='sk_yeni'\nalias a=b\n")


def test_satir_yoksa_sona_eklenir():
    yeni = anahtar_ekle.zshrc_guncelle("alias a=b", "ELEVENLABS_API_KEY", "sk_1")
    assert yeni == "alias a=b\nexport ELEVENLABS_API_KEY='sk_1'\n"


def test_bos_dosyaya_eklenir():
    assert anahtar_ekle.zshrc_guncelle("", "X", "1") == "export X='1'\n"


def test_ayni_ad_iki_kez_varsa_tek_satir_kalir():
    eski = "export K=1\nexport K=2\n"
    assert anahtar_ekle.zshrc_guncelle(eski, "K", "3") == "export K='3'\n"


def test_benzer_adli_degisken_dokunulmaz():
    eski = "export ELEVENLABS_API_KEY_ESKI=1\n"
    yeni = anahtar_ekle.zshrc_guncelle(eski, "ELEVENLABS_API_KEY", "2")
    assert yeni == "export ELEVENLABS_API_KEY_ESKI=1\nexport ELEVENLABS_API_KEY='2'\n"


def test_anahtar_temizle_bosluk_ve_tirnaklari_atar():
    assert anahtar_ekle.temizle('  "sk_abc"\n') == "sk_abc"
    assert anahtar_ekle.temizle("'sk_abc'") == "sk_abc"


def test_gecersiz_anahtar_reddedilir():
    for kotu in ("", "   ", "sk abc", "sk'abc", "sk$abc"):
        assert anahtar_ekle.gecerli_mi(anahtar_ekle.temizle(kotu)) is False
    assert anahtar_ekle.gecerli_mi("sk_Ab12-cd") is True


def test_kaydet_dosyayi_yazar_yedek_alir_ve_anahtari_ekrana_basmaz(tmp_path, capsys):
    zshrc = tmp_path / ".zshrc"
    zshrc.write_text("export ELEVENLABS_API_KEY=\"eski\"\n")
    kod = anahtar_ekle.calistir(
        zshrc, oku=lambda soru: "sk_gizli123",
        dogrula=lambda anahtar: {"tier": "free", "character_count": 0,
                                 "character_limit": 30000})
    assert kod == 0
    assert zshrc.read_text() == "export ELEVENLABS_API_KEY='sk_gizli123'\n"
    yedekler = list(tmp_path.glob(".zshrc.yedek-*"))
    assert len(yedekler) == 1 and "eski" in yedekler[0].read_text()
    assert "sk_gizli123" not in capsys.readouterr().out


def test_dogrulama_basarisizsa_dosyaya_dokunulmaz(tmp_path):
    zshrc = tmp_path / ".zshrc"
    zshrc.write_text("export ELEVENLABS_API_KEY=\"eski\"\n")

    def reddet(anahtar):
        raise RuntimeError("401")

    kod = anahtar_ekle.calistir(zshrc, oku=lambda s: "sk_yanlis", dogrula=reddet)
    assert kod == 1
    assert zshrc.read_text() == "export ELEVENLABS_API_KEY=\"eski\"\n"
    assert list(tmp_path.glob(".zshrc.yedek-*")) == []
