"""Adres onarimi: adresi degisen cihazi agda KIMLIGINDEN bulur, kaydi ona
cevirir.

Neden: modem sifirlaninca / elektrik gidip gelince cihazlar baska IP
alabiliyor (adresler modemde henuz sabit degil). Kayittaki adres bosa
duser, ya da — daha sinsi — o adreste artik BASKA bir cihaz cevap verir
(iki WiZ ampulun adres degistirmesi: saglik yesil, komut yanlis lambaya).

Degismez kural: bir kayit yalniz KIMLIGI BIREBIR TUTAN cihaza cevrilir.
Tur, ad, model, "ayni marka" ile tahmin YOK. Emin degilse hicbir sey
degistirmez ve nedenini soyler.

Kimlik (marka basina — Strateji siniflari):
  wiz            MAC: ampul getPilot yanitinda kendi MAC'ini soyler
  yeelight       SSDP "id" (cihaz sagliktayken ogrenilir) + kayittaki MAC
  hue            kopru kimligi (anahtarsiz ayar ucu); surucu ayrica
                 sertifikadaki adi denetler, anahtar yanlis kopruye gitmez
  cast           bilgi ucundaki ssdp_udn / mac_address (sagliktayken
                 ogrenilir) + ogrenilen MAC
  samsung_klima  TLS sertifikasinin parmak izi (yalniz el sikismasi)
  miio           selam yanitindaki cihaz kimligi (sagliktayken ogrenilir)
  webos          MAC (kayitta); protokol kimligi yok
  homeconnect_yerel  MAC (kayitta); protokol kimligi anahtarsiz okunamaz,
                 yoklama yalniz 443 kapisi
  + her cihaz icin MAC: isletim sisteminin komsu tablosundan (ev/ag.py)

Bir adaya "bu o cihaz" denmesi icin (karsilastir):
  - cihaz o adreste KENDI protokolunde cevap vermeli, VE
  - protokol kimligi biliniyor ve goruluyorsa birebir ayni olmali; yoksa
    komsu tablosundaki MAC kayittaki MAC'lerden biri olmali.
  Protokol kimligi tutmuyorsa MAC'e bakilmaz (celiski). Hicbiri
  dogrulanamiyorsa aday KABUL EDILMEZ. Tek aday tutmali: iki aday tutarsa
  (ayni sertifikayi sunan iki klima gibi) hicbir sey degismez.

Arama sirasi (hepsi bu makinenin /24'unde; ev/ag.py):
  1. markanin kendi kesfi — tek yayin paketi (WiZ, Yeelight SSDP, Hue/Cast
     mDNS, webOS SSDP, miIO selami);
  2. komsu tablosunda kayitli MAC'i tasiyan adresler (yalniz ipucu);
  3. bunlar sonuc vermezse /24 supurmesi (arka planda en sik 10 dakikada
     bir) + tablo yeniden okunur; klima icin ayrica 8888 kapisi acik
     adresler yoklanir (baska kesif yolu yok).
  Her aday, gecilmeden once kendi adresinde yoklanir; gecildikten sonra
  surucunun saglik()'i kosar, tutmazsa adres GERI ALINIR.

Ne zaman calisir:
  - cihaz surucusu hata veriyorsa (ust uste ARAMA_VURUSU kez), sonra
    seyrelen araliklarla (ARAMA_ARALIKLARI_SN);
  - "sessiz" suruculerde (webos, cast: kapaliyken saglik() hata vermez) her
    turda adres yoklanir — kapali TV ariza sayilmaz ama tasinmis TV bulunur;
  - saglikli cihazin kimligi DOGRULAMA_ARALIGI_SN'de bir yeniden sinanir
    (adres degis tokusunu yakalamak icin);
  - elle baslatilan turda (zorla=True) beklemeden, hepsi.

Kimlik ogrenme: kayitta kimligi olmayan cihazin kimligi, cihaz kayitli
adresinde SAGLIKLIYKEN bir kez ogrenilir ve bir daha kendiliginden
degistirilmez. Ilk ogrenme "o an o adreste duran cihaz kayitli cihazdir"
varsayimina dayanir; o yuzden adresler dogruyken bir kez calistirilmali
(python -m ev.arac.onar --uygula).

Kalicilik: yeni adres ve ogrenilen kimlikler ev/ogrenilen.json'a yazilir
(kayit.Ogrenilen); cihazlar.json'a dokunulmaz. Calisan surucu icin gecis
aninda etkilidir: suruculer adresi her istekte kayit sozlugunden okur ve o
sozluk burada yerinde degistirilir.

Bu modul cihaza durum degistiren hicbir komut yollamaz; token/anahtar
yalniz surucunun kendi saglik()'i icinde, kimligi tutan adrese gider.

Ev agi denetimi (ev/evagi.py; Onarici(ev_agi=...)): bu makinenin EV aginda
oldugu dogrulanmadikca yukaridakilerin HICBIRI yapilmaz. Karar her turun
basinda, ilk pakettten once verilir:
  evde                 her sey (yukaridaki gibi)
  evde degil / emin    yerel cihazlara hicbir sey gitmez — saglik() da
  degil                (token baskasinin cihazina gitmesin); sonuc AG_YOK,
                       vurus sayilmaz. Bulut cihazlari yoklanir.
  henuz taninmadi      ayni; ek olarak arada bir (TANIMA_ARALIKLARI_SN)
                       kayitli adreslere yalniz SIRSIZ kimlik yoklamasi
                       gider. Kimligi kayitli yerel cihazlarin cogunlugu
                       (tanima_esigi) kayitli adresinde birebir dogrulanirsa
                       ag gecidi "ev" diye kaydedilir ve tur olagan surer.
Kimlik ogrenme (yukarida) da yalniz ev agi dogrulanmisken yapilir: yabanci
agda kayitli adreste duran baskasinin cihazi "bizimki" diye ogrenilmesin.
ev_agi verilmezse (testler) denetim yoktur.
"""
import collections
import sys
import threading
import time
import traceback

