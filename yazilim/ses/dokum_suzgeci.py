"""Soz OLMAYAN dokumleri ayiklar: STT'nin sessizlik/tikirtidan uydurdugu
kelimeler, dolgu sesleri, yalniz noktalama ve uyandirma sozcugunun tekrari.

Neden (canli kayit): 0.027 seviyesinde iki parcalik bir tikirti
STT'den "Nothing." olarak dondu; uyandirma sozcugunu tekrarlayan kullanici
"Okey Alan. Okey Alan." diye yaziya dokuldu. Ikisi de Claude'a gitti
(bekleme + ucret), Claude "bana soylenmedi" dedi ve sesli "Efendim?"
tetiklendi. Bu suzgec onlari bos dokum gibi islettirir: cumle sessizce
atilir, tur dinlemeye devam eder.

Bilerek DAR tutulur: cumlenin TAMAMI listedeki bir kalipsa atilir; icinde
baska kelime olan cumleye dokunulmaz ("nothing else matters çal"). Tek/iki
kelimelik gercek sozler ("Kapat.", "Evet", "Okay", "Hı hı", "Teşekkürler")
listede yoktur ve atilmaz — uzunluga gore eleme YAPILMAZ.

Listeler OLCULENLE sinirlidir: UYDURMALAR'da yalniz kayitta gorulen kalip
var; yeni bir uydurma kayitta gorulurse eklenir. DOLGULAR kayitta
gorulmedi; yalniz hicbir kosulda soz/cevap olamayacak tereddut sesleri
alindi ("hı", "e", "ah", "şey" gibi cevap/unlem olabilenler bilerek yok).

Atilan dokumden sonra tur dinlemeye devam eder; kullanici yine susarsa
normal akis isler ("Efendim?" denmemisse denir, sonra tur kapanir). Yani
kazanc Claude cagrisi ve beklemesidir, "Efendim?" degil.
"""
from ses import komut

# STT'nin konusma olmayan sesten urettigi bilinen kaliplar (tum cumle).
UYDURMALAR = {
    "nothing",   # canli kayit: 0.027 seviyesinde tikirti
}
# Tereddut sesleri: cumle YALNIZ bunlardan olusuyorsa soz degildir.
DOLGULAR = {"hmm", "hm", "mm", "mmm", "ıı", "ııı", "eee", "öhö"}
# Uyandirma sozcugu ("Okay Nabu") ve yaziya dokulurken gorulen bicimleri.
_OKAY = {"okay", "okey", "ok", "oke", "okei"}
_NABU = {"nabu", "nabo", "naboo", "nabuu", "nabi", "alan"}


def _kelimeler(metin):
    return komut._kelimelere_ayir(metin.translate(komut._TR_INDIR).lower())


def _uyandirma_mi(kelimeler):
    """Cumle yalniz uyandirma sozcugunden olusuyor (bir ya da birkac kez).
    "Okay" tek basina bir cevaptir, atilmaz; "okay ışığı kapat" komuttur."""
    kume = set(kelimeler)
    return (len(kelimeler) >= 2 and bool(kume & _OKAY) and bool(kume & _NABU)
            and all(k in _OKAY or k in _NABU for k in kelimeler))


def neden(metin):
    """Dokum soz degilse nedeni ("uydurma" | "dolgu" | "noktalama" |
    "uyandirma"), soz ise None. Bos metin None doner (dinleyici ayrica ele
    alir)."""
    if not metin or not metin.strip():
        return None
    kelimeler = _kelimeler(metin)
    if not kelimeler:
        # Rakam iceren dokum ("5", "yüzde 40") soz olabilir; yalniz
        # noktalama ise degildir.
        return None if any(h.isdigit() for h in metin) else "noktalama"
    if any(h.isdigit() for h in metin):
        return None
    if " ".join(kelimeler) in UYDURMALAR:
        return "uydurma"
    if all(k in DOLGULAR for k in kelimeler):
        return "dolgu"
    if _uyandirma_mi(kelimeler):
        return "uyandirma"
    return None
