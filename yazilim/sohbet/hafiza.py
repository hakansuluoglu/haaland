"""İki katmanlı hafıza:

1. Tam arşiv: her konuşma satır satır sohbet/arsiv/YYYY-AA-GG.jsonl dosyalarına
   yazılır. Claude'a gönderilmez, büyümesi serbest, git'e girmez.
2. Çalışan hafıza: tek dosya sohbet/hafiza.md, üst sınır 4000 karakter. Her
   sohbette Claude'un sistem istemine eklenir. Elle düzenlenebilir.

Sınır aşımında buradaki KABA kural en eski satırları atmaktır; akıllı
sıkıştırma oturum kapanışında Claude'a yaptırılır (beyin.ozetle).
"""
import json
from datetime import datetime
from pathlib import Path

KOK = Path(__file__).resolve().parent
HAFIZA_DOSYASI = KOK / "hafiza.md"
ARSIV_KLASORU = KOK / "arsiv"
SINIR = 4000


def hafiza_oku(dosya=HAFIZA_DOSYASI):
    dosya = Path(dosya)
    if not dosya.exists():
        return ""
    return dosya.read_text(encoding="utf-8")


def hafiza_yaz(metin, dosya=HAFIZA_DOSYASI):
    metin = _sinira_sigdir(metin)
    Path(dosya).write_text(metin, encoding="utf-8")
    return metin


def hafiza_not_ekle(not_metni, dosya=HAFIZA_DOSYASI):
    mevcut = hafiza_oku(dosya).rstrip()
    yeni = (mevcut + "\n- " + not_metni).strip()
    return hafiza_yaz(yeni, dosya)


def _sinira_sigdir(metin):
    # En ESKİ satırlar atılır: dosya kronolojik büyür, yeni bilgi sondadır.
    while len(metin) > SINIR:
        parcalar = metin.split("\n", 1)
        if len(parcalar) == 1:  # tek dev satır — kaba kes
            return metin[-SINIR:]
        metin = parcalar[1]
    return metin


def arsiv_yaz(kayit, klasor=ARSIV_KLASORU, simdi=None):
    simdi = simdi or datetime.now()
    klasor = Path(klasor)
    klasor.mkdir(parents=True, exist_ok=True)
    kayit = dict(kayit)
    kayit.setdefault("saat", simdi.strftime("%H:%M:%S"))
    dosya = klasor / (simdi.strftime("%Y-%m-%d") + ".jsonl")
    with dosya.open("a", encoding="utf-8") as f:
        f.write(json.dumps(kayit, ensure_ascii=False) + "\n")


def arsiv_oku(gun, klasor=ARSIV_KLASORU):
    dosya = Path(klasor) / (gun + ".jsonl")
    if not dosya.exists():
        return []
    return [json.loads(s) for s in dosya.read_text(encoding="utf-8").splitlines()
            if s.strip()]
