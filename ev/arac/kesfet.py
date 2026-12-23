"""Ag kesfi + HA'dan ice aktarma.

Kullanim (depo kokunden):
  python -m ev.arac.kesfet                # isiklar + Hue + Cast
  python -m ev.arac.kesfet --hue-adres IP # Hue koprusu mu
  python -m ev.arac.kesfet --cast-adres IP # Cast alicisi mi
  python -m ev.arac.kesfet --ha-yedek D   # HA yedegini suz
  python -m ev.arac.kesfet --smartthings  # ST cihaz listesi

Cikti cihazlar.json'a YAPISTIRILABILIR taslaklardir; otomatik yazma yok —
kullanici gozle onaylayip elle yapistirir (yanlis kayit sessizce girmesin).

HA yedegi: Home Assistant'in
/config/.storage/core.config_entries dosyasi bu makineye kopyalanir (scp ya da
Samba eklentisi). Icinde entegrasyonlarin IP'leri ve Xiaomi token'lari
duz JSON olarak durur. Surucu modelden secilir (ha_aktar): miio tablosundaki
temizleyici miio, dreame tablosundaki supurge dreame; iki tabloda da olmayan
model taslaga girmez ("atlandi: ..." satiri).

Hue: kopru mDNS'te `_hue._tcp` hizmetiyle kendini duyurur; bulunan her adres
herkese acik /api/0/config ucundan teyit edilir. Isiklarin kendisi burada
listelenmez (anahtar ister) — onu `python -m ev.arac.hue_esle` yapar.

Cast (soundbar, hoparlor): alici mDNS'te `_googlecast._tcp` ile duyurur;
bulunan her adres 8008 kapisindaki duz HTTP /setup/eureka_info ucundan teyit
edilir (yalniz okuma: ad, model, uretici). Ses cikarmaz, hicbir ayari
degistirmez. Surucu: suruculer/cast.py.

Kimlik yoklamalari (adres onarimi, ev/onarim.py icin): "bu adresteki cihaz
kim?" sorusunun marka basina tek, yalniz-okuyan cevabi — wiz_yokla (MAC),
yeelight_yokla / yeelight_ara (SSDP "id"), cast_kimlikleri (ssdp_udn,
mac_address), miio_yokla / miio_tara (selam yanitindaki cihaz kimligi),
webos_tara (SSDP ile agdaki webOS TV'ler; kimligi MAC'tir, bkz. ev/ag.py).
Hicbiri cihazin durumunu degistirmez, token/anahtar gondermez. Var olan
*_tara / *_yokla islevlerinin dondurdugu sozlukler DEGISMEDI.
"""
import argparse
import json
import socket
import struct
from pathlib import Path

WIZ_PORT = 38899
SSDP_ADRES = ("239.255.255.250", 1982)
MDNS_ADRES = ("224.0.0.251", 5353)
HUE_HIZMET = "_hue._tcp.local"
# Anahtarsiz okunan kopru ayari. Ilki Hue belgelerindeki yol, ikincisi
# aiohue'nun kullandigi; biri tutmazsa oteki denenir (gercek kopruyle
# denenmedi).
HUE_AYAR_YOLLARI = ("/api/0/config", "/api/config")
HUE_AYAR_YOLU = HUE_AYAR_YOLLARI[0]
CAST_HIZMET = "_googlecast._tcp.local"
CAST_BILGI_KAPISI = 8008
# Alan adlari pychromecast dial.py'den (Google'in resmi belgesi yok).
CAST_BILGI_YOLU = "/setup/eureka_info?params=name,device_info"
BEKLEME_SN = 3.0
TEKIL_BEKLEME_SN = 2.0       # tek adrese sorulan sorunun yaniti icin
YEELIGHT_ARAMA = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1982\r\n"
                  'MAN: "ssdp:discover"\r\nST: wifi_bulb\r\n\r\n')
# LG webOS TV'lerin SSDP hizmet turu (Home Assistant webostv entegrasyonunun
# kesif kaydindan; gercek TV'yle denenmedi).
WEBOS_SSDP_ADRES = ("239.255.255.250", 1900)
WEBOS_SSDP_ST = "urn:lge-com:service:webos-second-screen:1"
MIIO_YAYIN_ADRESI = "255.255.255.255"
# Cast bilgi ucunda kimlik olarak kullanilabilen alanlar, tercih sirasiyla
# (pychromecast dial.py: device_info.ssdp_udn; mac_address eski yazilimlarda
# ust duzeyde). Bu soundbar'da hangisinin geldigi cihazda DOGRULANMADI.
CAST_KIMLIK_ALANLARI = ("ssdp_udn", "mac_address")


