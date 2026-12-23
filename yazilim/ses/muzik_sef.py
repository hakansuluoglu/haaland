"""Isik sefi: analizcinin ciktisini lamba komutlarina cevirir.

Sef donanim bilmez. Lambalarla su dar arayuzden konusur (gercekleri
ev/muzik_lamba.py'de, testlerde sahteleri):
  lamba.kimlik, lamba.aile        ad ve marka ailesi ("wiz", "yeelight", "hue")
  lamba.aralik_sn                 iki komut arasi en az sure (ailenin guvenli hizi)
  lamba.gecikme_sn                komut -> gorunen isik gecikmesi (tahmin)
  lamba.goruntu_al() -> dict      su anki durum; en az {"acik": bool,
                                  "parlaklik": 1..100 | None}
  lamba.baslat()                  hizli yolu ac (soket, muzik modu...)
  lamba.gonder(rgb, parlaklik, gecis_ms)
  lamba.geri_yukle(goruntu)       goruntu_al()'in dondurdugu duruma don
  lamba.kapat()                   soketleri birak

Zaman disaridan verilir (adim(simdi, ...)): testler sahte saat kullanir.

GUVENLIK VE GORGU KURALLARI (secenek degil; testler lambalara GIDEN komut
akisi uzerinden dogrular, bkz. tests/test_ses_muzik_sef.py):
  1. Buyuk parlaklik adimi (bir lambaya ardisik iki komut arasinda
     >= BUYUK_ADIM puan, yukari ya da asagi) oda genelinde herhangi bir 1
     saniyede en cok BUYUK_ADIM_SINIRI (3) ayri anda olur. Fazlasi kirpilir.
  2. Vurus nabzi (yukari-asagi) en sik EN_HIZLI_NABIZ_HZ (2.5 Hz); tek
     vurusluk nabiz "buyuk" degildir (< BUYUK_ADIM). Ayrica son kapida her
     lambanin parlaklik YON DEGISTIRMESI sayilir: 1 saniyede en cok
     YON_DEGISIMI_SINIRI (5 = 2.5 Hz); fazlasinda parlaklik tutulur. Strob
     yok; her komutun gecisi >= EN_AZ_GECIS_MS, lamba basina komut araligi
     >= EN_AZ_ARALIK_SN.
  3. Parlaklik [taban, tavan] disina cikmaz.
  4. Baslarken HER lambanin durumu alinir ve diske yazilir; bitince (neden
     ne olursa olsun) geri yuklenir. Diskte kalan goruntu = onceki kosu
     duzgun bitmedi: bir sonraki baslangicta ONCE o geri yuklenir.
  5. Baslarken kapali olan lambaya dokunulmaz (kapalilari_da=True degilse).
     Durumu okunamayan lambaya da dokunulmaz.
  6. Oda SESSIZ_DINLEN_SN sustuysa sakin sabit isiga gecilir;
     SESSIZ_BITIR_SN surerse mod biter. EN_UZUN_SN'de her halukarda biter.
  7. Paletlerde doygun kirmizi yok (R / (R+G+B) < 0.8): kirmizi yanip
     sonme isiga duyarli kisiler icin ayrica risklidir.
Canli modda komutlar lambaya arka plan gondericisiyle gider
(muzik_modu.ArkaPlanLamba) ve yavas lambada aradakiler atilir; 1. kural ile
komut araligi orada, lambaya GERCEKTEN giden akista bir kez daha uygulanir.
"""
import json
import math
import os
import threading
import time
from collections import namedtuple
from pathlib import Path

