"""Cihazlari simdi yoklar; adresi degiseni agda KIMLIGINDEN bulur.

Kullanim (depo kokunden):
    python -m ev.arac.onar              # kuru: yalniz soyler
    python -m ev.arac.onar --uygula     # buldugunu yazar
    python -m ev.arac.onar --cihaz tv_sol --cihaz klima
    python -m ev.arac.onar --ev-agi-ogren   # ev agini tanit

Varsayilan KURU kosudur: her cihaz icin bildigi kimligi, cevap verip
vermedigini ve --uygula ile neyin degisecegini yazar; hicbir dosyaya
dokunmaz. --uygula: yeni adresi ve ogrendigi kimlikleri ev/ogrenilen.json'a
yazar (cihazlar.json'a ve gizli.json'a ASLA yazmaz).

Ne zaman kosulur:
  - Ilk kurulumda, adresler DOGRUYKEN bir kez `--uygula`: kaydinda kimligi
    olmayan cihazlarin (orn. soundbar) kimligi ogrenilir; yoksa adresi
    degistiginde tanimanin yolu kalmaz.
  - Modem reseti / elektrik kesintisinden sonra bir cihaz cevap vermiyorsa.
    (Servis calisiyorsa ayni isi kendisi de yapar: arka planda ve panelin
    "kontrol et" dugmesiyle — POST /onar. Bu arac servis kapaliyken ya da
    ne olacagini once gormek icin.)

Kural: bir kayit yalniz kimligi BIREBIR tutan cihaza cevrilir; ture ya da
ada bakarak tahmin yok. Emin olunamiyorsa hicbir sey degismez, nedeni
yazilir. Arama bu bilgisayarin kendi /24 agiyla sinirlidir.

EV AGI DENETIMI (ev/evagi.py): arac once "bu bilgisayar ev aginda mi?" diye
bakar ve sonucu nedeniyle yazar (ag gecidinin MAC'i taninan MAC mi). Ev agi
dogrulanmadiysa — baska ag, VPN, ya da ev agi henuz hic taninmamis —
cihazlara HICBIR SEY gonderilmez, cikis kodu 3. Iki acik istek bunu asar:
  --ev-agi-ogren  "Su an evdeyim; bu agi ev agi olarak tani." Kimligi
                  kayitli cihazlari once kayitli adreslerinde (sirsiz
                  kimlik yoklamasi), cogunluk tutmazsa agda BIR KEZ arayarak
                  (kesif yayini + supurme) sayar. Ag gecidi okunamiyorsa
                  (VPN) hic baslamaz. Cogunlugun kimligi
                  tutuyorsa su anki ag gecidini ev/ogrenilen.json'a yazar
                  (oncekileri siler). Modem degisince bu kosulur. Kendisi
                  yazar; --uygula gerekmez. Cihaz kayitlarina dokunmaz.
      --zorla     (yalniz --ev-agi-ogren ile) cogunluk tutmasa da kaydeder;
                  agda arama yapmaz. Yalniz evde oldugundan EMINSEN (orn.
                  kimligi kayitli tek cihaz var).
  --ev-agi-ekle   "Evdeyim ama ag gecidi baska MAC'le gorunuyor" (mesh /
                  genisletici). Su anki ag gecidini taninanlara EKLER,
                  oncekileri silmez (en cok 4; doluysa eklemez). Ayni
                  cogunluk kurali, ama yalniz kayitli adreslerde sayar:
                  agda arama yok, --zorla yok. Zaten taniniyorsa hicbir
                  sey gondermez.
  --evde-say      Denetimi yalniz BU kosu icin atlar, hicbir sey kaydetmez.
                  Ilk kez gorulen kimlikler bu kipte ogrenilmez.
Denetimin kendisi aga en cok tek paket cikarir: ag gecidinin MAC'i komsu
tablosunda yoksa kendi ag gecidimize tek kucuk UDP datagrami.

Aga cikan trafik (kuru kosuda da): her cihaza surucusunun saglik()'i ve
kendi protokolunde bir kimlik yoklamasi; bulunamayan varsa markasinin kesif
yayini ve /24'e bir kez, adres basina tek kucuk UDP paketi (komsu tablosunu
doldurmak icin). Kimligi tutan bir aday bulunursa surucunun saglik()'i o
adreste de kosar (token/anahtar yalniz oraya gider). Cihazlarin durumunu
degistiren hicbir komut gitmez.

Agda aranamayan cihazlar (bulut suruculeri: SmartThings, Home Connect;
adresi olmayan kayitlar) ATLANIR — suruculeri kurulmaz, saglik()'leri
cagrilmaz: onarilacak adresleri yok, ustelik Home Connect saglik()'i token
yenileyip ev/gizli.json'u yazabilir ve calisan servisin oturumunu bozabilir.
Onlarin durumu icin servisin GET /saglik'ine bak.

Servis calisirken --uygula: dosyayi yazar ama calisan servis onu yalniz
acilista okur — servis ayni cihazi kendi dongusunde ayrica bulur. Ikisi
celismez (ayni kimlik, ayni adres).

Cikis kodu: 0 her sey yerinde (ya da onarildi / kapali; ev agi tanindi);
1 sorunlu cihaz var / ev agi taninamadi; 2 kayit okunamadi / bilinmeyen
cihaz / hatali secenek; 3 ev agi dogrulanamadi, hicbir sey gonderilmedi.
"""
import argparse
import sys

