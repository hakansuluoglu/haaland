"""cast surucusu — sahte alici SOKET duzeyinde: surucunun gercek kodlamasi,
cercevelemesi ve oturum mantigi kosar; gercek ag YOK.

Tel uzerindeki baytlar test_cast_kodlama.REFERANS ile (bagimsiz protobuf
calisma zamaninin ciktisi) karsilastirilir.
"""
import json
import socket
import struct

import pytest

from ev import panel_bilgi, surucu
from ev.suruculer import cast
from ev.tests.test_cast_kodlama import REFERANS

# 192.0.2.0/24: belgeleme icin ayrilmis, hicbir gercek cihaza gitmez
CIHAZ = {"ad": "Soundbar", "oda": "salon", "tur": "soundbar",
         "surucu": "cast", "adres": "192.0.2.17", "takma_adlar": []}

NS_BAGLANTI = "urn:x-cast:com.google.cast.tp.connection"
NS_KALP = "urn:x-cast:com.google.cast.tp.heartbeat"
NS_ALICI = "urn:x-cast:com.google.cast.receiver"
NS_MEDYA = "urn:x-cast:com.google.cast.media"

SPOTIFY = {"appId": "CC32E753", "displayName": "Spotify",
           "isIdleScreen": False, "sessionId": "oturum-1",
           "transportId": "oturum-1", "statusText": "Spotify"}
BOS_EKRAN = {"appId": "E8C28D3C", "displayName": "Backdrop",
             "isIdleScreen": True, "sessionId": "bos-1"}


@pytest.fixture(autouse=True)
def ag_yasak(monkeypatch):
    """Kacan bir dikis noktasi evdeki cihaza baglanmasin: patlasin."""
    def patla(*a, **k):
        raise AssertionError("test gercek aga cikmaya calisti")
    monkeypatch.setattr("socket.create_connection", patla)
    monkeypatch.setattr("socket.socket.connect", patla)
    monkeypatch.setattr("ssl.SSLContext.wrap_socket", patla)


def _alicidan(ad_alani, yuk):
    return cast.mesaj_kodla(ad_alani, yuk, kaynak="receiver-0",
                            hedef="sender-0")


class SahteAlici:
    """Soket yuzlu sahte Cast alicisi (sendall / recv / settimeout / close).

    sendall ile gelen baytlari cercevelere ayirip cozer, gercek alici gibi
    yanitlar; yanitlar recv ile `parca` baytlik dilimler halinde okunur.
    """

    def __init__(self, seviye=0.2, sessiz=False, uygulamalar=(),
                 denetim="master", parca=4096, araya=(), mod="normal",
                 ek_durum=None):
        self.seviye, self.sessiz, self.denetim = seviye, sessiz, denetim
        self.uygulamalar = list(uygulamalar)
        self.ek_durum = ek_durum or {}
        self.parca = parca
        self.araya = list(araya)   # ilk yanittan ONCE yollanacak cerceveler
        self.mod = mod             # normal | sus | reddet | kapat | kop | cop
        self.ham = b""             # surucunun yazdigi her bayt
        self.gelenler = []         # (ad_alani, cozulmus yuk)
        self.kapandi = False
        self.zamanasimlari = []
        self._tampon = b""
        self._cikis = b""

    # --- soket yuzu ---

    def settimeout(self, sn):
        self.zamanasimlari.append(sn)

    def sendall(self, veri):
        assert not self.kapandi, "kapali akisa yazildi"
        self.ham += veri
        self._tampon += veri
        while len(self._tampon) >= 4:
            boy = struct.unpack(">I", self._tampon[:4])[0]
            if len(self._tampon) < 4 + boy:
                break
            govde, self._tampon = (self._tampon[4:4 + boy],
                                   self._tampon[4 + boy:])
            m = cast.mesaj_coz(govde)
            assert (m["kaynak"], m["hedef"]) == ("sender-0", "receiver-0")
            yuk = json.loads(m["yuk"])
            self.gelenler.append((m["ad_alani"], yuk))
            if m["ad_alani"] == NS_ALICI:
                self._alici_istegi(yuk)

    def recv(self, adet):
        if not self._cikis:
            if self.mod == "kop":
                return b""
            raise socket.timeout("timed out")
        dilim = self._cikis[:min(adet, self.parca)]
        self._cikis = self._cikis[len(dilim):]
        return dilim

    def close(self):
        self.kapandi = True

    # --- alici davranisi ---

    def durum_yuku(self, istek_no=0):
        ses = {"controlType": self.denetim, "muted": self.sessiz,
               "stepInterval": 0.01}
        if self.seviye is not None:
            ses["level"] = self.seviye
        durum = {"volume": ses, "isActiveInput": True}
        if self.uygulamalar:
            durum["applications"] = self.uygulamalar
        durum.update(self.ek_durum)
        return {"requestId": istek_no, "type": "RECEIVER_STATUS",
                "status": durum}

    def _alici_istegi(self, yuk):
        if self.mod in ("sus", "kop"):
            return
        self._cikis += b"".join(self.araya)
        self.araya = []
        no = yuk.get("requestId")
        if self.mod == "cop":
            self._cikis += b"\x00\x00\x00\x00"
            return
        if self.mod == "kapat":
            self._cikis += _alicidan(NS_BAGLANTI, {"type": "CLOSE"})
            return
        if self.mod == "reddet":
            self._cikis += _alicidan(NS_ALICI, {
                "requestId": no, "type": "INVALID_REQUEST",
                "reason": "INVALID_COMMAND"})
            return
        if yuk["type"] == "SET_VOLUME":
            ayar = yuk["volume"]
            if "level" in ayar:
                self.seviye = ayar["level"]
            if "muted" in ayar:
                self.sessiz = ayar["muted"]
        elif yuk["type"] == "STOP":
            self.uygulamalar = [u for u in self.uygulamalar
                                if u.get("sessionId") != yuk.get("sessionId")]
        self._cikis += _alicidan(NS_ALICI, self.durum_yuku(no))

    def alici_istekleri(self):
        return [yuk for ns, yuk in self.gelenler if ns == NS_ALICI]

    def turler(self):
        return [yuk["type"] for _, yuk in self.gelenler]


