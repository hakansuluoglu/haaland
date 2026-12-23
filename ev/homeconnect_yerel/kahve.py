"""Kahve makinesi: kullanicinin dili <-> profil. Saf hesap: G/C yok,
cihaza bir sey gondermez (gonderen oturum.py; sinirlari yazma.py ayrica
denetler).

  icecek_coz(aciklama, metin)        "kapuçino" / "Cappuccino" / "Doppio"
                                     -> program uid (yalniz izinli icecekler)
  istek_coz(deger)                   {"program": ..., "sertlik": ...} | JSON
                                     metni | duz icecek adi -> sozluk
  secenekleri_coz(aciklama, izin, program, istek)
                                     sertlik/ml/fincan/... -> [{uid, value}];
                                     aralik disi -> Turkce KahveHatasi
  favoriler(aciklama, degerler)      Favorite.001-015 -> [{no, ad, program,
                                     secenekler, ...}]
  favori_coz(aciklama, izin, degerler, no) -> (program, [{uid, value}])
  durum_ozeti(aciklama, degerler, bagli, son)
                                     surucunun durum() sozlugu (+ hal,
                                     hal_metni, baslatma_engeli)
  hal_coz(...)                       makinenin TEK durum adi (oncelik:
                                     hal_coz basligi) — panel ve uygulama
                                     ayni seyi soylesin
  menu(aciklama, izin)               icecek listesi + secenek sinirlari
                                     (GET /menu/<kimlik>)
  bildirim_satirlari(aciklama, mesaj) NOTIFY -> duz Turkce satirlar

Ad cozme (kisa adlar carpisir: Cortado/CafeCortado, Doppio/EspressoDoppio,
Coffee/XLCoffee): once Turkce takma ad tablosu, sonra kisa adin BIREBIR
(buyuk/kucuk harf, bosluk, Turkce harf farki yok sayilarak) eslesmesi,
sonra tam ad. Parca eslesmesi YOK: "dop" hicbir seye cozulmez.

Favori: makine favori programini (BSH.Common.Program.Favorite.00N) yerel
API'de baslatmiyor (bildirildi); favori, kayitli temel programi ve
secenekleriyle baslatilir (Favorite.00N.Program ayarindan okunur).
"""
import json
import re
import unicodedata

from ev.homeconnect_yerel import yazma as yazma_
from ev.homeconnect_yerel.oturum import (CALISMA_TR, KahveHatasi,
                                         SecenekReddedildi)

ONEK_ICECEK = "ConsumerProducts.CoffeeMaker.Program.Beverage."
ONEK_DUNYA = "ConsumerProducts.CoffeeMaker.Program.CoffeeWorld."
_SECENEK = "ConsumerProducts.CoffeeMaker.Option."
_DURUM = "ConsumerProducts.CoffeeMaker.Status."
FAVORI_SAYISI = 15

# 13 temel icecek: Turkce ad (ekranda) ve takma adlar (konusma / yazi)
ICECEK_TR = {
    "Ristretto": "Ristretto",
    "Espresso": "Espresso",
    "EspressoDoppio": "Duble espresso",
    "EspressoMacchiato": "Espresso macchiato",
    "Coffee": "Kahve",
    "XLCoffee": "XL kahve",
    "CaffeGrande": "Caffè grande",
    "Cappuccino": "Cappuccino",
    "LatteMacchiato": "Latte macchiato",
    "CaffeLatte": "Caffè latte",
    "MilkFroth": "Süt köpüğü",
    "WarmMilk": "Sıcak süt",
    "HotWater": "Sıcak su",
}
TAKMA_ADLAR = {
    "Ristretto": ("ristretto",),
    "Espresso": ("espresso", "espiresso"),
    "EspressoDoppio": ("duble espresso", "double espresso", "cift espresso",
                       "espresso doppio"),
    "EspressoMacchiato": ("espresso macchiato", "espresso makyato",
                          "espresso makiato"),
    "Coffee": ("kahve", "caffe crema", "kafe krema", "sade kahve"),
    "XLCoffee": ("xl kahve", "buyuk kahve"),
    "CaffeGrande": ("caffe grande", "kafe grande", "grande"),
    "Cappuccino": ("kapucino", "kapuccino", "cappuccino"),
    "LatteMacchiato": ("latte macchiato", "latte makyato", "latte makiato"),
    "CaffeLatte": ("caffe latte", "kafe latte", "latte", "sutlu kahve"),
    "MilkFroth": ("sut kopugu", "kopuk"),
    "WarmMilk": ("sicak sut", "ilik sut"),
    "HotWater": ("sicak su",),
}

# Menu gruplari (panel / uygulama bolumleri). CoffeeWorld programlari
# (ad oneki Program.CoffeeWorld.) "dunya"dir; profilde Ristretto ve
# EspressoMacchiato da CoffeeWorld GRUBUNDA durur ama adlari Beverage. ile
# baslar: onlar 13 temel icecektendir.
MENU_GRUPLARI = (
    ("sade", ("Espresso", "Ristretto", "EspressoDoppio", "Coffee",
              "XLCoffee", "CaffeGrande")),
    ("sutlu", ("Cappuccino", "LatteMacchiato", "CaffeLatte",
               "EspressoMacchiato")),
    ("su_sut", ("MilkFroth", "WarmMilk", "HotWater")),
)
_GRUP = {kisa: grup for grup, kisalar in MENU_GRUPLARI for kisa in kisalar}
_SIRA = {kisa: i for i, kisa in enumerate(
    k for _, kisalar in MENU_GRUPLARI for k in kisalar)}
# Dunyadan kahvelerde once bilinenler (panel ilk dordunu acikta gosterir);
# gerisi ada gore.
DUNYA_ONCE = ("Americano", "FlatWhite", "Cortado", "WienerMelange")
_SIRA.update({kisa: i for i, kisa in enumerate(DUNYA_ONCE)})

