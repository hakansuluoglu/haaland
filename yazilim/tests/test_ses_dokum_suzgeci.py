import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import dokum_suzgeci
from sohbet import sesler


@pytest.mark.parametrize("metin", ["Nothing.", "nothing", " Nothing! "])
def test_stt_uydurmalari_atilir(metin):
    assert dokum_suzgeci.neden(metin) == "uydurma"


@pytest.mark.parametrize("metin", [
    "Hmm.", "Iıı", "Eee...", "Mmm", "Öhö öhö", "hmm ııı",
])
def test_dolgu_sesleri_atilir(metin):
    assert dokum_suzgeci.neden(metin) == "dolgu"


@pytest.mark.parametrize("metin", [".", "...", "?!", " - ", "…"])
def test_yalniz_noktalama_atilir(metin):
    assert dokum_suzgeci.neden(metin) == "noktalama"


@pytest.mark.parametrize("metin", [
    "Okey Alan. Okey Alan.", "Okay Nabu.", "okay nabu okay nabu",
    "Okey Nabu, okey Nabu!", "OK Nabu",
])
def test_uyandirma_sozcugu_tekrari_atilir(metin):
    assert dokum_suzgeci.neden(metin) == "uyandirma"


@pytest.mark.parametrize("metin", [
    # kisa ama GERCEK sozler: canli kayitta tek/iki kelimelik komutlar var
    "Kapat.", "Dur", "Evet", "Hayır", "Yok", "Tamam", "Okay", "Ok ok",
    # cevap / unlem olabilen kisa sesler bilerek suzulmez
    "Hı hı", "Hı?", "E?", "Ah", "Şey", "Bye", "You", "Thanks for watching",
    "Hava temizleyici.", "Müzik modu.", "Nasılsın?", "Teşekkürler",
    "Thank you", "Do you speak English?", "Televizyonu kapat.",
    "sesini kıs", "perdeyi kapat", "Alan Turing kimdir", "okay ışığı kapat",
    "nothing else matters çal", "şey ışığı kapat", "bye bye de",
    "Saat kaç?", "5", "yüzde 40", "okay kapat okay kapat", "alan",
])
def test_gercek_sozler_atilmaz(metin):
    assert dokum_suzgeci.neden(metin) is None


@pytest.mark.parametrize("metin", ["", "   ", None])
def test_bos_metin_suzgecin_isi_degil(metin):
    # Bos dokumu dinleyici zaten ele aliyor; suzgec karismaz.
    assert dokum_suzgeci.neden(metin) is None


def test_kendi_komut_ve_hazir_cumlelerimizi_atmaz():
    for cumle in sesler.CUMLELER.values():
        assert dokum_suzgeci.neden(cumle) is None, cumle