from ev import ag as ag_, evagi, kayit
from ev import surucu as surucu_
from ev.arac import kesfet
from ev.suruculer import samsung_klima, yeelight

# Sonuc durumlari (API'de ve panelde aynen gorunur; README "Adres onarimi").
TAMAM = "tamam"                # adresinde cevap veriyor
ONARILDI = "onarildi"          # yeni adreste bulundu, adres degistirildi
BULUNDU = "bulundu"            # yeni adreste bulundu ama uygulanmadi (kuru)
KOPUK = "kopuk"                # cevap vermiyor, agda da bulunamadi
KAPALI = "kapali"              # sessiz surucu cevap vermiyor: kapali olabilir
KIMLIK_YOK = "kimlik_yok"      # cevap vermiyor, kimligi bilinmedigi icin aranamaz
BELIRSIZ = "belirsiz"          # birden cok aday tuttu; dokunulmadi
ARIZA = "ariza"                # agda, ama surucu hata veriyor (token vb.)
YANLIS_CIHAZ = "yanlis_cihaz"  # adreste baska cihaz cevap veriyor
AG_YOK = "ag_yok"              # bu makine ev agina bagli degil

ARAMA_VURUSU = 2                            # tek hickirikta ag taranmaz
ARAMA_ARALIKLARI_SN = (120, 300, 900, 1800)  # arama denemeleri arasi (seyrelir)
DOGRULAMA_ARALIGI_SN = 300                  # saglikli cihazin kimlik sinamasi
SURE_SINIRI_SN = 60                         # bir turun aramalari icin toplam
WEBOS_KAPILARI = (3001, 3000)               # webOS uzaktan kumanda (wss, ws)
HUE_KAPISI = 443
# Ev agi henuz taninmamisken kimlik sayimi denemeleri arasi (seyrelir).
TANIMA_ARALIKLARI_SN = (60, 300, 900, 1800)
EN_AZ_DOGRULAMA = 2                         # bu kadar cihaz dogrulanmadan olmaz