BUYUK_ADIM = 20            # parlaklik puani (100 uzerinden)
BUYUK_ADIM_SINIRI = 3      # 1 sn'de oda genelinde en cok bu kadar an
BUYUK_ADIM_PENCERE_SN = 1.0
EN_HIZLI_NABIZ_HZ = 2.5
YON_DEGISIMI_SINIRI = 5    # lamba basina 1 sn'de (5 donus = 2.5 Hz nabiz)
EN_AZ_GECIS_MS = 100
EN_AZ_ARALIK_SN = 0.15     # lamba ne derse desin bundan sik komut yok
TABAN, TAVAN = 15, 100     # varsayilan parlaklik siniri
NABIZ_ORANI = 0.35         # vurusun bu kadarinda parlak, sonra geri
TABAN_ADIMI = 8            # vurus basina taban parlaklik en cok bu kadar oynar
AKIS_ARALIK_SN = 0.8       # akan stillerde lamba basina guncelleme araligi
SESSIZ_DINLEN_SN = 15.0
SESSIZ_BITIR_SN = 300.0
EN_UZUN_SN = 3 * 3600.0
BAYAT_SN = 3.0             # bu kadar suredir analiz gelmiyorsa sessiz say
GERI_YUKLEME_SN = 5.0      # tum lambalarin geri yuklenmesi icin ust sinir
                           # (baslatici SIGTERM'den 10 sn sonra oldurur)
GORUNTU_OMRU_SN = 12 * 3600.0  # diskte kalan goruntu bundan eskiyse atilir
NABIZ_BOLENLERI = (1, 2, 4, 8)

# ad, palet (ton), parlaklik araligi, nabiz/vurgu derinligi, vurgu her kac
# vurusta, renk kac vurusta bir adim atar, komut gecisi, tempo yokken sanal
# vurus suresi, akis (True: renkler vurussuz, surekli kayar), tur_sn (akista
# paletin bir tam turu), seviye_tau (parlakligin sese uyma hizi)
Stil = namedtuple("Stil", "ad palet parlaklik nabiz vurgu vurgu_her "
                          "renk_adimi gecis_ms vurussuz_sn akis tur_sn "
                          "seviye_tau")

STILLER = {
    # Tekno / dans: doygun soguk-sicak karisik renkler lambadan lambaya
    # vurusla yer degistirir; her vurusta hafif nabiz, 4 vurusta bir vurgu.
    "enerjik": Stil("enerjik",
                    ((255, 0, 170), (0, 70, 255), (0, 229, 255),
                     (150, 0, 255), (255, 120, 0)),
                    (40, 70), 15, 28, 4, 2, 120, 0.6, False, 0, 0.3),
    # Pop / TV / sohbet: yumusak pastel renkler olcude bir kayar, belli
    # belirsiz nabiz.
    "notr": Stil("notr",
                 ((255, 170, 90), (50, 255, 230), (150, 110, 255),
                  (255, 120, 160), (90, 170, 255)),
                 (35, 65), 8, 0, 4, 4, 600, 4.0, False, 0, 1.0),
    # Romantik / sakin: mum isigi tonlari cok yavas birbirine akar, vurus
    # yok, parlaklik sesle yavasca nefes alir.
    "sakin": Stil("sakin",
                  ((255, 120, 30), (255, 70, 90), (255, 50, 150),
                   (255, 150, 60), (255, 90, 50)),
                  (20, 45), 0, 0, 4, 1, 1500, 10.0, True, 90.0, 2.0),
    # Sessizlik: tek sicak ton, sabit. Elle secilmez.
    "dinlenme": Stil("dinlenme", ((255, 160, 70),),
                     (30, 30), 0, 0, 4, 1, 2000, 10.0, True, 60.0, 2.0),
}
SECILEBILIR = ("enerjik", "notr", "sakin")
VARSAYILAN_STIL = "notr"


def varsayilan_depo_yolu():
    """Goruntu dosyasi depo DISINDA, servislerin durum klasorunde."""
    taban = os.environ.get("XDG_STATE_HOME") or os.path.join(
        os.path.expanduser("~"), ".local", "state")
    return Path(taban) / "haaland" / "muzik_goruntu.json"


