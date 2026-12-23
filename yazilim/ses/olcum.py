"""Konusma baslangic/bitis tespiti icin tekrarlanabilir olcum duzenegi.

    .venv/bin/python -m ses.olcum          # eski / yeni kip yan yana tablo

Ne olcer: Dinleyici'nin cihaz uyandirmasi turundaki CUMLE SINIRI durum
makinesini (enerji esigi + oran kurali + sessizlik sayaci + ust sinir +
dokum suzgeci). Gercek Dinleyici sinifi kosar; mikrofon, VAD, STT ve sohbet
sahtedir. Ag, cihaz, bulut YOK.

Ne OLCMEZ: Silero VAD'in ve STT'nin gercek davranisini. VAD burada bir
etiket modelidir: kullanici ve TV diyalogu "konusma", sabit gurultu (klima,
hava temizleyici) "konusma degil" — ama kullanici sustuktan sonra
`vad_kuyruk` parca boyunca gurultude de "konusma" demeye devam eder. Bu
kuyruk, canli kayittaki TEK bir turu yeniden uretmek icin kurulmus bir
VARSAYIMDIR (o turda konusmadan sonra dusuk seviyeli ses ~2,5 sn daha
"konusma" sayildi; nedeni kayittan kesinlestirilemiyor). "gurultulu_oda"
senaryolarindaki kazanc bu varsayima baglidir: gercek VAD konusmadan
ONCEKI gurultuye de "konusma" derse taban hic olculemez ve uyarlama devreye
girmez. Gercek kanit icin: SES_AYIKLA_KAYIT ile kaydedilmis cumleler.

Seviyeler canli kayittan (dinleyici.log "seviyeler" satirlari, 0.25 sn'lik
parcalarin RMS'i) alinan ARALIKLARLA uretilir: sakin oda 0.002-0.012, yakin
konusma 0.09-0.37, kisik konusma 0.037-0.046, yuksek arka plan 0.016-0.063.
Sinyalin kendisi beyaz gurultudur; durum makinesi yalniz RMS'e ve VAD
kararina baktigi icin bu yeterlidir.
"""
import numpy as np

from ses import dinleyici

PARCA = 4000                      # 0.25 sn @ 16 kHz
PARCA_SN = PARCA / dinleyici.ORNEK_HIZI
KOMUT_METNI = "bugün hava nasıl"  # ne ses ne ev komutu: sohbete gider


class Bolum:
    """Senaryonun bir dilimi. etiket: sessiz | gurultu | tv | kullanici |
    durak (kullanicinin cumle ici duragi). seviye: (alt, ust) RMS araligi ya
    da parca parca acik liste."""

    def __init__(self, etiket, sure_sn=None, seviye=None, seviyeler=None):
        self.etiket = etiket
        self.seviyeler = seviyeler
        self.seviye = seviye
        self.adet = (len(seviyeler) if seviyeler is not None
                     else int(round(sure_sn / PARCA_SN)))


class Senaryo:
    def __init__(self, ad, bolumler, aciklama="", vad_kuyruk=0,
                 vad_evet=("kullanici", "tv"), metin=KOMUT_METNI):
        self.ad = ad
        self.bolumler = bolumler
        self.aciklama = aciklama
        self.vad_kuyruk = vad_kuyruk
        self.vad_evet = set(vad_evet)
        self.metin = metin

    def uret(self, tohum=0):
        """(parcalar, etiketler): parca = float32[PARCA], RMS'i hedef seviye."""
        rng = np.random.default_rng(tohum)
        parcalar, etiketler = [], []
        for b in self.bolumler:
            for i in range(b.adet):
                seviye = (b.seviyeler[i] if b.seviyeler is not None
                          else rng.uniform(*b.seviye))
                ham = rng.standard_normal(PARCA)
                ham *= seviye / np.sqrt((ham ** 2).mean())
                parcalar.append(ham.astype(np.float32))
                etiketler.append(b.etiket)
        return parcalar, etiketler


SAKIN = (0.002, 0.008)
YAKIN = (0.10, 0.27)
ARKA_PLAN = (0.033, 0.063)   # klima / temizleyici acikken olculen
ARKA_PLAN_ON = (0.016, 0.036)
TV_DIYALOG = (0.03, 0.06)

