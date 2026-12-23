"""Dreame robot supurge ozellik / eylem DOKUMU — L20 Ultra
(dreame.vacuum.r2394a) icin. Yalniz veri: surucu
(ev/suruculer/dreame.py) ve salt-okuma dokum araci (ev/arac/dreame_dokum.py)
buradan okur. Burada hicbir komut yollanmaz.

--- kaynaklar (kimlik tablolari bunlardan; kod kopyalanmadi, yalniz
    siid/piid/aiid numaralari, deger listeleri ve anahtar adlari) ---
T  Tasshack/dreame-vacuum v2.0.5 (MIT, (c) 2022 Tasshack) —
   custom_components/dreame_vacuum/dreame/types.py:
   DreameVacuumPropertyMapping, DreameVacuumActionMapping, deger enum'lari,
   DeviceCapability; const.py DEVICE_INFO (model -> yetenek bayraklari);
   device.py (ayarlarin nasil yazildigi); map.py (harita).
   https://github.com/Tasshack/dreame-vacuum
B  Brandawg93/dreame-vacuum-client (MIT, (c) 2026 Brandon McFarlin) —
   dreame_vacuum.py: 2.6 / 2.8 ozellikleri, 4.23 paketi, oda listesi; gercek
   cihazla (r5025b, L40 Ultra Gen 2) dogrulanmis — L20 icin destekleyici.
R  Xiaomi miot-spec, `dreame.vacuum.r2253` (X20 Pro Plus) tanimi
   (https://miot-spec.org/miot-spec-v2/instance?type=urn:miot-spec-v2:
   device:vacuum:0000A006:dreame-r2253:1). r2394a'nin resmi tanimi YOK
   (bkz. dreame.py basligi); r2253, Tasshack tablosunda r2253b/m/t/w ile
   ayni urun ailesi (L20 Ultra) — en yakin resmi tanim.
U  Dreame urun sayfalari (dreametech.com; okurken 429 verdi, arama
   ozetinden): 7000 Pa emis, MopExtend (kenara uzanan paspas), halida
   paspasi istasyonda birakma / kaldirma, istasyonda paspas yikama + sicak
   hava kurutma + toz bosaltma + otomatik deterjan + su doldurma, 6400 mAh.

--- "bu modelde var mi" kaniti (`kanit` alani) ---
"R"            r2253 resmi taniminda var (kardes model)
"bayrak X"     Tasshack DEVICE_INFO'da r2394a icin X yetenek bayragi var
"bayrak X>=N"  bayrak yalniz yazilim surumu N ve ustunde (surum dokumde)
"yok X"        Tasshack'te bu ozelligi acan X bayragi r2394a'da YOK
"okuma"        Tasshack bayrak tutmaz; calisirken ozellik okunabiliyorsa
               "var" sayar -> ancak dokumle belli olur
"(ada göre)"   bayrak ile ozellik arasindaki bag T kodunda izlenmedi,
               yalniz adlari ortusuyor
"B"            Brandawg93 baska modelde (r5025b) gercek cihazla dogruladi
Kesin cevap = `python -m ev.arac.dreame_dokum` ciktisi (kod 0 = var).

--- risk sinifi (`risk`: yazma / cagirma riski; okuma hep (a)) ---
"a" zararsiz okuma   "b" geri alinabilir ayar
"c" fiziksel hareket / su / ses (ya da geri alinamaz: sarf sifirlama,
    zamanlama silme)

--- `dokum` alani: dokum dosyasina ne yazilir ---
"deger"  degerin kendisi (sayi / ayar; kimlik ya da konum tasimaz)
"tur"    yalniz "var mi + tur + uzunluk" (seri no, dosya yolu, saat
         dilimi, sehir, kullanicinin yazdigi adlar gibi)

--- harita / oda adlari (fizibilite; T map.py + B, ikisi ayni boruyu
    anlatiyor) ---
6.8 (MAP_LIST) = {"object_name", "md5"}: buluttaki kayitli-harita dosyasi.
Dosya indirme adresi buluttan istenir (B: /dreame-user-iot/iotfile/
getDownloadUrl; T "interim" ucu), icerik {"mapstr": [{"id", "name",
"angle", "map"}], "curr_id"}. Her "map": URL-guvenli base64 [+ ",anahtar"]
-> AES-256-CBC (anahtar = sha256(anahtar) hex'inin ilk 32 karakteri, IV =
modele ozel 16 karakter; T DEVICE_INFO'da r2394a kaydinin 4. alani —
yetenek satirlari farkli ama IV, B'nin oda listesini gercek cihazda
dogruladigi r5025b ile AYNI dizgi; T map.py:1556 `_aes_iv =
capability.key`) -> zlib -> 27 baytlik baslik (genislik 19., yukseklik 21.
bayt, LE) + genislik*yukseklik piksel + JSON. JSON'daki "seg_inf":
{oda no: {"name": base64 ad, "type": hazir oda turu, "index"}}.
Oda adi-kimlik listesi = bu kadar (cizim yok): ~150 satir, `cryptography`
zaten var. Harita CIZIMI ayri is: T map.py 14 bin satir (piksel katmanlari,
yol, engeller, mobilya; PIL + numpy); sade bir "odalar renkli + robot +
istasyon" cizimi icin piksel dizisi + seg_inf yeter (tahmin: 300-400 satir
+ sahte harita testleri). T ve B MIT lisansli: bildirim korunarak kod
alinabilir.
Kamera / uzaktan surus (10001.x akis eylemleri, 4.15 REMOTE_CONTROL):
modelde var (bayrak CAMERA_STREAMING) ama bu projede YAPILMAZ; tabloda
yalniz not.
Temizlik gecmisi cihazdan degil buluttan okunur: 4.1 ozelliginin olay
kaydi (T device.py `_request_cleaning_history`: get_device_event("4.1")),
her kayit baslangic, sure, alan, tamamlandi mi, harita dosyasi.

Lisans notu: T'den ("Copyright (c) 2022 Tasshack") ve B'den ("Copyright
(c) 2026 Brandon McFarlin") alinan tablolar o projelerin MIT kosullarina
tabidir. Ayrinti ve MIT metni: THIRD-PARTY-NOTICES.md (depo koku).
"""

