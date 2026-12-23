"""Claude istemcisi — Haaland'in dusunen beyni.

Resmi `anthropic` Python SDK'si (Messages API + streaming + tool use).
Claude Agent SDK BILINCLI kullanilmiyor: harness'i ve dosya/bash araclari bu
ise uymaz; soz kesme icin stream iptali bizim elimizde olmali.

Model notlari (guncel modeller): temperature/top_p GONDERILMEZ (400 doner);
dusunme varsayilan aciktir, gecikme icin effort=low kullanilir; max_tokens
dusunme + cevap toplamini sinirlar.

Varsayilan model Haiku 5.5: sesli asistan icin hizli ve ucuz. Daha zeki ama
daha pahali secenek: SOHBET_MODEL=claude-opus-5-5. Guncel fiyatlar icin
saglayicinin fiyat sayfasina bak (burada fiyat tutulmaz, eskir).
"""
import os
from pathlib import Path

from sohbet import hafiza

KOK = Path(__file__).resolve().parent
KARAKTER_DOSYASI = KOK / "karakter.md"
VARSAYILAN_MODEL = "claude-haiku-5-5"
MODEL = os.environ.get("SOHBET_MODEL") or VARSAYILAN_MODEL
MAKS_TOKEN = 1024  # sesli cevaplar kisa; dusunme payi da bunun icinde

ARACLAR = [
    {
        "name": "hafizaya_not",
        "description": "Calisan hafizaya kalici not ekler. Kullanici 'unutma...' "
                       "gibi hatirlanmasi gereken bir sey soyleyince kullan.",
        "input_schema": {
            "type": "object",
            "properties": {"metin": {"type": "string"}},
            "required": ["metin"],
        },
    },
    {
        "name": "bana_degil",
        "description": "Duyulan cumle sana soylenmemisse HICBIR SEY SOYLEMEDEN "
                       "bunu cagir: mikrofon televizyondaki konusmayi da duyar "
                       "(dizi repligi, haber, reklam, baglamsiz yarim cumle). "
                       "Sana yoneltilmis istek, soru ya da sohbet ise cagirma.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "oturumu_kapat",
        "description": "Kullanici vedalasinca sohbeti kapatip beklemeye don. "
                       "Once kisa bir veda cumlesi soyle, sonra bunu cagir.",
        "input_schema": {"type": "object", "properties": {}},
    },
]


def sistem_istemi(karakter_dosyasi=KARAKTER_DOSYASI):
    karakter = Path(karakter_dosyasi).read_text(encoding="utf-8")
    calisan = hafiza.hafiza_oku(hafiza.HAFIZA_DOSYASI)
    return (karakter + "\n\n## Hafızan\n\n" + (calisan or "(henüz boş)")
            + "\n\n## Şu an\n\n" + simdi_metni())


_GUNLER = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi",
           "Pazar")
_AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz",
          "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")


def simdi_metni(simdi=None):
    """Saat/tarih sorulari icin: "20 Aralık 2026 Pazar, saat 21:55"."""
    import datetime
    t = simdi or datetime.datetime.now()
    return "%d %s %d %s, saat %02d:%02d" % (
        t.day, _AYLAR[t.month - 1], t.year, _GUNLER[t.weekday()],
        t.hour, t.minute)


def _blok_metni(blok):
    """Tek bir icerik blogundan metni cikarir; metin blogu degilse "" doner.

    Iki bicimi de tanir: SDK'nin nesne bloklari (.type/.text) ve bizim
    urettigimiz sozlukler ({"type": ..., "text": ...}). tool_use/tool_result
    bloklari metin tasimaz, atlanir.
    """
    if isinstance(blok, dict):
        tur, metin = blok.get("type"), blok.get("text")
    else:
        tur, metin = getattr(blok, "type", None), getattr(blok, "text", None)
    return metin if tur == "text" and metin else ""


