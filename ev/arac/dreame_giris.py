"""Dreamehome hesabina bir kerelik giris — robot supurgeyi buluttan yonetmek
icin oturum alir, hazir cihazlar.json kaydini basar.

Kullanim (depo kokunden, KENDI terminalinde):
    python -m ev.arac.dreame_giris          # e-posta + sifre
    python -m ev.arac.dreame_giris --kod    # e-postaya kod
    … --yeniden    kayitli oturumu yok say (baska hesaba gecerken)
    … --bolge sg   giris sunucusu (varsayilan eu); kayitli oturum baska
                   sunucudaysa o sunucuya yeniden giris yapar

Neden: Dreamehome uygulamasina kayitli supurge yerel agdan yonetilemiyor
(ev/README.md "Dreame robot supurge"); komutlar Dreame'in bulutundan gider
ve bunun icin hesaba bir kez giris gerekir.

🧑 Arac e-postayi ve sifreyi sorar (sifre yazarken gorunmez). Sifre yalniz
Dreame'in giris sunucusuna, ozeti alinarak gider; komut satirindan
verilemez, ekrana ya da dosyaya yazilmaz. Dosyaya yalniz sunucunun verdigi
OTURUM yazilir: ev/gizli.json -> `dreame_oturum` (erisim + yenileme
belirteci, bitis ani, bolge; kip 600). E-posta saklanmaz. Sonra hesaptaki
cihazlar ad / model / cevrimici diye listelenir (belirtec ve cihaz numarasi
ASLA yazilmaz) ve ev/cihazlar.json'a yapistirilacak kayit basilir;
cihazlar.json'a otomatik yazilmaz.

`--kod`: sifre yerine e-postaya gelen dogrulama koduyla giris. Bu yolun TEK
acik kaynagi var (genericJE/dreame-mocker); gercek hesapla `eu`da bir kez
kabul edildi (liste bos dondu, asagida). Kaynagin uyarisi: kodla giris hesabin baska bir kimligine dusebilir ve
cihazlar orada gorunmeyebilir. Kod hakki sinirli (sunucu "kalan" sayisini
bildirir): arac kendiliginden yeniden kod istemez.

Sifre reddedilirse arac YENIDEN DENEMEZ: Dreame ust uste yanlis denemede
hesabi kilitleyebiliyor (Brandawg93/dreame-vacuum-client README).

Bolge: Dreame'de hesap sunucular arasinda ortak, CIHAZLAR degil (kaynak:
Homey istemcisi, bkz. dreamehome.py "Bolge"): giris `eu`da kabul edilip
liste bos donebilir. Turkiye'nin hangi sunucuda oldugunu veren kaynak yok;
varsayilan `eu`. Cihaz listesi once giris yapilan sunucuya sorulur; bossa
ayni oturumla (sifre yeniden gitmeden) oteki sunuculara da sorulur ve HER
birinin cevabi ayri ayri gosterilir ("bos" / "bu girisi tanimadi" /
"ulasilamadi"). Oteki sunucular girisi tanimiyorsa oraya AYRI giris gerekir:
`--bolge <ad>` — her calistirmada TEK giris; arac sifreyle sunuculari
kendiliginden DOLASMAZ. Cihaz cikmasa da oturum saklanir (sonraki bakis
sifre istemez).

Tani: her calistirma ~/.local/state/haaland/dreame_tani.json dosyasina
SIRSIZ bir ozet yazar (giris yanitinin bolge / alan / ulke / dil degerleri
ve alan adlari; her sunucunun HTTP kodu, `code`, kayit sayisi). Belirtec,
kullanici numarasi, cihaz numarasi, e-posta YOK.

Protokol ve kaynaklari: ev/suruculer/dreamehome.py basligi. Ag erisimi
yalniz oradan (dreamehome.http_istek); testler onu sahteler.

⚠️ Gercek hesapla (tek hesap, tek supurge): kodla ve sifreyle
giris `eu`da kabul edildi, liste bos dondu; `sg` sunucusunda giris ve cihaz
listesi bir L20 Ultra ile calisti (ev/README.md "Dreame robot supurge").
Bu aracin dolu listeden bastigi kayit taslaginin o hesapla denetlendigi
kayitli degil; denenmemis say.

Lisans notu: giris reddi ayrimi ve bolge arama mantigi
pgrootkop-cmyk/com.dreame.vacuum.cloud'dan (MIT, "Copyright (c) 2025
p.grootkop"); uyarlanan kod ev/suruculer/dreamehome.py'de (_giris_reddi).
Ayrinti ve MIT metni: THIRD-PARTY-NOTICES.md (depo koku).
"""
import argparse
import getpass
import json
import os
import sys
import time
from pathlib import Path

from ev import arac, kayit
from ev.arac import hue_esle
from ev.suruculer import dreame, dreamehome

KOMUT = arac.komut("dreame_giris")
OTURUM_ANAHTARI = dreamehome.OTURUM_ANAHTARI
KOD_DENEME = 3              # ayni kod anahtariyla en cok bu kadar yazim
VARSAYILAN_ODA = "mutfak"   # oda sorusunda Enter (ornek kayittaki gibi)
VARSAYILAN_ULKE = "TR"
KOD_DILI = "en"             # kaynak yalniz "en" ile denemis
TANI_SURUMU = 2
TANI_ADI = "dreame_tani.json"


