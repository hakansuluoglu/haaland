"""Home Connect yerel — YAZMA izin listesi (faz 2).

Oturumun TEK yazma kapisi (oturum._yaz) once faz 1 salt-okuma kuralina
bakar; mesaj orada izinli degilse ve oturuma bir YazmaIzni verildiyse
buradaki listeye bakar. Ikisinde de yoksa mesaj daha tek bayt yazilmadan
YazmaYasak firlatir. YazmaIzni verilmeyen oturum (dokum araci) faz 1'deki
gibi KESIN salt okumadir.

Izinli yazmalar (hepsi profilden turetilir, elle UID yazilmaz):
  POST /ro/values      [{"uid": <PowerState>, "value": On | Standby}]
                       (tek basina; baska degerle karismaz)
  POST /ro/values      [{"uid": <secenek>, "value": v}, ...] — YALNIZ hedef
                       icecek programinin yazilabilir dedigi secenekler
                       (YAZILABILIR_SECENEKLER ile kesisim), profildeki
                       program-ici min/max/adim/sayima gore; cagiran hedef
                       programi soylemek ZORUNDA (program=)
  POST /ro/activeProgram  [{"program": <icecek>, "options": [...]}] —
                       program adi PROGRAM_ONEKLERI ile baslar VE grubu
                       PROGRAM_GRUPLARI'ndan biri; secenekler ayni kuralla
Baska her sey YASAK: /ro/selectedProgram (kaynaklar gerektigini
kanitlamadi), favori programlarini dogrudan baslatmak (bildirildigine gore
calismiyor; favori, kendi temel programi + kayitli secenekleriyle baslatilir
— ev/homeconnect_yerel/kahve.py), CleaningModes (temizlik/kirec/filtre),
ChildLock ve butun diger ayarlar (Favorite.* dahil), komutlar
(AbortProgram, AllowSoftwareUpdate, DeactivateWiFi, AcknowledgeEvent ...),
/ci, /ni, /iz, /ei yazmalari, GET/NOTIFY/RESPONSE ile yazma.

Bicim kurallari (hcpy HCDevice.test_feature: cihaz `uid`'in her deger
nesnesinde ILK anahtar olmasini istiyor):
  * /ro/values ogesi tam olarak {"uid", "value"}, bu sirayla;
  * activeProgram ogesi tam olarak {"program", "options"}, bu sirayla;
  * ayni UID iki kez yok; bos liste yok;
  * deger turu tarifle ayni: sayimda tamsayi uye (bool DEGIL — True == 1),
    mantiksalda bool, hacimde tamsayi ve (v - min) % adim == 0; metin
    secenekleri (DisplayName) hic yazilmaz.

Canli tarif (allDescriptionChanges / descriptionChange): makine secili
programa gore seceneklerin erisimini ve sinirlarini degistiriyor (gercek
dokum: bekleme modunda butun secenekler READ; secili
favori bir Americano iken FillQuantity 100-160 adim 20). /ro/values
yazmasi O AN secili programa uygulanir; bu yuzden canli tarif verildiyse
/ro/values icin ayrica ona da bakilir (erisim read/none ya da
available=false -> yasak; canli min/max/adim disi -> yasak). activeProgram
icindeki secenekler hedef programa aittir: canli tarife bakilmaz.
"""
import json

GUC_AYARI = "BSH.Common.Setting.PowerState"
GUC_DEGERLERI = ("On", "Standby")
PROGRAM_ONEKLERI = ("ConsumerProducts.CoffeeMaker.Program.Beverage.",
                    "ConsumerProducts.CoffeeMaker.Program.CoffeeWorld.")
PROGRAM_GRUPLARI = ("ConsumerProducts.CoffeeMaker.ProgramGroup.Beverages",
                    "ConsumerProducts.CoffeeMaker.ProgramGroup.CoffeeWorld")
