"""cast: CastMessage protobuf kodlamasi + cerceveleme — bayt-bayt sinanir.

REFERANS baytlari bu depodaki kodla URETILMEDI: openscreen'deki
cast_channel.proto'nun CastMessage tanimi (alan no / tur / required-optional)
resmi protobuf calisma zamanina (python `protobuf` 7.35.1) elle aktarilip
onunla serilestirildi, basina 4 baytlik buyuk-uclu uzunluk eklendi
(openscreen message_framer.cc). Yani asagidaki onaltilik dizgiler bagimsiz
bir gerceklemenin ciktisidir; surucudeki el yazimi kodlayici bunlari
BIREBIR uretmek zorunda. Testler protobuf'u import etmez.
"""
import json

import pytest

from ev.suruculer import cast

NS_BAGLANTI = "urn:x-cast:com.google.cast.tp.connection"
NS_KALP = "urn:x-cast:com.google.cast.tp.heartbeat"
NS_ALICI = "urn:x-cast:com.google.cast.receiver"

REFERANS = {
    # sender-0 -> receiver-0, tp.connection: CONNECT (cok kullanilan ilk mesaj)
    "BAGLAN": (
        "0000007d0800120873656e6465722d301a0a72656365697665722d30222875726e"
        "3a782d636173743a636f6d2e676f6f676c652e636173742e74702e636f6e6e6563"
        "74696f6e280032377b2274797065223a22434f4e4e454354222c226f726967696e"
        "223a7b7d2c22757365724167656e74223a2265762d6b6f6e74726f6c227d"),
    "DURUM_SOR": (
        "000000640800120873656e6465722d301a0a72656365697665722d30222375726e"
        "3a782d636173743a636f6d2e676f6f676c652e636173742e726563656976657228"
        "0032237b2274797065223a224745545f535441545553222c227265717565737449"
        "64223a317d"),
    "SES_AYARLA": (
        "0000007c0800120873656e6465722d301a0a72656365697665722d30222375726e"
        "3a782d636173743a636f6d2e676f6f676c652e636173742e726563656976657228"
        "00323b7b2274797065223a225345545f564f4c554d45222c22766f6c756d65223a"
        "7b226c6576656c223a302e31357d2c22726571756573744964223a327d"),
    "SESSIZ": (
        "0000007c0800120873656e6465722d301a0a72656365697665722d30222375726e"
        "3a782d636173743a636f6d2e676f6f676c652e636173742e726563656976657228"
        "00323b7b2274797065223a225345545f564f4c554d45222c22766f6c756d65223a"
        "7b226d75746564223a747275657d2c22726571756573744964223a337d"),
    "PONG": (
        "000000540800120873656e6465722d301a0a72656365697665722d30222775726e"
        "3a782d636173743a636f6d2e676f6f676c652e636173742e74702e686561727462"
        "6561742800320f7b2274797065223a22504f4e47227d"),
    "KAPAT": (
        "000000560800120873656e6465722d301a0a72656365697665722d30222875726e"
        "3a782d636173743a636f6d2e676f6f676c652e636173742e74702e636f6e6e6563"
        "74696f6e280032107b2274797065223a22434c4f5345227d"),
    # receiver-0 -> sender-0
    "PING_GELEN": (
        "000000540800120a72656365697665722d301a0873656e6465722d30222775726e"
        "3a782d636173743a636f6d2e676f6f676c652e636173742e74702e686561727462"
        "6561742800320f7b2274797065223a2250494e47227d"),
    # 127 bayttan uzun yuk (uzunluk iki baytli varint: 89 03) + Turkce
    # harfler (uzunluk KARAKTER degil UTF-8 BAYT sayisidir)
    "UZUN_TURKCE": (
        "000001cb0800120a72656365697665722d301a0873656e6465722d30222375726e"
        "3a782d636173743a636f6d2e676f6f676c652e636173742e726563656976657228"
        "003289037b22726571756573744964223a312c2274797065223a22524543454956"
        "45525f535441545553222c22737461747573223a7b226170706c69636174696f6e"
        "73223a5b7b226170704964223a2258222c22646973706c61794e616d65223a224d"
        "c3bc7a696b20c3a7616c617220e2809420c49fc3bcc59f69c3b6c3a7222c227374"
        "6174757354657874223a22c59e61726bc4b13a20" + "c3b6" * 80 +
        "227d5d2c22766f6c756d65223a7b22636f6e74726f6c54797065223a226d617374"
        "6572222c226c6576656c223a302e322c226d75746564223a66616c73652c227374"
        "6570496e74657276616c223a302e30317d7d7d"),
    # bildigimiz alanlardan sonra iki alan daha: continued (8) = false,
    # remaining_length (9) = 300 -> cozucu bunlari atlayabilmeli
    "EK_ALANLI": (
        "000000520800120a72656365697665722d301a0873656e6465722d30222375726e"
        "3a782d636173743a636f6d2e676f6f676c652e636173742e726563656976657228"
        "00320c7b2274797065223a2258227d400048ac02"),
}
REFERANS = {ad: bytes.fromhex(h) for ad, h in REFERANS.items()}

