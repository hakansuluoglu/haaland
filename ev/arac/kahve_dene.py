"""Kahve makinesini ELLE deneme (Home Connect yerel, bulutsuz).

    python -m ev.arac.kahve_dene <komut> --adres <ip> ...

  durum                                  yalniz okur, ozet basar
  ac                          --evet     PowerState On (once durular)
  kapat                       --evet     PowerState Standby
  icecek <ad> [--sertlik X] [--ml N] [--fincan 2] [--sut-orani N]
              [--sicaklik N] [--aroma X] [--boy X]        --evet
  favori <1-15>               --evet     favorinin icecegi + ayarlari

Yazan her komut:
  * --evet olmadan makineye BAGLANMAZ: gidecek mesaji basar, cikar;
  * --evet ile baglanir, makinenin durumunu ve gidecek mesaji basar,
    "Gönderilsin mi? [e/H]" diye sorar (yalniz --evet --sor-ma birlikte
    soruyu atlar); icecek/favori icin once "Fincan çıkışın altında mı?";
  * gonderdikten sonra makinenin bildirimlerini duz Turkce izler (--izle,
    vars. 90 sn; makine isini bitirince erken biter).
Guvenlik oturumun tek kapisindadir (ev/homeconnect_yerel/yazma.py): bu
arac da izin listesi disinda hicbir sey gonderemez. Anahtar, seri no ve MAC
ekrana yazilmaz (profilin gizlenecekleri son savunma olarak yildizlanir).

--profil vars. ev/kahve_profil.zip. --yontem: icecek baslatma yontemi
(birlikte | once_yaz; oturum.YONTEMLER). Cikis kodu: 0 tamam, 1 makine /
baglanti / ret, 2 kullanim / profil hatasi.

Ev servisi makineye bagliyken bu arac ikinci bir yerel istemcidir;
makinenin bunu kaldirip kaldirmadigi bilinmiyor.
"""
import argparse
import re
import sys
import threading
import time
from pathlib import Path

from ev.arac.kahve_dokum import maskele
from ev.homeconnect_yerel import kahve as kahve_
from ev.homeconnect_yerel import oturum as ot
from ev.homeconnect_yerel import profil as profil_
from ev.homeconnect_yerel import websoket
from ev.homeconnect_yerel import yazma as yazma_
from ev.homeconnect_yerel.yazma import YazmaIzni, YazmaYasak
from ev.suruculer.kahve_yerel import VARSAYILAN_PROFIL, profil_yolu

YAZANLAR = ("ac", "kapat", "icecek", "favori")
HAZIR_BEKLEME_SN = 30.0
IZLE_SN = 90.0
_CALISMA = "BSH.Common.Status.OperationState"
_GUC = "BSH.Common.Setting.PowerState"
_EVET = ("e", "evet", "y", "yes")


def _ekrana(satir):
    print(satir, flush=True)


def _sor(soru):
    try:
        return input(soru)
    except EOFError:
        return ""


def _istek(args):
    istek = {"program": args.ad}
    for anahtar in kahve_.SECENEK_ANAHTARLARI:
        deger = getattr(args, anahtar)
        if deger is not None:
            istek[anahtar] = deger
    return istek


def _ozet_satiri(aciklama, degerler):
    d = kahve_.durum_ozeti(aciklama, degerler)
    parcalar = [d["guc"] or "?", d["calisma"] or "?"]
    if d["icecek"]:
        parcalar.append("hazırlanan: %s" % d["icecek"])
    if d["secili"]:
        parcalar.append("seçili: %s" % d["secili"])
    parcalar.append("uyarı: " + (", ".join(d["uyarilar"]) or "yok"))
    parcalar.append("uzaktan başlatma: %s" % (
        {True: "açık", False: "KAPALI"}.get(d["uzaktan_baslatma"], "?")))
    return "Makine: " + "; ".join(parcalar)


def _durum_bas(aciklama, degerler, yaz):
    d = kahve_.durum_ozeti(aciklama, degerler)
    yaz(_ozet_satiri(aciklama, degerler))
    if d["asama"]:
        yaz("  aşama: %s" % d["asama"])
    yaz("  sayaçlar: " + ", ".join("%s %s" % (k, v) for k, v in
                                   d["sayaclar"].items() if v is not None))
    yaz("  bakıma kalan (fincan): " + ", ".join(
        "%s %s" % (k, v) for k, v in d["bakima_kalan"].items()
        if v is not None))
    for f in d["favoriler"]:
        yaz("  favori %d: %s — %s %s" % (
            f["no"], f["ad"] or "(adsız)", f["icecek"],
            ", ".join("%s %s" % (k, v) for k, v in f["ayarlar"].items())))


