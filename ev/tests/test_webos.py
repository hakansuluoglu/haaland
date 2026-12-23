import asyncio

import pytest
from aiowebostv.models import WebOsTvState

from ev import surucu
from ev.suruculer import webos

CIHAZ = {"ad": "Televizyon", "oda": "salon", "tur": "tv", "surucu": "webos",
         "adres": "192.0.2.56", "mac": ["aa:bb:cc:dd:ee:ff"],
         "takma_adlar": []}
GIZLI = {"webos_anahtar": "ANAHTAR"}

UYGULAMALAR = [
    {"id": "netflix", "title": "Netflix"},
    {"id": "youtube.leanback.v4", "title": "YouTube"},
    {"id": "com.webos.app.hdmi1", "title": "HDMI 1"},
    {"id": "amazon", "title": "Prime Video"},
]
GIRISLER = [
    {"id": "HDMI_1", "label": "HDMI 1", "appId": "com.webos.app.hdmi1"},
    {"id": "HDMI_2", "label": "PlayStation", "appId": "com.webos.app.hdmi2"},
]


class SahteTv:
    """aiowebostv.WebOsClient'in kullandigimiz yuzu; cagrilari kaydeder."""

    def __init__(self, ses=20, sessiz=False, uygulama="netflix",
                 cikis="tv_speaker", guc="Active"):
        self.cagrilar = []
        self._ses, self._sessiz, self._uygulama = ses, sessiz, uygulama
        self._cikis, self._guc = cikis, guc

    @property
    def tv_state(self):
        """Kutuphanenin abonelik hali (baglanirken doldurulur)."""
        st = WebOsTvState()
        st.power_state = {"state": self._guc}
        st.is_on = self._guc not in ("Power Off", "Suspend", "Active Standby")
        st.is_screen_on = st.is_on and self._guc != "Screen Off"
        st.current_app_id = self._uygulama
        st.volume, st.muted, st.sound_output = self._ses, self._sessiz, self._cikis
        st.apps = {u["id"]: u for u in UYGULAMALAR}
        st.inputs = {g["appId"]: g for g in GIRISLER}
        return st

    def _kaydet(self, ad, *args):
        self.cagrilar.append((ad,) + args)

    async def power_off(self): self._kaydet("power_off")
    async def set_volume(self, v): self._kaydet("set_volume", v)
    async def get_volume(self): return self._ses
    async def get_muted(self): return self._sessiz
    async def set_mute(self, m): self._kaydet("set_mute", m)
    async def get_apps(self): return UYGULAMALAR
    async def get_inputs(self): return GIRISLER
    async def get_current_app(self): return self._uygulama
    async def launch_app(self, kimlik): self._kaydet("launch_app", kimlik)
    async def set_input(self, kimlik): self._kaydet("set_input", kimlik)
    async def get_sound_output(self): return self._cikis
    async def change_sound_output(self, c): self._kaydet("change_sound_output", c)
    async def button(self, ad): self._kaydet("button", ad)
    async def play(self): self._kaydet("play")
    async def pause(self): self._kaydet("pause")
    async def stop(self): self._kaydet("stop")
    async def send_message(self, m): self._kaydet("send_message", m)


def _kur(monkeypatch, tv=None, kapali=False):
    s = webos.WebosSurucu(dict(CIHAZ), dict(GIZLI))
    tv = tv or SahteTv()

    def sahte_tv(islem, zamanasimi=None):
        if kapali:
            raise webos.TvKapali("televizyona ulasilamadi")
        return asyncio.run(islem(tv))

    uyandirilan = []
    monkeypatch.setattr(s, "_tv", sahte_tv)
    monkeypatch.setattr(s, "_uyandir", uyandirilan.append)
    return s, tv, uyandirilan


def test_kayitli():
    surucu._suruculer_yukle()
    assert surucu.SURUCULER["webos"] is webos.WebosSurucu


def test_adres_zorunlu():
    with pytest.raises(ValueError, match="adres"):
        webos.WebosSurucu({**CIHAZ, "adres": ""}, GIZLI)


def test_anahtar_yoksa_eslestirmeye_yonlendirir():
    with pytest.raises(ValueError, match="webos_esle"):
        webos.WebosSurucu(CIHAZ, {})


def test_ac_agdan_uyandirir_baglanti_gerekmez(monkeypatch):
    s, tv, uyandirilan = _kur(monkeypatch, kapali=True)
    s.ac()
    assert uyandirilan == [["aa:bb:cc:dd:ee:ff"]]