# Dunyadan kahveler (22 CoffeeWorld tarifi): ekranda gorunen ad
DUNYA_TR = {
    "Americano": "Americano", "BlackEye": "Black eye",
    "CafeAuLait": "Café au lait", "CafeConLeche": "Café con leche",
    "CafeCortado": "Café cortado", "ColdBrew": "Cold brew",
    "ColdBrewMacchiato": "Cold brew macchiato", "Cortado": "Cortado",
    "DeadEye": "Dead eye", "Doppio": "Doppio", "FlatWhite": "Flat white",
    "Galao": "Galão", "Garoto": "Garoto", "GrosserBrauner": "Großer Brauner",
    "Kaapi": "Kaapi", "KleinerBrauner": "Kleiner Brauner",
    "KoffieVerkeerd": "Koffie verkeerd", "RedEye": "Red eye",
    "SlowBrew": "Slow brew", "Verlaengerter": "Verlängerter",
    "VerlaengerterBraun": "Verlängerter braun",
    "WienerMelange": "Wiener Melange",
}
# Kisa tarif (ekranda adin altinda; menu `aciklama` alani)
TARIF_TR = {
    "Ristretto": "Kısa ve yoğun", "Espresso": "Küçük ve sert",
    "EspressoDoppio": "Çift espresso",
    "EspressoMacchiato": "Espresso, bir kaşık köpük",
    "Coffee": "Uzun, yumuşak", "XLCoffee": "Büyük kupa",
    "CaffeGrande": "Geniş fincan, hafif",
    "Cappuccino": "Espresso, sıcak süt, bol köpük",
    "LatteMacchiato": "Üç kat: süt, espresso, köpük",
    "CaffeLatte": "Bol sütlü, yumuşak", "MilkFroth": "Yalnız köpük",
    "WarmMilk": "Yalnız süt", "HotWater": "Çay ya da bitki çayı için",
    "Americano": "Espresso ve sıcak su",
    "BlackEye": "Kahve ve iki shot espresso",
    "CafeAuLait": "Kahve ve sıcak süt, Fransız usulü",
    "CafeConLeche": "Espresso ve sıcak süt, İspanyol usulü",
    "CafeCortado": "Espresso ve biraz süt köpüğü",
    "ColdBrew": "Soğuk demlenmiş", "ColdBrewMacchiato": "Soğuk demleme, süt",
    "Cortado": "Espresso ve az sıcak süt",
    "DeadEye": "Kahve ve üç shot espresso", "Doppio": "Çift shot espresso",
    "FlatWhite": "Çift espresso, ince süt köpüğü",
    "Galao": "Bol sütlü, Portekiz usulü",
    "Garoto": "Espresso ve süt, Brezilya usulü",
    "GrosserBrauner": "Çift mokka ve süt, Viyana usulü",
    "Kaapi": "Sütlü filtre kahve, Hint usulü",
    "KleinerBrauner": "Mokka ve süt, Viyana usulü",
    "KoffieVerkeerd": "Kahve ve bol süt, Hollanda usulü",
    "RedEye": "Kahve ve bir shot espresso",
    "SlowBrew": "Yavaş demlenmiş, yumuşak",
    "Verlaengerter": "Uzatılmış espresso",
    "VerlaengerterBraun": "Uzatılmış espresso ve süt",
    "WienerMelange": "Kahve, süt ve köpük, Viyana usulü",
}

# kullanici anahtari -> (secenek kisa adi, Turkce ad)
SECENEK_ANAHTARLARI = {
    "sertlik": ("BeanAmount", "sertlik"),
    "ml": ("FillQuantity", "miktar"),
    "fincan": ("MultipleBeverages", "fincan sayısı"),
    "sut_orani": ("CoffeeMilkRatio", "süt oranı"),
    "sicaklik": ("HotWaterTemperature", "sıcaklık"),
    "aroma": ("AromaSelect", "aroma"),
    "boy": ("BeverageSize", "boy"),
}
_ISTEK_ANAHTARLARI = ("program",) + tuple(SECENEK_ANAHTARLARI)
# sayim degerlerinin Turkcesi (ekranda) ve Turkce yazimlari (girdi)
SAYIM_TR = {
    "Mild": "hafif", "Normal": "normal", "Strong": "güçlü",
    "VeryStrong": "çok güçlü", "fine": "ince", "balanced": "dengeli",
    "distinctive": "belirgin", "Small": "küçük", "Medium": "orta",
    "Large": "büyük", "VeryLarge": "çok büyük",
}
SAYIM_GIRDI = {
    "hafif": "Mild", "yumusak": "Mild", "normal": "Normal", "orta": "Normal",
    "guclu": "Strong", "sert": "Strong", "cok guclu": "VeryStrong",
    "cok sert": "VeryStrong", "ince": "fine", "dengeli": "balanced",
    "belirgin": "distinctive", "kucuk": "Small", "buyuk": "Large",
    "cok buyuk": "VeryLarge",
}

EVRE_TR = {
    "None": None, "BeverageAborting": "iptal ediliyor", "Grinding": "öğütme",
    "BrewingUnitMovesUp": "hazırlık", "CoffeeBrewing": "demleme",
    "BrewingUnitMovesDown": "bitiriyor", "MilkFroth": "süt köpürtme",
    "HotWaterDispensing": "sıcak su", "RinsePhase": "durulama",
    "WarmMilk": "süt ısıtma", "CleaningMode": "temizlik",
    "DescalePhase": "kireç çözme", "CleanPhase": "temizlik",
    "CleaningMilkSystem": "süt sistemi temizliği",
    "SpecialRinsing": "özel durulama", "StartPhase": "başlıyor",
    "Preliminary": "ön hazırlık", "LatteMacPause": "bekleme",
}