def tanima_esigi(toplam):
    """Ev agini tanimak icin kimligi birebir dogrulanmasi gereken cihaz
    sayisi: kimligi kayitli yerel cihazlarin yarisindan fazlasi, en az
    EN_AZ_DOGRULAMA. (7 cihaz -> 4; 2 cihaz -> 2; 1 cihaz -> 2 = olmaz,
    elle tanitilir.)"""
    return max(EN_AZ_DOGRULAMA, toplam // 2 + 1)

_ESLESTI, _CELISKI, _BILINMIYOR, _CEVAP_YOK = range(4)

Bilinen = collections.namedtuple("Bilinen", "kimlik maclar")
Gozlem = collections.namedtuple("Gozlem", "cevap kimlik mac")


def karsilastir(bilinen, gozlem):
    """Bir adreste gorulen, kayitli kimlikle ayni cihaz mi? (modul basligi)"""
    if not gozlem.cevap:
        return _CEVAP_YOK
    if bilinen.kimlik and gozlem.kimlik:
        return _ESLESTI if gozlem.kimlik == bilinen.kimlik else _CELISKI
    if bilinen.maclar and gozlem.mac:
        return _ESLESTI if gozlem.mac in bilinen.maclar else _CELISKI
    return _BILINMIYOR


# --- marka stratejileri ---

class Strateji:
    """Bir surucunun cihazlari icin kimlik bilgisi.

    ALAN    protokol kimliginin kayittaki alani (yoksa None: yalniz MAC)
    ETIKET  kimligin insan-okur adi
    SESSIZ  surucunun saglik()'i ulasilamayan cihazi hata saymiyor mu
            (kapali TV/soundbar ariza degil)
    """
    ALAN = None
    ETIKET = "MAC adresi"
    SESSIZ = False

    def sade(self, deger):
        """Kimligi karsilastirilabilir bicime cevirir; kimlik degilse None
        (bos, metin degil, ornek kayittan kalan yer tutucu "DOLDUR")."""
        if (not isinstance(deger, str) or not deger.strip()
                or kayit.yer_tutucu_mu(deger)):
            return None
        return deger.strip().lower()

    def yaz(self, kimlik):
        """Sade kimligin kayda yazilacak bicimi."""
        return kimlik

    def kayitli(self, cihaz):
        return self.sade(cihaz.get(self.ALAN)) if self.ALAN else None

    def yokla(self, cihaz, adres, ag):
        """Adresteki cihaz bu protokolde cevap veriyor mu ve kim?
        -> (cevap: bool, kimlik | None). Yalniz okur."""
        raise NotImplementedError

    def tara(self):
        """Markanin ucuz kesfi (tek yayin) -> [(adres, kimlik | None)];
        kimlik None = "aday, adresinde yoklanacak"."""
        return []

    def ipucu_maclar(self, cihaz):
        """Kimlik sayilmayan ama aday bulmaya yarayan MAC'ler."""
        return set()

    def kapi(self, cihaz):
        """Baska kesif yolu yoksa aranacak TCP kapisi (yoksa None)."""
        return None

    def ek_alanlar(self, cihaz, eski_adres):
        """Adres degisirken kayda eklenmesi gereken alanlar."""
        return {}


class WizStrateji(Strateji):
    ALAN = "mac"

    def sade(self, deger):
        return ag_.mac_sade(deger)

    def yaz(self, kimlik):
        return ag_.mac_yaz(kimlik)

    def yokla(self, cihaz, adres, ag):
        mac = kesfet.wiz_yokla(adres)
        return mac is not None, self.sade(mac)

    def tara(self):
        return [(c["adres"], self.sade(c.get("mac")))
                for c in kesfet.wiz_tara()]


class YeelightStrateji(Strateji):
    ALAN = "yeelight_id"
    ETIKET = "Yeelight kimliği"

    def yokla(self, cihaz, adres, ag):
        kimlik = kesfet.yeelight_yokla(adres)
        if kimlik is not None:
            return True, self.sade(kimlik)
        # SSDP sorusuna cevap vermeyen ampul: en azindan komut kapisi acik mi
        return ag.kapi_acik(adres, yeelight.PORT), None

    def tara(self):
        return [(c["adres"], self.sade(c.get("kimlik")))
                for c in kesfet.yeelight_ara()]


class HueStrateji(Strateji):
    ALAN = "kopru_kimligi"
    ETIKET = "köprü kimliği"

    def sade(self, deger):
        if not isinstance(deger, str) or kayit.yer_tutucu_mu(deger):
            return None
        return deger.replace(":", "").strip().lower() or None

    def yokla(self, cihaz, adres, ag):
        if not ag.kapi_acik(adres, HUE_KAPISI):
            return False, None      # kapali adreste uzun zaman asimi yok
        bilgi = kesfet.hue_yokla(adres)
        if not bilgi:
            return False, None
        return True, self.sade(bilgi.get("kopru_kimligi"))

    def tara(self):
        return [(c["adres"], self.sade(c.get("kopru_kimligi")))
                for c in kesfet.hue_tara()]

    def ipucu_maclar(self, cihaz):
        # Kopru kimligi, MAC'in ortasina "fffe" eklenmis halidir. Yalniz
        # aday bulmak icin; karar kopru kimliginin kendisiyle verilir.
        kimlik = self.kayitli(cihaz) or ""
        if len(kimlik) == 16 and kimlik[6:10] == "fffe":
            mac = ag_.mac_sade(kimlik[:6] + kimlik[10:])
            return {mac} if mac else set()
        return set()


class CastStrateji(Strateji):
    ALAN = "cast_kimligi"       # "alan:deger", orn. "ssdp_udn:1f2e..."
    ETIKET = "Cast kimliği"
    SESSIZ = True

    def sade(self, deger):
        deger = super().sade(deger)
        alan, ayrac, kimlik = (deger or "").partition(":")
        if not ayrac or not kimlik or alan not in kesfet.CAST_KIMLIK_ALANLARI:
            return None
        return deger

    def yokla(self, cihaz, adres, ag):
        if not ag.kapi_acik(adres, kesfet.CAST_BILGI_KAPISI):
            return False, None      # kapali soundbar: her turda kisa yoklama
        kimlikler = kesfet.cast_kimlikleri(adres)
        if kimlikler is None:
            return False, None
        kayitli = self.kayitli(cihaz)
        # Hangi alan ogrenildiyse hep o alanla karsilastirilir.
        alanlar = ([kayitli.split(":", 1)[0]] if kayitli
                   else kesfet.CAST_KIMLIK_ALANLARI)
        for alan in alanlar:
            if kimlikler.get(alan):
                return True, "%s:%s" % (alan, kimlikler[alan])
        return True, None

    def tara(self):
        return [(c["adres"], None) for c in kesfet.cast_tara()]


class WebosStrateji(Strateji):
    SESSIZ = True

    def yokla(self, cihaz, adres, ag):
        return any(ag.kapi_acik(adres, kapi) for kapi in WEBOS_KAPILARI), None

    def tara(self):
        return [(c["adres"], None) for c in kesfet.webos_tara()]


class SamsungKlimaStrateji(Strateji):
    ALAN = "parmak_izi"
    ETIKET = "sertifika parmak izi"

    def sade(self, deger):
        # ("DOLDUR" onaltilik suzgecten "dd" diye gecerdi: once elenir)
        if not isinstance(deger, str) or kayit.yer_tutucu_mu(deger):
            return None
        return samsung_klima._sade_iz(deger) or None

    def kapi(self, cihaz):
        try:
            return int(cihaz.get("port", samsung_klima.PORT))
        except (TypeError, ValueError):
            return samsung_klima.PORT

    def yokla(self, cihaz, adres, ag):
        kapi = self.kapi(cihaz)
        if not ag.kapi_acik(adres, kapi):
            return False, None
        try:
            iz = samsung_klima.parmak_izi_oku(
                adres, samsung_klima.sertifika_yolu(cihaz), kapi)
        except Exception:
            return True, None   # kapi acik ama parmak izi okunamadi
        return True, self.sade(iz)

    def ek_alanlar(self, cihaz, eski_adres):
        # Surucu token adini kayitta yoksa ADRESTEN turetir. Adres degisince
        # yeniden baslatmada yeni adresten turetilen ad gizli.json'da olmaz
        # ve servis acilmaz: eski ad kayda sabitlenir.
        if cihaz.get("token_adi"):
            return {}
        return {"token_adi": samsung_klima.token_adi(eski_adres)}


class HomeconnectYerelStrateji(Strateji):
    """Kahve makinesi (ev/suruculer/kahve_yerel.py): protokol kimligi
    TLS-PSK anahtari olmadan okunamaz (sunucunun ipucu her makinede ayni
    "HCCOM_Local_App") -> yalniz MAC. Yoklama yalniz 443 kapisi: anahtarli
    el sikisma burada YAPILMAZ (o, gecisten sonra surucunun saglik()'inda,
    kimligi MAC'le tutan adrese)."""

    def yokla(self, cihaz, adres, ag):
        try:
            kapi = int(cihaz.get("port", 443))
        except (TypeError, ValueError):
            kapi = 443
        return ag.kapi_acik(adres, kapi), None


class MiioStrateji(Strateji):
    ALAN = "miio_kimligi"
    ETIKET = "miIO cihaz kimliği"

    def yokla(self, cihaz, adres, ag):
        kimlik = kesfet.miio_yokla(adres)
        return kimlik is not None, self.sade(kimlik)

    def tara(self):
        return [(c["adres"], self.sade(c.get("kimlik")))
                for c in kesfet.miio_tara()]


_MIIO = MiioStrateji()
STRATEJILER = {
    "wiz": WizStrateji(), "yeelight": YeelightStrateji(),
    "hue": HueStrateji(), "cast": CastStrateji(), "webos": WebosStrateji(),
    "samsung_klima": SamsungKlimaStrateji(), "miio": _MIIO,
    # Dreame supurge ayni miIO tasimasini kullanir (ayni selam, ayni cihaz
    # kimligi; adresi her istekte kayittan okur). Ayni nesne: bir turda tek
    # kesif yayini ikisine de yeter.
    "dreame": _MIIO,
    # Xiaomi kamera: komutlar buluttan gider ama cihaz yerel agda miIO
    # selamina cevap verir (tek adrese selam: kimlik dondu) —
    # adresi degisirse ayni kimlikle bulunur. Yayin kesfine cevabi denenmedi.
    "xiaomi_kamera": _MIIO,
    "homeconnect_yerel": HomeconnectYerelStrateji(),
}


# --- motor ---

def _saglik(surucu):
    """Surucunun saglik()'ini kosar -> (hata | None, kapali). kapali: sessiz
    surucu (webos, cast) cevap alamadi ama hata saymadi (surucu.KAPALI)."""
    if surucu is None:
        return None, False
    try:
        sonuc = surucu.saglik()
    except Exception as hata:
        return hata, False
    return None, sonuc == surucu_.KAPALI


def _yalniz_saglik(hata, kapali, kopuk_mesaji):
    """Kimligi sinanamayan cihazin sonucu, yalniz saglik()'ten."""
    if hata is not None:
        return _sonuc(KOPUK, kopuk_mesaji, hata=hata, cevap=False)
    if kapali:
        return _sonuc(KAPALI, "cevap vermiyor — kapalı olabilir",
                      cevap=False)
    return _sonuc(TAMAM, "cevap veriyor", cevap=True)


class _Kosu:
    """Tek turun paylasilan durumu: kesif sonuclari bir kez toplanir (iki
    WiZ ampul icin tek yayin), supurme en cok bir kez yapilir."""

    def __init__(self, ag, zorla, uygula, saat, evde=True, ev_mesaji=None,
                 ogrenme=True):
        self.ag, self.zorla, self.uygula = ag, zorla, uygula
        # evde: yerel cihazlara dokunulabilir mi; ogrenme: ilk kez gorulen
        # kimlik kaydedilebilir mi (yalniz ev agi dogrulanmisken)
        self.evde, self.ev_mesaji, self.ogrenme = evde, ev_mesaji, ogrenme
        self._saat = saat
        self._son = saat() + SURE_SINIRI_SN
        self._kesifler, self._kapilar, self._supuruldu = {}, {}, False

    def sure_doldu(self):
        return self._saat() >= self._son

    def kesif(self, strateji):
        if self.ag.izin != ag_.IZIN_TAM:
            return []           # ev agi dogrulanmadi: yayin yok
        if strateji not in self._kesifler:
            try:
                bulunan = list(strateji.tara())
            except Exception:
                bulunan = []
            self._kesifler[strateji] = bulunan
        return self._kesifler[strateji]

    def supur(self):
        if not self._supuruldu:
            self._supuruldu = True
            self.ag.supur(zorla=self.zorla)

    def kapisi_aciklar(self, kapi):
        if kapi not in self._kapilar:
            # Supurmeden sonra tabloda gorunen adresler yeter; tablo
            # okunamiyorsa (arp yok) /24'un tamami denenir.
            self._kapilar[kapi] = self.ag.kapisi_aciklar(
                kapi, self.ag.canli() or None)
        return self._kapilar[kapi]


class Onarici:
    """Cihazlari yoklar, adresi degiseni kimliginden bulup kaydi cevirir.

    cihazlar / suruculer: sunucunun kullandigi AYNI sozlukler (kayit yerinde
    degistirilir). kalici: kayit.Ogrenilen (None: yalniz bellekte).
    degisince(kimlik): adres degisince cagrilir (sunucu durum onbellegini
    atar). ag / stratejiler: testler sahtelerini verir.
    ev_agi: evagi.EvAgi (AYNI ag nesnesiyle kurulmus) — verilirse bu makine
    ev aginda oldugu dogrulanmadikca yerel cihazlara hicbir sey gitmez
    (modul basligi); None: denetim yok.
    """

    def __init__(self, cihazlar, suruculer, ag=None, kalici=None,
                 stratejiler=None, degisince=None, saat=time.monotonic,
                 ev_agi=None):
        self._cihazlar, self._suruculer = cihazlar, suruculer
        self._ag = ag or ag_.Ag()
        self._ev_agi = ev_agi
        self._tanima = {"deneme": 0, "sonraki": 0.0}
        self._kalici = kalici
        self._stratejiler = (STRATEJILER if stratejiler is None
                             else stratejiler)
        self._degisince = degisince
        self._saat = saat
        self._kilit = threading.Lock()
        self._izler = {}
        self._eski_adresler = set()

    # --- disariya ---

    def kos(self, kimlikler=None, zorla=False, uygula=True, evde_say=False):
        """Verilen (yoksa tum) cihazlari yoklar -> {kimlik: sonuc}.

        zorla     beklemeleri atlar: her cihazin kimligi sinanir, ulasilamayan
                  hemen aranir (elle baslatilan tur)
        uygula    False: hicbir sey degismez, yazilmaz ("bulundu" der)
        evde_say  ev agi denetimini BU TUR icin atlar (komut satirinda acik
                  istekle); ilk kez gorulen kimlik yine de ogrenilmez

        sonuc: {"durum", "mesaj", "hata" (surucu hatasinin metni | None),
        "istisna", "cevap" (bool | None), "eski_adres", "yeni_adres",
        "ogrenilen": [alan...], "onarilabilir", "kimlik_turu", "kimlik_var",
        "kalici" (bool | None)}
        """
        with self._kilit:
            self._ag.yenile()
            evde, mesaj, dogrulandi = self._ev_karari(zorla, uygula, evde_say)
            self._ag.izin = ag_.IZIN_TAM if evde else ag_.IZIN_YOK
            kosu = _Kosu(self._ag, zorla, uygula, self._saat, evde=evde,
                         ev_mesaji=mesaj, ogrenme=dogrulandi)
            hedef = list(self._suruculer) if kimlikler is None else kimlikler
            return {kimlik: self._guvenli_tek(kimlik, kosu)
                    for kimlik in hedef}

    def eski_adresler(self):
        """Bu surecte terk edilen adresler (sunucu bunlari da hata
        metinlerinden ayiklar)."""
        return set(self._eski_adresler)

    # --- ev agi ---

    def ev_agi_durumu(self):
        """Son ev agi denetiminin ozeti (API): {"evde", "durum", "mesaj",
        "zaman"}; denetim yoksa None."""
        return None if self._ev_agi is None else self._ev_agi.ozet()

    def ev_agi_denetle(self):
        """Ev agi denetiminin SU ANKI sonucu (evagi.Durum; 10 sn yeniden
        kullanilir) ya da None (denetim yok). Sunucunun komut / istemci
        kapisi icin: tur kilidini ALMAZ — suren bir tur (bir dakikayi
        bulabilir) istekleri bekletmez. Turlarla ayni cagri (durt acik):
        ayri bir "yalniz oku" sonucu onbellege girip turu yaniltmasin."""
        return None if self._ev_agi is None else self._ev_agi.denetle()

    def ev_agi_sayimi(self, ara=False):
        """Kimligi kayitli yerel cihazlardan kaci kimligiyle dogrulaniyor?
        (komut satiri: --ev-agi-ogren). ara=False: yalniz kayitli adreslere
        sirsiz kimlik yoklamasi. ara=True: dogrulanamayanlar agda BIR KEZ
        aranir (kesif yayini + supurme) — yalniz acik istekle.
        -> {"toplam", "gereken", "dogrulanan": [kimlik], "bulunan":
        [kimlik], "yeter": bool}"""
        with self._kilit:
            self._ag.yenile()
            return self._sayim(ara)

    def _kimlikliler(self):
        """Kimligi (protokol kimligi ya da MAC) kayitli yerel cihazlar:
        [(kimlik, cihaz, strateji, bilinen)]."""
        liste = []
        for kimlik, cihaz in self._cihazlar.items():
            strateji = self._stratejiler.get(cihaz.get("surucu"))
            if strateji is None or not ag_.ipv4_mu(cihaz.get("adres")):
                continue
            bilinen = self._bilinen(cihaz, strateji)
            if bilinen.kimlik or bilinen.maclar:
                liste.append((kimlik, cihaz, strateji, bilinen))
        return liste

    def _sayim(self, ara=False):
        liste = self._kimlikliler()
        gereken = tanima_esigi(len(liste))
        dogrulanan, bulunan = [], []
        onceki = self._ag.izin
        try:
            self._ag.izin = ag_.IZIN_YOKLAMA
            for kimlik, cihaz, strateji, bilinen in liste:
                gozlem = self._bak(cihaz, strateji, cihaz["adres"], bilinen)
                if karsilastir(bilinen, gozlem) == _ESLESTI:
                    dogrulanan.append(kimlik)
            if ara and len(dogrulanan) < gereken:
                self._ag.izin = ag_.IZIN_TAM
                kosu = _Kosu(self._ag, True, False, self._saat)
                for kimlik, cihaz, strateji, bilinen in liste:
                    if kimlik in dogrulanan:
                        continue
                    if len(self._ara(cihaz, strateji, bilinen,
                                     cihaz["adres"], kosu)) == 1:
                        bulunan.append(kimlik)
        finally:
            self._ag.izin = onceki
        return {"toplam": len(liste), "gereken": gereken,
                "dogrulanan": dogrulanan, "bulunan": bulunan,
                "yeter": len(dogrulanan) + len(bulunan) >= gereken}

    def _ev_karari(self, zorla, uygula, evde_say):
        """Turun basinda: (yerel cihazlara dokunulabilir mi, degilse neden,
        ev agi dogrulandi mi). Ev agi hic taninmamissa arada bir kimlik
        sayimi yapar; cogunluk tutarsa ag gecidini kaydeder."""
        if self._ev_agi is None:
            return True, None, True
        durum = self._ev_agi.denetle(taze=zorla)
        if (durum.kod == evagi.OGRENILMEDI and uygula and not evde_say
                and None not in self._ev_agi.gorulen()):
            # (ag gecidi / MAC'i okunamiyorsa — VPN tuneli — kaydedilecek
            # bir sey yok: kimlik sayimi icin de paket cikarilmaz)
            simdi = self._saat()
            if zorla or simdi >= self._tanima["sonraki"]:
                deneme = self._tanima["deneme"]
                self._tanima = {
                    "deneme": deneme + 1,
                    "sonraki": simdi + TANIMA_ARALIKLARI_SN[
                        min(deneme, len(TANIMA_ARALIKLARI_SN) - 1)]}
                sayim = self._sayim()
                if sayim["yeter"]:
                    oldu, neden = self._ev_agi.ogren()
                    print("onarim: ev agi %s (%d/%d cihaz kimligiyle "
                          "dogrulandi)%s"
                          % ("tanindi" if oldu else "TANINAMADI",
                             len(sayim["dogrulanan"]), sayim["toplam"],
                             "" if oldu else " — " + neden), file=sys.stderr)
                    if oldu:
                        self._tanima = {"deneme": 0, "sonraki": 0.0}
                        durum = self._ev_agi.denetle(taze=True)
        dogrulandi = durum.kod == evagi.EVDE
        if evde_say:
            return True, None, dogrulandi
        return dogrulandi, durum.mesaj, dogrulandi

    def kimlik_bilgisi(self, kimlik):
        """Cihazin bilinen kimlikleri: [(etiket, deger)] — komut satiri araci
        icin (HTTP'ye cikmaz)."""
        cihaz = self._cihazlar.get(kimlik) or {}
        strateji = self._stratejiler.get(cihaz.get("surucu"))
        if strateji is None:
            return []
        bilgi = []
        if strateji.ALAN and strateji.kayitli(cihaz):
            bilgi.append((strateji.ETIKET, str(cihaz[strateji.ALAN])))
        for alan, etiket in (("mac", "MAC adresi"),
                             ("ag_mac", "MAC adresi (öğrenilen)")):
            if alan != strateji.ALAN and ag_.mac_kumesi(cihaz.get(alan)):
                deger = cihaz[alan]
                bilgi.append((etiket, deger if isinstance(deger, str)
                              else ", ".join(deger)))
        return bilgi

    # --- tek cihaz ---

    def _guvenli_tek(self, kimlik, kosu):
        try:
            return self._tek(kimlik, kosu)
        except Exception:
            # Onarimdaki bir hata saglik takibini dusurmesin: duz yoklamaya
            # dusulur, ayrinti sunucunun terminaline.
            traceback.print_exc(file=sys.stderr)
            if self._disarida(kimlik, kosu):
                return _sonuc(AG_YOK, kosu.ev_mesaji or "ev ağında değil")
            return _yalniz_saglik(*_saglik(self._suruculer.get(kimlik)),
                                  "cevap vermiyor")

    def _disarida(self, kimlik, kosu):
        """Ev agi dogrulanmadi ve bu cihaz yerel: dokunulmaz. Yerel =
        kaydinda bir `adres` var (IPv4 olmasa da — ad, "ip:kapi": emin
        degilsek kapali taraf); bulut cihazlarinin adresi yoktur."""
        return not kosu.evde and ag_.yerel_cihaz(self._cihazlar.get(kimlik))

    def _bilinen(self, cihaz, strateji):
        return Bilinen(strateji.kayitli(cihaz),
                       ag_.mac_kumesi(cihaz.get("mac"))
                       | ag_.mac_kumesi(cihaz.get("ag_mac")))

    def _bak(self, cihaz, strateji, adres, bilinen):
        """Adreste ne var? Yalniz /24'umuzdeki adres yoklanir."""
        if not self._ag.icinde(adres):
            return Gozlem(False, None, None)
        try:
            cevap, kimlik = strateji.yokla(cihaz, adres, self._ag)
        except Exception:
            cevap, kimlik = False, None
        mac = None
        if cevap and (not (bilinen.kimlik and kimlik) or not bilinen.maclar):
            # Az once konusuldu: komsu tablosundaki kayit taze.
            mac = self._ag.mac_bul(adres)
        return Gozlem(bool(cevap), kimlik, mac)

    def _tek(self, kimlik, kosu):
        cihaz = self._cihazlar.get(kimlik) or {}
        surucu = self._suruculer.get(kimlik)
        strateji = self._stratejiler.get(cihaz.get("surucu"))
        adres = cihaz.get("adres")
        if self._disarida(kimlik, kosu):
            # Ilk paketten ONCE: saglik() da gitmez (token baskasinin
            # cihazina yollanmasin). Vurus sayilmaz (saglik.py: ag_yok).
            return _sonuc(
                AG_YOK, "%s; cihaz yoklanmadı" % (kosu.ev_mesaji
                                                  or "ev ağında değil"),
                strateji=strateji,
                bilinen=self._bilinen(cihaz, strateji) if strateji else None)
        hata, kapali = _saglik(surucu)
        if strateji is None or not ag_.ipv4_mu(adres):
            # Bulut cihazi / agda aranamayan surucu: yalniz saglik.
            return _yalniz_saglik(hata, kapali,
                                  "cevap vermiyor (bu cihaz ağda aranamaz)")
        ortak = {"strateji": strateji}
        iz = self._izler.setdefault(kimlik, {
            "ardisik": 0, "deneme": 0, "sonraki_arama": 0.0,
            "dogrulama": 0.0})
        simdi = self._saat()
        if not (kosu.zorla or hata is not None or strateji.SESSIZ
                or simdi >= iz["dogrulama"]):
            # saglikli ve kimligi az once sinandi: fazladan trafik yok
            return _sonuc(TAMAM, "cevap veriyor", cevap=True,
                          bilinen=self._bilinen(cihaz, strateji), **ortak)
        bilinen = self._bilinen(cihaz, strateji)
        ortak["bilinen"] = bilinen
        if self._ag.benim is None:
            if hata is None and not strateji.SESSIZ:
                return _sonuc(TAMAM, "cevap veriyor", cevap=True, **ortak)
            return _sonuc(AG_YOK, "bu bilgisayar ev ağına bağlı değil; "
                          "cihaz yoklanamadı", hata=hata, **ortak)
        gozlem = self._bak(cihaz, strateji, adres, bilinen)
        uyum = karsilastir(bilinen, gozlem)
        # Surucu calisiyor ama kimlik yoklamasi cevapsiz (yoklama ucu bu
        # cihazda yok): cihaz yerindedir, yalniz kimligi sinanamadi.
        yerinde = uyum in (_ESLESTI, _BILINMIYOR) or (
            uyum == _CEVAP_YOK and hata is None and not strateji.SESSIZ)
        if yerinde:
            iz.update(ardisik=0, deneme=0, sonraki_arama=0.0,
                      dogrulama=simdi + DOGRULAMA_ARALIGI_SN)
            ogrenilen = []
            hic_bilinmiyor = not bilinen.kimlik and not bilinen.maclar
            if uyum == _ESLESTI or (uyum == _BILINMIYOR and hata is None
                                    and hic_bilinmiyor):
                ogrenilen = self._ogren(kimlik, cihaz, strateji, bilinen,
                                        gozlem, kosu)
                ortak["bilinen"] = self._bilinen(cihaz, strateji)
            if hata is not None:
                return _sonuc(ARIZA, "ağda ama sürücü hata veriyor",
                              hata=hata, cevap=True, ogrenilen=ogrenilen,
                              **ortak)
            mesaj = ("cevap veriyor, kimliği doğrulandı" if uyum == _ESLESTI
                     else "cevap veriyor (kimliği doğrulanamadı)")
            return _sonuc(TAMAM, mesaj, cevap=True, ogrenilen=ogrenilen,
                          **ortak)

        # --- adresinde degil: cevap yok ya da orada baska bir cihaz var ---
        iz["ardisik"] += 1
        iz["dogrulama"] = 0.0
        if uyum == _CELISKI:
            durum = YANLIS_CIHAZ if hata is None else KOPUK
            neden = ("bu adreste başka bir cihaz cevap veriyor"
                     if hata is None else "bu adreste başka bir cihaz var")
        elif strateji.SESSIZ and hata is None:
            durum, neden = KAPALI, "cevap vermiyor — kapalı olabilir"
        else:
            durum, neden = KOPUK, "cevap vermiyor"
        ortak.update(hata=hata, cevap=uyum == _CELISKI and hata is None)
        if not (bilinen.kimlik or bilinen.maclar):
            return _sonuc(
                durum if durum == KAPALI else KIMLIK_YOK,
                neden + "; kimliği kayıtlı olmadığı için ağda aranamıyor",
                **ortak)
        if not self._arama_izni(iz, kosu, simdi):
            return _sonuc(durum, neden + "; birazdan ağda aranacak", **ortak)
        if kosu.sure_doldu():
            return _sonuc(durum, neden + "; arama süresi doldu, sonraki "
                          "turda aranacak", **ortak)
        onayli = self._ara(cihaz, strateji, bilinen, adres, kosu)
        if len(onayli) == 1:
            return self._degistir(kimlik, cihaz, surucu, strateji, iz,
                                  onayli[0], kosu, ortak)
        if len(onayli) > 1:
            return _sonuc(BELIRSIZ, "ağda aynı kimlikle birden çok cihaz "
                          "bulundu; hiçbir şey değiştirilmedi", **ortak)
        kalan = ("kayıtlı cihaz ağda bulunamadı" if uyum == _CELISKI
                 else "ağda da bulunamadı")
        return _sonuc(durum, "%s; %s" % (neden, kalan), **ortak)

    def _arama_izni(self, iz, kosu, simdi):
        """Arka planda: tek hickirikta aranmaz, denemeler seyrelir."""
        if kosu.zorla:
            return True
        if iz["ardisik"] < ARAMA_VURUSU or simdi < iz["sonraki_arama"]:
            return False
        aralik = ARAMA_ARALIKLARI_SN[min(iz["deneme"],
                                         len(ARAMA_ARALIKLARI_SN) - 1)]
        iz["sonraki_arama"] = simdi + aralik
        iz["deneme"] += 1
        return True

    def _ara(self, cihaz, strateji, bilinen, mevcut, kosu):
        """Kimligi tutan adresler (mevcut adres haric). Her aday kendi
        adresinde yoklanarak onaylanir; tablo/kesif yalniz aday uretir."""
        gorulen, onayli = set(), []

        def dene(adaylar):
            for aday in adaylar:
                if (aday == mevcut or aday in gorulen
                        or not self._ag.icinde(aday)):
                    continue
                if kosu.sure_doldu():
                    return
                gorulen.add(aday)
                gozlem = self._bak(cihaz, strateji, aday, bilinen)
                if karsilastir(bilinen, gozlem) == _ESLESTI:
                    onayli.append(aday)

        maclar = bilinen.maclar | strateji.ipucu_maclar(cihaz)
        dene([adres for adres, kimlik in kosu.kesif(strateji)
              if not (kimlik and bilinen.kimlik
                      and kimlik != bilinen.kimlik)])
        dene(self._ag.adresler(maclar))
        kapi = strateji.kapi(cihaz) if bilinen.kimlik else None
        if onayli or kosu.sure_doldu() or not (maclar or kapi):
            return onayli
        kosu.supur()
        dene(self._ag.adresler(maclar))
        if not onayli and kapi:
            dene(kosu.kapisi_aciklar(kapi))
        return onayli

    def _ogren(self, kimlik, cihaz, strateji, bilinen, gozlem, kosu):
        """Kayitta olmayan kimligi bir kez ogrenir; var olani degistirmez.
        Ev agi dogrulanmamissa (kosu.ogrenme) hic ogrenmez."""
        if not kosu.ogrenme:
            return []
        yeni = {}
        eski = cihaz.get(strateji.ALAN) if strateji.ALAN else None
        if (strateji.ALAN and gozlem.kimlik
                and (not eski or kayit.yer_tutucu_mu(eski))):
            yeni[strateji.ALAN] = strateji.yaz(gozlem.kimlik)
        if (gozlem.mac and not bilinen.maclar and not cihaz.get("ag_mac")
                and strateji.ALAN != "mac"):
            yeni["ag_mac"] = ag_.mac_yaz(gozlem.mac)
        if kosu.uygula:
            for alan, deger in yeni.items():
                cihaz[alan] = deger
                self._kalici_yaz(kimlik, "alan_yaz", alan, deger)
        return sorted(yeni)

    def _degistir(self, kimlik, cihaz, surucu, strateji, iz, yeni, kosu,
                  ortak):
        eski = cihaz["adres"]
        cihaz["adres"] = yeni
        hata, _ = _saglik(surucu)
        if hata is not None or not kosu.uygula:
            cihaz["adres"] = eski
        if hata is not None:
            return _sonuc(KOPUK, "yeni adreste bulundu ama sürücü orada "
                          "çalışmadı; adres değiştirilmedi",
                          **dict(ortak, hata=hata, cevap=False))
        ortak = dict(ortak, hata=None, cevap=True, eski_adres=eski,
                     yeni_adres=yeni)
        if not kosu.uygula:
            return _sonuc(BULUNDU, "yeni adreste bulundu (uygulanmadı)",
                          **ortak)
        self._eski_adresler.add(eski)
        ek = strateji.ek_alanlar(cihaz, eski)
        cihaz.update(ek)
        kalici = None
        if self._kalici is not None:
            # Ek alanlar ONCE: adres yazilip ek alan yazilamazsa (klimanin
            # token adi) servis bir sonraki acilista kurulamazdi.
            kalici = all([self._kalici_yaz(kimlik, "alan_yaz", alan, deger)
                          for alan, deger in ek.items()])
            kalici = kalici and self._kalici_yaz(kimlik, "adres_yaz", yeni)
        iz.update(ardisik=0, deneme=0, sonraki_arama=0.0,
                  dogrulama=self._saat() + DOGRULAMA_ARALIGI_SN)
        print("onarim: %s yeni adreste bulundu (%s -> %s)%s"
              % (kimlik, eski, yeni,
                 "" if kalici is not False else " — KALICI YAZILAMADI"),
              file=sys.stderr)
        if self._degisince is not None:
            try:
                self._degisince(kimlik)
            except Exception:
                traceback.print_exc(file=sys.stderr)
        mesaj = "yeni adreste bulundu, adres güncellendi"
        if kalici is False:
            mesaj += (" (kalıcı yazılamadı: servis yeniden başlarsa eski "
                      "adrese döner)")
        return _sonuc(ONARILDI, mesaj, kalici=kalici, **ortak)

    def _kalici_yaz(self, kimlik, yontem, *degerler):
        if self._kalici is None:
            return True
        try:
            getattr(self._kalici, yontem)(kimlik, *degerler)
        except Exception as hata:
            print("onarim: %s icin ogrenilen yazilamadi (%s: %s)"
                  % (kimlik, type(hata).__name__, hata), file=sys.stderr)
            return False
        return True


def _sonuc(durum, mesaj, hata=None, cevap=None, strateji=None, bilinen=None,
           eski_adres=None, yeni_adres=None, ogrenilen=(), kalici=None):
    kimlik_var = bool(bilinen and (bilinen.kimlik or bilinen.maclar))
    return {"durum": durum, "mesaj": mesaj,
            "hata": None if hata is None else (str(hata)
                                               or type(hata).__name__),
            "istisna": hata, "cevap": cevap,
            "eski_adres": eski_adres, "yeni_adres": yeni_adres,
            "ogrenilen": list(ogrenilen),
            "onarilabilir": strateji is not None,
            "kimlik_turu": strateji.ETIKET if strateji is not None else None,
            "kimlik_var": kimlik_var, "kalici": kalici}