def wiz_tara(gonder_al=None):
    gonder_al = gonder_al or _wiz_yayin
    bulunan = []
    for adres, yanit in gonder_al({"method": "getPilot", "params": {}}):
        bulunan.append({"adres": adres,
                        "mac": yanit.get("result", {}).get("mac")})
    return bulunan


def _wiz_yayin(mesaj):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(BEKLEME_SN)
    s.sendto(json.dumps(mesaj).encode("utf-8"),
             ("255.255.255.255", WIZ_PORT))
    cevaplar = []
    try:
        while True:
            veri, (ip, _) = s.recvfrom(4096)
            cevaplar.append((ip, json.loads(veri.decode("utf-8"))))
    except socket.timeout:
        pass
    finally:
        s.close()
    return cevaplar


def yeelight_tara(gonder_al=None):
    gonder_al = gonder_al or _ssdp_yayin
    bulunan = []
    for ip, ham in gonder_al(YEELIGHT_ARAMA):
        satirlar = dict(
            s.split(":", 1) for s in ham.split("\r\n") if ":" in s)
        bulunan.append({"adres": ip,
                        "model": satirlar.get("model", "").strip()})
    return bulunan


def _ssdp_yayin(istek, hedef=SSDP_ADRES):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(BEKLEME_SN)
    s.sendto(istek.encode("utf-8"), hedef)
    cevaplar = []
    try:
        while True:
            veri, (ip, _) = s.recvfrom(4096)
            cevaplar.append((ip, veri.decode("utf-8", "replace")))
    except socket.timeout:
        pass
    finally:
        s.close()
    return cevaplar


def _udp_tekil(adres, kapi, veri, zamanasimi=TEKIL_BEKLEME_SN):
    """Tek adrese tek UDP soru/yanit -> yanit baytlari; yanit yoksa None.
    connect(): yalniz o adresten gelen yanit kabul edilir."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.settimeout(zamanasimi)
        s.connect((adres, kapi))
        s.send(veri)
        return s.recv(4096)
    except OSError:
        return None
    finally:
        s.close()


def _udp_yayin(veri, hedef, bekleme=BEKLEME_SN):
    """Yayin adresine tek UDP datagrami -> [(ip, yanit baytlari)]."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(bekleme)
    cevaplar = []
    try:
        s.sendto(veri, hedef)
        while True:
            yanit, (ip, _) = s.recvfrom(4096)
            cevaplar.append((ip, yanit))
    except OSError:     # zaman asimi dahil
        pass
    finally:
        s.close()
    return cevaplar


def wiz_yokla(adres, sor=None):
    """Adresteki cihaz WiZ ampulu mu? Evetse bildirdigi MAC ("00005e005391";
    bildirmediyse ""), yanit yoksa/WiZ degilse None. Yalniz durum okur."""
    sor = sor or _udp_tekil
    ham = sor(adres, WIZ_PORT, json.dumps(
        {"method": "getPilot", "params": {}}).encode("utf-8"))
    if not ham:
        return None
    try:
        yanit = json.loads(ham.decode("utf-8"))
    except ValueError:
        return None
    sonuc = yanit.get("result") if isinstance(yanit, dict) else None
    if not isinstance(sonuc, dict):
        return None
    mac = sonuc.get("mac")
    return mac if isinstance(mac, str) else ""


def _ssdp_basliklari(ham):
    """SSDP yanitinin basliklari: {kucuk harfli ad: deger}."""
    basliklar = {}
    for satir in ham.split("\r\n"):
        ad, iki_nokta, deger = satir.partition(":")
        if iki_nokta and ad.strip():
            basliklar[ad.strip().lower()] = deger.strip()
    return basliklar


def _yeelight_kimlik(deger):
    """SSDP "id" basligi ("0x00000000000053af") -> kucuk harf; bossa None."""
    deger = (deger or "").strip().lower()
    return deger or None


def yeelight_ara(gonder_al=None):
    """yeelight_tara gibi, ama ampulun kalici kimligiyle (SSDP "id" basligi):
    [{"adres", "model", "kimlik"}]. Ayni ampulun yinelenen yaniti bir kez
    sayilir."""
    gonder_al = gonder_al or _ssdp_yayin
    bulunan, gorulen = [], set()
    for ip, ham in gonder_al(YEELIGHT_ARAMA):
        if ip in gorulen:
            continue
        gorulen.add(ip)
        basliklar = _ssdp_basliklari(ham)
        bulunan.append({"adres": ip, "model": basliklar.get("model", ""),
                        "kimlik": _yeelight_kimlik(basliklar.get("id"))})
    return bulunan