OLAY_TR = {
    "ProgramFinished": "İçecek hazır",
    "ProgramAborted": "İçecek iptal edildi",
    "SoftwareUpdateAvailable": "Yazılım güncellemesi var",
    "SoftwareDownloadAvailable": "Yazılım güncellemesi var",
    "WaterTankEmpty": "Su tankı boş",
    "WaterTankNearlyEmpty": "Su tankı azaldı",
    "WaterTankNotInserted": "Su tankı takılı değil",
    "RefillEmptyWaterTank": "Su tankını doldur",
    "FillWatertank": "Su tankını doldur",
    "WaterCriticallyEmpty": "Su bitti",
    "NotEnoughWaterForThisKindOfBeverage": "Bu içecek için su yetmez",
    "BeanContainerEmpty": "Çekirdek haznesi boş",
    "RefillEmptyBeanContainer": "Çekirdek ekle",
    "DripTrayFull": "Damlama tepsisi dolu",
    "DripTrayNotInserted": "Damlama tepsisi takılı değil",
    "EmptyDripTray": "Damlama tepsisini boşalt",
    "EmptyDripTrayRemoveContainer": "Damlama tepsisini boşalt",
    "RemoveContainerEmptyDripTray": "Damlama tepsisini boşalt",
    "DripTrayTooFullForThisKindOfBeverage": "Damlama tepsisi bu içecek için "
                                            "fazla dolu",
    "PomaceCaveFull": "Telve haznesi dolu",
    "NotEnoughPomaceCapacityForThisKindOfBeverage": "Telve haznesi dolu",
    "CoffeeOutletMissing": "Kahve çıkışı takılı değil",
    "BrewingUnitIsMissing": "Demleme ünitesi takılı değil",
    "BUCoverIsMissing": "Demleme ünitesi kapağı takılı değil",
    "CleanBrewingUnit": "Demleme ünitesini temizle",
    "CleanBrewingUnitManually": "Demleme ünitesini temizle",
    "CloseDoor": "Kapağı kapat",
    "PlaceContainerUnderOutlet": "Çıkışın altına kap koy",
    "DeviceShouldBeDescaled": "Kireç çözme zamanı",
    "DeviceShouldBeCleaned": "Temizlik zamanı",
    "DeviceShouldBeCalcNCleaned": "Kireç çözme ve temizlik zamanı",
    "DeviceDescalingOverdue": "Kireç çözme gecikti",
    "DeviceCleaningOverdue": "Temizlik gecikti",
    "DeviceCalcNCleanOverdue": "Kireç çözme ve temizlik gecikti",
    "DeviceDescalingBlockage": "Kireç çözme yapılmadan çalışmaz",
    "DeviceCalcNCleanBlockage": "Kireç çözme ve temizlik yapılmadan çalışmaz",
    "DescalingIn20Cups": "20 fincan sonra kireç çözme",
    "DescalingIn15Cups": "15 fincan sonra kireç çözme",
    "DescalingIn10Cups": "10 fincan sonra kireç çözme",
    "DescalingIn5Cups": "5 fincan sonra kireç çözme",
    "CalcNCleanIn20Cups": "20 fincan sonra kireç çözme ve temizlik",
    "CalcNCleanIn15Cups": "15 fincan sonra kireç çözme ve temizlik",
    "CalcNCleanIn10Cups": "10 fincan sonra kireç çözme ve temizlik",
    "CalcNCleanIn5Cups": "5 fincan sonra kireç çözme ve temizlik",
    "WaterFilterShouldBeChanged": "Su filtresi değişmeli",
    "MilkContainerRemoved": "Süt kabı çıkarıldı",
    "KeepMilkTankCool": "Süt kabını soğuk tut",
    "CleanMilkTank": "Süt kabını temizle",
    "EmptyMilkTank": "Süt kabını boşalt",
    "CallHotline": "Servisi ara",
    "HeaterError": "Isıtıcı hatası",
    "TemperatureError": "Sıcaklık hatası",
    "GrinderError": "Öğütücü hatası",
    "WaterDistribError": "Su dağıtım hatası",
    "PowerSupplyError": "Elektrik hatası",
    "UnderOverVoltage": "Elektrik gerilimi uygun değil",
    "DeviceIsToCold4C": "Makine çok soğuk",
    "SystemHasRunDry": "Sistemde su kalmadı",
    "PressOnOff": "Makinede aç/kapa düğmesine bas",
    "RestartAppliance": "Makineyi yeniden başlat",
    "SwitchOffPower30sekBackOn": "Makineyi 30 saniye kapatıp aç",
    "ApplianceSwitchesOff": "Makine kapanıyor",
    "ObserveLocalAdvice": "Makinenin ekranına bak",
}
_OLAY_KAPALI = ("Off", None)

SAYACLAR = {"kahve": "BeverageCounterCoffee",
            "sutlu_kahve": "BeverageCounterCoffeeAndMilk",
            "sicak_su_ml": "BeverageCounterHotWater",
            "sicak_su": "BeverageCounterHotWaterCups",
            "sut": "BeverageCounterMilk"}
BAKIM = {"kirec_cozme": "BeverageCountdownDescaling",
         "temizlik": "BeverageCountdownCleaning",
         "kirec_ve_temizlik": "BeverageCountdownCalcNClean",
         "su_filtresi": "BeverageCountdownWaterfilter"}

_GUC = "BSH.Common.Setting.PowerState"
_CALISMA = "BSH.Common.Status.OperationState"


def sade(metin):
    """Karsilastirma bicimi: kucuk harf, Turkce harfler ASCII, yalniz harf
    ve rakam (bosluk/nokta/tire yok)."""
    metin = str(metin).replace("ı", "i").replace("İ", "i")
    metin = unicodedata.normalize("NFKD", metin)
    metin = "".join(h for h in metin if not unicodedata.combining(h))
    return re.sub(r"[^a-z0-9]", "", metin.lower())


def kisa_ad(ad):
    return (ad or "").rsplit(".", 1)[-1]


def icecek_adi(ad):
    """Program tam adi -> ekranda gorunen ad."""
    kisa = kisa_ad(ad)
    if kisa in ICECEK_TR:
        return ICECEK_TR[kisa]
    if kisa in DUNYA_TR:
        return DUNYA_TR[kisa]
    # bilinmeyen CoffeeWorld: "DeadEye" -> "Dead Eye"
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", kisa) if kisa else None


def _izinli_programlar(aciklama):
    return {u: p for u, p in aciklama.programlar.items()
            if yazma_.izinli_program_mi(p)}


def icecek_coz(aciklama, metin):
    """Icecek adi -> program uid. Bilinmeyen / izinsiz -> KahveHatasi."""
    if isinstance(metin, int) and not isinstance(metin, bool):
        if metin in _izinli_programlar(aciklama):
            return metin
        raise KahveHatasi("Bu içecek numarasını bilmiyorum.")
    hedef = sade(metin or "")
    if not hedef:
        raise KahveHatasi("Hangi içecek? Örneğin espresso ya da kapuçino.")
    programlar = _izinli_programlar(aciklama)
    for kisa, adlar in TAKMA_ADLAR.items():
        if hedef in {sade(a) for a in adlar}:
            uid = aciklama.uid(ONEK_ICECEK + kisa)
            if uid in programlar:
                return uid
    adaylar = [u for u, p in programlar.items()
               if sade(kisa_ad(p["ad"])) == hedef or sade(p["ad"]) == hedef]
    if len(adaylar) == 1:
        return adaylar[0]
    raise KahveHatasi("'%s' diye bir içecek bilmiyorum." % str(metin)[:40])