def _acilis_kur(monkeypatch, kapali_yoklama_sayisi):
    """acilis_uygulamasi tanimli TV; ilk N baglanti denemesi 'kapali' doner."""
    s, tv, uyandirilan = _kur(monkeypatch)
    s.cihaz["acilis_uygulamasi"] = "YouTube"
    kalan = [kapali_yoklama_sayisi]
    zamanasimlari = []

    def sahte_tv(islem, zamanasimi=None):
        zamanasimlari.append(zamanasimi)
        if kalan[0] > 0:
            kalan[0] -= 1
            raise webos.TvKapali("televizyona ulasilamadi")
        return asyncio.run(islem(tv))

    saat = [0.0]
    monkeypatch.setattr(s, "_tv", sahte_tv)
    monkeypatch.setattr(s, "_arkada", lambda islev: islev())   # eszamanli
    monkeypatch.setattr(s, "_uyu", lambda sn: saat.__setitem__(0, saat[0] + sn))
    monkeypatch.setattr(s, "_saat", lambda: saat[0])
    return s, tv, uyandirilan, zamanasimlari


def test_ac_kapali_tv_acilinca_varsayilan_uygulamayi_acar(monkeypatch):
    s, tv, uyandirilan, zamanasimlari = _acilis_kur(monkeypatch, 3)
    s.ac()
    assert uyandirilan == [["aa:bb:cc:dd:ee:ff"]]
    assert tv.cagrilar == [("launch_app", "youtube.leanback.v4")]
    assert zamanasimlari[0] == webos.ACILIS_YOKLAMA_SN   # ilk yoklama kisa


def test_ac_kapali_tv_acilinca_once_ses_cikisi_sonra_uygulama(monkeypatch):
    s, tv, _, _ = _acilis_kur(monkeypatch, 2)
    s.cihaz["acilis_ses_cikisi"] = "soundbar"
    s.ac()
    assert tv.cagrilar == [("change_sound_output", "external_arc"),
                           ("launch_app", "youtube.leanback.v4")]


def test_ses_cikisi_soundbar_ve_tv(monkeypatch):
    s, tv, _ = _kur(monkeypatch)
    s.ses_cikisi("Soundbar")
    s.ses_cikisi("TV")
    assert tv.cagrilar == [("change_sound_output", "external_arc"),
                           ("change_sound_output", "tv_speaker")]
    with pytest.raises(ValueError, match="soundbar, tv"):
        s.ses_cikisi("kulaklik")


def test_durum_ses_cikisini_da_verir(monkeypatch):
    s, tv, _ = _kur(monkeypatch)
    assert s.durum()["ses_cikisi"] == "tv"


@pytest.mark.parametrize("ham, gorunen", [
    ("external_arc", "soundbar"), ("tv_speaker", "tv"),
    ("external_optical", "optik"), ("bt_soundbar", "bt_soundbar")])
def test_durum_ses_cikisi_panel_secenekleriyle_ayni_sozlukten(
        monkeypatch, ham, gorunen):
    """durum()'daki ses cikisi, eylemin secenek degerleriyle (soundbar /
    tv) ayni sozluktendir: panel secili olani isaretleyebilir. Taninmayan
    cikis TV'nin verdigi adla kalir."""
    s, tv, _ = _kur(monkeypatch, tv=SahteTv(cikis=ham))
    assert s.durum()["ses_cikisi"] == gorunen


def test_ses_cikisi_secenekleri_durum_adlariyla_eslesir(monkeypatch):
    """Paneldeki her secenek degeri, o cikis seciliyken durum()'un verdigi
    addir; durum()'un verdigi her bilinen ad da ses_cikisi()'ne geri
    verilebilir (gidis-donus)."""
    s, tv, _ = _kur(monkeypatch)
    secenekler = [deger for _, deger in
                  webos.WebosSurucu.EYLEM_BILGI["ses_cikisi"]["oneriler"]]
    assert secenekler == ["soundbar", "tv"]
    for deger in secenekler:
        assert webos.CIKIS_ADLARI[webos.SES_CIKISLARI[deger]] == deger
    for ham, ad in webos.CIKIS_ADLARI.items():
        s.ses_cikisi(ad)
        assert tv.cagrilar[-1] == ("change_sound_output", ham)


def test_ac_tv_zaten_aciksa_uygulamaya_dokunmaz(monkeypatch):
    s, tv, uyandirilan, _ = _acilis_kur(monkeypatch, 0)
    s.ac()
    assert uyandirilan == [["aa:bb:cc:dd:ee:ff"]]
    assert tv.cagrilar == []


def test_ac_tv_hic_acilmazsa_sonsuza_kadar_beklemez(monkeypatch):
    s, tv, _, zamanasimlari = _acilis_kur(monkeypatch, 10 ** 6)
    s.ac()                                  # hata firlatmaz, doner
    assert tv.cagrilar == []
    assert len(zamanasimlari) <= 2 + int(webos.ACILIS_BEKLEME_SN
                                         / webos.ACILIS_ARALIK_SN)