def yeelight_yokla(adres, sor=None):
    """Adresteki Yeelight ampulun kimligi (SSDP "id"; bildirmediyse ""),
    yanit yoksa None. Ayni arama sorusu yayin yerine dogrudan ampule
    sorulur (python-yeelight'in get_capabilities yontemi; gercek ampulle
    denenmedi)."""
    sor = sor or _udp_tekil
    ham = sor(adres, SSDP_ADRES[1], YEELIGHT_ARAMA.encode("utf-8"))
    if not ham:
        return None
    return _yeelight_kimlik(_ssdp_basliklari(
        ham.decode("utf-8", "replace")).get("id")) or ""


def webos_tara(gonder_al=None):
    """Agdaki LG webOS TV'lerin adresleri: [{"adres"}]. Yalniz ADAY bulur:
    TV'nin kimligi MAC adresidir ve ayrica dogrulanir (ev/onarim.py)."""
    gonder_al = gonder_al or (
        lambda istek: _ssdp_yayin(istek, WEBOS_SSDP_ADRES))
    istek = ("M-SEARCH * HTTP/1.1\r\nHOST: %s:%d\r\n"
             'MAN: "ssdp:discover"\r\nMX: 2\r\nST: %s\r\n\r\n'
             % (WEBOS_SSDP_ADRES + (WEBOS_SSDP_ST,)))
    bulunan, gorulen = [], set()
    for ip, ham in gonder_al(istek):
        if ip in gorulen or "webos" not in ham.lower():
            continue
        gorulen.add(ip)
        bulunan.append({"adres": ip})
    return bulunan


def _miio_kimlik(ham):
    """miIO selam yanitindan cihaz kimligi (8 onaltilik hane); selam yaniti
    degilse ya da kimlik bos/doldurulmamissa (00.. / ff..) None."""
    from ev.suruculer import miio
    try:
        kimlik = miio.paket_coz(ham)["cihaz_kimligi"].hex()
    except (miio.MiioHatasi, AttributeError, TypeError):
        return None
    return None if kimlik in ("00000000", "ffffffff") else kimlik


def miio_yokla(adres, sor=None):
    """Adresteki miIO cihazinin kimligi (selam yanitindan; okunamadiysa ""),
    yanit yoksa None. Selam token gerektirmez ve hicbir sey degistirmez."""
    from ev.suruculer import miio
    sor = sor or _udp_tekil
    ham = sor(adres, miio.PORT, miio.MERHABA)
    if not ham:
        return None
    return _miio_kimlik(ham) or ""


def miio_tara(gonder_al=None):
    """Agdaki miIO cihazlari: [{"adres", "kimlik"}] (selam yayini;
    python-miio'nun kesif yontemi)."""
    from ev.suruculer import miio
    gonder_al = gonder_al or (
        lambda veri: _udp_yayin(veri, (MIIO_YAYIN_ADRESI, miio.PORT)))
    bulunan, gorulen = [], set()
    for ip, ham in gonder_al(miio.MERHABA):
        kimlik = _miio_kimlik(ham)
        if ip in gorulen or kimlik is None:
            continue
        gorulen.add(ip)
        bulunan.append({"adres": ip, "kimlik": kimlik})
    return bulunan


def mdns_sorgusu(hizmet):
    """Tek sorulu mDNS PTR sorgusu ("bu hizmeti veren kim?").

    Sinif alanindaki ust bit "yaniti dogrudan bana yolla" demek; zaten 5353
    disi bir kapidan sordugumuz icin yanitlar bize tek yayinla gelir.
    """
    etiketler = b"".join(bytes([len(e)]) + e.encode("ascii")
                         for e in hizmet.strip(".").split("."))
    return (struct.pack("!6H", 0x4855, 0, 1, 0, 0, 0)
            + etiketler + b"\x00" + struct.pack("!2H", 12, 0x8001))


def _mdns_yayin(paket):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
    s.settimeout(BEKLEME_SN)
    cevaplar = []
    try:
        s.sendto(paket, MDNS_ADRES)
        while True:
            veri, (ip, _) = s.recvfrom(4096)
            cevaplar.append((ip, veri))
    except socket.timeout:
        pass
    finally:
        s.close()
    return cevaplar