# --- deger listeleri (T enum'lari; metinler Turkce) ---
DEGERLER = {
    "sarj": {1: "şarj oluyor", 2: "şarj olmuyor", 3: "şarj doldu",
             5: "şarja dönüyor"},
    "emis": {0: "sessiz", 1: "standart", 2: "güçlü", 3: "turbo"},
    "su": {1: "az", 2: "orta", 3: "çok"},
    # 4.1 (T DreameVacuumStatus): gorevin turu
    "gorev_turu": {
        0: "boşta", 1: "duraklatıldı", 2: "temizlik", 3: "istasyona dönüş",
        4: "kısmi temizlik", 5: "duvar takibi", 6: "şarj", 7: "güncelleme",
        12: "hata", 13: "uzaktan kumanda", 14: "uyku", 15: "kendini onarma",
        17: "bekleme", 18: "oda temizliği", 19: "bölge temizliği",
        20: "nokta temizliği", 21: "hızlı harita çıkarma",
        22: "devriye (yol)", 23: "devriye (nokta)", 24: "çağrılan yer",
        25: "kısayol", 26: "insan takibi", 1501: "su kontrolü"},
    # 4.7 (T DreameVacuumTaskStatus): 0 = gorev yok / bitti
    "gorev": {
        0: "görev yok", 1: "tam temizlik", 2: "bölge temizliği",
        3: "oda temizliği", 4: "nokta temizliği", 5: "hızlı harita",
        6: "tam temizlik duraklatıldı", 7: "bölge temizliği duraklatıldı",
        8: "oda temizliği duraklatıldı", 9: "nokta temizliği duraklatıldı",
        10: "harita temizliği duraklatıldı", 11: "dönüş duraklatıldı",
        12: "paspas duraklatıldı", 13: "oda paspası duraklatıldı",
        14: "bölge paspası duraklatıldı", 15: "tam paspas duraklatıldı",
        16: "dönüş duraklatıldı (tam)", 17: "dönüş duraklatıldı (oda)",
        18: "dönüş duraklatıldı (bölge)", 20: "devriye",
        21: "devriye duraklatıldı", 22: "noktaya gidiş",
        23: "noktaya gidiş duraklatıldı", 24: "çağrı duraklatıldı",
        25: "paspas takmaya dönüş", 26: "paspas bırakmaya dönüş",
        27: "istasyon temizliği",
        31: "yıkama için duraklatıldı (tam)",
        32: "yıkama için duraklatıldı (oda)",
        33: "yıkama için duraklatıldı (özel)"},
    # 4.6 (T DreameVacuumWaterTank)
    "paspas": {0: "takılı değil", 1: "takılı", 10: "paspas takılı",
               99: "istasyonda"},
    # 4.25 (T DreameVacuumSelfWashBaseStatus)
    "istasyon": {0: "boşta", 1: "paspas yıkıyor", 2: "paspas kurutuyor",
                 3: "yıkamaya dönüyor", 4: "yıkama duraklatıldı",
                 5: "su ekleyip temizliyor", 6: "su boşaltmaya dönüyor",
                 7: "kurutmaya dönüyor"},
    # 4.23 dusuk 2 bit, paspas kaldirabilen modelde (T _cleaning_mode_
    # changed / _update_cleaning_mode; B r5025b'de dogrulamis)
    "kip": {0: "süpür ve sil", 1: "yalnız sil", 2: "yalnız süpür",
            3: "önce süpür sonra sil"},
    "hali_hassasiyeti": {1: "düşük", 2: "orta", 3: "yüksek"},
    # 4.36 (T DreameVacuumCarpetCleaning)
    "hali": {1: "halıdan kaçın", 2: "halıya uyum (paspası kaldır)",
             3: "paspası çıkar", 4: "uyum (rotasız)", 5: "süpür ve sil",
             6: "yok say", 7: "üstünden geç"},
    # 4.46 (T DreameVacuumMopWashLevel)
    "yikama_duzeyi": {0: "su tasarruflu", 1: "günlük", 2: "derin"},
    # 15.3 (T DreameVacuumDustCollection), 15.5 (AutoEmptyStatus)
    "toz_bosaltma": {0: "kullanılamaz", 1: "kullanılabilir",
                     2: "fazla kullanıldı", 3: "hiç"},
    "toz_bosaltma_durumu": {0: "boşta", 1: "boşaltıyor", 2: "yapılmadı",
                            3: "boşaltmaya dönüyor"},
    # 15.1, AUTO_EMPTY_MODE bayrakli modelde ac/kapa degil kip (T
    # auto_empty_mode / set_auto_empty_mode, DreameVacuumAutoEmptyMode)
    "toz_kipi": {0: "kapalı", 1: "standart", 2: "sık", 3: "seyrek"},
    # 27.x (T ...TankStatus / DustBagStatus / DetergentStatus)
    "temiz_su": {0: "takılı", 1: "takılı değil", 2: "su az",
                 3: "kontrol ediliyor"},
    "kirli_su": {0: "takılı", 1: "takılı değil ya da dolu"},
    "toz_torbasi": {0: "takılı", 1: "takılı değil", 2: "kontrol et"},
    "deterjan": {0: "takılı", 1: "kapalı", 2: "deterjan az",
                 20: "desteklenmiyor"},
    # 4.41 (T DreameVacuumLowWaterWarning)
    "su_uyarisi": {0: "yok", 1: "su bitti (kapatıldı)", 2: "su bitti",
                   3: "temizlik sonrası su bitti", 4: "temizliğe su yetmez",
                   5: "su az", 6: "hazne takılı değil"},
    # 4.58 (T DreameVacuumTaskType) — sik gorulenler
    "gorev_cesidi": {0: "yok", 1: "standart", 2: "standart duraklatıldı",
                     3: "özel", 4: "özel duraklatıldı", 5: "kısayol",
                     6: "kısayol duraklatıldı", 7: "zamanlanmış",
                     8: "zamanlanmış duraklatıldı", 9: "akıllı (CleanGenius)",
                     10: "akıllı duraklatıldı", 11: "kısmi",
                     12: "kısmi duraklatıldı", 13: "çağrı",
                     14: "çağrı duraklatıldı"},
    "ac_kapa": {0: "kapalı", 1: "açık"},
}


