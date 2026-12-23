"""Saglik takibi: periyodik yoklama, 3-vurus esigi, ntfy bildirimi ve — bir
onarici verildiyse — adres onarimi (ev/onarim.py).

Tek agin hickirigi alarm calmasin diye cihaz ust uste `esik` kez
basarisiz olmadan "kopuk" sayilmaz; kopus ve duzelis BIRER kez bildirilir
(her turda tekrar tekrar degil — telefonu spamlamayalim). Ayni turda
birden cok cihaz duserse/donerse (modem sifirlandi) TEK bildirim gider.

Hiz: her cihazin kendi araligi var (yerel cihaz 60 sn; bulut suruculeri
istek kotasi yuzunden 300 sn; klima 120 sn — sik sorulmayi sevmiyor). Bir
kez hata veren cihaz esige ulasana dek HIZLI_ARALIK_SN'de bir yeniden
yoklanir: kopus ~1-2 dakikada fark edilir (eskiden 15 dakikaydi).

Cihaz basina tutulan (durum()):
  kopuk            esik kadar ust uste hata verdi mi (eski anlam, degismedi)
  hata             son hatanin ham metni | None (eski anlam, degismedi)
  durum            "bekliyor" (henuz yoklanmadi) | "tamam" | "sallantida"
                   (hata verdi, esige ulasmadi) | "kopuk" | "kapali"
                   (TV/soundbar cevap vermiyor: ariza degil) |
                   "yanlis_cihaz" (adreste baska bir cihaz cevap veriyor) |
                   "ag_yok" (bu bilgisayar ev aginda degil / ev agi
                   dogrulanamadi: cihaz YOKLANMADI; kopuk, hata, son_basari
                   vb. evden ayrilmadan onceki degerlerinde kalir)
  ulasiliyor       son yoklamada cihaz cevap verdi mi (None: yoklanmadi)
  hata_ozeti       hatanin kisa, insan-okur Turkcesi | None
  son_basari       cihazin en son cevap verdigi an (epoch sn) | None
  son_kontrol      en son yoklandigi an (epoch sn) | None
  kopuk_baslangic  cevap vermedigi ilk yoklamanin ani (epoch sn) | None
  kopuk_sure_sn    o andan bu yana gecen saniye | None
  ardisik_hata     ust uste hata sayisi
  onarim           son adres onarimi/uyarisi: {"durum", "mesaj", "zaman"} |
                   None (adres icermez)

Onarici yoksa (testler, panel_demo, EV_ONARIM=0) yalniz surucunun
saglik()'i cagrilir. Sessiz surucu (webos, cast) cevap alamayinca hata
yerine surucu.KAPALI doner: cihaz "tamam" degil "kapali" olur (ulasiliyor
False, vurus yok, bildirim yok) — onaricinin kapi yoklamasiyla verdigi
sonucun aynisi. Kapali TV ile yanlis adres burada ayirt edilemez. Bir ev
agi denetimi
(ev/evagi.py) verildiyse ve bu bilgisayar KESIN olarak ev aginda degilse
(taninan ag gecidi yerine baskasi var / ag yok) yerel cihazlar yoklanmaz —
token'li saglik istegi baskasinin cihazina gitmesin, sahte alarm calmasin.
Bu kipte denetim yalniz okur: ev agini ogrenmez, hicbir paket cikarmaz;
ev agi hic taninmamissa ya da okunamiyorsa eskisi gibi yoklanir.

Ev aginda degilken (onaricili ya da onaricisiz): vurus sayilmaz, bildirim
gitmez, cihazin durumu "ag_yok" olur. ev_agi() ozetini sunucu GET /onar'da
verir.
"""
import errno
import socket
import sys
import threading
import time
import traceback
import urllib.request

from ev import ag as ag_
from ev import surucu as surucu_

VARSAYILAN_ARALIK_SN = 60      # yerel cihazin yoklama araligi
HIZLI_ARALIK_SN = 20           # hata veren cihaz esige dek bu aralikla
TIK_SN = 5                     # arka plan dongusunun "vakti gelen var mi" adimi
# Daha seyrek yoklananlar: bulut suruculeri (istek kotasi) ve klima (tek
# baglanti kaldiriyor, sik sorulmayi sevmiyor). Kahve makinesi (kalici yerel
# oturum, saglik() onbellekten) olagan aralikta.
ARALIKLAR_SN = {"smartthings": 300, "samsung_klima": 120}
OZET_SINIRI = 120              # karakter; hata_ozeti

