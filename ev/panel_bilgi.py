"""Panel icin eylem bilgisi: bir eylem kartta NASIL cizilir.

surucu.eylem_listesi() yalniz "ad + deger ister mi" der; kart icin bu az
(parlaklik surgu mu, 1-100 mu?). Bu dosya eylem ADINA bakarak cizim bilgisi
ekler; cihaza/markaya ozel bilgi panel.html'e gomulmez. Sonuc /cihazlar
yanitinda her cihazin `panel` anahtarina konur — `eylemler` listesi oldugu
gibi kalir (ses servisi onu okuyor).

Her eylem icin sozluk:
  etiket   dugmede/baslikta yazan Turkce ad
  tip      "dugme"   degersiz dugme
           "aralik"  surgu (en_az, en_cok, ops. adim, birim)
           "renk"    renk secici; deger "#rrggbb"
           "metin"   yazi kutusu (+ varsa `oneriler` hazir dugmeleri)
           "secenek" yalniz `oneriler` dugmeleri
           "durum"   dugme degil; kart durumu bununla okur
  grup     "guc" (ac/kapat satiri) | "ana" | "diger" (katlanir bolum)
  sira     kart ici siralama (kucuk once)
  oneriler [{"etiket", "deger"}]
  durum_alani  surgu/renk hangi durum() alanini gosterir (yoksa eylem adi)
  rutin    False: yalniz cihaz yapraginin eylemi; rutin adimi olarak
           sunulmaz ve kaydedilmez (orn. supurgenin "isi bitir"i)
  yalniz_mod  ayar yalniz cihaz bu moddayken gecerli (orn. temizleyicinin
           fan hizi -> "elle"): yaprak onu yalniz o modda gosterir

Isik eylemlerinin ortak anlami (deger bicimleri, kapali isigi acma) ev/isik.py
basliginda; her isik surucusu kendi gercek araligini (Kelvin, en dusuk
parlaklik) EYLEM_BILGI ile bildirir.

Yeni surucu eylemi bu tabloda yoksa da kartta gorunur: degersizse dugme,
deger istiyorsa yazi kutusu. Surucu kendi eylemini tanitmak isterse sinifa
`EYLEM_BILGI = {"eylem_adi": {...}}` koyar; tablodaki varsayilani alan alan
ezer (surucu.py'ye dokunmadan: eylem_listesi yalniz metotlari sayar).
"""

# Sira = tablodaki yer. Ayni adli eylem her markada ayni anlami tasir.
_TABLO = [
    ("ac", {"etiket": "Aç", "grup": "guc"}),
    ("kapat", {"etiket": "Kapat", "grup": "guc"}),
    ("durum", {"etiket": "Durum", "tip": "durum"}),
    # isik
    ("parlaklik", {"etiket": "Parlaklık", "tip": "aralik",
                   "en_az": 1, "en_cok": 100, "birim": "%"}),
    # `oneriler` = hazir secimler: panel once bunlari (tek dokunus) gosterir,
    # surgu / serbest renk secici ikinci planda kalir.
    ("renk_sicakligi", {"etiket": "Beyaz tonu", "tip": "aralik",
                        "en_az": 2700, "en_cok": 6500, "adim": 100,
                        "birim": "K",
                        "oneriler": [("Sıcak beyaz", 2700), ("Doğal beyaz", 4000),
                                     ("Soğuk beyaz", 6500)]}),
    ("renk", {"etiket": "Renk", "tip": "renk",
              "oneriler": [("Kırmızı", "#ff0000"), ("Turuncu", "#ff8000"),
                           ("Sarı", "#ffff00"), ("Yeşil", "#00ff00"),
                           ("Turkuaz", "#00ffcc"), ("Mavi", "#0000ff"),
                           ("Mor", "#8000ff"), ("Pembe", "#ff3399")]}),
    # sesli "kıs"/"parlat" icin var; kartta surgu oldugundan katlanir bolumde
    ("parlaklik_kis", {"etiket": "Kıs", "grup": "diger"}),
    ("parlaklik_yukselt", {"etiket": "Parlat", "grup": "diger"}),
    # ses
    ("ses_kis", {"etiket": "Ses −"}),
    ("ses_yukselt", {"etiket": "Ses +"}),
    ("sessiz", {"etiket": "Sessize al"}),
    ("sesi_ac", {"etiket": "Sessizi kaldır"}),
    ("ses", {"etiket": "Ses", "tip": "aralik", "en_az": 0, "en_cok": 100}),
    # tv
    ("uygulama", {"etiket": "Uygulama", "tip": "metin",
                  "oneriler": ["Netflix", "YouTube", "Prime Video",
                               "Disney+"]}),
    # klima / temizleyici / kahve
    ("sicaklik_ayarla", {"etiket": "Sıcaklık", "tip": "aralik",
                         "en_az": 16, "en_cok": 30, "birim": "°C"}),
    ("mod", {"etiket": "Mod", "tip": "metin"}),
    ("kahve_yap", {"etiket": "Kahve yap"}),
    # tv — seyrek kullanilanlar katlanir bolumde
    ("oynat", {"etiket": "Oynat", "grup": "diger"}),
    ("duraklat", {"etiket": "Duraklat", "grup": "diger"}),
    ("durdur", {"etiket": "Durdur", "grup": "diger"}),
    ("tus", {"etiket": "Kumanda", "tip": "secenek", "grup": "diger",
             "oneriler": [("▲", "yukari"), ("▼", "asagi"), ("◀", "sol"),
                          ("▶", "sag"), ("Tamam", "tamam"), ("Geri", "geri"),
                          ("Ana ekran", "anaekran")]}),
    ("kaynak", {"etiket": "Kaynak", "tip": "metin", "grup": "diger",
                "oneriler": ["HDMI 1", "HDMI 2", "HDMI 3"]}),
    ("bildirim", {"etiket": "Ekrana yazı", "tip": "metin", "grup": "diger"}),
    # robot supurge (duraklat/durdur yukarida; surucu one alir)
    ("supur", {"etiket": "Başlat"}),
    ("sarja_gonder", {"etiket": "Şarja gönder"}),
]
VARSAYILAN = {ad: dict(bilgi, sira=(i + 1) * 10)
              for i, (ad, bilgi) in enumerate(_TABLO)}