def _o(kimlik, anahtar, etiket, erisim="o", risk=None, dokum="deger",
       degerler=None, kanit="T"):
    siid, piid = kimlik
    return {"siid": siid, "piid": piid, "anahtar": anahtar,
            "etiket": etiket, "erisim": erisim, "risk": risk,
            "dokum": dokum, "degerler": degerler, "kanit": kanit}


# erisim: "o" yalniz okunur, "oy" okunur + yazilir. `risk` yazma riski.
# Sira = dokumdeki sira. T'nin tablosundaki diger adlar DIGER_ADLAR'da.
OZELLIKLER = [
    # --- 2 vacuum / 3 battery ---
    _o((2, 1), "durum", "Durum", kanit="R, T; gerçek cihazda okundu"),
    _o((2, 2), "hata", "Hata kodu", kanit="R, T; gerçek cihazda okundu"),
    _o((2, 3), "mod_resmi", "Emiş (resmi tanımdaki 2.3)", "oy", "b",
       kanit="R (0 sessiz..3 tam güç); T kullanmaz"),
    _o((2, 4), "oda_nolari_resmi", "Oda numaraları (resmi 2.4)",
       dokum="tur", kanit="R; T kullanmaz"),
    _o((2, 6), "kip_ayari", "Kip ayarı (uygulamanın yazdığı eş değer)",
       "oy", "b", kanit="B (1 süpür, 2 sil, 3 ikisi, 4 önce süpür)"),
    _o((2, 8), "nem_kovasi", "Paspas nemi (1-3 kova)", "oy", "b",
       degerler="su", kanit="B (r5025b: uygulamadaki nem sürgüsünü izler)"),
    _o((3, 1), "pil", "Pil (%)", kanit="R, T; gerçek cihazda okundu"),
    _o((3, 2), "sarj", "Şarj durumu", degerler="sarj", kanit="R, T"),
    _o((3, 3), "ucuz_saatte_sarj", "Ucuz saatte şarj (JSON)", "oy", "b",
       kanit="T; okuma"),
    _o((3, 4), "pil_uyarisi", "Düşük pil uyarısı", kanit="T"),
    # --- 4 vacuum-extend: gorev ---
    _o((4, 1), "gorev_turu", "Görev türü", degerler="gorev_turu",
       kanit="R, T"),
    _o((4, 2), "sure_dk", "Temizlik süresi (dk)", kanit="R, T"),
    _o((4, 3), "alan_m2", "Temizlenen alan (m²)", kanit="R, T"),
    _o((4, 4), "emis", "Emiş gücü", "oy", "b", degerler="emis",
       kanit="R, T"),
    _o((4, 5), "su", "Su miktarı (istasyonsuz modeller)", "oy", "b",
       degerler="su",
       kanit="R, T; yıkama istasyonlu modelde T bunu YAZMAZ (bkz. 4.23, "
             "28.1)"),
    _o((4, 6), "paspas", "Paspas / su haznesi", degerler="paspas",
       kanit="R, T"),
    _o((4, 7), "gorev", "Görev durumu", degerler="gorev", kanit="R, T"),
    _o((4, 8), "baslangic", "Temizlik başlangıcı", dokum="tur",
       kanit="R, T"),
    _o((4, 11), "kaldigi_yerden", "Şarjdan sonra kaldığı yerden devam",
       "oy", "b", degerler="ac_kapa", kanit="R, T"),
    _o((4, 12), "halida_emis_artir", "Halıda emişi artır", "oy", "b",
       degerler="ac_kapa", kanit="R, T"),
    _o((4, 14), "seri_no", "Seri numarası", dokum="tur", kanit="R, T"),
    _o((4, 16), "paspas_hatirlatma", "Paspas temizleme hatırlatması",
       "oy", "b", kanit="R, T"),
    _o((4, 17), "temizlik_duraklatildi", "Temizlik duraklatıldı mı",
       kanit="R, T"),
    _o((4, 18), "arizalar", "Arıza / uyarı listesi", kanit="R, T"),
    _o((4, 20), "konum_bulma", "Konum bulma durumu", kanit="R, T"),
    _o((4, 21), "engelden_kacinma", "Engelden kaçınma", "oy", "b",
       degerler="ac_kapa", kanit="R, T"),
    _o((4, 22), "yapay_zeka", "Yapay zekâ engel tanıma (bit alanı / JSON)",
       "oy", "b", kanit="R, T; bayrak OBSTACLES"),
    _o((4, 23), "kip_paketi",
       "Temizlik kipi (paket: kip + yıkama aralığı + nem)", "oy", "b",
       kanit="R (clean-setting), T, B; bayt 0 kip, bayt 1 paspas yıkama "
             "aralığı (m² / dk), bayt 2 nem (1-3)"),
    _o((4, 25), "istasyon", "İstasyon (paspas yıkama) durumu",
       degerler="istasyon", kanit="R, T; okuma (yıkama istasyonu işareti)"),
    _o((4, 26), "odaya_ozel", "Odaya özel ayarlar geçerli", "oy", "b",
       degerler="ac_kapa", kanit="R, T; okuma"),
    _o((4, 27), "cocuk_kilidi", "Çocuk kilidi", "oy", "b",
       degerler="ac_kapa", kanit="R, T"),
    _o((4, 28), "hali_hassasiyeti", "Halı hassasiyeti", "oy", "b",
       degerler="hali_hassasiyeti", kanit="R, T"),
    _o((4, 29), "sik_paspas", "Sık paspas (tight mopping)", "oy", "b",
       degerler="ac_kapa", kanit="R, T; okuma"),
    _o((4, 30), "iptal", "Temizlik iptali", kanit="R, T"),
    _o((4, 33), "hali_tanima", "Halı tanıma", "oy", "b",
       degerler="ac_kapa", kanit="R, T; okuma"),
    _o((4, 34), "otomatik_yikama", "Paspası otomatik yıka", "oy", "b",
       degerler="ac_kapa", kanit="R, T"),
    _o((4, 35), "uyari", "Uyarı durumu", kanit="R, T"),
    _o((4, 36), "hali", "Halıda davranış", "oy", "b", degerler="hali",
       kanit="R, T; bayrak AUTO_CARPET_CLEANING>=1112 (ada göre; T "
             "seçenekleri bayraklara göre daraltır)"),
    _o((4, 37), "otomatik_deterjan", "Otomatik deterjan", "oy", "b",
       degerler="ac_kapa", kanit="R, T; bayrak AUTO_ADD_DETERGENT"),
    _o((4, 38), "yetenek", "Yetenek bit alanı", kanit="T"),
    _o((4, 40), "kurutma_suresi", "Paspas kurutma süresi (saat)", "oy",
       "b", kanit="R, T"),
    _o((4, 41), "su_uyarisi", "Su uyarısı", degerler="su_uyarisi",
       kanit="R, T"),
    _o((4, 45), "paspasi_birak", "Paspası istasyonda bırak / tak", "oy",
       "b", degerler="ac_kapa", kanit="T; bayrak MOP_PAD_UNMOUNTING"),
    _o((4, 46), "yikama_duzeyi", "Paspas yıkama düzeyi", "oy", "b",
       degerler="yikama_duzeyi",
       kanit="T set_mop_wash_level (yok SMART_MOP_WASHING -> doğrudan "
             "4.46); bayrak WASHING_MODE (ada göre)"),
    _o((4, 47), "zamanli_temizlik", "Zamanlanmış temizlik sürüyor mu",
       kanit="T"),
    _o((4, 48), "kisayollar", "Kısayollar (kullanıcının adlarıyla)",
       "oy", "b", dokum="tur", kanit="T; okuma"),
    _o((4, 49), "akilli_tanima", "Akıllı tanıma / otomatik kurutma", "oy",
       "b", kanit="T"),
    _o((4, 50), "otomatik_ayarlar",
       "Otomatik ayarlar (JSON; bkz. OTOMATIK_AYARLAR)", "oy", "b",
       kanit="T; okuma — CleanGenius, rota, MopExtend, azami emiş burada"),
    _o((4, 51), "otomatik_su", "Otomatik su doldurma / boşaltma kiti",
       kanit="R, T"),
    _o((4, 52), "paspas_istasyonda", "Paspas istasyonda mı", kanit="T"),
    _o((4, 53), "paspas_takili", "Paspas takılı mı", kanit="T"),
    _o((4, 58), "gorev_cesidi", "Görev çeşidi", degerler="gorev_cesidi",
       kanit="T; bayrak TASK_TYPE"),
    _o((4, 60), "su_bosaltma", "Su boşaltma durumu",
       kanit="T; bayrak DRAINAGE"),
    _o((4, 61), "istasyon_temizligi", "İstasyon temizliği durumu",
       kanit="T"),
    _o((4, 63), "ilerleme", "Temizlik ilerlemesi (%)", kanit="T; okuma"),
    _o((4, 64), "kurutma_ilerlemesi", "Kurutma ilerlemesi (%)",
       kanit="T"),
    _o((4, 83), "cihaz_yetenegi", "Cihaz yetenek alanı", kanit="T"),
    # --- 5 rahatsiz etmeyin ---
    _o((5, 1), "rahatsiz_etme", "Rahatsız etmeyin", "oy", "b",
       kanit="R, T; 5.4 varsa T bunu değil 5.4'ü yazar"),
    _o((5, 2), "rahatsiz_etme_baslangic", "Rahatsız etmeyin başlangıcı",
       "oy", "b", kanit="R, T"),
    _o((5, 3), "rahatsiz_etme_bitis", "Rahatsız etmeyin bitişi", "oy",
       "b", kanit="R, T"),
    _o((5, 4), "rahatsiz_etme_listesi",
       "Rahatsız etmeyin listesi (JSON: id, en, st, et, wk, ss)", "oy",
       "b", kanit="T; okuma"),
    # --- 6 harita (yalniz iki zararsiz okuma; 6.1-6.6 istenmez) ---
    _o((6, 7), "cok_katli_harita", "Çok katlı harita", "oy", "b",
       degerler="ac_kapa", kanit="R, T"),
    _o((6, 8), "harita_listesi", "Kayıtlı harita dosyası (yol + md5)",
       dokum="tur", kanit="R, T, B; oda adları buradan (bkz. başlık)"),
    # --- 7 ses ---
    _o((7, 1), "ses", "Ses düzeyi (0-100)", "oy", "b", kanit="R, T"),
    _o((7, 2), "ses_paketi", "Ses paketi (dil)", "oy", "b", dokum="tur",
       kanit="R, T"),
    _o((7, 5), "sesli_asistan", "Sesli asistan", "oy", "b", kanit="T"),
    _o((7, 10), "asistan_dili", "Sesli asistan dili", "oy", "b",
       dokum="tur", kanit="T"),
    # --- 8 zaman ---
    _o((8, 1), "saat_dilimi", "Saat dilimi", "oy", "b", dokum="tur",
       kanit="R, T"),
    _o((8, 2), "zamanlamalar",
       "Zamanlamalar (\"no-açık-saat-günler-tek-harita-emiş-su-odalar;\")",
       "oy", "b", dokum="tur", kanit="R, T"),
    # --- 9-11, 16-20 sarf malzeme ---
    _o((9, 1), "ana_firca_saat", "Ana fırça kalan (saat)", kanit="R, T"),
    _o((9, 2), "ana_firca", "Ana fırça kalan (%)", kanit="R, T"),
    _o((10, 1), "yan_firca_saat", "Yan fırça kalan (saat)", kanit="R, T"),
    _o((10, 2), "yan_firca", "Yan fırça kalan (%)", kanit="R, T"),
    _o((11, 1), "filtre", "Filtre kalan (%)", kanit="R, T"),
    _o((11, 2), "filtre_saat", "Filtre kalan (saat)", kanit="R, T"),
    _o((16, 1), "sensor", "Sensör temizliği kalan (%)", kanit="R, T"),
    _o((16, 2), "sensor_saat", "Sensör temizliği kalan (saat)",
       kanit="R, T"),
    _o((17, 1), "hazne_filtresi", "Su haznesi filtresi kalan (%)",
       kanit="T"),
    _o((17, 2), "hazne_filtresi_saat", "Su haznesi filtresi kalan (saat)",
       kanit="T"),
    _o((18, 1), "paspas_omru", "Paspas bezi kalan (%)", kanit="R, T"),
    _o((18, 2), "paspas_omru_saat", "Paspas bezi kalan (saat)",
       kanit="R, T"),
    _o((19, 1), "gumus_iyon_saat", "Gümüş iyon kalan (saat)",
       kanit="R, T"),
    _o((19, 2), "gumus_iyon", "Gümüş iyon kalan (%)", kanit="R, T"),
    _o((20, 1), "deterjan_omru", "Deterjan kalan (%)",
       kanit="T; bayrak DETERGENT"),
    _o((20, 2), "deterjan_omru_saat", "Deterjan kalan (saat)",
       kanit="T; bayrak DETERGENT"),
    # --- 12 toplamlar ---
    _o((12, 1), "ilk_temizlik", "İlk temizlik tarihi (epoch sn)",
       kanit="R, T"),
    _o((12, 2), "toplam_sure_dk", "Toplam temizlik süresi (dk)",
       kanit="R, T"),
    _o((12, 3), "toplam_sayi", "Toplam temizlik sayısı", kanit="R, T"),
    _o((12, 4), "toplam_alan_m2", "Toplam temizlenen alan (m²)",
       kanit="R, T"),
    # --- 15 toz bosaltma ---
    _o((15, 1), "otomatik_toz", "Otomatik toz boşaltma kipi", "oy", "b",
       degerler="toz_kipi",
       kanit="R (0/1), T; bayrak AUTO_EMPTY_MODE -> T 0-3 kip yazar"),
    _o((15, 2), "toz_sikligi", "Toz boşaltma sıklığı (kaç temizlikte bir)",
       "oy", "b", kanit="R, T; bayrak AUTO_EMPTY_MODE"),
    _o((15, 3), "toz_bosaltma", "Toz boşaltma kullanılabilir mi",
       degerler="toz_bosaltma", kanit="R, T; okuma"),
    _o((15, 5), "toz_bosaltma_durumu", "Toz boşaltma durumu",
       degerler="toz_bosaltma_durumu", kanit="R, T"),
    # --- 27 istasyon hazneleri ---
    _o((27, 1), "temiz_su", "Temiz su haznesi", degerler="temiz_su",
       kanit="T"),
    _o((27, 2), "kirli_su", "Kirli su haznesi", degerler="kirli_su",
       kanit="T"),
    _o((27, 3), "toz_torbasi", "Toz torbası", degerler="toz_torbasi",
       kanit="T"),
    _o((27, 4), "deterjan", "Deterjan haznesi", degerler="deterjan",
       kanit="T"),
    _o((27, 5), "istasyon_su_bosaltma", "İstasyon su boşaltma",
       kanit="T"),
    # --- 28 yeni ayarlar ---
    _o((28, 1), "nem", "Paspas nemi (1-32)", "oy", "b",
       kanit="T; bayrak WETNESS_LEVEL>=1112"),
    _o((28, 2), "once_halilar", "Önce halıları temizle", "oy", "b",
       degerler="ac_kapa", kanit="T; bayrak CLEAN_CARPETS_FIRST>=1112"),
    _o((28, 5), "cleangenius_kipi", "CleanGenius kipi (2 süpür+sil, "
       "3 önce süpür)", "oy", "b", kanit="T; yok CLEANGENIUS_MODE"),
    _o((28, 8), "su_sicakligi", "Paspas yıkama suyu sıcaklığı", "oy", "b",
       kanit="T; yok WATER_TEMPERATURE"),
    _o((28, 14), "re_devam_etme", "Rahatsız etmeyin: kaldığı yerden "
       "devam etme", "oy", "b", kanit="T; yok DND_FUNCTIONS"),
    _o((28, 15), "re_toz_bosaltma", "Rahatsız etmeyin: toz boşaltma",
       "oy", "b", kanit="T; yok DND_FUNCTIONS"),
    _o((28, 16), "re_sesi_kis", "Rahatsız etmeyin: sesi kıs", "oy", "b",
       kanit="T; yok DND_FUNCTIONS"),
    _o((28, 22), "akilli_yikama", "Akıllı paspas yıkama", "oy", "b",
       kanit="T; yok SMART_MOP_WASHING"),
    _o((28, 27), "sessiz_kurutma", "Sessiz kurutma", "oy", "b",
       kanit="T; yok SILENT_DRYING"),
]