# Onaricinin sonuc durumlari (ev/onarim.py ile ayni metinler).
_BASARILI = ("tamam", "onarildi", "bulundu")
_KAPALI = "kapali"
_YANLIS_CIHAZ = "yanlis_cihaz"
_AG_YOK = "ag_yok"
_ONARILDI = "onarildi"

_AGDA_YOK = (errno.EHOSTUNREACH, errno.ENETUNREACH, errno.EHOSTDOWN,
             errno.ENETDOWN)


def hata_ozeti(hata):
    """Hatanin kisa, insan-okur Turkcesi (panelde cihazin altinda gorunur).

    Isletim sisteminin Ingilizce ag hatalari cevrilir; suruculerin kendi
    (zaten Turkce) mesajlari ilk satiriyla, kisaltilarak gecer.
    """
    if hata is None:
        return None
    if isinstance(hata, (socket.timeout, TimeoutError)):
        return "cevap vermiyor (zaman aşımı)"
    if isinstance(hata, ConnectionRefusedError):
        return "bağlantıyı reddetti"
    if isinstance(hata, OSError) and hata.errno in _AGDA_YOK:
        return "ağda bulunamadı"
    if isinstance(hata, (ConnectionResetError, BrokenPipeError,
                         ConnectionAbortedError)):
        return "bağlantı koptu"
    metin = (str(hata) or type(hata).__name__).strip()
    kucuk = metin.lower()
    if "timed out" in kucuk or "timeout" in kucuk:
        return "cevap vermiyor (zaman aşımı)"
    if "connection refused" in kucuk:
        return "bağlantıyı reddetti"
    if "no route to host" in kucuk or "host is down" in kucuk:
        return "ağda bulunamadı"
    ilk = metin.splitlines()[0] if metin else ""
    return ilk if len(ilk) <= OZET_SINIRI else ilk[:OZET_SINIRI - 1] + "…"


def aralik_sn(cihaz):
    """Cihazin olagan yoklama araligi (saniye)."""
    return ARALIKLAR_SN.get((cihaz or {}).get("surucu"),
                            VARSAYILAN_ARALIK_SN)


def _bos_kayit():
    return {"sayac": 0, "kopuk": False, "hata": None, "ozet": None,
            "etiket": "bekliyor", "ulasiliyor": None, "son_basari": None,
            "son_kontrol": None, "kesinti": None, "onarim": None,
            "sonraki": 0.0}