def _kur(monkeypatch, alici=None, ulasilmaz=False, **cihaz_ek):
    alici = alici if alici is not None else SahteAlici()
    acilanlar = []

    def sahte_akis_ac(adres, port):
        acilanlar.append((adres, port))
        if ulasilmaz:
            raise cast.CastUlasilamadi("soundbar'a ulasilamadi")
        alici.kapandi = False   # her eylem yeni bir baglanti acar
        return alici

    monkeypatch.setattr(cast, "akis_ac", sahte_akis_ac)
    s = cast.CastSurucu({**CIHAZ, **cihaz_ek}, {})
    return s, alici, acilanlar


# --- kayit / kurulum ---

def test_kayitli():
    surucu._suruculer_yukle()
    assert surucu.SURUCULER["cast"] is cast.CastSurucu


def test_adres_zorunlu():
    with pytest.raises(ValueError, match="adres"):
        cast.CastSurucu({**CIHAZ, "adres": ""}, {})


def test_gizli_bilgi_gerekmez():
    cast.CastSurucu(dict(CIHAZ), {})  # anahtar/token yok: patlamaz


def test_varsayilan_kapi_8009_ozel_kapi_kayittan(monkeypatch):
    s, _, acilanlar = _kur(monkeypatch)
    s.durum()
    s2, _, acilanlar2 = _kur(monkeypatch, port=32100)
    s2.durum()
    assert acilanlar == [("192.0.2.17", 8009)]
    assert acilanlar2 == [("192.0.2.17", 32100)]


@pytest.mark.parametrize("tavan", [0, 101, -5, "yuksek", 12.5, True])
def test_gecersiz_ses_tavani_reddedilir(tavan):
    with pytest.raises(ValueError, match="ses_tavani"):
        cast.CastSurucu({**CIHAZ, "ses_tavani": tavan}, {})


# --- durum ---

def test_durum_tel_uzerinde_referansla_birebir(monkeypatch):
    s, alici, _ = _kur(monkeypatch)
    # yalniz TV ile ortak alanlar: panel tanimadigi her alani karta yazar
    assert s.durum() == {"acik": True, "ses": 20, "sessiz": False}
    # baglan -> durum sor -> kapat; baska hicbir sey yazilmaz
    assert alici.ham == (REFERANS["BAGLAN"] + REFERANS["DURUM_SOR"]
                         + REFERANS["KAPAT"])
    assert alici.kapandi