def istek_coz(deger):
    """icecek(deger) girdisi -> {"program": ..., <secenek>: ...}.
    deger: sozluk, JSON metni ya da duz icecek adi."""
    if isinstance(deger, dict):
        istek = dict(deger)
    elif isinstance(deger, str) and deger.strip().startswith("{"):
        try:
            istek = json.loads(deger)
        except ValueError:
            raise KahveHatasi("İçecek isteği okunamadı.") from None
        if not isinstance(istek, dict):
            raise KahveHatasi("İçecek isteği okunamadı.")
    elif isinstance(deger, (str, int)) and not isinstance(deger, bool):
        istek = {"program": deger}
    else:
        raise KahveHatasi("Hangi içecek? Örneğin espresso ya da kapuçino.")
    bilinmeyen = sorted(set(istek) - set(_ISTEK_ANAHTARLARI))
    if bilinmeyen:
        raise KahveHatasi("Bilinmeyen ayar: %s. Kullanılabilenler: %s."
                          % (", ".join(map(str, bilinmeyen))[:60],
                             ", ".join(SECENEK_ANAHTARLARI)))
    return istek


def _sayim_degeri(kayit, deger, tr_ad):
    """Kullanici girdisi -> sayim ham degeri."""
    uyeler = kayit["degerler"]
    if isinstance(deger, int) and not isinstance(deger, bool):
        if deger in uyeler:
            return deger
    elif isinstance(deger, str):
        hedef = sade(deger)
        ad = SAYIM_GIRDI.get(next((g for g in SAYIM_GIRDI
                                   if sade(g) == hedef), None))
        for ham, uye in uyeler.items():
            if uye == ad or sade(uye) == hedef or sade(
                    SAYIM_TR.get(uye, "")) == hedef:
                return ham
        if hedef.isdigit() and int(hedef) in uyeler:
            return int(hedef)
    raise SecenekReddedildi("%s şunlardan biri olabilir: %s."
                            % (tr_ad.capitalize(), ", ".join(
                                _sayim_gorunumu(u) for u in
                                _kullanilir_uyeler(kayit))))


def _kullanilir_uyeler(kayit):
    en_az, en_cok = kayit.get("min"), kayit.get("max")
    return [ad for ham, ad in sorted(kayit["degerler"].items())
            if (en_az is None or ham >= en_az)
            and (en_cok is None or ham <= en_cok)]


def _sayim_gorunumu(uye):
    if uye.endswith("Percent"):
        return "%%%s" % uye[:-7]
    return SAYIM_TR.get(uye, uye)


def _tamsayi(deger, tr_ad):
    if isinstance(deger, bool):
        raise SecenekReddedildi("%s sayı olmalı." % tr_ad.capitalize())
    if isinstance(deger, int):
        return deger
    if isinstance(deger, float) and deger.is_integer():
        return int(deger)
    if isinstance(deger, str):
        metin = deger.strip().lower().replace("ml", "").replace("%", "")
        if metin.strip().isdigit():
            return int(metin.strip())
    raise SecenekReddedildi("%s sayı olmalı." % tr_ad.capitalize())


def _fincan(deger):
    if isinstance(deger, bool):
        return deger
    if deger in (1, 2, "1", "2"):
        return int(deger) == 2
    if isinstance(deger, str) and sade(deger) in ("iki", "cift", "tek",
                                                  "bir"):
        return sade(deger) in ("iki", "cift")
    raise SecenekReddedildi("Fincan sayısı 1 ya da 2 olabilir.")


def secenek_degeri(kayit, anahtar, deger, icecek):
    """Tek kullanici secenegi -> ham deger; aralik disi -> Turkce
    SecenekReddedildi (soylenir). Son soz yine kapinin (yazma.py)."""
    tr_ad = SECENEK_ANAHTARLARI[anahtar][1]
    if anahtar == "fincan":
        ham = _fincan(deger)
    elif kayit.get("degerler"):
        if anahtar == "sut_orani":
            deger = "%sPercent" % _tamsayi(deger, tr_ad)
        elif anahtar == "sicaklik":
            deger = "%sC" % _tamsayi(deger, tr_ad)
        ham = _sayim_degeri(kayit, deger, tr_ad)
    else:
        ham = _tamsayi(deger, tr_ad)
    try:
        yazma_.deger_dogrula(kayit, ham)
    except yazma_.YazmaYasak:
        if kayit.get("degerler"):
            raise SecenekReddedildi("%s için %s şunlardan biri olabilir: %s."
                                    % (icecek, tr_ad, ", ".join(
                                        _sayim_gorunumu(u) for u in
                                        _kullanilir_uyeler(kayit)))) from None
        raise SecenekReddedildi(
            "%s için %s %s–%s arası olabilir%s." % (
                icecek, tr_ad, kayit.get("min"), kayit.get("max"),
                (", %s'er artar" % kayit["adim"]) if kayit.get("adim")
                else "")) from None
    return ham


def varsayilan_deger(kayit):
    """Profildeki program-ici varsayilan (metin: "60", "false") -> ham
    deger; kapidan gecmiyorsa None (EspressoDoppio BeanAmount 100)."""
    ham = kayit.get("varsayilan")
    if ham is None:
        return None
    if kayit.get("icerik") == "mantiksal":
        deger = {"true": True, "false": False}.get(str(ham).strip().lower())
    else:
        try:
            sayi = float(ham)
        except (TypeError, ValueError):
            return None
        deger = int(sayi) if sayi.is_integer() else None
    if deger is None:
        return None
    try:
        yazma_.deger_dogrula(kayit, deger)
    except yazma_.YazmaYasak:
        return None
    return deger


def tam_secenekler(izin, program, secenekler, canli=None, secili=None):
    """Profilde activeProgram fullOptionSet="true": baslatma mesaji
    icecegin yazilabilir seceneklerini tam takim tasir (homeconnect_websocket
    Program._build_options eksikleri doldurur). Kullanicinin verdigi aynen;
    verilmeyen profildeki program varsayilaniyla (kapidan geciyorsa).
    Canli tarif (canli: oturum.aciklama_degisiklikleri()) makinede SECILI
    programi anlatir (gercek dokumde bir Americano favorisi secili, AromaSelect
    "kullanilamaz"): yalniz secili == hedef iken su an yazilamaz gorunen
    secenek doldurulmaz; baska icecek seciliyken canli tarif yok sayilir.
    Profil sirasiyla."""
    verilen = {s["uid"]: s["value"] for s in secenekler}
    canli = canli if (canli and secili == program) else {}
    sonuc = []
    for uid, kayit in izin.programlar.get(program, {}).items():
        if uid in verilen:
            deger = verilen[uid]
        elif yazma_.canli_yazilabilir_mi(canli.get(uid)):
            deger = varsayilan_deger(kayit)
        else:
            deger = None
        if deger is not None:
            sonuc.append({"uid": uid, "value": deger})
    return sonuc