UZUN_YUK = {"requestId": 1, "type": "RECEIVER_STATUS", "status": {
    "applications": [{"appId": "X",
                      "displayName": "Müzik çalar — ğüşiöç",
                      "statusText": "Şarkı: " + "ö" * 80}],
    "volume": {"controlType": "master", "level": 0.2, "muted": False,
               "stepInterval": 0.01}}}


# --- kodlama: giden mesajlar referansla birebir ---

@pytest.mark.parametrize("ad,ad_alani,yuk", [
    ("BAGLAN", NS_BAGLANTI,
     {"type": "CONNECT", "origin": {}, "userAgent": "ev-kontrol"}),
    ("DURUM_SOR", NS_ALICI, {"type": "GET_STATUS", "requestId": 1}),
    ("SES_AYARLA", NS_ALICI,
     {"type": "SET_VOLUME", "volume": {"level": 0.15}, "requestId": 2}),
    ("SESSIZ", NS_ALICI,
     {"type": "SET_VOLUME", "volume": {"muted": True}, "requestId": 3}),
    ("PONG", NS_KALP, {"type": "PONG"}),
    ("KAPAT", NS_BAGLANTI, {"type": "CLOSE"}),
])
def test_giden_mesaj_referansla_birebir(ad, ad_alani, yuk):
    assert cast.mesaj_kodla(ad_alani, yuk) == REFERANS[ad]


def test_sifir_degerli_zorunlu_alanlar_yazilir():
    # protocol_version = 0 ve payload_type = 0 proto2'de `required`:
    # "sifirsa yazma" kisayolu alicinin mesaji atmasina yol acar.
    govde = cast.mesaj_kodla(NS_KALP, {"type": "PONG"})[4:]
    assert govde.startswith(b"\x08\x00\x12\x08sender-0")
    assert b"\x28\x00\x32" in govde


def test_cerceve_basligi_buyuk_uclu_govde_boyu():
    cerceve = cast.mesaj_kodla(NS_ALICI, {"type": "GET_STATUS", "requestId": 1})
    assert cerceve[:4] == b"\x00\x00\x00\x64"
    assert len(cerceve) == 4 + 0x64


def test_uzun_ve_turkce_yuk_referansla_birebir():
    # yon ters (alici -> gonderen): kaynak/hedef parametreleri de sinanir
    assert cast.mesaj_kodla(NS_ALICI, UZUN_YUK, kaynak="receiver-0",
                            hedef="sender-0") == REFERANS["UZUN_TURKCE"]


def test_cok_buyuk_mesaj_kodlanmaz():
    # Cast govdeyi 64 KiB ile sinirlar (openscreen message_framer.cc)
    with pytest.raises(cast.CastHatasi, match="buyuk"):
        cast.mesaj_kodla(NS_ALICI, {"type": "X", "dolgu": "a" * 70000})


# --- varint ---

