import sys
import threading
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sohbet import beyin


def metin_olayi(metin):
    return NS(type="content_block_delta", delta=NS(type="text_delta", text=metin))


class SahteAkis:
    def __init__(self, olaylar, son_mesaj):
        self._olaylar = olaylar
        self._son = son_mesaj
        self.kapatildi = False

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __iter__(self):
        return iter(self._olaylar)

    def get_final_message(self):
        return self._son

    def close(self):
        self.kapatildi = True


class SahteIstemci:
    """Her stream() cagrisinda sirayla onceden hazirlanmis akislari verir."""

    def __init__(self, akislar):
        self._akislar = list(akislar)
        self.istekler = []
        self.messages = NS(stream=self._stream, create=self._create)

    def _stream(self, **kw):
        self.istekler.append(kw)
        return self._akislar.pop(0)

    def _create(self, **kw):
        self.istekler.append(kw)
        return NS(content=[NS(type="text", text="özet: bitkiler Fikus ve Begonya")])


def sabit_sistem():
    return "Sen Haaland'sın."


def test_konus_cumle_cumle_verir_ve_metni_dondurur():
    akis = SahteAkis(
        [metin_olayi("Merhaba! Bugün"), metin_olayi(" hava güzel.")],
        NS(stop_reason="end_turn", content=[]),
    )
    b = beyin.Beyin(istemci=SahteIstemci([akis]), sistem=sabit_sistem)
    cumleler = []
    sonuc = b.konus([{"role": "user", "content": "selam"}], cumleler.append)
    assert cumleler == ["Merhaba!", "Bugün hava güzel."]
    assert sonuc["metin"] == "Merhaba! Bugün hava güzel."
    assert sonuc["kapat"] is False
    assert sonuc["iptal"] is False


def test_konus_arac_cagirir_ve_dongu_devam_eder():
    arac_blogu = NS(type="tool_use", id="t1", name="hafizaya_not",
                    input={"metin": "anahtarlar çekmecede"})
    akis1 = SahteAkis([metin_olayi("Tamam, not alıyorum. ")],
                      NS(stop_reason="tool_use", content=[arac_blogu]))
    akis2 = SahteAkis([metin_olayi("Unutmam.")],
                      NS(stop_reason="end_turn", content=[]))
    yapilanlar = []
    istemci = SahteIstemci([akis1, akis2])
    b = beyin.Beyin(istemci=istemci,
                    araclar_yurut={"hafizaya_not": lambda g: yapilanlar.append(g["metin"]) or "not alindi"},
                    sistem=sabit_sistem)
    cumleler = []
    sonuc = b.konus([{"role": "user", "content": "unutma, anahtarlar çekmecede"}],
                    cumleler.append)
    assert yapilanlar == ["anahtarlar çekmecede"]
    assert cumleler == ["Tamam, not alıyorum.", "Unutmam."]
    # ikinci istek arac sonucunu tasimali
    ikinci = istemci.istekler[1]["messages"]
    assert ikinci[-1]["content"][0]["type"] == "tool_result"
    assert ikinci[-1]["content"][0]["tool_use_id"] == "t1"
    assert sonuc["kapat"] is False


def test_oturumu_kapat_araci_kapat_bayragini_kaldirir():
    arac_blogu = NS(type="tool_use", id="t2", name="oturumu_kapat", input={})
    akis1 = SahteAkis([metin_olayi("Görüşürüz! ")],
                      NS(stop_reason="tool_use", content=[arac_blogu]))
    akis2 = SahteAkis([], NS(stop_reason="end_turn", content=[]))
    b = beyin.Beyin(istemci=SahteIstemci([akis1, akis2]), sistem=sabit_sistem)
    sonuc = b.konus([{"role": "user", "content": "hoşça kal"}], lambda c: None)
    assert sonuc["kapat"] is True


def test_iptal_akisi_kapatir_yarim_metin_doner():
    olaylar = [metin_olayi("Birinci cümle. "), metin_olayi("İkinci cümle.")]
    akis = SahteAkis(olaylar, NS(stop_reason="end_turn", content=[]))
    b = beyin.Beyin(istemci=SahteIstemci([akis]), sistem=sabit_sistem)
    iptal = threading.Event()
    cumleler = []

    def ver(cumle):
        cumleler.append(cumle)
        iptal.set()  # ilk cumleden sonra soz kesildi

    sonuc = b.konus([{"role": "user", "content": "anlat"}], ver, iptal=iptal)
    assert sonuc["iptal"] is True
    assert cumleler == ["Birinci cümle."]
    assert akis.kapatildi is True