def secenekleri_coz(aciklama, izin, program, istek):
    """istek sozlugundeki ayarlar -> [{uid, value}] (istek sirasiyla).
    Icecekte olmayan ayar ya da aralik disi deger -> SecenekReddedildi."""
    icecek = icecek_adi(aciklama.ad(program))
    sonuc = []
    for anahtar, deger in istek.items():
        if anahtar == "program" or deger is None:
            continue
        kisa, tr_ad = SECENEK_ANAHTARLARI[anahtar]
        uid = aciklama.uid(_SECENEK + kisa)
        kayit = izin.programlar.get(program, {}).get(uid)
        if kayit is None:
            raise SecenekReddedildi("%s için %s ayarlanamıyor."
                                    % (icecek, tr_ad))
        sonuc.append({"uid": uid,
                      "value": secenek_degeri(kayit, anahtar, deger, icecek)})
    return sonuc


# --- favoriler ---

def _favori_uidleri(aciklama, no):
    taban = "BSH.Common.Setting.Favorite.%03d." % no
    return {alan: aciklama.uid(taban + alan)
            for alan in ("Functionality", "Name", "Program")}


def favoriler(aciklama, degerler):
    """Dolu favoriler: [{"no", "ad", "program", "icecek", "secenekler"
    ([{uid, value}])}]. Bos ("Off") olanlar listede yok."""
    sonuc = []
    for no in range(1, FAVORI_SAYISI + 1):
        uidler = _favori_uidleri(aciklama, no)
        if None in uidler.values():
            continue
        islev = degerler.get(uidler["Functionality"])
        if islev is None or aciklama.deger_coz(
                uidler["Functionality"], islev) == "Off":
            continue
        kayit = degerler.get(uidler["Program"])
        liste = (kayit or {}).get("list") if isinstance(kayit, dict) else None
        if not liste or not isinstance(liste[0], dict):
            continue
        program = liste[0].get("program")
        secenekler = [{"uid": o.get("uid"), "value": o.get("value")}
                      for o in liste[0].get("options") or []
                      if isinstance(o, dict)]
        sonuc.append({"no": no, "ad": degerler.get(uidler["Name"]) or "",
                      "program": program,
                      "icecek": icecek_adi(aciklama.ad(program)),
                      "secenekler": secenekler})
    return sonuc


def favori_coz(aciklama, izin, degerler, no):
    """Favori numarasi -> (temel program uid, [{uid, value}]). Bos ya da
    izinsiz icecek -> KahveHatasi; ayarlar kapidan gecmezse
    SecenekReddedildi (hicbir sey gonderilmez)."""
    try:
        no = int(str(no).strip())
    except (TypeError, ValueError):
        raise KahveHatasi("Favori numarası 1 ile %d arası olmalı."
                          % FAVORI_SAYISI) from None
    if not 1 <= no <= FAVORI_SAYISI:
        raise KahveHatasi("Favori numarası 1 ile %d arası olmalı."
                          % FAVORI_SAYISI)
    bulunan = next((f for f in favoriler(aciklama, degerler)
                    if f["no"] == no), None)
    if bulunan is None:
        raise KahveHatasi("%d numaralı favori boş." % no)
    program = bulunan["program"]
    if program not in izin.programlar:
        raise KahveHatasi("%d numaralı favori bir içecek değil." % no)
    for oge in bulunan["secenekler"]:
        try:
            yazma_.deger_dogrula(izin.secenek_kaydi(program, oge["uid"]),
                                 oge["value"])
        except yazma_.YazmaYasak:
            raise SecenekReddedildi(
                "%d numaralı favorinin ayarları bu içecekte geçerli değil."
                % no) from None
    return program, bulunan["secenekler"]


# --- durum ---

def _oku(aciklama, degerler, ad):
    uid = aciklama.uid(ad)
    if uid is None or uid not in degerler:
        return None
    return aciklama.deger_coz(uid, degerler[uid])


def uyarilar(aciklama, degerler):
    """Etkin olaylar (Off olmayan) -> kisa Turkce cumleler."""
    sonuc = []
    for uid, kayit in sorted(aciklama.olaylar.items()):
        if uid not in degerler:
            continue
        if aciklama.deger_coz(uid, degerler[uid]) in _OLAY_KAPALI:
            continue
        kisa = kisa_ad(kayit.get("ad"))
        metin = OLAY_TR.get(kisa) or "Uyarı: %s" % re.sub(
            r"(?<=[a-z0-9])(?=[A-Z])", " ", kisa)
        if metin not in sonuc:
            sonuc.append(metin)
    return sonuc


def _program_gorunumu(aciklama, degerler, uid):
    if not uid:
        return None
    ad = aciklama.ad(uid)
    if ad and ".Program.Favorite." in ad:
        no = int(ad.rsplit(".", 1)[-1])
        f = next((f for f in favoriler(aciklama, degerler)
                  if f["no"] == no), None)
        return "Favori %d%s" % (no, " (%s)" % (f["ad"] or f["icecek"])
                                if f else "")
    return icecek_adi(ad) if ad else str(uid)


def _istek_degeri(aciklama, anahtar, uid, ham):
    """Makinedeki ham secenek degeri -> icecek isteginin kabul ettigi deger
    (icecek({...}) ayni sozlukle geri yollanabilsin): sertlik "Strong",
    ml 160, fincan 1|2, sut_orani 70, sicaklik 90, aroma "balanced"."""
    if anahtar == "fincan":
        return 2 if ham is True else 1
    deger = aciklama.deger_coz(uid, ham)
    if anahtar in ("sut_orani", "sicaklik") and isinstance(deger, str):
        rakam = re.sub(r"[^0-9]", "", deger)
        return int(rakam) if rakam else deger
    return deger


