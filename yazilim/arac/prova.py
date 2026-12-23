"""Prova araci — on-kontroller + dinleyiciyi on planda calistirir.

Kullanim (ses dugumu fiste; ev sunucusu ayrica calisiyor olabilir):
    cd yazilim && .venv/bin/python -m arac.prova

Once salt-okunur on-kontroller kosulur (her satir ✅/⚠️/❌ + tek satir
Turkce cozum), sonra ses.dinleyici alt surec olarak baslar. Kayit ekranda
[dinleyici] etiketiyle akar; Ctrl-C temiz kapatir. Arac hicbir cihaza komut
gondermez; denemeyi kullanici sesle ya da telefon / Mac uygulamasinin
bas-konus dugmesiyle yapar (web panelinde konusma dugmesi yok).
Arka planda kalici calistirma icin `./haaland baslat` (arac/servis.py).
"""
import hashlib
import json
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

YAZILIM = Path(__file__).resolve().parent.parent
CIHAZ_JSON = YAZILIM / "ses-dugumu" / "cihaz.json"
ONBELLEK = YAZILIM / "ses" / "onay_onbellek"
VARSAYILAN_MODEL = "claude-haiku-5-5"  # sohbet/beyin.py ile ayni
DUSUK_SINIR = 20  # bunun altindaki gunluk sinir provada kolayca asilir


_CIHAZ_JSON_OKUNAMADI = ("cihaz.json okunamadi — ses dugumu hic kurulmamis "
                         "olabilir (bkz. yazilim/README.md 'Ses dugumu' ya "
                         "da skills/setting-up-voice); bu makinenin "
                         "mikrofonuyla surdurulebilir")


def cihaz_ayar_oku(cihaz_json=CIHAZ_JSON):
    """cihaz.json'dan (adres, port); okunamazsa/semasi bozuksa None."""
    try:
        ayar = json.loads(Path(cihaz_json).read_text())
        return ayar["adres"], ayar["port"]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def cihaz_ayar_kontrol(cihaz_json=CIHAZ_JSON):
    """Ses dugumunun ayari yerinde mi? Yalniz dosyaya bakar, aga CIKMAZ —
    servis baslaticisi (arac/servis.py) calisan dinleyicinin baglantisina
    dokunmamak icin bunu kullanir."""
    if cihaz_ayar_oku(cihaz_json) is None:
        return False, _CIHAZ_JSON_OKUNAMADI
    return True, "ses dugumu ayari yerinde (cihaz.json)"


def ses_dugumu_kontrol(baglan=socket.create_connection, cihaz_json=CIHAZ_JSON):
    """Ses dugumunun ESPHome API portuna TCP yoklamasi. Kritik degil."""
    ayar = cihaz_ayar_oku(cihaz_json)
    if ayar is None:
        return False, _CIHAZ_JSON_OKUNAMADI
    adres, port = ayar
    hedef = "%s:%s" % (adres, port)
    try:
        baglan((adres, port), timeout=3).close()
        return True, "ses dugumu ulasilabilir (%s)" % hedef
    except Exception:
        return False, ("ses dugumune ulasilamadi (%s) — fiste mi? Bu "
                       "makinenin mikrofonuna dusulebilir (soz kesme kapali)"
                       % hedef)


def anahtar_kontrol(ad, ortam):
    """Ortam degiskeni var mi? Kritiklik karari cagirana ait."""
    if ortam.get(ad):
        return True, "%s ayarli" % ad
    return False, "%s yok — cozum: export %s=... ile baslat" % (ad, ad)


def claude_giris_kontrol(ortam):
    """Claude'a giris var mi? SDK sirasiyla: ANTHROPIC_API_KEY ->
    ANTHROPIC_AUTH_TOKEN -> `ant auth login` profili (~/.config/anthropic)."""
    for ad in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        if ortam.get(ad):
            return True, "%s ayarli" % ad
    ev = ortam.get("HOME")
    if ev:
        import pathlib
        klasor = pathlib.Path(ev) / ".config" / "anthropic" / "credentials"
        if klasor.is_dir() and any(klasor.glob("*.json")):
            return True, "Claude girisi var (ant auth login profili)"
    return False, ("Claude girisi yok — cozum: terminalde `ant auth login` "
                   "(ya da export ANTHROPIC_API_KEY=...)")