def test_ac_varsayilan_uygulama_tanimli_degilse_arka_is_yok(monkeypatch):
    s, tv, _ = _kur(monkeypatch, kapali=True)
    monkeypatch.setattr(s, "_arkada", lambda islev: pytest.fail("arka is acildi"))
    s.ac()


def test_ac_mac_yoksa_acik_hata(monkeypatch):
    s, _, _ = _kur(monkeypatch)
    s.cihaz["mac"] = []
    with pytest.raises(RuntimeError, match="webos_esle"):
        s.ac()


def test_kapat(monkeypatch):
    s, tv, _ = _kur(monkeypatch)
    s.kapat()
    assert tv.cagrilar == [("power_off",)]


def test_ses_sinirlanir(monkeypatch):
    s, tv, _ = _kur(monkeypatch)
    s.ses(150)
    s.ses(-3)
    s.ses("17")
    assert tv.cagrilar == [("set_volume", 100), ("set_volume", 0),
                           ("set_volume", 17)]


def test_ses_kis_ve_yukselt_adim(monkeypatch):
    s, tv, _ = _kur(monkeypatch, tv=SahteTv(ses=20))
    s.ses_kis()
    s.ses_yukselt()
    assert tv.cagrilar == [("set_volume", 20 - webos.SES_ADIMI),
                           ("set_volume", 20 + webos.SES_ADIMI)]


def test_ses_okunamazsa_tahmin_yurutmez(monkeypatch):
    # Bilinmeyen sesi "orta" saymak ses_kis'i sesi YUKSELTEN komuta cevirebilir.
    s, tv, _ = _kur(monkeypatch, tv=SahteTv(ses=None))
    with pytest.raises(RuntimeError, match="okunamadi"):
        s.ses_kis()
    assert tv.cagrilar == []


def test_sessiz_ve_sesi_ac(monkeypatch):
    s, tv, _ = _kur(monkeypatch)
    s.sessiz()
    s.sesi_ac()
    assert tv.cagrilar == [("set_mute", True), ("set_mute", False)]


@pytest.mark.parametrize("soylenen,kimlik", [
    ("Netflix", "netflix"),
    ("netflix", "netflix"),
    ("YOUTUBE", "youtube.leanback.v4"),
    ("prime", "amazon"),             # parca eslesmesi
    ("Prime Video'yu", "amazon"),    # Turkce ek: baslik soylenenin icinde
])
def test_uygulama_adla_acilir(monkeypatch, soylenen, kimlik):
    s, tv, _ = _kur(monkeypatch)
    s.uygulama(soylenen)
    assert tv.cagrilar == [("launch_app", kimlik)]


def test_uygulama_yoksa_mevcutlari_sayar(monkeypatch):
    s, tv, _ = _kur(monkeypatch)
    with pytest.raises(ValueError) as hata:
        s.uygulama("Disney")
    assert "Netflix" in str(hata.value) and "YouTube" in str(hata.value)
    assert tv.cagrilar == []


def test_kaynak_etiketle_secilir(monkeypatch):
    s, tv, _ = _kur(monkeypatch)
    s.kaynak("playstation")
    s.kaynak("HDMI 1")
    assert tv.cagrilar == [("set_input", "HDMI_2"), ("set_input", "HDMI_1")]


def test_kaynak_yoksa_hata(monkeypatch):
    s, tv, _ = _kur(monkeypatch)
    with pytest.raises(ValueError, match="PlayStation"):
        s.kaynak("uydu")


@pytest.mark.parametrize("soylenen,tus", [
    ("yukarı", "UP"), ("Aşağı", "DOWN"), ("tamam", "ENTER"),
    ("geri", "BACK"), ("ana ekran", "HOME"), ("home", "HOME"),
    ("ENTER", "ENTER"),
])
def test_tus(monkeypatch, soylenen, tus):
    s, tv, _ = _kur(monkeypatch)
    s.tus(soylenen)
    assert tv.cagrilar == [("button", tus)]


def test_tus_bilinmeyen_reddedilir(monkeypatch):
    s, tv, _ = _kur(monkeypatch)
    with pytest.raises(ValueError, match="bilinmeyen tus"):
        s.tus("zıpla")
    assert tv.cagrilar == []


def test_oynatma_tuslari(monkeypatch):
    s, tv, _ = _kur(monkeypatch)
    s.oynat()
    s.duraklat()
    s.durdur()
    assert tv.cagrilar == [("play",), ("pause",), ("stop",)]


def test_bildirim(monkeypatch):
    s, tv, _ = _kur(monkeypatch)
    s.bildirim("Çay hazır")
    assert tv.cagrilar == [("send_message", "Çay hazır")]


def test_durum_acik(monkeypatch):
    s, _, _ = _kur(monkeypatch, tv=SahteTv(ses=12, sessiz=True,
                                           uygulama="netflix"))
    assert s.durum() == {"acik": True, "ses": 12, "sessiz": True,
                         "uygulama": "Netflix", "uygulama_kimlik": "netflix",
                         "ekran": True, "ses_cikisi": "tv"}


