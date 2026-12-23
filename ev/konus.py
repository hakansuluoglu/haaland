"""POST /konus — telefondan / Mac'ten bas-konus SESLI sohbet (Okay Nabu'nun
telefondaki hali).

Ev sunucusu burada konusma tanima, Claude ya da TTS CALISTIRMAZ: govdeyi
denetler ve bu makinedeki dinleyiciye (yazilim/ses/telefon.py, yalniz
127.0.0.1:SES_KONUS_PORT, vars. 8759) aynen iletir. Dinleyici sesi ses
dugumundeki cumleyle AYNI yoldan isler (ses komutlari -> ev komutlari ->
Claude + ev araclari, ayni hafiza / oturum) ve cevabi telefona ses olarak
dondurur; ses dugumunden hicbir sey calmaz. Bu modul saftir: yalniz stdlib,
`yazilim/` ice aktarilmaz.

Kim kullanir: yalniz yonetici, izinli ve ev halki (Claude / ElevenLabs
parasi harcar). Misafir bilinmeyen yolla AYNI 404'u alir; kilit kipi ve ev
kapisi her yol gibi gecerlidir (sunucu._isle). Istegin duzeyi dinleyiciye
X-Ev-Duzey ile gider; ev halkinin turunda dinleyici ev sunucusuna (komut,
Claude'un ev araci) ayni isaretle doner ve `ozel` cihazlar (kamera) o turda
da gorunmez.

SOZLESME (Swift istemcisi icin)
  istek    POST /konus, Content-Type: audio/wav (audio/x-wav, audio/wave da
           olur), Content-Length ZORUNLU (parcali / chunked yukleme 400 alir:
           URLSession'da httpBodyStream degil httpBody / uploadTask(fromData:)
           kullan), govde: RIFF/WAVE, PCM 16 bit, mono, 16000 Hz, en az 0,1 sn,
           en cok SURE_SINIRI_SN (30) sn. fmt ile data arasindaki ek parcalar
           (iOS'un FLLR dolgusu) sorun degil.
  200      {"durum": "tamam" | "bos" | "sinir" | "hata",
            "duyulan": "<yaziya dokulen soz; bossa ''>",
            "cevap":   "<Haaland'in cevabi; bos olabilir>",
            "ses":     "<cevabin base64 MP3'u>" | null,
            "devam":   true | false,
            "yol":     "sohbet" | "ev" | "ses" | "muzik" | null,
            "degisen": [{"kimlik", "ad", "tur", "ozet"}, ...]}   (ISTEGE BAGLI)
             durum  tamam: cumle islendi. bos: soz anlasilamadi (sessizlik,
                    gurultu) — cevap "Seni duyamadım." gibi. sinir: gunluk
                    bulut siniri doldu (STT'ye gidilmedi). hata: beyin /
                    yol cevap veremedi, cevap ozur cumlesi.
             ses    null ise sunucu sesi uretemedi (ElevenLabs anahtari yok
                    ya da ariza): uygulama `cevap`i yazi olarak gosterir /
                    kendi sesiyle okur. durum "sinir"de ses hep null.
             devam  Haaland soru sordu ("Hangi ışığı?"): uygulama bir sonraki
                    kaydi hemen acabilir. Oturum (hafiza baglami) ses
                    dugumuyle ortaktir ve son konusmadan SOHBET_ZAMANASIMI_SN
                    sonra kapanir.
             yol    cumleyi hangi katman isledi (hata ayiklama icin).
             degisen  bu turda GERCEKTEN degisen cihazlar, ilk degisen
                    basta, en cok 8. Hicbir sey degismediyse alan YOK (eski
                    istemci etkilenmez). Hem hizli ev komutu hem Claude'un
                    ev_kontrol araci sayilir; okuma ("durum"), hata veren,
                    atlanan eylem sayilmaz.
                    kimlik  cihazin kayit kimligi (panelVurgula'ya verilir)
                    ad      cihazin adi ("Tavan ışığı"), en cok 40 harf
                    tur     cihaz turu: "isik" | "klima" | "tv" | "soundbar"
                            | "temizleyici" | "supurge" | "kahve" | ... ya
                            da "rutin"
                    ozet    kisa deger, en cok 24 harf: "%80", "Kapalı",
                            "22°", "Açık", "Kademe 1", "Ses 15", "Netflix"
                    cihazlar  YALNIZ tur "rutin"de: rutinin dokundugu
                            cihazlarin kimlikleri; ozet "6 cihaz", ad rutinin
                            basligi ("Film modu"), kimlik rutinin kimligi.
                    Ozet, komut degeri kesin belirliyorsa komuttan (kapat,
                    parlaklik 80), degilse yazmadan sonra okunan cihaz
                    durumundan (ac -> isigin parlakligi), o da 2 sn icinde
                    gelmezse komuttan (ev/degisen.py). Erisim: liste istegin
                    duzeyiyle kurulur VE telefona gitmeden yeniden suzulur;
                    ev halkina `ozel` cihaz (kamera) adiyla bile gitmez.
                    Ornek: [{"kimlik": "tavan", "ad": "Tavan ışığı",
                    "tur": "isik", "ozet": "%80"}] ya da [{"kimlik":
                    "film_modu", "ad": "Film modu", "tur": "rutin", "ozet":
                    "6 cihaz", "cihazlar": ["tv", "tavan", ...]}]
  400      {"hata": "..."}  WAV degil / bicim yanlis / cok kisa / kirpik
  404      {"hata": "boyle bir yol yok"}  misafir (yol yok gibi)
  403      kilit kipi ya da ev kapisi (her yol gibi)
  409      {"hata": "Şu an başka bir konuşma sürüyor.", "mesgul": true}
           ses dugumunde ya da baska bir telefonda tur suruyor; hemen doner.
  413      {"hata": "..."}  govde GOVDE_SINIRI'ndan buyuk ya da kayit 30 sn'den uzun
  415      {"hata": "..."}  Content-Type audio/wav degil
  503      {"hata": KAPALI}  dinleyici calismiyor / sesli sohbet kapali
  504      {"hata": ZAMAN_ASIMI}  cevap zamaninda gelmedi. DIKKAT: tur basladiysa
           komut / Claude araci uygulanmis olabilir; istemci kendiliginden
           TEKRAR YOLLAMAMALI.
  502      {"hata": "..."}  dinleyiciden beklenmeyen yanit
  Istemci zaman asimi en az 100 sn olmali (STT + Claude + arac + TTS).
"""
import io
import json
import os
import struct
import urllib.error
import urllib.request
import wave

