"""Muzik analizcisi: ses parcalari girer; seviye, bantlar, vurus izgarasi,
tempo ve isik stili onerisi cikar. SAF modul: ag yok, dosya yok, saat yok,
is parcacigi yok — zaman yalniz islenen ornek sayisidir. Tek bagimlilik
numpy (Linux/Raspberry Pi'de de ayni calisir).

Yaziya dokme (STT) YOK, bulut YOK: buraya giren ses hicbir yere gitmez.

Nasil calisir (kare = 10 ms adim, 32 ms pencere, saniyede 100 FFT):
  seviye     kare RMS'i -> dB; son duyulan tepeye GORE 0..1 (mutlak degil:
             dugumun otomatik kazanci mutlak seviyeyi duzlestirir)
  bantlar    bas (60-250 Hz) / orta (250-2000) / tiz (2000-7600) guc paylari
  baslangic  20 log-aralikli bantta log-guc artisi ("spektral aki"); log
             oldugu icin kazançtan bagimsiz. Yerel tepe = nota/vurus baslangici
  tempo      aki zarfinin son 8 sn'sinin otokorelasyonu, 60-200 BPM, 120
             BPM cevresine agirlik (yari/cift tempo belirsizligini cozer)
  izgara     zarf tempo periyoduna katlanir -> son vurusun yeri; sonraki
             vuruslar TAHMIN edilir (vurus_ornek + k * periyot_ornek)
  enerji     0..1 "hareketlilik": baslangic sikligi + (vurus netligi x
             tempo) + aki ortalamasi  ->  StilSecici (gecikmeli karar)

Olculen yuk (bkz. arac/muzik_prova): gercek zamanin birkac yuz kati hizli;
Raspberry Pi 4'te tek cekirdegin birkac yuzdesi.

Sinirlar: tempo yari/cift katina oturabilir; "sessiz" esigi mutlak
bir RMS'tir ve gercek dugumde AYARLANMALIDIR (MUZIK_SESSIZ_ESIK).
"""
import math

import numpy as np

ORNEK_HIZI = 16000
ADIM = 160          # 10 ms
PENCERE = 512       # 32 ms
KARE_HIZI = ORNEK_HIZI / ADIM

# Bu RMS'in altinda oda "sessiz" sayilir. Dayanak: dinleyicideki canli
# olcum (acik TV dugumde 0.003-0.018). Dugumde dogrulanmadi.
SESSIZ_ESIK = 0.0012
SESSIZ_GIRIS_SN = 1.5       # bu kadar esik alti -> sessiz
SEVIYE_ARALIGI_DB = 18.0    # tepe - bu = seviye 0
TEPE_DUSUS_DB_SN = 1.0      # tepe izleyici saniyede bu kadar iner

AKI_FARK_KARE = 3           # aki = simdiki kare - 3 onceki (30 ms)
AKI_YUMUSATMA_KARE = 3      # bant gucu bu kadar karede ortalanir
AKI_ESIK = 0.10             # bant basina sayilan en kucuk artis (1 dB)
BASLANGIC_EN_AZ_AKI = 1.0   # bundan zayif tepe baslangic sayilmaz
BAS_BANT_SAYISI = 3         # en alttaki 3 bant (~94-470 Hz) = "bas akisi"
BAS_FAZ_AGIRLIGI = 3.0      # vurus yerini bulurken bas akisinin ek agirligi
IZGARA_ATLAMA_ORANI = 1.3   # yeni vurus yeri bu kat guclu degilse eskisi kalir
ZARF_EN_AZ_OYNAMA = 0.08    # zarfin std'si bunun altindaysa tempo aranmaz
ZARF_SN = 8.0               # tempo / ozellik penceresi
TEMPO_ARALIK_KARE = 50      # 0.5 sn'de bir tempo hesabi
FAZ_ARALIK_KARE = 10        # 0.1 sn'de bir vurus izgarasi
BPM_EN_AZ, BPM_EN_COK = 60.0, 200.0
BPM_ORTA = 120.0            # agirlik merkezi
BPM_YAYILIM_OKTAV = 0.9
NETLIK_ESIK = 0.12          # bunun altinda "vurus yok"
# Aki tepesi gercek baslangictan bu kadar ornek SONRA gorulur (pencere
# dolmasi); tik iziyle olculup duzeltme olarak cikarilir.
AKI_GECIKME_ORNEK = 384