def _ekrana(satir):
    print(satir, flush=True)


def _maskele(hata, sirlar=()):
    """Hata metni; icinde sir gecerse yildizlanir (son savunma hatti)."""
    metin = str(hata)
    for sir in sirlar:
        if sir:
            metin = metin.replace(str(sir), "***")
    return metin


def _oturum_sirlari(oturum):
    return [oturum.get(a) for a in ("erisim", "yenileme")] if oturum else []


def oturum_kaydet(oturum, gizli_dosya):
    """Oturumu gizli.json'a isler (atomik, kip 600; diger degerlere
    dokunmaz)."""
    hue_esle.gizli_yaz(oturum, gizli_dosya, OTURUM_ANAHTARI)


def oturum_oku(gizli_dosya):
    """Kayitli oturum -> sozluk | None."""
    try:
        kayitli = hue_esle.gizli_oku(gizli_dosya).get(OTURUM_ANAHTARI)
    except (OSError, ValueError):
        return None
    if (isinstance(kayitli, dict) and kayitli.get("erisim")
            and kayitli.get("yenileme")):
        return kayitli
    return None


def tani_yaz(cihazlar, bolge, dosya):
    """Cihaz listesinin SIRSIZ ozeti (ad, model, cevrimici) — belirtec ve
    cihaz numarasi yok. Yardimci model adini buradan okur."""
    ozet = [{"ad": c["ad"], "model": c["model"], "cevrimici": c["cevrimici"],
             "bolge": bolge,
             "tabloda": c["model"] in dreame.MODELLER} for c in cihazlar]
    dosya = Path(dosya)
    dosya.parent.mkdir(parents=True, exist_ok=True)
    dosya.write_text(json.dumps(ozet, indent=2, ensure_ascii=False) + "\n",
                     encoding="utf-8")


def sorun_tanisi_yaz(tani, dosya, gizlenecek=()):
    """Girisin ve sunucu sunucu cihaz aramasinin SIRSIZ ozeti. Son savunma:
    `gizlenecek`teki her deger (belirtec, sifre, kod, e-posta, kullanici
    numarasi) metinde gecerse yildizlanir."""
    metin = json.dumps(tani, indent=2, ensure_ascii=False, default=str)
    for sir in gizlenecek:
        if sir and len(str(sir)) >= 6:
            metin = metin.replace(str(sir), "***")
    dosya = Path(dosya)
    dosya.parent.mkdir(parents=True, exist_ok=True)
    dosya.write_text(metin + "\n", encoding="utf-8")


_SONUC_SOZU = {
    "cihaz_var": "cihaz var",
    "bos": "giriş kabul edildi, cihaz yok",
    "belirtec_reddedildi": "bu girişi tanımadı",
    "sunucu_hatasi": "hata verdi",
    "ulasilamadi": "ulaşılamadı",
}


def _deneme_satiri(t):
    ek = []
    if t.get("http") is not None and t["sonuc"] != "bos":
        ek.append("HTTP %s" % t["http"])
    if t["sonuc"] in ("sunucu_hatasi", "belirtec_reddedildi"):
        if t.get("kod") not in (None, "0", "401"):
            ek.append("kod %s" % t["kod"])
        if t.get("soz"):
            ek.append(t["soz"])
    return "  %s%s: %s%s" % (
        t["bolge"], " (eski istek biçimiyle)" if t["bicim"] == "homey" else "",
        _SONUC_SOZU.get(t["sonuc"], t["sonuc"]),
        " (%s)" % ", ".join(ek) if ek else "")