from ev import ag as ag_, evagi, kayit, onarim, saglik, surucu

KISA_KIMLIK = 20    # uzun kimlikler (sertifika parmak izi) ekranda kisaltilir

_SORUNSUZ = (onarim.TAMAM, onarim.ONARILDI, onarim.BULUNDU, onarim.KAPALI)

_DURUM_ADI = {
    onarim.TAMAM: "tamam",
    onarim.ONARILDI: "ONARILDI",
    onarim.BULUNDU: "BULUNDU",
    onarim.KOPUK: "KOPUK",
    onarim.KAPALI: "kapalı",
    onarim.KIMLIK_YOK: "KOPUK (kimlik yok)",
    onarim.BELIRSIZ: "KOPUK (belirsiz)",
    onarim.ARIZA: "ARIZA",
    onarim.YANLIS_CIHAZ: "UYARI",
    onarim.AG_YOK: "YOKLANAMADI",
}


def _kisa(deger):
    deger = str(deger)
    return deger if len(deger) <= KISA_KIMLIK else deger[:KISA_KIMLIK] + "…"


def suruculeri_kur(cihazlar, gizli):
    """({kimlik: surucu}, {kimlik: hata metni}). Bir cihazin surucusu
    kurulamazsa (eksik anahtar, bilinmeyen surucu) digerleri etkilenmez."""
    suruculer, hatalar = {}, {}
    for kimlik, cihaz in cihazlar.items():
        try:
            suruculer[kimlik] = surucu.olustur({kimlik: cihaz},
                                               gizli)[kimlik]
        except Exception as hata:
            hatalar[kimlik] = saglik.hata_ozeti(hata)
    return suruculer, hatalar


def kimlik_satiri(bilgi, sonuc):
    """Aracin bildigi kimlik, tek satir."""
    if not sonuc.get("onarilabilir"):
        return "— (bu cihaz ağda aranamaz: bulut cihazı ya da adresi yok)"
    if not bilgi:
        return ("YOK — kayıtta kimlik yok (beklenen: %s)"
                % (sonuc.get("kimlik_turu") or "?"))
    return "; ".join("%s %s" % (etiket, _kisa(deger))
                     for etiket, deger in bilgi)


def cevap_satiri(sonuc):
    cevap = sonuc.get("cevap")
    ozet = saglik.hata_ozeti(sonuc.get("istisna") or sonuc.get("hata"))
    if sonuc.get("eski_adres") and sonuc.get("yeni_adres"):
        return "kayıtlı adreste HAYIR — yeni adreste evet"
    if cevap is True:
        return "evet" + (" (sürücü hatası: %s)" % ozet if ozet else "")
    if cevap is False:
        return "HAYIR" + (" (%s)" % ozet if ozet else "")
    return "bilinmiyor" + (" (%s)" % ozet if ozet else "")