# 4.50 (otomatik ayarlar) icindeki anahtarlar: {"k": anahtar, "v": sayi}
# listesi olarak okunur, tek {"k", "v"} olarak yazilir (T device.py
# set_auto_switch_property). anahtar -> (ad, etiket, degerler, kanit)
OTOMATIK_AYARLAR = {
    "SmartHost": ("cleangenius", "CleanGenius (akıllı kip)",
                  {0: "kapalı", 1: "günlük temizlik", 2: "derin temizlik"},
                  "bayrak CLEANGENIUS"),
    "CleanRoute": ("rota", "Temizlik rotası",
                   {1: "standart", 2: "yoğun", 3: "derin", 4: "hızlı"},
                   "bayrak CLEANING_ROUTE>=1100"),
    "MopScalable": ("paspas_uzatma", "Kenara uzanan paspas (MopExtend)",
                    {0: "kapalı", 1: "otomatik", 2: "her gün",
                     7: "haftada bir"}, "bayrak MOP_PAD_SWING"),
    "SuctionMax": ("azami_emis", "Azami emiş (Max+)",
                   {0: "kapalı", 1: "açık"}, "bayrak MAX_SUCTION_POWER"),
    "SmartAutoMop": ("yeniden_temizle", "Kirli yeri yeniden temizle",
                     {0: "kapalı", 1: "derin kipte", 2: "her kipte"},
                     "bayrak AUTO_RECLEANING"),
    "SmartAutoWash": ("yeniden_yika", "Kirli paspası yeniden yıka",
                      {0: "kapalı", 1: "derin kipte", 2: "her kipte"},
                      "bayrak AUTO_REWASHING"),
    "MaterialDirectionClean": ("zemin_yonu", "Zemin yönünde temizle",
                               {0: "kapalı", 1: "açık"},
                               "bayrak FLOOR_DIRECTION_CLEANING"),
    "CarpetFineClean": ("hali_yogun", "Halıda yoğun temizlik",
                        {0: "kapalı", 1: "açık"},
                        "bayrak INTENSIVE_CARPET_CLEANING>=1112"),
    "PetPartClean": ("evcil_bolge", "Evcil hayvan bölgesine özen",
                     {0: "kapalı", 1: "açık"}, "bayrak PET_FURNITURE"),
    "LessColl": ("az_carpma", "Çarpmadan kaçın", {0: "kapalı", 1: "açık"},
                 "okuma"),
    "FillinLight": ("dolgu_isigi", "Karanlıkta ışık",
                    {0: "kapalı", 1: "açık"}, "bayrak FILL_LIGHT"),
    "AutoDry": ("otomatik_kurutma", "Otomatik kurutma",
                {0: "kapalı", 1: "açık"}, "okuma"),
    "StainIdentify": ("leke_kacin", "Lekeden kaçın",
                      {0: "kapalı", 1: "açık"}, "okuma"),
    "SmartCharge": ("akilli_sarj", "Akıllı şarj", {0: "kapalı", 1: "açık"},
                    "okuma"),
    "SmartDrying": ("akilli_kurutma", "Akıllı kurutma",
                    {0: "kapalı", 1: "açık"}, "okuma"),
    "CleanType": ("paspas_turu", "Paspas türü",
                  {0: "günlük", 1: "hassas", 2: "derin"},
                  "yok MOPPING_TYPE"),
    "MopEffectSwitch": ("ozel_paspas", "Özel paspas kipi", None, "okuma"),
    "MopEffectState": ("paspas_kipi", "Paspas kipi", None, "okuma"),
    "BackWashType": ("yikama_sikligi", "Paspas yıkama sıklığı türü",
                     {1: "alana göre", 2: "süreye göre", 3: "odaya göre",
                      4: "akıllı"}, "yok SELF_CLEAN_FREQUENCY"),
    "MeticulousTwist": ("kose", "Köşelerde geniş kapsama", None,
                        "yok WIDER_CORNER_COVERAGE"),
    "HotWash": ("sicak_yikama", "Sıcak suyla yıkama", None,
                "yok HOT_WASHING"),
    "UVLight": ("uv", "UV sterilizasyon", None, "yok UV_STERILIZATION"),
    "SuperWash": ("ultra_yikama", "Ultra temiz kip", None,
                  "yok ULTRA_CLEAN_MODE"),
}