def _adimlari_bas(adimlar, yaz):
    yaz("Gönderilecek (%d mesaj):" % len(adimlar))
    for kaynak, veri in adimlar:
        yaz("  " + yazma_.yazi({"action": "POST", "resource": kaynak,
                                "data": veri}))


def _plan(args, profil, izin, yaz):
    """--evet yok: baglanmadan ne gidecegini soyler. -> adimlar | None."""
    if args.komut in ("ac", "kapat"):
        return [("/ro/values", [{"uid": izin.guc_uid,
                                 "value": izin.guc_degeri(
                                     args.komut == "ac")}])]
    if args.komut == "favori":
        yaz("Favori %s: içeceği ve ayarları makineden okunur (bağlanınca "
            "gösterilir)." % args.no)
        return None
    taslak = ot.Oturum("127.0.0.1", b"-", yazma_izni=izin)   # baslatilmaz
    program, secenekler = _icecek_secenekleri(args, profil.aciklama, izin)
    return taslak.baslatma_adimlari(program, secenekler, args.yontem)


def _tamamla_mi(args):
    return (args.komut == "icecek" and args.yontem == "birlikte"
            and not args.yalniz_verilen)


def _icecek_secenekleri(args, aciklama, izin, canli=None, secili=None):
    """-> (program, secenekler); "birlikte"de profil varsayilanlariyla tam
    takim (surucuyle ayni: kahve.tam_secenekler; canli/secili: bagliyken
    makinenin o anki tarifi ve secili programi). --yalniz-verilen: yalniz
    yazilanlar."""
    program = kahve_.icecek_coz(aciklama, args.ad)
    secenekler = kahve_.secenekleri_coz(aciklama, izin, program,
                                        _istek(args))
    if _tamamla_mi(args):
        secenekler = kahve_.tam_secenekler(izin, program, secenekler, canli,
                                           secili)
    return program, secenekler


def _izle(oturum, aciklama, kuyruk, sure, komut, yaz):
    """Bildirimleri duz Turkce basar; is bitince erken doner."""
    if sure <= 0:
        return
    yaz("Makine izleniyor (en çok %d sn; Ctrl+C ile çık):" % sure)
    basla = time.monotonic()
    calisti = False
    try:
        while time.monotonic() - basla < sure:
            with kuyruk["kilit"]:
                gelenler, kuyruk["mesajlar"] = kuyruk["mesajlar"], []
            for an, mesaj in gelenler:
                for satir in kahve_.bildirim_satirlari(aciklama, mesaj):
                    yaz("  +%5.1f sn  %s" % (max(0.0, an - basla), satir))
            degerler = oturum.degerler()
            calisma = ot._oku(aciklama, degerler, _CALISMA)
            guc = ot._oku(aciklama, degerler, _GUC)
            if calisma in ("Run", "Pause", "ActionRequired"):
                calisti = True
            if komut == "kapat" and guc == "Standby":
                yaz("Bitti: makine bekleme modunda.")
                return
            if komut != "kapat" and calisti and calisma == "Ready":
                yaz("Bitti: makine hazır.")
                return
            if oturum.durum not in ("bagli",):
                yaz("Bağlantı koptu (%s); izleme bitti."
                    % (oturum.son_hata or oturum.durum))
                return
            time.sleep(0.1)
    except KeyboardInterrupt:
        yaz("İzleme durduruldu.")
        return
    yaz("İzleme süresi doldu: %s" % _ozet_satiri(aciklama,
                                                 oturum.degerler()))