def _favori_gorunumu(aciklama, favori):
    """Favori -> {"no", "ad", "icecek" (ekranda), "program" (menu
    anahtari), "ayarlar" (icecek isteginin anahtarlari ve degerleri)}."""
    secenekler = {}
    for oge in favori["secenekler"]:
        kisa = kisa_ad(aciklama.ad(oge["uid"]))
        anahtar = next((a for a, (k, _) in SECENEK_ANAHTARLARI.items()
                        if k == kisa), None)
        if anahtar is None:
            continue
        secenekler[anahtar] = _istek_degeri(aciklama, anahtar, oge["uid"],
                                            oge["value"])
    return {"no": favori["no"], "ad": favori["ad"],
            "icecek": favori["icecek"],
            "program": kisa_ad(aciklama.ad(favori["program"])),
            "ayarlar": secenekler}


# --- tek durum adi (hal) ---

HALLER = ("uyku", "isiniyor", "hazir", "hazirlaniyor", "elle",
          "uzaktan_kapali", "uyari", "baglanti_yok")
_ICECEK_SURUYOR = ("Run", "Pause", "ActionRequired", "Aborting",
                   "DelayedStart", "Finished")
# Icecegi baslatmayi ENGELLEYEN olaylar -> (kutucuk satiri, engel cumlesi).
# Digerleri (yazilim guncellemesi, "20 fincan sonra kirec", ProgramFinished
# ...) yalniz `uyarilar`da gorunur, hal'i degistirmez.
_SU = ("Su bitti", "Su haznesi boş")
_TEPSI = ("Tepsi dolu", "Damlama tepsisini boşalt")
_ARIZA = "Arıza"
ENGELLEYEN_OLAYLAR = {
    "WaterTankEmpty": _SU, "WaterCriticallyEmpty": _SU,
    "RefillEmptyWaterTank": _SU, "FillWatertank": _SU,
    "SystemHasRunDry": ("Su bitti", "Sistemde su kalmadı"),
    "WaterTankNotInserted": ("Su haznesi takılı değil",
                             "Su haznesi takılı değil"),
    "BeanContainerEmpty": ("Çekirdek bitti", "Çekirdek haznesi boş"),
    "RefillEmptyBeanContainer": ("Çekirdek bitti", "Çekirdek haznesi boş"),
    "DripTrayFull": _TEPSI, "EmptyDripTray": _TEPSI,
    "EmptyDripTrayRemoveContainer": _TEPSI,
    "RemoveContainerEmptyDripTray": _TEPSI,
    "DripTrayNotInserted": ("Tepsi takılı değil",
                            "Damlama tepsisi takılı değil"),
    "PomaceCaveFull": ("Telve dolu", "Telve haznesi dolu"),
    "CoffeeOutletMissing": ("Çıkış takılı değil",
                            "Kahve çıkışı takılı değil"),
    "BrewingUnitIsMissing": ("Demleme ünitesi yok",
                             "Demleme ünitesi takılı değil"),
    "BUCoverIsMissing": ("Kapak açık", "Demleme ünitesi kapağı takılı değil"),
    "CloseDoor": ("Kapak açık", "Kapağı kapat"),
    "DeviceDescalingBlockage": ("Kireç çözme gerek",
                                "Kireç çözme yapılmadan çalışmaz"),
    "DeviceCalcNCleanBlockage": ("Bakım gerek", "Kireç çözme ve temizlik "
                                 "yapılmadan çalışmaz"),
    "CallHotline": (_ARIZA, "Servisi ara"),
    "HeaterError": (_ARIZA, "Isıtıcı hatası"),
    "TemperatureError": (_ARIZA, "Sıcaklık hatası"),
    "GrinderError": (_ARIZA, "Öğütücü hatası"),
    "WaterDistribError": (_ARIZA, "Su dağıtım hatası"),
    "PowerSupplyError": (_ARIZA, "Elektrik hatası"),
    "UnderOverVoltage": (_ARIZA, "Elektrik gerilimi uygun değil"),
    "DeviceIsToCold4C": ("Makine çok soğuk", "Makine çok soğuk"),
    "PressOnOff": ("Makineye bak", "Makinede aç/kapa düğmesine bas"),
    "RestartAppliance": ("Makineye bak", "Makineyi yeniden başlat"),
    "SwitchOffPower30sekBackOn": ("Makineye bak",
                                  "Makineyi 30 saniye kapatıp aç"),
}
ENGEL_TR = {
    "uyku": "Önce makineyi hazırla",
    "isiniyor": "Makine ısınıyor; bitince başlatabilirsin",
    "hazirlaniyor": "Makine şu an bir içecek hazırlıyor",
    "elle": "Makine şu an elle kullanılıyor",
    "uzaktan_kapali": "Uzaktan başlatma makinede kapalı — makinenin Home "
                      "Connect menüsünden aç",
    "baglanti_yok": "Makineye şu an ulaşılamıyor",
}
HAL_METNI_TR = {"uyku": "Uykuda", "isiniyor": "Isınıyor", "hazir": "Hazır",
                "elle": "Makinede kullanılıyor", "uzaktan_kapali": "Hazır",
                "baglanti_yok": "Ulaşılamıyor"}


def engelleyen_olaylar(aciklama, degerler):
    """Etkin ENGELLEYEN olaylar -> [(kutucuk satiri, engel cumlesi)]."""
    sonuc = []
    for uid, kayit in sorted(aciklama.olaylar.items()):
        tanim = ENGELLEYEN_OLAYLAR.get(kisa_ad(kayit.get("ad")))
        if tanim is None or uid not in degerler:
            continue
        if aciklama.deger_coz(uid, degerler[uid]) in _OLAY_KAPALI:
            continue
        if tanim not in sonuc:
            sonuc.append(tanim)
    return sonuc


# Calisan program bir temizlik programiysa (CleaningModes.*) icecek DEGIL:
# acilis durulamasi isinmanin parcasi, kapanis durulamasi kapanmanin; digerleri
# makinenin basinda baslatilmis bakimdir. (Gercek makine: uyandirinca
# ActiveProgram = CleaningModes.ApplianceOnRinsing, OperationState Run, %0-100.)
_TEMIZLIK = ".Program.CleaningModes."
BAKIM_HALI = {
    "ApplianceOnRinsing": ("isiniyor", "Isınıyor", None),
    "ApplianceOffRinsing": ("uyku", "Kapanıyor", "Makine kapanıyor"),
}
BAKIM_DIGER = ("elle", "Bakım programı",
               "Makinede bakım programı çalışıyor; bitince başlatabilirsin")


