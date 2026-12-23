"""Yeniden baglanma, GERCEK aioesphomeapi ile: 127.0.0.1'de kosan SAHTE bir
ESPHome dugumune (duz metin protokol) karsi gercek _surdur + _dongu.

Gercek cihaz / ag yok. Amac: dayandigimiz kutuphane davranisini sabitlemek —
APIClient.connect(on_stop=...) geri cagrisi soket kapaninca (beklenmedik) ve
dugum DisconnectRequest yollayinca (beklenen) cagrilir; yeniden baglaninca
abonelik mesajlari ilk baglantidakiyle ayni sirayla yeniden gider.
"""
import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

pytest.importorskip("aioesphomeapi")
from aioesphomeapi import api_pb2 as pb  # noqa: E402

from ses import ag_kaynak, dugum_hoparlor  # noqa: E402

# Mesaj tip numaralari (aioesphomeapi/core.py MESSAGE_TYPE_TO_PROTO).
HELLO, HELLO_YANIT, GIRIS, GIRIS_YANIT, KAPAT = 1, 2, 3, 4, 5
PING, PING_YANIT, BILGI, BILGI_YANIT = 7, 8, 9, 10
VARLIKLAR, ANAHTAR_VARLIGI, VARLIK_BITTI, DURUM_ABONE = 11, 17, 19, 20
ANAHTAR_KOMUTU, CALICI_VARLIGI, CALICI_KOMUTU, SES_ABONE = 33, 63, 65, 89


def _varuint(n):
    cikti = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        cikti.append(b | (0x80 if n else 0))
        if not n:
            return bytes(cikti)


def _cerceve(tip, mesaj):
    veri = mesaj.SerializeToString()
    return b"\x00" + _varuint(len(veri)) + _varuint(tip) + veri


class SahteDugum:
    def __init__(self):
        self.baglantilar = []  # her biri: {"gelen": [tip...], "yazici": w}

    async def _varuint_oku(self, r):
        n, kay = 0, 0
        while True:
            b = (await r.readexactly(1))[0]
            n |= (b & 0x7F) << kay
            if not b & 0x80:
                return n
            kay += 7

    async def isle(self, r, w):
        kayit = {"gelen": [], "yazici": w}
        self.baglantilar.append(kayit)
        try:
            while True:
                assert (await r.readexactly(1)) == b"\x00"
                boy = await self._varuint_oku(r)
                tip = await self._varuint_oku(r)
                await r.readexactly(boy)
                kayit["gelen"].append(tip)
                if tip == HELLO:
                    w.write(_cerceve(HELLO_YANIT, pb.HelloResponse(
                        api_version_major=1, api_version_minor=10, name="sahte")))
                elif tip == GIRIS:
                    w.write(_cerceve(GIRIS_YANIT, pb.AuthenticationResponse()))
                elif tip == PING:
                    w.write(_cerceve(PING_YANIT, pb.PingResponse()))
                elif tip == BILGI:
                    w.write(_cerceve(BILGI_YANIT, pb.DeviceInfoResponse(name="sahte")))
                elif tip == VARLIKLAR:
                    for ad, anahtar in (("wake_sound", 1), ("surekli_dinleme", 2)):
                        w.write(_cerceve(ANAHTAR_VARLIGI, pb.ListEntitiesSwitchResponse(
                            object_id=ad, key=anahtar, name=ad)))
                    w.write(_cerceve(CALICI_VARLIGI, pb.ListEntitiesMediaPlayerResponse(
                        object_id="hoparlor", key=77, name="hoparlor")))
                    w.write(_cerceve(VARLIK_BITTI, pb.ListEntitiesDoneResponse()))
                await w.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            w.close()


async def _olana_dek(kosul, sn=10.0):
    dongu = asyncio.get_running_loop()
    son = dongu.time() + sn
    while not kosul():
        assert dongu.time() < son, "beklenen durum olusmadi"
        await asyncio.sleep(0.01)


def test_gercek_kutuphaneyle_dugum_kapaliyken_deneme_basina_tek_satir(capsys, caplog):
    """Dugum kapali (baglanti reddediliyor): bekleme buyur; her basarisiz
    denemede kayda YALNIZ bizim satirimiz duser — kutuphanenin kendi
    "Connection error occurred" uyarisi yeniden denemelerde kapali
    (connect(log_errors=False)). Dugum donunce yeniden baglanilir."""
    import logging
    sonuc = {}

    async def senaryo():
        dugum = SahteDugum()
        sunucu = await asyncio.start_server(dugum.isle, "127.0.0.1", 0)
        port = sunucu.sockets[0].getsockname()[1]
        ayar = {"adres": "127.0.0.1", "port": port, "anahtar": None}
        kaynak = ag_kaynak.AgKaynagi(cihaz_uyandirma=True)
        beklemeler = []

        async def uyu(sn):
            beklemeler.append(sn)
            await asyncio.sleep(0.01)

        def kurulu(sira):
            return (len(dugum.baglantilar) > sira
                    and dugum.baglantilar[sira]["gelen"].count(ANAHTAR_KOMUTU) >= 2)

        gorev = asyncio.create_task(ag_kaynak._surdur(ayar, kaynak, uyu=uyu))
        try:
            await _olana_dek(lambda: kurulu(0))
            sunucu.close()                       # dugum kapandi
            dugum.baglantilar[0]["yazici"].close()
            await _olana_dek(lambda: len(beklemeler) >= 5)
            sonuc["kapaliyken"] = list(beklemeler)
            sunucu = await asyncio.start_server(dugum.isle, "127.0.0.1", port)
            await _olana_dek(lambda: kurulu(1))  # dugum dondu
            sonuc["kopuk"] = kaynak.kopuk
        finally:
            gorev.cancel()
            try:
                await gorev
            except asyncio.CancelledError:
                pass
            sunucu.close()

    with caplog.at_level(logging.DEBUG, logger="aioesphomeapi"):
        asyncio.run(senaryo())
    assert sonuc["kapaliyken"][:5] == [2.0, 4.0, 8.0, 16.0, 32.0]
    assert sonuc["kopuk"] is False
    cikti = capsys.readouterr().out.splitlines()
    denemeler = [s for s in cikti if "baglanilamadi" in s]
    assert len(denemeler) >= 4
    assert cikti.count("ses dugumu: yeniden baglandi") == 1
    # Kutuphane uyarisi: en cok ilk (canli) baglantinin kopusu icin bir tane;
    # basarisiz denemeler icin hic.
    uyarilar = [k for k in caplog.records if k.levelno >= logging.WARNING]
    assert len(uyarilar) <= 1, [k.getMessage() for k in uyarilar]