def calistir(args, yaz=_ekrana, sor=_sor, oturum_ayarlari=None,
             hazir_bekleme=HAZIR_BEKLEME_SN):
    try:
        profil = profil_.oku(str(args.profil))
        izin = YazmaIzni(profil.aciklama)
    except (profil_.ProfilHatasi, ValueError) as hata:
        yaz("Profil okunamadı: %s" % hata)
        return 2
    gizlenecekler = list(profil.gizlenecekler)
    ham_yaz = yaz

    def yaz(satir):     # noqa: F811 — son savunma: anahtar/seri/MAC
        ham_yaz(maskele(str(satir), gizlenecekler))

    aciklama = profil.aciklama
    if profil.baglanti != "TLS":
        yaz("Bu makine %s kipinde; bu araç yalnız TLS-PSK destekliyor."
            % profil.baglanti)
        return 2
    yazan = args.komut in YAZANLAR
    if yazan and not args.evet:
        try:
            adimlar = _plan(args, profil, izin, yaz)
        except (ot.KahveHatasi, YazmaYasak) as hata:
            yaz("Yapılamaz: %s" % hata)
            return 2
        if adimlar:
            _adimlari_bas(adimlar, yaz)
        if _tamamla_mi(args):
            yaz("Not: yazmadığın ayarlar içeceğin varsayılanıyla tamamlandı; "
                "içecek makinede seçiliyse orada şu an değiştirilemeyenler "
                "bağlanınca çıkarılır (yalnız yazdıkların için "
                "--yalniz-verilen).")
        yaz("Bu komut makineye YAZAR; hiçbir şey gönderilmedi. Göndermek "
            "için sonuna --evet ekle.")
        return 0
    if yazan and args.komut == "icecek":
        try:        # bağlanmadan: ad ve aralık hataları
            program, secenekler = _icecek_secenekleri(args, aciklama, izin)
        except ot.KahveHatasi as hata:
            yaz("Yapılamaz: %s" % hata)
            return 2

    kuyruk = {"kilit": threading.Lock(), "mesajlar": []}

    def dinleyici(mesaj):
        with kuyruk["kilit"]:
            kuyruk["mesajlar"].append((time.monotonic(), mesaj))

    ayarlar = dict(oturum_ayarlari or {})
    ayarlar.setdefault("yeniden_baglan", False)
    ayarlar.setdefault("cihaz_adi", ot.ARAC_CIHAZ_ADI)
    ayarlar.setdefault("cihaz_kimligi", ot.ARAC_CIHAZ_KIMLIGI)
    ayarlar.setdefault("gunluk", lambda satir: yaz("  (oturum) " + satir))
    oturum = ot.Oturum(args.adres, profil.anahtar, port=args.port,
                       dinleyici=dinleyici,
                       yazma_izni=izin if yazan else None, **ayarlar)
    yaz("%s bağlanılıyor%s..." % (args.adres, "" if yazan
                                  else " — yalnız okuma"))
    oturum.baslat()
    try:
        if not oturum.hazir_bekle(hazir_bekleme) or not _taze_bekle(
                oturum, 5.0):
            yaz("Bağlanılamadı: %s" % (oturum.son_hata or oturum.durum))
            return 1
        degerler = oturum.degerler()
        if not yazan:
            _durum_bas(aciklama, degerler, yaz)
            _izle(oturum, aciklama, kuyruk, args.izle or 0, "durum", yaz)
            return 0
        yaz(_ozet_satiri(aciklama, degerler))
        try:
            if args.komut in ("ac", "kapat"):
                acik = args.komut == "ac"
                if not acik:
                    ot.kapatma_on_denetimi(aciklama, degerler)
                adimlar = [("/ro/values", [{"uid": izin.guc_uid,
                                            "value": izin.guc_degeri(acik)}])]
                for kaynak, veri in adimlar:
                    oturum.denetle(kaynak, veri)
            else:
                if args.komut == "favori":
                    program, secenekler = kahve_.favori_coz(
                        aciklama, izin, degerler, args.no)
                    yaz("Favori %s: %s" % (args.no, kahve_.icecek_adi(
                        aciklama.ad(program))))
                elif _tamamla_mi(args):   # makinenin o anki tarifiyle
                    program, secenekler = _icecek_secenekleri(
                        args, aciklama, izin,
                        oturum.aciklama_degisiklikleri(),
                        ot.secili_program(aciklama, degerler))
                adimlar = oturum.baslatma_denetimi(program, secenekler,
                                                   args.yontem)
        except (ot.KahveHatasi, YazmaYasak) as hata:
            yaz("Yapılamaz (hiçbir şey gönderilmedi): %s" % hata)
            return 1
        _adimlari_bas(adimlar, yaz)
        if args.komut in ("icecek", "favori"):
            yaz("Fincan çıkışın altında mı?")
        if args.komut == "ac":
            yaz("Not: bekleme modundan açılan makine önce durular "
                "(çıkıştan biraz sıcak su akar).")
        if not args.sor_ma:
            if sor("Gönderilsin mi? [e/H]: ").strip().lower() not in _EVET:
                yaz("Vazgeçildi; hiçbir şey gönderilmedi.")
                return 0
        try:
            if args.komut in ("ac", "kapat"):
                oturum.guc_yaz(args.komut == "ac")
            else:
                oturum.program_baslat(program, secenekler,
                                      yontem=args.yontem)
        except (ot.KahveHatasi, YazmaYasak) as hata:
            yaz("Makine kabul etmedi: %s%s" % (
                hata, " (kod %s)" % hata.kod
                if getattr(hata, "kod", None) else ""))
            return 1
        yaz("Gönderildi: makine kabul etti.")
        _izle(oturum, aciklama, kuyruk, args.izle, args.komut, yaz)
        return 0
    finally:
        oturum.durdur()