# Kullanicinin degistirebilecegi icecek secenekleri. Program bunlardan
# hangisini "readwrite" diyorsa yalniz o yazilir.
YAZILABILIR_SECENEKLER = (
    "ConsumerProducts.CoffeeMaker.Option.BeanAmount",
    "ConsumerProducts.CoffeeMaker.Option.FillQuantity",
    "ConsumerProducts.CoffeeMaker.Option.MultipleBeverages",
    "ConsumerProducts.CoffeeMaker.Option.CoffeeMilkRatio",
    "ConsumerProducts.CoffeeMaker.Option.HotWaterTemperature",
    "ConsumerProducts.CoffeeMaker.Option.AromaSelect",
    "ConsumerProducts.CoffeeMaker.Option.BeverageSize",
)
_BASLATILAMAZ = ("none", "selectonly")      # program `execution` niteligi
_YAZILAMAZ_ERISIM = ("read", "none", "readstatic")
_MESAJ_ALANLARI = frozenset({"sID", "msgID", "resource", "version",
                             "action", "data"})


class YazmaYasak(Exception):
    """Bu mesaj cihaza GONDERILMEZ. (Bilerek OSError degil: baglanti hatasi
    sanilip yutulmasin.)"""


def _tamsayi_mi(deger):
    return isinstance(deger, int) and not isinstance(deger, bool)


def canli_yazilabilir_mi(degisiklik):
    """Canli tarif degisikligi (descriptionChange) secenegi su an yazilabilir
    gosteriyor mu; tarif yoksa profil gecerli -> True."""
    if not degisiklik:
        return True
    return (str(degisiklik.get("access") or "").lower()
            not in _YAZILAMAZ_ERISIM
            and degisiklik.get("available") is not False)


def izinli_program_mi(program):
    """Profil program kaydi baslatilabilir bir icecek mi?"""
    ad = program.get("ad") or ""
    return (ad.startswith(PROGRAM_ONEKLERI)
            and program.get("grup") in PROGRAM_GRUPLARI
            and program.get("mevcut") is not False
            and (program.get("calistirma") or "").lower()
            not in _BASLATILAMAZ)


def _yazilabilir_secenek_mi(kayit):
    return (kayit.get("ad") in YAZILABILIR_SECENEKLER
            and kayit.get("erisim") in ("readwrite", "writeonly")
            and kayit.get("mevcut") is not False
            and (kayit.get("icerik") != "metin"))


def deger_dogrula(kayit, deger):
    """Secenek kaydina (profil) gore deger gecerli mi; degilse YazmaYasak.
    Sayimda yalniz cihazin kabul ettigi uyeler (varsayilan bile listede
    yoksa yazilmaz: EspressoDoppio'nun varsayilan BeanAmount'u 100)."""
    ad = kayit.get("ad") or "uid %s" % kayit.get("uid")
    if kayit.get("degerler"):
        if not _tamsayi_mi(deger) or deger not in kayit["degerler"]:
            raise YazmaYasak("%s: %r izinli degerlerden degil (%s)"
                             % (ad, deger, ", ".join(
                                 "%s=%s" % (k, v) for k, v in
                                 sorted(kayit["degerler"].items()))))
        # program-ici min/max sayimi daraltir (Cappuccino CoffeeMilkRatio
        # sayimi 30-90, programda 60-80); adim sayimda uygulanmaz
        sinir_dogrula(ad, deger, kayit.get("min"), kayit.get("max"), None)
        return
    if kayit.get("icerik") == "mantiksal":
        if not isinstance(deger, bool):
            raise YazmaYasak("%s: mantiksal (true/false) olmali" % ad)
        return
    if kayit.get("icerik") in ("hacim", "tamsayi", "yuzde", "agirlik",
                               "sicaklik_c"):
        if not _tamsayi_mi(deger):
            raise YazmaYasak("%s: tamsayi olmali" % ad)
        sinir_dogrula(ad, deger, kayit.get("min"), kayit.get("max"),
                      kayit.get("adim"))
        return
    raise YazmaYasak("%s: bu tur deger yazilmaz (%s)"
                     % (ad, kayit.get("icerik")))