BILINMEYEN_SIRA = 500

# Kart durumu kac saniyede bir sorulur. Bulut suruculeri hiz sinirli API'lere
# gider; yerel cihazlar sik sorulabilir.
YOKLAMA_SN = 8
# Her yoklamada yeni sifreli baglanti acan / tek baglanti kabul eden cihazlar
# seyrek yoklanir.
YAVAS_SURUCULER = {"smartthings": 60,
                   "samsung_klima": 30, "cast": 15,
                   "xiaomi_kamera": 30,     # ayarlar Xiaomi bulutundan
                   # robot supurge: bulut yolunda (Dreamehome) her soru
                   # Dreame sunucusuna gider; durumu da yavas degisir
                   "dreame": 60}


def yoklama_sn(cihaz):
    return YAVAS_SURUCULER.get(cihaz.get("surucu"), YOKLAMA_SN)


# --- cihaz simgesi ---
# Sayfa cihazin simgesini ADIYLA alir (panel.html'deki IK tablosu; her ad
# orada cizilir — testi var). Sira: kayittaki "simge" -> modelin tablosu ->
# surucunun tablosu -> yoksa hic (sayfa turden secer). Lambanin bicimi
# surucuden okunamaz (WiZ ampulu bir lambaderin icinde): asil yol kayit
# alani. Model sayfaya hic gitmez; yalniz simgenin adi gider.
SIMGELER = frozenset({
    "abajur", "lambader", "masalamba", "iris", "ampul",
    "tv", "soundbar", "oyun", "klima",
    "temizleyici", "temizleyici_kule", "temizleyici_kompakt",
    "supurge", "kahve_makinesi", "kamera_ic", "priz", "cihaz"})
SIMGE_MODEL = {
    # Xiaomi hava temizleyiciler: uzun kule (4 / 4 Pro / Elite) ...
    "zhimi.airp.meb1": "temizleyici_kule",
    "xiaomi.airp.meb1": "temizleyici_kule",
    "zhimi.airp.meb2": "temizleyici_kule",
    "xiaomi.airp.meb2": "temizleyici_kule",
    "zhimi.airp.mb5": "temizleyici_kule",
    "zhimi.airp.vb4": "temizleyici_kule",
    # ... ve kisa silindir (4 Lite / 4 Compact)
    "zhimi.airp.rmb1": "temizleyici_kompakt",
    "xiaomi.airp.cpa4": "temizleyici_kompakt",
    "chuangmi.camera.061a03": "kamera_ic",
}
SIMGE_SURUCU = {
    "dreame": "supurge",
    "homeconnect_yerel": "kahve_makinesi",
    "webos": "tv",
    "cast": "soundbar",
    "samsung_klima": "klima",
    "xiaomi_kamera": "kamera_ic",
}


def simge(cihaz):
    """Cihazin simge adi ya da None. Taninmayan kayit degeri yok sayilir."""
    kendi = cihaz.get("simge")
    if isinstance(kendi, str) and kendi.strip() in SIMGELER:
        return kendi.strip()
    model = cihaz.get("model")
    if isinstance(model, str) and model in SIMGE_MODEL:
        return SIMGE_MODEL[model]
    surucu_adi = cihaz.get("surucu")
    return SIMGE_SURUCU.get(surucu_adi) if isinstance(surucu_adi, str) else None


def _oneriler(liste):
    """["Netflix"] ya da [("▲", "yukari")] -> [{"etiket", "deger"}]."""
    sonuc = []
    for o in liste or []:
        if isinstance(o, dict):
            sonuc.append({"etiket": str(o.get("etiket", o.get("deger"))),
                          "deger": o.get("deger")})
        elif isinstance(o, (list, tuple)) and len(o) == 2:
            sonuc.append({"etiket": str(o[0]), "deger": o[1]})
        else:
            sonuc.append({"etiket": str(o), "deger": o})
    return sonuc


def eylem_bilgisi(nesne, eylemler):
    """{eylem adi: cizim bilgisi} — eylem_listesi() ciktisindaki her eylem
    icin bir kayit; tabloda olmayanlar genel dugme/yazi kutusu olur."""
    ozel = getattr(nesne, "EYLEM_BILGI", None)
    if not isinstance(ozel, dict):
        ozel = {}
    sonuc = {}
    for e in eylemler:
        ad = e["ad"]
        bilgi = {"etiket": ad.replace("_", " ").capitalize(),
                 "tip": "metin" if e.get("deger") else "dugme",
                 "grup": "ana", "sira": BILINMEYEN_SIRA}
        bilgi.update(VARSAYILAN.get(ad, {}))
        if isinstance(ozel.get(ad), dict):
            bilgi.update(ozel[ad])
        if "oneriler" in bilgi:
            bilgi["oneriler"] = _oneriler(bilgi["oneriler"])
        sonuc[ad] = bilgi
    return sonuc


def cihaz_paneli(cihaz, nesne, eylemler):
    return {"yoklama_sn": yoklama_sn(cihaz),
            "eylemler": eylem_bilgisi(nesne, eylemler)}