class GoruntuDeposu:
    """Lamba goruntulerini (kimlik -> durum) diskte tutar: surec olse de
    bir sonraki kosu lambalari eski haline dondurebilsin."""

    def __init__(self, yol=None):
        self.yol = Path(yol) if yol is not None else varsayilan_depo_yolu()

    def yaz(self, goruntuler, zamanlar=None):
        """zamanlar: {kimlik: goruntunun alindigi an}; verilmeyen = simdi."""
        simdi = time.time()
        zamanlar = zamanlar or {}
        self.yol.parent.mkdir(parents=True, exist_ok=True)
        gecici = self.yol.with_suffix(".yaziliyor")
        gecici.write_text(json.dumps(
            {"lambalar": goruntuler,
             "zamanlar": {k: zamanlar.get(k, simdi) for k in goruntuler}},
            ensure_ascii=False), encoding="utf-8")
        os.chmod(gecici, 0o600)
        os.replace(gecici, self.yol)

    def _oku(self):
        try:
            veri = json.loads(self.yol.read_text(encoding="utf-8"))
            lambalar = veri.get("lambalar")
            zamanlar = veri.get("zamanlar")
        except (OSError, ValueError, AttributeError):
            return {}, {}
        if not isinstance(lambalar, dict):
            return {}, {}
        if not isinstance(zamanlar, dict):
            zamanlar = {}
        simdi = time.time()
        taze = {}
        for kimlik in lambalar:
            an = zamanlar.get(kimlik)
            if not isinstance(an, (int, float)):
                an = simdi
            # Omru dolan kayit yok sayilir: gunler sonra uygulanirsa
            # sahibinin o gunden beri yaptigi ayari ezer.
            if simdi - an <= GORUNTU_OMRU_SN:
                taze[kimlik] = an
        return {k: lambalar[k] for k in taze}, taze

    def oku(self):
        """{kimlik: goruntu}; dosya yoksa / bozuksa / bayatsa bos sozluk."""
        return self._oku()[0]

    def zamanlar(self):
        return self._oku()[1]

    def sil(self):
        try:
            self.yol.unlink()
        except OSError:
            pass


def _paralel(isler, sure_sn):
    """{ad: islev} -> ({ad: sonuc}, {ad: hata metni}). Her is kendi is
    parcaciginda; sure_sn'de bitmeyen 'zaman asimi' sayilir (beklenmez)."""
    sonuclar, hatalar = {}, {}
    kilit = threading.Lock()

    def kos(ad, islev):
        try:
            deger = islev()
            with kilit:
                sonuclar[ad] = deger
        except Exception as hata:  # lamba hatasi digerlerini durdurmasin
            with kilit:
                hatalar[ad] = "%s: %s" % (type(hata).__name__, hata)

    parcaciklar = {ad: threading.Thread(target=kos, args=(ad, islev),
                                        daemon=True)
                   for ad, islev in isler.items()}
    for p in parcaciklar.values():
        p.start()
    son = time.monotonic() + sure_sn
    for ad, p in parcaciklar.items():
        p.join(max(0.0, son - time.monotonic()))
    with kilit:
        for ad, p in parcaciklar.items():
            if p.is_alive() and ad not in sonuclar and ad not in hatalar:
                hatalar[ad] = "zaman asimi"
        return dict(sonuclar), dict(hatalar)


def geri_yukle(lambalar, goruntuler, sure_sn=GERI_YUKLEME_SN):
    """Goruntusu olan lambalari eski durumuna dondurur (paralel, sinirli
    sure, lamba basina bir yeniden deneme). Basaramayanlarin
    {kimlik: hata}'sini dondurur."""
    def is_yap(lamba, goruntu):
        def islev():
            try:
                lamba.geri_yukle(goruntu)
            except Exception:
                lamba.geri_yukle(goruntu)  # bir kez daha
        return islev

    isler = {l.kimlik: is_yap(l, goruntuler[l.kimlik])
             for l in lambalar if l.kimlik in goruntuler}
    _, hatalar = _paralel(isler, sure_sn)
    return hatalar


def yarim_kalani_geri_yukle(lambalar, depo, sure_sn=GERI_YUKLEME_SN):
    """Onceki kosudan diskte goruntu kaldiysa (cokme, kill -9, elektrik)
    lambalari ona dondurur. Geri yuklenen kimlikleri dondurur; hepsi
    basardiysa dosya silinir, basaramayanlar dosyada kalir."""
    goruntuler, zamanlar = depo.oku(), depo.zamanlar()
    if not goruntuler:
        depo.sil()  # varsa yalniz bayat kayit kalmistir
        return []
    hatalar = geri_yukle(lambalar, goruntuler, sure_sn)
    eldeki = {l.kimlik for l in lambalar}
    kalan = {k: g for k, g in goruntuler.items()
             if k in hatalar or k not in eldeki}
    if kalan:
        depo.yaz(kalan, zamanlar)
    else:
        depo.sil()
    return sorted(k for k in goruntuler if k not in kalan)