def test_durum_sessizde_ve_uygulama(monkeypatch):
    s, _, _ = _kur(monkeypatch, SahteAlici(seviye=0.07, sessiz=True,
                                           uygulamalar=[SPOTIFY]))
    d = s.durum()
    assert (d["ses"], d["sessiz"], d["uygulama"]) == (7, True, "Spotify")


def test_durum_bos_ekran_uygulama_sayilmaz(monkeypatch):
    s, _, _ = _kur(monkeypatch, SahteAlici(uygulamalar=[BOS_EKRAN]))
    assert "uygulama" not in s.durum()


def test_durum_beklemedeyse_acik_degil(monkeypatch):
    s, _, _ = _kur(monkeypatch, SahteAlici(ek_durum={"isStandBy": True}))
    d = s.durum()
    assert d == {"acik": False, "ses": 20, "sessiz": False}


def test_ham_durum_teshis_icin_alicinin_bildirdigini_verir(monkeypatch):
    s, alici, _ = _kur(monkeypatch, SahteAlici(denetim="attenuation",
                                               uygulamalar=[SPOTIFY]))
    ham = s._ham_durum()
    assert ham["volume"] == {"controlType": "attenuation", "muted": False,
                             "stepInterval": 0.01, "level": 0.2}
    assert ham["isActiveInput"] is True
    assert ham["applications"][0]["displayName"] == "Spotify"
    assert alici.turler() == ["CONNECT", "GET_STATUS", "CLOSE"]  # yalniz okur
    # eylem degil: panelde dugme olmaz, disaridan cagrilamaz
    assert "_ham_durum" not in [e["ad"] for e in surucu.eylem_listesi(s)]
    with pytest.raises(KeyError):
        s.eylem("_ham_durum")


def test_durum_ulasilamayan_soundbar_hata_degil(monkeypatch):
    # TV gibi: kapali/agda olmayan cihaz ariza degil, "acik degil"dir
    # (kapali soundbar ile yanlis adres ayirt edilemez: cevap yok denir)
    s, _, _ = _kur(monkeypatch, ulasilmaz=True)
    assert s.durum() == {"acik": False, "ulasiliyor": False}


def test_durum_ses_bildirilmezse_uydurmaz(monkeypatch):
    s, _, _ = _kur(monkeypatch, SahteAlici(seviye=None))
    assert s.durum()["ses"] is None


@pytest.mark.parametrize("seviye,beklenen", [
    (0.0, 0), (1.0, 100), (0.2, 20), (0.149999, 15), (0.07, 7),
    (0.29, 29), (0.57, 57), (1.7, 100), (-0.2, 0)])
def test_seviye_yuzdeye_yuvarlanir(monkeypatch, seviye, beklenen):
    s, _, _ = _kur(monkeypatch, SahteAlici(seviye=seviye))
    assert s.durum()["ses"] == beklenen


# --- ses ---

def test_ses_tel_uzerinde_referansla_birebir(monkeypatch):
    s, alici, _ = _kur(monkeypatch)
    s.ses(15)
    # once durum okunur (sabit ses denetimi), sonra SET_VOLUME level 0.15
    assert alici.ham == (REFERANS["BAGLAN"] + REFERANS["DURUM_SOR"]
                         + REFERANS["SES_AYARLA"] + REFERANS["KAPAT"])
    assert alici.seviye == 0.15


def test_ses_sinirlanir(monkeypatch):
    s, alici, _ = _kur(monkeypatch)
    s.ses(150)
    s.ses(-3)
    s.ses("17")
    ayarlar = [i["volume"] for i in alici.alici_istekleri()
               if i["type"] == "SET_VOLUME"]
    assert ayarlar == [{"level": 1.0}, {"level": 0.0}, {"level": 0.17}]


def test_ses_sayi_degilse_hicbir_sey_yollanmaz(monkeypatch):
    s, alici, acilanlar = _kur(monkeypatch)
    with pytest.raises(ValueError):
        s.ses("yuksek")
    assert acilanlar == [] and alici.ham == b""