def hue_yokla(adres, http=None):
    """Adresteki cihaz Hue koprusu mu? Evetse kimlik bilgisi, degilse None.

    Anahtar gerektirmeyen ayar ucunu okur. Sertifika dogrulanamazsa kopru
    "yok" sayilmaz: ayni herkese acik bilgi dogrulamasiz okunur (sir
    gitmez) ve sorun `tls_sorunu` alaninda bildirilir. Ulasilamayan adres
    OSError firlatir.
    """
    from ev.suruculer import hue
    http = http or hue.http_istek
    tls_sorunu = None
    for yol in HUE_AYAR_YOLLARI:
        try:
            if tls_sorunu:
                kod, yanit = http(adres, "GET", yol, dogrula=False)
            else:
                kod, yanit = http(adres, "GET", yol)
        except hue.HueSertifikaHatasi as hata:
            tls_sorunu = str(hata)
            kod, yanit = http(adres, "GET", yol, dogrula=False)
        # bridgeid'siz yanit: Hue taklidi yapan baska bir cihaz (ya da yol
        # bu yazilimda yok) — siradaki yola gec
        if kod == 200 and isinstance(yanit, dict) and yanit.get("bridgeid"):
            return {"adres": adres,
                    "kopru_kimligi": str(yanit["bridgeid"]).lower(),
                    "ad": yanit.get("name"), "model": yanit.get("modelid"),
                    "api": yanit.get("apiversion"), "tls_sorunu": tls_sorunu}
    return None


def hue_tara(gonder_al=None, yokla=None):
    """mDNS'e yanit veren adresleri yoklar; teyit edilen kopruleri doner.

    Yanit paketi cozulmez: `_hue._tcp` sorusuna yanit veren adres adaydir,
    gercek teyidi hue_yokla yapar (tam bir DNS cozucu yazmamak icin).
    """
    gonder_al = gonder_al or _mdns_yayin
    yokla = yokla or hue_yokla
    bulunan, gorulen = [], set()
    for ip, veri in gonder_al(mdns_sorgusu(HUE_HIZMET)):
        if ip in gorulen or b"\x04_hue\x04_tcp" not in veri:
            continue
        gorulen.add(ip)
        try:
            bilgi = yokla(ip)
        except (OSError, RuntimeError):
            continue
        if bilgi:
            bulunan.append(bilgi)
    return bulunan


def _hue_satiri(c):
    satir = ("  hue  %s  kimlik=%s  model=%s  api=%s"
             % (c["adres"], c["kopru_kimligi"], c["model"], c["api"]))
    if c.get("tls_sorunu"):
        satir += "\n       ⚠️ sertifika dogrulanamadi: %s" % c["tls_sorunu"]
    return satir


def _cast_http(adres, yol):
    """Cast alicisinin bilgi ucuna tek duz HTTP GET -> (kod, JSON | None)."""
    import http.client
    baglanti = http.client.HTTPConnection(adres, CAST_BILGI_KAPISI,
                                          timeout=BEKLEME_SN)
    try:
        baglanti.request("GET", yol, headers={"Accept": "application/json"})
        yanit = baglanti.getresponse()
        ham = yanit.read()
        try:
            return yanit.status, json.loads(ham.decode("utf-8"))
        except ValueError:
            return yanit.status, None
    finally:
        baglanti.close()


def cast_yokla(adres, http=None):
    """Adresteki cihaz Cast alicisi mi? Evetse kimlik bilgisi, degilse None.

    Yalniz okur. "ekran": False ses cihazi (soundbar/hoparlor) demektir;
    bilinmiyorsa None. Ulasilamayan adres OSError firlatir.
    """
    http = http or _cast_http
    kod, yanit = http(adres, CAST_BILGI_YOLU)
    if kod != 200 or not isinstance(yanit, dict) or not yanit.get("name"):
        return None
    bilgi = yanit.get("device_info")
    bilgi = bilgi if isinstance(bilgi, dict) else {}
    yetenek = bilgi.get("capabilities")
    yetenek = yetenek if isinstance(yetenek, dict) else {}
    return {"adres": adres, "ad": yanit["name"],
            "model": bilgi.get("model_name"),
            "uretici": bilgi.get("manufacturer"),
            "ekran": yetenek.get("display_supported")}


