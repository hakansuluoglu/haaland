"""Arka plan gurultusune gore uyarlanan konusma esigi (cihaz uyandirmasi turu).

VARSAYILAN: KAPALI, yalniz OLCER. Her turda arka plan tabani olculur ve kayda
yazilir ("arka plan: taban ..."), ama esikler bugunku sabit degerlerdir.
Uyarlamayi acmak icin: SES_UYARLAMALI_ESIK=1.

Gozlem (canli kayit, TEK tur): kullanicinin ~1 sn'lik cumlesinden
sonra 0.03-0.06 seviyesinde (tepe seviyesinin ~%25'i) ses ~2,5 sn daha
"konusma" sayildi; cumle gec kapandi ve dokumde bir kelime bozuk cikti.
Sabit kural "tepenin %20'sinin ustu konusmadir" bu sesi eleyemiyor.
NEDENI KESIN DEGIL: kayitta yalniz seviyeler var, ses yok. Klima / hava
temizleyici gurultusu + VAD'in konusmadan sonra gurultude "konusma" demeye
devam etmesi bir aciklama; TV ya da ikinci bir ses de olabilir. Bu yuzden
uyarlama dogrulanana kadar kapali gelir.

Kural: dugum uyandiktan sonra, kullanici KONUSMAYA BASLAMADAN once gelen
konusma-disi parcalarin medyani o turun arka plan tabanidir. Taban
olculduyse (uyarlama acikken):

    baslangic esigi = max(CIHAZ_ESIK, BAS_KAT x taban)
    devam esigi     = max(CIHAZ_ESIK, CIHAZ_ORAN x tepe, SON_KAT x taban),
                      ama en cok UST_ORAN x tepe

Sakin odada (taban ~0.005) ikisi de bugunku degerlerdir: davranis degismez.
Yalniz arka plan olculebilir sekilde yuksekse sikilasir. UST_ORAN siniri
guvenlik payidir: tepenin %40'inin ustundeki ses her kosulda konusma sayilir.

Risk (acmadan once bil): gurultulu odada ilk kelimesini yuksek, devamini
tepenin %40'inin altinda ve ~0,75 sn boyunca kisik soyleyen kullanicinin
cumlesi erken kesilebilir. Kayittaki 22 turun seviye izleri bu kuraldan
gecirildi: VAD modeline gore 19-22'si birebir ayni kaldi, hicbirinde soz
kirpilmadi; erken biten tek tur yukaridaki turdur.

Tur ici taban (gercek kayit: muzik + TV acikken 4 komutta soz
~2,5 sn'de bitti, tur 8-10 sn acik kaldi): arka planda KONUSMA / muzik
varken VAD ona da "konusma" der -> konusma-oncesi olcum hic olusmaz ve
yukaridaki kural devreye girmez. O durumda taban, turun BASINDAKI zayif
parcalarin medyanidir: ilk guclu parcadan (seviyesi tepenin ZAYIF_ORAN kati
ve ustu = kullanicinin sozu) ONCE gelenler; en az EN_AZ_TUR parca ister.
Yalniz DEVAM esigini etkiler (baslangic ayni).

Neden yalniz bastakiler: soz basladiktan sonraki zayif parcalar kullanicinin
kendi kisik heceleri olabilir (sakin odada "0.25 0.06 0.05 0.27 0.07 0.06
0.08 0.07 0.20" gibi bir cumle); onlar tabana girerse esik yukselir ve cumle
ortasindan kesilir.

Sinirlar (bilerek):
- Taban yalniz O TURDA olculur (onceki turdan tasinmaz: klima kapanmis
  olabilir). Uyaninca hemen (ilk parcada) yuksek sesle baslayan komutta
  bastaki zayif parca yoktur -> uyarlama yok, bugunku davranis (arka planda
  konusma varsa tur yine uzar).
- Kullanicinin sesini arka plandaki konusmadan AYIRMAZ: yalniz "en yuksek
  ses sustu" anini yakalar. Arka plan kullanici kadar yuksekse (tepenin
  %40'i ustu) tur uzar; arka plan kullanicidan YUKSEKSE tur kullanici
  bitirmeden kapanabilir (salon, TV reklami izi: 3 sn'de kapanirdi).
- Risk: sakin odada uyaninca hemen KISIK baslayip (>= 0,5 sn, tepenin
  yarisinin alti) sonra yukselen, ardindan >= 0,75 sn tepenin %40'inin
  altinda suren cumle erken kesilebilir. Ayrinti: ses/olcum.py senaryolari.
"""
import statistics