SENARYOLAR = [
    Senaryo("sakin_oda_komut", [
        Bolum("sessiz", 0.75, SAKIN), Bolum("kullanici", 1.5, YAKIN),
        Bolum("sessiz", 2.0, SAKIN)],
        "Sessiz oda, uyandiktan 0,75 sn sonra normal komut."),
    Senaryo("tek_nefes_komut", [
        Bolum("kullanici", 1.25, YAKIN), Bolum("sessiz", 2.0, SAKIN)],
        "\"Okay Nabu, ...\" tek nefeste: ilk parca konusma."),
    Senaryo("iki_parcali_cumle", [
        Bolum("sessiz", 0.5, SAKIN), Bolum("kullanici", 1.0, (0.15, 0.27)),
        Bolum("durak", 0.5, (0.003, 0.006)),
        Bolum("kullanici", 1.25, (0.14, 0.23)), Bolum("sessiz", 2.0, SAKIN)],
        "Virgullu cumle: ortada 0,5 sn durak. Bolunmemeli."),
    Senaryo("kisik_heceli_cumle", [
        Bolum("sessiz", 0.5, SAKIN),
        Bolum("kullanici", seviyeler=[0.25, 0.058, 0.05, 0.27, 0.064, 0.055,
                                      0.20, 0.036, 0.16]),
        Bolum("sessiz", 2.0, SAKIN)],
        "Vurgulu heceler arasinda kisik heceler (tepenin %15-25'i)."),
    Senaryo("kisik_sesli_kullanici", [
        Bolum("sessiz", 1.5, (0.003, 0.006)),
        Bolum("kullanici", seviyeler=[0.037, 0.046]),
        Bolum("sessiz", 2.0, (0.003, 0.011))],
        "Uzaktan / fisiltiyla kisa soz (tepe 0.046). Kacirilmamali."),
    Senaryo("yuksek_ilk_kelime", [
        Bolum("sessiz", 0.5, SAKIN), Bolum("kullanici", seviyeler=[0.35]),
        Bolum("kullanici", 1.5, (0.10, 0.14)), Bolum("sessiz", 2.0, SAKIN)],
        "Ilk kelime yuksek, gerisi normal (tepenin %30-40'i)."),
    Senaryo("uzun_cumle", [
        Bolum("sessiz", 0.5, SAKIN), Bolum("kullanici", 5.0, YAKIN),
        Bolum("sessiz", 2.0, SAKIN)],
        "5 sn kesintisiz konusma: ust sinira takilmamali."),
    Senaryo("gurultulu_oda_komut", [
        Bolum("gurultu", 0.75, ARKA_PLAN_ON),
        Bolum("kullanici", 1.0, (0.10, 0.20)),
        Bolum("gurultu", 6.0, ARKA_PLAN)],
        "Klima/temizleyici acik (arka plan kullanici tepesinin ~%25'i); "
        "kullanici sustuktan sonra VAD gurultude 2,5 sn daha 'konusma' der.",
        vad_kuyruk=10),
    Senaryo("gurultulu_oda_yuksek_ilk_kelime", [
        Bolum("gurultu", 0.75, ARKA_PLAN_ON),
        Bolum("kullanici", seviyeler=[0.35]),
        Bolum("kullanici", 1.5, (0.11, 0.15)),
        Bolum("gurultu", 6.0, ARKA_PLAN)],
        "Gurultulu odada yuksek ilk kelime + normal devam: erken kesilmemeli.",
        vad_kuyruk=10),
    Senaryo("gurultulu_oda_tek_nefes", [
        Bolum("kullanici", 1.0, (0.10, 0.20)),
        Bolum("gurultu", 6.0, ARKA_PLAN)],
        "Gurultulu odada tek nefes komut: konusmadan once arka plan "
        "olculemez.", vad_kuyruk=10),
    Senaryo("tv_diyalogu_sonra_kullanici", [
        Bolum("tv", 1.0, TV_DIYALOG), Bolum("kullanici", 1.25, (0.15, 0.25)),
        Bolum("tv", 9.0, TV_DIYALOG)],
        "Esik ustu TV diyalogu (VAD 'konusma' der) + kullanici komutu."),
    Senaryo("yanlis_uyanma_tv", [Bolum("tv", 12.0, TV_DIYALOG)],
            "Yanlis uyanma: yalniz esik ustu TV diyalogu, kullanici yok.",
            metin="ve sonra oraya gittik"),
    Senaryo("yanlis_uyanma_sessiz", [Bolum("sessiz", 12.0, SAKIN)],
            "Yanlis uyanma: oda sessiz, kimse konusmuyor."),
    Senaryo("zayif_gurultu_cop_dokum", [
        Bolum("sessiz", 3.25, (0.002, 0.010)),
        Bolum("gurultu", seviyeler=[0.027, 0.028]),
        Bolum("sessiz", 9.0, (0.002, 0.008))],
        "Esigi kil payi asan tikirti; STT uydurma kelime dondurur.",
        vad_evet=("kullanici", "tv", "gurultu"), metin="Nothing."),
    Senaryo("uyandirma_sozcugu_tekrari", [
        Bolum("kullanici", 1.5, YAKIN), Bolum("sessiz", 9.0, SAKIN)],
        "Kullanici uyandirma sozcugunu tekrarladi, komut soylemedi.",
        metin="Okey Nabu. Okey Nabu."),
]


