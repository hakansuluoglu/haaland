from ev import saglik, surucu


class SahteSurucu:
    def __init__(self):
        self.patlar = False

    def saglik(self):
        if self.patlar:
            raise OSError("ulasilamiyor")


CIHAZLAR = {"klima": {"ad": "Klima"}}


def _kur(esik=3):
    s = SahteSurucu()
    mesajlar = []
    takip = saglik.SaglikTakibi({"klima": s}, CIHAZLAR, esik=esik,
                                bildir=mesajlar.append)
    return s, takip, mesajlar


def test_tek_hata_alarm_uretmez():
    s, takip, mesajlar = _kur()
    s.patlar = True
    takip.kontrol_turu()
    assert mesajlar == []
    assert takip.durum()["klima"]["kopuk"] is False


def test_esik_asilinca_bir_kez_bildirir():
    s, takip, mesajlar = _kur(esik=3)
    s.patlar = True
    for _ in range(5):
        takip.kontrol_turu()
    assert len(mesajlar) == 1
    assert "Klima" in mesajlar[0] and mesajlar[0].startswith("⚠️")
    d = takip.durum()["klima"]
    assert d["kopuk"] is True and "ulasilamiyor" in d["hata"]


def test_duzelince_bir_kez_bildirir():
    s, takip, mesajlar = _kur(esik=2)
    s.patlar = True
    takip.kontrol_turu()
    takip.kontrol_turu()   # kopuk
    s.patlar = False
    takip.kontrol_turu()   # duzeldi
    takip.kontrol_turu()
    assert len(mesajlar) == 2
    assert mesajlar[1].startswith("✅")
    assert takip.durum()["klima"]["kopuk"] is False


def test_ara_basari_sayaci_sifirlar():
    s, takip, mesajlar = _kur(esik=3)
    s.patlar = True
    takip.kontrol_turu()
    takip.kontrol_turu()
    s.patlar = False
    takip.kontrol_turu()   # sayac sifirlandi
    s.patlar = True
    takip.kontrol_turu()
    takip.kontrol_turu()
    assert mesajlar == []  # hic 3'e ulasmadi


def test_ntfy_gonder_ag_hatasini_yutar(monkeypatch):
    def patlat(*a, **k):
        raise OSError("internet yok")
    monkeypatch.setattr(saglik.urllib.request, "urlopen", patlat)
    saglik.ntfy_gonder("konu", "mesaj")  # exception yukselmemeli


# --- sessiz surucu (TV, soundbar): cevap yok ama ariza degil ---

class SessizSurucu:
    """webos / cast gibi: ulasamayinca hata vermez, surucu.KAPALI doner."""

    def __init__(self):
        self.cevap = False

    def saglik(self):
        return None if self.cevap else surucu.KAPALI


def test_onaricisiz_sessiz_surucu_tamam_degil_kapali_der():
    """EV_ONARIM=0: cevap vermeyen TV "tamam" / ulasiliyor gorunmez;
    "kapali" olur (kapali TV ile yanlis adres ayirt edilemez). Vurus
    sayilmaz, bildirim gitmez: TV'yi kapatmak alarm caldirmaz."""
    s = SessizSurucu()
    mesajlar = []
    takip = saglik.SaglikTakibi({"tv": s}, {"tv": {"ad": "TV"}}, esik=2,
                                bildir=mesajlar.append)
    for _ in range(4):
        sonuc = takip.kontrol_turu()
    assert sonuc["tv"]["durum"] == "kapali"
    d = takip.durum()["tv"]
    assert d["durum"] == "kapali" and d["ulasiliyor"] is False
    assert d["kopuk"] is False and d["ardisik_hata"] == 0
    assert d["son_basari"] is None and d["kopuk_baslangic"] is not None
    assert mesajlar == []
    s.cevap = True                       # TV acildi
    takip.kontrol_turu()
    d = takip.durum()["tv"]
    assert d["durum"] == "tamam" and d["ulasiliyor"] is True
    assert d["kopuk_baslangic"] is None and mesajlar == []
