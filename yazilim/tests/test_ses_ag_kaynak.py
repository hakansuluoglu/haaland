"""AgKaynagi: ag'dan gelen 16-bit PCM'i Dinleyici'nin bekledigi
float32 parcalara ceviren kaynak. Ag yok — saf veri donusumu testleri."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ses import ag_kaynak
from ses.ag_kaynak import AgKaynagi


def _pcm(ornekler):
    return np.array(ornekler, dtype=np.int16).tobytes()


def test_int16_pcm_float32_cevrilir():
    k = AgKaynagi(parca_ornek=4, zaman_asimi_sn=0.01)
    k.ekle(_pcm([0, 16384, -16384, 32767]))
    parca = k.oku()
    assert parca.dtype == np.float32
    assert np.allclose(parca, [0.0, 0.5, -0.5, 32767 / 32768], atol=1e-4)


def test_kucuk_paketler_parca_boyuna_biriktirilir():
    k = AgKaynagi(parca_ornek=4, zaman_asimi_sn=0.01)
    k.ekle(_pcm([1, 2]))
    k.ekle(_pcm([3, 4, 5]))
    assert len(k.oku()) == 4          # 1,2,3,4
    k.ekle(_pcm([6, 7, 8]))
    assert len(k.oku()) == 4          # 5,6,7,8 (artik tampondan)


def test_ag_sustugunda_sessizlik_doner():
    # Kaynak None donerse Dinleyici donguyu bitirir; ag kopmasi olum degil,
    # sessizlik olmali — dongu yasamaya devam etmeli.
    k = AgKaynagi(parca_ornek=4, zaman_asimi_sn=0.01)
    parca = k.oku()
    assert len(parca) == 4
    assert not parca.any()


def test_bosalt_kuyruk_ve_tamponu_temizler():
    k = AgKaynagi(parca_ornek=4, zaman_asimi_sn=0.01)
    k.ekle(_pcm([9] * 6))
    k.oku()                            # tamponda 2 ornek kalir
    k.ekle(_pcm([9] * 8))              # kuyrukta bekleyen paket
    k.bosalt()
    assert not k.oku().any()           # her sey gitti, sessizlik


# --- Sohbet katmani: kopukluk algilama --------------------------------------

def test_ust_uste_bos_okumalar_kopuk_bayragini_kaldirir():
    kaynak = ag_kaynak.AgKaynagi(parca_ornek=4, zaman_asimi_sn=0.01)
    assert kaynak.kopuk is False
    for _ in range(ag_kaynak.KOPUK_ESIK):
        kaynak.oku()          # kuyruk bos -> sessizlik doner
    assert kaynak.kopuk is True


def test_veri_gelince_kopuk_sifirlanir():
    kaynak = ag_kaynak.AgKaynagi(parca_ornek=4, zaman_asimi_sn=0.01)
    for _ in range(ag_kaynak.KOPUK_ESIK):
        kaynak.oku()
    kaynak.ekle(b"\x00\x00" * 4)
    kaynak.oku()
    assert kaynak.kopuk is False


def test_baglaninca_bos_okuma_sayaci_sifirlanir():
    """Metin kipi: dugum uzun sure ulasilamadiysa sayac esigin ustunde
    kalmisti. Baglandiktan sonra ilk ses paketinden once gelen TEK bos okuma
    bayragi yeniden kaldirmamali (yoksa yeni baglanan dugum birakilip
    mikrofona dusulurdu)."""
    kaynak = ag_kaynak.AgKaynagi(parca_ornek=4, zaman_asimi_sn=0.001)
    for _ in range(ag_kaynak.KOPUK_ESIK + 3):
        kaynak.oku()
    assert kaynak.kopuk is True
    kaynak.baglanti_geldi()
    kaynak.oku()
    assert kaynak.kopuk is False
    for _ in range(ag_kaynak.KOPUK_ESIK - 2):
        kaynak.oku()
    assert kaynak.kopuk is False         # esige kadar kopuk sayilmaz


# --- cihaz uyandirmasi ---

def _cihaz_kaynagi():
    kaynak = ag_kaynak.AgKaynagi(parca_ornek=4, zaman_asimi_sn=0.01,
                                 cihaz_uyandirma=True)
    olaylar = []
    kaynak._olay_gonder = olaylar.append
    return kaynak, olaylar


def test_cihaz_uyandirmasinda_sessizlik_kopukluk_sayilmaz():
    kaynak, _ = _cihaz_kaynagi()
    for _ in range(ag_kaynak.KOPUK_ESIK * 2):
        kaynak.oku()
    assert kaynak.kopuk is False
    kaynak.baglanti_koptu()
    assert kaynak.kopuk is True


def test_uyanma_bir_kez_alinir_ve_eski_sesi_atar():
    kaynak, _ = _cihaz_kaynagi()
    kaynak.ekle(b"\x01\x00" * 8)  # onceki turdan kalan ses
    assert kaynak.uyanma_al() is None
    kaynak.uyandi("Okay Nabu")
    assert kaynak.uyanma_al() == "Okay Nabu"
    assert kaynak.uyanma_al() is None
    assert not kaynak.oku().any()  # eski ses atildi -> sessizlik


def test_tur_olaylari_sirayla_ve_birer_kez_gider():
    kaynak, olaylar = _cihaz_kaynagi()
    kaynak.cevap_basladi()            # tur yokken: gitmez
    kaynak.uyandi("")
    kaynak.cevap_basladi()            # dinlerken calan "Efendim?": gitmez
    kaynak.konusma_basladi()
    kaynak.dusunuyor()
    kaynak.dinleme_bitti()
    kaynak.dinleme_bitti()
    kaynak.cevap_basladi()
    kaynak.cevap_basladi()
    kaynak.oturum_bitti()
    kaynak.oturum_bitti()
    assert olaylar == ["konusma", "dusunuyor", "dinleme_bitti", "cevap", "bitti"]


def test_dugum_turu_kendisi_keserse_durdurma_bildirilir():
    kaynak, olaylar = _cihaz_kaynagi()
    kaynak.durduruldu()               # tur yokken sayilmaz
    assert kaynak.durdurma_al() is None
    kaynak.uyandi("")
    kaynak.durduruldu()
    assert kaynak.durdurma_al() is True
    kaynak.oturum_bitti()             # zaten kapandi: olay gitmez
    assert olaylar == []


def test_surekli_modda_isik_calisir_cihaz_modunda_firmware_surer():
    gelen = []
    surekli = ag_kaynak.AgKaynagi()
    surekli._isik_gonder = gelen.append
    surekli.isik(True)
    cihaz, _ = _cihaz_kaynagi()
    cihaz._isik_gonder = gelen.append
    cihaz.isik(True)
    assert gelen == [True]


def test_soz_kesilince_dinleme_anahtari_acilir_tur_bitince_kapanir():
    kaynak, olaylar = _cihaz_kaynagi()
    anahtar = []
    kaynak._dinleme_anahtari = anahtar.append
    kaynak.uyandi("")
    kaynak.oturum_bitti()            # anahtar acilmadiysa dokunulmaz
    assert anahtar == []
    kaynak.dinlemeyi_ac()
    kaynak.uyandi("")                # dugum dinlemeye basladi
    kaynak.oturum_bitti()
    assert anahtar == [True, False]
    assert olaylar == ["bitti", "bitti"]


# --- muzik modu: ham musluk + dinlemeyi_kapat ---

def test_ham_musluk_her_paketi_bolmeden_alir():
    k = AgKaynagi(parca_ornek=4, zaman_asimi_sn=0.01)
    gelen = []
    k.ham_alici = lambda kanal0, kanal1: gelen.append((kanal0, kanal1))
    k.ekle(_pcm([16384, -16384]), _pcm([0, 32767]))
    k.ekle(_pcm([1, 2, 3]))
    assert len(gelen) == 2
    assert np.allclose(gelen[0][0], [0.5, -0.5])
    assert np.allclose(gelen[0][1], [0.0, 32767 / 32768], atol=1e-4)
    assert gelen[0][0].dtype == np.float32
    assert len(gelen[1][0]) == 3 and gelen[1][1] is None
    # konusma yolu degismedi: parcalar yine kuyruktan gelir (kanal 0)
    assert np.allclose(k.oku(), [0.5, -0.5, 1 / 32768, 2 / 32768], atol=1e-4)


def test_ham_musluk_yokken_ikinci_kanal_yok_sayilir():
    k = AgKaynagi(parca_ornek=2, zaman_asimi_sn=0.01)
    k.ekle(_pcm([1, 2]), _pcm([3, 4]))
    assert len(k.oku()) == 2


def test_ham_musluk_patlarsa_kapanir_konusma_yolu_surer(capsys):
    k = AgKaynagi(parca_ornek=2, zaman_asimi_sn=0.01)

    def patla(kanal0, kanal1):
        raise RuntimeError("analizci bozuk")
    k.ham_alici = patla
    k.ekle(_pcm([5, 6]))
    assert k.ham_alici is None
    assert len(k.oku()) == 2
    assert "ses muslugu kapatildi" in capsys.readouterr().out


def test_dinlemeyi_kapat_acik_turu_ve_anahtari_kapatir():
    kaynak, olaylar = _cihaz_kaynagi()
    anahtar = []
    kaynak._dinleme_anahtari = anahtar.append
    kaynak.dinlemeyi_ac()          # muzik modu: uyandirmasiz dinle
    kaynak.uyandi("")              # dugum akisi baslatti
    kaynak.dinlemeyi_kapat()
    assert anahtar == [True, False]
    assert olaylar == ["bitti"]
    assert kaynak.oturum_acik is False
    assert kaynak.uyanma_al() is None      # eski olay konusma turu acmasin
    kaynak.durduruldu()                    # dugumun gecikmeli "durdum"u
    assert kaynak.durdurma_al() is None


def test_dinlemeyi_kapat_dugum_kendi_durduysa_yalniz_anahtari_kapatir():
    kaynak, olaylar = _cihaz_kaynagi()
    anahtar = []
    kaynak._dinleme_anahtari = anahtar.append
    kaynak.dinlemeyi_ac()
    kaynak.uyandi("")
    kaynak.durduruldu()            # "Okay Nabu" / dugme: dugum akisi kesti
    kaynak.dinlemeyi_kapat()
    assert anahtar == [True, False]
    assert olaylar == []           # tur zaten kapali: "bitti" yollanmaz
    assert kaynak.durdurma_al() is None and kaynak.uyanma_al() is None


# --- dugum hoparloru baglantisi: calma + ses duzeyi (sahte istemci) ---------

class MediaPlayerInfo:  # _hoparloru_bagla tur ADINA bakar
    def __init__(self, key):
        self.key = key


class _SahteIstemci:
    def __init__(self):
        self.komutlar = []
        self.durum_alicisi = None

    def media_player_command(self, key, **kw):
        self.komutlar.append((key, kw))

    def subscribe_states(self, alici):
        assert self.durum_alicisi is None, "tek abonelik yeter"
        self.durum_alicisi = alici


class _SahteDongu:
    def call_soon_threadsafe(self, islev):
        islev()


class _Durum:
    def __init__(self, key, state=1, volume=None):
        self.key = key
        self.state = state
        if volume is not None:
            self.volume = volume


def _bagli_hoparlor():
    from ses import dugum_hoparlor
    hoparlor = dugum_hoparlor.DugumHoparlor(lambda mp3: "http://x/1.mp3")
    istemci = _SahteIstemci()
    ag_kaynak._hoparloru_bagla(istemci, [object(), MediaPlayerInfo(77)],
                               hoparlor, _SahteDongu())
    return hoparlor, istemci


def test_hoparlor_ses_duzeyi_komutu_dugume_gider():
    hoparlor, istemci = _bagli_hoparlor()
    assert hoparlor.ses_duzeyi_ayarla(0.4) is True
    assert istemci.komutlar == [(77, {"volume": 0.4})]


def test_hoparlor_ses_duzeyi_dugum_durumundan_okunur():
    hoparlor, istemci = _bagli_hoparlor()
    istemci.durum_alicisi(_Durum(77, state=1, volume=0.65))
    assert hoparlor.ses_duzeyi == 0.65
    istemci.durum_alicisi(_Durum(5, state=1, volume=0.1))  # baska varlik
    assert hoparlor.ses_duzeyi == 0.65
    istemci.durum_alicisi(_Durum(77, state=2))  # ses alani olmayan durum
    assert hoparlor.ses_duzeyi == 0.65


def test_hoparlor_baglantisi_calma_komutunu_bozmaz():
    hoparlor, istemci = _bagli_hoparlor()
    hoparlor._gonder("http://x/1.mp3")
    assert istemci.komutlar == [
        (77, {"media_url": "http://x/1.mp3", "announcement": True})]


def test_hoparlor_yoksa_ses_duzeyi_baglanmaz(capsys):
    from ses import dugum_hoparlor
    hoparlor = dugum_hoparlor.DugumHoparlor(lambda mp3: "http://x/1.mp3")
    ag_kaynak._hoparloru_bagla(_SahteIstemci(), [object()], hoparlor,
                               _SahteDongu())
    assert hoparlor.ses_duzeyi_ayarla(0.4) is False


# --- Yeniden baglanma: sahte aioesphomeapi ile gercek _dongu + _surdur -------
# Kopma yalniz kutuphanenin bildirimiyle (connect(on_stop=...)) algilanir.

import asyncio
import sys
import types


class _Varlik:
    def __init__(self, object_id, key):
        self.object_id = object_id
        self.key = key


class LightInfo(_Varlik):  # _dongu tur ADINA bakar
    pass


class _SahteApi:
    """Sahte dugum: baglanma plani (None = basarili, hata = patlar) ve her
    baglantida kurulan aboneliklerin kaydi."""

    def __init__(self, plan=()):
        self.plan = list(plan)
        self.istemciler = []
        self.baglanma_kapisi = None   # asyncio.Event: baglanmayi bekletir
        api = self

        class APIClient:
            def __init__(self, adres, port, parola, noise_psk=None):
                self.kurulus = (adres, port, parola, noise_psk)
                self.bagli = False
                self.on_stop = None
                self.connect_kw = None
                self.ses_aboneligi = None
                self.durum_aboneligi = None
                self.anahtarlar = []      # switch_command
                self.olaylar = []         # send_voice_assistant_event
                self.calici_komutlari = []
                self.zorla_kapatildi = 0
                self.varlik_hatasi = None
                api.istemciler.append(self)

            async def connect(self, on_stop=None, login=False, log_errors=True):
                self.connect_kw = {"on_stop": on_stop, "login": login,
                                   "log_errors": log_errors}
                if api.baglanma_kapisi is not None:
                    await api.baglanma_kapisi.wait()
                hata = api.plan.pop(0) if api.plan else None
                if isinstance(hata, Exception):
                    raise hata
                self.varlik_hatasi = hata if hata == "kurulumda_kop" else None
                self.on_stop = on_stop
                self.bagli = True

            def subscribe_voice_assistant(self, handle_start, handle_stop,
                                          handle_audio):
                assert self.ses_aboneligi is None
                self.ses_aboneligi = (handle_start, handle_stop, handle_audio)

            async def list_entities_services(self):
                if self.varlik_hatasi:
                    await self.dugum_koparir()
                    raise RuntimeError("Not connected")
                return [_Varlik("wake_sound", 1), _Varlik("surekli_dinleme", 2),
                        LightInfo("isik", 3), MediaPlayerInfo(77)], []

            def _bagli_olmali(self):
                assert self.bagli, "olu baglantiya komut gitti"

            def switch_command(self, key, durum):
                self._bagli_olmali()
                self.anahtarlar.append((key, durum))

            def send_voice_assistant_event(self, tip, veri):
                self._bagli_olmali()
                self.olaylar.append(tip)

            def subscribe_states(self, alici):
                self.durum_aboneligi = alici

            def media_player_command(self, key, **kw):
                self._bagli_olmali()
                self.calici_komutlari.append((key, kw))

            def light_command(self, key, **kw):
                self._bagli_olmali()

            async def disconnect(self, force=False):
                assert force is True
                self.zorla_kapatildi += 1
                self.bagli = False

            # --- sinama yardimcisi: dugum baglantiyi koparir ---
            async def dugum_koparir(self, beklenen=False):
                self.bagli = False
                await self.on_stop(beklenen)

        class VoiceAssistantEventType:
            VOICE_ASSISTANT_RUN_START = "RUN_START"
            VOICE_ASSISTANT_RUN_END = "RUN_END"
            VOICE_ASSISTANT_STT_START = "STT_START"
            VOICE_ASSISTANT_STT_END = "STT_END"
            VOICE_ASSISTANT_STT_VAD_START = "VAD_START"
            VOICE_ASSISTANT_STT_VAD_END = "VAD_END"
            VOICE_ASSISTANT_TTS_START = "TTS_START"

        class MediaPlayerCommand:
            STOP = "STOP"

        self.modul = types.ModuleType("aioesphomeapi")
        self.modul.APIClient = APIClient
        self.modul.VoiceAssistantEventType = VoiceAssistantEventType
        self.modul.MediaPlayerCommand = MediaPlayerCommand


AYAR = {"adres": "10.0.0.9", "port": 6053, "anahtar": "SAHTE"}


async def _olana_dek(kosul, tur=200):
    for _ in range(tur):
        if kosul():
            return
        await asyncio.sleep(0)
    raise AssertionError("beklenen durum olusmadi")


def _surdur_senaryosu(monkeypatch, plan, senaryo, hoparlor=None,
                      cihaz_uyandirma=True):
    """Gercek _surdur + _dongu'yu sahte dugume karsi kosturur. Bekleme
    (uyu) sahte: sureler kaydedilir, gercekten uyunmaz."""
    api = _SahteApi(plan)
    monkeypatch.setitem(sys.modules, "aioesphomeapi", api.modul)
    kaynak = ag_kaynak.AgKaynagi(cihaz_uyandirma=cihaz_uyandirma)
    beklemeler = []

    async def uyu(sn):
        beklemeler.append(sn)
        await asyncio.sleep(0)

    async def kos():
        gorev = asyncio.create_task(
            ag_kaynak._surdur(AYAR, kaynak, hoparlor, uyu=uyu))
        try:
            await senaryo(api, kaynak, gorev)
        finally:
            gorev.cancel()
            try:
                await gorev
            except asyncio.CancelledError:
                pass

    asyncio.run(kos())
    return api, kaynak, beklemeler


def _kurulu(api, sira):
    # Anahtar komutlari varlik listesinden sonra gider; ardindan kurulumun
    # kalani beklemesiz (await'siz) tamamlanir.
    return (len(api.istemciler) > sira
            and len(api.istemciler[sira].anahtarlar) >= 2
            and api.istemciler[sira].bagli)


def _dugum_hoparloru():
    from ses import dugum_hoparlor
    return dugum_hoparlor.DugumHoparlor(lambda mp3: "http://x/1.mp3")


def test_baglanti_kopmuyorsa_yeniden_baglanma_kodu_hic_kosmaz(monkeypatch, capsys):
    hoparlor = _dugum_hoparloru()

    async def senaryo(api, kaynak, gorev):
        await _olana_dek(lambda: _kurulu(api, 0))
        for _ in range(50):              # baglanti yasiyor: hicbir sey olmaz
            await asyncio.sleep(0)
        assert not gorev.done()

    api, kaynak, beklemeler = _surdur_senaryosu(monkeypatch, [], senaryo, hoparlor)
    assert len(api.istemciler) == 1      # tek istemci, tek baglanma
    assert beklemeler == []              # yeniden baglanma beklemesi yok
    assert kaynak.bir_kez_baglandi is True   # mikrofon yedegi artik serbest
    istemci = api.istemciler[0]
    assert istemci.kurulus == ("10.0.0.9", 6053, None, "SAHTE")
    assert istemci.connect_kw["login"] is True
    assert callable(istemci.connect_kw["on_stop"])   # kopma bildirimi bagli
    assert istemci.connect_kw["log_errors"] is True  # kutuphane varsayilani
    assert istemci.zorla_kapatildi == 0
    assert kaynak.kopuk is False and kaynak.birakildi is False
    # Kayit: bugunku iki kurulum satiri, baska hicbir sey.
    assert capsys.readouterr().out.splitlines() == [
        "ses dugumu: uyandirma sozcugu bekleniyor (Okay Nabu)",
        "ses dugumu: cevaplar dugumun hoparlorunden calinacak"]


def test_baglanti_koparsa_yeniden_baglanir_abonelikler_yeniden_kurulur(
        monkeypatch, capsys):
    hoparlor = _dugum_hoparloru()
    ara = {}

    async def senaryo(api, kaynak, gorev):
        await _olana_dek(lambda: _kurulu(api, 0))
        ilk = api.istemciler[0]
        await ilk.ses_aboneligi[0](None, 0, None, "okay nabu")   # dugum uyandi
        assert kaynak.oturum_acik and kaynak.uyanma_al() == "okay nabu"
        capsys.readouterr()

        await ilk.dugum_koparir()                                # KOPTU
        # Yarim kalan tur temiz kapandi; olu baglantiya hicbir sey gitmez.
        assert kaynak.oturum_acik is False
        assert kaynak.durdurma_al() is True
        ara["kopukken_hoparlor"] = hoparlor._gonder
        ara["ilk_olaylar"] = list(ilk.olaylar)
        kaynak.oturum_bitti()
        kaynak.dinlemeyi_ac()
        kaynak._olay("bitti")
        assert hoparlor.ses_duzeyi_ayarla(0.4) is False
        assert ilk.olaylar == ara["ilk_olaylar"]

        await _olana_dek(lambda: _kurulu(api, 1))                # YENIDEN
        ikinci = api.istemciler[1]
        # Abonelikler ilk baglantidaki gibi yeniden kuruldu.
        assert ikinci.ses_aboneligi is not None
        assert ikinci.anahtarlar == ilk.anahtarlar == [(1, False), (2, False)]
        assert ikinci.connect_kw["login"] is True
        # Uyandirma -> kaynak; tur olaylari, dinleme anahtari ve hoparlor
        # YENI baglantiya gider.
        await ikinci.ses_aboneligi[0](None, 0, None, "okay nabu")
        assert kaynak.uyanma_al() == "okay nabu"
        await ikinci.ses_aboneligi[2](_pcm(np.zeros(512)))
        kaynak.dinlemeyi_ac()
        kaynak.oturum_bitti()
        await asyncio.sleep(0)
        assert ikinci.anahtarlar[2:] == [(2, True), (2, False)]
        assert ikinci.olaylar[-1] == "RUN_END"
        assert hoparlor.ses_duzeyi_ayarla(0.4) is True
        await asyncio.sleep(0)
        assert ikinci.calici_komutlari == [(77, {"volume": 0.4})]
        assert ilk.olaylar == ara["ilk_olaylar"]

    api, kaynak, beklemeler = _surdur_senaryosu(monkeypatch, [], senaryo, hoparlor)
    assert len(api.istemciler) == 2
    assert beklemeler == [2.0]
    assert ara["kopukken_hoparlor"] is None       # kopukken dugume calinmaz
    assert kaynak.kopuk is False                  # mikrofon yedegine dusulmez
    cikti = capsys.readouterr().out.splitlines()
    assert cikti == [
        "ses dugumu baglantisi koptu (beklenmedik) — 2 sn sonra yeniden baglanacagim",
        "ses dugumu: uyandirma sozcugu bekleniyor (Okay Nabu)",
        "ses dugumu: cevaplar dugumun hoparlorunden calinacak",
        "ses dugumu: yeniden baglandi"]


def test_yeniden_baglanirken_ses_calinmaz_selam_verilmez(monkeypatch):
    hoparlor = _dugum_hoparloru()
    calinan = []
    hoparlor.baslat = lambda mp3: calinan.append(mp3)

    async def senaryo(api, kaynak, gorev):
        await _olana_dek(lambda: _kurulu(api, 0))
        await api.istemciler[0].dugum_koparir(beklenen=True)
        await _olana_dek(lambda: _kurulu(api, 1))
        for _ in range(20):
            await asyncio.sleep(0)

    api, kaynak, _ = _surdur_senaryosu(monkeypatch, [], senaryo, hoparlor)
    assert calinan == []
    for istemci in api.istemciler:
        assert istemci.calici_komutlari == []     # dugume calma komutu yok
        assert istemci.olaylar == []              # isik/tur olayi yok
    assert kaynak.uyanma_al() is None             # kendiliginden tur acilmaz


def test_art_arda_basarisiz_denemelerde_bekleme_buyur_deneme_basina_tek_satir(
        monkeypatch, capsys):
    hata = OSError("dugume ulasilamiyor")
    plan = [None] + [hata] * 7 + [None]

    async def senaryo(api, kaynak, gorev):
        await _olana_dek(lambda: _kurulu(api, 0))
        capsys.readouterr()
        await api.istemciler[0].dugum_koparir()
        await _olana_dek(lambda: _kurulu(api, 8), tur=2000)

    api, kaynak, beklemeler = _surdur_senaryosu(monkeypatch, plan, senaryo)
    assert beklemeler == [2, 4, 8, 16, 32, 60, 60, 60]       # ustel, tavan 60
    cikti = capsys.readouterr().out.splitlines()
    denemeler = [s for s in cikti if "baglanilamadi" in s]
    assert len(denemeler) == 7                                # deneme basina 1
    assert [s.split("(")[1].split(".")[0] for s in denemeler] == list("1234567")
    assert "4 sn sonra" in denemeler[0] and "60 sn sonra" in denemeler[-1]
    # Kutuphanenin kendi uyarisi yalniz ilk baglantida acik: yeniden
    # denemelerde kayda ikinci bir satir dusmez.
    assert [i.connect_kw["log_errors"] for i in api.istemciler] == (
        [True] + [False] * 8)
    assert sum("yeniden baglandi" in s for s in cikti) == 1
    assert sum("baglantisi koptu" in s for s in cikti) == 1
    assert len(cikti) == 1 + 7 + 1 + 1    # koptu + denemeler + kurulum + baglandi
    assert all(i.zorla_kapatildi == 0 or not i.bagli for i in api.istemciler)


def test_basarili_baglantidan_sonra_bekleme_bastan_baslar(monkeypatch):
    plan = [None, OSError("x"), OSError("x"), None, OSError("x"), None]

    async def senaryo(api, kaynak, gorev):
        await _olana_dek(lambda: _kurulu(api, 0))
        await api.istemciler[0].dugum_koparir()
        await _olana_dek(lambda: _kurulu(api, 3), tur=1000)
        await api.istemciler[3].dugum_koparir()
        await _olana_dek(lambda: _kurulu(api, 5), tur=1000)

    _, _, beklemeler = _surdur_senaryosu(monkeypatch, plan, senaryo)
    assert beklemeler == [2, 4, 8, 2, 4]


def test_ilk_baglanti_kurulamazsa_bugunku_gibi_kopuk_sonra_baglaninca_duzelir(
        monkeypatch, capsys):
    hoparlor = _dugum_hoparloru()
    plan = [OSError("dugum kapali"), OSError("dugum kapali"), None]
    ara = {}

    async def senaryo(api, kaynak, gorev):
        await _olana_dek(lambda: len(api.istemciler) >= 2)
        ara["kopuk"] = kaynak.kopuk
        ara["bir_kez_baglandi"] = kaynak.bir_kez_baglandi
        await _olana_dek(lambda: _kurulu(api, 2), tur=1000)

    api, kaynak, beklemeler = _surdur_senaryosu(monkeypatch, plan, senaryo, hoparlor)
    assert ara["kopuk"] is True          # bayrak kalkar (muzik modu kapanir) ...
    # ... ama dugume hic baglanilmadigi icin Dinleyici mikrofona DUSMEZ.
    assert ara["bir_kez_baglandi"] is False
    assert kaynak.kopuk is False         # baglaninca duzeldi
    assert kaynak.bir_kez_baglandi is True
    assert beklemeler == [2, 4]
    cikti = capsys.readouterr().out.splitlines()
    assert cikti[0] == "ses dugumu baglantisi koptu: dugum kapali"   # bugunku satir
    assert cikti[1].startswith("ses dugumune baglanilamadi (2. deneme)")
    assert cikti[-1] == "ses dugumu: baglandi (3. denemede)"
    assert hoparlor._gonder is not None


def test_kaynak_birakilinca_yeniden_baglanma_durur(monkeypatch):
    # Dinleyici bu makinenin mikrofonuna gecti: dugume bir daha baglanilmaz.
    async def senaryo(api, kaynak, gorev):
        await _olana_dek(lambda: len(api.istemciler) >= 1 and kaynak.kopuk)
        kaynak.birak()
        await _olana_dek(gorev.done)

    api, kaynak, beklemeler = _surdur_senaryosu(
        monkeypatch, [OSError("yok")] * 10, senaryo)
    assert len(api.istemciler) <= 2


def test_deneme_surerken_kaynak_birakilirsa_baglanti_tutulmaz(monkeypatch, capsys):
    # Ilk baglanti kurulamadi -> Dinleyici mikrofona gecti (birak) -> o sirada
    # suren ikinci deneme basarili olsa bile dugum tutulmaz, hoparlor baglanmaz.
    hoparlor = _dugum_hoparloru()

    async def senaryo(api, kaynak, gorev):
        await _olana_dek(lambda: len(api.istemciler) == 1 and kaynak.kopuk)
        api.baglanma_kapisi = asyncio.Event()
        await _olana_dek(lambda: len(api.istemciler) == 2)   # deneme suruyor
        kaynak.birak()
        api.baglanma_kapisi.set()
        await _olana_dek(gorev.done)

    api, kaynak, _ = _surdur_senaryosu(
        monkeypatch, [OSError("yok"), None], senaryo, hoparlor)
    assert len(api.istemciler) == 2
    assert api.istemciler[1].zorla_kapatildi == 1
    assert hoparlor._gonder is None and kaynak._olay_gonder is None
    cikti = capsys.readouterr().out
    assert "baglandi" not in cikti


def test_kurulum_sirasinda_koparsa_yarim_baglanti_kapatilir_yeniden_denenir(
        monkeypatch, capsys):
    async def senaryo(api, kaynak, gorev):
        await _olana_dek(lambda: _kurulu(api, 1), tur=1000)

    api, kaynak, beklemeler = _surdur_senaryosu(
        monkeypatch, ["kurulumda_kop", None], senaryo)
    assert api.istemciler[0].zorla_kapatildi == 1
    assert beklemeler == [2]
    assert kaynak._olay_gonder is not None


def test_baglanti_dustu_kancalari_soker_acik_turu_kapatir_kopuk_bayragina_dokunmaz():
    gidenler = []
    k, _ = _cihaz_kaynagi()
    k._olay_gonder = gidenler.append
    k._dinleme_anahtari = gidenler.append
    k._isik_gonder = gidenler.append
    k.uyandi("okay nabu")
    k.dinlemeyi_ac()
    gidenler.clear()
    k.baglanti_dustu()
    assert k.oturum_acik is False and k.durdurma_al() is True
    assert k.kopuk is False
    k.oturum_bitti()
    k.dinlemeyi_ac()
    k.dinlemeyi_kapat()
    k.konusma_basladi()
    assert gidenler == []                # olu baglantiya hicbir sey gitmedi
    k.baglanti_dustu()                   # ikinci kez: zararsiz
    assert k.durdurma_al() is None


def test_ag_kaynak_kur_baglantiyi_surduren_donguyu_baslatir(monkeypatch):
    cagrilar = []

    async def sahte_surdur(ayar, kaynak, hoparlor=None):
        cagrilar.append((ayar, hoparlor))

    import threading
    bitti = threading.Event()

    class _Thread:
        def __init__(self, target, daemon):
            self._hedef = target

        def start(self):
            self._hedef()
            bitti.set()

    monkeypatch.setattr(ag_kaynak, "_surdur", sahte_surdur)
    monkeypatch.setattr(ag_kaynak.threading, "Thread", _Thread)
    kaynak = ag_kaynak.ag_kaynak_kur(AYAR, cihaz_uyandirma=True)
    assert bitti.is_set() and cagrilar == [(AYAR, None)]
    assert kaynak.kopuk is True          # dongu bittiyse (olmamali) bugunku son


# --- tur kaydi muslugu (ses/tur_kayit.py): ham_alici'dan ayri ikinci yuva ---

class _SahteTurKaydi:
    def __init__(self, kaynak=None):
        self.olaylar = []
        self._kaynak = kaynak

    def uyandi(self):
        # uyanma kuyruga girmeden ONCE bildirilmeli (dinleyici turu acinca
        # kayit bu uyanmanin sesini bulsun)
        bekleyen = self._kaynak.uyanma_al() if self._kaynak else None
        self.olaylar.append(("uyandi", bekleyen))

    def paket(self, kanal0, kanal1):
        self.olaylar.append(("paket", kanal0.copy(),
                             None if kanal1 is None else kanal1.copy()))


def test_tur_kaydi_uyanmayi_ve_iki_kanali_alir():
    k = AgKaynagi(parca_ornek=2, zaman_asimi_sn=0.01, cihaz_uyandirma=True)
    kayit = _SahteTurKaydi(k)
    k.tur_kaydi = kayit
    k.uyandi("okay nabu")
    k.ekle(_pcm([16384, -16384]), _pcm([0, 32767]))
    k.ekle(_pcm([1, 2]), b"")             # kanal 1 bos gelirse: None
    assert kayit.olaylar[0] == ("uyandi", None)
    assert k.uyanma_al() == "okay nabu"   # dinleyici yine uyanmayi gorur
    _, k0, k1 = kayit.olaylar[1]
    assert np.allclose(k0, [0.5, -0.5]) and np.allclose(k1, [0, 1], atol=1e-4)
    assert kayit.olaylar[2][2] is None
    assert np.allclose(k.oku(), [0.5, -0.5])    # konusma yolu ayni


def test_tur_kaydi_ve_muzik_muslugu_birbirini_ezmez():
    k = AgKaynagi(parca_ornek=2, zaman_asimi_sn=0.01)
    muzik, kayit = [], _SahteTurKaydi()
    k.ham_alici = lambda kanal0, kanal1: muzik.append(kanal1)
    k.tur_kaydi = kayit
    k.ekle(_pcm([1, 2]), _pcm([3, 4]))
    assert len(muzik) == 1 and muzik[0] is not None
    assert len(kayit.olaylar) == 1
    assert k.ham_alici is not None and k.tur_kaydi is kayit


def test_tur_kaydi_patlarsa_kapanir_konusma_ve_muzik_surer(capsys):
    k = AgKaynagi(parca_ornek=2, zaman_asimi_sn=0.01, cihaz_uyandirma=True)
    muzik = []
    k.ham_alici = lambda kanal0, kanal1: muzik.append(1)

    class Patlak:
        def uyandi(self):
            raise RuntimeError("disk dolu")

        def paket(self, kanal0, kanal1):
            raise RuntimeError("disk dolu")
    k.tur_kaydi = Patlak()
    k.ekle(_pcm([5, 6]))
    assert k.tur_kaydi is None and muzik == [1]
    assert len(k.oku()) == 2
    k.tur_kaydi = Patlak()
    k.uyandi()
    assert k.tur_kaydi is None and k.uyanma_al() == ""
    assert "tur kaydi muslugu kapatildi" in capsys.readouterr().out
