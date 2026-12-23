"""Dreame robot supurge surucusu — HA'siz, iki tasima:

  yerel (varsayilan)        ev agi + token (miIO/MIoT, UDP 54321);
                            tasima ev/suruculer/miio.py'deki MiioTasima.
  "baglanti": "dreamehome"  Dreame'in kendi bulutu (internet ister);
                            tasima ev/suruculer/dreamehome.py.
Ikisinde de komut govdesi ayni MIoT (get_properties / action), kimlikler
ayni tablo (MODELLER), eylemler ve durum() bicimi ayni.

Yerel yol YALNIZ Xiaomi Home (Mi Home) uygulamasina kayitli supurgelerde
calisabilir: token'i `python -m ev.arac.xiaomi_token` Xiaomi hesabindan
alir. Dreamehome uygulamasina kayitli supurge Xiaomi hesabinda gorunmez,
yerel kapisi kapalidir (ev/README.md "Dreame robot supurge") — o supurge
bulut yoluyla yonetilir. Xiaomi Home'a kayitli olmak da yetmeyebilir:
Tasshack belgelerine gore yerel kapi her cihazda acik degil ("local access
is not available on every device").

cihazlar.json kaydi — yerel:
  adres      supurgenin IP'si (modemden sabit IP ver)
  token_adi  gizli.json'daki token'in adi; araç yazar, elle yazilmaz
  model      ops. — "dreame.vacuum.r2228o" gibi; yoksa cihaza bir kez
             sorulur (miIO.info). Tabloda (MODELLER) olmayan modele HICBIR
             komut gonderilmez, durumu da okunmaz.
cihazlar.json kaydi — bulut (`python -m ev.arac.dreame_giris` hazirlar):
  baglanti   "dreamehome"
  model      ZORUNLU — hesaptaki cihaz bu adla bulunur; tabloda olmayan
             modele komut gitmez
  cihaz_adi  ops. — hesapta ayni modelden birden fazla varsa uygulamadaki
             ad (cihaz numarasi kayda yazilmaz)
  oturum_adi ops. — gizli.json'daki oturumun adi (varsayilan dreame_oturum)
Oturum (erisim + yenileme belirteci) gizli.json'da durur; suresi dolmadan
yenilenir ve yenisi dosyaya geri yazilir. Oturum yoksa ya da yenileme
reddedilirse "oturum dusmus" hatasi (servis yine acilir, yalniz supurge
karti hata gosterir): arac calistirilir, surucu yeni oturumu dosyadan
kendisi alir — servisi yeniden baslatmak gerekmez.
Bulut yolunda komut YENIDEN DENENMEZ (zaman asimina ugrayan hareket komutu
calismis olabilir); yalniz "belirtec reddedildi" (HTTP 401) sonrasi bir kez.

Eylemler (her model): supur (baslat / kaldigi yerden devam), duraklat,
devam, durdur, sarja_gonder, durum, ozet (durum tek cumle; sesli cevap
icin), saglik. ac/kapat YOK (robotun "kapali" hali yok). `devam` dokumu
olmayan modelde `supur` ile aynidir (hal okunamadigi icin).
durum() -> {"acik": calisiyor mu (supuruyor / paspasliyor / yolda),
"durum": Turkce metin, "pil": yuzde, "hata": metin | None}.

Gelismis eylemler — YALNIZ gercek cihaz dokumu olan modelde
(dreame_ozellik.DOKUMDE_VAR; bugun L20 Ultra r2394a). Baska modelde hic
sunulmazlar (`devam` disinda; o her modelde var, yukariya bkz.):
  devam             duraklatilan isi surdurur; duraklatilmamissa HATA (2.1
                    eylemi o halde tam temizlik baslatirdi)
  emis              sessiz / standart / guclu / turbo           (4.4)
  nem               paspas nemi 1-32 ya da az / orta / cok       (28.1)
  kip               supur ve sil / yalniz supur / yalniz sil / once supur
                    sonra sil  (4.23'un alt 2 biti; ust baytlar korunur)
  cleangenius       kapali / gunluk / derin   (4.50'ye {"k":"SmartHost"})
  ses               robotun konusma sesi 0-100 (7.1; deneme sesi calmaz)
  rahatsiz_etme     ac / kapat / "22:00-08:00"   (5.4 listesindeki TEK kayit)
  bul               robot sesle yerini bildirir (eylem 7.1)
  paspas_yika, kurut, kurutmayi_durdur   (eylem 4.4, girdi "2,1"/"3,1"/"3,0")
  toz_bosalt        (eylem 15.1)
  oda_temizle(ad)   kayittaki "odalar" listesinden; birden cok oda
                    "mutfak, salon"  (eylem 4.1, tur 18)
  ayrinti           butun okunabilenler (sarf omurleri, hazneler, toplamlar)
Her ayar once deger denetler (taninmayan deger -> Turkce hata + secenek
listesi, hicbir sey yollanmaz); paket / liste ayarlari (kip, cleangenius,
rahatsiz_etme) once okur, okuyamazsa YAZMAZ. Hareket / istasyon eylemleri
once robotun halini okur, uygun degilse SupurgeUygunDegil. CleanGenius
acikken tam temizlikte robot emis / kip / nemi kendi secer (T
cleangenius_cleaning): bu uc ayar o zaman yalniz oda temizliginde gecerli —
eylem sonucu bunu not olarak soyler.
durum() gelismis modelde ek alanlar verir (duz, panel satirina uygun):
kip, emis, nem, ses, cleangenius, istasyon, alan_m2 / sure_dk / ilerleme
(yalniz gorev surerken), uyari (hazne + omru esigin altina inen sarf; tek
metin). Hazneler / sarf / 4.50 YAVAS_OMUR_SN boyunca bellekten.
cihazlar.json'da ek alanlar (ikisi de ops.):
  odalar      {"Mutfak": 3, "Salon": 1} — oda adi -> harita oda numarasi;
              `python -m ev.arac.dreame_odalar` hazir blogu basar. Yoksa
              oda_temizle sunulmaz. Uygulamada oda bolunur / birlestirilirse
              numaralar degisir: araci yeniden calistir.
  sarf_esigi  sarf omru yuzde kacin altinda "yakında değişmeli" uyarisi
              (varsayilan 20; 5 ve alti "değiştir")

--- kimlikler ve kaynaklari ---
Resmi tanim: https://miot-spec.org/miot-spec-v2/instances?status=all
listesindeki 107 `dreame.vacuum.*` modelinin her birinin son surumu
(…/instance?type=<urn>) tek tek indirilip karsilastirildi:
  durum 2.1 (vacuum/status), hata 2.2 (vacuum/fault), pil 3.1
  (battery/battery-level); eylemler 2.1 start-sweep, 2.2 stop-sweeping,
  3.1 start-charge (ucu de girdisiz)
  -> 100 modelde ayni; 7 modelde FARKLI:
     ma1808/mb1808/mc1808/md1808 (1C/2C ailesi): pil 2.1, durum 3.2,
       eylem 2.1 = sarja don, 3.1 = supur (yani TERS — "sarja gonder"
       supurgeyi baslatirdi);
     2232c, test3, zz2306 (gelistirme kayitlari): durum 2.2, pil 11.1.
Bu yuzden "bilinmeyen dreame.vacuum.* modeline genel kimlikler" YOK:
tabloda olmayan model = once tanimina bak, satir ekle. Urun kodu
bicimindeki (p####, r####) 96 modelin hepsinde cekirdek kimlikler ayni
cikti; tabloya bunlardan yalniz birkaci yazildi (asagida).
  durdur 4.2 (vacuum-extend/stop-clean): resmi tanimda o 96 modelin
  75'inde var (_UZANTILI bicimi). Kalan 21'inin (_SADE bicimi; orn.
  r2257o L10 Ultra) resmi taniminda 4. servis `alarm` ya da yok; onlarda
  `durdur` da 2.2'yi (stop-sweeping) yollar.
Ikinci kaynak, Tasshack/dreame-vacuum (HA bileseni, v2.0.5) types.py:
  STATE 2.1, ERROR 2.2, BATTERY_LEVEL 3.1; START 2.1, PAUSE 2.2,
  CHARGE 3.1, STOP 4.2 — butun modellerde tek tablo. "2.2 = duraklat,
  4.2 = gorevi bitir" ayrimi YALNIZ bu kaynaktan (resmi tanim 2.2'ye
  "stop-sweeping" der). Tasshack 1808 ailesini de ayni tabloyla surdugunu
  soyluyor, resmi tanim ve python-miio (_DREAME_1C_MAPPING) tersini:
  kaynaklar celistigi icin o aile tabloya alinmadi.
Yerel miIO: python-miio (yalniz yerel calisan kutuphane)
miio/integrations/dreame/vacuum/dreamevacuum_miot.py p2008, p2009, p2028,
p2029, p2036, p2041o, p2150a, p2150o, r2205, r2228o (L10s Ultra)
modellerini destekliyor; Tasshack Mi hesabiyla ip + token varsa ayni yerel
yolu kullaniyor (protocol.py DreameVacuumDeviceProtocol). Dreamehome
hesabinda Tasshack yerel yolu hic kurmuyor (yalniz bulut).
Urun adlari: Tasshack "Supported Devices" sayfasi
(https://dv.tasshack.com/guide/more/supported-devices); adi orada olmayan
kayitlar adsiz (None).
Durum numaralari 1-18 resmi tanimlardaki deger listesi; 19-37 ve hata
kodlarinin anlami yalniz Tasshack types.py'den (DreameVacuumState,
DreameVacuumErrorCode) — metinler oradaki adlardan cevrildi, kod hep yanina
yazilir.

L20 Ultra / L20 Ultra Complete / L10s Pro Ultra (Heat) / L20s Pro: Tasshack
sayfasindaki model adlari (r2253b/c/d/m/t/u/w, r2394*, r2338*, r2377,
r9309a, r9542t) Xiaomi'nin listesinde YOK (dogrulandi: listenin tamami
tarandi; home.miot-spec.com'da r2253b, r2394a, r2338a "bulunamadi").
Listede yalniz `r2253` var (X20 Pro Plus). Buradan CIKARIM (dogrudan
kaynagi yok, guclu): tanimi olmayan urun Xiaomi Home'a eklenemez, yani bu
urunler yalniz Dreamehome'da calisir.

L20 Ultra / L20 Ultra Complete satirlari (_TASSHACK_KAYNAKLI): resmi tanim
YOK, kimlikler YALNIZ Tasshack'in butun modellere uyguladigi tek tablodan
(STATE 2.1, ERROR 2.2, BATTERY 3.1; START 2.1, PAUSE 2.2, CHARGE 3.1,
STOP 4.2). Ayni kimlikler bulut uzerinden bir baska modelde (r5025b, L40
Ultra Gen 2) Brandawg93/dreame-vacuum-client tarafindan gercek cihazla
dogrulanmis — L20 icin dogrulama degil, destekleyici.

Gercek cihaz (L20 Ultra r2394a, Dreamehome `sg`): durum()
okundu ("şarjı doldu", pil 100, hata yok) ve salt-okuma dokumu alindi
(194 soruldu, 114 var; yazilim 4.3.9_1639). ⚠️ Hicbir eylem / ayar yazmasi
gercek cihazla DENENMEDI; set_properties govdesi, eylem girdileri ve 4.23 /
4.50 / 5.4 yazma bicimleri yalniz T (ve yer yer B) kodundan. Deneme sirasi
ev/README.md "Dreame robot supurge" bolumunde.

Butun ozellik / eylem dokumu (kimlik, deger listesi, risk sinifi, "bu
modelde var mi" kaniti): ev/suruculer/dreame_ozellik.py; cihazdan salt
okuma dokumu: `python -m ev.arac.dreame_dokum`.

Lisans notu: kimlik tablolari, durum 19-37 ve hata kodu adlari (cevrilerek)
Tasshack/dreame-vacuum'dan (MIT, "Copyright (c) 2022 Tasshack"); bulutun
harita istegi bicimi Brandawg93/dreame-vacuum-client'tan (MIT, "Copyright
(c) 2026 Brandon McFarlin"). Bu kisimlar o projelerin MIT kosullarina
tabidir; python-miio (GPL-3.0) yalniz protokol bilgisi icin okundu, ondan
kod alinmadi. Ayrinti ve MIT metni: THIRD-PARTY-NOTICES.md (depo koku).
"""
import json
import random
import re
import threading
import time