def _e(kimlik, anahtar, etiket, risk, girdi="", kanit="T"):
    siid, aiid = kimlik
    return {"siid": siid, "aiid": aiid, "anahtar": anahtar,
            "etiket": etiket, "risk": risk, "girdi": girdi, "kanit": kanit}


# Eylemler. `girdi`: "in" listesine ne konur. Risk (c) = hareket/su/ses.
EYLEMLER = [
    _e((2, 1), "baslat", "Başlat / kaldığı yerden devam", "c",
       kanit="R, T, B"),
    _e((2, 2), "duraklat", "Duraklat", "c", kanit="R, T, B"),
    _e((3, 1), "sarja_don", "Şarja dön", "c", kanit="R, T, B"),
    _e((4, 1), "ozel_baslat", "Oda / bölge / nokta temizliği", "c",
       "piid 1 = tür (18 oda, 19 bölge, 20 nokta, 21 hızlı harita); "
       "piid 10 = JSON: oda {\"selects\": [[oda, tekrar, emiş, su, 1]]}, "
       "bölge {\"areas\": [[x1, y1, x2, y2, tekrar, emiş, su]]}, "
       "nokta {\"points\": [[x, y, tekrar, emiş, su]]}",
       kanit="R (start-clean in=[10, 1]), T, B (oda: r5025b'de doğrulandı)"),
    _e((4, 2), "bitir", "Görevi bitir", "c", kanit="R, T, B"),
    _e((4, 3), "uyariyi_sil", "Uyarıyı sil", "b", kanit="T"),
    _e((4, 4), "istasyon_isi", "İstasyon işi", "c",
       "piid 10 = \"2,1\" paspas yıka, \"1,0\" yıkamayı duraklat, "
       "\"1,1\" yıkamayı sürdür, \"3,1\" kurut, \"3,0\" kurutmayı durdur, "
       "\"5,1\" istasyonu temizle, \"8,1\" toz boşaltmaya dön; \"7,1\" "
       "su boşalt (r2394a'da yok WATER_TANK_DRAINING); yazılım sürümü "
       "<= 1037 ise T girdisiz yollar",
       kanit="T; okuma (4.25 varsa)"),
    _e((4, 8), "kisayol", "Kısayol çalıştır", "c", kanit="T"),
    _e((5, 1), "re_sil", "Rahatsız etmeyin kaydını sil", "c", kanit="T"),
    _e((6, 1), "harita_iste", "Güncel haritayı iste", "a",
       "piid 2 = {\"req_type\": 1, \"frame_type\": \"I\", "
       "\"force_type\": 1}; cevap: piid 1 harita ya da piid 3 dosya adı",
       kanit="R (map-req in=[2] out=[1, 3, 5]), T, B"),
    _e((6, 2), "harita_duzenle", "Haritayı düzenle (oda adı, sanal duvar, "
       "yasak bölge, oda birleştir / böl)", "c", "piid 4 = JSON",
       kanit="R (update-map), T — yanlış girdi haritayı bozar"),
    _e((7, 1), "yerini_bildir", "Yerini bildir (sesli)", "c",
       kanit="R (position), T"),
    _e((7, 2), "ses_dene", "Deneme sesi çal", "c", kanit="R, T"),
    _e((8, 1), "zamanlama_sil", "Zamanlamayı sil", "c", "piid 3 = no",
       kanit="R, T"),
    _e((9, 1), "ana_firca_sifirla", "Ana fırça sayacını sıfırla", "c",
       kanit="R, T"),
    _e((10, 1), "yan_firca_sifirla", "Yan fırça sayacını sıfırla", "c",
       kanit="R, T"),
    _e((11, 1), "filtre_sifirla", "Filtre sayacını sıfırla", "c",
       kanit="R, T"),
    _e((15, 1), "toz_bosalt", "Tozu şimdi boşalt", "c",
       kanit="R (start-collect), T"),
    _e((16, 1), "sensor_sifirla", "Sensör sayacını sıfırla", "c",
       kanit="R, T"),
    _e((17, 1), "hazne_filtresi_sifirla", "Hazne filtresi sayacını sıfırla",
       "c", kanit="T"),
    _e((18, 1), "paspas_sifirla", "Paspas bezi sayacını sıfırla", "c",
       kanit="R, T"),
    _e((19, 1), "gumus_iyon_sifirla", "Gümüş iyon sayacını sıfırla", "c",
       kanit="R, T"),
    _e((20, 1), "deterjan_sifirla", "Deterjan sayacını sıfırla", "c",
       kanit="T"),
    _e((10001, 1), "kamera", "Kamera / canlı görüntü / uzaktan sürüş", "c",
       kanit="T; bayrak CAMERA_STREAMING — bu projede YAPILMAZ"),
]

