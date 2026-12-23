"""Depodaki ornek dosyalar (ev/*.ornek.json).

Testler kullanicinin kendi dosyalarina (ev/cihazlar.json, ev/rutinler.json,
ev/odalar.json, ev/gizli.json) HIC dayanmaz: onlar kurulumda ornekten
kopyalanir, depoda yoktur. Ornek dosyalar ise depodadir ve gercek sunucu
koduyla denenir (yalniz okunur; degistiren test kopyasiyla calisir).
"""
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
CIHAZLAR = KOK / "cihazlar.ornek.json"
RUTINLER = KOK / "rutinler.ornek.json"
ODALAR = KOK / "odalar.ornek.json"
GIZLI = KOK / "gizli.ornek.json"


def hal(yol):
    """Dosyanin baytlari; yoksa None. "Test bu dosyaya dokunmadi" denetimi
    icin: once/sonra karsilastirilir (dosya makinede olsa da olmasa da)."""
    try:
        return Path(yol).read_bytes()
    except FileNotFoundError:
        return None