def test_istek_parametreleri_dogru(tmp_path):
    akis = SahteAkis([], NS(stop_reason="end_turn", content=[]))
    istemci = SahteIstemci([akis])
    b = beyin.Beyin(istemci=istemci, sistem=sabit_sistem)
    b.konus([{"role": "user", "content": "selam"}], lambda c: None)
    istek = istemci.istekler[0]
    assert istek["model"] == beyin.MODEL
    assert istek["max_tokens"] == beyin.MAKS_TOKEN
    assert istek["output_config"] == {"effort": "low"}
    assert istek["system"] == "Sen Haaland'sın."
    assert [a["name"] for a in istek["tools"]] == [
        "hafizaya_not", "bana_degil", "oturumu_kapat"]
    assert "temperature" not in istek   # Opus 5'te 400 doner, asla gonderme


def test_ozetle_hafizayi_gunceller(tmp_path, monkeypatch):
    from sohbet import hafiza
    dosya = tmp_path / "hafiza.md"
    monkeypatch.setattr(hafiza, "HAFIZA_DOSYASI", dosya)
    b = beyin.Beyin(istemci=SahteIstemci([]), sistem=sabit_sistem)
    yeni = b.ozetle([{"role": "user", "content": "bitkilerim Fikus ve Begonya"}])
    assert "Fikus" in yeni
    assert "Fikus" in hafiza.hafiza_oku(dosya)


def test_ozetle_liste_icerikli_turlerdeki_metni_de_gonderir(tmp_path, monkeypatch):
    """Arac kullanimindan sonraki assistant turu liste icerikli gelir; icindeki
    metin blogu hafiza icin en degerli kisim olabilir, dusmemeli."""
    from sohbet import hafiza
    monkeypatch.setattr(hafiza, "HAFIZA_DOSYASI", tmp_path / "hafiza.md")
    istemci = SahteIstemci([])
    b = beyin.Beyin(istemci=istemci, sistem=sabit_sistem)
    b.ozetle([
        {"role": "user", "content": "salonu biraz loş yap"},
        # arac kullanan assistant turu: nesne bloklari (SDK bunu boyle verir)
        {"role": "assistant", "content": [
            NS(type="text", text="bitkinin adı Fikus, ışığı kısıyorum"),
            NS(type="tool_use", id="t1", name="ev_kontrol",
               input={"cihaz": "salon", "eylem": "parlaklik"}),
        ]},
        # arac sonucu turu: sozluk bloklari (biz boyle uretiyoruz)
        {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "t1", "content": "tamam"},
        ]},
    ])
    istem = istemci.istekler[0]["messages"][0]["content"]
    assert "salonu biraz loş yap" in istem
    assert "bitkinin adı Fikus" in istem
    # arac gurultusu ozetleyiciye gitmemeli
    assert "tool_use" not in istem
    assert "tool_result" not in istem


def test_sistem_istemi_karakter_ve_hafizayi_birlestirir(tmp_path, monkeypatch):
    from sohbet import hafiza
    monkeypatch.setattr(hafiza, "HAFIZA_DOSYASI", tmp_path / "hafiza.md")
    hafiza.hafiza_yaz("bitkiler: Fikus", tmp_path / "hafiza.md")
    karakter = tmp_path / "karakter.md"
    karakter.write_text("Sen Haaland'sın.", encoding="utf-8")
    metin = beyin.sistem_istemi(karakter)
    assert metin.startswith("Sen Haaland'sın.")
    assert "bitkiler: Fikus" in metin


def test_ek_araclar_istege_eklenir_ve_yurutulur():
    """Ev katmani gibi opsiyonel araclar disaridan takilir (ev_kontrol)."""
    ek = {"name": "ev_kontrol", "description": "ev",
          "input_schema": {"type": "object", "properties": {}}}
    arac_blogu = NS(type="tool_use", id="t1", name="ev_kontrol",
                    input={"cihaz": "tv", "eylem": "kapat"})
    istemci = SahteIstemci([
        SahteAkis([], NS(stop_reason="tool_use", content=[arac_blogu])),
        SahteAkis([metin_olayi("Kapattım.")],
                  NS(stop_reason="end_turn", content=[])),
    ])
    cagrilar = []
    b = beyin.Beyin(istemci=istemci, sistem=sabit_sistem, ek_araclar=[ek],
                    araclar_yurut={"ev_kontrol":
                                   lambda g: cagrilar.append(g) or "tamam"})
    sonuc = b.konus([{"role": "user", "content": "tv kapat"}], lambda c: None)
    assert cagrilar == [{"cihaz": "tv", "eylem": "kapat"}]
    assert sonuc["metin"] == "Kapattım."
    assert [a["name"] for a in istemci.istekler[0]["tools"]] == [
        "hafizaya_not", "bana_degil", "oturumu_kapat", "ev_kontrol"]
    arac_sonucu = istemci.istekler[1]["messages"][-1]["content"][0]
    assert arac_sonucu["content"] == "tamam"