def test_ses_kis_ve_yukselt_adim(monkeypatch):
    s, alici, _ = _kur(monkeypatch, SahteAlici(seviye=0.2))
    s.ses_kis()
    assert alici.seviye == 0.15
    s.ses_yukselt()
    s.ses_yukselt()
    assert alici.seviye == 0.25
    assert cast.SES_ADIMI == 5


def test_ses_kis_tek_baglantida_oku_sonra_ayarla(monkeypatch):
    s, alici, acilanlar = _kur(monkeypatch, SahteAlici(seviye=0.2))
    s.ses_kis()
    assert len(acilanlar) == 1
    assert alici.turler() == ["CONNECT", "GET_STATUS", "SET_VOLUME", "CLOSE"]
    assert [i["requestId"] for i in alici.alici_istekleri()] == [1, 2]


def test_ses_kis_sifirin_altina_inmez_yukselt_yuzu_asmaz(monkeypatch):
    s, alici, _ = _kur(monkeypatch, SahteAlici(seviye=0.03))
    s.ses_kis()
    assert alici.seviye == 0.0
    s2, alici2, _ = _kur(monkeypatch, SahteAlici(seviye=0.98))
    s2.ses_yukselt()
    assert alici2.seviye == 1.0


def test_zaten_sinirdaysa_bos_komut_yollanmaz(monkeypatch):
    s, alici, _ = _kur(monkeypatch, SahteAlici(seviye=0.0))
    s.ses_kis()
    assert alici.turler() == ["CONNECT", "GET_STATUS", "CLOSE"]


def test_ses_okunamazsa_tahmin_yurutmez(monkeypatch):
    # Bilinmeyen sesi "orta" saymak ses_kis'i sesi YUKSELTEN komuta cevirebilir.
    s, alici, _ = _kur(monkeypatch, SahteAlici(seviye=None))
    for eylem in (s.ses_kis, s.ses_yukselt):
        with pytest.raises(cast.CastHatasi, match="okunamadi"):
            eylem()
    assert "SET_VOLUME" not in alici.turler()


def test_sabit_sesli_alicida_anlasilir_hata(monkeypatch):
    # controlType "fixed": alici Cast'ten ses ayarina izin vermiyor
    s, alici, _ = _kur(monkeypatch, SahteAlici(denetim="fixed"))
    for eylem in (lambda: s.ses(10), s.ses_kis, s.ses_yukselt):
        with pytest.raises(cast.CastHatasi, match="sabit"):
            eylem()
    assert "SET_VOLUME" not in alici.turler()


def test_sessiz_ve_sesi_ac(monkeypatch):
    s, alici, _ = _kur(monkeypatch)
    s.sessiz()
    assert alici.sessiz is True
    s.sesi_ac()
    assert alici.sessiz is False
    assert [i["volume"] for i in alici.alici_istekleri()] == [
        {"muted": True}, {"muted": False}]
    assert alici.seviye == 0.2  # sessize almak seviyeye dokunmaz


# --- ses tavani (kayittaki istege bagli guvenlik siniri) ---

def test_tavan_mutlak_sesi_sinirlar(monkeypatch):
    s, alici, _ = _kur(monkeypatch, ses_tavani=40)
    s.ses(80)
    assert alici.seviye == 0.4


def test_tavan_yukseltmeyi_sinirlar(monkeypatch):
    s, alici, _ = _kur(monkeypatch, SahteAlici(seviye=0.38), ses_tavani=40)
    s.ses_yukselt()
    assert alici.seviye == 0.4
    s.ses_yukselt()   # tavanda: komut yollanmaz
    assert [i["type"] for i in alici.alici_istekleri()].count("SET_VOLUME") == 1


def test_kumandayla_tavan_asildiysa_yukselt_sesi_KISMAZ(monkeypatch):
    s, alici, _ = _kur(monkeypatch, SahteAlici(seviye=0.55), ses_tavani=40)
    s.ses_yukselt()
    assert alici.seviye == 0.55 and "SET_VOLUME" not in alici.turler()


def test_tavan_kismayi_etkilemez(monkeypatch):
    s, alici, _ = _kur(monkeypatch, SahteAlici(seviye=0.55), ses_tavani=40)
    s.ses_kis()
    assert alici.seviye == 0.5


