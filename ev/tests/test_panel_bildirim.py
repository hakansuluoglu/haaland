"""Alttaki bildirim (ornegin "Parlaklik %82 · Geri al") icin sayfa testleri.

Bildirim elle itilir (asagi ya da yana), kisa surede kendi kapanir ve
surukleme "Geri al"a basmis sayilmaz. Davranisin kendisi tarayicida denenir;
burada sayfanin o parcalari tasidigi sabitlenir.
"""
import re

from ev import sunucu

SAYFA = (sunucu.KOK / "panel.html").read_text(encoding="utf-8")
STIL = SAYFA[SAYFA.index("<style>"):SAYFA.index("</style>")]
BETIK = SAYFA[SAYFA.index("// --- bildirim ---"):
              SAYFA.index("function hataGoster(metin)")]


def _kural(secici):
    return re.search(re.escape(secici) + r"\{([^{}]*)\}", STIL).group(1)


def test_bildirim_parmakla_itilirken_sayfa_kaymaz():
    """Parmak bildirimin ustundeyken sayfa kaymaz, metin secilmez."""
    kural = _kural(".bildirim")
    assert "touch-action:none" in kural
    assert "user-select:none" in kural


def test_surukleme_sirasinda_gecis_yok():
    """Suruklerken bildirim parmagi gecikmesiz izler."""
    assert "transition:none" in _kural(".bildirim.suruk")


def test_bildirim_isaretci_olaylarini_dinler():
    for olay in ("pointerdown", "pointermove", "pointerup", "pointercancel"):
        assert '"%s"' % olay in BETIK


def test_surukleme_geri_al_dugmesine_basmis_sayilmaz():
    """Suruklemenin ardindan gelen tik yakalama asamasinda yutulur."""
    assert re.search(r'addEventListener\("click",[\s\S]*?stopPropagation'
                     r'[\s\S]*?\}, true\)', BETIK)


def test_bildirim_sureleri():
    """Geri almali 4 sn, duz bilgi 2,6 sn; hata okunacak kadar (8 sn) kalir."""
    assert "secenek.hata ? 8000 : secenek.geri ? 4000 : 2600" in BETIK


def test_yeni_bildirim_itilmis_olanin_izini_siler():
    """Itilirken gelen yeni bildirim yarim kalmis konumu devralmaz."""
    bildir = BETIK[BETIK.index("function bildir(metin, secenek)"):
                   BETIK.index("function bildirimKapat()")]
    assert "bildirimSifirla(b)" in bildir