def temizlik_programi(ad):
    """Program adi bir temizlik programiysa kisa adi ("ApplianceOnRinsing"),
    degilse None."""
    if ad and _TEMIZLIK in ad:
        return ad.rsplit(".", 1)[-1]
    return None


def hal_coz(guc, calisma, aktif, elle, uzaktan, engeller, bagli=True,
            hazirlanan=None, ilerleme=None, temizlik=None):
    """Makinenin TEK durum adi + kutucuk satiri + baslatma engeli:
    (hal, hal_metni, baslatma_engeli). Oncelik (ilk tutan kazanir):

      1. baglanti_yok    oturum bagli degil ya da degerler bayat
      2. hazirlaniyor    icecek suruyor (OperationState Run/Pause/
                         ActionRequired/Aborting/DelayedStart ve aktif
                         program var; ya da Finished) — ayni anda
                         LocalControlActive ise `elle` (biri makinede)
      3. elle            LocalControlActive
      4. uyari           ENGELLEYEN_OLAYLAR'dan biri etkin, ya da
                         OperationState Error / ActionRequired
      5. uyku            guc On degil (bekleme modu)
      6. hazir / uzaktan_kapali   On + Ready; RemoteControlStartAllowed
                         degilse uzaktan_kapali
      7. isiniyor        On ama Ready degil (acilis durulamasi: Run ve
                         aktif program yok)

    temizlik: calisan temizlik programinin kisa adi (temizlik_programi);
    varsa icecek sayilmaz — 2. adimdan once BAKIM_HALI / BAKIM_DIGER.
    """
    if not bagli:
        return "baglanti_yok", HAL_METNI_TR["baglanti_yok"], \
            ENGEL_TR["baglanti_yok"]
    if temizlik and calisma != "Ready":
        hal, metin, engel = BAKIM_HALI.get(temizlik, BAKIM_DIGER)
        return hal, metin, engel or ENGEL_TR[hal]
    if (calisma in _ICECEK_SURUYOR and aktif) or calisma == "Finished":
        if elle is True:
            return "elle", HAL_METNI_TR["elle"], ENGEL_TR["elle"]
        ad = hazirlanan or "Hazırlanıyor"
        metin = ("%s · %%%d" % (ad, ilerleme)
                 if isinstance(ilerleme, (int, float))
                 and not isinstance(ilerleme, bool) else ad)
        return "hazirlaniyor", metin, ENGEL_TR["hazirlaniyor"]
    if elle is True:
        return "elle", HAL_METNI_TR["elle"], ENGEL_TR["elle"]
    if engeller:
        return "uyari", engeller[0][0], engeller[0][1]
    if calisma in ("Error", "ActionRequired"):
        return "uyari", "Makineye bak", "Makinenin ekranına bak"
    if guc != "On":
        return "uyku", HAL_METNI_TR["uyku"], ENGEL_TR["uyku"]
    if calisma == "Ready":
        if uzaktan is not True:
            return ("uzaktan_kapali", HAL_METNI_TR["uzaktan_kapali"],
                    ENGEL_TR["uzaktan_kapali"])
        return "hazir", HAL_METNI_TR["hazir"], None
    return "isiniyor", HAL_METNI_TR["isiniyor"], ENGEL_TR["isiniyor"]


def _hazirlanan(aciklama, degerler, aktif, son):
    """Hazirlanan icecegin ekrandaki adi: bu surucunun son baslattigi
    (favoriyse favorinin adi: "Sabah"), makinede secilen favori, ya da
    icecegin adi."""
    if not aktif:
        return None
    if son and son.get("program") == aktif and son.get("ad"):
        return son["ad"]
    ad = aciklama.ad(aktif)
    if ad and ".Program.Favorite." in ad:
        no = int(ad.rsplit(".", 1)[-1])
        f = next((f for f in favoriler(aciklama, degerler)
                  if f["no"] == no), None)
        return (f["ad"] or f["icecek"]) if f else "Favori %d" % no
    return icecek_adi(ad) if ad else None


def durum_ozeti(aciklama, degerler, bagli=True, son=None):
    """Onbellekteki degerlerden surucunun durum() sozlugu (cihaza gitmez).
    bagli: oturum bagli ve degerler taze mi (surucu soyler). son: surucunun
    son baslattigi {"program": uid, "ad": ekrandaki ad} (ya da None)."""
    guc = _oku(aciklama, degerler, _GUC)
    calisma = _oku(aciklama, degerler, _CALISMA)
    evre = _oku(aciklama, degerler, _DURUM + "ProcessPhase")
    ilerleme = _oku(aciklama, degerler, "BSH.Common.Option.ProgramProgress")
    aktif = degerler.get(aciklama.uid("BSH.Common.Root.ActiveProgram"))
    secili = degerler.get(aciklama.uid("BSH.Common.Root.SelectedProgram"))
    uzaktan = _oku(aciklama, degerler,
                   "BSH.Common.Status.RemoteControlStartAllowed")
    elle = _oku(aciklama, degerler, "BSH.Common.Status.LocalControlActive")
    temizlik = temizlik_programi(aciklama.ad(aktif)) if aktif else None
    if temizlik:
        aktif = None        # temizlik icecek degil: icecek/hazirlanan bos
    ilerleme = ilerleme if aktif else None
    hazirlanan = _hazirlanan(aciklama, degerler, aktif, son)
    hal, hal_metni, engel = hal_coz(
        guc, calisma, aktif, elle, uzaktan,
        engelleyen_olaylar(aciklama, degerler), bagli, hazirlanan,
        ilerleme, temizlik)
    return {
        "acik": guc == "On",
        "guc": {"On": "açık", "Standby": "bekleme modu"}.get(guc, guc),
        "calisma": CALISMA_TR.get(calisma, calisma),
        "hazir": guc == "On" and calisma == "Ready",
        "asama": EVRE_TR.get(evre, evre),
        "ilerleme": ilerleme,
        "icecek": _program_gorunumu(aciklama, degerler, aktif),
        "hazirlanan": hazirlanan,
        "secili": _program_gorunumu(aciklama, degerler, secili),
        "uzaktan_baslatma": uzaktan,
        "elle_kullaniliyor": elle,
        "uyarilar": uyarilar(aciklama, degerler),
        "sayaclar": {a: _oku(aciklama, degerler, _DURUM + k)
                     for a, k in SAYACLAR.items()},
        "bakima_kalan": {a: _oku(aciklama, degerler, _DURUM + k)
                         for a, k in BAKIM.items()},
        "favoriler": [_favori_gorunumu(aciklama, f)
                      for f in favoriler(aciklama, degerler)],
        "hal": hal, "hal_metni": hal_metni, "baslatma_engeli": engel,
    }


