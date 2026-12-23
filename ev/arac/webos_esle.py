"""LG webOS TV ile bir kerelik eslestirme.

Kullanim (depo kokunden):
    python -m ev.arac.webos_esle 192.168.1.X

🧑 TV ACIK olmali. Arac calisinca TV ekraninda "bu cihaza izin ver?" sorusu
cikar; kumandayla KABUL ET (yaklasik 2 dakika bekler). Sonra:
  - eslestirme anahtari ev/gizli.json'a (webos_anahtar) yazilir,
  - TV'nin adresi + MAC adresleri ev/cihazlar.json'daki "tv" kaydina yazilir
    (MAC, kapali TV'yi agdan acmak icin gerekli).
Yeniden kosmak zararsiz: anahtar varsa TV tekrar sormaz.
"""
import asyncio
import json
import sys
from pathlib import Path

from ev import kayit

CIHAZ_KIMLIGI = "tv"
VARSAYILAN_KAYIT = {"ad": "Televizyon",
                    "takma_adlar": ["tv", "televizyonu"],
                    "oda": "salon", "tur": "tv"}


def _json_yaz(dosya, veri):
    """Atomik yazim. Sembolik bag ise HEDEFI guncellenir (ornegin bir git
    worktree'sindeki gizli.json ana kopyadakine bagliysa; bagi dosyayla
    ezmeyelim)."""
    hedef = Path(dosya).resolve()
    gecici = hedef.with_name(hedef.name + ".yeni")
    gecici.write_text(json.dumps(veri, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    gecici.replace(hedef)


def kaydet(adres, anahtar, maclar, cihaz_dosya=kayit.CIHAZ_DOSYA,
           gizli_dosya=kayit.GIZLI_DOSYA):
    """Anahtari gizli.json'a, TV kaydini cihazlar.json'a isler. Dosyalardaki
    diger anahtarlara/cihazlara ve kullanicinin elle duzenledigi ad/oda/
    takma adlara dokunmaz."""
    from ev.arac import hue_esle
    gizli_dosya, cihaz_dosya = Path(gizli_dosya), Path(cihaz_dosya)
    # sirlarin ortak yazicisi: atomik, 600 kipinde, sembolik bagin hedefine
    hue_esle.gizli_yaz(anahtar, gizli_dosya, "webos_anahtar")

    cihazlar = (json.loads(cihaz_dosya.read_text(encoding="utf-8"))
                if cihaz_dosya.exists() else {})
    kayitli = dict(VARSAYILAN_KAYIT)
    kayitli.update(cihazlar.get(CIHAZ_KIMLIGI, {}))
    kayitli.update({"surucu": "webos", "adres": adres,
                    "mac": sorted(set(maclar))})
    kayitli.pop("st_id", None)  # eski SmartThings TV kaydinin kalintisi
    cihazlar[CIHAZ_KIMLIGI] = kayitli
    _json_yaz(cihaz_dosya, cihazlar)


async def esle(adres, anahtar=None):
    """TV'ye baglanir (gerekirse ekranda onay bekler). Doner:
    (anahtar, maclar, bilgi_sozlugu)."""
    import aiowebostv
    istemci = aiowebostv.WebOsClient(adres, anahtar, connect_timeout=5)
    await istemci.connect()
    try:
        sistem = istemci.tv_info.system or {}
        yazilim = istemci.tv_info.software or {}
        uygulamalar = sorted(u.get("title", "")
                             for u in await istemci.get_apps() or [])
        girisler = [g.get("label", "")
                    for g in await istemci.get_inputs() or []]
        bilgi = {"model": sistem.get("modelName"),
                 "webos": yazilim.get("product_name"),
                 "surum": yazilim.get("major_ver"),
                 "ses": await istemci.get_volume(),
                 "uygulamalar": uygulamalar, "girisler": girisler}
        return (istemci.client_key, list(istemci.mac_addresses.values()),
                bilgi)
    finally:
        await istemci.disconnect()


def secenekleri_oku(argv):
    """Komut satiri. --help kullanimi yazip 0, eksik / fazla arguman ya da
    bilinmeyen secenek 2 ile cikar (SystemExit) — TV'ye ve dosyalara
    dokunmadan, her seyden once."""
    import argparse
    ayirici = argparse.ArgumentParser(
        prog="python -m ev.arac.webos_esle",
        description="LG webOS TV ile bir kerelik eslestirme. TV ACIK olmali; "
                    "ekrandaki izin sorusunu kumandayla kabul et (yaklasik "
                    "2 dakika beklenir). Anahtar ev/gizli.json'a "
                    "(webos_anahtar), adres + MAC ev/cihazlar.json'daki "
                    "\"tv\" kaydina yazilir. Yeniden kosmak zararsiz.")
    ayirici.add_argument("adres", help="TV'nin IP adresi (orn. 192.168.1.X)")
    return ayirici.parse_args(argv)


def main(argv=None):
    """argv verilmezse sys.argv[1:]; --help 0, kullanim hatasi 2."""
    try:
        secenek = secenekleri_oku(sys.argv[1:] if argv is None else argv)
    except SystemExit as cikis:
        return cikis.code
    adres = secenek.adres
    _, gizli = kayit.yukle() if kayit.CIHAZ_DOSYA.exists() else ({}, {})
    onceki = gizli.get("webos_anahtar")
    if not onceki:
        print("TV ekranina bak: bir izin sorusu cikacak — KABUL ET "
              "(2 dakika bekliyorum)...")
    try:
        anahtar, maclar, bilgi = asyncio.run(esle(adres, onceki))
    except Exception as hata:
        print("Eslestirme olmadi: %s: %s" % (type(hata).__name__, hata))
        print("TV acik mi? Adres dogru mu (%s)? Soruya 'kabul' dendi mi?"
              % adres)
        return 1
    kaydet(adres, anahtar, maclar)
    print("Tamam — eslesti.")
    print("  model: %s | %s %s | ses: %s"
          % (bilgi["model"], bilgi["webos"], bilgi["surum"], bilgi["ses"]))
    print("  MAC: %s" % (", ".join(maclar) or "YOK (agdan acma calismaz)"))
    print("  girisler: %s" % ", ".join(bilgi["girisler"]))
    print("  uygulamalar: %s" % ", ".join(bilgi["uygulamalar"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