BASLANGIC_ARALIK_KARE = 8   # iki baslangic arasi en az 80 ms
BASLANGIC_KOMSU = 3         # yerel tepe: +-30 ms

AKI_ORT_ARALIGI = (0.3, 1.5)  # ortalama aki -> 0..1 ("ses ne kadar hareketli")
STILLER = ("enerjik", "notr", "sakin")
# enerji esikleri (giris / cikis ayri: sinirda gidip gelmesin)
ENERJIK_GIRIS, ENERJIK_CIKIS = 0.60, 0.50
SAKIN_GIRIS, SAKIN_CIKIS = 0.30, 0.40
STIL_BEKLEME_SN = 6.0       # aday bu kadar surmeden stil degismez
STIL_KALMA_SN = 15.0        # bir stil en az bu kadar surer


_ZARF_YUMUSATICI = np.hanning(7)[1:-1] / np.hanning(7)[1:-1].sum()


def _oran(deger, alt, ust):
    """deger'i [alt, ust] -> [0, 1]'e dogrusal sikistirir."""
    if ust == alt:
        return 0.0
    return max(0.0, min(1.0, (deger - alt) / (ust - alt)))


class Analiz:
    """Analizcinin anlik goruntusu (yalniz veri)."""

    __slots__ = ("ornek", "sure_sn", "rms", "seviye", "bas", "orta", "tiz",
                 "sessiz", "sessiz_sn", "baslangic_sayisi", "baslangic_hizi",
                 "tempo_bpm", "netlik", "vurus_ornek", "periyot_ornek",
                 "enerji", "stil")

    def __init__(self, **alanlar):
        for ad in self.__slots__:
            setattr(self, ad, alanlar.get(ad))

    def sozluk(self):
        return {ad: getattr(self, ad) for ad in self.__slots__}


class StilSecici:
    """enerji (0..1) -> stil; gecikmeli ve yapiskan.

    Aday stil STIL_BEKLEME_SN boyunca kesintisiz surmeli VE simdiki stil en
    az STIL_KALMA_SN yasamis olmali; yoksa isik birkac saniyede bir karakter
    degistirir. Ilk karar yalniz beklemeyi bekler."""

    def __init__(self, bekleme_sn=STIL_BEKLEME_SN, kalma_sn=STIL_KALMA_SN):
        self.stil = None
        self._bekleme = bekleme_sn
        self._kalma = kalma_sn
        self._stil_ani = None
        self._aday = None
        self._aday_ani = None

    def _aday_bul(self, enerji):
        simdiki = self.stil
        if simdiki == "enerjik":
            if enerji >= ENERJIK_CIKIS:
                return "enerjik"
        elif enerji >= ENERJIK_GIRIS:
            return "enerjik"
        if simdiki == "sakin":
            if enerji <= SAKIN_CIKIS:
                return "sakin"
        elif enerji <= SAKIN_GIRIS:
            return "sakin"
        return "notr"

    def guncelle(self, enerji, an_sn):
        """Yeni enerji olcumu; gecerli stili dondurur (None: henuz karar yok)."""
        aday = self._aday_bul(enerji)
        if aday == self.stil:
            self._aday = None
            return self.stil
        if aday != self._aday:
            self._aday, self._aday_ani = aday, an_sn
        surdu = an_sn - self._aday_ani >= self._bekleme
        yasadi = (self.stil is None
                  or an_sn - self._stil_ani >= self._kalma)
        if surdu and yasadi:
            self.stil, self._stil_ani, self._aday = aday, an_sn, None
        return self.stil

    def sifirla(self):
        self.stil = self._stil_ani = self._aday = self._aday_ani = None