def sayac_kontrol(ortam):
    """Gunluk bulut cagri siniri. Sayac surec ici oldugundan (diske
    yazilmaz) kalici sayi yok; ayarli sinir raporlanir, dusukse uyarilir."""
    from sohbet import sayac
    ham = ortam.get("SOHBET_GUNLUK_SINIR")
    if ham is None:
        return True, ("gunluk bulut sinir: varsayilan %d (sayac her "
                      "baslatmada sifirdan sayar)" % sayac.VARSAYILAN_SINIR)
    try:
        sinir = int(ham)
    except ValueError:
        return False, ("SOHBET_GUNLUK_SINIR sayisal degil (%r) — varsayilan "
                       "%d kullanilacak" % (ham, sayac.VARSAYILAN_SINIR))
    if sinir <= DUSUK_SINIR:
        return False, ("gunluk sinir dusuk (%d) — prova sirasinda 'bugun cok "
                       "konustuk' freni devreye girebilir" % sinir)
    return True, "gunluk bulut sinir: %d" % sinir


def model_kontrol(ortam):
    """Bulut karari: gercek Claude kullanilir ama ucuz model onerilir."""
    model = ortam.get("SOHBET_MODEL")
    if model:
        return True, "sohbet modeli: %s" % model
    return True, "sohbet modeli: %s (varsayilan, ucuz)" % VARSAYILAN_MODEL


def hazir_sesler_kontrol(klasor=ONBELLEK):
    """sohbet.sesler.CUMLELER'in mp3'leri onbellekte mi? (OnbellekliTts
    dosya adi sozlesmesi: sha1(cumle).mp3)"""
    from sohbet import sesler
    klasor = Path(klasor)
    eksik = sorted(
        ad for ad, cumle in sesler.CUMLELER.items()
        if not (klasor / (hashlib.sha1(cumle.encode("utf-8")).hexdigest()
                          + ".mp3")).exists())
    if eksik:
        return False, ("hazir sesler eksik (%s) — cozum: .venv/bin/python "
                       "-m sohbet.sesler" % ", ".join(eksik))
    return True, "hazir sesler onbellekte (%d cumle)" % len(sesler.CUMLELER)


def testleri_kos(kosucu=subprocess.run):
    """Hizli pytest kosusu (salt okunur guvence). Kritik degil."""
    try:
        sonuc = kosucu([sys.executable, "-m", "pytest", "tests/", "-q"],
                       cwd=str(YAZILIM), capture_output=True, text=True,
                       timeout=600)
    except Exception as hata:
        return False, "birim testler kosulamadi: %s" % hata
    kuyruk = ((sonuc.stdout or "").strip().splitlines()[-1:]
              or (sonuc.stderr or "").strip().splitlines()[-1:]
              or ["cikti yok"])
    if sonuc.returncode == 0:
        return True, "birim testler gecti (%s)" % kuyruk[0]
    return False, "birim testler KALDI (%s)" % kuyruk[0]


class Karar:
    """On-kontrollerin ciktisi: prova nasil baslasin?"""

    def __init__(self):
        self.devam = True       # False -> hic baslatma
        self.mik_dususu = False  # ses dugumu yok -> --kaynak ag verilmez


def _evet_mi(cevap):
    return cevap.strip().lower() in ("e", "evet")


def kontrolleri_kos(ortam=None, sor=input, yaz=print,
                    dugum=ses_dugumu_kontrol,
                    testler=testleri_kos, sesler=hazir_sesler_kontrol):
    """On-kontrolleri sirayla kosar, sonuclari basar, Karar dondurur.

    Sira: ses dugumu, Claude girisi, ELEVENLABS, sayac, model, birim
    testler, hazir sesler. Yalniz iki durum durdurur: Claude girisi yok,
    ya da kullanicinin 'dur' dedigi sorular.
    """
    ortam = os.environ if ortam is None else ortam
    karar = Karar()
    yaz("— on-kontroller —")

    ok, mesaj = dugum()
    yaz(("✅" if ok else "⚠️"), mesaj)
    if not ok:
        if _evet_mi(sor("Bu makinenin mikrofonuyla devam edeyim mi? "
                        "(soz kesme kapali calisir) [e/h] ")):
            karar.mik_dususu = True
        else:
            yaz("prova durduruldu — ses dugumunu fise tak, tekrar dene")
            karar.devam = False
            return karar

    ok, mesaj = claude_giris_kontrol(ortam)
    yaz(("✅" if ok else "❌"), mesaj)
    if not ok:
        yaz("prova durduruldu — sohbet beyni Claude girisi olmadan calisamaz")
        karar.devam = False
        return karar

    ok, mesaj = anahtar_kontrol("ELEVENLABS_API_KEY", ortam)
    if not ok:
        mesaj += " — yerel TTS'e dusulur, soz kesme kapali"
    yaz(("✅" if ok else "⚠️"), mesaj)

    ok, mesaj = sayac_kontrol(ortam)
    yaz(("✅" if ok else "⚠️"), mesaj)
    ok, mesaj = model_kontrol(ortam)
    yaz(("✅" if ok else "⚠️"), mesaj)

    ok, mesaj = testler()
    yaz(("✅" if ok else "⚠️"), mesaj)
    if not ok and not _evet_mi(sor("Testler kirmizi. Yine de devam "
                                   "edeyim mi? [e/h] ")):
        yaz("prova durduruldu — once testleri duzelt")
        karar.devam = False
        return karar

    ok, mesaj = sesler()
    yaz(("✅" if ok else "⚠️"), mesaj)
    return karar