def onceki_girisler(dosya):
    """Onceki calistirmalarin giris denemeleri (tani dosyasindan) ->
    [{"sunucu", "yol", "sonuc", "an"}]; dosya yoksa / bozuksa []. Yalniz
    bilinen bicimdeki kayitlar alinir."""
    try:
        eski = json.loads(Path(dosya).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return []
    girisler = eski.get("girisler") if isinstance(eski, dict) else None
    temiz = []
    for g in girisler if isinstance(girisler, list) else []:
        if not isinstance(g, dict) or g.get("sunucu") not in \
                dreamehome.BOLGELER:
            continue
        temiz.append({a: str(g.get(a) or "")[:40]
                      for a in ("sunucu", "yol", "sonuc", "an")})
    return temiz[-20:]


def _giris_isle(tani, bolge, yol, sonuc):
    tani.setdefault("girisler", []).append(
        {"sunucu": bolge, "yol": yol, "sonuc": sonuc, "an": tani["an"]})


def _sonraki_bolge(haric):
    """Aramada siradaki giris sunucusu (dreamehome.ARAMA_SIRASI)."""
    return next((b for b in dreamehome.ARAMA_SIRASI if b not in haric), None)


def _giris_denenenler(tani, bolge, secilen, oturum=None):
    """Daha once GIRIS denenmis sunucular: tani dosyasindaki gecmis, bu
    calistirmanin sunucusu, kayitli oturumun giris sunucusu. `--bolge`
    acikca varsayilandan baska bir sunucu istediyse varsayilan da denenmis
    sayilir (arac secenek verilmezse once onu dener)."""
    denenen = {g.get("sunucu") for g in tani.get("girisler") or []}
    denenen.add(bolge)
    denenen.add((((oturum or {}).get("giris_ozeti")) or {}).get("sunucu"))
    if secilen and secilen != dreamehome.VARSAYILAN_BOLGE:
        denenen.add(dreamehome.VARSAYILAN_BOLGE)
    return denenen


def _bos_sonuc_ozeti(denemeler, giris, denenen, yaz, sorun_dosya):
    """Cihaz cikmadiysa: her sunucunun cevabi ve DURUST sonuc — "butun
    sunuculara bakildi" degil, hangisi bos, hangisi girisi tanimadi — ve
    TEK bir sonraki adim. `giris`: tani["giris"]; `denenen`: giris
    denenmis sunucular."""
    yaz("Giriş oldu ama süpürge görünmedi. Sunucuların cevabı:")
    for t in denemeler:
        yaz(_deneme_satiri(t))
    olagan = [t for t in denemeler if t["bicim"] == "olagan"]
    ilk = olagan[0] if olagan else {}
    reddeden = [t["bolge"] for t in olagan[1:]
                if t["sonuc"] == "belirtec_reddedildi"]
    hatali = [t["bolge"] for t in olagan[1:]
              if t["sonuc"] == "sunucu_hatasi"]
    giris_sunucusu = giris.get("sunucu") or ilk.get("bolge")
    yaz("")
    if giris.get("yol") == "kod":
        # Iki kaynak (dreame-mocker, Brandawg93 README): kodla giris
        # hesabin AYRI bir kimligine duser, cihazlar orada gorunmez.
        ek = ("" if giris_sunucusu in (None, dreamehome.VARSAYILAN_BOLGE)
              else " --bolge %s" % giris_sunucusu)
        yaz("Bu giriş e-posta koduyla yapıldı; kaynaklara göre kodla giriş "
            "hesabın ayrı bir kimliğine düşer ve cihazlar orada görünmez.")
        yaz("Sıradaki adım — tek komut (şifreyle; kayıtlı kod oturumu "
            "yerine yeniden giriş yapar):")
        yaz("  %s --yeniden%s" % (KOMUT, ek))
        yaz("Şifren yoksa önce Dreamehome uygulamasında Ayarlar > Hesap ve "
            "Güvenlik > Şifre'den belirle.")
    elif (ilk.get("sonuc") == "sunucu_hatasi"
          and (ilk.get("http") == 429 or (ilk.get("http") or 0) >= 500)):
        yaz("Giriş yapılan `%s` sunucusu şu an hata verdi. Birkaç dakika "
            "sonra komutu yeniden çalıştır (şifre sorulmaz)."
            % giris_sunucusu)
    else:
        yaz("Dreame'de hesap sunucular arasında ortak, cihazlar değil "
            "(kaynak: Homey istemcisi): süpürge başka bir bölge "
            "sunucusunda kayıtlı olabilir.")
        if reddeden:
            yaz("Şu sunucular `%s` girişini tanımadı: %s. Onlara bakmanın "
                "yolu AYRI giriş." % (giris_sunucusu, ", ".join(reddeden)))
        elif hatali:
            yaz("Şu sunucular `%s` girişiyle sorulunca hata verdi: %s. "
                "Onlara bakmanın yolu AYRI giriş."
                % (giris_sunucusu, ", ".join(hatali)))
        else:
            yaz("Sorulan sunucular `%s` girişini kabul edip boş döndü; ama "
                "başka sunucudan alınmış girişle sorulan sunucunun doğru "
                "cevap verdiği kesin değil. Kesin bakmanın yolu o sunucuya "
                "AYRI giriş." % giris_sunucusu)
        aday = _sonraki_bolge(denenen)
        if aday:
            yaz("Sıradaki adım — tek komut, tek giriş (aynı e-posta ve "
                "şifre):")
            yaz("  %s --bolge %s" % (KOMUT, aday))
            yaz("E-posta o sunucuda kayıtlı değilse Dreame \"hesap yok\" "
                "der; kaynağa göre bu yanlış şifre denemesi sayılmaz. Her "
                "çalıştırmada TEK sunucu dene; art arda deneme.")
        else:
            yaz("Bütün sunuculara ayrı ayrı giriş denendi; süpürge "
                "hiçbirinde görünmedi. Bu e-posta + şifre, süpürgenin bağlı "
                "olduğu hesap kimliği olmayabilir (uygulamaya Google / "
                "Apple düğmesiyle giriliyorsa o ayrı bir kimliktir). "
                "Yeniden denemeden yardımcına göster.")
    yaz("Oturum saklandı: aynı komutu yeniden çalıştırırsan şifre sorulmaz.")
    if sorun_dosya:
        yaz("Ayrıntı (sır içermez) şu dosyada; yardımcına göster: %s"
            % sorun_dosya)


def _supurge_mu(model):
    return model.startswith(dreame.MODEL_ONEKI)


def _kayit_onerisi(cihaz, oda, kayitli, kullanilan, ayni_modelden):
    """Tablodaki supurge icin -> (kimlik, kayit, durum); durum: "yeni" |
    "ayni" | "degisti" (ayni kimlikte yerel/eski bir dreame kaydi var)."""
    yeni = {"ad": "Süpürge", "takma_adlar": [], "oda": oda, "tur": "supurge",
            "surucu": "dreame", "baglanti": dreame.BULUT,
            "model": cihaz["model"]}
    if ayni_modelden > 1:       # hesapta ayni modelden baska cihaz da var
        yeni["ad"] = cihaz["ad"]
        yeni["cihaz_adi"] = cihaz["ad"]
    for ad, eski in kayitli.items():
        if ad in kullanilan or not isinstance(eski, dict):
            continue
        if eski.get("surucu") != "dreame":
            continue
        if eski.get("baglanti") == dreame.BULUT:
            if (eski.get("model") == cihaz["model"]
                    and eski.get("cihaz_adi") == yeni.get("cihaz_adi")):
                return ad, eski, "ayni"
            continue
        # yerel (miIO) dreame kaydi: bulut kaydiyla degistirilir
        yeni["ad"] = eski.get("ad") or yeni["ad"]
        yeni["takma_adlar"] = eski.get("takma_adlar") or []
        return ad, yeni, "degisti"
    kimlik, sira = "supurge", 1
    while kimlik in kayitli or kimlik in kullanilan:
        sira += 1
        kimlik = "supurge_%d" % sira
    return kimlik, yeni, "yeni"


def _kayitli_oturumla(oturum, gizli_dosya, yaz, tani):
    """Kayitli oturumu dener -> (oturum, cihazlar) | (None, None). Sifre
    gitmez: yalniz yenileme belirteci kullanilir."""
    try:
        if dreamehome.yenileme_gerek(oturum):
            oturum = dreamehome.yenile(oturum)
            oturum_kaydet(oturum, gizli_dosya)
        try:
            return _cihazlari_bul(oturum, gizli_dosya, yaz, tani)
        except dreamehome.YetkiReddi:
            oturum = dreamehome.yenile(oturum)
            oturum_kaydet(oturum, gizli_dosya)
            return _cihazlari_bul(oturum, gizli_dosya, yaz, tani)
    except (dreamehome.OturumDustu, dreamehome.YetkiReddi):
        yaz("Kayıtlı giriş artık geçmiyor; yeniden giriş gerekiyor.")
        return None, None


def _kodla_gir(eposta, bolge, ulke, sor, yaz, sirlar):
    anahtar, kalan = dreamehome.kod_iste(eposta, bolge, KOD_DILI, ulke)
    sirlar.append(anahtar)
    yaz("Dreame e-postana bir doğrulama kodu gönderdi%s."
        % (" (kalan kod hakkı: %d)" % kalan if kalan is not None
           else ""))
    for deneme in range(1, KOD_DENEME + 1):
        kod = sor("E-postana gelen kod (yaz ve Enter'a bas; vazgeçmek için "
                  "boş bırak): ").strip().replace(" ", "")
        if not kod:
            return None
        sirlar.append(kod)
        try:
            return dreamehome.kodla_gir(eposta, anahtar, kod, bolge,
                                        KOD_DILI, ulke)
        except dreamehome.GirisReddedildi:
            if deneme == KOD_DENEME:
                raise
            yaz("Kod kabul edilmedi; e-postadaki kodu bir daha dikkatle "
                "yaz (yeni kod İSTENMEDİ, aynı kod geçerli).")
    return None


def _cihazlari_bul(oturum, gizli_dosya, yaz, tani):
    """Hesabin cihazlari -> (oturum, cihazlar). Her sunucunun cevabi
    `tani["denemeler"]`e yazilir (sirsiz).

    Once oturumun sunucusuna (giris yapilan) sorulur. Liste bos ya da
    hatali donerse AYNI oturumla (sifre gitmez) sunucunun bildirdigi
    bolgeye, sonra digerlerine sorulur; cihazlarin bulundugu sunucu oturuma
    yazilir. Ilk sunucuya ulasilamiyorsa ag yok sayilir (Ulasilamadi); o
    cevap verdiyse baska bir bolge adinin cozulmemesi / reddetmesi internet
    yok demek degil: o bolge "ulasilamadi" diye not edilip gecilir. Ilk
    sunucu belirteci reddederse YetkiReddi (cagiran yeniler)."""
    sira = [oturum.get("bolge"), oturum.get("hesap_bolgesi")]
    sira += list(dreamehome.ARAMA_SIRASI)
    denemeler = tani.setdefault("denemeler", [])
    denenen, ilk = [], None
    for bolge in sira:
        if bolge not in dreamehome.BOLGELER or bolge in denenen:
            continue
        denenen.append(bolge)
        bulunan, deneme = dreamehome.liste_dene(oturum, bolge)
        denemeler.append(deneme)
        if ilk is None:
            ilk = deneme
            if deneme["sonuc"] == "ulasilamadi":
                raise dreamehome.Ulasilamadi(deneme["neden"])
            if deneme["sonuc"] == "belirtec_reddedildi":
                raise dreamehome.YetkiReddi(
                    "Dreame erişim belirtecini kabul etmedi")
        if not bulunan:
            continue
        if bolge != oturum.get("bolge"):
            yaz("Cihazlar `%s` bölge sunucusunda bulundu; bölge "
                "kaydedildi." % bolge)
            oturum = dict(oturum, bolge=bolge)
            oturum_kaydet(oturum, gizli_dosya)
        return oturum, bulunan
    if ilk is not None and ilk["sonuc"] == "bos":
        # Hicbir sunucuda cihaz yok. Fark istek biciminde mi? Giris
        # sunucusuna bir kez de Homey istemcisinin istegiyle sorulur
        # (yalniz tani; surucu bu bicimi kullanmaz).
        bulunan, deneme = dreamehome.liste_dene(oturum, denenen[0], "homey")
        denemeler.append(deneme)
        if bulunan:
            tani["yalniz_eski_bicim"] = True
            return oturum, bulunan
    return oturum, []


def calistir(kod=False, bolge=None, ulke=VARSAYILAN_ULKE, yeniden=False,
             gizli_dosya=None, cihaz_dosya=None, sor=input,
             gizli_sor=getpass.getpass, yaz=_ekrana, tani_dosya=None,
             sorun_dosya=None):
    """Tum akis; cikis kodu doner (0 = tamam). Sifreyi, ozetini, kodu ve
    belirtecleri asla `yaz`a vermez. Sonunda (giris ya da sunucu sorgusu
    olduysa) sirsiz tani dosyasini yazar."""
    if sorun_dosya is None and tani_dosya:
        sorun_dosya = Path(tani_dosya).with_name(TANI_ADI)
    tani = {"surum": TANI_SURUMU,
            "an": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "komut": {"kod": bool(kod), "bolge": bolge, "ulke": ulke,
                      "yeniden": bool(yeniden)},
            "denemeler": [],
            "girisler": onceki_girisler(sorun_dosya) if sorun_dosya else []}
    sirlar, kimlik = [], []     # kimlik: e-posta, kullanici numarasi
    try:
        return _akis(kod, bolge, ulke, yeniden, gizli_dosya, cihaz_dosya,
                     sor, gizli_sor, yaz, tani_dosya, sorun_dosya, tani,
                     sirlar, kimlik)
    finally:
        if sorun_dosya and (tani.get("giris") or tani["denemeler"]
                            or tani.get("hata") or tani["girisler"]):
            try:
                sorun_tanisi_yaz(tani, sorun_dosya, sirlar + kimlik)
            except OSError:
                pass


def _oturum_tanisi(oturum):
    return {"sunucu": oturum.get("bolge"),
            "hesap_bolgesi": oturum.get("hesap_bolgesi"),
            "ulke": oturum.get("ulke"), "dil": oturum.get("dil"),
            "kiraci_var": bool(oturum.get("kiraci")),
            "kiraci_varsayilan": oturum.get("kiraci") == dreamehome.KIRACI}


def _akis(kod, bolge, ulke, yeniden, gizli_dosya, cihaz_dosya, sor,
          gizli_sor, yaz, tani_dosya, sorun_dosya, tani, sirlar, kimlik):
    gizli_dosya = Path(gizli_dosya or kayit.GIZLI_DOSYA)
    cihaz_dosya = Path(cihaz_dosya or kayit.CIHAZ_DOSYA)
    secilen = bolge
    bolge = bolge or dreamehome.VARSAYILAN_BOLGE
    oturum, kodla_girildi = None, False
    try:
        # Dosya sorunu giristen ONCE yakalanir: giris hakki bosa gitmesin.
        try:
            hue_esle.gizli_oku(gizli_dosya)
            kayitli = (json.loads(cihaz_dosya.read_text(encoding="utf-8"))
                       if cihaz_dosya.exists() else {})
            if not isinstance(kayitli, dict):
                raise ValueError("sozluk degil")
        except ValueError:
            yaz("ev/gizli.json ya da ev/cihazlar.json bozuk görünüyor "
                "(geçerli JSON değil). Önce onu düzeltmek gerek.")
            return 1
        if not os.access(str(gizli_dosya.resolve().parent), os.W_OK):
            yaz("ev/ klasörüne yazamıyorum; oturumu kaydedemeyeceğim için "
                "giriş yapmadan durdum.")
            return 1

        yaz("Dreamehome giriş aracı.")
        yaz("Dreame hesabına bir kez giriş yapıp robot süpürgeyi yönetmek "
            "için gereken oturumu ev/gizli.json dosyasına kaydeder.")
        cihazlar = None
        oturum = None if yeniden else oturum_oku(gizli_dosya)
        if oturum is not None:
            sirlar += _oturum_sirlari(oturum)
            kimlik.append(oturum.get("kullanici_no"))
            giris_sunucusu = ((oturum.get("giris_ozeti") or {}).get("sunucu")
                              or oturum.get("bolge"))
            if secilen and secilen not in (giris_sunucusu,
                                           oturum.get("bolge")):
                # --bolge acikca baska bir sunucu istiyor: kayitli oturum
                # orada ise yaramaz, o sunucuya yeni giris gerekir.
                yaz("Kayıtlı giriş `%s` sunucusunda; `%s` sunucusu için "
                    "yeniden giriş gerekiyor." % (giris_sunucusu, secilen))
                oturum = None
        if oturum is not None:
            yaz("Önceki giriş kayıtlı; şifre sormadan deniyorum...")
            tani["giris"] = dict(oturum.get("giris_ozeti") or {},
                                 kayitli_oturumla=True)
            oturum, cihazlar = _kayitli_oturumla(oturum, gizli_dosya, yaz,
                                                 tani)
            sirlar += _oturum_sirlari(oturum)
        if oturum is None:
            tani.pop("giris", None)
            yaz("")
            if kod:
                yaz("Şifre sorulmaz: Dreame e-postana bir kod yollar, onu "
                    "buraya yazarsın.")
                eposta = sor("Dreame hesabının e-postası: ").strip()
                if not eposta:
                    yaz("E-posta boş kaldı; bir şey yapmadan çıktım.")
                    return 1
                kimlik.append(eposta)
                oturum = _kodla_gir(eposta, bolge, ulke, sor, yaz, sirlar)
                if oturum is None:
                    yaz("Kod yazılmadı; bir şey kaydetmeden çıktım.")
                    return 1
                kodla_girildi = True
            else:
                yaz("Şifren yalnız Dreame'in giriş sunucusuna gider; "
                    "ekranda görünmez, hiçbir dosyaya yazılmaz.")
                eposta = sor("Dreame hesabının e-postası: ").strip()
                parola = gizli_sor("Şifre (yazarken ekranda görünmez; yaz "
                                   "ve Enter'a bas): ")
                if not eposta or not parola:
                    yaz("E-posta ya da şifre boş kaldı; bir şey yapmadan "
                        "çıktım.")
                    return 1
                sirlar += [parola, dreamehome.sifre_ozeti(parola)]
                kimlik.append(eposta)
                yaz("Giriş yapılıyor (`%s` sunucusu)..." % bolge)
                oturum = dreamehome.sifreyle_gir(eposta, parola, bolge,
                                                 dil=KOD_DILI, ulke=ulke)
                del parola
            sirlar += _oturum_sirlari(oturum)
            kimlik.append(oturum.get("kullanici_no"))
            tani["giris"] = dict(oturum.get("giris_ozeti") or {},
                                 kayitli_oturumla=False)
            _giris_isle(tani, bolge, "kod" if kod else "sifre", "kabul")
            # Oturum cihaz listesinden ONCE kaydedilir: sonrasi ters giderse
            # (model tabloda yok, liste alinamadi) yeniden giris gerekmesin.
            try:
                oturum_kaydet(oturum, gizli_dosya)
            except OSError as hata:
                yaz("Giriş oldu ama oturumu ev/gizli.json dosyasına "
                    "yazamadım; hiçbir şey kaydedilmedi.")
                yaz("Teknik ayrıntı: %s: %s" % (type(hata).__name__,
                                               _maskele(hata, sirlar)))
                return 1
            yaz("Giriş tamam; oturum ev/gizli.json dosyasına kaydedildi "
                "(belirteç ekrana yazılmaz, bir dahaki sefere şifre "
                "sorulmaz).")
        if cihazlar is None:
            yaz("Cihaz listesi alınıyor...")
            oturum, cihazlar = _cihazlari_bul(oturum, gizli_dosya, yaz,
                                              tani)
            sirlar += _oturum_sirlari(oturum)
        tani["oturum"] = _oturum_tanisi(oturum)
        tani["sonuc"] = "cihaz_bulundu" if cihazlar else "cihaz_yok"
        if tani_dosya and cihazlar:
            try:
                tani_yaz(cihazlar, oturum.get("bolge"), tani_dosya)
            except OSError:
                pass
        if not cihazlar:
            # Oturum SAKLANIR: sonraki bakislar (baska sunucu sorgusu,
            # cihaz paylasildiktan sonra yeniden bakma) yeni giris
            # harcamasin. Baska hesap icin --yeniden, baska sunucu icin
            # --bolge.
            giris = dict(tani.get("giris") or {})
            if kodla_girildi:
                giris["yol"] = "kod"
            _bos_sonuc_ozeti(
                tani["denemeler"], giris,
                _giris_denenenler(tani, giris.get("sunucu")
                                  or oturum.get("bolge"), secilen, oturum),
                yaz, sorun_dosya)
            return 1

        yaz("")
        if tani.get("yalniz_eski_bicim"):
            yaz("DİKKAT: cihaz listesi yalnız eski istek biçimiyle doldu; "
                "sürücü bu biçimi kullanmıyor, kayıt önermiyorum. Bu "
                "çıktıyı ve tanı dosyasını yardımcına göster.")
        yaz("Hesaptaki cihazlar:")
        for n, cihaz in enumerate(cihazlar, 1):
            if cihaz["model"] in dreame.MODELLER:
                ek = "← bağlanabilir (%s)" % (
                    dreame.MODELLER[cihaz["model"]]["ad"] or "robot süpürge")
            elif _supurge_mu(cihaz["model"]):
                ek = "(Dreame süpürge, ama bu model sürücü tablosunda yok)"
            else:
                ek = "(robot süpürge değil)"
            cevrimici = {True: "çevrimiçi", False: "çevrimdışı"}.get(
                cihaz["cevrimici"], "çevrimiçi mi bilinmiyor")
            yaz("  %d. %s — %s — %s  %s" % (
                n, cihaz["ad"], cihaz["model"] or "model yok", cevrimici, ek))
        yaz("")
        if tani.get("yalniz_eski_bicim"):
            return 1

        taslak, notlar, kullanilan, kayitli_var = {}, [], set(), False
        for cihaz in cihazlar:
            if cihaz["model"] not in dreame.MODELLER:
                if _supurge_mu(cihaz["model"]):
                    notlar.append(
                        "%s: modeli (%s) sürücü tablosunda yok; ona komut "
                        "gönderilmez. Model adını yardımcına söyle — "
                        "ev/suruculer/dreame.py tablosuna tek satır "
                        "eklenince bu komutu yeniden çalıştırman yeter, "
                        "şifre yeniden sorulmaz."
                        % (cihaz["ad"], cihaz["model"]))
                continue
            ayni_modelden = sum(1 for c in cihazlar
                                if c["model"] == cihaz["model"])
            oda = hue_esle.kimlik_uret(sor(
                "'%s' hangi odada duruyor? [Enter = %s]: "
                % (cihaz["ad"], VARSAYILAN_ODA))).split("_")[0] \
                or VARSAYILAN_ODA
            kimlik, kayit_, durum = _kayit_onerisi(
                cihaz, oda, kayitli, kullanilan, ayni_modelden)
            kullanilan.add(kimlik)
            if durum == "ayni":
                kayitli_var = True
                notlar.append("%s: ev/cihazlar.json'da zaten kayıtlı (%s); "
                              "yalnız oturum yenilendi." % (cihaz["ad"],
                                                            kimlik))
                continue
            taslak[kimlik] = kayit_
            if durum == "degisti":
                notlar.append(
                    "%s: ev/cihazlar.json'daki \"%s\" kaydı yerel bağlantı "
                    "için yazılmış; onu aşağıdakiyle değiştir."
                    % (cihaz["ad"], kimlik))
        for satir in notlar:
            yaz(satir)
        if taslak:
            yaz("Şimdi aşağıdaki kaydı ev/cihazlar.json dosyasına ekle "
                "(dıştaki süslü parantezler hariç; önceki kayıttan sonra "
                "virgül koymayı unutma). \"ad\" ve \"oda\" alanlarını "
                "istersen düzelt:")
            yaz(json.dumps(taslak, indent=2, ensure_ascii=False))
        if taslak or kayitli_var:
            yaz("Sonra ev servisini yeniden başlat: ./haaland yeniden ev")
            yaz("Not: bu girişten sonra telefondaki Dreamehome uygulaması "
                "yeniden giriş isteyebilir; isterse gir, sorun değil.")
            return 0
        yaz("Bağlanabilecek bir süpürge çıkmadı; oturum yine de kayıtlı.")
        return 1
    except dreamehome.GirisReddedildi as hata:
        soz = _maskele(hata.aciklama, sirlar + kimlik)
        tani["sonuc"] = "giris_reddedildi"
        tani["giris"] = {"sunucu": bolge, "yol": "kod" if kod else "sifre",
                         "reddedildi": True, "http": hata.durum,
                         "tur": hata.tur, "kalan": hata.kalan, "soz": soz}
        _giris_isle(tani, bolge, "kod" if kod else "sifre", hata.tur)
        if kod:
            yaz("Dreame doğrulama kodunu kabul etmedi%s."
                % (" (sunucunun sözü: %s)" % soz if soz else ""))
            yaz("Yeni kod için komutu yeniden çalıştır (kod hakkı sınırlı, "
                "art arda isteme). Yine olmazsa Dreamehome uygulamasında "
                "çıkış yap → \"Şifremi unuttum\" ile yeni şifre belirle ve "
                "şifreli yolu kullan:")
            yaz("  %s" % KOMUT)
            return 1
        if hata.tur == "bilinmeyen_hesap":
            # Kaynak: Homey istemcisi — 400 / invalid_user = e-posta bu
            # bolge sunucusunda kayitli degil; yanlis sifre denemesi degil.
            # Kayitli (baska sunucudaki) oturum varsa o sunucu zaten
            # denenmistir: yeniden onerilmez.
            eski = oturum_oku(gizli_dosya) or {}
            aday = _sonraki_bolge(_giris_denenenler(
                tani, bolge, secilen, eski) | {eski.get("bolge")})
            yaz("Dreame bu e-postayı `%s` sunucusunda tanımadı%s."
                % (bolge, " (sunucunun sözü: %s)" % soz if soz else ""))
            yaz("Bu bir şifre hatası değil: hesap başka bir bölge "
                "sunucusunda kayıtlı görünüyor (e-postayı doğru yazdığından "
                "da emin ol). Kaynağa göre bu deneme şifre hakkından düşmez.")
            if aday:
                yaz("Sıradaki adım — tek komut, tek giriş:")
                yaz("  %s --bolge %s" % (KOMUT, aday))
            yaz("Her çalıştırmada TEK sunucu dene; art arda deneme.")
            return 1
        if hata.tur == "kilitli":
            yaz("Dreame, üst üste yanlış şifre yüzünden hesabı geçici "
                "olarak kilitlemiş (kaynağa göre yaklaşık 15 dakika).")
            yaz("Şimdi yeniden DENEME; en az yarım saat bekle, sonra doğru "
                "şifreyle bir kez dene.")
            return 1
        yaz("Dreame e-posta ya da şifreyi kabul etmedi%s."
            % (" (sunucunun sözü: %s)" % soz if soz else ""))
        if hata.kalan is not None:
            yaz("Dreame'in bildirdiği kalan deneme hakkı: %d (bitince hesap "
                "bir süre kilitlenir)." % hata.kalan)
        yaz("Hemen yeniden DENEME: Dreame üst üste yanlış denemede hesabı "
            "geçici kilitleyebiliyor. Olası nedenler:")
        yaz("  1. Şifre yanlış ya da unutulmuş. Dreamehome uygulamasında "
            "çıkış yap → \"Şifremi unuttum\" ile yeni şifre belirle. Ya da "
            "şifresiz yol (e-postaya gelen kodla):")
        yaz("       %s --kod" % KOMUT)
        yaz("  2. Hesap Google / Apple ya da telefon numarasıyla açılmış: "
            "şifresi olmayabilir. Uygulamada Ayarlar > Hesap ve Güvenlik > "
            "Şifre'den bir şifre belirle; girişte hesabın e-postasını yaz.")
        yaz("  3. Hesap başka bölge sunucusunda (şu an denenen: %s). "
            "Seçenekler: %s. Örn.:" % (bolge, ", ".join(
                b for b in dreamehome.BOLGELER if b != bolge)))
        yaz("       %s --bolge sg" % KOMUT)
        return 1
    except dreamehome.Ulasilamadi as hata:
        tani["sonuc"] = "ulasilamadi"
        tani["hata"] = _maskele(hata, sirlar + kimlik)
        yaz("Dreame sunucusuna ulaşamadım: %s." % _maskele(hata, sirlar))
        yaz("İnternet bağlantını kontrol edip birkaç dakika sonra yeniden "
            "dene. (Giriş kaydedildiyse şifre yeniden sorulmaz.)")
        return 1
    except dreamehome.BulutHatasi as hata:
        tani["sonuc"] = "hata"
        tani["hata"] = "%s: %s" % (type(hata).__name__,
                                   _maskele(hata, sirlar + kimlik))
        yaz("Olmadı: %s." % _maskele(hata, sirlar))
        yaz("Dreame giriş adımlarını ya da uygulama sürümü denetimini "
            "değiştirmiş olabilir; yeniden denemeden bu çıktıyı yardımcına "
            "göster.")
        return 1
    except OSError as hata:
        yaz("Dosya ya da ağ hatası: %s: %s" % (type(hata).__name__,
                                               _maskele(hata, sirlar)))
        return 1
    except (KeyboardInterrupt, EOFError):
        yaz("")
        yaz("Yarıda kesildi.")
        return 1
    except Exception as hata:
        # Yigin izi basilmaz; metin maskelenir.
        yaz("Beklenmeyen bir hata oldu; bu satırı yardımcına göster: %s: %s"
            % (type(hata).__name__, _maskele(hata, sirlar)))
        return 1


def main(argv=None):
    ayristirici = argparse.ArgumentParser(
        description="Dreamehome hesabına giriş yapıp robot süpürge için "
                    "oturum kaydeder. E-posta ve şifre çalışırken sorulur; "
                    "komut satırından verilemez.")
    ayristirici.add_argument(
        "--kod", action="store_true",
        help="şifre yerine e-postaya gelen doğrulama koduyla giriş")
    ayristirici.add_argument(
        "--yeniden", action="store_true",
        help="kayıtlı oturumu yok say, baştan giriş yap (başka hesaba "
             "geçerken)")
    ayristirici.add_argument(
        "--bolge", choices=dreamehome.BOLGELER,
        help="giriş yapılacak bölge sunucusu (varsayılan: %s)"
             % dreamehome.VARSAYILAN_BOLGE)
    ayristirici.add_argument(
        "--ulke", default=VARSAYILAN_ULKE,
        help="hesabın ülke kodu (varsayılan: %s)" % VARSAYILAN_ULKE)
    args = ayristirici.parse_args(argv)
    if not sys.stdin.isatty():
        # getpass ucbirim yoksa sifreyi EKRANA yansitarak okur.
        _ekrana("Bu aracı kendi terminal pencerende çalıştırmalısın (şifre "
                "gizli sorulabilsin diye):")
        _ekrana("  %s" % KOMUT)
        return 2
    ulke = "".join(h for h in args.ulke.upper() if h.isascii()
                   and h.isalpha())[:2] or VARSAYILAN_ULKE
    durum_kok = Path(os.environ.get("XDG_STATE_HOME")
                     or Path.home() / ".local" / "state")
    return calistir(kod=args.kod, bolge=args.bolge, ulke=ulke,
                    yeniden=args.yeniden,
                    tani_dosya=durum_kok / "haaland" / "dreame_cihazlar.json")


if __name__ == "__main__":
    sys.exit(main())