def test_durum_tv_kapaliyken_hata_degil(monkeypatch):
    # Kapali TV ile yanlis adres ayirt edilemez (ikisi de cevap vermez):
    # "acik degil" denir, ama cevap alinmadigi da soylenir.
    s, _, _ = _kur(monkeypatch, kapali=True)
    assert s.durum() == {"acik": False, "ulasiliyor": False}


def test_kapali_tvde_eylem_anlasilir_hata(monkeypatch):
    s, _, _ = _kur(monkeypatch, kapali=True)
    with pytest.raises(webos.TvKapali):
        s.ses(10)


def test_saglik_kapali_tv_ariza_sayilmaz(monkeypatch):
    # TV'nin kapali olmasi normal durum; yoksa her kapanista alarm calardi.
    # Hata yerine surucu.KAPALI: saglik takibi "ulasilamiyor ama ariza
    # degil" (kapali) der, "tamam" demez.
    s, _, _ = _kur(monkeypatch, kapali=True)
    assert s.saglik() == surucu.KAPALI


def test_saglik_cevap_veren_tv_none(monkeypatch):
    s, _, _ = _kur(monkeypatch)
    assert s.saglik() is None


def test_saglik_anahtar_reddi_arizadir(monkeypatch):
    s, _, _ = _kur(monkeypatch)

    def reddet(islem):
        raise webos.EslesmeHatasi("anahtar reddedildi")

    monkeypatch.setattr(s, "_tv", reddet)
    with pytest.raises(webos.EslesmeHatasi):
        s.saglik()


def test_eylem_sozlesmesi_metinle_calisir(monkeypatch):
    # Ust katmanlar (HTTP, Claude araci) eylemleri metinle tasir.
    s, tv, _ = _kur(monkeypatch)
    s.eylem("uygulama", "youtube")
    s.eylem("ses", 9)
    assert tv.cagrilar == [("launch_app", "youtube.leanback.v4"),
                           ("set_volume", 9)]


def test_durum_ana_ekran_okunur_adla(monkeypatch):
    s, _, _ = _kur(monkeypatch, tv=SahteTv(uygulama="com.webos.app.home"))
    assert s.durum()["uygulama"] == "Ana ekran"


# --- uygulama: kapali TV'yi uyandirip istenen uygulamayi acar (film modu) ---

def test_uygulama_kapali_tvyi_uyandirir_ve_isteneni_acar(monkeypatch):
    # Ilk deneme (eylemin kendisi) + 2 yoklama 'kapali', sonra TV acilir.
    s, tv, uyandirilan, _ = _acilis_kur(monkeypatch, 3)
    s.uygulama("Netflix")
    assert uyandirilan == [["aa:bb:cc:dd:ee:ff"]]
    # Varsayilan uygulama (YouTube) DEGIL, istenen acilir.
    assert tv.cagrilar == [("launch_app", "netflix")]


def test_uygulama_kapali_tvde_once_ses_cikisi_sonra_istenen(monkeypatch):
    s, tv, _, _ = _acilis_kur(monkeypatch, 2)
    s.cihaz["acilis_ses_cikisi"] = "soundbar"
    s.uygulama("Netflix")
    assert tv.cagrilar == [("change_sound_output", "external_arc"),
                           ("launch_app", "netflix")]


def test_uygulama_acik_tvde_uyandirmaz_ses_cikisina_dokunmaz(monkeypatch):
    s, tv, uyandirilan, _ = _acilis_kur(monkeypatch, 0)
    s.cihaz["acilis_ses_cikisi"] = "soundbar"
    s.uygulama("Netflix")
    assert uyandirilan == []
    assert tv.cagrilar == [("launch_app", "netflix")]


def test_uygulama_kapali_tv_hic_acilmazsa_sonsuza_kadar_beklemez(monkeypatch):
    s, tv, uyandirilan, zamanasimlari = _acilis_kur(monkeypatch, 10 ** 6)
    s.uygulama("Netflix")                   # hata firlatmaz, doner
    assert uyandirilan == [["aa:bb:cc:dd:ee:ff"]]
    assert tv.cagrilar == []
    assert len(zamanasimlari) <= 2 + int(webos.ACILIS_BEKLEME_SN
                                         / webos.ACILIS_ARALIK_SN)


def test_uygulama_kapali_tv_mac_yoksa_hata_verir(monkeypatch):
    s, _, uyandirilan = _kur(monkeypatch, kapali=True)
    s.cihaz["mac"] = []
    monkeypatch.setattr(s, "_arkada", lambda islev: pytest.fail("arka is acildi"))
    with pytest.raises(webos.TvKapali):
        s.uygulama("Netflix")
    assert uyandirilan == []