from ev import kayit
from ev.surucu import Surucu, kaydet
from ev.suruculer import dreame_harita, dreame_ozellik, dreamehome, miio

MODEL_ONEKI = "dreame.vacuum."

_OZELLIKLER = {"durum": (2, 1), "hata": (2, 2), "pil": (3, 1)}
_EYLEMLER_UZANTILI = {"supur": (2, 1), "duraklat": (2, 2), "durdur": (4, 2),
                      "sarja_gonder": (3, 1)}
_EYLEMLER_SADE = dict(_EYLEMLER_UZANTILI, durdur=(2, 2))

# urun kodu -> urun adi (Tasshack sayfasi). Tablo bilerek KISA: yalniz
# denenen supurgeye (L20 Ultra) yakin L serisi + iki kaynakla da
# dogrulanan birkac model. Dogrulanan 96 modelin tamami baslikta
# sayildi; yeni satir = resmi tanimda 4.2 (vacuum-extend/stop-clean)
# varsa _UZANTILI, yoksa _SADE.
_UZANTILI = {
    "p2028a": "L10 Plus", "p2029": "L10 Pro", "r2205": "D10 Plus",
    "r2216o": "L10s Pro", "r2228o": "L10s Ultra", "r2228z": "L10s Ultra",
    "r2232b": "L10s Prime", "r2232c": "L10s Prime",
    "r2253": "X20 Pro Plus",
}
# Resmi taniminda 4.2 olmayan modeller (durdur = 2.2):
_SADE = {
    "r2232d": "L10s Prime", "r2251a": "L10 Prime", "r2257o": "L10 Ultra",
}


# Xiaomi'nin listesinde OLMAYAN, yalniz Dreamehome'da calisan modeller:
# resmi tanim yok, kimlikler yalniz Tasshack'ten (bkz. baslik). Model adlari
# Tasshack "Supported Devices" sayfasindan.
_TASSHACK_KAYNAKLI = dict(
    {kod: "L20 Ultra" for kod in (
        "r2253b", "r2253m", "r2253t", "r2253w", "r2338",
        "r2394a", "r2394f", "r2394l", "r2394s")},
    **{kod: "L20 Ultra Complete" for kod in (
        "r2253c", "r2253d", "r2253u", "r2394j", "r2394k", "r2394u")})


def _satirlar(adlar, eylemler, kaynak):
    return {MODEL_ONEKI + kod: {"ad": ad, "ozellikler": _OZELLIKLER,
                                "eylemler": eylemler, "kaynak": kaynak}
            for kod, ad in adlar.items()}


# Tam model adiyla eslesir; "benzer" ada gore tahmin YOK (bkz. baslik).
# "kaynak": "resmi" = miot-spec tanimi + Tasshack; "tasshack" = yalniz
# Tasshack.
MODELLER = dict(
    _satirlar(_UZANTILI, _EYLEMLER_UZANTILI, "resmi"),
    **_satirlar(_SADE, _EYLEMLER_SADE, "resmi"),
    **_satirlar(_TASSHACK_KAYNAKLI, _EYLEMLER_UZANTILI, "tasshack"))

# durum numarasi -> (metin, calisiyor mu). "Calisiyor" = evin icinde is
# yapiyor ya da yolda; istasyonda bekleme/sarj/yikama calisma sayilmaz.
DURUMLAR = {
    1: ("süpürüyor", True),
    2: ("bekliyor", False),
    3: ("duraklatıldı", False),
    4: ("hata verdi", False),
    5: ("istasyona dönüyor", True),
    6: ("şarj oluyor", False),
    7: ("paspas yapıyor", True),
    8: ("paspası kurutuyor", False),
    9: ("paspası yıkıyor", False),
    10: ("paspası yıkamaya dönüyor", True),
    11: ("harita çıkarıyor", True),
    12: ("süpürüp paspas yapıyor", True),
    13: ("şarjı doldu", False),
    14: ("güncelleniyor", False),
    15: ("çağrılan yere gidiyor", True),
    16: ("istasyon kendini onarıyor", False),
    17: ("paspası takmaya dönüyor", True),
    18: ("paspası bırakmaya dönüyor", True),
    # 19 ve sonrasi yalniz Tasshack (DreameVacuumState):
    19: ("su kontrolü yapıyor", False),
    20: ("su ekleyip temizliyor", True),
    21: ("paspas yıkama duraklatıldı", False),
    22: ("toz haznesini boşaltıyor", False),
    23: ("uzaktan kumandayla sürülüyor", True),
    24: ("akıllı şarjda", False),
    25: ("ikinci tur temizlik yapıyor", True),
    26: ("insanı takip ediyor", True),
    27: ("nokta temizliği yapıyor", True),
    28: ("toz boşaltmaya dönüyor", True),
    29: ("görev bekliyor", False),
    30: ("istasyon temizleniyor", False),
    31: ("su boşaltmaya dönüyor", True),
    32: ("su boşaltıyor", False),
    33: ("otomatik su boşaltıyor", False),
    34: ("toz boşaltıyor", False),
    35: ("toz torbasını kurutuyor", False),
    36: ("toz torbası kurutma duraklatıldı", False),
    37: ("ek temizliğe gidiyor", True),
}

# hata kodu -> metin (yalniz Tasshack DreameVacuumErrorCode adlarindan;
# sik gorulenler). Tabloda olmayan kod yalniz numarasiyla gosterilir.
HATALAR = {
    1: "tekerlekler boşta kaldı", 2: "uçurum sensörü hatası",
    3: "tampon sıkışmış", 4: "eğik duruyor", 5: "tampon sıkışmış",
    6: "tekerlekler boşta kaldı", 8: "toz haznesi takılı değil",
    9: "su haznesi takılı değil", 10: "su haznesi boş",
    11: "toz haznesi dolu", 12: "ana fırça sıkışmış",
    13: "yan fırça sıkışmış", 14: "fan ya da filtre tıkalı",
    15: "sol tekerlek sıkışmış", 16: "sağ tekerlek sıkışmış",
    17: "sıkıştı, dönemiyor", 18: "sıkıştı, ilerleyemiyor",
    19: "şarj istasyonunu bulamadı", 20: "pil zayıf", 21: "şarj hatası",
    28: "istasyonda elektrik yok", 29: "pil arızası",
    47: "yolu kapalı", 48: "lazer sensörü hatası",
    49: "lazer başlığı sıkışmış", 51: "filtre tıkalı",
    59: "yasak bölgede kaldı", 61: "yol bulamadı", 62: "yol bulamadı",
    63: "yolu kapalı", 64: "yolu kapalı", 68: "paspas çıkarılmalı",
    69: "paspas takılı değil", 70: "paspas takılı değil",
    71: "paspas dönmüyor", 72: "paspas dönmüyor",
    75: "pil bitti, kapandı", 76: "kirli su haznesi takılı değil",
    80: "sıkıştı", 81: "sıkıştı", 86: "kirli su haznesi dolu",
    90: "sıkıştı", 101: "toz haznesi dolu",
    102: "toz haznesi kapağı açık", 103: "toz haznesi kapağı açık",
    104: "toz haznesi dolu", 105: "temiz su haznesi sorunu",
    106: "kirli su haznesi sorunu", 107: "temiz su haznesi boş",
    117: "istasyonla bağlantı yok", 121: "toz torbası dolu",
}

_ETIKETLER = {"supur": "Başlat", "duraklat": "Duraklat", "durdur": "Durdur",
              "sarja_gonder": "Şarja gönder"}


def _onerilen(tablo, *numaralar):
    return [(tablo[no].capitalize(), tablo[no]) for no in numaralar]


# Panel karti (bkz. ev/panel_bilgi.py): dort temel dugme ana satirda, bu
# sirayla (duraklat/durdur tabloda TV icin katlanir bolumde; burada one
# alinir); ardindan devam + oda dugmeleri; ayarlar ve istasyon isleri
# katlanir "Diğer" bolumunde. ozet / ayrinti deger DONDURUR, dugmesi olmaz
# ("durum" tipi kartta cizilmez).
_EYLEM_BILGI = {ad: {"etiket": etiket, "grup": "ana", "sira": 10 * (i + 1)}
                for i, (ad, etiket) in enumerate(_ETIKETLER.items())}
_EYLEM_BILGI.update({
    "devam": {"etiket": "Devam et", "grup": "ana", "sira": 25},
    "oda_temizle": {"etiket": "Oda temizle", "tip": "secenek",
                    "grup": "ana", "sira": 50},
    "emis": {"etiket": "Emiş", "tip": "secenek", "grup": "diger",
             "sira": 110,
             "oneriler": _onerilen(dreame_ozellik.DEGERLER["emis"],
                                   0, 1, 2, 3)},
    "kip": {"etiket": "Kip", "tip": "secenek", "grup": "diger", "sira": 120,
            "oneriler": _onerilen(dreame_ozellik.DEGERLER["kip"],
                                  0, 2, 1, 3)},
    "nem": {"etiket": "Paspas nemi", "tip": "aralik", "grup": "diger",
            "sira": 130, "en_az": 1, "en_cok": 32},
    "cleangenius": {
        "etiket": "CleanGenius", "tip": "secenek", "grup": "diger",
        "sira": 140,
        "oneriler": _onerilen(
            dreame_ozellik.OTOMATIK_AYARLAR["SmartHost"][2], 0, 1, 2)},
    "paspas_yika": {"etiket": "Paspası yıka", "grup": "diger", "sira": 150},
    "kurut": {"etiket": "Paspası kurut", "grup": "diger", "sira": 151},
    "kurutmayi_durdur": {"etiket": "Kurutmayı durdur", "grup": "diger",
                         "sira": 152},
    "toz_bosalt": {"etiket": "Tozu boşalt", "grup": "diger", "sira": 153},
    "bul": {"etiket": "Yerini söylet", "grup": "diger", "sira": 154},
    "ses": {"etiket": "Robot sesi", "tip": "aralik", "grup": "diger",
            "sira": 160, "en_az": 0, "en_cok": 100},
    "rahatsiz_etme": {"etiket": "Rahatsız etmeyin", "tip": "secenek",
                      "grup": "diger", "sira": 170,
                      "oneriler": [("Aç", "aç"), ("Kapat", "kapat")]},
    # panel yapragi (bkz. panel.html supurgeYapragi): her halden "isi bitir"
    # yalniz yaprakta: rutin adimi olmaz (panel_bilgi "rutin"), sesli
    # komut tablosunda da yok (komut_ev)
    "iptal": {"etiket": "İşi bitir", "grup": "ana", "sira": 45,
              "rutin": False},
    "cocuk_kilidi": {"etiket": "Çocuk kilidi", "tip": "secenek",
                     "grup": "diger", "sira": 180, "rutin": False,
                     "oneriler": [("Aç", "aç"), ("Kapat", "kapat")]},
    "halida_emis_artir": {"etiket": "Halıda emişi artır", "tip": "secenek",
                          "grup": "diger", "sira": 181, "rutin": False,
                          "oneriler": [("Aç", "aç"), ("Kapat", "kapat")]},
    "ozet": {"etiket": "Özet", "tip": "durum"},
    "ayrinti": {"etiket": "Ayrıntı", "tip": "durum"},
})