BAS_KAT = 1.5     # konusma baslangici: tabanin bu kati
SON_KAT = 2.5     # konusma devami / bitisi: tabanin bu kati
UST_ORAN = 0.4    # devam esigi tepenin bu oranini asamaz
EN_AZ_ORNEK = 2   # bu kadar olcum olmadan taban yok sayilir
PENCERE = 12      # son bu kadar konusma-disi parca (3 sn)
ZAYIF_ORAN = 0.5  # tur ici taban: tepenin bu kati ve ustu "guclu" (soz)
EN_AZ_TUR = 2     # tur ici taban: ilk guclu parcadan once en az bu kadar parca


class UyarlamaliEsik:
    """etkin=False: yalniz olcer (taban, uyarlanmis_* degerleri kayit icin
    hesaplanir), baslangic()/devam() bugunku sabit kurali dondurur."""

    def __init__(self, taban_esik=None, oran=None, bas_kat=BAS_KAT,
                 son_kat=SON_KAT, ust_oran=UST_ORAN, en_az_ornek=EN_AZ_ORNEK,
                 pencere=PENCERE, etkin=True, zayif_oran=ZAYIF_ORAN,
                 en_az_tur=EN_AZ_TUR):
        self.etkin = etkin
        if taban_esik is None or oran is None:
            from ses import dinleyici
            taban_esik = dinleyici.CIHAZ_ESIK if taban_esik is None else taban_esik
            oran = dinleyici.CIHAZ_ORAN if oran is None else oran
        self._taban_esik = taban_esik
        self._oran = oran
        self._bas_kat = bas_kat
        self._son_kat = son_kat
        self._ust_oran = ust_oran
        self._en_az = en_az_ornek
        self._pencere = pencere
        self._zayif_oran = zayif_oran
        self._en_az_tur = en_az_tur
        self._ornekler = []
        self._tur = []

    def sifirla(self):
        """Yeni tur: onceki turun olcumu tasinmaz."""
        self._ornekler = []
        self._tur = []

    def tur_parcasi(self, enerji):
        """Turun HER parcasinin seviyesi (konusma olsun olmasin)."""
        if enerji > 0.0:   # ag sustu (sifir dolu parca): olcum degil
            self._tur.append(enerji)

    def tur_tabani(self, tepe):
        """Konusma-oncesi olcum yokken: turun BASINDAKI zayif parcalarin
        medyani — ilk guclu parcadan (tepenin zayif_oran kati ve ustu) once
        gelenler (arka plandaki konusma / muzik). Yeterli parca yoksa None.
        Soz basladiktan sonraki zayif parcalar sayilmaz (kullanicinin kendi
        kisik heceleri olabilir)."""
        guclu = self._zayif_oran * tepe
        bastaki = []
        for e in self._tur:
            if e >= guclu:
                break
            bastaki.append(e)
        if len(bastaki) < self._en_az_tur:
            return None
        return statistics.median(bastaki)

    def arka_plan(self, enerji):
        """Konusma baslamadan once gelen konusma-disi parcanin seviyesi."""
        if enerji <= 0.0:
            return  # ag sustu (sifir dolu parca): olcum degil
        self._ornekler.append(enerji)
        del self._ornekler[:-self._pencere]

    def taban(self):
        if len(self._ornekler) < self._en_az:
            return None
        return statistics.median(self._ornekler)

    def baslangic(self):
        """Konusma baslangici icin enerji esigi."""
        return self.uyarlanmis_baslangic() if self.etkin else self._taban_esik

    def devam(self, tepe):
        """Cumle icindeyken: bu seviyenin altindaki parca konusma sayilmaz."""
        if self.etkin:
            return self.uyarlanmis_devam(tepe)
        return self._oran * tepe  # bugunku sabit kural, birebir

    def uyarlanmis_baslangic(self):
        taban = self.taban()
        if taban is None:
            return self._taban_esik
        return max(self._taban_esik, self._bas_kat * taban)

    def uyarlanmis_devam(self, tepe):
        bugunku = max(self._taban_esik, self._oran * tepe)
        taban = self.taban()
        if taban is None:
            taban = self.tur_tabani(tepe)
        if taban is None:
            return bugunku
        ust = max(bugunku, self._ust_oran * tepe)
        return min(max(bugunku, self._son_kat * taban), ust)


def ortamdan_kur(ortam=None):
    """Her zaman olcen bir UyarlamaliEsik; esikleri yalniz
    SES_UYARLAMALI_ESIK=1 ise uyarlar (varsayilan: kapali, yalniz olcum)."""
    import os
    ortam = os.environ if ortam is None else ortam
    return UyarlamaliEsik(etkin=ortam.get("SES_UYARLAMALI_ESIK") == "1")