def test_gercek_kutuphaneyle_kopma_algilanir_ve_abonelikler_yeniden_kurulur(capsys):
    sonuc = {}

    async def senaryo():
        dugum = SahteDugum()
        sunucu = await asyncio.start_server(dugum.isle, "127.0.0.1", 0)
        port = sunucu.sockets[0].getsockname()[1]
        ayar = {"adres": "127.0.0.1", "port": port, "anahtar": None}
        kaynak = ag_kaynak.AgKaynagi(cihaz_uyandirma=True)
        hoparlor = dugum_hoparlor.DugumHoparlor(lambda mp3: "http://x/1.mp3")
        beklemeler = []

        async def uyu(sn):
            beklemeler.append(sn)
            await asyncio.sleep(0.01)

        def kurulu(sira):
            if len(dugum.baglantilar) <= sira:
                return False
            gelen = dugum.baglantilar[sira]["gelen"]
            return (SES_ABONE in gelen and DURUM_ABONE in gelen
                    and gelen.count(ANAHTAR_KOMUTU) >= 2)

        gorev = asyncio.create_task(
            ag_kaynak._surdur(ayar, kaynak, hoparlor, uyu=uyu))
        try:
            # 1) Mutlu yol: tek baglanti, yeniden baglanma kodu kosmuyor.
            await _olana_dek(lambda: kurulu(0))
            await asyncio.sleep(0.1)
            assert len(dugum.baglantilar) == 1 and beklemeler == []
            assert not gorev.done() and kaynak.kopuk is False
            sonuc["ilk"] = list(dugum.baglantilar[0]["gelen"])

            # 2) Soket kapanir (cihaz yeniden basladi / WiFi dustu).
            kaynak.uyandi("okay nabu")
            assert kaynak.uyanma_al() == "okay nabu"
            dugum.baglantilar[0]["yazici"].close()
            await _olana_dek(lambda: kurulu(1))
            assert kaynak.oturum_acik is False      # yarim tur kapandi
            assert kaynak.durdurma_al() is True
            assert kaynak.kopuk is False
            sonuc["ikinci"] = list(dugum.baglantilar[1]["gelen"])

            # 3) Dugum DisconnectRequest yollar (API oturumunu kapatti).
            yazici = dugum.baglantilar[1]["yazici"]
            yazici.write(_cerceve(KAPAT, pb.DisconnectRequest()))
            await yazici.drain()
            await _olana_dek(lambda: kurulu(2))
            sonuc["ucuncu"] = list(dugum.baglantilar[2]["gelen"])

            # 4) Yeni baglanti gercekten kullaniliyor: ses duzeyi komutu gider.
            once = len(dugum.baglantilar[2]["gelen"])
            assert hoparlor.ses_duzeyi_ayarla(0.4) is True
            await _olana_dek(lambda: len(dugum.baglantilar[2]["gelen"]) > once)
            sonuc["komut"] = dugum.baglantilar[2]["gelen"][once:]
            sonuc["beklemeler"] = beklemeler
        finally:
            gorev.cancel()
            try:
                await gorev
            except asyncio.CancelledError:
                pass
            sunucu.close()

    asyncio.run(senaryo())
    kurulum = [HELLO, GIRIS, SES_ABONE, BILGI, VARLIKLAR,
               ANAHTAR_KOMUTU, ANAHTAR_KOMUTU, DURUM_ABONE]
    assert sonuc["ilk"] == kurulum
    # Yeniden baglaninca abonelikler ilk baglantidakiyle AYNI.
    assert sonuc["ikinci"] == kurulum
    assert sonuc["ucuncu"][:len(kurulum)] == kurulum
    assert sonuc["komut"] == [CALICI_KOMUTU]
    assert sonuc["beklemeler"] == [2.0, 2.0]
    cikti = capsys.readouterr().out.splitlines()
    assert cikti.count("ses dugumu: yeniden baglandi") == 2
    assert ("ses dugumu baglantisi koptu (beklenmedik) — 2 sn sonra yeniden "
            "baglanacagim") in cikti
    assert ("ses dugumu baglantisi koptu (dugum kapatti) — 2 sn sonra yeniden "
            "baglanacagim") in cikti