class _Kaynak:
    """Cihaz uyandirmasi kaynagi: ilk okumada dugum uyanir; tur kapaninca
    (oturum_bitti) dugum ses akitmayi keser — olcum orada biter."""

    cihaz_uyandirma = True

    def __init__(self, parcalar, etiketler):
        self._parcalar = parcalar
        self.etiketler = etiketler
        self.sira = -1          # son okunan parcanin sirasi
        self._uyandi = False
        self._bitti = False
        self.olaylar = []

    def oku(self):
        if self._bitti or self.sira + 1 >= len(self._parcalar):
            return None
        self.sira += 1
        return self._parcalar[self.sira]

    def uyanma_al(self):
        if not self._uyandi:
            self._uyandi = True
            return "Okay Nabu"
        return None

    def durdurma_al(self):
        return None

    def bosalt(self):
        pass

    def _olay(ad):
        def islev(self):
            self.olaylar.append((ad, self.sira))
        return islev

    konusma_basladi = _olay("konusma")
    dusunuyor = _olay("dusunuyor")
    dinleme_bitti = _olay("dinleme_bitti")
    dinlemeyi_ac = _olay("dinlemeyi_ac")

    def oturum_bitti(self):
        self.olaylar.append(("bitti", self.sira))
        self._bitti = True


class _Vad:
    """Etiket modeli (modul basindaki aciklama)."""

    def __init__(self, kaynak, senaryo):
        self._kaynak = kaynak
        self._evet = senaryo.vad_evet
        self._kuyruk = senaryo.vad_kuyruk

    def konusma_var_mi(self, parca):
        etiketler, i = self._kaynak.etiketler, self._kaynak.sira
        if etiketler[i] in self._evet:
            return True
        if etiketler[i] != "gurultu" or not self._kuyruk:
            return False
        onceki = etiketler[max(0, i - self._kuyruk):i]
        return "kullanici" in onceki

    def sifirla(self):
        pass


class _Stt:
    def __init__(self, kaynak, metin):
        self._kaynak = kaynak
        self._metin = metin
        self.cagrilar = []  # (ilk parca sirasi, son parca sirasi)

    def cozumle(self, ses, ornek_hizi):
        adet = len(ses) // PARCA
        son = self._kaynak.sira
        self.cagrilar.append((son - adet + 1, son))
        return self._metin


class _Sohbet:
    def __init__(self):
        self.beyne_giden = []
        self.efendim = 0

    def baslat(self, selam=True):
        if selam:
            self.efendim += 1

    def selam_ver(self):
        self.efendim += 1

    def cevapla(self, metin):
        self.beyne_giden.append(metin)

    def mesgul(self):
        return False

    def kes(self):
        pass

    def kapat_istendi(self):
        return False

    def zamanasimi_mi(self):
        return False

    def bitir(self):
        pass


def _kip(uyarlama):
    def kur():
        from ses import dokum_suzgeci, gurultu
        return {"gurultu": gurultu.UyarlamaliEsik(etkin=uyarlama),
                "dokum_suzgeci": dokum_suzgeci.neden}
    return kur


# kip adi -> Dinleyici'ye verilecek ek parametreleri kuran islev.
#   eski        degisiklik oncesi davranis (suzgec yok, olcum yok)
#   yeni        dinleyicinin VARSAYILANI: dokum suzgeci acik, arka plan
#               yalniz olculur (esikler eski)
#   uyarlamali  yeni + SES_UYARLAMALI_ESIK=1 (esikler arka plana uyar)
KIPLER = {
    "eski": lambda: {},
    "yeni": _kip(False),
    "uyarlamali": _kip(True),
}


def kostur(senaryo, kip="eski", tohum=0):
    """Senaryoyu gercek Dinleyici'de kosturur, ham olcumu dondurur."""
    parcalar, etiketler = senaryo.uret(tohum)
    kaynak = _Kaynak(parcalar, etiketler)
    stt = _Stt(kaynak, senaryo.metin)
    sohbet = _Sohbet()
    d = dinleyici.Dinleyici(
        kaynak, stt, sessiz_parca=3,
        sohbet=sohbet, vad=_Vad(kaynak, senaryo), **KIPLER[kip]())
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        while d.adim():
            pass
    return puanla(etiketler, stt.cagrilar, sohbet)


