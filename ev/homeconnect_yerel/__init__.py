"""Home Connect YEREL baglanti — Siemens kahve makinesi, bulutsuz, HA'siz.

Makineye ev aginda TLS-PSK uzerinden websocket ile baglanir, el sikisir,
butun degerleri ve canli bildirimleri okur (faz 1). Yazma kod kuralidir:
giden her mesaj tek bir kapidan (oturum._yaz) gecer; faz 1 salt-okuma
listesinde (oturum.salt_okuma_denetimi) ya da oturuma YazmaIzni verildiyse
yazma.py'nin dar izin listesinde (guc, icecek baslatma, o icecegin
secenekleri; faz 2) olmayan her sey daha tek bayt yazilmadan YazmaYasak
firlatir. YazmaIzni verilmeyen oturum (dokum araci) kesin salt okumadir.

Dosyalar:
  websoket.py  RFC 6455 websocket istemcisi + TLS-PSK baglantisi (stdlib)
  oturum.py    el sikisma, istek/yanit eslestirme, NOTIFY akisi, ping,
               yeniden baglanma, tek yazma kapisi
  profil.py    profil zip'i (homeconnect-profile-downloader ciktisi):
               anahtar + DeviceDescription / FeatureMapping ayristirma
  yazma.py     faz 2 yazma izin listesi (profilden turetilir)
  kahve.py     kullanicinin dili <-> profil (saf hesap, cihaza gitmez)
Araclar: ev/arac/kahve_dokum.py (salt-okuma dokum), ev/arac/kahve_dene.py
(elle deneme). Surucu: ev/suruculer/kahve_yerel.py.

Neden ev/suruculer/ altinda degil: ev.surucu._suruculer_yukle() o
dizindeki her modulu sunucu acilisinda import eder. Bu paket bir surucu
degil, protokol katmani; faz 2'nin surucusu (ev/suruculer/ altinda,
@kaydet ile) bunu import edecek. Paketin import'u yan etkisizdir.

Kaynaklar (protokol bilgisi; kod kopyalanmadi, hepsi burada yeniden
yazildi):
  * hcpy2-0/hcpy (MIT): HCSocket.py, HCDevice.py, HCxml2json.py,
    hc-login.py — el sikisma sirasi, mesaj bicimi, XML ayristirma.
  * chris-mc1/homeconnect_websocket (lisans dosyasi yok -> yalniz fikir):
    session.py, message.py, hc_socket.py, description_parser.py,
    const.py (hata kodlarinin ve icerik turlerinin SAYILARI; adlari ve
    aciklamalari bizim — oturum.HATA_KODLARI, profil.ICERIK_TURLERI),
    doc/Home_Connect_Protocol.md,
    issue #108 (eksik "]" li JSON).
  * hcpy issue #283/#284 (Origin basligi yukseltmeyi sessizce dusurur),
    #244 (~48 saatte sessiz olen baglanti, asili kalan yeniden baglanma).
  * bruestel/homeconnect-profile-downloader 1.0.2 main.js: zip icindeki
    <haId>.json alanlari (key, iv, connectionType, *FileName).

Gercek makine (tek makine, Siemens EQ.700 TQ703R07): TLS 1.2
ECDHE-PSK-CHACHA20-POLY1305, istemci kimligi None, Origin'siz
`GET /homeconnect` -> 101, ilk mesaj POST /ei/initialValues surum 2; profil
zip'inin JSON alanlari profil.py basligindakiyle ayni cikti. Sonra
kahve_dokum ile el sikismanin tamami, butun degerlerin okunmasi ve bekleme
modunda dokum; servis surucusuyle durum ve favorilerin okunmasi da o
makinede calisti. Yalniz sahte makineyle (ev/tests/hc_sahte.py) denenenler:
butun yazmalar (acma, icecek, favori, kapatma, secenekler) ve bir icecek
hazirlanirken gelen bildirim (NOTIFY) akisi.
"""
