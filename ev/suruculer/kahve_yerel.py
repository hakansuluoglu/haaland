"""Siemens EQ.700 kahve makinesi — Home Connect YEREL protokol (bulutsuz).

Protokol ve guvenlik: ev/homeconnect_yerel/ (oturum.py basligi). Cihaza
giden her mesaj tek kapidan gecer; yazma izin listesi (yazma.py) yalniz
guc On/Standby, icecek secenekleri ve icecek baslatmayi gecirir —
temizlik, kirec cozme, cocuk kilidi, favori duzenleme, WiFi, yazilim
guncelleme HIC gonderilmez.

cihazlar.json kaydi:
  adres     makinenin IP'si (onarim.py adres degisince bunu gunceller;
            surucu her cagrida kayittan okur, degismisse yeniden baglanir)
  mac       MAC (adres onarimi yalniz MAC'le tanir: protokol kimligi
            anahtarsiz okunamaz)
  profil    ops. — profil zip'inin yolu (homeconnect-profile-downloader
            ciktisi; ICINDE ANAHTAR VAR: sir). Goreli yol ev/'e gore.
            Vars. ev/kahve_profil.zip (kurulum/kur.sh kurulumunda
            /opt/haaland/app/ev/kahve_profil.zip, kip 600; kullanici
            verisi, guncelleme dokunmaz).
  baslatma  ops. — "birlikte" (vars.) | "once_yaz" (oturum.YONTEMLER)

Neden zip yolu kayitta da gizli.json'da degil: zip bir dosya (samsung
klimanin `sertifika`si gibi); gizli.json'a gomulse anahtar iki yerde
durur, profil (programlar, sinirlar) ayrica yine zip'ten okunur.

Baglanti: makine basina TEK kalici oturum (oturum.Oturum, kendi G/C is
parcacigi), ilk durum()/saglik()/eylemde acilir (kurulurken dosya
okunmaz, aga cikilmaz). Her baglanma girisiminden once ev agi sorulur
(sunucu.calistir `_ev_agi_bagla` ile verir; verilmediyse HIC baglanilmaz
— baska agda anahtarli el sikisma yok).

Eylemler:
  durum()     onbellekten (cihaza gitmez): guc, calisma, ilerleme, icecek,
              uyarilar, sayaclar, bakima kalan, favoriler, baglanti
  saglik()    oturum bagli mi (gerekirse kisa bekler). Ev agi verilmediyse
              (servis disi: ev.arac.onar) yalniz profil okunur mu + 443
              kapisi acik mi — anahtar gonderilmez, ikinci oturum acilmaz
  ac()        PowerState On. Bekleme modundan acilan makine once DURULAR
              (ciktan biraz sicak su akar; ~30-60 sn, gercek sure
              olculmedi) — durulama bitip "hazır" olmadan icecek baslamaz.
  kapat()     PowerState Standby (icecek hazirlanirken reddeder)
  icecek(d)   {"program": "Cappuccino", "sertlik": "Strong", "ml": 160,
              "fincan": 2} — JSON metni ya da duz ad ("kapuçino") da olur.
              "birlikte" yonteminde verilmeyen secenekler profildeki
              program varsayilaniyla tamamlanir (kahve.tam_secenekler; icecek
              makinede seciliyse su an yazilamaz gorunenler haric)
  favori(n)   makinedeki n. favoriyi (kayitli icecek + ayarlari) baslatir
  kahve_yap() sesli "kahve yap": YALNIZ makineyi uyandirir (fincan
              algilayicisi yok — icecek sesle/uzaktan baslamaz); cevap
              soylenecek cumledir (sunucu.TAM_SOZLU_EYLEMLER)
  menu()      icecek listesi + secenek sinirlari (GET /menu/kahve);
              eylem DEGIL (surucu._LISTE_DISI), yalniz profili okur
Hata mesajlari Turkce ve soylenebilir (KahveHatasi.soylenir).

Yalniz ev agindan (YALNIZ_EV_AGINDAN): icecek ve favori yalniz ev agindaki
bir istemciden (EV_LANI; yoksa sunucunun kendi /24'u) baslar — sunucu
kapisi (sunucu._eylem, erisim.ev_lani_mi) Tailscale'i, vekilden geleni ve
bu makinenin kendisini (ses asistaninin araci) 403 ile geri cevirir; rutin
adimi da olamazlar.
Fincani goremeyiz: baslatma panelde "basili tut, fincan yerinde mi?" ile.
"""
import socket
import threading
import time
from pathlib import Path