def cast_kimlikleri(adres, http=None):
    """Adresteki Cast alicisinin kimlik alanlari: {"ssdp_udn": ...,
    "mac_address": ...} (yalniz gelenler, sadelestirilmis); Cast alicisi
    degilse None. Ulasilamayan adres OSError firlatir. Yalniz okur."""
    http = http or _cast_http
    kod, yanit = http(adres, CAST_BILGI_YOLU)
    if kod != 200 or not isinstance(yanit, dict) or not yanit.get("name"):
        return None
    bilgi = yanit.get("device_info")
    bilgi = bilgi if isinstance(bilgi, dict) else {}
    kimlikler = {}
    for alan in CAST_KIMLIK_ALANLARI:
        deger = bilgi.get(alan) or yanit.get(alan)
        if not isinstance(deger, str):
            continue
        deger = deger.strip().lower()
        if alan == "ssdp_udn":
            deger = deger.replace("uuid:", "").replace("-", "")
        else:
            deger = deger.replace(":", "").replace("-", "")
        if deger:
            kimlikler[alan] = deger
    return kimlikler


def cast_tara(gonder_al=None, yokla=None):
    """mDNS'e yanit veren adresleri yoklar; teyit edilen Cast alicilarini
    doner (hue_tara ile ayni yontem: yanit paketi cozulmez, teyit HTTP'den)."""
    gonder_al = gonder_al or _mdns_yayin
    yokla = yokla or cast_yokla
    bulunan, gorulen = [], set()
    for ip, veri in gonder_al(mdns_sorgusu(CAST_HIZMET)):
        if ip in gorulen or b"\x0b_googlecast\x04_tcp" not in veri:
            continue
        gorulen.add(ip)
        try:
            bilgi = yokla(ip)
        except (OSError, RuntimeError):
            continue
        if bilgi:
            bulunan.append(bilgi)
    return bulunan


def cast_taslagi(c):
    """cihazlar.json'a yapistirilabilir kayit (oda elle doldurulur)."""
    return {"ad": c["ad"], "takma_adlar": [], "oda": "DOLDUR",
            "tur": "soundbar" if c.get("ekran") is False else "diger",
            "surucu": "cast", "adres": c["adres"]}


def _cast_satiri(c):
    return ("  cast  %s  ad=%s  model=%s  uretici=%s"
            % (c["adres"], c["ad"], c["model"], c["uretici"]))


def ha_aktar(dosya_yolu):
    """Home Assistant yedeginin core.config_entries dosyasindan xiaomi_miio
    cihazlari -> {"cihaz_taslaklari", "gizli_taslak", "disarida"}. Kimlik
    addan (ev/kimlik.py), ayni ad ikinci kez gelirse _2, _3; HA'daki model
    tasinir. Surucu modelden: miio tablosundaki model miio + "temizleyici",
    dreame tablosundaki model dreame (yerel) + "supurge", modelsiz kayit
    miio + "diger". Iki tabloda da olmayan model taslaga ve gizli taslaga
    GIRMEZ ("disarida" cumleleri): miio onu acilista reddeder, sunucu
    dururdu."""
    from ev import kimlik as kimlik_
    from ev.suruculer import dreame, miio
    yedek = json.loads(Path(dosya_yolu).read_text(encoding="utf-8"))
    cihazlar, gizli, disarida = {}, {}, []
    for giris in yedek.get("data", {}).get("entries", []):
        if giris.get("domain") != "xiaomi_miio":
            continue
        veri = giris.get("data", {})
        if not veri.get("host") or not veri.get("token"):
            continue
        model = veri.get("model") if isinstance(veri.get("model"), str) \
            else None
        if not model or model in miio.MODELLER:
            surucu_, tur = "miio", "temizleyici" if model else "diger"
        elif model in dreame.MODELLER:
            surucu_, tur = "dreame", "supurge"
        else:
            disarida.append("%s (%s): miio ve dreame tablosunda yok, "
                            "taslaga girmedi"
                            % (giris.get("title") or "?", model))
            continue
        taban = kimlik_.sade(giris.get("title"), 28) or "xiaomi"
        kimlik, no = taban, 1
        while kimlik in cihazlar:
            no += 1
            kimlik = "%s_%d" % (taban, no)
        cihaz = {"ad": giris.get("title") or kimlik,
                 "takma_adlar": [], "oda": "DOLDUR", "tur": tur,
                 "surucu": surucu_, "adres": veri["host"],
                 "token_adi": "miio_token_" + kimlik}
        if model:
            cihaz["model"] = model
        cihazlar[kimlik] = cihaz
        gizli["miio_token_" + kimlik] = veri["token"]
    return {"cihaz_taslaklari": cihazlar, "gizli_taslak": gizli,
            "disarida": disarida}