def test_varsayilan_model_ucuz_ve_guncel():
    assert beyin.VARSAYILAN_MODEL == "claude-haiku-5-5"


# --- Arac cagrilari gecmise yazilabilsin diye geri verilir -------------------
# Canli hata: gecmise yalniz soylenen cumle yaziliyordu; sonraki turda model
# "actim demisim ama arac cagrisi yok" sanip ozur diliyor, isi tekrarliyordu.

def test_konus_arac_mesajlarini_geri_verir():
    arac_blogu = NS(type="tool_use", id="t1", name="ev_kontrol",
                    input={"cihaz": "tv", "eylem": "uygulama", "deger": "Plex"})
    istemci = SahteIstemci([
        SahteAkis([], NS(stop_reason="tool_use", content=[arac_blogu])),
        SahteAkis([metin_olayi("Plex açıldı.")],
                  NS(stop_reason="end_turn", content=[])),
    ])
    b = beyin.Beyin(istemci=istemci, sistem=sabit_sistem,
                    araclar_yurut={"ev_kontrol": lambda g: "tamam"})
    sonuc = b.konus([{"role": "user", "content": "plex aç"}], lambda c: None)
    ara = sonuc["ara"]
    assert [m["role"] for m in ara] == ["assistant", "user"]
    assert ara[0]["content"] == [arac_blogu]          # blok DEGISTIRILMEDEN
    assert ara[1]["content"] == [{"type": "tool_result", "tool_use_id": "t1",
                                  "content": "tamam"}]


def test_konus_arac_yoksa_ara_bos():
    istemci = SahteIstemci([SahteAkis([metin_olayi("Selam.")],
                                      NS(stop_reason="end_turn", content=[]))])
    b = beyin.Beyin(istemci=istemci, sistem=sabit_sistem)
    assert b.konus([{"role": "user", "content": "selam"}], lambda c: None)["ara"] == []


def test_sistem_istemi_saat_ve_tarihi_icerir():
    import datetime
    from sohbet import beyin
    assert beyin.simdi_metni(datetime.datetime(2026, 12, 20, 21, 5)) == \
        "20 Aralık 2026 Pazar, saat 21:05"
    assert "## Şu an" in beyin.sistem_istemi()


def test_gecmise_yazilan_arac_mesajinda_dusunme_blogu_olmaz():
    # Dusunme bloklari uretildikleri konusmaya baglidir; gecmise girerse
    # sonraki turda API 400 verir ("beynim yorgun").
    import types
    from sohbet import beyin
    dusunme = types.SimpleNamespace(type="thinking", thinking="", signature="x")
    arac = types.SimpleNamespace(type="tool_use", id="t1", name="ev_kontrol",
                                 input={"cihaz": "tv", "eylem": "durum"})
    ilk = types.SimpleNamespace(stop_reason="tool_use", content=[dusunme, arac])
    son = types.SimpleNamespace(stop_reason="end_turn", content=[])
    gonderilen = []

    class Akis:
        def __init__(self, mesaj):
            self._mesaj = mesaj

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def __iter__(self):
            return iter(())

        def get_final_message(self):
            return self._mesaj

    class Mesajlar:
        def __init__(self):
            self._sira = [ilk, son]

        def stream(self, **kw):
            gonderilen.append(kw)
            return Akis(self._sira.pop(0))

    istemci = types.SimpleNamespace(messages=Mesajlar())
    sayac = {"n": 0}

    def sistem():
        sayac["n"] += 1
        return "sistem %d" % sayac["n"]
    b = beyin.Beyin(istemci=istemci, araclar_yurut={"ev_kontrol": lambda g: "tamam"},
                    sistem=sistem)
    sonuc = b.konus([{"role": "user", "content": "tv acik mi"}], lambda c: None)
    assert sonuc["ara"][0]["content"] == [arac]            # dusunme yok
    # tur ici ikinci istekte dusunme blogu DURUR ve sistem istemi ayni kalir
    assert gonderilen[1]["messages"][1]["content"] == [dusunme, arac]
    assert gonderilen[0]["system"] == gonderilen[1]["system"] == "sistem 1"