# T DEVICE_INFO'da r2394a (r2394j/k/s ile ayni satir) yetenek bayraklari:
# ad -> bayragin gecerli oldugu en dusuk yazilim surumu (1 = hep).
YETENEK_MODELLERI = tuple("dreame.vacuum." + k for k in (
    "r2394a", "r2394j", "r2394k", "r2394s"))
YETENEKLER_R2394A = {
    "MOP_PAD_UNMOUNTING": 1, "DRAINAGE": 1, "MOPPING_AFTER_SWEEPING": 1,
    "MAX_SUCTION_POWER": 1, "OBSTACLE_IMAGE_CROP": 1, "MOP_PAD_SWING": 1,
    "AUTO_EMPTY_MODE": 1, "FLOOR_DIRECTION_CLEANING": 1,
    "MOP_PAD_SWING_PLUS": 1600, "AUTO_REWASHING": 1, "PET_FURNITURE": 1,
    "CLEANING_ROUTE": 1100, "MOPPING_SETTINGS": 1, "TASK_TYPE": 1,
    "CLEANGENIUS": 1, "INTENSIVE_CARPET_CLEANING": 1112,
    "CLEAN_CARPETS_FIRST": 1112, "WETNESS_LEVEL": 1112,
    "AUTO_RENAME_SEGMENT": 1, "FLOOR_MATERIAL": 1, "GEN5": 1,
    "FURNITURES_V2": 1, "SAVED_FURNITURES": 1, "OBSTACLES": 1,
    "WATER_CHECK": 1, "AUTO_CARPET_CLEANING": 1112,
    "SEGMENT_MOPPING_SETTINGS": 1, "MAX_SUCTION_POWER_EXTENDED": 1,
    "AUTO_RECLEANING": 1, "NEW_STATE": 1, "CAMERA_STREAMING": 1,
    "DETERGENT": 1, "WASHING_MODE": 1, "VIRTUAL_TRACKS": 1,
    "MOP_PAD_LIFTING": 1, "CARPET_CLEANSET_V2": 1112, "CARPET_ID": 1,
    "AUTO_EMPTYING": 1, "AUTO_ADD_DETERGENT": 1, "FILL_LIGHT": 1,
    "WALLS_V3": 1, "VIDEO_DURING_CLEANING": 1, "FLOOR_MATERIAL_EDIT": 1,
    "LEGACY_WARNINGS": 1,
}