def degisim_satirlari(sonuc, uygula):
    """--uygula ile ne degisir / ne degisti."""
    satirlar = []
    eski, yeni = sonuc.get("eski_adres"), sonuc.get("yeni_adres")
    if eski and yeni:
        if sonuc.get("durum") == onarim.ONARILDI:
            ek = ("ev/ogrenilen.json'a yazıldı"
                  if sonuc.get("kalici") is not False
                  else "DOSYAYA YAZILAMADI — yukarıdaki hataya bak")
        else:
            ek = "yazılmadı; --uygula ile yazılır"
        satirlar.append("adres %s → %s (%s)" % (eski, yeni, ek))
    alanlar = sonuc.get("ogrenilen") or []
    if alanlar:
        satirlar.append("kimlik %s: %s" % (
            "öğrenildi" if uygula else "öğrenilecek (--uygula ile)",
            ", ".join(alanlar)))
    return satirlar or ["yok"]


def baslik_satiri(kimlik, cihaz, adres=None):
    adres = adres or cihaz.get("adres")
    return "%s — %s (%s%s)" % (kimlik, cihaz.get("ad") or kimlik,
                               cihaz.get("surucu"),
                               ", " + str(adres) if adres else "")


def cihaz_raporu(kimlik, cihaz, bilgi, sonuc, uygula):
    # baslikta KAYITLI adres: onarildiysa kayit az once yenisine cevrildi
    baslik = baslik_satiri(kimlik, cihaz, sonuc.get("eski_adres"))
    degisim = degisim_satirlari(sonuc, uygula)
    satirlar = [baslik,
                "  kimlik    : " + kimlik_satiri(bilgi, sonuc),
                "  cevap     : " + cevap_satiri(sonuc),
                "  sonuç     : %s — %s" % (
                    _DURUM_ADI.get(sonuc.get("durum"), sonuc.get("durum")),
                    sonuc.get("mesaj")),
                "  değişiklik: " + degisim[0]]
    satirlar += ["              " + satir for satir in degisim[1:]]
    return satirlar


def ozet_satiri(sonuclar):
    durumlar = [s.get("durum") for s in sonuclar.values()]
    parcalar = []
    for durum, ad in ((onarim.TAMAM, "yerinde"),
                      (onarim.ONARILDI, "onarıldı"),
                      (onarim.BULUNDU, "yeni adreste bulundu"),
                      (onarim.KAPALI, "kapalı")):
        if durumlar.count(durum):
            parcalar.append("%d %s" % (durumlar.count(durum), ad))
    sorunlu = sum(1 for durum in durumlar if durum not in _SORUNSUZ)
    if sorunlu:
        parcalar.append("%d SORUNLU" % sorunlu)
    return "%d cihaz: %s" % (len(durumlar), ", ".join(parcalar) or "—")


def aranabilir_mi(cihaz, stratejiler):
    """Bu cihaz agda aranabilir mi: surucusunun kimlik stratejisi ve yerel
    bir adresi var mi? (bulut cihazlari: hayir)"""
    return (cihaz.get("surucu") in stratejiler
            and ag_.ipv4_mu(cihaz.get("adres")))


_EV_BASLIK = {
    evagi.EVDE: "EVDE",
    evagi.BASKA_AG: "EVDE DEĞİL",
    evagi.AG_YOK: "AĞ YOK",
    evagi.OKUNAMADI: "DOĞRULANAMADI",
    evagi.OGRENILMEDI: "HENÜZ TANINMADI",
}


def ev_agi_satirlari(durum, ev_agi):
    """Ev agi denetiminin sonucu + nedeni (ag gecidinin adresiyle; MAC
    yazilmaz)."""
    gecit, mac = ev_agi.gorulen()
    taninan = len(ev_agi.bilinen())
    if gecit is None and durum.kod == evagi.BASKA_AG:
        gorulen = ("ağ geçidi bu bilgisayarın /24 ağında değil ve MAC adresi "
                   "tanınan MAC'lerden biri değil")
    elif gecit is None:
        gorulen = "ağ geçidi okunamadı"
    elif mac is None:
        gorulen = "ağ geçidi %s, MAC adresi okunamadı" % gecit
    elif durum.kod == evagi.EVDE:
        gorulen = "ağ geçidi %s, MAC adresi tanınan MAC" % gecit
    elif taninan:
        gorulen = "ağ geçidi %s, MAC adresi tanınan %d MAC'ten biri değil" % (
            gecit, taninan)
    else:
        gorulen = "ağ geçidi %s; tanınan bir ev ağı yok" % gecit
    return ["Ev ağı: %s — %s" % (_EV_BASLIK.get(durum.kod, durum.kod),
                                 durum.mesaj),
            "        (%s)" % gorulen]