class SaglikTakibi:
    """suruculer / cihazlar: sunucunun kullandigi sozlukler.

    onarici  ev.onarim.Onarici | None. Verilirse yoklamayi o yapar (surucu
             saglik()'i + kimlik + gerekirse agda arama) ve adresi degisen
             cihazin kaydini cevirir. None: yalniz saglik().
    saat     duvar saati (epoch sn) — son_basari vb. icin
    sayac    tekduze saat — yoklama zamanlamasi icin
    arkada   elle baslatilan turu arka planda kosturan islev (testler
             es zamanli calistirir)
    ev_agi   evagi.EvAgi | None — onarici yokken: kesin "ev aginda degil"
             ise yerel cihazlar yoklanmaz (modul basligi)
    """

    def __init__(self, suruculer, cihazlar, esik=3, bildir=None,
                 onarici=None, saat=time.time, sayac=time.monotonic,
                 arkada=None, ev_agi=None):
        self._suruculer = suruculer
        self._cihazlar = cihazlar
        self._esik = esik
        self._bildir = bildir
        self._onarici = onarici
        # Yalniz onarici YOKKEN kullanilir (onarici kendi denetimini yapar).
        self._ev_agi = ev_agi
        self._saat, self._sayac = saat, sayac
        self._arkada = arkada or (lambda islev: threading.Thread(
            target=islev, daemon=True).start())
        self._kayitlar = {k: _bos_kayit() for k in suruculer}
        self._tur_kilidi = threading.RLock()     # ayni anda tek tur
        self._durum_kilidi = threading.Lock()    # kisa: yalniz durum okuma/yazma
        self._elle = {"calisiyor": False, "baslangic": None, "son": None}
        self._elle_basladi = 0.0

    # --- yoklama ---

    def kontrol_turu(self, kimlikler=None, zorla=False):
        """Verilen (yoksa tum) cihazlari SIMDI yoklar -> {kimlik: sonuc}.

        zorla: onariciya "bekleme, hepsinin kimligini sina, ulasilamayani
        hemen ara" der (elle baslatilan tur). Sonuc sozlukleri onaricininki
        ile aynidir (ev/onarim.py Onarici.kos); onarici yoksa yalniz
        {"durum": "tamam" | "kopuk" | "kapali" | "ag_yok", "hata",
        "istisna", "mesaj"}.
        """
        with self._tur_kilidi:
            hedef = [k for k in (self._suruculer if kimlikler is None
                                 else kimlikler) if k in self._suruculer]
            if self._onarici is not None:
                sonuclar = self._onarici.kos(hedef, zorla=zorla)
            else:
                disarida = self._disarida()
                sonuclar = {k: self._duz_yokla(k, disarida) for k in hedef}
            olaylar = []
            with self._durum_kilidi:
                simdi = self._saat()
                for kimlik in hedef:
                    if kimlik in sonuclar:
                        olaylar += self._isle(kimlik, sonuclar[kimlik], simdi)
            self._bildirimler(olaylar)
            return sonuclar

    def tik(self):
        """Arka plan dongusunun adimi: vakti gelen cihazlari yoklar. Baska
        bir tur (elle baslatilan) suruyorsa bu adim atlanir."""
        if not self._tur_kilidi.acquire(blocking=False):
            return []
        try:
            simdi = self._sayac()
            with self._durum_kilidi:
                vakti_gelen = [k for k, kayit in self._kayitlar.items()
                               if simdi >= kayit["sonraki"]]
            if vakti_gelen:
                self.kontrol_turu(vakti_gelen)
            return vakti_gelen
        finally:
            self._tur_kilidi.release()

    def _disarida(self):
        """Onaricisiz kip: bu bilgisayar KESIN ev aginda degilse nedeni
        (metin), yoksa None. Yalniz okur (durt=False), ogrenmez."""
        if self._ev_agi is None:
            return None
        try:
            durum = self._ev_agi.denetle(durt=False)
        except Exception:
            traceback.print_exc(file=sys.stderr)
            return None
        return durum.mesaj if durum.evde is False else None

    def evde_degil(self):
        """Bu bilgisayar su an KESIN ev aginda degil mi (ev agi denetimi:
        baska_ag / ag_yok)? Sunucunun komut ve istemci kapisi sorar
        (ev/sunucu.py). Emin olunamayan durumlar (okunamadi, ogrenilmedi),
        denetimin olmamasi ve denetimin hata vermesi: False — engel yok.
        Tur kilidini almaz: suren bir tur istekleri bekletmez."""
        try:
            if self._onarici is not None:
                denetle = getattr(self._onarici, "ev_agi_denetle", None)
                durum = denetle() if denetle is not None else None
            elif self._ev_agi is not None:
                durum = self._ev_agi.denetle(durt=False)
            else:
                durum = None
        except Exception:
            traceback.print_exc(file=sys.stderr)
            return False
        return durum is not None and durum.evde is False

    def _yerel(self, kimlik):
        return ag_.yerel_cihaz(self._cihazlar.get(kimlik))

    def _duz_yokla(self, kimlik, disarida=None):
        if disarida and self._yerel(kimlik):
            return {"durum": _AG_YOK, "hata": None, "istisna": None,
                    "mesaj": "%s; cihaz yoklanmadı" % disarida}
        try:
            sonuc = self._suruculer[kimlik].saglik()
        except Exception as hata:
            return {"durum": "kopuk", "mesaj": "cevap vermiyor",
                    "hata": str(hata), "istisna": hata}
        if sonuc == surucu_.KAPALI:
            # sessiz surucu (TV, soundbar): cevap yok ama ariza degil
            return {"durum": _KAPALI, "mesaj": "cevap vermiyor — kapalı "
                    "olabilir", "hata": None, "istisna": None}
        return {"durum": "tamam", "mesaj": "cevap veriyor", "hata": None,
                "istisna": None}

    def _isle(self, kimlik, sonuc, simdi):
        """Bir yoklama sonucunu cihazin kaydina isler; bildirilecek olaylari
        [(tur, kimlik, metin)] dondurur. _durum_kilidi altinda cagrilir."""
        kayit = self._kayitlar.setdefault(kimlik, _bos_kayit())
        durum = sonuc.get("durum")
        if durum == _AG_YOK:
            # Sorun bizde (bu makine ev aginda degil): cihaz YOKLANMADI.
            # Vurus sayilmaz, bildirim gitmez; kopuk/hata/son_basari eski
            # degerlerinde kalir — yalniz etiket "ag_yok" olur ki panel
            # "calisiyor" diye gostermesin.
            kayit["etiket"], kayit["ulasiliyor"] = _AG_YOK, None
            kayit["sonraki"] = self._sayac() + HIZLI_ARALIK_SN
            return []
        olaylar = []
        kayit["son_kontrol"] = simdi
        if durum == _ONARILDI:
            olaylar.append(("onarildi", kimlik, None))
        if durum not in ("tamam", "kopuk", _KAPALI, "ariza"):
            # onarimla ilgili soylenecek bir sey var (onarildi, belirsiz,
            # kimlik_yok, yanlis_cihaz, bulundu)
            kayit["onarim"] = {"durum": durum, "mesaj": sonuc.get("mesaj"),
                               "zaman": int(simdi)}
        elif kayit["onarim"] and kayit["onarim"]["durum"] != _ONARILDI:
            kayit["onarim"] = None      # uyari gecti; "onarildi" gecmisi kalir

        iyi = durum in _BASARILI or durum in (_KAPALI, _YANLIS_CIHAZ)
        cevap_var = durum in _BASARILI or durum == _YANLIS_CIHAZ
        if cevap_var:
            kayit["son_basari"], kayit["kesinti"] = simdi, None
        elif kayit["kesinti"] is None:
            kayit["kesinti"] = simdi
        kayit["ulasiliyor"] = cevap_var
        if iyi:
            kayit["sayac"], kayit["hata"], kayit["ozet"] = 0, None, None
            kayit["etiket"] = ("tamam" if durum in _BASARILI else durum)
            if kayit["kopuk"]:
                kayit["kopuk"] = False
                olaylar.append(("dondu", kimlik, None))
        else:
            kayit["sayac"] += 1
            ham = sonuc.get("hata") or sonuc.get("mesaj") or "ulaşılamıyor"
            kayit["hata"] = ham
            kayit["ozet"] = hata_ozeti(
                sonuc.get("istisna") if sonuc.get("istisna") is not None
                else sonuc.get("mesaj") or ham)
            if kayit["sayac"] >= self._esik and not kayit["kopuk"]:
                kayit["kopuk"] = True
                olaylar.append(("dustu", kimlik, ham))
            kayit["etiket"] = "kopuk" if kayit["kopuk"] else "sallantida"
        sallantida = 0 < kayit["sayac"] < self._esik
        kayit["sonraki"] = self._sayac() + (
            HIZLI_ARALIK_SN if sallantida
            else aralik_sn(self._cihazlar.get(kimlik)))
        return olaylar

    # --- bildirim ---

    def _ad(self, kimlik):
        return self._cihazlar.get(kimlik, {}).get("ad", kimlik)

    def _bildirimler(self, olaylar):
        if not self._bildir or not olaylar:
            return
        dusen = [(self._ad(k), metin) for tur, k, metin in olaylar
                 if tur == "dustu"]
        donen = [self._ad(k) for tur, k, _ in olaylar if tur == "dondu"]
        onarilan = [self._ad(k) for tur, k, _ in olaylar if tur == "onarildi"]
        mesajlar = []
        if len(dusen) == 1:
            mesajlar.append("⚠️ %s ulaşılamıyor: %s" % dusen[0])
        elif dusen:
            mesajlar.append("⚠️ %d cihaz ulaşılamıyor: %s"
                            % (len(dusen), ", ".join(ad for ad, _ in dusen)))
        if len(donen) == 1:
            mesajlar.append("✅ %s yeniden bağlandı" % donen[0])
        elif donen:
            mesajlar.append("✅ %d cihaz yeniden bağlandı: %s"
                            % (len(donen), ", ".join(donen)))
        if onarilan:
            mesajlar.append("🔧 %s yeni adreste bulundu, adres güncellendi"
                            % ", ".join(onarilan))
        for mesaj in mesajlar:
            try:
                self._bildir(mesaj)
            except Exception:
                traceback.print_exc(file=sys.stderr)

    # --- durum ---

    def durum(self):
        simdi = self._saat()
        with self._durum_kilidi:
            ozet = {}
            for kimlik in self._suruculer:
                kayit = self._kayitlar.get(kimlik) or _bos_kayit()
                kesinti = kayit["kesinti"]
                ozet[kimlik] = {
                    "kopuk": kayit["kopuk"], "hata": kayit["hata"],
                    "durum": kayit["etiket"],
                    "ulasiliyor": kayit["ulasiliyor"],
                    "hata_ozeti": kayit["ozet"],
                    "son_basari": _tam(kayit["son_basari"]),
                    "son_kontrol": _tam(kayit["son_kontrol"]),
                    "kopuk_baslangic": _tam(kesinti),
                    "kopuk_sure_sn": (None if kesinti is None
                                      else max(0, int(simdi - kesinti))),
                    "ardisik_hata": kayit["sayac"],
                    "onarim": (dict(kayit["onarim"]) if kayit["onarim"]
                               else None)}
            return ozet

    def eski_adresler(self):
        """Onarimin terk ettigi adresler (sunucu hata metinlerinden
        ayiklar)."""
        if self._onarici is None:
            return set()
        return self._onarici.eski_adresler()

    def onarim_var(self):
        return self._onarici is not None

    def ev_agi(self):
        """Ev agi denetiminin son ozeti: {"evde": True | False | None,
        "durum", "mesaj", "zaman"}; denetim yoksa None. (adres icermez)"""
        if self._onarici is not None:
            durumu = getattr(self._onarici, "ev_agi_durumu", None)
            return durumu() if durumu is not None else None
        return None if self._ev_agi is None else self._ev_agi.ozet()

    # --- elle baslatilan tur ("simdi kontrol et ve onar") ---

    def elle_baslat(self):
        """Tum cihazlari simdi yoklayip onarabildigini onaran turu arka
        planda baslatir. Zaten suren bir elle tur varsa yenisi BASLAMAZ
        (False doner); sonuc elle_durum()'dan okunur."""
        with self._durum_kilidi:
            if self._elle["calisiyor"]:
                return False
            self._elle["calisiyor"] = True
            self._elle_basladi = self._saat()
            self._elle["baslangic"] = int(self._elle_basladi)
        try:
            self._arkada(self._elle_kos)
        except Exception:
            with self._durum_kilidi:
                self._elle["calisiyor"] = False
            raise
        return True

    def _elle_kos(self):
        # baslangic, dugmeye basildigi andir: arayuz "benim baslattigim tur
        # bitti mi" sorusunu son.baslangic == baslangic ile cevaplayabilsin
        baslangic = self._elle_basladi
        sonuclar, hata = {}, None
        try:
            sonuclar = self.kontrol_turu(zorla=True)
        except Exception:
            traceback.print_exc(file=sys.stderr)
            hata = "kontrol turu tamamlanamadı"
        bitis = self._saat()
        with self._durum_kilidi:
            self._elle["calisiyor"] = False
            self._elle["son"] = {
                "baslangic": int(baslangic), "bitis": int(bitis),
                "sure_sn": round(max(0.0, bitis - baslangic), 1),
                "hata": hata, "cihazlar": sonuclar}

    def elle_durum(self):
        """{"calisiyor", "baslangic", "son": None | {"baslangic", "bitis",
        "sure_sn", "hata", "cihazlar": {kimlik: sonuc}}}"""
        with self._durum_kilidi:
            return {"calisiyor": self._elle["calisiyor"],
                    "baslangic": self._elle["baslangic"],
                    "son": self._elle["son"]}


def _tam(deger):
    return None if deger is None else int(deger)


def ntfy_gonder(konu, mesaj):
    """ntfy.sh'ye push. Ag hatasi yutulur: bildirim, sistemi dusurmez."""
    try:
        istek = urllib.request.Request(
            "https://ntfy.sh/" + konu, data=mesaj.encode("utf-8"),
            method="POST")
        urllib.request.urlopen(istek, timeout=10).read()
    except Exception:
        pass


def dongu_baslat(takip, tik_sn=TIK_SN):
    """Arka plan dongusu: her tik_sn'de vakti gelen cihazlari yoklar. Bir
    turdaki hata donguyu oldurmez (ayrinti sunucunun terminaline)."""
    def dongu():
        while True:
            try:
                takip.tik()
            except Exception:
                traceback.print_exc(file=sys.stderr)
            olay.wait(tik_sn)

    olay = threading.Event()
    is_parcasi = threading.Thread(target=dongu, daemon=True)
    is_parcasi.start()
    return is_parcasi