def durum_metni(numara):
    """Durum numarasi -> (Turkce metin, calisiyor mu)."""
    if numara in DURUMLAR:
        return DURUMLAR[numara]
    return "bilinmeyen durum (%s)" % numara, False


# Robot paspasi kuruturken hep 68 ("paspas cikarilmali") bildirir: bilgi,
# ariza degil. Kurutma surerken (durum 8 ya da istasyon 2) hata sayilmaz;
# baska halde ayni kod yine hatadir (bilerek).
_KURUTMA_BILGISI = 68


def gosterilecek_hata(d):
    """_oku ciktisi -> kullaniciya hata diye gosterilecek kod (yoksa 0)."""
    kod = d.get("hata")
    if (kod == _KURUTMA_BILGISI
            and (d.get("durum") == 8 or d.get("istasyon") == 2)):
        return 0
    return kod


def hata_metni(kod):
    """Hata kodu -> metin; hata yoksa (0 / okunamadi) None."""
    if not kod:
        return None
    if kod in HATALAR:
        return "%s (kod %s)" % (HATALAR[kod], kod)
    return "hata kodu %s" % kod


BULUT = "dreamehome"
_BAGLANTILAR = (None, "", "yerel", BULUT)


# --- gelismis ozellikler: YALNIZ gercek cihaz dokumu olan modelde ---
# (dreame_ozellik.DOKUMDE_VAR; bugun yalniz L20 Ultra r2394a). Diger
# modellerde dort temel eylem + temel durum kalir, gelismis eylemler hic
# sunulmaz (eylem_listesi'nde yok, eylem() KeyError).
GELISMIS_MODELLER = tuple(dreame_ozellik.DOKUMDE_VAR)
_D = dreame_ozellik.DEGERLER

# durum()'un her cagrida okudugu kucuk ozellikler (tek istek, <= 15):
_HIZLI = ("durum", "hata", "pil", "sarj", "gorev_turu", "gorev",
          "temizlik_duraklatildi", "emis", "kip_paketi", "istasyon", "nem",
          "ses", "sure_dk", "alan_m2", "ilerleme")
# Yavas degisenler: hazneler + sarf omurleri (tek istek) ve iki buyuk JSON
# (ayri istek). YAVAS_OMUR_SN boyunca bellekten; bir ayar yazilinca /
# eylem cagrilinca atilir. Okunamazlarsa durum() yine doner (alan None).
_YAVAS = ("temiz_su", "kirli_su", "toz_torbasi", "deterjan",
          "toz_bosaltma_durumu", "ana_firca", "ana_firca_saat", "yan_firca",
          "yan_firca_saat", "filtre", "filtre_saat", "sensor",
          "paspas_omru", "gumus_iyon", "deterjan_omru")
_BUYUK = ("otomatik_ayarlar", "rahatsiz_etme_listesi")
# ayrinti()'nin ek okudugu:
_AYRINTI_EK = ("toplam_sure_dk", "toplam_sayi", "toplam_alan_m2",
               "otomatik_toz", "toz_bosaltma", "cocuk_kilidi", "odaya_ozel",
               "kaldigi_yerden", "halida_emis_artir", "once_halilar",
               "kurutma_suresi", "yikama_duzeyi", "paspas")
# Surucunun okudugu / yazdigi her ozellik ve 4.50 anahtari; testi bunlarin
# hepsinin DOKUMDE_VAR'da oldugunu dogrular.
KULLANILAN_OZELLIKLER = frozenset(_HIZLI + _YAVAS + _BUYUK + _AYRINTI_EK
                                  + ("harita_listesi",))
KULLANILAN_AYARLAR = ("SmartHost", "CleanRoute", "SuctionMax")
YAVAS_OMUR_SN = 300
YAVAS_HATA_SN = 60      # yavas okuma basarisizsa bu kadar sonra yeniden

# Sarf malzemesi: (ozellik, ad, kalan saat ozelligi | None). Kalan omur
# yuzdesi esigin altina inince durum()["uyari"]'ya girer.
_SARFLAR = (("ana_firca", "ana fırça", "ana_firca_saat"),
            ("yan_firca", "yan fırça", "yan_firca_saat"),
            ("filtre", "filtre", "filtre_saat"),
            ("sensor", "sensörler", None),
            ("paspas_omru", "paspas bezi", None),
            ("gumus_iyon", "gümüş iyon", None),
            ("deterjan_omru", "deterjan", None))
SARF_ESIGI = 20         # % — "yakında değişmeli"; kayitta "sarf_esigi"
SARF_BITTI = 5          # % — "değiştir"
_HAZNE_UYARILARI = {
    "temiz_su": {1: "temiz su haznesi takılı değil", 2: "temiz su az"},
    "kirli_su": {1: "kirli su haznesi dolu ya da takılı değil"},
    "toz_torbasi": {1: "toz torbası takılı değil",
                    2: "toz torbasını kontrol et"},
    "deterjan": {2: "deterjan az"},
}

# 4.7 (gorev): duraklatilmis gorevler (T DreameVacuumTaskStatus *_PAUSED)
_DURAKLAMIS_GOREVLER = (6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 21,
                        23, 24, 31, 32, 33)
_DONUS_DURAKLADI = (11, 16, 17, 18)     # istasyona donerken duraklatildi
# 2.1 (durum): istasyonun mesgul oldugu haller
_BOSALTIYOR = (22, 28, 34)              # toz bosaltma
_ISTASYON_MESGUL = (16, 30, 32, 33)     # onarim, istasyon temizligi, su
_RIHTIMDA = (1, 3)                      # 3.2 (sarj): sarj oluyor / doldu
_DONUYOR = (5, 10, 17, 18, 28, 31)      # 2.1: istasyona / yikamaya donuyor
_YARIM_GOREVLER = (31, 32, 33)          # 4.7: yikama icin duraklatildi
IPTAL_BEKLEME_SN = 3.0  # iptal: komutlardan sonra yeniden okumadan once
TEKRAR_ARALIGI = (1, 3)  # oda temizliginde tekrar (T selects[1])
_TEKRAR = re.compile(r";\s*([0-9]+)\s*kez\s*$")
# Panel yapragi icin hazne durumlari: (ad, kisa metin tablosu, uyari kodlari)
_HAZNELER = (("temiz_su", "Temiz su",
              {0: "Tamam", 1: "Takılı değil", 2: "Az", 3: "Bakılıyor"},
              (1, 2)),
             ("kirli_su", "Kirli su", {0: "Tamam", 1: "Dolu ya da yok"},
              (1,)),
             ("toz_torbasi", "Toz torbası",
              {0: "Tamam", 1: "Takılı değil", 2: "Kontrol et"}, (1, 2)),
             ("deterjan", "Deterjan",
              {0: "Tamam", 1: "Kapalı", 2: "Az"}, (2,)))

# eylem degeri -> numara (adlar _duz() ile karsilastirilir)
_EMIS_ADLARI = {"sessiz": 0, "sakin": 0, "standart": 1, "normal": 1,
                "guclu": 2, "yuksek": 2, "turbo": 3, "maksimum": 3,
                "en yuksek": 3}
_KIP_ADLARI = {"supur ve sil": 0, "supur sil": 0, "ikisi": 0,
               "yalniz sil": 1, "sil": 1, "paspas": 1, "sadece sil": 1,
               "yalniz supur": 2, "supur": 2, "sadece supur": 2,
               "once supur sonra sil": 3, "once supur": 3}
_CLEANGENIUS_ADLARI = {"kapali": 0, "kapat": 0, "gunluk temizlik": 1,
                       "gunluk": 1, "derin temizlik": 2, "derin": 2}
_NEM_ADLARI = {"az": 5, "orta": 16, "cok": 27}     # T: low / mid / high
NEM_ARALIGI = (1, 32)
_SAAT = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")
_ODA_NO_ARALIGI = (1, 63)       # T get_segments: oda numarasi < 64
_UNSUZ_YUMUSAMASI = {"k": "g", "p": "b", "c": "c", "t": "d"}  # _duz sonrasi
_EK_SINIRI = 5                  # "mutfak" ~ "mutfağını": en cok bu kadar ek


def _duz(deger):
    """Karsilastirma bicimi: kucuk harf, Turkce harfler duz, tek bosluk."""
    return " ".join(str(deger).translate(miio._TR_INDIR).lower()
                    .translate(miio._TR_DUZ).split())


def _sayi_mi(deger):
    return isinstance(deger, int) and not isinstance(deger, bool)


def _secim(ne, deger, tablo, adlar):
    """Eylem degeri (numara ya da ad) -> tablodaki numara. Taninmayan
    deger: ValueError + secenek listesi."""
    if deger is not None and not isinstance(deger, bool):
        if isinstance(deger, float) and deger == int(deger):
            deger = int(deger)
        if _sayi_mi(deger) and deger in tablo:
            return deger
        ad = _duz(deger)
        if ad.isdigit() and int(ad) in tablo:
            return int(ad)
        if ad in adlar:
            return adlar[ad]
        for no, metin in tablo.items():
            if _duz(metin) == ad:
                return no
    secenekler = ", ".join(tablo[no] for no in sorted(tablo))
    if deger is None:
        raise ValueError("%s için değer gerekli; seçenekler: %s"
                         % (ne, secenekler))
    raise ValueError("%s %r olamaz; seçenekler: %s"
                     % (ne, deger, secenekler))


def _metin(tablo, deger):
    """Deger listesindeki karsilik; deger sayi degilse / listede yoksa
    None."""
    return tablo.get(deger) if _sayi_mi(deger) else None