def komutlari_kur(karar):
    """Baslatilacak alt surec komutlari. Saf fonksiyon (testli)."""
    dinleyici = [sys.executable, "-m", "ses.dinleyici"]
    if not karar.mik_dususu:
        dinleyici += ["--kaynak", "ag"]
    dinleyici.append("--sohbet")
    return [("dinleyici", dinleyici)]


def _akit(surec, etiket, yaz):
    """Alt surecin ciktisini satir satir etiketleyip basar (ayri thread)."""
    for satir in surec.stdout:
        yaz("[%s] %s" % (etiket, satir.rstrip()))


def _kapat(surecler, akiticilar, yaz):
    """Once nazikce (SIGINT), 5 sn icinde olmazsa kill; sonra log
    thread'lerini join et ki kuyrukta kalan satirlar basilsin."""
    import signal
    for _, s in surecler:
        if s.poll() is None:
            try:
                s.send_signal(signal.SIGINT)
            except Exception:
                pass
    for etiket, s in surecler:
        try:
            s.wait(timeout=5)
        except subprocess.TimeoutExpired:
            yaz("[%s] kapanmadi, olduruluyor" % etiket)
            s.kill()
            s.wait()
    for t in akiticilar:
        t.join(timeout=2)
    yaz("prova kapandi — gorusuruz")


def surecleri_calistir(komutlar, baslatici=subprocess.Popen, yaz=print,
                       bekle_sn=1.0):
    """Surecleri sirayla baslatir (oncekiler ayaga kalksin diye arada
    bekle_sn), loglarini etiketli akitir, Ctrl-C'de hepsini kapatir.
    Bir surec kendiliginden olurse digerleri de kapatilir — yarim prova
    yaniltmasin."""
    surecler = []
    akiticilar = []
    try:
        for etiket, argv in komutlar:
            # PYTHONUNBUFFERED: boruya yazan Python varsayilan olarak blok
            # tamponlar; bu olmadan alt surec loglari canli akmaz.
            s = baslatici(argv, cwd=str(YAZILIM), stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, bufsize=1,
                          env=dict(os.environ, PYTHONUNBUFFERED="1"))
            t = threading.Thread(target=_akit, args=(s, etiket, yaz),
                                 daemon=True)
            t.start()
            surecler.append((etiket, s))
            akiticilar.append(t)
            time.sleep(bekle_sn)
        while True:
            for etiket, s in surecler:
                if s.poll() is not None:
                    yaz("[%s] beklenmedik sekilde kapandi (kod %s) — "
                        "prova durduruluyor" % (etiket, s.returncode))
                    _kapat(surecler, akiticilar, yaz)
                    return
            time.sleep(0.5)
    except KeyboardInterrupt:
        yaz("")
        _kapat(surecler, akiticilar, yaz)
    except BaseException:
        # Ornegin ikinci surec baslatilamadi (FileNotFoundError/OSError):
        # ilk surec arkada yetim kalmasin — once kapat, sonra hatayi yukari ver.
        _kapat(surecler, akiticilar, yaz)
        raise


def secenekleri_oku(argv):
    """Secenek yok; --help kullanimi yazip 0, bilinmeyen secenek 2 ile
    cikar (SystemExit) — kontrollerden ve dinleyiciden ONCE."""
    import argparse
    ayirici = argparse.ArgumentParser(
        prog="python -m arac.prova",
        description="Salt okunur on-kontroller, sonra dinleyiciyi "
                    "(ses.dinleyici) on planda baslatir; Ctrl-C kapatir. "
                    "Anahtarlar varsa bulut istekleri (ucretli) yapilir.",
        epilog="Ayrinti: yazilim/README.md ve skills/setting-up-voice.")
    return ayirici.parse_args(argv)


def main(argv=None):
    try:
        secenekleri_oku(sys.argv[1:] if argv is None else argv)
    except SystemExit as cikis:
        return cikis.code
    karar = kontrolleri_kos()
    if not karar.devam:
        return 0
    if karar.mik_dususu:
        print("not: bu makinenin mikrofonu — soz kesme ve ses dugumu "
              "kopma dususu calismaz")
    print("(Ctrl-C her seyi kapatir)")
    surecleri_calistir(komutlari_kur(karar))
    return 0


if __name__ == "__main__":
    sys.exit(main())