def _taze_bekle(oturum, sure):
    son = time.monotonic() + sure
    while not oturum.taze_mi():
        if time.monotonic() >= son:
            return False
        time.sleep(0.05)
    return True


def ayristirici():
    a = argparse.ArgumentParser(
        prog="python -m ev.arac.kahve_dene",
        description="Kahve makinesini ev ağında elle dener (yerel, "
                    "bulutsuz). Yazan komutlar --evet ister ve sorar.")
    ortak = argparse.ArgumentParser(add_help=False)
    ortak.add_argument("--adres", required=True,
                       help="makinenin IP'si (örn. 192.168.1.40)")
    ortak.add_argument("--profil", default=None,
                       help="profil zip'i (vars. ev/%s)" % VARSAYILAN_PROFIL)
    ortak.add_argument("--evet", action="store_true",
                       help="makineye yazmaya izin ver (yoksa yalnız plan)")
    ortak.add_argument("--sor-ma", dest="sor_ma", action="store_true",
                       help="--evet ile birlikte: onay sorusunu atla")
    ortak.add_argument("--izle", type=float, default=None,
                       help="gönderdikten sonra bildirim izleme süresi, sn "
                            "(vars. 90; durum için 0)")
    ortak.add_argument("--yontem", choices=ot.YONTEMLER, default="birlikte",
                       help="içecek başlatma: birlikte (vars.) | once_yaz")
    ortak.add_argument("--port", type=int, default=websoket.PORT,
                       help=argparse.SUPPRESS)      # testler icin
    alt = a.add_subparsers(dest="komut", required=True)
    alt.add_parser("durum", parents=[ortak], help="yalnız okur")
    alt.add_parser("ac", parents=[ortak], help="makineyi açar")
    alt.add_parser("kapat", parents=[ortak], help="bekleme moduna alır")
    icecek = alt.add_parser("icecek", parents=[ortak],
                            help="içecek hazırlar")
    icecek.add_argument("ad", help="içecek adı (espresso, kapuçino, "
                                   "Americano ...)")
    icecek.add_argument("--sertlik", help="hafif | normal | güçlü | "
                                          "çok güçlü")
    icecek.add_argument("--ml", type=int, help="miktar (ml)")
    icecek.add_argument("--fincan", type=int, choices=(1, 2))
    icecek.add_argument("--sut-orani", dest="sut_orani", type=int,
                        help="süt oranı (%%)")
    icecek.add_argument("--sicaklik", type=int, help="sıcak su (°C)")
    icecek.add_argument("--aroma", help="ince | dengeli | belirgin")
    icecek.add_argument("--boy", help="küçük | orta | büyük | çok büyük")
    icecek.add_argument("--yalniz-verilen", dest="yalniz_verilen",
                        action="store_true",
                        help="yalnız yazdığın ayarları yolla (varsayılan: "
                             "içeceğin kalan ayarları da varsayılanıyla "
                             "gider)")
    favori = alt.add_parser("favori", parents=[ortak],
                            help="makinedeki favoriyi hazırlar")
    favori.add_argument("no", help="favori numarası (1-15)")
    return a


def main(argv=None, yaz=_ekrana, sor=_sor, oturum_ayarlari=None,
         hazir_bekleme=HAZIR_BEKLEME_SN):
    args = ayristirici().parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9.:\-]{1,64}", args.adres):
        yaz("--adres: IP adresi olmalı")
        return 2
    if args.sor_ma and not args.evet:
        yaz("--sor-ma yalnız --evet ile kullanılır")
        return 2
    if args.izle is None:
        args.izle = 0.0 if args.komut == "durum" else IZLE_SN
    if not 0 <= args.izle <= 3600:
        yaz("--izle: 0-3600 sn")
        return 2
    # --profil verilirse calisma dizinine gore; verilmezse ev/kahve_profil.zip
    args.profil = (Path(args.profil).expanduser().resolve() if args.profil
                   else profil_yolu({}))
    return calistir(args, yaz=yaz, sor=sor, oturum_ayarlari=oturum_ayarlari,
                    hazir_bekleme=hazir_bekleme)


if __name__ == "__main__":
    sys.exit(main())