VARSAYILAN_PORT = 8759  # 8758 muzik kumandasinin (ses/muzik_modu.py)
ORNEK_HIZI = 16000
SURE_SINIRI_SN = 30
EN_KISA_SN = 0.1
# 30 sn x 16000 x 2 bayt + baslik ve ek parcalar icin pay
GOVDE_SINIRI = SURE_SINIRI_SN * ORNEK_HIZI * 2 + 8192
# STT (~2 sn) + Claude (arac turlariyla ~20 sn) + TTS (~3 sn); dinleyicinin
# kendi beklemesinden (telefon.BEKLEME_SN) biraz uzun.
ILETIM_ZAMANASIMI_SN = 90
TURLER = ("audio/wav", "audio/x-wav", "audio/wave")
# Istegin duzeyi dinleyiciye bu baslikla gider; dinleyici ev sunucusuna
# AYNI baslikla doner (erisim.DUSURME_BASLIGI ile ayni ad).
DUZEY_BASLIGI = "X-Ev-Duzey"

KAPALI = "Sesli sohbet şu an kapalı (dinleyici çalışmıyor)."
ZAMAN_ASIMI = "Cevap zamanında gelmedi, birazdan tekrar dene."
BEKLENMEYEN = "Dinleyiciden beklenmeyen yanıt geldi."
# Dinleyicinin kodlari oldugu gibi gecer; gerisi 502.
_GECEN_KODLAR = (200, 400, 409, 413, 415, 503, 504)