def _ayarlari_coz(deger):
    """4.50 (otomatik ayarlar): JSON [{"k", "v"}] -> {k: v}; anlasilmazsa
    None."""
    if isinstance(deger, str):
        try:
            deger = json.loads(deger)
        except ValueError:
            return None
    if not isinstance(deger, list):
        return None
    return {k["k"]: k.get("v") for k in deger
            if isinstance(k, dict) and isinstance(k.get("k"), str)}


def _odalari_oku(kayit_):
    """Kayittaki "odalar": {ad: oda numarasi} -> [(ad, numara)]. Liste
    `python -m ev.arac.dreame_odalar` ciktisindan kayda yapistirilir."""
    if kayit_ is None:
        return []
    if not isinstance(kayit_, dict):
        raise ValueError("dreame: \"odalar\" {oda adı: numara} olmalı")
    odalar = []
    for ad, no in kayit_.items():
        if (not isinstance(ad, str) or not _duz(ad) or not _sayi_mi(no)
                or not _ODA_NO_ARALIGI[0] <= no <= _ODA_NO_ARALIGI[1]):
            raise ValueError(
                "dreame: \"odalar\" kaydı bozuk (%r); biçim "
                "{\"Mutfak\": 3} — numara %d-%d"
                % (ad, _ODA_NO_ARALIGI[0], _ODA_NO_ARALIGI[1]))
        odalar.append((ad, no))
    if len({_duz(ad) for ad, _ in odalar}) != len(odalar):
        raise ValueError("dreame: \"odalar\"da aynı ad iki kez var")
    return odalar


def _kelime_tutar(aranan, oda_kelimesi):
    """ "mutfagini" ~ "mutfak": aranan kelime oda kelimesiyle (ya da unsuz
    yumusamali govdesiyle) baslar ve en cok _EK_SINIRI harf ek tasir."""
    govdeler = [oda_kelimesi]
    if len(oda_kelimesi) >= 3 and oda_kelimesi[-1] in _UNSUZ_YUMUSAMASI:
        govdeler.append(oda_kelimesi[:-1]
                        + _UNSUZ_YUMUSAMASI[oda_kelimesi[-1]])
    return any(aranan.startswith(g) and len(aranan) - len(g) <= _EK_SINIRI
               for g in govdeler)


def _oda_bul(odalar, parca):
    """Tek oda sozu ("Mutfak", "mutfağı", "3") -> (ad, numara) | None."""
    aranan = _duz(parca)
    for ad, no in odalar:
        if _duz(ad) == aranan or aranan == str(no):
            return ad, no
    kelimeler = aranan.split()
    tutanlar = [
        (ad, no) for ad, no in odalar
        if len(_duz(ad).split()) == len(kelimeler)
        and all(_kelime_tutar(a, o)
                for a, o in zip(kelimeler, _duz(ad).split()))]
    return tutanlar[0] if len(tutanlar) == 1 else None


class SupurgeUygunDegil(ValueError):
    """Istek anlasildi ama supurge su an bunu yapacak halde degil (orn.
    duraklatilmamis supurgeye `devam`). Tasima hatasi DEGIL: cihaz
    saglikli, mesaj kullaniciya oldugu gibi soylenebilecek bir Turkce
    cumle (`soylenir`; sesli cevapta "cevap vermedi" yerine bu denebilir)."""
    soylenir = True


# anahtar -> (siid, piid) / (siid, aiid): tek tablo dreame_ozellik'te.
_KIMLIK = {o["anahtar"]: (o["siid"], o["piid"])
           for o in dreame_ozellik.OZELLIKLER}
_EYLEM_KIMLIK = {e["anahtar"]: (e["siid"], e["aiid"])
                 for e in dreame_ozellik.EYLEMLER}