def sinir_dogrula(ad, deger, en_az, en_cok, adim):
    if en_az is not None and deger < en_az:
        raise YazmaYasak("%s: %s en az %s olabilir" % (ad, deger, en_az))
    if en_cok is not None and deger > en_cok:
        raise YazmaYasak("%s: %s en cok %s olabilir" % (ad, deger, en_cok))
    if adim:
        taban = en_az if en_az is not None else 0
        if (deger - taban) % adim:
            raise YazmaYasak("%s: %s, %s'den baslayip %s'er artmali"
                             % (ad, deger, taban, adim))


def _canli_sayi(degisiklik, alan):
    deger = (degisiklik or {}).get(alan)
    try:
        return None if deger is None or isinstance(deger, bool) else (
            int(deger) if float(deger).is_integer() else float(deger))
    except (TypeError, ValueError):
        return None


class YazmaIzni:
    """Profilden (profil.Aciklama) turetilen yazma izin listesi.

    guc_uid, guc_degerleri {deger: "On" | "Standby"}
    programlar   {program uid: {secenek uid: secenek kaydi}} — yalniz
                 baslatilabilir icecekler ve onlarin yazilabilir secenekleri
    """

    def __init__(self, aciklama):
        self.aciklama = aciklama
        self.guc_uid = aciklama.uid(GUC_AYARI)
        guc = aciklama.ayarlar.get(self.guc_uid) or {}
        self.guc_degerleri = {d: ad for d, ad in
                              (guc.get("degerler") or {}).items()
                              if ad in GUC_DEGERLERI}
        if self.guc_uid is None or set(self.guc_degerleri.values()) != set(
                GUC_DEGERLERI):
            raise ValueError("profilde PowerState On/Standby yok")
        self.programlar = {}
        for uid, program in aciklama.programlar.items():
            if izinli_program_mi(program):
                self.programlar[uid] = {
                    s["uid"]: s for s in program.get("secenekler", [])
                    if s.get("uid") is not None
                    and _yazilabilir_secenek_mi(s)}
        if not self.programlar:
            raise ValueError("profilde baslatilabilir icecek programi yok")

    def guc_degeri(self, acik):
        """True -> On'un ham degeri, False -> Standby'inki."""
        hedef = "On" if acik else "Standby"
        return next(d for d, ad in self.guc_degerleri.items() if ad == hedef)

    def secenek_kaydi(self, program, uid):
        secenekler = self.programlar.get(program)
        if secenekler is None:
            raise YazmaYasak("program %s izinli icecekler arasinda degil"
                             % self._ad(program))
        kayit = secenekler.get(uid)
        if kayit is None:
            raise YazmaYasak("%s bu icecekte yazilabilir bir secenek degil"
                             % self._ad(uid))
        return kayit

    def _ad(self, uid):
        return self.aciklama.ad(uid) or "uid %r" % (uid,)

    # --- kapi ---

    def denetle(self, mesaj, program=None, canli=None):
        """mesaj izin listesinde degilse YazmaYasak. program: /ro/values
        secenek yazmasinin hedef icecegi (uid). canli: {uid: tarif
        degisikligi} (oturum.aciklama_degisiklikleri())."""
        eylem, kaynak = mesaj.get("action"), mesaj.get("resource")
        if eylem != "POST":
            raise YazmaYasak("%s %s cihaza gonderilmez" % (eylem, kaynak))
        if set(mesaj) - _MESAJ_ALANLARI:
            raise YazmaYasak("mesajda beklenmeyen alan: %s"
                             % sorted(set(mesaj) - _MESAJ_ALANLARI))
        veri = mesaj.get("data")
        if not isinstance(veri, list) or not veri:
            raise YazmaYasak("POST %s: veri bos ya da liste degil" % kaynak)
        if kaynak == "/ro/values":
            self._degerler(veri, program, canli or {})
        elif kaynak == "/ro/activeProgram":
            self._baslat(veri, program)
        else:
            raise YazmaYasak("POST %s yazma izin listesinde yok" % kaynak)

    def _ogeler(self, liste):
        """[{uid, value}] bicimi; [(uid, value)] doner."""
        if not isinstance(liste, list):
            raise YazmaYasak("secenekler liste olmali")
        ciftler, gorulen = [], set()
        for oge in liste:
            if not isinstance(oge, dict) or list(oge) != ["uid", "value"]:
                raise YazmaYasak("her oge tam olarak {uid, value} olmali "
                                 "(uid once)")
            uid = oge["uid"]
            if not _tamsayi_mi(uid):
                raise YazmaYasak("uid tamsayi olmali: %r" % (uid,))
            if uid in gorulen:
                raise YazmaYasak("%s iki kez yazilamaz" % self._ad(uid))
            gorulen.add(uid)
            ciftler.append((uid, oge["value"]))
        return ciftler

    def _degerler(self, veri, program, canli):
        ciftler = self._ogeler(veri)
        if any(uid == self.guc_uid for uid, _ in ciftler):
            if len(ciftler) != 1:
                raise YazmaYasak("PowerState tek basina yazilir")
            deger = ciftler[0][1]
            if not _tamsayi_mi(deger) or deger not in self.guc_degerleri:
                raise YazmaYasak("PowerState yalniz On ya da Standby olabilir"
                                 " (%r)" % (deger,))
            self._canli_erisim(self.guc_uid, canli.get(self.guc_uid))
            return
        if program is None:
            raise YazmaYasak("secenek yazmak icin hedef icecek gerekli")
        for uid, deger in ciftler:
            kayit = self.secenek_kaydi(program, uid)
            deger_dogrula(kayit, deger)
            degisiklik = canli.get(uid)
            self._canli_erisim(uid, degisiklik)
            if degisiklik and not isinstance(deger, bool):
                sinir_dogrula("%s (makinedeki secili icecek icin)"
                              % self._ad(uid), deger,
                              _canli_sayi(degisiklik, "min"),
                              _canli_sayi(degisiklik, "max"),
                              None if kayit.get("degerler") else
                              _canli_sayi(degisiklik, "stepSize"))

    def _canli_erisim(self, uid, degisiklik):
        if not degisiklik:
            return
        erisim = str(degisiklik.get("access") or "").lower()
        if erisim in _YAZILAMAZ_ERISIM:
            raise YazmaYasak("%s su an makinede yazilamaz (erisim %s)"
                             % (self._ad(uid), erisim))
        if degisiklik.get("available") is False:
            raise YazmaYasak("%s su an makinede kullanilamaz"
                             % self._ad(uid))

    def _baslat(self, veri, program):
        if len(veri) != 1 or not isinstance(veri[0], dict) or list(
                veri[0]) != ["program", "options"]:
            raise YazmaYasak("activeProgram verisi tam olarak "
                             "[{program, options}] olmali")
        hedef = veri[0]["program"]
        if not _tamsayi_mi(hedef) or hedef not in self.programlar:
            raise YazmaYasak("%s baslatilamaz (yalniz icecek programlari)"
                             % self._ad(hedef))
        if program is not None and program != hedef:
            raise YazmaYasak("hedef icecek ile baslatilan program farkli")
        for uid, deger in self._ogeler(veri[0]["options"]):
            deger_dogrula(self.secenek_kaydi(hedef, uid), deger)


def yazi(mesaj):
    """Mesajin tek satirlik gorunumu (ekrana: neyin gidecegi)."""
    govde = mesaj.get("data")
    return "%s %s %s" % (mesaj.get("action"), mesaj.get("resource"),
                         json.dumps(govde[0] if isinstance(govde, list)
                                    and len(govde) == 1
                                    and mesaj.get("resource")
                                    == "/ro/activeProgram" else govde,
                                    separators=(", ", ": ")))