def ev_agi_ogren(yaz, cihazlar, ag, stratejiler, ev_agi, zorla,
                 ekle=False):
    """--ev-agi-ogren: kimlikleri sayar, cogunluk tutarsa (ya da --zorla)
    su anki ag gecidini ev agi olarak kaydeder -> cikis kodu.
    ekle=True (--ev-agi-ekle): oncekileri SILMEDEN ekler; yalniz kayitli
    adreslerde sayar (agda arama yok), --zorla yok."""
    if not ag.benim:
        yaz("Bu bilgisayar bir ağa bağlı değil; ev ağı tanıtılamaz.")
        return 1
    if ekle and len(ev_agi.bilinen()) >= kayit.EV_AGI_SINIRI:
        yaz("En çok %d ağ geçidi tanınır ve hepsi dolu: eklenmedi (yenisi "
            "en eskisini silerdi). Baştan başlamak için: python -m "
            "ev.arac.onar --ev-agi-ogren" % kayit.EV_AGI_SINIRI)
        return 1
    gecit, mac = ev_agi.gorulen()
    if gecit is None or mac is None:
        # Kaydedilecek bir ag gecidi yok (VPN tuneli olabilir): saymak ve
        # aramak bosuna — ustelik bilmedigimiz bir aga — paket cikarirdi.
        yaz("Ev ağı tanıtılamaz: %s. Cihazlara hiçbir şey gönderilmedi."
            % ("ağ geçidi okunamadı (VPN açık olabilir ya da birden çok "
               "varsayılan yol var)" if gecit is None
               else "ağ geçidinin MAC adresi okunamadı"))
        return 1
    # Surucu gerekmez: yalniz sirsiz kimlik yoklamasi (ve gerekirse arama).
    sayici = onarim.Onarici(cihazlar, {}, ag=ag, stratejiler=stratejiler)
    yaz("Kayıtlı cihazlar kimlikleriyle sayılıyor%s…" % (
        "" if not zorla else " (--zorla: ağda arama yapılmaz)"))
    sayim = sayici.ev_agi_sayimi(ara=not zorla and not ekle)
    for kimlik in sayim["dogrulanan"]:
        yaz("  %-22s kimliği kayıtlı adresinde doğrulandı" % kimlik)
    for kimlik in sayim["bulunan"]:
        yaz("  %-22s kimliğiyle ağda BAŞKA adreste bulundu" % kimlik)
    sayilan = len(sayim["dogrulanan"]) + len(sayim["bulunan"])
    yaz("%d / %d cihaz kimliğiyle doğrulandı (gereken: en az %d)"
        % (sayilan, sayim["toplam"], sayim["gereken"]))
    if not sayim["yeter"] and not zorla:
        yaz("Çoğunluk tutmadı: bu ağ ev ağı olarak KAYDEDİLMEDİ.")
        if ekle:
            yaz("Cihazlar kapalıysa aç ve yeniden dene. (--ev-agi-ekle ağda "
                "arama yapmaz ve zorlanamaz.)")
        else:
            yaz("Evde olduğundan eminsen (cihazlar kapalıysa aç ve yeniden "
                "dene; yine olmuyorsa): --ev-agi-ogren --zorla")
        return 1
    if not sayim["yeter"]:
        yaz("UYARI: çoğunluk tutmadı; --zorla ile yine de kaydediliyor.")
    oldu, neden = ev_agi.ogren(degistir=not ekle)
    if not oldu:
        yaz("Ev ağı KAYDEDİLEMEDİ: %s" % neden)
        return 1
    gecit, _ = ev_agi.gorulen()
    if ekle:
        yaz("Ev ağına eklendi: ağ geçidi %s (ev/ogrenilen.json'a yazıldı; "
            "önceki ağ geçitleri duruyor — tanınan: %d)."
            % (gecit, len(ev_agi.bilinen())))
    else:
        yaz("Ev ağı tanındı: ağ geçidi %s (ev/ogrenilen.json'a yazıldı; "
            "önceki ağ geçitleri silindi)." % gecit)
    if sayim["bulunan"]:
        yaz("Adresi değişen cihazları çevirmek için: "
            "python -m ev.arac.onar --uygula")
    yaz("Çalışan servis bunu yarım dakika içinde kendiliğinden görür.")
    return 0