def test_tavan_panel_surgusune_yansir(monkeypatch):
    s, _, _ = _kur(monkeypatch, ses_tavani=40)
    bilgi = panel_bilgi.eylem_bilgisi(s, surucu.eylem_listesi(s))
    assert bilgi["ses"]["tip"] == "aralik" and bilgi["ses"]["en_cok"] == 40
    tavansiz, _, _ = _kur(monkeypatch)
    bilgi = panel_bilgi.eylem_bilgisi(tavansiz, surucu.eylem_listesi(tavansiz))
    assert bilgi["ses"]["en_cok"] == 100


# --- durdur ---

def test_durdur_calisan_uygulamayi_oturum_kimligiyle_durdurur(monkeypatch):
    s, alici, _ = _kur(monkeypatch, SahteAlici(uygulamalar=[SPOTIFY]))
    s.durdur()
    assert alici.alici_istekleri()[-1] == {
        "type": "STOP", "sessionId": "oturum-1", "requestId": 2}
    assert alici.uygulamalar == []


@pytest.mark.parametrize("uygulamalar", [[], [BOS_EKRAN]])
def test_durdur_calisan_bir_sey_yoksa_komut_yollamaz(monkeypatch, uygulamalar):
    s, alici, _ = _kur(monkeypatch, SahteAlici(uygulamalar=uygulamalar))
    s.durdur()
    assert alici.turler() == ["CONNECT", "GET_STATUS", "CLOSE"]


# --- ac / kapat: Cast'te yok ---

def test_ac_kapat_eylem_listesinde_yok_ve_bilinmeyen_eylem(monkeypatch):
    # Cast aliciyi acip kapatamaz. Sunucu KeyError'u "bunu yapamiyor" diye
    # soyler (NotImplementedError "cevap vermedi" olurdu: yaniltici) ve
    # panel calismayan Ac/Kapat dugmeleri cizmez.
    s, alici, acilanlar = _kur(monkeypatch)
    adlar = [e["ad"] for e in surucu.eylem_listesi(s)]
    assert adlar == ["durdur", "durum", "ses", "ses_kis", "ses_yukselt",
                     "sesi_ac", "sessiz"]
    for ad in ("ac", "kapat"):
        with pytest.raises(KeyError):
            s.eylem(ad)
    assert acilanlar == []


def test_hicbir_eylem_uygulama_baslatmaz(monkeypatch):
    # LAUNCH soundbar'da ses cikartabilir; surucu onu hic yollamaz.
    s, alici, _ = _kur(monkeypatch, SahteAlici(uygulamalar=[SPOTIFY]))
    for e in surucu.eylem_listesi(s):
        s.eylem(e["ad"], 10 if e["deger"] else None)
    s.saglik()
    assert "LAUNCH" not in alici.turler()
    assert {ns for ns, _ in alici.gelenler} == {NS_BAGLANTI, NS_ALICI}


def test_eylem_sozlesmesi_metinle_calisir(monkeypatch):
    s, alici, _ = _kur(monkeypatch)
    s.eylem("ses", 9)
    s.eylem("sessiz")
    assert (alici.seviye, alici.sessiz) == (0.09, True)
    assert s.eylem("durum")["ses"] == 9


# --- oturum mantigi ---

def test_ping_pong_ile_yanitlanir_ilgisiz_mesajlar_atlanir(monkeypatch):
    araya = [
        _alicidan(NS_KALP, {"type": "PING"}),
        # baska bir gonderenin tetikledigi yayin (requestId 0)
        _alicidan(NS_ALICI, {"requestId": 0, "type": "RECEIVER_STATUS",
                             "status": {"volume": {"level": 0.99}}}),
        _alicidan(NS_MEDYA, {"type": "MEDIA_STATUS", "status": []}),
        # JSON olmayan yuk
        _alicidan(NS_ALICI, "json degil"),
    ]
    s, alici, _ = _kur(monkeypatch, SahteAlici(araya=araya))
    assert s.durum()["ses"] == 20      # 99 degil: kendi isteginin yaniti
    assert alici.ham == (REFERANS["BAGLAN"] + REFERANS["DURUM_SOR"]
                         + REFERANS["PONG"] + REFERANS["KAPAT"])