class _SupurgeEylemleri:
    """Iki tasimanin ortak yuzu: eylemler, durum, panel karti. Alt sinif
    `_satir()`, `_ozellikleri_oku(istek)`, `_eylem_cagir(siid, aiid,
    girdi)` ve `_ozellik_yaz(siid, piid, deger)` verir; `_Hata`
    anlasilmayan yanitta firlatilan sinif."""

    _Hata = RuntimeError
    # Sozlesmedeki ac/kapat burada yok: eylem("ac") KeyError verir,
    # eylem_listesi() bunlari saymaz (bkz. cast.py).
    ac = None
    kapat = None

    def _eylem(self, ad):
        siid, aiid = self._satir()["eylemler"][ad]
        self._eylem_cagir(siid, aiid)

    def _oku(self, adlar):
        """Ozellik adlari (dreame_ozellik anahtarlari) -> {ad: deger};
        cihazin okuyamadigi (kod != 0) ya da yanitta olmayan alan None."""
        sonuc = self._ozellikleri_oku(
            [(ad,) + _KIMLIK[ad] for ad in adlar])
        if not isinstance(sonuc, list) or len(sonuc) != len(adlar):
            raise self._Hata("süpürgeden anlaşılmayan yanıt "
                             "(get_properties)")
        d = {}
        for ad, kayit_ in zip(adlar, sonuc):
            tamam = isinstance(kayit_, dict) and kayit_.get("code") == 0
            d[ad] = kayit_.get("value") if tamam else None
        return d

    # --- eylemler (alt cizgisiz her metot panelde/HTTP'de eylemdir) ---

    def supur(self):
        """temizlige baslar; duraklatilmissa kaldigi yerden devam eder"""
        self._eylem("supur")

    def duraklat(self):
        """oldugu yerde bekletir; `supur` kaldigi yerden devam ettirir"""
        self._eylem("duraklat")

    def durdur(self):
        """temizligi bitirir; supurge oldugu yerde kalir"""
        self._eylem("durdur")

    def sarja_gonder(self):
        """sarj istasyonuna geri yollar"""
        self._eylem("sarja_gonder")

    def _temel_durum(self):
        satir = self._satir()
        adlar = list(satir["ozellikler"])
        sonuc = self._ozellikleri_oku(
            [(ad,) + tuple(satir["ozellikler"][ad]) for ad in adlar])
        if not isinstance(sonuc, list) or len(sonuc) != len(adlar):
            raise self._Hata("süpürgeden anlaşılmayan yanıt "
                             "(get_properties)")
        d = {}
        for ad, kayit_ in zip(adlar, sonuc):
            tamam = isinstance(kayit_, dict) and kayit_.get("code") == 0
            d[ad] = kayit_.get("value") if tamam else None
        if not isinstance(d["durum"], int) or isinstance(d["durum"], bool):
            raise self._Hata("süpürge durumunu bildirmedi")
        metin, calisiyor = durum_metni(d["durum"])
        return {"acik": calisiyor, "durum": metin, "pil": d["pil"],
                "hata": hata_metni(d["hata"])}

    def durum(self):
        if not self._gelismis:
            return self._temel_durum()
        d = self._oku(_HIZLI)
        if not _sayi_mi(d["durum"]):
            raise self._Hata("süpürge durumunu bildirmedi")
        return self._durum_kur(d, self._yavas_oku())

    def saglik(self):
        # Ulasma + yetki + okuma birlikte sinanir; hata yukari cikar.
        self.durum()

    def ozet(self):
        """durumu tek Turkce cumleyle soyler (sesli cevap icin)"""
        d = self.durum()
        parcalar = [d["durum"]]
        if d.get("hata"):
            parcalar[0] += ": " + d["hata"]
        if d.get("alan_m2") is not None and d.get("sure_dk") is not None:
            parcalar.append("%s metrekare, %s dakika"
                            % (d["alan_m2"], d["sure_dk"]))
        if d.get("istasyon"):
            parcalar.append("istasyon " + d["istasyon"])
        if d.get("pil") is not None:
            parcalar.append("pil yüzde %s" % d["pil"])
        if d.get("uyari"):
            parcalar.append(d["uyari"].replace("%", "yüzde "))
        return ", ".join(parcalar)

    # ------------------------------------------------------------------
    # Gelismis ozellikler (yalniz GELISMIS_MODELLER; bkz. _yetenek_kur)
    # ------------------------------------------------------------------

    def _yetenek_kur(self, model):
        """Kurulusta bir kez: bu modelde gelismis eylemler sunulacak mi.
        Sunulmayan eylem ornekte None yapilir -> eylem_listesi saymaz,
        eylem() KeyError verir (sinifta `ac = None` ile ayni yol)."""
        self._gelismis = model in GELISMIS_MODELLER
        self._ayar_kilidi = threading.Lock()    # oku-degistir-yaz sirayla
        self._yavas = None                      # (an, omur, {ad: deger})
        self._cleangenius_acik = None           # son gorulen (None = ?)
        self._odalar = _odalari_oku(self.cihaz.get("odalar"))
        esik = self.cihaz.get("sarf_esigi", SARF_ESIGI)
        if not _sayi_mi(esik) or not 0 <= esik <= 100:
            raise ValueError("dreame: \"sarf_esigi\" 0-100 arası bir sayı "
                             "olmalı")
        self._sarf_esigi = esik
        if not self._gelismis:
            for ad in _GELISMIS_EYLEMLER:
                setattr(self, ad, None)
        elif not self._odalar:
            self.oda_temizle = None     # oda listesi kayitta yoksa sunulmaz

    @property
    def EYLEM_BILGI(self):
        """Panel karti (bkz. ev/panel_bilgi.py). Ag'a cikmaz, hata vermez;
        oda dugmeleri kayittaki "odalar"dan."""
        bilgi = dict(_EYLEM_BILGI)
        odalar = getattr(self, "_odalar", None)
        if odalar:
            bilgi["oda_temizle"] = dict(
                bilgi["oda_temizle"],
                oneriler=[(ad, ad) for ad, _ in odalar])
        return bilgi

    def _yaz(self, ad, deger):
        """Tek ozellik yazar; yavas onbellek atilir."""
        siid, piid = _KIMLIK[ad]
        self._yavas = None
        self._ozellik_yaz(siid, piid, deger)

    def _cagir(self, eylem, girdi=()):
        siid, aiid = _EYLEM_KIMLIK[eylem]
        self._yavas = None
        self._eylem_cagir(siid, aiid, girdi)

    def _istasyon_isi(self, kod):
        # T start_self_wash_base: eylem 4.4, girdi piid 10 = "is,ac/kapa"
        self._cagir("istasyon_isi", [{"piid": 10, "value": kod}])

    def _yavas_oku(self):
        """Hazneler, sarf omurleri, 4.50 ve rahatsiz-etme listesi; onbellekli.
        Okunamayan parti durum()'u DUSURMEZ: alanlari None kalir (varsa
        eski degerleri), YAVAS_HATA_SN sonra yeniden denenir."""
        simdi = time.monotonic()
        eski = self._yavas
        if eski and simdi - eski[0] < eski[1]:
            return eski[2]
        veri = dict(eski[2]) if eski else {}
        omur = YAVAS_OMUR_SN
        for adlar in (_YAVAS, _BUYUK):
            try:
                veri.update(self._oku(adlar))
            except self._Hata:
                omur = YAVAS_HATA_SN
        self._yavas = (simdi, omur, veri)
        ayarlar = _ayarlari_coz(veri.get("otomatik_ayarlar"))
        if ayarlar and "SmartHost" in ayarlar:
            self._cleangenius_acik = bool(ayarlar["SmartHost"])
        return veri

    def _uyarilar(self, yavas):
        uyarilar = []
        for ad, metinler in _HAZNE_UYARILARI.items():
            if _metin(metinler, yavas.get(ad)):
                uyarilar.append(metinler[yavas[ad]])
        for ad, etiket, _ in _SARFLAR:
            kalan = yavas.get(ad)
            if not _sayi_mi(kalan) or kalan > self._sarf_esigi:
                continue
            uyarilar.append("%s %%%d — %s" % (
                etiket, kalan,
                "değiştir" if kalan <= SARF_BITTI else "yakında değişmeli"))
        return uyarilar

    @classmethod
    def _hal_adi(cls, d):
        """_oku ciktisi -> panel yapraginin hali: hata, mesgul, yarim,
        duraklatildi, donuyor, calisiyor, istasyon, rihtim, bosta."""
        no = d.get("durum") or 13
        rihtimda = d.get("sarj") in _RIHTIMDA
        if no == 4 or (gosterilecek_hata(d) and not rihtimda):
            return "hata"
        if no in _ISTASYON_MESGUL + _BOSALTIYOR:
            return "mesgul"
        if (no == 21 or d.get("istasyon") == 4
                or d.get("gorev") in _YARIM_GOREVLER):
            return "yarim"
        if cls._duraklamis(d):
            return "duraklatildi"
        if no in _DONUYOR or d.get("sarj") == 5:
            return "donuyor"
        if durum_metni(no)[1]:
            return "calisiyor"
        if no in (8, 9) or d.get("istasyon") not in (None, 0):
            return "istasyon"
        return "rihtim" if rihtimda else "bosta"

    def _hal_beri(self, hal):
        onceki = getattr(self, "_son_hal", None)
        if not onceki or onceki[0] != hal:
            self._son_hal = onceki = (hal, int(time.time()))
        return onceki[1]

    def _durum_kur(self, d, yavas):
        hal = self._hal_adi(d)
        # T: ham 0 = "sarji doldu" (13) sayilir
        no = d["durum"] or 13
        metin, calisiyor = durum_metni(no)
        gorev_var = d["gorev"] not in (None, 0)
        kip = d["kip_paketi"]
        ayarlar = _ayarlari_coz(yavas.get("otomatik_ayarlar")) or {}
        istasyon = d["istasyon"]
        # durum metni zaten istasyonu anlatiyorsa (yikiyor / kurutuyor)
        # ikinci kez yazilmaz
        if istasyon in (None, 0) or no in (8, 9, 21):
            istasyon = None
        else:
            istasyon = (_metin(_D["istasyon"], istasyon)
                        or "durum %s" % (istasyon,))
        return {
            "acik": calisiyor, "durum": metin, "pil": d["pil"],
            "hata": hata_metni(gosterilecek_hata(d)),
            "kip": _D["kip"].get(kip & 3) if _sayi_mi(kip) else None,
            "emis": _metin(_D["emis"], d["emis"]),
            "nem": d["nem"] if _sayi_mi(d["nem"]) else None,
            "ses": d["ses"] if _sayi_mi(d["ses"]) else None,
            "cleangenius": _metin(
                dreame_ozellik.OTOMATIK_AYARLAR["SmartHost"][2],
                ayarlar.get("SmartHost")),
            "istasyon": istasyon,
            # son gorevin alani / suresi robot bostayken de okunur; yalniz
            # gorev surerken gosterilir (tamami ayrinti()'da)
            "alan_m2": d["alan_m2"] if gorev_var else None,
            "sure_dk": d["sure_dk"] if gorev_var else None,
            "ilerleme": d["ilerleme"] if gorev_var else None,
            "uyari": "; ".join(self._uyarilar(yavas)) or None,
            # panel yapragi: tek kelimelik hal + ilk goruldugu an (robot
            # bunu vermez; sunucu ilk gordugu ani tutar, yeniden baslayinca
            # sifirlanir)
            "hal": hal,
            "hal_beri": self._hal_beri(hal),
            "rihtimda": (d["sarj"] in _RIHTIMDA
                         if _sayi_mi(d["sarj"]) else None),
        }

    def ayrinti(self):
        """butun ayrinti: gorev, hazneler, sarf omurleri, ayarlar, toplam

        Panelde dugmesi yok; HTTP / sesli asistan icin."""
        d = self._oku(_HIZLI)
        if not _sayi_mi(d["durum"]):
            raise self._Hata("süpürge durumunu bildirmedi")
        self._yavas = None
        yavas = self._yavas_oku()
        try:
            ek = self._oku(_AYRINTI_EK)
        except self._Hata:
            ek = {}
        ayarlar = _ayarlari_coz(yavas.get("otomatik_ayarlar")) or {}
        re_kayit = _re_listesi(yavas.get("rahatsiz_etme_listesi"))
        re_kayit = re_kayit[0] if re_kayit else {}
        oto = dreame_ozellik.OTOMATIK_AYARLAR

        def metin(liste, deger):
            return _metin(_D[liste], deger)

        return {
            "durum": self._durum_kur(d, yavas),
            "gorev": {"tur": metin("gorev", d["gorev"]),
                      "calisma": metin("gorev_turu", d["gorev_turu"]),
                      "alan_m2": d["alan_m2"], "sure_dk": d["sure_dk"],
                      "ilerleme": d["ilerleme"],
                      "sarj": metin("sarj", d["sarj"])},
            "istasyon": {
                "durum": metin("istasyon", d["istasyon"]),
                "temiz_su": metin("temiz_su", yavas.get("temiz_su")),
                "kirli_su": metin("kirli_su", yavas.get("kirli_su")),
                "toz_torbasi": metin("toz_torbasi",
                                     yavas.get("toz_torbasi")),
                "deterjan": metin("deterjan", yavas.get("deterjan")),
                "toz_bosaltma": metin("toz_bosaltma_durumu",
                                      yavas.get("toz_bosaltma_durumu")),
                "paspas": metin("paspas", ek.get("paspas"))},
            "sarf": {ad: {"yuzde": yavas.get(ad),
                          "saat": yavas.get(saat) if saat else None,
                          "ad": etiket}
                     for ad, etiket, saat in _SARFLAR},
            "ayarlar": {
                "kip": metin("kip", d["kip_paketi"] & 3
                             if _sayi_mi(d["kip_paketi"]) else None),
                "emis": metin("emis", d["emis"]),
                "nem": d["nem"], "ses": d["ses"],
                "cleangenius": _metin(oto["SmartHost"][2],
                                      ayarlar.get("SmartHost")),
                "rota": _metin(oto["CleanRoute"][2],
                               ayarlar.get("CleanRoute")),
                "rahatsiz_etme": {"acik": re_kayit.get("en"),
                                  "baslangic": re_kayit.get("st"),
                                  "bitis": re_kayit.get("et")},
                "otomatik_toz": metin("toz_kipi", ek.get("otomatik_toz")),
                "yikama_duzeyi": metin("yikama_duzeyi",
                                       ek.get("yikama_duzeyi")),
                "kurutma_suresi_saat": ek.get("kurutma_suresi"),
                "cocuk_kilidi": metin("ac_kapa", ek.get("cocuk_kilidi")),
                "odaya_ozel": metin("ac_kapa", ek.get("odaya_ozel")),
                "kaldigi_yerden": metin("ac_kapa", ek.get("kaldigi_yerden")),
                "halida_emis_artir": metin("ac_kapa",
                                           ek.get("halida_emis_artir")),
                "once_halilar": metin("ac_kapa", ek.get("once_halilar"))},
            "toplam": {"sure_dk": ek.get("toplam_sure_dk"),
                       "sayi": ek.get("toplam_sayi"),
                       "alan_m2": ek.get("toplam_alan_m2")},
            "odalar": [ad for ad, _ in self._odalar],
            # panel yapragi: kisa metin + uyari isareti, sira sabit
            "hazneler": [
                {"ad": etiket, "durum": metinler.get(yavas.get(ad))
                 if _sayi_mi(yavas.get(ad)) else None,
                 "uyari": yavas.get(ad) in uyarilar}
                for ad, etiket, metinler, uyarilar in _HAZNELER
                if yavas.get(ad) != 20],
            "sarf_esigi": self._sarf_esigi,
            "acik_kapali": {
                ad: (ek.get(ad) == 1 if ek.get(ad) in (0, 1) else None)
                for ad in ("cocuk_kilidi", "halida_emis_artir")},
            "toz_bosaltilabilir": ek.get("toz_bosaltma") == 1,
        }

    # --- hal sorgulari (hepsi _oku ciktisi uzerinde) ---

    @staticmethod
    def _hal(d):
        """Kisa hal metni: hata mesajlarinda "su an: ..." icin."""
        if not _sayi_mi(d.get("durum")):
            return "durumu okunamadı"
        return durum_metni(d["durum"] or 13)[0]

    @staticmethod
    def _duraklamis(d):
        return (d.get("durum") in (3, 21)
                or bool(d.get("temizlik_duraklatildi"))
                or d.get("gorev") in _DURAKLAMIS_GOREVLER
                or d.get("istasyon") == 4)

    @staticmethod
    def _gorevde(d):
        """Suren (ya da duraklatilmis) bir gorev var mi. Okunamayan hal
        "var" sayilir: belirsizken ayar / yeni gorev yollanmaz."""
        if not _sayi_mi(d.get("durum")) or not _sayi_mi(d.get("gorev")):
            return True
        return (d["gorev"] != 0 or bool(d.get("temizlik_duraklatildi"))
                or durum_metni(d["durum"] or 13)[1])

    def _cleangenius_notu(self, ne):
        """CleanGenius acikken tam temizlik kendi ayarini kullanir: yazilan
        emis / kip / nem yalniz oda temizliginde ve CleanGenius kapaliyken
        gecerli. Son gorulen hal bellekteyse not doner; bunun icin ag'a
        cikilmaz."""
        if self._cleangenius_acik:
            return ("; not: CleanGenius açık — tam temizlikte robot %s "
                    "kendi seçer" % ne)
        return ""

    # --- eylemler: devam, ayarlar ---

    def devam(self):
        """duraklatilmis isi kaldigi yerden surdurur

        Dokumu olan modelde yeni temizlik BASLATMAZ, duraklatilmamissa hata
        verir: 2.1 eylemi duraklatilmamis robotta tam temizlik baslatir, bu
        yuzden once hal okunur. Dokumu olmayan
        modelde hal ozellikleri dogrulanmamis: orada `supur` ile aynidir
        (2.1; duraklatilmissa surdurur, degilse temizlik BASLATIR) — "devam
        ettir" sozu her supurgede bir sey yapsin diye sunulur."""
        if not self._gelismis:
            return self.supur()
        d = self._oku(("durum", "gorev", "temizlik_duraklatildi",
                       "istasyon"))
        if d["istasyon"] == 4 or d["durum"] == 21:
            self._istasyon_isi("1,1")           # paspas yikamayi surdur
        elif d["gorev"] in _DONUS_DURAKLADI:
            self._cagir("sarja_don")            # donusu surdur (T start())
        elif self._duraklamis(d):
            self._cagir("baslat")
        else:
            raise SupurgeUygunDegil(
                "süpürge duraklatılmış değil (şu an: %s); yeni temizlik "
                "için başlat" % self._hal(d))

    def emis(self, deger=None):
        """emis gucu: sessiz / standart / guclu / turbo (ya da 0-3)"""
        no = _secim("emiş", deger, _D["emis"], _EMIS_ADLARI)
        with self._ayar_kilidi:
            self._yaz("emis", no)
        return "emiş: %s%s" % (_D["emis"][no],
                               self._cleangenius_notu("emişi"))

    def nem(self, deger=None):
        """paspas nemi: 1-32 (ya da az / orta / cok)"""
        if isinstance(deger, float) and deger == int(deger):
            deger = int(deger)
        ad = _duz(deger) if deger is not None else ""
        if ad in _NEM_ADLARI:
            no = _NEM_ADLARI[ad]
        elif ad.isdigit():
            no = int(ad)
        else:
            no = None
        if (isinstance(deger, bool) or no is None
                or not NEM_ARALIGI[0] <= no <= NEM_ARALIGI[1]):
            raise ValueError(
                "nem %s; %d-%d arası bir sayı ya da az / orta / çok"
                % ("için değer gerekli" if deger is None
                   else "%r olamaz" % (deger,),
                   NEM_ARALIGI[0], NEM_ARALIGI[1]))
        with self._ayar_kilidi:
            if no > 26:
                # T set_wetness_level: nem 27+ iken paspas yikama araligi
                # (4.23'un 2. bayti) 20'yi gecemez; T once onu dusurur. Biz
                # ikinci bir ayari sessizce degistirmeyiz.
                kip = self._oku(("kip_paketi",))["kip_paketi"]
                if not _sayi_mi(kip):
                    raise self._Hata("süpürge kip ayarını bildirmedi; nem "
                                     "yazılmadı")
                if (kip >> 8) & 0xFF > 20:
                    raise SupurgeUygunDegil(
                        "nem 27 ve üstü için paspas yıkama aralığı 20 ya da "
                        "altı olmalı (şu an %d) — uygulamadan düşür ya da "
                        "nemi en çok 26 seç" % ((kip >> 8) & 0xFF))
            self._yaz("nem", no)
        return "nem: %d%s" % (no, self._cleangenius_notu("nemi"))

    def kip(self, deger=None):
        """kip: supur ve sil / yalniz supur / yalniz sil / once supur"""
        no = _secim("kip", deger, _D["kip"], _KIP_ADLARI)
        with self._ayar_kilidi:
            d = self._oku(("durum", "gorev", "temizlik_duraklatildi",
                           "kip_paketi"))
            if self._gorevde(d):
                raise SupurgeUygunDegil(
                    "kip görev sürerken değiştirilmez (şu an: %s)"
                    % self._hal(d))
            if not _sayi_mi(d["kip_paketi"]):
                raise self._Hata("süpürge kip ayarını bildirmedi; "
                                 "yazılmadı")
            # 4.23 paket: alt 2 bit kip, ust baytlar baska ayarlar (paspas
            # yikama araligi, eski nem) — onlara dokunulmaz.
            self._yaz("kip_paketi", (d["kip_paketi"] & ~3) | no)
        return "kip: %s%s" % (_D["kip"][no], self._cleangenius_notu("kipi"))

    def cleangenius(self, deger=None):
        """CleanGenius (robot kendi secer): kapali / gunluk / derin"""
        tablo = dreame_ozellik.OTOMATIK_AYARLAR["SmartHost"][2]
        no = _secim("CleanGenius", deger, tablo, _CLEANGENIUS_ADLARI)
        with self._ayar_kilidi:
            ayarlar = _ayarlari_coz(
                self._oku(("otomatik_ayarlar",))["otomatik_ayarlar"])
            if not ayarlar or "SmartHost" not in ayarlar:
                raise self._Hata("süpürge CleanGenius ayarını bildirmedi; "
                                 "yazılmadı")
            # T set_auto_switch_property: 4.50'ye TEK {"k", "v"} yazilir
            self._yaz("otomatik_ayarlar", json.dumps(
                {"k": "SmartHost", "v": no}, separators=(",", ":")))
            self._cleangenius_acik = bool(no)
        return "CleanGenius: %s" % tablo[no]

    def ses(self, deger=None):
        """robotun konusma sesi: 0-100 (0 = sessiz)"""
        if isinstance(deger, float) and deger == int(deger):
            deger = int(deger)
        if isinstance(deger, str) and deger.strip().isdigit():
            deger = int(deger)
        if not _sayi_mi(deger) or not 0 <= deger <= 100:
            raise ValueError("ses %s; 0-100 arası bir sayı olmalı"
                             % ("için değer gerekli" if deger is None
                                else "%r olamaz" % (deger,)))
        # T ayarin ardindan deneme sesi (7.2) calar; biz calmayiz.
        self._yaz("ses", deger)
        return "ses: %d" % deger

    def rahatsiz_etme(self, deger=None):
        """rahatsiz etmeyin: ac / kapat ya da "22:00-08:00" (acar)"""
        ad = _duz(deger) if deger is not None else ""
        aralik = re.fullmatch(r"(%s)\s*-\s*(%s)" % (_SAAT.pattern,
                                                    _SAAT.pattern), ad)
        if ad in ("ac", "acik", "1"):
            ac = True
        elif ad in ("kapat", "kapali", "0"):
            ac = False
        elif aralik and aralik.group(1) != aralik.group(2):
            ac = True
        else:
            raise ValueError(
                "rahatsız etmeyin %s; seçenekler: aç, kapat ya da "
                "\"22:00-08:00\" gibi bir saat aralığı"
                % ("için değer gerekli" if deger is None
                   else "%r olamaz" % (deger,)))
        with self._ayar_kilidi:
            liste = _re_listesi(self._oku(
                ("rahatsiz_etme_listesi",))["rahatsiz_etme_listesi"])
            if liste is None:
                raise self._Hata("süpürge rahatsız etmeyin kaydını "
                                 "bildirmedi; yazılmadı")
            if len(liste) > 1:
                raise SupurgeUygunDegil(
                    "süpürgede %d ayrı rahatsız etmeyin kaydı var; hangisi "
                    "değişecek belli değil — uygulamadan ayarla"
                    % len(liste))
            if not liste:
                # T set_dnd_tasks varsayilani
                liste = [{"id": 1, "en": ac, "st": "22:00", "et": "08:00",
                          "wk": 127, "ss": 0}]
            # Kaydin kimligi ve bilinmeyen alanlari korunur.
            kayit_ = dict(liste[0], en=ac)
            if aralik:
                kayit_["st"], kayit_["et"] = aralik.group(1), aralik.group(2)
            self._yaz("rahatsiz_etme_listesi",
                      json.dumps([kayit_], separators=(",", ":")))
        return "rahatsız etmeyin: %s (%s-%s)" % (
            "açık" if ac else "kapalı", kayit_.get("st"), kayit_.get("et"))

    def bul(self):
        """robot sesle yerini bildirir ("buradayim")"""
        self._cagir("yerini_bildir")

    # --- eylemler: istasyon ---

    def paspas_yika(self):
        """istasyonda paspas bezlerini yikar"""
        d = self._oku(("durum", "hata", "gorev", "temizlik_duraklatildi",
                       "istasyon"))
        # T washing_available: hata yok, yikama / donus / bosaltma surmuyor,
        # duraklatilmis temizlik yok. Okunamayan hal = uygun degil.
        uygun = (d["hata"] == 0 and d["istasyon"] in (0, 2)
                 and _sayi_mi(d["durum"]) and _sayi_mi(d["gorev"])
                 and d["durum"] not in (3, 4, 5, 10) + _BOSALTIYOR
                 + _ISTASYON_MESGUL
                 and not d["temizlik_duraklatildi"]
                 and d["gorev"] not in _DONUS_DURAKLADI)
        if not uygun:
            raise SupurgeUygunDegil(
                "paspas şu an yıkanamaz (şu an: %s%s)" % (
                    self._hal(d),
                    ", hata var" if d["hata"] else ""))
        self._istasyon_isi("2,1")

    def kurut(self):
        """istasyonda paspas bezlerini kurutur (robot istasyondayken)"""
        d = self._oku(("durum", "sarj", "gorev", "temizlik_duraklatildi",
                       "istasyon"))
        if d["istasyon"] == 2:
            raise SupurgeUygunDegil("paspas zaten kurutuluyor")
        if (d["sarj"] not in _RIHTIMDA or d["istasyon"] != 0
                or self._gorevde(d) or d["durum"] in _ISTASYON_MESGUL):
            raise SupurgeUygunDegil(
                "kurutma yalnız robot istasyonda boştayken başlar (şu an: "
                "%s)" % self._hal(d))
        self._istasyon_isi("3,1")

    def kurutmayi_durdur(self):
        """suren paspas kurutmayi durdurur"""
        d = self._oku(("durum", "istasyon"))
        if d["istasyon"] != 2:
            raise SupurgeUygunDegil(
                "şu an kurutma yok (şu an: %s)" % self._hal(d))
        self._istasyon_isi("3,0")

    def toz_bosalt(self):
        """toz haznesini istasyondaki torbaya bosaltir"""
        d = self._oku(("durum", "istasyon", "toz_bosaltma",
                       "toz_bosaltma_durumu"))
        # T dust_collection_available: 15.3 == 1, bosaltma / yikama / su
        # isi surmuyor. Okunamayan hal = uygun degil.
        uygun = (d["toz_bosaltma"] == 1 and d["toz_bosaltma_durumu"] == 0
                 and d["istasyon"] in (0, 2, 4) and _sayi_mi(d["durum"])
                 and d["durum"] not in _BOSALTIYOR + _ISTASYON_MESGUL)
        if not uygun:
            raise SupurgeUygunDegil(
                "toz şu an boşaltılamaz (şu an: %s)" % self._hal(d))
        self._cagir("toz_bosalt")

    # --- eylemler: isi bitir, ac/kapa ayarlar ---

    def iptal(self):
        """isi her halden bitirir: kurutmayi durdurur, acik gorevi kapatir,
        gerekirse robotu istasyona yollar; sonunda ne kaldigini soyler"""
        adlar = ("durum", "hata", "gorev", "temizlik_duraklatildi",
                 "istasyon", "sarj")
        d = self._oku(adlar)
        if not _sayi_mi(d["durum"]):
            raise self._Hata("süpürge durumunu bildirmedi; iptal "
                             "gönderilmedi")
        if d["durum"] in (16, 32, 33):
            raise SupurgeUygunDegil(
                "istasyon kendi işini bitiriyor (şu an: %s); birkaç dakika "
                "bekle, sonra yeniden dene" % self._hal(d))
        gonderildi = False
        if d["istasyon"] == 2:                  # kurutma suruyor
            self._istasyon_isi("3,0")
            gonderildi = True
        acik_is = (d["gorev"] != 0 or bool(d["temizlik_duraklatildi"])
                   or d["durum"] == 21 or d["istasyon"] == 4
                   or durum_metni(d["durum"] or 13)[1])
        if acik_is:
            self._cagir("bitir")                # 4.2 (T stop)
            gonderildi = True
        if not gonderildi and d["sarj"] in _RIHTIMDA:
            return "zaten iş yok; robot istasyonda"
        if gonderildi:
            time.sleep(IPTAL_BEKLEME_SN)
            d = self._oku(adlar)
        eve = False
        yarim = d["durum"] == 21 or d["istasyon"] == 4
        if d["sarj"] not in _RIHTIMDA and d["durum"] not in _DONUYOR \
                and d["sarj"] != 5:
            eve = True
        elif d["sarj"] in _RIHTIMDA and yarim:
            # TAHMIN: yarim yikamayi 4.2 kapatmadiysa 3.1 bir kez denenir
            # (T 3.1'i yalniz yikama tablasi temizligini kapatirken kullanir)
            eve = True
        if eve:
            self._cagir("sarja_don")
            time.sleep(IPTAL_BEKLEME_SN)
            d = self._oku(adlar)
        return self._iptal_sonucu(d)

    def _iptal_sonucu(self, d):
        if not _sayi_mi(d.get("durum")):
            return "komutlar gitti ama son hal okunamadı"
        rihtimda = d["sarj"] in _RIHTIMDA
        yarim = d["durum"] == 21 or d["istasyon"] == 4
        if rihtimda and not yarim and d["gorev"] in (0, None) \
                and d["istasyon"] in (0, None):
            return "bitti, robot istasyonda"
        if not rihtimda and (d["durum"] in _DONUYOR or d["sarj"] == 5):
            return "görev bitti, robot istasyona dönüyor"
        return ("hâlâ %s — robotun üstündeki ev düğmesine basarak "
                "bitirebilirsin" % self._hal(d))

    def _ac_kapa_yaz(self, ad, ne, deger):
        secim = _duz(deger) if deger is not None else ""
        if secim in ("ac", "acik", "1", "true"):
            ac = True
        elif secim in ("kapat", "kapali", "0", "false"):
            ac = False
        else:
            raise ValueError("%s %s; seçenekler: aç, kapat" % (
                ne, "için değer gerekli" if deger is None
                else "%r olamaz" % (deger,)))
        self._yaz(ad, 1 if ac else 0)
        return "%s: %s" % (ne, "açık" if ac else "kapalı")

    def cocuk_kilidi(self, deger=None):
        """cocuk kilidi: ac / kapat (aciksa robotun dugmeleri calismaz)"""
        return self._ac_kapa_yaz("cocuk_kilidi", "çocuk kilidi", deger)

    def halida_emis_artir(self, deger=None):
        """halida emisi artir: ac / kapat"""
        return self._ac_kapa_yaz("halida_emis_artir", "halıda emiş artırma",
                                 deger)

    # --- eylemler: oda temizligi ---

    def oda_temizle(self, deger=None):
        """adi verilen odayi temizler: "mutfak" ya da "mutfak, salon";
        sonuna "; 2 kez" eklenirse her oda o kadar (1-3) temizlenir"""
        secilen = []
        tekrar = 1
        if deger is None or isinstance(deger, bool):
            deger = ""
        m = _TEKRAR.search(str(deger))
        if m:
            tekrar = int(m.group(1))
            if not TEKRAR_ARALIGI[0] <= tekrar <= TEKRAR_ARALIGI[1]:
                raise ValueError("tekrar %d-%d arası olmalı"
                                 % TEKRAR_ARALIGI)
            deger = str(deger)[:m.start()]
        parcalar = [p for p in re.split(r",|\bve\b", str(deger))
                    if p.strip()]
        odalar = self._odalar + [
            o for o in getattr(self, "_harita_odalari", ())
            if o[1] not in {no for _, no in self._odalar}]
        if _oda_bul(self._odalar, str(deger)):      # adinda "ve" olan oda
            parcalar = [str(deger)]
        for parca in parcalar:
            oda = _oda_bul(self._odalar, parca)
            if oda is None and _duz(parca).lstrip("#").isdigit():
                # panel haritasi oda numarasi yollar; kayitta olmayan
                # numara yalniz robotun kendi haritasinda varsa gecer
                oda = _oda_bul(odalar, _duz(parca).lstrip("#"))
            if oda is None:
                secilen = None
                break
            if oda not in secilen:
                secilen.append(oda)
        if not secilen:
            raise ValueError("oda %s; odalar: %s" % (
                "adı gerekli" if not parcalar
                else "%r tanınmadı" % (deger,),
                ", ".join(ad for ad, _ in self._odalar)))
        d = self._oku(("durum", "gorev", "temizlik_duraklatildi", "emis",
                       "nem", "kip_paketi"))
        if self._gorevde(d):
            raise SupurgeUygunDegil(
                "süpürge şu an meşgul (şu an: %s); önce durdur"
                % self._hal(d))
        if (_metin(_D["emis"], d["emis"]) is None
                or not _sayi_mi(d["kip_paketi"])):
            raise self._Hata("süpürge emiş / kip ayarını bildirmedi; oda "
                             "temizliği başlatılmadı")
        # Su duzeyi (1-3): T water_volume — 4.23'un 3. bayti doluysa o,
        # degilse nemden (28.1) turetilir.
        su = (d["kip_paketi"] >> 16) & 0xFF
        if su not in _D["su"]:
            if not _sayi_mi(d["nem"]):
                raise self._Hata("süpürge nem ayarını bildirmedi; oda "
                                 "temizliği başlatılmadı")
            su = 3 if d["nem"] > 26 else 1 if d["nem"] < 6 else 2
        # T clean_segment: [oda, tekrar, emis, su, sira]; sira hep 1
        # ("1'den baska sira 5. nesil cihazlarda isi bozuyor")
        secimler = [[no, tekrar, d["emis"], su, 1] for _, no in secilen]
        self._cagir("ozel_baslat", [
            {"piid": 1, "value": 18},
            {"piid": 10, "value": json.dumps({"selects": secimler},
                                             separators=(",", ":"))}])
        return "oda temizliği: %s%s" % (
            ", ".join(ad for ad, _ in secilen),
            "; %d kez" % tekrar if tekrar > 1 else "")

    # --- harita (yalniz ev/supurge_harita.py; alt cizgili = eylem DEGIL,
    # HTTP /eylem'den cagrilamaz) ---

    _HARITA_VAR = False         # bulut surucusunde True

    def _harita_kaydi(self):
        """6.8 -> (dosya adi, anahtar | None, md5 | None). Yalniz okuma."""
        deger = self._oku(("harita_listesi",))["harita_listesi"]
        if deger is None:
            raise dreame_harita.HaritaHatasi(
                "süpürge kayıtlı harita dosyasını bildirmedi (6.8)")
        ad, anahtar = dreame_harita.nesne_adi(deger)
        md5 = None
        try:
            ham = json.loads(deger) if isinstance(deger, str) else deger
            md5 = ham.get("md5") if isinstance(ham, dict) else None
        except ValueError:
            pass
        return ad, anahtar, md5 if isinstance(md5, str) else None

    def _harita_iv(self):
        return dreame_harita.HARITA_IV.get(getattr(self, "_model", None))

    def _dosya_metni(self, ad):
        raise NotImplementedError("bu süpürgede harita dosyası okunmaz")

    def _harita_cercevesi_iste(self):
        raise NotImplementedError("bu süpürgede canlı harita yok")