# --- menu (GET /menu/<kimlik>) ---

def _sayim_secenekleri(kayit):
    """Sayim secenegi -> [{"deger": uye adi, "ad": Turkce}] (programin
    kullanabildigi uyeler, sirayla)."""
    return [{"deger": uye, "ad": _sayim_gorunumu(uye).capitalize()}
            for uye in _kullanilir_uyeler(kayit)]


def _ml_secenegi(kayit):
    en_az, en_cok = kayit.get("min"), kayit.get("max")
    if not (isinstance(en_az, int) and isinstance(en_cok, int)):
        return None
    adim = kayit.get("adim") or 1
    varsayilan = varsayilan_deger(kayit)
    if varsayilan is None:
        varsayilan = en_az
    hazirlar = []
    for ad, ml in (("Küçük", en_az), ("Orta", varsayilan),
                   ("Büyük", en_cok)):
        try:
            yazma_.deger_dogrula(kayit, ml)
        except yazma_.YazmaYasak:
            continue
        if all(h["ml"] != ml for h in hazirlar):
            hazirlar.append({"ad": ad, "ml": ml})
    return {"en_az": en_az, "en_cok": en_cok, "adim": adim,
            "varsayilan": varsayilan, "hazirlar": hazirlar}


def _oran_secenegi(kayit):
    degerler = []
    for uye in _kullanilir_uyeler(kayit):
        rakam = re.sub(r"[^0-9]", "", uye)
        if rakam:
            degerler.append(int(rakam))
    if not degerler:
        return None
    degerler.sort()
    farklar = {b - a for a, b in zip(degerler, degerler[1:])}
    varsayilan = varsayilan_deger(kayit)
    return {"en_az": degerler[0], "en_cok": degerler[-1],
            "adim": min(farklar) if farklar else 1,
            "varsayilan": (varsayilan if varsayilan in degerler
                           else degerler[len(degerler) // 2])}


def menu(aciklama, izin):
    """Baslatilabilir icecekler (izin listesi) -> GET /menu yaniti:
    {"icecekler": [{"anahtar" (icecek isteginin `program`i), "ad",
    "grup": sade|sutlu|su_sut|dunya, "aciklama", "secenekler": {"sertlik",
    "ml", "sut_orani", "fincan2", "boy"}}]}. Profilden; makineye gitmez."""
    icecekler = []
    for uid, secenekler in izin.programlar.items():
        ad = aciklama.ad(uid) or ""
        kisa = kisa_ad(ad)
        if ad.startswith(ONEK_DUNYA):
            grup = "dunya"
        elif ad.startswith(ONEK_ICECEK):
            grup = _GRUP.get(kisa, "sade")
        else:
            continue
        kayitlar = {kisa_ad(aciklama.ad(su)): kayit
                    for su, kayit in secenekler.items()}
        sertlik = kayitlar.get("BeanAmount")
        ml = kayitlar.get("FillQuantity")
        oran = kayitlar.get("CoffeeMilkRatio")
        boy = kayitlar.get("BeverageSize")
        icecekler.append({
            "anahtar": kisa, "ad": icecek_adi(ad), "grup": grup,
            "aciklama": TARIF_TR.get(kisa, ""),
            "secenekler": {
                "sertlik": (_sayim_secenekleri(sertlik)
                            if sertlik and sertlik.get("degerler")
                            else None),
                "ml": _ml_secenegi(ml) if ml else None,
                "sut_orani": _oran_secenegi(oran) if oran else None,
                "fincan2": "MultipleBeverages" in kayitlar,
                "boy": (_sayim_secenekleri(boy)
                        if boy and boy.get("degerler") else None),
            }})
    icecekler.sort(key=lambda i: (
        ("sade", "sutlu", "su_sut", "dunya").index(i["grup"]),
        _SIRA.get(i["anahtar"], 99), sade(i["ad"])))
    return {"icecekler": icecekler}


# --- bildirimler (kahve_dene izleme) ---

_IZLENEN = {
    _GUC: "Güç", _CALISMA: "Durum",
    "BSH.Common.Option.ProgramProgress": "İlerleme",
    _DURUM + "ProcessPhase": "Aşama",
    "BSH.Common.Root.ActiveProgram": "İçecek",
    "BSH.Common.Status.RemoteControlStartAllowed": "Uzaktan başlatma",
    "BSH.Common.Status.LocalControlActive": "Elle kullanım",
}


def bildirim_satirlari(aciklama, mesaj):
    """NOTIFY mesaji -> duz Turkce satirlar (sir icermez)."""
    if mesaj.get("resource") == "/ro/descriptionChange":
        return ["(makine ayar sınırlarını güncelledi)"]
    if mesaj.get("resource") != "/ro/values":
        return []
    satirlar = []
    for oge in mesaj.get("data") or []:
        if not isinstance(oge, dict):
            continue
        uid, ham = oge.get("uid"), oge.get("value")
        ad = aciklama.ad(uid)
        if uid in aciklama.olaylar:
            deger = aciklama.deger_coz(uid, ham)
            if deger not in _OLAY_KAPALI:
                kisa = kisa_ad(ad)
                satirlar.append("Uyarı: " + (OLAY_TR.get(kisa) or kisa))
            continue
        etiket = _IZLENEN.get(ad)
        if etiket is None:
            continue
        deger = aciklama.deger_coz(uid, ham)
        if ad == _GUC:
            deger = {"On": "açık", "Standby": "bekleme modu"}.get(deger,
                                                                 deger)
        elif ad == _CALISMA:
            deger = CALISMA_TR.get(deger, deger)
        elif ad.endswith("ProcessPhase"):
            deger = EVRE_TR.get(deger, deger) or "-"
        elif ad.endswith("ProgramProgress"):
            deger = "%%%s" % deger
        elif ad.endswith("ActiveProgram"):
            deger = icecek_adi(aciklama.ad(ham)) if ham else "yok"
        elif isinstance(deger, bool):
            deger = "evet" if deger else "hayır"
        satirlar.append("%s: %s" % (etiket, deger))
    return satirlar