# T'nin tablosundaki, yukarida tek tek anlatilmayan ozellikler (2-12,
# 15-20, 27, 28. servisler): "siid.piid AD". Dokum bunlari da okur ki
# "bu modelde var mi" belli olsun; adlar T'deki gibi Ingilizce.
# 6 (harita verisi), 13, 14, 99 (fabrika / hata ayiklama) ve 10001
# (kamera) servisleri BILEREK yok: dokum onlara hic dokunmaz.
DIGER_ADLAR = """
4.9 CLEAN_LOG_FILE_NAME 4.13 CLEAN_LOG_STATUS 4.19 NATION_MATCHED
4.24 UPLOAD_MAP 4.31 Y_CLEAN 4.32 WATER_ELECTROLYSIS 4.39 SAVE_WATER_TIPS
4.42 MAP_INDEX 4.43 MAP_NAME 4.44 CRUISE_TYPE 4.54 WATER_CHECK
4.55 DRY_STOP_REMAINDER 4.56 NUMERIC_MESSAGE_PROMPT 4.57 MESSAGE_PROMPT
4.59 PET_DETECTIVE 4.62 BACK_CLEAN_MODE 4.65 CLEANING_TIMELINE
4.67 CUSTOM_OBSTACLES 4.68 PET_VLOG_REMINDER 4.105 ONBOARD_WETNESS_LEVEL
7.3 VOICE_CHANGE_STATUS 7.6 EMPTY_STAMP 7.7 CURRENT_CITY
7.12 RESPONSE_WORD 7.15 LISTEN_LANGUAGE 7.16 LISTEN_LANGUAGE_STATUS
7.19 DISABLE_VOICE_WAKE_UP 7.20 CUSTOM_WAKE_UP 7.21 CUSTOM_WAKE_UP_WORD
7.22 CUSTOM_WAKE_UP_WORD_STATUS 7.23 COMBINE_WAKE_UP_WORD_COMMAND
8.4 SCHEDULE_CANCEL_REASON 8.5 CRUISE_SCHEDULE 8.6 PET_CRUISE_SCHEDULE
12.5 TOTAL_RUNTIME 12.6 TOTAL_CRUISE_TIME 12.7 TOTAL_CRUISE_DURATION
19.3 SILVER_ION_ADD 27.6 LDS_STATUS 27.7 AI_MAP_OPTIMIZATION_STATUS
27.8 SECOND_CLEANING_STATUS 27.9 WATER_TANK_STATUS
27.10 ADD_CLEANING_AREA_STATUS 27.11 ADD_CLEANING_AREA_RESULT
27.15 HOT_WATER_STATUS 27.17 DUST_BAG_DRYING_LEFT
27.18 DUST_BAG_DRYING_STATUS 27.19 DUST_BOX_STATUS
27.27 WASHBOARD_CLEANING_STATUS 27.56 BATTERY_CAPACITY
27.57 BATTERY_CYCLE_COUNT 28.3 AUTO_LDS_COVERAGE 28.4 LDS_STATE
28.7 HAS_CHILDREN 28.13 OBSTACLE_VIDEOS 28.18 DYNAMIC_OBSTACLE_CLEANING
28.20 PET_CARE 28.21 LOWER_HATCH_CONTROL 28.28 HAIR_COMPRESSION
28.29 SIDE_BRUSH_CARPET_ROTATE 28.38 OBSTACLE_CROSSING 28.43 VOLTAGE
28.44 DETERGENT_A 28.45 DETERGENT_B 28.46 MOP_TEMPERATURE
28.47 BATTERY_CHARGE_LEVEL 28.48 DUST_BAG_DRYING 28.49 SWEEP_DISTANCE
28.51 LOW_LYING_AREA_FREQUENCY 28.52 MOPPING_WITH_DETERGENT
28.53 PRESSURIZED_CLEANING 28.54 SCRAPER_FREQUENCY
28.58 REALTIME_PARTICLE_DETECT 28.59 IGNORE_STAIRS
28.60 LIFT_CHASSIS_ON_CARPET 28.61 RING_LIGHT_ALWAYS_ON
28.62 AUTO_CHANGE_MOP 28.63 POWER_SAVING 28.75 FLOOR_MAINTAINING
28.83 INTELLIGENT_STAIN_CLEANING 28.86 MOP_PRESSURE 28.95 AUTO_EMPTY_AREA
28.96 DEEP_CLEANING_MODE 28.97 MINIMAL_VOICE_PROMPTS
28.105 DND_DIM_LIGHTS 28.106 STAIN_RECOGNITION 28.142 EDGE_CORNER_CLEANING
"""