@pytest.mark.parametrize("parca", [1, 3, 7])
def test_parca_parca_gelen_yanit_birlestirilir(monkeypatch, parca):
    s, _, _ = _kur(monkeypatch, SahteAlici(
        parca=parca, uygulamalar=[SPOTIFY],
        araya=[_alicidan(NS_KALP, {"type": "PING"})]))
    assert s.durum()["uygulama"] == "Spotify"


def test_alici_istegi_reddederse_nedeniyle_hata(monkeypatch):
    s, alici, _ = _kur(monkeypatch, SahteAlici(mod="reddet"))
    with pytest.raises(cast.CastHatasi, match="INVALID_COMMAND"):
        s.sessiz()
    assert alici.kapandi


def test_alici_baglantiyi_kapatirsa_hata(monkeypatch):
    s, alici, _ = _kur(monkeypatch, SahteAlici(mod="kapat"))
    with pytest.raises(cast.CastHatasi, match="kapatti"):
        s.durum()
    assert alici.kapandi


def test_yanit_gelmezse_zamanasimi_hatasi_ve_akis_kapanir(monkeypatch):
    s, alici, _ = _kur(monkeypatch, SahteAlici(mod="sus"))
    with pytest.raises(cast.CastHatasi, match="yanit vermedi"):
        s.ses_kis()
    assert alici.kapandi
    assert "SET_VOLUME" not in alici.turler()
    # her okuma oncesi kalan sure sokete yazilir, hicbiri sinirsiz degil
    assert alici.zamanasimlari and all(
        z is not None and 0 < z <= cast.ISTEK_ZAMANASIMI_SN
        for z in alici.zamanasimlari)


def test_baglanti_koparsa_hata(monkeypatch):
    s, alici, _ = _kur(monkeypatch, SahteAlici(mod="kop"))
    with pytest.raises(cast.CastHatasi, match="koptu"):
        s.durum()


def test_bozuk_cerceve_boyu_hata(monkeypatch):
    s, alici, _ = _kur(monkeypatch, SahteAlici(mod="cop"))
    with pytest.raises(cast.CastHatasi, match="cerceve"):
        s.durum()


def test_bitmeyen_ping_yagmuru_toplam_sureyi_asamaz():
    # Sure siniri okuma basina degil ISTEK basinadir: surekli bir seyler
    # yollayan (ama yanit vermeyen) alici bizi sonsuza dek tutamaz.
    class Yagmur(SahteAlici):
        def recv(self, adet):
            self._cikis = self._cikis or _alicidan(NS_KALP, {"type": "PING"})
            return super().recv(adet)

    zaman = [0.0]

    def saat():
        zaman[0] += 0.25
        return zaman[0]

    alici = Yagmur(mod="sus")
    kanal = cast.CastKanal(alici, zamanasimi=5.0, saat=saat)
    kanal.baglan()
    with pytest.raises(cast.CastHatasi, match="yanit vermedi"):
        kanal.istek({"type": "GET_STATUS"})
    assert 0 < alici.turler().count("PONG") < 40


def test_hata_metni_anlasilir_ve_turkce(monkeypatch):
    s, _, _ = _kur(monkeypatch, SahteAlici(mod="sus"))
    with pytest.raises(cast.CastHatasi) as bilgi:
        s.durum()
    assert "soundbar" in str(bilgi.value).lower()


# --- saglik ---

def test_saglik_ulasilan_soundbar(monkeypatch):
    s, alici, _ = _kur(monkeypatch)
    assert s.saglik() is None
    assert alici.turler() == ["CONNECT", "GET_STATUS", "CLOSE"]


def test_saglik_kapali_soundbar_ariza_sayilmaz(monkeypatch):
    # Yoksa soundbar her kapandiginda (gece!) telefona bildirim giderdi.
    s, _, _ = _kur(monkeypatch, ulasilmaz=True)
    assert s.saglik() == surucu.KAPALI


def test_saglik_yanit_vermeyen_soundbar_arizadir(monkeypatch):
    s, _, _ = _kur(monkeypatch, SahteAlici(mod="sus"))
    with pytest.raises(cast.CastHatasi):
        s.saglik()