from ev.homeconnect_yerel import kahve as kahve_
from ev.homeconnect_yerel import oturum as ot
from ev.homeconnect_yerel import profil as profil_
from ev.homeconnect_yerel import websoket as ws_
from ev.homeconnect_yerel.yazma import YazmaIzni, YazmaYasak
from ev.surucu import Surucu, kaydet

EV_KOK = Path(__file__).resolve().parent.parent
VARSAYILAN_PROFIL = "kahve_profil.zip"
HAZIR_BEKLE_SN = 8.0        # saglik(): yeni/kopuk oturumu bu kadar bekler
EYLEM_BEKLE_SN = 10.0       # eylem: guncel degerleri bu kadar bekler


class KahveYapilandirmaHatasi(ot.KahveHatasi):
    """Kayit / profil dosyasi eksik ya da bozuk."""


def profil_yolu(cihaz):
    yol = Path((cihaz or {}).get("profil") or VARSAYILAN_PROFIL)
    return yol if yol.is_absolute() else EV_KOK / yol


@kaydet("homeconnect_yerel")
class KahveYerelSurucu(Surucu):
    oturum_ayarlari = {}        # testler sureleri kucultur
    # Fincan yerinde mi bilinmez: bu eylemler yalniz ev agindaki panelden /
    # uygulamadan (sunucu kapisi, bkz. modul basligi)
    YALNIZ_EV_AGINDAN = ("icecek", "favori")
    # durum() bellekten (makine degisince kendisi bildirir): sunucu kisa
    # tutar, acik sayfa ilerlemeyi saniyede bir izleyebilsin
    DURUM_ONBELLEK_SN = 1.0
    EV_AGI_MESAJI = ("Kahve yalnız evdeyken başlatılır. Makineyi buradan "
                     "hazırlayabilirsin.")
    BU_MAKINE_MESAJI = ("Kahve sesle başlatılmaz: fincanı koyup panelden "
                        "basılı tutarak başlat.")
    EYLEM_BILGI = {
        "kahve_yap": {"etiket": "Kahveye hazırla"},
        "icecek": {"etiket": "İçecek", "tip": "secenek",
                   "oneriler": [("Espresso", "Espresso"),
                                ("Cappuccino", "Cappuccino")]},
        "favori": {"etiket": "Favori", "tip": "secenek",
                   "oneriler": [("Favori 1", 1), ("Favori 2", 2),
                                ("Favori 3", 3)]},
    }

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        self._kilit = threading.Lock()
        self._oturum = None
        self._oturum_adresi = None
        self._profil = None
        self._izin = None
        self._evde = None
        self._menu = None
        self._son = None        # son baslatilan {"program": uid, "ad"}

    # --- kurulum ---

    def _ev_agi_bagla(self, evde):
        """sunucu.calistir verir: () -> True | False | None. True degilse
        makineye baglanilmaz."""
        self._evde = evde

    def _baglanma_izni(self):
        return self._evde is not None and self._evde() is True

    def _profil_yukle(self):
        if self._profil is None:
            yol = profil_yolu(self.cihaz)
            try:
                profil = profil_.oku(str(yol))
                izin = YazmaIzni(profil.aciklama)
            except (profil_.ProfilHatasi, ValueError) as hata:
                raise KahveYapilandirmaHatasi(
                    "Kahve makinesinin profil dosyası okunamadı (%s): %s"
                    % (yol.name, hata)) from None
            self._profil, self._izin = profil, izin
        return self._profil

    def _oturum_al(self):
        """Kayittaki adrese kalici oturum (gerekirse acar / adres
        degistiyse yeniden kurar). Beklemez."""
        eski = None
        with self._kilit:
            adres = self.cihaz.get("adres")
            if not adres:
                raise KahveYapilandirmaHatasi(
                    "Kahve makinesinin adresi kayıtlı değil.")
            if self._oturum is not None and self._oturum_adresi != adres:
                eski, self._oturum = self._oturum, None
            if self._oturum is None:
                profil = self._profil_yukle()
                ayar = dict(self.oturum_ayarlari)
                ayar.setdefault("port", int(self.cihaz.get("port",
                                                           ws_.PORT)))
                oturum = ot.Oturum(adres, profil.anahtar,
                                   yazma_izni=self._izin,
                                   baglanma_izni=self._baglanma_izni,
                                   **ayar)
                oturum.baslat()
                self._oturum, self._oturum_adresi = oturum, adres
            oturum = self._oturum
        if eski is not None:
            threading.Thread(target=eski.durdur, daemon=True).start()
        return oturum

    def _hazir(self, sure):
        """Guncel degerleri okunmus bagli oturum; olmazsa Turkce hata."""
        oturum = self._oturum_al()
        son = time.monotonic() + sure
        durtuldu = False
        while not oturum.taze_mi():
            durum = oturum.durum
            if durum in ("izin_yok", "bekliyor") and not durtuldu:
                if not self._baglanma_izni():
                    raise self._baglanti_hatasi(oturum)
                # ev agi artik dogrulandi / kullanici bekliyor: beklemeyi kis
                oturum.simdi_dene()
                durtuldu = True
            if durum in ("anahtar_hatasi", "durdu") or (
                    time.monotonic() >= son):
                raise self._baglanti_hatasi(oturum)
            time.sleep(0.05)
        return oturum

    def _baglanti_hatasi(self, oturum):
        durum = oturum.durum
        if durum == "izin_yok" or not self._baglanma_izni():
            return ot.KahveHatasi("Ev ağı doğrulanmadı; kahve makinesine "
                                  "bağlanılmıyor.")
        if durum == "anahtar_hatasi":
            return KahveYapilandirmaHatasi(
                "Kahve makinesi anahtarı reddetti; profil dosyası bu "
                "makinenin değil ya da makine sıfırlandı.")
        return ot.KahveHatasi("Kahve makinesine bağlanılamadı (%s)."
                              % (oturum.son_hata or durum))

    def _kapi(self, islev):
        """Kapi reddi (YazmaYasak: izin listesi) -> soylenebilir Turkce."""
        try:
            return islev()
        except YazmaYasak as hata:
            raise ot.SecenekReddedildi("Bu istek izin listesinde değil: %s"
                                       % hata) from None

    # --- sozlesme ---

    def saglik(self):
        """Makineyle oturum kurulu mu (gerekirse kisa bekler)."""
        if self._evde is None:
            # Ev agi baglanmamis (ev.arac.onar gibi servis disi kullanim):
            # anahtarli oturum ACILMAZ (ikinci yerel istemci olmasin);
            # profil dosyasi okunur mu + 443 kapisi acik mi (onarimin
            # kimlik yoklamasiyla ayni).
            adres = self.cihaz.get("adres")
            if not adres:
                raise KahveYapilandirmaHatasi(
                    "Kahve makinesinin adresi kayıtlı değil.")
            self._profil_yukle()
            socket.create_connection(
                (adres, int(self.cihaz.get("port", ws_.PORT))),
                timeout=3.0).close()
            return
        self._hazir(HAZIR_BEKLE_SN)

    def durum(self):
        """Onbellekteki son durum (cihaza istek gitmez)."""
        oturum = self._oturum_al()
        profil = self._profil
        guncel = oturum.taze_mi()
        sonuc = kahve_.durum_ozeti(profil.aciklama, oturum.degerler(),
                                   bagli=guncel, son=self._son)
        son = oturum.son_guncelleme
        if not guncel and son is None and oturum.durum in (
                "kapali", "baglaniyor", "el_sikisma"):
            sonuc["hal_metni"] = "Bağlanıyor…"
        sonuc.update(baglanti=oturum.durum, guncel=guncel,
                     tazelik_sn=(None if son is None
                                 else max(0, int(time.time() - son))))
        return sonuc

    def menu(self):
        """Icecek listesi ve secenek sinirlari (profilden; makineye
        gitmez, onbellekli)."""
        if self._menu is None:
            self._profil_yukle()
            self._menu = kahve_.menu(self._profil.aciklama, self._izin)
        return self._menu

    def kahve_yap(self):
        """Makineyi kahveye hazirlar (uyandirir); icecegi baslatmaz."""
        oturum = self._hazir(EYLEM_BEKLE_SN)
        d = kahve_.durum_ozeti(self._profil.aciklama, oturum.degerler(),
                               son=self._son)
        hal = d["hal"]
        if hal in ("hazir", "uzaktan_kapali"):
            return "Makine hazır. Fincanı koyup panelden başlat."
        if hal == "isiniyor":
            return "Makine ısınıyor. Fincanı koyunca panelden başlat."
        if hal in ("hazirlaniyor", "elle"):
            return "%s." % d["baslatma_engeli"]
        if not d["acik"]:
            self._kapi(lambda: oturum.guc_yaz(True))
            if hal == "uyari":
                return "Makineyi hazırlıyorum. %s." % d["baslatma_engeli"]
            return "Makineyi hazırlıyorum. Fincanı koyunca panelden başlat."
        return "%s." % d["baslatma_engeli"]

    def ac(self):
        """Makineyi acar (bekleme modundan once durular, sonra hazir)."""
        oturum = self._hazir(EYLEM_BEKLE_SN)
        self._kapi(lambda: oturum.guc_yaz(True))
        return "açılıyor"

    def kapat(self):
        """Makineyi bekleme moduna alir."""
        oturum = self._hazir(EYLEM_BEKLE_SN)
        self._kapi(lambda: oturum.guc_yaz(False))
        return "bekleme moduna geçti"

    def icecek(self, deger):
        """Icecek hazirlar: ad ya da {"program", "sertlik", "ml", "fincan",
        "sut_orani", "sicaklik", "aroma", "boy"} (JSON metni de olur)."""
        istek = kahve_.istek_coz(deger)
        self._profil_yukle()
        aciklama = self._profil.aciklama
        program = kahve_.icecek_coz(aciklama, istek.get("program"))
        secenekler = kahve_.secenekleri_coz(aciklama, self._izin, program,
                                            istek)
        if self._yontem() != "birlikte":
            return self._baslat(program, secenekler, ad=None)
        # tam takim: hedef makinede seciliyse onun canli tarifine gore
        oturum = self._hazir(EYLEM_BEKLE_SN)
        secenekler = kahve_.tam_secenekler(
            self._izin, program, secenekler,
            oturum.aciklama_degisiklikleri(),
            ot.secili_program(aciklama, oturum.degerler()))
        return self._baslat(program, secenekler, oturum, ad=None)

    def favori(self, deger):
        """Makinedeki favoriyi (1-15) kayitli icecegi ve ayarlariyla
        baslatir."""
        oturum = self._hazir(EYLEM_BEKLE_SN)
        aciklama = self._profil.aciklama
        program, secenekler = kahve_.favori_coz(
            aciklama, self._izin, oturum.degerler(), deger)
        no = int(str(deger).strip())
        ad = next((f["ad"] for f in kahve_.favoriler(
            aciklama, oturum.degerler()) if f["no"] == no), None)
        return self._baslat(program, secenekler, oturum, ad=ad or None)

    def _yontem(self):
        yontem = self.cihaz.get("baslatma") or "birlikte"
        if yontem not in ot.YONTEMLER:
            raise KahveYapilandirmaHatasi("Kayıttaki başlatma yöntemi "
                                          "geçersiz: %s" % yontem)
        return yontem

    def _baslat(self, program, secenekler, oturum=None, ad=None):
        yontem = self._yontem()
        oturum = oturum or self._hazir(EYLEM_BEKLE_SN)
        icecek = kahve_.icecek_adi(self._profil.aciklama.ad(program))
        # kutucuk "Sabah · %40" diyebilsin (makine favoriyi temel
        # programiyla baslatir; adini bilmez). Basarisiz baslatmada da
        # zarari yok: yalniz bu program aktifken okunur.
        self._son = {"program": program, "ad": ad or icecek}
        self._kapi(lambda: oturum.program_baslat(program, secenekler,
                                                 yontem=yontem))
        return "%s hazırlanıyor" % icecek