def _icerik_metni(icerik):
    """Mesaj icerigini duz metne cevirir.

    Icerik ya duz string'dir (normal tur) ya da blok listesidir (arac kullanan
    assistant turu ve tool_result turu). Liste durumunda YALNIZ metin bloklari
    birlestirilir — yoksa hafizaya deger bilgi tasiyan bu turler tamamen
    duserdi (ozetle butun hafiza dosyasini yeniden yazdigi icin bu, gormedigi
    notu silmesi demek olurdu).
    """
    if isinstance(icerik, str):
        return icerik
    if isinstance(icerik, list):
        return " ".join(filter(None, (_blok_metni(b) for b in icerik)))
    return ""


class Beyin:
    def __init__(self, istemci=None, araclar_yurut=None, model=MODEL,
                 sistem=sistem_istemi, ek_araclar=None):
        """ek_araclar: ARACLAR'a eklenecek opsiyonel arac tanimlari (orn. ev
        katmaninin `ev_kontrol`u). Yurutuculeri araclar_yurut'a ayni adla
        verilir. Liste oturum boyunca SABIT kalmali (istek on-eki degismesin)."""
        if istemci is None:
            import anthropic  # tembel: yalniz gercek kullanimda gerekli
            istemci = anthropic.Anthropic()
        self._istemci = istemci
        self._araclar = araclar_yurut or {}
        self._arac_tanimlari = ARACLAR + list(ek_araclar or [])
        self._model = model
        self._sistem = sistem

    def konus(self, mesajlar, cumle_ver, iptal=None):
        """Streaming cevap uretir; tamamlanan her cumleyi cumle_ver'e aninda
        verir (TTS kuyruguna). Arac cagrilarini yurutup donguyu surdurur.

        iptal (threading.Event): set edilirse akis kapatilir (soz kesme).
        Doner: {"metin": soylenen tum metin, "kapat": oturumu_kapat cagrildi
        mi, "iptal": yarim mi kaldi, "ara": bu turun arac mesajlari}

        "metin" tanimi: cumle_ver'e VERILMIS tam cumlelerin birlesimi. Iptal
        yolunda ayirici tamponunda kalan yarim cumle bilincli olarak dusulur —
        soylenmemis metni geri vermek yaniltici olur. Gecmise zaten bu deger
        degil, calicinin gercekten seslendirdigi cumleler (soylenenler) yazilir.
        """
        from ses import tts  # dongusel import onlemi: ses -> sohbet da var
        mesajlar = list(mesajlar)
        ayirici = tts.CumleAyirici()
        parcalar = []
        kapat = False
        # Bu turda uretilen arac mesajlari (assistant tool_use + user
        # tool_result). Gecmise yazilsin diye geri verilir: yoksa sonraki
        # turda model yaptigi isin kaydini goremez, "yapmadan yaptim demisim"
        # sanip ozur diler ve isi tekrarlar (canli testte yasandi).
        ara = []

        def cumleleri_ver(cumleler):
            for cumle in cumleler:
                parcalar.append(cumle)
                cumle_ver(cumle)

        # Sistem istemi tur basina BIR kez kurulur: icinde saat ve hafiza var;
        # arac dongusunun ortasinda degisirse API, dusunme blogunu "baska
        # konusmaya ait" diye reddeder (400).
        sistem = self._sistem()
        while True:
            with self._istemci.messages.stream(
                model=self._model,
                max_tokens=MAKS_TOKEN,
                output_config={"effort": "low"},  # sesli sohbet: dusuk gecikme
                system=sistem,
                tools=self._arac_tanimlari,
                messages=mesajlar,
            ) as akis:
                for olay in akis:
                    if iptal is not None and iptal.is_set():
                        akis.close()
                        # iptal yolunda metin = TTS'e verilmis tam cumleler;
                        # yarim tampon bilincli duser (gecmise soylenenler
                        # yazilir). Bu yuzden burada ayirici.bitir() YOK.
                        return {"metin": " ".join(parcalar), "kapat": kapat,
                                "iptal": True, "ara": ara}
                    if (olay.type == "content_block_delta"
                            and olay.delta.type == "text_delta"):
                        cumleleri_ver(ayirici.besle(olay.delta.text))
                # SIRA ONEMLI: get_final_message() ancak dongu akisi TAMAMEN
                # tukettikten sonra cagrilabilir; close()'dan sonra gercek SDK
                # hata firlatir (sahte istemci bunu gizler). Bu yuzden iptal
                # yolu yukarida return eder, buraya hic gelmez.
                son = akis.get_final_message()
            cumleleri_ver(ayirici.bitir())
            if son.stop_reason != "tool_use":
                return {"metin": " ".join(parcalar), "kapat": kapat,
                        "iptal": False, "ara": ara}
            mesajlar.append({"role": "assistant", "content": son.content})
            # Gecmise dusunme bloklari OLMADAN yazilir: bu bloklar uretildikleri
            # konusma on-ekine baglidir; sonraki turda sistem istemi (saat,
            # hafiza) ya da kirpilan gecmis degisince API 400 verir ("beynim
            # yorgun" — canli testte yasandi). Tur icinde (mesajlar) tam kalir.
            ara.append({"role": "assistant", "content": [
                b for b in son.content
                if getattr(b, "type", None) not in ("thinking", "redacted_thinking")]})
            sonuclar = []
            for blok in son.content:
                if getattr(blok, "type", None) != "tool_use":
                    continue
                if blok.name == "bana_degil":
                    # Cumle TV'den / arka plandan: cevap yok, ikinci istek yok.
                    return {"metin": " ".join(parcalar), "kapat": kapat,
                            "iptal": False, "ara": [], "yoksay": True}
                if blok.name == "oturumu_kapat":
                    kapat = True
                    cikti = "tamam, kapaniyor"
                else:
                    yurut = self._araclar.get(blok.name)
                    if yurut is None:
                        cikti = "bilinmeyen arac: " + blok.name
                    else:
                        try:
                            cikti = yurut(blok.input)
                        except Exception as hata:
                            cikti = "hata: " + str(hata)
                sonuclar.append({"type": "tool_result", "tool_use_id": blok.id,
                                 "content": str(cikti)})
            mesajlar.append({"role": "user", "content": sonuclar})
            ara.append(mesajlar[-1])

    def ozetle(self, mesajlar):
        """Oturum kapanisi: 'bu konusmadan hatirlamaya deger ne var?' sorup
        calisan hafizanin YENI TAM halini yazar; yeni metni dondurur."""
        satirlar = []
        for m in mesajlar:
            metin = _icerik_metni(m.get("content"))
            if metin:
                satirlar.append("%s: %s" % (m.get("role", "?"), metin))
        gecmis = "\n".join(satirlar)
        yanit = self._istemci.messages.create(
            model=self._model,
            max_tokens=MAKS_TOKEN,
            output_config={"effort": "low"},
            system="Kisa, maddeli ve Turkce yaz.",
            messages=[{"role": "user", "content":
                "Ev asistani Haaland'in calisan hafizasinin su anki hali:\n\n"
                + (hafiza.hafiza_oku(hafiza.HAFIZA_DOSYASI) or "(bos)")
                + "\n\nAz once su konusma gecti:\n\n" + gecmis
                + "\n\nHatirlamaya deger yeni bilgiler varsa hafizayi "
                  "guncelle; onemsizlesen eski satirlari sikistir ya da sil. "
                  "En fazla %d karakter. YALNIZ hafizanin yeni tam halini "
                  "yaz, baska hicbir sey yazma." % hafiza.SINIR}],
        )
        yeni = "".join(getattr(b, "text", "")
                       for b in yanit.content
                       if getattr(b, "type", None) == "text").strip()
        if yeni:
            hafiza.hafiza_yaz(yeni, hafiza.HAFIZA_DOSYASI)
        return yeni
