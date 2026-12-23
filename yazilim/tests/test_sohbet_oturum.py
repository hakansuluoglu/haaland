import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sohbet import oturum


class SahteSaat:
    def __init__(self):
        self.an = 0.0

    def __call__(self):
        return self.an


def test_mesajlar_anthropic_bicimine_cevrilir():
    o = oturum.Oturum(saat=SahteSaat())
    o.kullanici_dedi("selam")
    o.asistan_dedi("merhaba!")
    assert o.mesajlar() == [
        {"role": "user", "content": "selam"},
        {"role": "assistant", "content": "merhaba!"},
    ]


def test_gecmis_son_20_turla_sinirli():
    o = oturum.Oturum(saat=SahteSaat())
    for i in range(30):
        o.kullanici_dedi("soru %d" % i)
        o.asistan_dedi("cevap %d" % i)
    assert len(o.gecmis) == oturum.MAKS_TUR * 2
    assert o.mesajlar()[0]["content"] == "soru 10"


def test_zamanasimi_son_etkinlikten_olculur():
    saat = SahteSaat()
    o = oturum.Oturum(saat=saat, zamanasimi_sn=60)
    o.kullanici_dedi("selam")
    saat.an = 59
    assert not o.zamanasimi_mi()
    saat.an = 61
    assert o.zamanasimi_mi()
    o.kullanici_dedi("daha buradayım")   # etkinlik zamanasimini tazeler
    saat.an = 100
    assert not o.zamanasimi_mi()


def test_sonuc_kuyrugu_fifo():
    o = oturum.Oturum(saat=SahteSaat())
    assert o.sonuc_al() is None
    o.sonuc_ekle("iş 1 bitti")
    o.sonuc_ekle("iş 2 bitti")
    assert o.sonuc_al() == "iş 1 bitti"
    assert o.sonuc_al() == "iş 2 bitti"
    assert o.sonuc_al() is None


def test_zamanasimi_varsayilani_kisa_ve_ortamdan_ayarlanir():
    assert oturum._zamanasimi_ayari({}) == 10.0
    assert oturum._zamanasimi_ayari({"SOHBET_ZAMANASIMI_SN": "25"}) == 25.0
    assert oturum._zamanasimi_ayari({"SOHBET_ZAMANASIMI_SN": "abc"}) == 10.0
    assert oturum._zamanasimi_ayari({"SOHBET_ZAMANASIMI_SN": "0"}) == 10.0


# --- Arac mesajlari (tool_use / tool_result) gecmiste tutulur ----------------

ARA = [{"role": "assistant", "content": [{"type": "tool_use", "id": "t1",
                                          "name": "ev_kontrol", "input": {}}]},
       {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1",
                                     "content": "tamam"}]}]


def test_ara_mesajlar_kullanici_ile_asistan_metni_arasina_girer():
    o = oturum.Oturum()
    o.kullanici_dedi("plex aç")
    o.ara_ekle(ARA)
    o.asistan_dedi("Plex açıldı.")
    assert o.mesajlar() == [
        {"role": "user", "content": "plex aç"}, ARA[0], ARA[1],
        {"role": "assistant", "content": "Plex açıldı."}]


def test_kirpma_arac_ciftini_ortadan_bolmez():
    o = oturum.Oturum(maks_tur=2)   # son 4 kayit tutulur
    o.kullanici_dedi("bir")
    o.ara_ekle(ARA)
    o.asistan_dedi("tamam")
    o.kullanici_dedi("iki")
    mesajlar = o.mesajlar()
    # Kirpma tool_use'u atip tool_result'i birakamaz: gecmis duz bir
    # kullanici cumlesiyle baslamali.
    assert mesajlar[0] == {"role": "user", "content": "iki"}


def test_kirpma_sonrasi_gecmis_arac_mesajiyla_baslamaz():
    o = oturum.Oturum(maks_tur=2)
    for i in range(5):
        o.kullanici_dedi("soru %d" % i)
        o.ara_ekle(ARA)
        o.asistan_dedi("cevap %d" % i)
        assert isinstance(o.mesajlar()[0]["content"], str)