def _bant_matrisi(n_bant=12, alt_kutu=3, ust_kutu=244, en_az_kutu=4):
    """Log aralikli dikdortgen bantlar: (n_bant x PENCERE/2+1) 0/1 matrisi.

    Kutu = 31.25 Hz; 94 Hz - 7.6 kHz. Her bant en az 4 kutu genisliginde:
    tek kutuluk dar bantlar, uzun bas notalarinda (iki yakin perde ayni
    pencereye dusunce) sahte dalgalanma uretiyor ve "vurus" saniliyordu."""
    hedef = np.geomspace(alt_kutu, ust_kutu, n_bant + 1)
    kenarlar = [alt_kutu]
    for i in range(1, n_bant + 1):
        kenarlar.append(max(kenarlar[-1] + en_az_kutu, int(round(hedef[i]))))
    matris = np.zeros((n_bant, PENCERE // 2 + 1))
    for i in range(n_bant):
        matris[i, kenarlar[i]:min(kenarlar[i + 1], PENCERE // 2 + 1)] = 1.0
    return matris


class MuzikAnalizci:
    def __init__(self, sessiz_esik=SESSIZ_ESIK, secici=None):
        self._sessiz_esik = float(sessiz_esik)
        self._pencere = np.hanning(PENCERE)
        # sum(bantlar) ~= mean(x^2) olsun diye (Parseval)
        self._olcek = 2.0 / (PENCERE * float(np.sum(self._pencere ** 2)))
        self._bantlar = _bant_matrisi()
        self._taban = self._sessiz_esik ** 2 / len(self._bantlar)
        frekans = np.fft.rfftfreq(PENCERE, 1.0 / ORNEK_HIZI)
        self._bas_m = (frekans >= 60) & (frekans < 250)
        self._orta_m = (frekans >= 250) & (frekans < 2000)
        self._tiz_m = (frekans >= 2000) & (frekans < 7600)
        self._secici = secici or StilSecici()
        self._zarf_boy = int(ZARF_SN * KARE_HIZI)
        self.sifirla()

    def sifirla(self):
        self._tampon = np.zeros(0, dtype=np.float32)
        self._ornek = 0          # islenen (kareye girmis) son ornek
        self._beslenen = 0       # toplam beslenen ornek
        self._kare = 0
        self._lb_gecmis = []     # son AKI_FARK_KARE+1 log-bant vektoru
        self._guc_gecmis = []    # son AKI_YUMUSATMA_KARE bant gucu
        self._aki = np.zeros(self._zarf_boy)   # halka degil: kaydirmali
        self._aki_bas = np.zeros(self._zarf_boy)  # yalniz alt bantlar
        self._aki_dolu = 0
        self._rms = 0.0
        self._rms_yavas = 0.0
        self._db_yumusak = -120.0
        self._tepe_db = -120.0
        self._seviye = 0.0
        self._pay = [0.0, 0.0, 0.0]
        self._sessiz = True
        self._sessiz_kare = int(SESSIZ_GIRIS_SN * KARE_HIZI)
        self._sessiz_basi_kare = 0
        self._baslangiclar = []  # kare numaralari (son ZARF_SN)
        self._baslangic_sayisi = 0
        self._son_baslangic_kare = -10 ** 9
        self._tempo_bpm = None
        self._tempo_aday = None
        self._tempo_aday_sayisi = 0
        self._netlik = 0.0
        self._vurus_ornek = None
        self._periyot_ornek = None
        self._enerji = 0.0
        self._secici.sifirla()

    # --- besleme ---

    def besle(self, ornekler):
        """Herhangi uzunlukta float32 [-1, 1] ses. Bir sey dondurmez."""
        ornekler = np.asarray(ornekler, dtype=np.float32).ravel()
        if not len(ornekler):
            return
        self._beslenen += len(ornekler)
        self._tampon = (np.concatenate([self._tampon, ornekler])
                        if len(self._tampon) else ornekler)
        bas = 0
        while len(self._tampon) - bas >= PENCERE:
            self._kare_isle(self._tampon[bas:bas + PENCERE])
            bas += ADIM
        if bas:
            self._tampon = self._tampon[bas:]

    def _kare_isle(self, x):
        self._kare += 1
        self._ornek = PENCERE + (self._kare - 1) * ADIM
        rms = float(np.sqrt(np.mean(x * x)))
        self._rms = rms
        guc = np.abs(np.fft.rfft(x * self._pencere)) ** 2 * self._olcek

        # seviye: tepeye gore
        a = 1.0 - math.exp(-1.0 / (0.15 * KARE_HIZI))
        db = 20.0 * math.log10(rms + 1e-9)
        self._db_yumusak += a * (db - self._db_yumusak)
        self._tepe_db = max(self._db_yumusak,
                            self._tepe_db - TEPE_DUSUS_DB_SN / KARE_HIZI)
        self._seviye = _oran(self._db_yumusak,
                             self._tepe_db - SEVIYE_ARALIGI_DB, self._tepe_db)

        # sessizlik (yavas RMS, giris/cikis ayri esik)
        b = 1.0 - math.exp(-1.0 / (0.5 * KARE_HIZI))
        self._rms_yavas += b * (rms - self._rms_yavas)
        if self._rms_yavas < self._sessiz_esik * (1.5 if self._sessiz else 1.0):
            if self._sessiz_kare == 0:
                self._sessiz_basi_kare = self._kare
            self._sessiz_kare += 1
        else:
            self._sessiz_kare = 0
        self._sessiz = self._sessiz_kare >= int(SESSIZ_GIRIS_SN * KARE_HIZI)

        # bant paylari
        toplam = float(guc[self._bas_m].sum() + guc[self._orta_m].sum()
                       + guc[self._tiz_m].sum()) + 1e-15
        c = 1.0 - math.exp(-1.0 / (0.1 * KARE_HIZI))
        for i, maske in enumerate((self._bas_m, self._orta_m, self._tiz_m)):
            self._pay[i] += c * (float(guc[maske].sum()) / toplam
                                 - self._pay[i])

        # spektral aki: bant gucleri 3 karede yumusatilir (gurultunun
        # rastgele oynamasi "baslangic" sayilmasin), log alinir, 30 ms
        # onceki degerle farkin AKI_ESIK'i asan arti kismi toplanir.
        self._guc_gecmis.append(self._bantlar @ guc)
        if len(self._guc_gecmis) > AKI_YUMUSATMA_KARE:
            self._guc_gecmis.pop(0)
        lb = np.log10(sum(self._guc_gecmis) / len(self._guc_gecmis)
                      + self._taban)
        self._lb_gecmis.append(lb)
        aki = aki_bas = 0.0
        if len(self._lb_gecmis) > AKI_FARK_KARE:
            fark = np.maximum(lb - self._lb_gecmis[0] - AKI_ESIK, 0.0)
            aki = float(fark.sum())
            aki_bas = float(fark[:BAS_BANT_SAYISI].sum())
            self._lb_gecmis.pop(0)
        self._aki_bas[:-1] = self._aki_bas[1:]
        self._aki_bas[-1] = aki_bas
        self._aki[:-1] = self._aki[1:]
        self._aki[-1] = aki
        self._aki_dolu = min(self._zarf_boy, self._aki_dolu + 1)

        self._baslangic_ara()
        if self._kare % FAZ_ARALIK_KARE == 0:
            if self._kare % TEMPO_ARALIK_KARE == 0:
                self._tempo_hesapla()
                self._enerji_hesapla()
            self._izgara_hesapla()

    # --- baslangic (onset) ---

    def _baslangic_ara(self):
        """Aday = BASLANGIC_KOMSU kare onceki deger; yerel tepe ve yerel
        ortalamanin belirgin ustundeyse baslangic sayilir."""
        k = BASLANGIC_KOMSU
        if self._aki_dolu < 2 * k + 1:
            return
        aday = self._aki[-1 - k]
        komsu = self._aki[-1 - 2 * k:]
        if aday < komsu.max() or aday <= 0:
            return
        yerel = self._aki[-min(self._aki_dolu, int(1.5 * KARE_HIZI)):]
        if (aday < yerel.mean() + 2.0 * yerel.std()
                or aday < BASLANGIC_EN_AZ_AKI):
            return
        kare = self._kare - k
        if kare - self._son_baslangic_kare < BASLANGIC_ARALIK_KARE:
            return
        self._son_baslangic_kare = kare
        self._baslangic_sayisi += 1
        self._baslangiclar.append(kare)
        sinir = self._kare - self._zarf_boy
        while self._baslangiclar and self._baslangiclar[0] < sinir:
            self._baslangiclar.pop(0)

    # --- tempo ---

    def _tempo_hesapla(self):
        n = self._aki_dolu
        if n < int(3.0 * KARE_HIZI) or self._sessiz:
            self._netlik = 0.0
            if self._sessiz:
                self._tempo_bpm = self._tempo_aday = None
                self._vurus_ornek = self._periyot_ornek = None
            return
        # 5 karelik yumusatma: dar tepeler yarim-kare gecikmelerde (orn.
        # 160 BPM = 37.5 kare) iki komsuya bolunup zayif gorunmesin.
        x = np.convolve(self._aki[-n:], _ZARF_YUMUSATICI, mode="same")
        x = x - x.mean()
        izge = np.fft.rfft(x, 2 * n)
        oto = np.fft.irfft(izge * np.conj(izge))[:n]
        if oto[0] / n < ZARF_EN_AZ_OYNAMA ** 2:
            # zarf neredeyse duz (uzun ped, ugultu): kucuk dalgaciklarin
            # otokorelasyonu sahte "tempo" verir.
            self._netlik = 0.0
            self._tempo_aday, self._tempo_aday_sayisi = None, 0
            return
        en_az = int(math.floor(60.0 * KARE_HIZI / BPM_EN_COK))
        en_cok = min(int(math.ceil(60.0 * KARE_HIZI / BPM_EN_AZ)), n // 2)
        gecikmeler = np.arange(en_az, en_cok + 1)
        r = oto[gecikmeler] / oto[0] * (n / (n - gecikmeler))
        merkez = 60.0 * KARE_HIZI / BPM_ORTA
        agirlik = np.exp(-0.5 * (np.log2(gecikmeler / merkez)
                                 / BPM_YAYILIM_OKTAV) ** 2)
        i = int(np.argmax(r * agirlik))
        netlik = float(max(0.0, min(1.0, r[i])))
        gecikme = float(gecikmeler[i])
        if 0 < i < len(r) - 1:  # parabolik ince ayar
            y0, y1, y2 = r[i - 1], r[i], r[i + 1]
            payda = y0 - 2 * y1 + y2
            if payda < 0:
                gecikme += 0.5 * (y0 - y2) / payda
        self._netlik = netlik
        if netlik < NETLIK_ESIK:
            self._tempo_aday, self._tempo_aday_sayisi = None, 0
            return
        bpm = 60.0 * KARE_HIZI / gecikme
        self._tempo_izle(bpm)

    def _tempo_izle(self, bpm):
        """Tek bir sapkin olcum tempoyu degistirmesin: yeni deger ust uste
        iki kez gorulunce benimsenir; yakin degerler yumusatilir."""
        simdiki = self._tempo_bpm
        if simdiki is not None and abs(bpm - simdiki) / simdiki < 0.05:
            self._tempo_bpm = simdiki + 0.4 * (bpm - simdiki)
            self._tempo_aday, self._tempo_aday_sayisi = None, 0
            return
        aday = self._tempo_aday
        if aday is not None and abs(bpm - aday) / aday < 0.05:
            self._tempo_aday_sayisi += 1
            self._tempo_aday = 0.5 * (aday + bpm)
        else:
            self._tempo_aday, self._tempo_aday_sayisi = bpm, 1
        gereken = 2 if simdiki is None else 3
        if self._tempo_aday_sayisi >= gereken:
            self._tempo_bpm = self._tempo_aday
            self._tempo_aday, self._tempo_aday_sayisi = None, 0

    # --- vurus izgarasi ---

    def _izgara_hesapla(self):
        if self._tempo_bpm is None or self._netlik < NETLIK_ESIK:
            if self._tempo_bpm is None:
                self._vurus_ornek = self._periyot_ornek = None
            return
        periyot = 60.0 * KARE_HIZI / self._tempo_bpm  # kare
        n = min(self._aki_dolu, int(6.0 * KARE_HIZI))
        # Vurusun YERI icin alt bantlara ek agirlik: kick basta, hat/bas
        # cizgisi ara vurustadir; duz toplam ara vurusa kilitlenebiliyor.
        zarf = self._aki[-n:] + BAS_FAZ_AGIRLIGI * self._aki_bas[-n:]
        yas = np.arange(n - 1, -1, -1, dtype=float)  # en yeni kare = 0
        kutu_sayisi = max(8, int(round(periyot)))
        kutu = np.floor((yas % periyot) / periyot * kutu_sayisi).astype(int)
        kutu = np.minimum(kutu, kutu_sayisi - 1)
        puan = np.bincount(kutu, weights=zarf * np.exp(-yas / (4 * KARE_HIZI)),
                           minlength=kutu_sayisi)
        i = int(np.argmax(puan))
        # Sureklilik: onceki izgaranin ongordugu yer hala guclu ise orada
        # kal. Vurus ile ara vurus yakin puan aldiginda izgara ikisi arasinda
        # ziplamasin (isik bir vurusta bir "ve"de yanmasin).
        if self._vurus_ornek is not None:
            beklenen_kare = ((self._ornek - AKI_GECIKME_ORNEK
                              - self._vurus_ornek) / ADIM) % periyot
            b = int(beklenen_kare / periyot * kutu_sayisi) % kutu_sayisi
            uzaklik = min((i - b) % kutu_sayisi, (b - i) % kutu_sayisi)
            if uzaklik > max(2, int(0.12 * kutu_sayisi)):
                komsu = [(b + k) % kutu_sayisi for k in (-2, -1, 0, 1, 2)]
                yerel = max(komsu, key=lambda k: puan[k])
                if puan[i] < IZGARA_ATLAMA_ORANI * puan[yerel]:
                    i = yerel
        y0, y1, y2 = puan[i - 1], puan[i], puan[(i + 1) % kutu_sayisi]
        kayma = 0.0
        payda = y0 - 2 * y1 + y2
        if payda < 0:
            kayma = max(-0.5, min(0.5, 0.5 * (y0 - y2) / payda))
        faz_kare = (i + 0.5 + kayma) * periyot / kutu_sayisi
        self._periyot_ornek = periyot * ADIM
        self._vurus_ornek = (self._ornek - faz_kare * ADIM
                             - AKI_GECIKME_ORNEK)

    # --- enerji / stil ---

    def _enerji_hesapla(self):
        if self._sessiz:
            self._enerji = 0.0
            return
        sure = min(self._aki_dolu, self._zarf_boy) / KARE_HIZI
        hiz = len(self._baslangiclar) / max(1.0, sure)
        aki_ort = float(self._aki[-self._aki_dolu:].mean())
        bpm = self._tempo_bpm or 0.0
        # Yari tempoya oturmus hizli parca (orn. 174 BPM -> 87): vurus
        # basina 3+ baslangic varsa enerji hesabinda tempo ikiye katlanir.
        if 0 < bpm < 100.0 and hiz / (bpm / 60.0) >= 3.0:
            bpm *= 2.0
        ritim = _oran(self._netlik, 0.15, 0.50) * _oran(bpm, 95.0, 125.0)
        enerji = (0.30 * _oran(hiz, 0.8, 4.0) + 0.50 * ritim
                  + 0.20 * _oran(aki_ort, AKI_ORT_ARALIGI[0],
                                 AKI_ORT_ARALIGI[1]))
        self._enerji += 0.5 * (enerji - self._enerji)
        if self._aki_dolu >= int(4.0 * KARE_HIZI):
            self._secici.guncelle(self._enerji, self._ornek / ORNEK_HIZI)

    # --- cikti ---

    def baslangic_hizi(self):
        sure = min(self._aki_dolu, self._zarf_boy) / KARE_HIZI
        return len(self._baslangiclar) / max(1.0, sure)

    def durum(self):
        sessiz_sn = (self._sessiz_kare / KARE_HIZI) if self._sessiz else 0.0
        return Analiz(
            ornek=self._ornek, sure_sn=self._ornek / ORNEK_HIZI,
            rms=self._rms, seviye=0.0 if self._sessiz else self._seviye,
            bas=self._pay[0], orta=self._pay[1], tiz=self._pay[2],
            sessiz=self._sessiz, sessiz_sn=sessiz_sn,
            baslangic_sayisi=self._baslangic_sayisi,
            baslangic_hizi=self.baslangic_hizi(),
            tempo_bpm=self._tempo_bpm, netlik=self._netlik,
            vurus_ornek=self._vurus_ornek,
            periyot_ornek=self._periyot_ornek,
            enerji=self._enerji,
            stil=None if self._sessiz else self._secici.stil)
