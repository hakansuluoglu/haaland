"""Sohbet yurutucusu: beyin + kesilebilir TTS + oturum yapistiricisi.

Dinleyicinin olay dongusu yalniz bu arayuzu gorur: baslat/cevapla/kes/
mesgul/kapat_istendi/zamanasimi_mi/bitir. Beyin arka plan thread'inde kosar
ki ana dongu mikrofonu dinlemeye devam etsin (soz kesme bunu zorunlu kilar).
"""
import contextvars
import threading

from sohbet import hafiza, oturum as oturum_modulu


class SohbetYurutucu:
    def __init__(self, beyin, calici, arsivle=hafiza.arsiv_yaz,
                 oturum_kur=oturum_modulu.Oturum, selam_ver=None,
                 hata_ver=None):
        self._beyin = beyin
        self._calici = calici
        self._arsivle = arsivle
        self._oturum_kur = oturum_kur
        self._selam_ver = selam_ver    # "Efendim?" calan fonksiyon
        self._hata_ver = hata_ver      # "beynim yorgun" calan fonksiyon
        self.oturum = None
        # Bu turun calicisi: varsayilan _calici ya da cevapla(calici=...)
        # ile verilen (telefon turu: cumleleri toplar, hicbir sey calmaz).
        self._tur_calici = calici
        # Son turun sonucu (tur bitince): {"metin", "kapat"} | {"hata":
        # True} | {"yoksay": True}. Telefon turu cevabini buradan okur.
        self.son_tur = {}
        self._is = None
        self._iptal = threading.Event()
        self._kapat_istendi = False

    def acik_mi(self):
        return self.oturum is not None

    def baslat(self, selam=True):
        """selam=False: cihaz uyandirmasinda kullanici tek nefeste devam
        edebilir; "Efendim?" yalniz susarsa sonradan (selam_ver) denir."""
        self.oturum = self._oturum_kur()
        self._kapat_istendi = False
        self._arsivle({"kim": "sistem", "olay": "oturum acildi"})
        if selam:
            self.selam_ver()

    def selam_ver(self):
        if self._selam_ver:
            self._selam_ver()

    def cevapla(self, metin, calici=None):
        """Claude turunu arka planda baslatir. calici verilirse bu tur ona
        soylenir (telefon: toplayan calici) ve beyin arizasinda hazir
        "yorgun" sesi CALINMAZ — sonuc son_tur'dan okunur (bkz. bekle)."""
        self.oturum.kullanici_dedi(metin)
        self._arsivle({"kim": "kullanici", "metin": metin})
        self._iptal = threading.Event()
        self._yok_sayildi = False
        self.son_tur = {}
        self._tur_calici = calici or self._calici
        self._tur_calici.tur_baslat()
        # Cagiranin baglami (orn. ev halkinin telefon turunda
        # ses/ev_koprusu.DUZEY) Claude'un arac cagrilarina da gecer ve tur
        # boyunca kalir: cagiran sonradan sifirlasa da.
        baglam = contextvars.copy_context()
        self._is = threading.Thread(target=baglam.run, args=(self._konus,),
                                    daemon=True)
        self._is.start()

    def _konus(self):
        calici = self._tur_calici
        try:
            sonuc = self._beyin.konus(self.oturum.mesajlar(),
                                      calici.soyle, iptal=self._iptal)
        except Exception as hata:
            # Internet/Claude yok: onceden kayitli "yorgunum" sesi calinir,
            # oturum ACIK kalir — komut yolu yerel oldugundan calismaya
            # devam eder. Telefon turunda (baska calici) ses dugumunden
            # hicbir sey calmaz; ozur cumlesini telefon kendisi soyler.
            print("beyin cevap veremedi:", hata)
            self.son_tur = {"hata": True}
            if self._hata_ver and calici is self._calici:
                self._hata_ver()
            return
        if sonuc.get("yoksay"):
            # Cumle bize soylenmemis (TV): gecmisi kirletmesin, cevap yok.
            self.oturum.son_kullaniciyi_geri_al()
            self._arsivle({"kim": "sistem", "olay": "bana soylenmedi, yok sayildi"})
            self._yok_sayildi = True
            self.son_tur = {"yoksay": True}
            return
        if sonuc["kapat"]:
            self._kapat_istendi = True
        # Arac cagrilari + sonuclari, soylenen cumleden once gecmise.
        self.oturum.ara_ekle(sonuc.get("ara") or [])
        calici.bekle()  # calma bitmeden gecmis yazilmaz
        soylenen = " ".join(calici.soylenenler)
        self.son_tur = {"metin": soylenen, "kapat": bool(sonuc["kapat"])}
        if self._iptal.is_set():
            soylenen = (soylenen + " [sözü kesildi]").strip()
        if soylenen:
            self.oturum.asistan_dedi(soylenen)
            self._arsivle({"kim": "haaland", "metin": soylenen})

    def kes(self):
        """Soz kesme: akan Claude cevabi + TTS kuyrugu iptal edilir. Gecmise
        yalniz gercekten soylenmis kisim + '[sözü kesildi]' yazilir."""
        self._iptal.set()
        self._tur_calici.kes()
        if self._is is not None:
            self._is.join(timeout=5)

    def bekle(self, zaman_asimi=None):
        """Suren tur bitene kadar bekler; bittiyse (ya da tur yoksa) True,
        zaman asimi dolduysa False."""
        if self._is is None:
            return True
        self._is.join(timeout=zaman_asimi)
        return not self._is.is_alive()

    def mesgul(self):
        return ((self._is is not None and self._is.is_alive())
                or self._tur_calici.mesgul())

    def soru_soruldu(self):
        """Son cevap soruyla mi bitti? ("Hangi ışığı?") — oyleyse dinleyici
        uyandirma sozcugu beklemeden cevabi dinler."""
        soylenen = getattr(self._tur_calici, "soylenenler", None) or []
        return bool(soylenen) and soylenen[-1].rstrip().endswith("?")

    def yok_sayildi(self):
        """Son cumle bize soylenmemis miydi (TV)? Dinleyici buna gore
        "Efendim?" deyip bir kez daha dinler. BIR KEZ okunur: bayrak sonraki
        turlara (orn. hizli yoldan gecen komut) sarkmasin."""
        yok, self._yok_sayildi = getattr(self, "_yok_sayildi", False), False
        return yok

    def kapat_istendi(self):
        return self._kapat_istendi

    def zamanasimi_mi(self):
        return (self.oturum is not None and not self.mesgul()
                and self.oturum.zamanasimi_mi())

    def bitir(self):
        """Oturum kapanisi: Claude'a hafiza guncelletilir, oturum sifirlanir.
        Ozet basarisiz olsa da oturum kapanir (ag yoksa hafiza eski kalir)."""
        if self.oturum is None:
            return
        try:
            self._beyin.ozetle(self.oturum.mesajlar())
        except Exception as hata:
            print("hafiza guncellenemedi:", hata)
        self._arsivle({"kim": "sistem", "olay": "oturum kapandi"})
        self.oturum = None
