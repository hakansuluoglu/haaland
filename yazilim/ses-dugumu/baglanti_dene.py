"""Ses dugumu baglanti denemesi: cihaza baglanir, kimligini ve varliklarini
basar. Hicbir seyi degistirmez (anahtar acmaz, ses calmaz).

Kullanim: cd yazilim && .venv/bin/python ses-dugumu/baglanti_dene.py

cihaz.json (bu klasorde, depoya girmez):
    {"adres": "192.168.1.50", "port": 6053, "anahtar": "<api_anahtari>"}
"anahtar", haaland-voice.yaml derlenirken secrets.yaml'a yazilan
api_anahtari'nin aynisidir. Listede "surekli_dinleme" gorunmuyorsa cihaz
haaland-voice.yaml ile derlenmemis demektir (README, "Ses dugumu")."""
import asyncio
import json
import sys
from pathlib import Path


def ayar_yukle():
    return json.loads((Path(__file__).parent / "cihaz.json").read_text())


async def ana():
    # Paket yalniz baglanirken gerekir: --help onsuz da calisir.
    from aioesphomeapi import APIClient
    ayar = ayar_yukle()
    istemci = APIClient(ayar["adres"], ayar["port"], None, noise_psk=ayar["anahtar"])
    await istemci.connect(login=True)
    bilgi = await istemci.device_info()
    print("cihaz:", bilgi.name, "| esphome:", bilgi.esphome_version)
    varliklar, servisler = await istemci.list_entities_services()
    for v in varliklar:
        print(" ", type(v).__name__, "-", getattr(v, "object_id", "?"))
    await istemci.disconnect()


def main(argv=None):
    """Secenek yok. --help 0, bilinmeyen secenek 2 doner — cihaza
    baglanmadan."""
    import argparse
    ayirici = argparse.ArgumentParser(
        prog="python ses-dugumu/baglanti_dene.py",
        description="Ses dugumune (ses-dugumu/cihaz.json) baglanir, "
                    "kimligini ve varliklarini yazar; hicbir seyi "
                    "degistirmez.")
    try:
        ayirici.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as cikis:
        return cikis.code
    asyncio.run(ana())
    return 0


if __name__ == "__main__":
    sys.exit(main())