def puanla(etiketler, cagrilar, sohbet):
    """Ham olcum (saniye). Kullanici konusmasi yoksa konusma alanlari None.

    bas_hata_sn      STT'ye giden sesin basi - gercek konusma basi
                     (eksi: erken basladi / arka plan da gitti; arti: bas kirpildi)
    bit_gecikme_sn   gercek konusma sonu -> cumlenin STT'ye gonderildigi an
                     (ideal 0,75: uc sessiz parca)
    kirpilan_sn      STT'ye GITMEYEN kullanici konusmasi (erken kesme / kacirma)
    fazla_sn         STT'ye giden, kullanici konusmasi OLMAYAN ses
    sinir            cumle ust sinira (CIHAZ_MAKS_SN) takildi mi
    stt_cagri        toplam STT cagrisi (bulut maliyeti)
    beyne_giden      Claude'a giden cumle sayisi
    efendim          sesli "Efendim?" sayisi
    """
    kullanici = [i for i, e in enumerate(etiketler) if e == "kullanici"]
    sonuc = {
        "stt_cagri": len(cagrilar),
        "beyne_giden": len(sohbet.beyne_giden),
        "efendim": sohbet.efendim,
        "stt_sn": sum(son - ilk + 1 for ilk, son in cagrilar) * PARCA_SN,
        "sinir": any((son - ilk + 1) * PARCA_SN >= dinleyici.CIHAZ_MAKS_SN
                     for ilk, son in cagrilar),
        "bas_hata_sn": None, "bit_gecikme_sn": None, "kirpilan_sn": None,
        "fazla_sn": None,
    }
    if not kullanici:
        return sonuc
    ilk_k, son_k = kullanici[0], kullanici[-1]
    # kullanici konusmasiyla en cok ortusen cagri "o cumle"dir
    def ortusme(c):
        return sum(1 for i in kullanici if c[0] <= i <= c[1])
    aday = max(cagrilar, key=ortusme, default=None)
    if aday is None or ortusme(aday) == 0:
        sonuc["kirpilan_sn"] = len(kullanici) * PARCA_SN
        return sonuc
    ilk, son = aday
    sonuc["bas_hata_sn"] = (ilk - ilk_k) * PARCA_SN
    sonuc["bit_gecikme_sn"] = (son - son_k) * PARCA_SN
    sonuc["kirpilan_sn"] = (len(kullanici) - ortusme(aday)) * PARCA_SN
    sonuc["fazla_sn"] = sum(
        1 for i in range(ilk, son + 1)
        if etiketler[i] not in ("kullanici", "durak")) * PARCA_SN
    return sonuc


def ortalama(senaryo, kip="eski", tohumlar=range(20)):
    """Birden cok tohumla kosturup alan alan ortalamasini alir (None'lar
    atlanir); `sinir` oran, sayilar ortalama olur."""
    olcumler = [kostur(senaryo, kip, t) for t in tohumlar]
    ozet = {}
    for alan in olcumler[0]:
        degerler = [o[alan] for o in olcumler if o[alan] is not None]
        ozet[alan] = (sum(float(d) for d in degerler) / len(degerler)
                      if degerler else None)
    return ozet


def tablo(kipler=None, tohumlar=range(20)):
    kipler = list(kipler or KIPLER)
    alanlar = ["bas_hata_sn", "bit_gecikme_sn", "kirpilan_sn", "fazla_sn",
               "sinir", "stt_cagri", "beyne_giden", "efendim"]
    satirlar = ["%-34s %-10s " % ("senaryo", "kip")
                + " ".join("%14s" % a for a in alanlar)]
    for s in SENARYOLAR:
        for kip in kipler:
            o = ortalama(s, kip, tohumlar)
            satirlar.append("%-34s %-10s " % (s.ad, kip) + " ".join(
                "%14s" % ("-" if o[a] is None else "%.2f" % o[a])
                for a in alanlar))
    return "\n".join(satirlar)


def main(argv=None):
    """Tabloyu yazar (ag / cihaz / bulut yok). --help 0, bilinmeyen secenek
    2 doner."""
    import argparse
    import sys
    ayirici = argparse.ArgumentParser(
        prog="python -m ses.olcum",
        description="Dinleyiciyi sentetik ses seviyeleriyle kosturup "
                    "senaryo x kip olcum tablosunu yazar; aga, cihaza ve "
                    "buluta gitmez.")
    try:
        ayirici.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as cikis:
        return cikis.code
    print(tablo())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