# Tek istekte tek basina (buyuk) okunmasi gerekenler (T BULK_PROPERTIES).
BUYUK = {(8, 2), (8, 5), (8, 6), (4, 50), (4, 48), (5, 4), (4, 22), (3, 3),
         (7, 22), (4, 65), (4, 67)}
# Dokumun HIC dokunmadigi servisler (bkz. DIGER_ADLAR aciklamasi).
YASAK_SERVISLER = (13, 14, 99, 10001)

# --- gercek cihaz dokumu: "bu modelde VAR" (kod 0) cikan ozellikler ---
# Kaynak: `python -m ev.arac.dreame_dokum`, gercek bir L20 Ultra, salt
# okuma, yazilim 4.3.9_1639: 194 soruldu, 114 var, 80 yok.
# Surucu (dreame.py) gelismis eylemleri YALNIZ burada modeli olan supurgeye
# sunar ve yalniz burada gecen ozellikleri okur / yazar (testi var). Surucu
# calisirken dokum dosyasini OKUMAZ; yeni model = dokumu al, satir ekle.
# Eylem kimlikleri (aiid) dokumle dogrulanamaz (okunamazlar): onlar T / B / R.
_DOKUM_R2394A = """
2.1 2.2 2.3 2.6 2.8 3.1 3.2 3.3 4.1 4.2 4.3 4.4 4.5 4.6 4.7 4.11 4.12 4.14
4.16 4.17 4.18 4.19 4.20 4.21 4.22 4.23 4.24 4.25 4.26 4.27 4.28 4.29 4.30
4.31 4.33 4.34 4.35 4.36 4.37 4.38 4.39 4.40 4.41 4.45 4.46 4.47 4.48 4.49
4.50 4.51 4.52 4.53 4.55 4.56 4.57 4.58 4.60 4.61 4.62 4.63 4.64 4.83 5.1
5.2 5.3 5.4 6.7 6.8 7.1 7.2 7.3 7.5 7.6 7.7 7.10 7.12 8.1 8.2 8.4 8.5 9.1
9.2 10.1 10.2 11.1 11.2 12.1 12.2 12.3 12.4 12.5 12.6 15.1 15.2 15.3 15.5
16.1 16.2 18.1 18.2 19.1 19.2 19.3 20.1 20.2 27.1 27.2 27.3 27.4 27.5 27.7
27.8 28.1 28.2
"""
# 4.50 (otomatik ayarlar) JSON'unda ayni dokumde gorulen anahtarlar:
_DOKUM_R2394A_AYARLAR = """
RobotCarpetPressEnable StainIdentify BackWashType CleanType
MopScalableVersion SuperWash SmartAutoMop MeticulousTwist SuctionMax
MaterialDirectionClean MonitorPromptLevel MopEffectState MonitorHumanFollow
MopEffectSwitch CleanRoute MopFullyScalable LacuneMopScalable SmartDrying
SmartHost MopScalable PetPartClean DetergentNote HotWash AutoDry
CarpetOnlyClean CarpetFineClean SmartCharge MopScalable2 LessColl FillinLight
UVLight SmartAutoWash FluctuationConfirmResult FluctuationTestResult
"""
# model -> {"ozellikler": {(siid, piid)}, "ayarlar": {4.50 anahtari},
#           "yazilim": dokumdeki yazilim surumu}
DOKUMDE_VAR = {
    "dreame.vacuum.r2394a": {
        "ozellikler": frozenset(
            tuple(int(p) for p in k.split("."))
            for k in _DOKUM_R2394A.split()),
        "ayarlar": frozenset(_DOKUM_R2394A_AYARLAR.split()),
        "yazilim": "4.3.9_1639"},
}


def diger_ozellikler():
    """DIGER_ADLAR -> [{"siid", "piid", "anahtar"}] (dokum: yalniz tur)."""
    parcalar = DIGER_ADLAR.split()
    sonuc = []
    for kimlik, ad in zip(parcalar[::2], parcalar[1::2]):
        siid, piid = kimlik.split(".")
        sonuc.append({"siid": int(siid), "piid": int(piid), "anahtar": ad,
                      "etiket": None, "erisim": "?", "risk": None,
                      "dokum": "tur", "degerler": None, "kanit": "T"})
    return sonuc


def dokum_listesi():
    """Dokumde okunacak butun ozellikler (once anlatilanlar)."""
    return list(OZELLIKLER) + diger_ozellikler()


def deger_metni(ozellik, deger):
    """Degerin Turkce karsiligi (listesi varsa ve deger oradaysa)."""
    tablo = DEGERLER.get(ozellik.get("degerler") or "")
    if tablo and not isinstance(deger, bool) and deger in tablo:
        return tablo[deger]
    return None