def _ton(rgb):
    en_buyuk = max(rgb)
    if en_buyuk <= 0:
        return (255, 255, 255)
    return tuple(int(round(k * 255.0 / en_buyuk)) for k in rgb)


def _karisim(a, b, oran):
    return _ton(tuple(a[i] + (b[i] - a[i]) * oran for i in range(3)))


def _renk_farki(a, b):
    return max(abs(a[i] - b[i]) for i in range(3))


class _Lamba:
    """Sefin lamba basina tuttugu durum."""

    def __init__(self, lamba, sira):
        self.lamba = lamba
        self.sira = sira
        self.son_an = None
        self.son_rgb = None
        self.son_p = None
        self.stil = None
        self.komut = 0
        self.hata = None
        self.yon = 0          # son parlaklik degisiminin yonu (+1 / -1)
        self.donusler = []    # yon degistirme anlari (son 1 sn)

    @property
    def aralik(self):
        return max(EN_AZ_ARALIK_SN, self.lamba.aralik_sn)


class IsikSefi:
    def __init__(self, lambalar, depo=None, kapalilari_da=False,
                 taban=TABAN, tavan=TAVAN, stil=None,
                 sessiz_dinlen_sn=SESSIZ_DINLEN_SN,
                 sessiz_bitir_sn=SESSIZ_BITIR_SN, en_uzun_sn=EN_UZUN_SN):
        self._hepsi = list(lambalar)
        self._depo = depo
        self._kapalilari_da = kapalilari_da
        self._taban = max(1, int(taban))
        self._tavan = max(self._taban, min(100, int(tavan)))
        self._zorla = stil if stil in SECILEBILIR else None
        self._sessiz_dinlen_sn = sessiz_dinlen_sn
        self._sessiz_bitir_sn = sessiz_bitir_sn
        self._en_uzun_sn = en_uzun_sn
        self._lambalar = []       # katilanlar (_Lamba)
        self._goruntuler = {}
        self._eski, self._eski_zamanlar = {}, {}  # onceki kosudan bekleyenler
        self.atlananlar = {}      # kimlik -> neden
        self.bitis_nedeni = None
        self._basladi = False
        self._bitti = False
        self._bas_an = None
        self._son_an = None
        self._stil = STILLER[VARSAYILAN_STIL]
        self._seviye = 0.5
        self._canli_taban = None
        self._tutulan_taban = None
        self._son_vurus = None
        self._vurus_no = 0
        self._periyot = 1.0
        self._izgara_gercek = False
        self._buyuk_anlar = []
        self._sessiz_basi = None
        self._son_analiz_ani = None
        self._tempo = None

    # --- baslat / bitir ---

    def baslat(self):
        """Goruntuleri alir, diske yazar, katilan lambalarin hizli yolunu
        acar. Katilan kimliklerin listesini dondurur (bos olabilir)."""
        if self._depo is not None:
            # Onceki kosu duzgun bitmediyse ONCE onu geri yukle; yoksa
            # muzik renkleri "eski durum" diye goruntulenir.
            yarim_kalani_geri_yukle(self._hepsi, self._depo)
        goruntuler, hatalar = _paralel(
            {l.kimlik: l.goruntu_al for l in self._hepsi}, 5.0)
        for kimlik, hata in hatalar.items():
            self.atlananlar[kimlik] = "durumu okunamadi (%s)" % hata
        adaylar = []
        for lamba in self._hepsi:
            goruntu = goruntuler.get(lamba.kimlik)
            if not isinstance(goruntu, dict):
                continue
            if not goruntu.get("acik") and not self._kapalilari_da:
                self.atlananlar[lamba.kimlik] = "kapaliydi"
                continue
            adaylar.append(lamba)
            self._goruntuler[lamba.kimlik] = goruntu
        if self._depo is not None and self._goruntuler:
            # Hicbir komuttan ONCE. Onceki kosudan geri yuklenemeyip
            # bekleyen kayitlar (bu kosuya katilmayan lambalar) korunur.
            eski, self._eski_zamanlar = self._depo.oku(), self._depo.zamanlar()
            self._eski = {k: g for k, g in eski.items()
                          if k not in self._goruntuler}
            self._depo.yaz(dict(self._eski, **self._goruntuler),
                           self._eski_zamanlar)
        _, hatalar = _paralel({l.kimlik: l.baslat for l in adaylar}, 5.0)
        for lamba in adaylar:
            if lamba.kimlik in hatalar:
                # Goruntusu diskte kalir: baslat yarim bir sey yaptiysa
                # bitir() onu da eski haline dondurur.
                self.atlananlar[lamba.kimlik] = (
                    "baslatilamadi (%s)" % hatalar[lamba.kimlik])
                continue
            self._lambalar.append(_Lamba(lamba, len(self._lambalar)))
        self._basladi = True
        return [ld.lamba.kimlik for ld in self._lambalar]

    def bitir(self, sure_sn=GERI_YUKLEME_SN):
        """Lambalari goruntudeki duruma dondurur, hizli yollari kapatir.
        Tekrar cagrilabilir. Basaramayan {kimlik: hata}'yi dondurur."""
        if self._bitti:
            return {}
        self._bitti = True
        self._basladi = False
        lambalar = [l for l in self._hepsi if l.kimlik in self._goruntuler]
        hatalar = geri_yukle(lambalar, self._goruntuler, sure_sn)
        # Katilmayanlar da (kapaliydi / okunamadi) baglanti acmis olabilir.
        _paralel({l.kimlik: l.kapat for l in self._hepsi}, 1.0)
        if self._depo is not None:
            kalan = dict(self._eski)
            kalan.update({k: g for k, g in self._goruntuler.items()
                          if k in hatalar})
            if kalan:
                self._depo.yaz(kalan, self._eski_zamanlar)
            else:
                self._depo.sil()
        return hatalar

    # --- disaridan ayar ---

    def stil_zorla(self, ad):
        """ad: SECILEBILIR'den biri, ya da None/"otomatik" (muzige gore)."""
        if ad in (None, "otomatik"):
            self._zorla = None
            return True
        if ad not in SECILEBILIR:
            return False
        self._zorla = ad
        return True

    def ozet(self):
        tani = {}
        for ld in self._lambalar:
            islev = getattr(ld.lamba, "tani", None)
            try:
                bilgi = islev() if callable(islev) else None
            except Exception:
                bilgi = None
            if bilgi:
                tani[ld.lamba.kimlik] = bilgi
        return {
            "tani": tani,
            "stil": self._stil.ad,
            "stil_secimi": self._zorla or "otomatik",
            "tempo_bpm": round(self._tempo, 1) if self._tempo else None,
            "lambalar": [ld.lamba.kimlik for ld in self._lambalar],
            "atlananlar": dict(self.atlananlar),
            "komut_sayisi": {ld.lamba.kimlik: ld.komut
                             for ld in self._lambalar},
            "hatalar": {ld.lamba.kimlik: ld.hata for ld in self._lambalar
                        if ld.hata},
            "bitis_nedeni": self.bitis_nedeni,
        }

    # --- ana adim ---

    def adim(self, simdi, analiz, izgara=None):
        """Bir tik. analiz: muzik_analiz.Analiz ya da None (ses gelmiyor).
        izgara: (bir vurusun ani, periyot_sn) sefin saatinde, ya da None.
        False donerse mod bitmelidir (bitis_nedeni dolu)."""
        if not self._basladi or self._bitti:
            return False
        if self._bas_an is None:
            self._bas_an = self._son_an = simdi
        dt = max(0.0, simdi - self._son_an)
        self._son_an = simdi

        if simdi - self._bas_an >= self._en_uzun_sn:
            self.bitis_nedeni = "sure doldu"
            return False

        if analiz is not None:
            self._son_analiz_ani = simdi
        bayat = (self._son_analiz_ani is None
                 or simdi - self._son_analiz_ani >= BAYAT_SN)
        sessiz = bayat or analiz is None or analiz.sessiz
        if sessiz:
            if self._sessiz_basi is None:
                self._sessiz_basi = simdi - (
                    analiz.sessiz_sn if analiz is not None and analiz.sessiz
                    else 0.0)
            if simdi - self._sessiz_basi >= self._sessiz_bitir_sn:
                self.bitis_nedeni = "sessizlik"
                return False
        else:
            self._sessiz_basi = None
        dinlen = (sessiz and simdi - self._sessiz_basi
                  >= self._sessiz_dinlen_sn)

        if dinlen:
            stil = STILLER["dinlenme"]
        elif self._zorla:
            stil = STILLER[self._zorla]
        elif not sessiz and analiz.stil in STILLER:
            stil = STILLER[analiz.stil]
        elif self._stil.ad == "dinlenme":
            stil = STILLER[VARSAYILAN_STIL]
        else:
            stil = self._stil  # karar yok / kisa sessizlik: oldugu gibi
        self._stil = stil
        self._tempo = None if sessiz else analiz.tempo_bpm

        # seviye -> taban parlaklik (yumusak)
        hedef_seviye = 0.0 if sessiz else float(analiz.seviye or 0.0)
        a = 1.0 - math.exp(-dt / stil.seviye_tau) if dt > 0 else 0.0
        self._seviye += a * (hedef_seviye - self._seviye)
        alt, ust = stil.parlaklik
        hedef_taban = alt + (ust - alt) * self._seviye
        if self._canli_taban is None:
            self._canli_taban = self._tutulan_taban = hedef_taban
        en_cok = TABAN_ADIMI * dt  # saniyede TABAN_ADIMI puan
        self._canli_taban += max(-en_cok, min(en_cok,
                                              hedef_taban - self._canli_taban))

        self._vurus_guncelle(simdi, None if sessiz else izgara, stil,
                             hedef_taban)

        for ld in self._lambalar:
            if ld.hata:
                continue
            hedef = self._hedef(ld, simdi, stil)
            if hedef is not None:
                self._gonder(ld, simdi, stil, *hedef)
        return True

    # --- vurus saati ---

    def _vurus_guncelle(self, simdi, izgara, stil, hedef_taban):
        if izgara is not None and izgara[1] and izgara[1] > 0.2:
            referans, periyot = izgara
            gercek = True
        else:
            referans, periyot, gercek = self._bas_an, stil.vurussuz_sn, False
        self._periyot, self._izgara_gercek = periyot, gercek
        ileri = simdi + max([ld.lamba.gecikme_sn for ld in self._lambalar]
                            or [0.0])
        izgara_ani = referans + math.floor((ileri - referans) / periyot) \
            * periyot
        if self._son_vurus is None:
            self._son_vurus = izgara_ani
            return
        fark = izgara_ani - self._son_vurus
        if fark >= 0.6 * periyot:
            adet = max(1, int(round(fark / periyot)))
            self._vurus_no += adet
            self._son_vurus = izgara_ani
            # taban parlaklik vurusta bir guncellenir (ornekle-tut): vurus
            # disinda komut cikmasin, vurus komutu gecikmesin.
            en_cok = TABAN_ADIMI * min(adet, 4)
            self._tutulan_taban += max(-en_cok, min(
                en_cok, hedef_taban - self._tutulan_taban))
        elif abs(fark) < 0.6 * periyot:
            self._son_vurus = izgara_ani  # ayni vurus, yeri inceldi

    def _nabiz_boleni(self, ld, periyot):
        """Bu lamba kac vurusta bir nabiz atabilir (None: hic)."""
        gereken = max(2.0 * ld.aralik, 1.0 / EN_HIZLI_NABIZ_HZ)
        for bolen in NABIZ_BOLENLERI:
            if bolen * periyot >= gereken:
                return bolen
        return None

    # --- hedef hesabi ---

    def _hedef(self, ld, simdi, stil):
        """(rgb, parlaklik, gecis_ms) ya da None (gonderecek bir sey yok /
        henuz erken)."""
        lamba = ld.lamba
        ilk = ld.son_an is None
        if not ilk and simdi - ld.son_an < ld.aralik:
            return None
        an = simdi + lamba.gecikme_sn  # komutun gorunecegi an
        if stil.akis:
            if not ilk and ld.stil is stil and simdi - ld.son_an < max(
                    ld.aralik, AKIS_ARALIK_SN):
                return None
            palet = stil.palet
            konum = ((an - self._bas_an) / stil.tur_sn
                     + ld.sira / max(1, len(self._lambalar))) % 1.0 * len(palet)
            j = int(konum) % len(palet)
            rgb = _karisim(palet[j], palet[(j + 1) % len(palet)], konum - j)
            p = self._canli_taban
            gecis = int(max(ld.aralik, AKIS_ARALIK_SN) * 1000)
            degisti = (ilk or ld.stil is not stil
                       or _renk_farki(rgb, ld.son_rgb) >= 6
                       or abs(p - ld.son_p) >= 2)
        else:
            konum = self._vurus_no + (an - self._son_vurus) / self._periyot
            k = int(math.floor(konum))
            faz = konum - k
            rgb = stil.palet[(k // stil.renk_adimi + ld.sira)
                             % len(stil.palet)]
            p = self._tutulan_taban
            bolen = self._nabiz_boleni(ld, self._periyot)
            if (self._izgara_gercek and bolen and stil.nabiz
                    and faz < NABIZ_ORANI and k % bolen == 0):
                vurgu = stil.vurgu and k % max(stil.vurgu_her, bolen) == 0
                p += stil.vurgu if vurgu else stil.nabiz
            gecis = stil.gecis_ms
            if not ilk and rgb == ld.son_rgb and p < ld.son_p:
                gecis = min(1500, max(gecis, int(0.4 * self._periyot * 1000)))
            degisti = (ilk or ld.stil is not stil or rgb != ld.son_rgb
                       or abs(p - ld.son_p) >= 3)
        if not degisti:
            return None
        if ilk or ld.stil is not stil:
            gecis = max(gecis, 1000)  # stil degisimi: yumusak gecis
        return rgb, p, gecis

    # --- son kapi: sinirlar burada uygulanir ---

    def _gonder(self, ld, simdi, stil, rgb, p, gecis):
        p = max(self._taban, min(self._tavan, int(round(p))))
        onceki = ld.son_p
        if onceki is None:
            eski = self._goruntuler.get(ld.lamba.kimlik, {}).get("parlaklik")
            onceki = eski if isinstance(eski, (int, float)) else p
        if abs(p - onceki) >= BUYUK_ADIM:
            self._buyuk_anlar = [t for t in self._buyuk_anlar
                                 if simdi - t < BUYUK_ADIM_PENCERE_SN]
            if simdi in self._buyuk_anlar:
                pass  # ayni anda birkac lamba = odada tek degisim
            elif len(self._buyuk_anlar) >= BUYUK_ADIM_SINIRI:
                yon = 1 if p > onceki else -1
                p = int(onceki + yon * (BUYUK_ADIM - 1))
                p = max(self._taban, min(self._tavan, p))
            else:
                self._buyuk_anlar.append(simdi)
        # yon degistirme siniri (lamba basina yanip sonme sikligi)
        yon = (p > onceki) - (p < onceki)
        if yon and ld.yon and yon != ld.yon:
            ld.donusler = [t for t in ld.donusler
                           if simdi - t < BUYUK_ADIM_PENCERE_SN]
            if len(ld.donusler) >= YON_DEGISIMI_SINIRI:
                p, yon = int(onceki), 0  # parlaklik tutulur, renk gider
            else:
                ld.donusler.append(simdi)
        if yon:
            ld.yon = yon
        gecis = max(EN_AZ_GECIS_MS, int(gecis))
        ld.son_an, ld.son_rgb, ld.son_p, ld.stil = simdi, rgb, p, stil
        ld.komut += 1
        try:
            ld.lamba.gonder(rgb, p, gecis)
        except Exception as hata:
            # Bir lamba bozulursa digerleri surer; goruntusu durur, bitiste
            # yine geri yuklenmeye calisilir.
            ld.hata = "%s: %s" % (type(hata).__name__, hata)