def _re_listesi(deger):
    """5.4 (rahatsiz etmeyin listesi): JSON [{"id", "en", "st", "et", "wk",
    "ss"}] -> liste; anlasilmazsa None."""
    if isinstance(deger, str):
        try:
            deger = json.loads(deger) if deger.strip() else []
        except ValueError:
            return None
    if not isinstance(deger, list) or not all(
            isinstance(k, dict) for k in deger):
        return None
    return deger


_GELISMIS_EYLEMLER = (
    "emis", "nem", "kip", "cleangenius", "ses", "rahatsiz_etme",
    "bul", "paspas_yika", "kurut", "kurutmayi_durdur", "toz_bosalt",
    "oda_temizle", "ayrinti", "iptal", "cocuk_kilidi", "halida_emis_artir")


@kaydet("dreame")
class DreameSupurge(_SupurgeEylemleri, miio.MiioTasima):
    """Yerel (miIO) supurge. Kayitta "baglanti": "dreamehome" varsa ayni
    adla bulut surucusu (DreamehomeSupurge) kurulur."""

    _Hata = miio.MiioHatasi
    _CIHAZ = "süpürge"
    _ULASILAMADI = ("süpürgeye ulaşılamadı — açık ve Wi-Fi'a bağlı mı? "
                    "(adresi değişmiş de olabilir)")

    def __new__(cls, cihaz, gizli):
        baglanti = cihaz.get("baglanti")
        if baglanti not in _BAGLANTILAR:
            raise ValueError(
                "dreame: bilinmeyen baglanti (%s); \"yerel\" ya da \"%s\" "
                "olmali" % (baglanti, BULUT))
        if cls is DreameSupurge and baglanti == BULUT:
            # DreameSupurge ornegi olmadigi icin __init__ yeniden cagrilmaz.
            return DreamehomeSupurge(cihaz, gizli)
        return super().__new__(cls)

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        if self._model and self._model not in MODELLER:
            raise ValueError(_tabloda_yok(self._model))
        # Model kayitta yoksa (cihaza sonra sorulur) gelismis eylem yok.
        self._yetenek_kur(self._model)

    def _satir(self):
        """Bu supurgenin tablo satiri; model kayitta yoksa cihaza bir kez
        sorulur. Tabloda olmayan modelde hata — hicbir komut gitmez."""
        model = self._model_ogren()
        if model not in MODELLER:
            raise miio.MiioHatasi(_tabloda_yok(model))
        return MODELLER[model]

    def _ozellikleri_oku(self, istek):
        # Yerelde "did" yalniz yaniti eslestirme etiketi.
        return self._gonder("get_properties", [
            {"did": ad, "siid": siid, "piid": piid}
            for ad, siid, piid in istek])

    def _ozellik_yaz(self, siid, piid, deger):
        sonuc = self._gonder("set_properties", [
            {"did": "yaz-%d-%d" % (siid, piid), "siid": siid, "piid": piid,
             "value": deger}])
        _yazma_denetle(sonuc, siid, piid, miio.MiioHatasi)