def smartthings_listele(token, http=None):
    http = http or (lambda yontem, yol: _st_http(token, yontem, yol))
    yanit = http("GET", "/devices")
    return [{"st_id": c["deviceId"], "ad": c.get("label", c["deviceId"])}
            for c in yanit.get("items", [])]


def _st_http(token, yontem, yol):
    import urllib.request
    istek = urllib.request.Request(
        "https://api.smartthings.com/v1" + yol, method=yontem,
        headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(istek, timeout=10) as yanit:
        return json.loads(yanit.read().decode("utf-8"))


def main():
    ayristirici = argparse.ArgumentParser(description=__doc__)
    ayristirici.add_argument("--ha-yedek")
    ayristirici.add_argument("--smartthings", action="store_true")
    ayristirici.add_argument("--hue-adres", metavar="IP")
    ayristirici.add_argument("--cast-adres", metavar="IP")
    args = ayristirici.parse_args()
    if args.hue_adres:
        try:
            bilgi = hue_yokla(args.hue_adres)
        except (OSError, RuntimeError) as hata:
            bilgi = None
            print("  (%s: %s)" % (type(hata).__name__, hata))
        if bilgi:
            print(_hue_satiri(bilgi))
            print("Eslestirmek icin: python -m ev.arac.hue_esle --adres %s"
                  % args.hue_adres)
        else:
            print("%s adresinde Hue koprusu bulunamadi." % args.hue_adres)
        return
    if args.cast_adres:
        try:
            bilgi = cast_yokla(args.cast_adres)
        except (OSError, RuntimeError) as hata:
            bilgi = None
            print("  (%s: %s)" % (type(hata).__name__, hata))
        if bilgi:
            print(_cast_satiri(bilgi))
            print("cihazlar.json taslagi:")
            print(json.dumps({"soundbar": cast_taslagi(bilgi)},
                             indent=2, ensure_ascii=False))
        else:
            print("%s adresinde Cast alicisi bulunamadi." % args.cast_adres)
        return
    if args.ha_yedek:
        sonuc = ha_aktar(args.ha_yedek)
        print("cihazlar.json taslagi:")
        print(json.dumps(sonuc["cihaz_taslaklari"],
                         indent=2, ensure_ascii=False))
        # Token'lar ekrana YAZILMAZ: gizli.json'a (600, atomik). Ayni adla
        # var olan token EZILMEZ; 32 onaltilik olmayan hic yazilmaz.
        import re
        from ev import kayit
        from ev.arac import hue_esle
        var = hue_esle.gizli_oku(kayit.GIZLI_DOSYA)
        yazilan, atlanan = [], []
        for ad, token in sorted(sonuc["gizli_taslak"].items()):
            if ad in var:
                atlanan.append("%s (zaten var, dokunulmadi)" % ad)
            elif not re.fullmatch(r"[0-9a-fA-F]{32}", str(token)):
                atlanan.append("%s (token 32 onaltilik degil, yazilmadi)"
                               % ad)
            else:
                hue_esle.gizli_yaz(token, None, ad)
                yazilan.append(ad)
        if yazilan:
            print("\nev/gizli.json'a yazilan token'lar: " + ", ".join(yazilan))
        for satir in sonuc["disarida"] + atlanan:
            print("atlandi: " + satir)
        return
    if args.smartthings:
        from ev import kayit
        # yalniz gizli.json: cihazlar.json henuz yokken de (ilk kurulum)
        token = kayit.gizli_oku().get("smartthings_token")
        if not token:
            print("ev/gizli.json'da smartthings_token yok (bkz. "
                  "ev/gizli.ornek.json)")
            return
        from ev.suruculer import smartthings
        if not smartthings.token_gecerli_bicimde(token):
            print(smartthings.GECERSIZ_TOKEN)     # buluta hic gitmez
            return
        for c in smartthings_listele(token):
            print("%s  %s" % (c["st_id"], c["ad"]))
        return
    print("WiZ taraniyor...")
    for c in wiz_tara():
        print("  wiz  %s  mac=%s" % (c["adres"], c["mac"]))
    print("Yeelight taraniyor...")
    for c in yeelight_tara():
        print("  yeelight  %s  model=%s" % (c["adres"], c["model"]))
    print("Hue koprusu araniyor...")
    for c in hue_tara():
        print(_hue_satiri(c))
    print("Cast alicisi (soundbar/hoparlor) araniyor...")
    for c in cast_tara():
        print(_cast_satiri(c))


if __name__ == "__main__":
    main()