class Gecersiz(ValueError):
    """Govde kabul edilmedi; `kod` istemciye donecek HTTP kodu."""

    def __init__(self, mesaj, kod=400):
        super().__init__(mesaj)
        self.kod = kod


def port_oku(ortam=os.environ):
    """Dinleyicinin telefon kapisi. "0" / "kapali": sesli sohbet kapali
    (None). Sayi degilse varsayilan."""
    ham = (ortam.get("SES_KONUS_PORT") or "").strip().lower()
    if ham in ("0", "kapali", "kapalı"):
        return None
    if ham.isdigit() and 0 < int(ham) < 65536:
        return int(ham)
    return VARSAYILAN_PORT


def tur_gecerli(baslik):
    return (baslik or "").split(";")[0].strip().lower() in TURLER


def wav_denetle(govde):
    """Govde 16 kHz / mono / 16 bit PCM WAV mi? Suresini (sn) doner; degilse
    Gecersiz (400, uzunsa 413). Parcalari stdlib `wave` okur."""
    try:
        with wave.open(io.BytesIO(govde), "rb") as w:
            kanal, genislik = w.getnchannels(), w.getsampwidth()
            hiz, kare = w.getframerate(), w.getnframes()
            if (kanal, genislik, hiz) != (1, 2, ORNEK_HIZI):
                raise Gecersiz("ses 16 kHz, mono, 16 bit PCM olmalı")
            if kare > SURE_SINIRI_SN * ORNEK_HIZI:
                raise Gecersiz("kayıt en çok %d saniye olabilir"
                               % SURE_SINIRI_SN, 413)
            veri = w.readframes(kare)
    except Gecersiz:
        raise
    except (wave.Error, EOFError, ValueError, struct.error):
        raise Gecersiz("gövde geçerli bir WAV değil")
    if len(veri) != kare * 2:
        raise Gecersiz("WAV verisi eksik")
    if kare < EN_KISA_SN * ORNEK_HIZI:
        raise Gecersiz("kayıt çok kısa")
    return kare / ORNEK_HIZI


class Iletici:
    """Govdeyi bu makinedeki dinleyiciye iletir: (kod, yanit sozlugu).
    Adres SABIT 127.0.0.1 — yalniz kapi ayarlanir."""

    def __init__(self, port=VARSAYILAN_PORT, ac=urllib.request.urlopen):
        self._url = "http://127.0.0.1:%d/konus" % port
        self._ac = ac

    def __call__(self, govde, duzey=None):
        """duzey: istegin erisim duzeyi; dinleyiciye DUZEY_BASLIGI ile
        gider (ev halkinin turunda dinleyici ev sunucusuna indirilmis
        duzeyle doner)."""
        basliklar = {"Content-Type": "audio/wav"}
        if duzey:
            basliklar[DUZEY_BASLIGI] = duzey
        istek = urllib.request.Request(
            self._url, data=govde, method="POST", headers=basliklar)
        try:
            with self._ac(istek, timeout=ILETIM_ZAMANASIMI_SN) as yanit:
                kod, ham = yanit.status, yanit.read()
        except urllib.error.HTTPError as hata:
            kod, ham = hata.code, hata.read()
        except urllib.error.URLError as hata:
            if isinstance(hata.reason, TimeoutError):
                return 504, {"hata": ZAMAN_ASIMI}
            return 503, {"hata": KAPALI}
        except TimeoutError:
            return 504, {"hata": ZAMAN_ASIMI}
        except OSError:
            return 503, {"hata": KAPALI}
        try:
            yanit = json.loads(ham.decode("utf-8"))
        except ValueError:
            return 502, {"hata": BEKLENMEYEN}
        if kod not in _GECEN_KODLAR or not isinstance(yanit, dict):
            return 502, {"hata": BEKLENMEYEN}
        return kod, yanit