# Oturumu okuma / yenileme / dosyaya yazma tek kilit altinda: panel
# yoklamasi ile bir eylem ayni anda yenilemeye kalkarsa (yenileme belirteci
# her yenilemede degisiyorsa) biri digerinin belirtecini oldurur.
_OTURUM_KILIDI = threading.Lock()


class DreamehomeSupurge(_SupurgeEylemleri, Surucu):
    """Dreamehome bulutu uzerinden supurge (bkz. baslik, dreamehome.py)."""

    _Hata = dreamehome.BulutHatasi

    def __init__(self, cihaz, gizli):
        super().__init__(cihaz, gizli)
        # Oturum kurulusta ARANMAZ: bulut oturumu calisirken de dusebilen
        # bir sey; eksikligi butun ev servisinin acilmasini engellemesin.
        # Eksikse ilk kullanimda OturumDustu ("araci calistir") cikar.
        self._oturum_adi = cihaz.get("oturum_adi") or \
            dreamehome.OTURUM_ANAHTARI
        self._model = cihaz.get("model") or None
        if not self._model:
            raise ValueError("dreame (dreamehome): kayitta model gerekli; "
                             "`%s` hazir kaydi basar"
                             % dreamehome.GIRIS_KOMUTU)
        if self._model not in MODELLER:
            raise ValueError(_tabloda_yok(self._model))
        self._hedef = None                 # (cihaz numarasi, sunucu eki)
        self._kayit = None                 # hesaptaki cihaz kaydi
        self._kilit = threading.Lock()     # komutlar sirayla
        self._no = random.randint(1, 9000)
        self._yetenek_kur(self._model)

    def _satir(self):
        return MODELLER[self._model]

    # --- oturum ---

    def _kayitli_oturum(self):
        """Bellekteki oturum; yoksa dosyadakine bakilir (arac servis
        calisirken yazmis olabilir); o da yoksa OturumDustu."""
        oturum = self.gizli.get(self._oturum_adi)
        if not isinstance(oturum, dict) or not oturum.get("erisim"):
            if not self._dosyadan_tazele({}):
                raise dreamehome.OturumDustu(dreamehome._OTURUM_DUSTU)
            oturum = self.gizli[self._oturum_adi]
        return oturum

    def _dosyadan_tazele(self, eski):
        """Giris araci servis calisirken yeni oturum yazmis olabilir:
        dosyadaki oturum bellektekinden farkliysa onu al -> True."""
        try:
            from ev.arac import hue_esle
            dosyadaki = hue_esle.gizli_oku(kayit.GIZLI_DOSYA).get(
                self._oturum_adi)
        except (OSError, ValueError):
            return False
        if (not isinstance(dosyadaki, dict) or not dosyadaki.get("erisim")
                or dosyadaki.get("erisim") == eski.get("erisim")):
            return False
        self.gizli[self._oturum_adi] = dosyadaki
        return True

    def _oturum(self, zorla=False):
        """Gecerli oturum; suresi dolmak uzereyse (ya da `zorla`) yenilenir
        ve gizli.json'a geri yazilir."""
        with _OTURUM_KILIDI:
            oturum = self._kayitli_oturum()
            if not zorla and not dreamehome.yenileme_gerek(oturum):
                return oturum
            try:
                yeni = dreamehome.yenile(oturum)
            except dreamehome.OturumDustu:
                if self._dosyadan_tazele(oturum):
                    return self._kayitli_oturum()
                raise
            except dreamehome.BulutHatasi:
                # Ag / sunucu arizasi: eski oturum atilmaz. Erisim belirteci
                # henuz gecerliyse onunla devam.
                if not zorla and time.time() < float(
                        oturum.get("bitis") or 0):
                    return oturum
                raise
            self.gizli[self._oturum_adi] = yeni
            try:
                from ev.arac import hue_esle
                hue_esle.gizli_yaz(yeni, kayit.GIZLI_DOSYA, self._oturum_adi)
            except (OSError, ValueError):
                # Yazilamadi: oturum bellekte gecerli; servis yeniden
                # baslarsa yeniden giris gerekebilir.
                pass
            return yeni

    # --- komut ---

    def _hedef_bul(self, oturum):
        """Hesaptaki cihazi model (ve varsa cihaz_adi) ile bulur ->
        (cihaz numarasi, sunucu eki). Bir kez sorulur."""
        if self._hedef is None:
            adaylar = [c for c in dreamehome.cihazlari_al(oturum)
                       if c["model"] == self._model]
            ad = self.cihaz.get("cihaz_adi")
            if ad:
                adaylar = [c for c in adaylar if c["ad"] == ad]
            if not adaylar:
                raise dreamehome.BulutHatasi(
                    "Dreame hesabında bu süpürge (%s%s) görünmüyor — "
                    "uygulamada aynı hesapta mı?"
                    % (self._model, ", " + ad if ad else ""))
            if len(adaylar) > 1:
                raise dreamehome.BulutHatasi(
                    "Dreame hesabında %s modelinden %d cihaz var; kayda "
                    "\"cihaz_adi\" (uygulamadaki ad) eklenmeli"
                    % (self._model, len(adaylar)))
            self._hedef = (adaylar[0]["cihaz_no"], adaylar[0]["sunucu"])
            self._kayit = adaylar[0]    # dokum araci surumu buradan okur
        return self._hedef

    def _gonder(self, metot, params_kur):
        """Tek komut -> "result". Testler dreamehome.http_istek'i sahteler.
        Erisim belirteci reddedilirse (401; komut calismamistir) oturum
        yenilenip BIR kez daha yollanir; baska hicbir durumda yeniden
        deneme yok."""
        with self._kilit:
            for deneme in (1, 2):
                oturum = self._oturum(zorla=deneme == 2)
                try:
                    cihaz_no, sunucu = self._hedef_bul(oturum)
                    self._no = self._no % 9999 + 1
                    return dreamehome.komut(oturum, cihaz_no, sunucu, metot,
                                            params_kur(cihaz_no), self._no)
                except dreamehome.YetkiReddi:
                    if deneme == 2:
                        raise dreamehome.OturumDustu(
                            dreamehome._OTURUM_DUSTU) from None

    def _dosya_adresi(self, dosya, bicim):
        """Buluttaki dosyanin (kayitli harita listesi) imzali indirme
        adresi — salt okuma; `python -m ev.arac.dreame_odalar` kullanir.
        Belirtec reddedilirse _gonder'deki gibi bir kez yenilenir."""
        with self._kilit:
            for deneme in (1, 2):
                oturum = self._oturum(zorla=deneme == 2)
                try:
                    cihaz_no, _ = self._hedef_bul(oturum)
                    return dreamehome.dosya_adresi(
                        oturum, cihaz_no, self._model, dosya, bicim)
                except dreamehome.YetkiReddi:
                    if deneme == 2:
                        raise dreamehome.OturumDustu(
                            dreamehome._OTURUM_DUSTU) from None

    def _ozellikleri_oku(self, istek):
        # Okumada "did" gercek cihaz numarasi (Brandawg93; Tasshack okumada
        # etiket, yazma/eylemde gercek numara yollar).
        def params(cihaz_no):
            return [{"did": cihaz_no, "siid": siid, "piid": piid}
                    for _, siid, piid in istek]
        try:
            sonuc = self._gonder("get_properties", params)
        except dreamehome.YanitYok:
            # "tamam ama sonuc yok": okuma zararsiz, BIR kez yinelenir
            # (Tasshack da oyle). Hareket komutunda yineleme yok.
            sonuc = self._gonder("get_properties", params)
        if not isinstance(sonuc, list):
            return sonuc
        # Bulut yanitinin sirasina / uzunluguna guvenilmez: (siid, piid)
        # ile eslestirilir (B de oyle); gelmeyen alan "okunamadi" sayilir.
        gelen = {(k.get("siid"), k.get("piid")): k
                 for k in sonuc if isinstance(k, dict)}
        return [gelen.get((siid, piid), {}) for _, siid, piid in istek]

    def _eylem_cagir(self, siid, aiid, girdi=()):
        """MIoT `action`; `girdi` = [{"piid", "value"}]. Yeniden deneme
        yok (bkz. _gonder)."""
        girdi = list(girdi)
        sonuc = self._gonder("action", lambda cihaz_no: {
            "did": cihaz_no, "siid": siid, "aiid": aiid, "in": girdi})
        kod = sonuc.get("code") if isinstance(sonuc, dict) else None
        if kod not in miio._YAZMA_TAMAM:
            raise dreamehome.BulutHatasi(
                "süpürge komutu kabul etmedi (eylem %d.%d, kod %s)"
                % (siid, aiid, kod))

    _HARITA_VAR = True

    def _dosya_metni(self, ad):
        """Buluttaki dosya (kayitli harita) -> metin; iki adres bicimi
        sirayla (bkz. ev/arac/dreame_odalar.py). Oturum / ag hatasi yukari."""
        son = None
        for bicim in dreamehome.DOSYA_BICIMLERI:
            try:
                adres = self._dosya_adresi(ad, bicim)
                return dreamehome.dosya_indir(adres).decode("utf-8",
                                                            "replace")
            except (dreamehome.OturumDustu, dreamehome.Ulasilamadi):
                raise
            except dreamehome.BulutHatasi as hata:
                son = hata
        raise son

    def _harita_cercevesi_iste(self):
        """Eylem 6.1 (T _request_i_map): guncel I-kareyi ister -> "out"
        listesi [{"piid", "value"}]. Robotu hareket ettirmez; yavas
        onbellege ve durum onbellegine dokunmaz."""
        girdi = [{"piid": 2, "value": json.dumps(
            {"req_type": 1, "frame_type": "I", "force_type": 1},
            separators=(",", ":"))}]
        siid, aiid = _EYLEM_KIMLIK["harita_iste"]
        sonuc = self._gonder("action", lambda cihaz_no: {
            "did": cihaz_no, "siid": siid, "aiid": aiid, "in": girdi})
        kod = sonuc.get("code") if isinstance(sonuc, dict) else None
        if kod not in miio._YAZMA_TAMAM:
            raise dreamehome.BulutHatasi(
                "süpürge harita isteğini kabul etmedi (kod %s)" % (kod,))
        out = sonuc.get("out")
        return out if isinstance(out, list) else []

    def _ozellik_yaz(self, siid, piid, deger):
        """MIoT `set_properties`, tek ozellik. Yeniden deneme yok; onay
        gelmezse (YanitYok) hata yukari cikar — "yapildi mi bilinmiyor"."""
        sonuc = self._gonder("set_properties", lambda cihaz_no: [{
            "did": cihaz_no, "siid": siid, "piid": piid, "value": deger}])
        _yazma_denetle(sonuc, siid, piid, dreamehome.BulutHatasi)


def _yazma_denetle(sonuc, siid, piid, hata_sinifi):
    """set_properties yaniti: tek kayit, kodu 0 / 1 olmali. Bos ya da
    anlasilmayan yanit = onaylanmadi (T ve B de boyle sayar)."""
    kayit_ = sonuc[0] if isinstance(sonuc, list) and len(sonuc) == 1 else None
    kod = kayit_.get("code") if isinstance(kayit_, dict) else None
    if kod not in miio._YAZMA_TAMAM:
        raise hata_sinifi(
            "süpürge ayarı kabul etmedi (özellik %d.%d, kod %s)"
            % (siid, piid, kod))


def _tabloda_yok(model):
    if not str(model).startswith(MODEL_ONEKI):
        return ("dreame: %s bir Dreame süpürge modeli değil; bu sürücü "
                "ona komut göndermez" % model)
    return ("dreame: %s modeli tabloda yok — ev/suruculer/dreame.py "
            "MODELLER'e bu modelin satırı eklenmeli (önce resmi tanımına "
            "bak; kimlikler her modelde aynı değil)" % model)