@pytest.mark.parametrize("sayi,bayt", [
    (0, "00"), (1, "01"), (127, "7f"), (128, "8001"), (300, "ac02"),
    (393, "8903"), (16383, "ff7f"), (16384, "808001"),
])
def test_varint(sayi, bayt):
    assert cast._varint(sayi) == bytes.fromhex(bayt)
    assert cast._varint_oku(bytes.fromhex(bayt), 0) == (sayi, len(bayt) // 2)


def test_varint_bitmeyen_veri_hata():
    with pytest.raises(cast.CastHatasi):
        cast._varint_oku(b"\x80\x80", 0)      # devam biti var, bayt yok
    with pytest.raises(cast.CastHatasi):
        cast._varint_oku(b"\x80" * 11, 0)     # 10 bayttan uzun varint olmaz


# --- cozme: gelen mesajlar ---

def test_gelen_ping_cozulur():
    m = cast.mesaj_coz(REFERANS["PING_GELEN"][4:])
    assert m == {"kaynak": "receiver-0", "hedef": "sender-0",
                 "ad_alani": NS_KALP, "yuk": '{"type":"PING"}'}


def test_uzun_turkce_yuk_cozulur():
    m = cast.mesaj_coz(REFERANS["UZUN_TURKCE"][4:])
    assert json.loads(m["yuk"]) == UZUN_YUK


def test_bilinmeyen_alanlar_atlanir():
    m = cast.mesaj_coz(REFERANS["EK_ALANLI"][4:])
    assert m["ad_alani"] == NS_ALICI and m["yuk"] == '{"type":"X"}'


def test_bilinmeyen_alan_turleri_tel_turune_gore_atlanir():
    # 64 bit (tel turu 1), 32 bit (5) ve uzunluklu (2) bilinmeyen alanlar
    govde = (b"\x79" + b"\x01" * 8          # alan 15, 64 bit
             + b"\x85\x01" + b"\x02" * 4    # alan 16, 32 bit
             + b"\x8a\x01\x03abc"           # alan 17, uzunluklu
             + REFERANS["PING_GELEN"][4:])
    assert cast.mesaj_coz(govde)["yuk"] == '{"type":"PING"}'


def test_ikili_yuk_metin_sayilmaz():
    # payload_type = BINARY (1), payload_binary (alan 7) dolu
    govde = (b"\x08\x00\x12\x01a\x1a\x01b\x22\x01n\x28\x01\x3a\x02\xff\xfe")
    assert cast.mesaj_coz(govde) == {"kaynak": "a", "hedef": "b",
                                     "ad_alani": "n", "yuk": None}


@pytest.mark.parametrize("bozuk", [
    b"\x12\x08send",                 # uzunluk 8 diyor, 4 bayt var
    b"\x08",                         # varint degeri yok
    b"\x0b\x00",                     # tel turu 3 (grup): desteklenmez
    b"\x12\x02\xff\xfe",             # metin alani gecersiz UTF-8
    b"\x79\x01\x02",                 # 64 bit alan yarim
])
def test_bozuk_govde_anlasilir_hata(bozuk):
    with pytest.raises(cast.CastHatasi):
        cast.mesaj_coz(bozuk)


# --- cerceve boyu ---

def test_cerceve_boyu_okunur():
    assert cast.cerceve_boyu(b"\x00\x00\x01\xcb") == 0x1cb


@pytest.mark.parametrize("baslik", [b"\x00\x00\x00\x00",      # 0: gecersiz
                                    b"\x00\x01\x00\x01",      # 64 KiB + 1
                                    b"\xff\xff\xff\xff"])
def test_cerceve_boyu_sinir_disi_reddedilir(baslik):
    # bellek ayirmadan ONCE reddedilir: bozuk/yabanci bir karsi taraf
    # 4 GB'lik okuma baslatamaz
    with pytest.raises(cast.CastHatasi, match="cerceve"):
        cast.cerceve_boyu(baslik)


def test_cerceve_boyu_tam_sinirda_kabul():
    assert cast.cerceve_boyu(b"\x00\x01\x00\x00") == 65536
