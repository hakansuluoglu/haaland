"""Philips Hue koprusuyle bir kerelik eslestirme.

Kullanim (depo kokunden):
    python -m ev.arac.hue_esle
    python -m ev.arac.hue_esle --adres 192.168.1.X

🧑 Koprunun yaninda ol: arac "dugmeye bas" deyince koprunun ustundeki buyuk
yuvarlak dugmeye bir kez bas (30 saniye bekler). Sonra:
  - uygulama anahtari ev/gizli.json'a (hue_anahtar) yazilir — ekrana ASLA
    yazilmaz; dosya yalniz sahibince okunur (kip 600),
  - bulunan isiklar ve odalar ev/cihazlar.json'a eklenecek TASLAK olarak
    basilir. cihazlar.json'a otomatik yazilmaz: adlari/odalari kullanici
    gozden gecirir (kesfet.py ile ayni kural).
Yeniden kosmak zararsiz: anahtar gecerliyse dugme istemez, yalniz henuz
kayitli olmayan isiklari listeler.

--adres verilmezse kopru agda aranir (kesfet.hue_tara). Sertifika
dogrulanamazsa arac DURUR; --tls-dogrulamasiz bilerek secilen kacistir
(ayrinti: ev/suruculer/hue.py basligi).

⚠️ Gercek kopruyle denenmedi; eslestirme istegi (POST /api, "devicetype")
ve 101 "dugmeye basilmadi" hatasi aiohue kaynagindan dogrulandi.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

from ev import arac, kayit
from ev.arac import kesfet
from ev.suruculer import hue

SURE_SN = 30
ARALIK_SN = 2
ANAHTAR_ADI = hue.VARSAYILAN_ANAHTAR_ADI
# Hue uygulamasinda "bagli uygulamalar" listesinde boyle gorunur:
# "<uygulama>#<cihaz>".
CIHAZ_TIPI = "ev_kontrol#haaland"
DUGME_BASILMADI = 101  # koprunun "link button not pressed" hata turu
KOMUT = arac.komut("hue_esle")
# Isigin Hue'daki bicimi (metadata.archetype) -> panel simgesi (ev/panel_bilgi
# SIMGELER). Yalniz dogrulanan degerler; taninmayan arketipte "simge" yazilmaz,
# panel turden secer.
HUE_ARKETIP_SIMGE = {"hue_iris": "iris"}

_TR_INDIR = str.maketrans("İIÇĞÖŞÜ", "iıçğöşü")
_TR_DUZ = str.maketrans("ıçğöşü", "icgosu")


class DugmeBasilmadi(RuntimeError):
    """Sure doldu, koprunun dugmesine basilmadi."""


def _kucuk(metin):
    return str(metin).translate(_TR_INDIR).lower()


def kimlik_uret(ad):
    """Gorunen addan cihazlar.json kimligi: "Koltuk lambası" ->
    "koltuk_lambasi" (yalniz a-z, 0-9, alt cizgi)."""
    duz = _kucuk(ad).translate(_TR_DUZ)
    parcalar = "".join(h if h.isascii() and h.isalnum() else " "
                       for h in duz).split()
    return "_".join(parcalar)


def _oda_adi(hue_oda_adi):
    """Hue oda adindan kayittaki `oda`: ilk kelime, kucuk harf ("Yatak
    odası" -> "yatak"); sesli komut odayi tek kelimeyle eslestiriyor."""
    kelimeler = _kucuk(hue_oda_adi or "").split()
    return kelimeler[0] if kelimeler else "DOLDUR"


# --- gizli.json ---

def gizli_oku(gizli_dosya):
    """gizli.json icerigi ({} yoksa); bozuksa ValueError."""
    dosya = Path(gizli_dosya)
    if not dosya.exists():
        return {}
    gizli = json.loads(dosya.read_text(encoding="utf-8"))
    if not isinstance(gizli, dict):
        raise ValueError("gizli.json bir sozluk olmali")
    return gizli


def gizli_yaz(anahtar, gizli_dosya=None, ad=ANAHTAR_ADI):
    """Anahtari gizli.json'a isler; diger degerlere dokunmaz.

    Atomik: once yalniz sahibin okuyabildigi (600) gecici dosyaya yazilir,
    sonra yerine tasinir — yarida kalirsa eski dosya saglam kalir, anahtar
    hicbir an herkese acik bir dosyada durmaz. Sembolik bag ise HEDEFI
    guncellenir (ornegin bir git worktree'sindeki gizli.json ana
    kopyadakine bagliysa).
    """
    hedef = Path(gizli_dosya or kayit.GIZLI_DOSYA).resolve()
    gizli = gizli_oku(hedef)
    gizli[ad] = anahtar
    gecici = hedef.with_name(hedef.name + ".yeni")  # .gitignore'da
    if gecici.exists() or gecici.is_symlink():
        gecici.unlink()  # eski artigin kipini/bagini devralma
    fd = os.open(str(gecici), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(gizli, indent=2, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(str(gecici), str(hedef))
    except BaseException:
        if gecici.exists():
            gecici.unlink()
        raise


# --- kopru ile konusma ---

def anahtar_iste(adres, kopru_kimligi=None, dogrula=True, bekle=time.sleep,
                 saat=time.monotonic, sure_sn=SURE_SN, aralik_sn=ARALIK_SN):
    """Dugmeye basilana kadar kopruden anahtar ister; anahtari dondurur.

    Dugmeye basilmadiysa kopru 101 hatasi verir: aralikla yeniden sorulur,
    sure dolunca DugmeBasilmadi. Baska her hata hemen HueHatasi olur.
    """
    bitis = saat() + sure_sn
    while True:
        kod, yanit = hue.http_istek(
            adres, "POST", "/api", govde={"devicetype": CIHAZ_TIPI},
            kopru_kimligi=kopru_kimligi, dogrula=dogrula)
        ilk = yanit[0] if isinstance(yanit, list) and yanit else None
        if not isinstance(ilk, dict):
            raise hue.HueHatasi(
                "kopru eslestirme istegine anlasilmayan bir yanit verdi "
                "(HTTP %d)" % kod)
        if "success" in ilk:
            anahtar = (ilk["success"] or {}).get("username")
            if not anahtar:
                raise hue.HueHatasi("kopru anahtar vermedi (HTTP %d)" % kod)
            return anahtar
        hata = ilk.get("error") or {}
        if hata.get("type") != DUGME_BASILMADI:
            raise hue.HueHatasi("kopru eslestirmeyi reddetti: %s"
                                % hata.get("description", "aciklama yok"))
        if saat() >= bitis:
            raise DugmeBasilmadi()
        bekle(aralik_sn)


def envanter(adres, anahtar, kopru_kimligi=None, dogrula=True):
    """Koprudeki isiklar ve oda/bolge gruplari:
    {"isiklar": [{"hue_id", "ad", "oda", "arketip"}], "gruplar": [{"hue_id",
    "ad", "oda"}]} — oda: Hue'daki oda adi ya da None; arketip: isigin Hue
    uygulamasindaki bicimi ("hue_iris" ...) ya da None."""
    def liste(tur):
        return hue.clip_istek(adres, anahtar, "GET", hue.kaynak_yolu(tur),
                              kopru_kimligi=kopru_kimligi, dogrula=dogrula)

    def ad(kaynak):
        return (kaynak.get("metadata") or {}).get("name") or ""

    isiklar, odalar, bolgeler = liste("light"), liste("room"), liste("zone")
    # isik -> sahibi cihaz -> o cihazi barindiran oda
    cihaz_odasi = {cocuk.get("rid"): ad(oda)
                   for oda in odalar for cocuk in oda.get("children") or []}
    sonuc = {"isiklar": [], "gruplar": []}
    for isik in isiklar:
        sahip = (isik.get("owner") or {}).get("rid")
        arketip = (isik.get("metadata") or {}).get("archetype")
        sonuc["isiklar"].append({"hue_id": isik.get("id"), "ad": ad(isik),
                                 "oda": cihaz_odasi.get(sahip),
                                 "arketip": arketip if isinstance(arketip, str)
                                 else None})
    for grup, oda_mi in ([(o, True) for o in odalar]
                         + [(b, False) for b in bolgeler]):
        # odanin/bolgenin tum isiklarini yoneten kaynak: grouped_light
        for hizmet in grup.get("services") or []:
            if hizmet.get("rtype") == "grouped_light":
                sonuc["gruplar"].append({
                    "hue_id": hizmet.get("rid"), "ad": ad(grup),
                    "oda": ad(grup) if oda_mi else None})
                break
    return sonuc


def taslaklar(adres, kopru_kimligi, env, dogrula=True, kayitli=None):
    """envanter -> cihazlar.json'a eklenecek {kimlik: kayit} taslagi.

    kayitli: mevcut cihazlar.json icerigi; orada hue_id'si bulunan kaynak
    yeniden onerilmez, kimlikler mevcutlarla cakismaz (yapistirilan taslak
    var olan bir cihazi sessizce ezmesin).
    """
    kayitli = kayitli or {}
    kayitli_idler = {c.get("hue_id") for c in kayitli.values()
                     if isinstance(c, dict) and c.get("surucu") == "hue"}
    sonuc = {}

    def ekle(kimlik, ad, oda, tur, hue_id, simge=None):
        if not hue_id or hue_id in kayitli_idler:
            return
        kimlik, sayi = kimlik or "hue_isik", 1
        aday = kimlik
        while aday in sonuc or aday in kayitli:
            sayi += 1
            aday = "%s_%d" % (kimlik, sayi)
        sonuc[aday] = {"ad": ad, "takma_adlar": [], "oda": _oda_adi(oda),
                       "tur": "isik", "surucu": "hue", "adres": adres,
                       "kopru_kimligi": kopru_kimligi, "hue_tur": tur,
                       "hue_id": hue_id}
        if simge:
            sonuc[aday]["simge"] = simge
        if not dogrula:
            sonuc[aday]["tls_dogrulama"] = False

    for isik in env["isiklar"]:
        ekle("hue_" + kimlik_uret(isik["ad"]), isik["ad"] or "Hue ışığı",
             isik["oda"], "light", isik["hue_id"],
             HUE_ARKETIP_SIMGE.get(isik.get("arketip")))
    for grup in env["gruplar"]:
        ekle("hue_%s_isiklari" % kimlik_uret(grup["ad"]),
             "%s ışıkları" % (grup["ad"] or "Hue"), grup["oda"],
             "grouped_light", grup["hue_id"])
    return sonuc


# --- akis ---

def _kopruyu_bul(adres, yaz):
    """Kopru bilgisi (kesfet.hue_yokla sozlugu) ya da None (mesaj basilir)."""
    if adres:
        bilgi = kesfet.hue_yokla(adres)
        if not bilgi:
            yaz("%s adresinde Hue köprüsü yok. Adresi kontrol et." % adres)
        return bilgi
    yaz("Hue köprüsü aranıyor...")
    bulunan = kesfet.hue_tara()
    if len(bulunan) == 1:
        return bulunan[0]
    if not bulunan:
        yaz("Köprüyü kendim bulamadım. Köprünün adresini (IP) vererek "
            "yeniden dene:")
        yaz("  %s --adres 192.168.1.X" % KOMUT)
        yaz("(Adres, telefondaki Hue uygulamasının köprü ayarlarında yazar.)")
        return None
    yaz("Birden fazla köprü buldum. Hangisi olduğunu adresiyle söyle:")
    for b in bulunan:
        yaz("  %s --adres %s" % (KOMUT, b["adres"]))
    return None


def _tls_durdu(yaz, ayrinti):
    yaz("Köprüyü buldum ama güvenli bağlantıyı doğrulayamadım; bu yüzden "
        "durdum.")
    yaz("Teknik ayrıntı (yardımcına göster): %s" % ayrinti)
    yaz("Bilerek doğrulamasız devam etmek için komuta --tls-dogrulamasiz "
        "ekle.")
    return 1


def _ekrana(satir):
    # flush: cikti bir boruya/dosyaya gidiyorsa da "dugmeye bas" satiri
    # 30 saniyelik beklemeden ONCE gorunsun.
    print(satir, flush=True)


def calistir(adres=None, dogrula=True, gizli_dosya=None, cihaz_dosya=None,
             bekle=time.sleep, saat=time.monotonic, yaz=_ekrana):
    """Tum akis; cikis kodu doner (0 = tamam). Anahtari asla `yaz`a vermez."""
    gizli_dosya = Path(gizli_dosya or kayit.GIZLI_DOSYA)
    cihaz_dosya = Path(cihaz_dosya or kayit.CIHAZ_DOSYA)
    anahtar = None
    try:
        # Dosya sorunu dugmeden ONCE yakalanir: anahtar alinip yazilamazsa
        # kopruye bos yere bir uygulama kaydi acilmis olur.
        try:
            gizli = gizli_oku(gizli_dosya)
            kayitli = (json.loads(cihaz_dosya.read_text(encoding="utf-8"))
                       if cihaz_dosya.exists() else {})
        except ValueError:
            yaz("ev/gizli.json ya da ev/cihazlar.json bozuk görünüyor "
                "(geçerli JSON değil). Önce onu düzeltmek gerek.")
            return 1

        kopru = _kopruyu_bul(adres, yaz)
        if not kopru:
            return 1
        adres, kimlik = kopru["adres"], kopru["kopru_kimligi"]
        yaz("Köprü bulundu: %s (%s)." % (adres, kopru.get("model") or "Hue"))
        if not dogrula:
            yaz("Uyarı: sertifika doğrulaması kapalı (--tls-dogrulamasiz); "
                "karşı tarafın gerçekten köprü olduğu sınanmıyor.")
        elif kopru.get("tls_sorunu"):
            return _tls_durdu(yaz, kopru["tls_sorunu"])
        # Kopru kimligi denetimi de dugmeden once sinansin (yoklama yalniz
        # sertifika zincirine bakti).
        hue.http_istek(adres, "GET", kesfet.HUE_AYAR_YOLU,
                       kopru_kimligi=kimlik, dogrula=dogrula)

        env = None
        anahtar = gizli.get(ANAHTAR_ADI)
        if anahtar:
            try:
                env = envanter(adres, anahtar, kimlik, dogrula)
                yaz("Bu köprüyle zaten eşleşmişsin; düğmeye basmana gerek "
                    "yok.")
            except hue.HueYetkiHatasi:
                anahtar = None
                yaz("Kayıtlı anahtar artık geçerli değil; yeniden "
                    "eşleştiriyorum.")
        if not anahtar:
            yaz("Şimdi köprünün üstündeki büyük yuvarlak düğmeye bir kez "
                "bas.")
            yaz("%d saniye bekliyorum..." % SURE_SN)
            try:
                anahtar = anahtar_iste(adres, kimlik, dogrula, bekle, saat)
            except DugmeBasilmadi:
                yaz("Süre doldu: düğmeye basıldığını görmedim. Komutu "
                    "yeniden çalıştır ve %d saniye içinde düğmeye bas."
                    % SURE_SN)
                return 1
            try:
                gizli_yaz(anahtar, gizli_dosya)
            except OSError as hata:
                # "kopruye ulasamadim" demek yaniltir: sorun bu makinedeki
                # dosyada. Anahtar ekrana yazilmadigi icin kurtarilamaz.
                yaz("Köprü anahtarı verdi ama ev/gizli.json dosyasına "
                    "yazamadım, anahtar kayboldu.")
                yaz("Dosya sorununu giderip komutu yeniden çalıştır ve "
                    "düğmeye yeniden bas.")
                yaz("Teknik ayrıntı: %s: %s"
                    % (type(hata).__name__, _maskele(hata, anahtar)))
                return 1
            yaz("Tamam, eşleşti. Anahtar ev/gizli.json dosyasına kaydedildi "
                "(ekrana yazılmaz).")
            env = envanter(adres, anahtar, kimlik, dogrula)

        taslak = taslaklar(adres, kimlik, env, dogrula, kayitli)
        yaz("%d ışık ve %d oda/grup bulundu."
            % (len(env["isiklar"]), len(env["gruplar"])))
        if not taslak:
            yaz("Hepsi ev/cihazlar.json'da zaten kayıtlı; eklenecek yeni "
                "bir şey yok.")
            return 0
        yaz("Aşağıdaki %d kaydı ev/cihazlar.json dosyasına ekle. \"ad\", "
            "\"takma_adlar\" ve \"oda\" alanlarını kendi söyleyişine göre "
            "düzelt:" % len(taslak))
        yaz(json.dumps(taslak, indent=2, ensure_ascii=False))
        yaz("Not: \"... ışıkları\" kayıtları bir odanın tüm ışıklarını "
            "birlikte yönetir; istemediğin kaydı ekleme.")
        return 0
    except hue.HueSertifikaHatasi as hata:
        return _tls_durdu(yaz, _maskele(hata, anahtar))
    except hue.HueHatasi as hata:
        yaz("Olmadı: %s" % _maskele(hata, anahtar))
        return 1
    except OSError as hata:
        yaz("Köprüye ulaşamadım%s. Köprü fişte ve ağa bağlı mı? Adres "
            "doğru mu?" % (" (%s)" % adres if adres else ""))
        yaz("Teknik ayrıntı: %s: %s"
            % (type(hata).__name__, _maskele(hata, anahtar)))
        return 1


def _maskele(hata, anahtar):
    """Hata metni; icinde anahtar gecerse yildizlanir (son savunma hatti)."""
    metin = str(hata)
    return metin.replace(anahtar, "***") if anahtar else metin


def main(argv=None):
    ayristirici = argparse.ArgumentParser(
        description="Philips Hue köprüsüyle bir kerelik eşleştirme.")
    ayristirici.add_argument(
        "--adres", metavar="IP",
        help="köprünün adresi (verilmezse ağda aranır)")
    ayristirici.add_argument(
        "--tls-dogrulamasiz", action="store_true",
        help="sertifika doğrulanamıyorsa bilerek doğrulamasız devam et")
    args = ayristirici.parse_args(argv)
    return calistir(adres=args.adres, dogrula=not args.tls_dogrulamasiz)


if __name__ == "__main__":
    sys.exit(main())