def main(argv=None, yaz=print, yukle=None, kur=None, ag=None,
         stratejiler=None, kalici_olustur=None, ev_agi=None):
    """Testler icin dikisler: yukle() -> (cihazlar, gizli); kur(cihazlar,
    gizli) -> (suruculer, hatalar); ag (ev.ag.Ag benzeri); stratejiler;
    kalici_olustur() -> kayit.Ogrenilen benzeri; ev_agi (evagi.EvAgi
    benzeri — ayni ag nesnesiyle kurulmus)."""
    ayristirici = argparse.ArgumentParser(
        prog="python -m ev.arac.onar",
        description="Cihazlari yoklar; adresi degiseni agda kimliginden "
                    "bulur. Varsayilan kuru kosudur. Ev agi dogrulanmadiysa "
                    "hicbir sey gondermez.")
    ayristirici.add_argument(
        "--uygula", action="store_true",
        help="yeni adresi ve ogrenilen kimlikleri ev/ogrenilen.json'a yaz")
    ayristirici.add_argument(
        "--cihaz", action="append", metavar="KIMLIK",
        help="yalniz bu cihaz (birden cok kez verilebilir)")
    ayristirici.add_argument(
        "--ev-agi-ogren", action="store_true",
        help="su anki agi ev agi olarak tani (cihaz kimliklerinin cogunlugu "
             "tutarsa); modem degisince")
    ayristirici.add_argument(
        "--ev-agi-ekle", action="store_true",
        help="su anki ag gecidini taninanlara EKLE (mesh / genisletici: ev "
             "ayni, ag gecidi baska MAC'le gorunuyor); ayni cogunluk kurali")
    ayristirici.add_argument(
        "--zorla", action="store_true",
        help="--ev-agi-ogren ile: cogunluk tutmasa da kaydet")
    ayristirici.add_argument(
        "--evde-say", action="store_true",
        help="ev agi denetimini yalniz bu kosu icin atla (kaydetmez)")
    args = ayristirici.parse_args(argv)
    if args.zorla and not args.ev_agi_ogren:
        ayristirici.error("--zorla yalniz --ev-agi-ogren ile kullanilir")
    if args.ev_agi_ogren and (args.uygula or args.cihaz or args.evde_say):
        ayristirici.error("--ev-agi-ogren tek basina kullanilir")
    if args.ev_agi_ekle and (args.uygula or args.cihaz or args.evde_say
                             or args.ev_agi_ogren):
        ayristirici.error("--ev-agi-ekle tek basina kullanilir")

    try:
        cihazlar, gizli = (yukle or kayit.yukle)()
    except (OSError, ValueError) as hata:
        yaz("Kayıt okunamadı: %s" % saglik.hata_ozeti(hata))
        return 2
    secilen = args.cihaz or list(cihazlar)
    bilinmeyen = [kimlik for kimlik in secilen if kimlik not in cihazlar]
    if bilinmeyen:
        yaz("Bilinmeyen cihaz: %s" % ", ".join(bilinmeyen))
        yaz("Kayıtlı olanlar: %s" % ", ".join(sorted(cihazlar)))
        return 2

    if stratejiler is None:
        stratejiler = onarim.STRATEJILER
    ag = ag or ag_.Ag()
    kalicilar = []

    def kalici_al():
        if not kalicilar:
            kalicilar.append((kalici_olustur or kayit.Ogrenilen)())
        return kalicilar[0]

    if ev_agi is None:
        ev_agi = evagi.EvAgi(ag, kalici=kalici_al())

    # --- once ev agi: ilk paketten once karar ---
    durum = ev_agi.denetle(taze=True)
    benim = ag.benim
    if benim:
        yaz("Bu bilgisayar: %s — arama %s.0/24 ile sınırlı"
            % (benim, benim.rsplit(".", 1)[0]))
    for satir in ev_agi_satirlari(durum, ev_agi):
        yaz(satir)
    if args.ev_agi_ekle and durum.kod == evagi.EVDE:
        yaz("")
        yaz("Bu ağ geçidi zaten tanınıyor; eklenecek bir şey yok.")
        return 0
    if args.ev_agi_ogren or args.ev_agi_ekle:
        yaz("")
        return ev_agi_ogren(yaz, cihazlar, ag, stratejiler, ev_agi,
                            args.zorla, ekle=args.ev_agi_ekle)
    if durum.kod != evagi.EVDE and not args.evde_say:
        yaz("")
        yaz("Ev ağı doğrulanmadı: cihazlara HİÇBİR ŞEY gönderilmedi.")
        if durum.kod == evagi.OGRENILMEDI:
            yaz("Evdeysen ev ağını tanıt: python -m ev.arac.onar "
                "--ev-agi-ogren")
        elif durum.kod == evagi.BASKA_AG:
            yaz("Evdeysen ve modem değiştiyse yeniden tanıt: python -m "
                "ev.arac.onar --ev-agi-ogren")
            yaz("Evin başka bir erişim noktasındaysan (mesh / genişletici) "
                "ekle: python -m ev.arac.onar --ev-agi-ekle")
        elif durum.kod == evagi.OKUNAMADI:
            yaz("VPN açıksa kapatıp yeniden dene.")
        yaz("Yalnız bu koşu için denetimi atlamak: --evde-say")
        return 3
    if durum.kod != evagi.EVDE:
        yaz("UYARI: --evde-say — ev ağı DOĞRULANMADAN devam ediliyor.")

    # Yalniz secilen ve agda aranabilen cihazlarin surucusu kurulur (modul
    # basligi: bulut suruculerinin saglik()'i burada cagrilmaz).
    aranabilir = [kimlik for kimlik in secilen
                  if aranabilir_mi(cihazlar[kimlik], stratejiler)]
    atlanan = [kimlik for kimlik in secilen if kimlik not in aranabilir]
    suruculer, kurulamayan = (kur or suruculeri_kur)(
        {kimlik: cihazlar[kimlik] for kimlik in aranabilir}, gizli)
    kalici = kalici_al() if args.uygula else None
    onarici = onarim.Onarici(cihazlar, suruculer, ag=ag, kalici=kalici,
                             stratejiler=stratejiler, ev_agi=ev_agi)

    yaz("Kip: %s" % ("UYGULA — bulunan adres ve kimlikler "
                     "ev/ogrenilen.json'a yazılır" if args.uygula else
                     "KURU — hiçbir şey değişmez (yazmak için --uygula)"))
    yaz("")

    hedef = [kimlik for kimlik in aranabilir if kimlik in suruculer]
    # kimlik: kosudan ONCE bilinen (kosu yenisini ogrenebilir)
    bilgiler = {kimlik: onarici.kimlik_bilgisi(kimlik) for kimlik in hedef}
    sonuclar = onarici.kos(hedef, zorla=True, uygula=args.uygula,
                           evde_say=args.evde_say)

    for kimlik in secilen:
        if kimlik in atlanan:
            yaz(baslik_satiri(kimlik, cihazlar[kimlik]))
            yaz("  atlandı: ağda aranamaz (bulut cihazı ya da adresi yok) — "
                "durumu için servisin GET /saglik'i")
        elif kimlik in kurulamayan:
            yaz(baslik_satiri(kimlik, cihazlar[kimlik]))
            yaz("  sürücü kurulamadı: %s" % kurulamayan[kimlik])
        else:
            for satir in cihaz_raporu(kimlik, cihazlar[kimlik],
                                      bilgiler[kimlik], sonuclar[kimlik],
                                      args.uygula):
                yaz(satir)
        yaz("")

    yaz(ozet_satiri(sonuclar)
        + (", %d sürücü kurulamadı" % len(kurulamayan)
           if kurulamayan else "")
        + (", %d atlandı" % len(atlanan) if atlanan else ""))
    bulunan = [k for k, s in sonuclar.items()
               if s.get("durum") == onarim.BULUNDU]
    ogrenilecek = [k for k, s in sonuclar.items() if s.get("ogrenilen")]
    if not args.uygula and (bulunan or ogrenilecek):
        yaz("Yazmak için aynı komutu --uygula ile koş.")
    if args.uygula and any(s.get("durum") == onarim.ONARILDI
                           for s in sonuclar.values()):
        yaz("Çalışan servis varsa aynı adresi kendi de bulur; yeniden "
            "başlatılırsa ev/ogrenilen.json'dan okur.")
    sorunlu = any(s.get("durum") not in _SORUNSUZ for s in sonuclar.values())
    return 1 if sorunlu or kurulamayan else 0


if __name__ == "__main__":
    sys.exit(main())
