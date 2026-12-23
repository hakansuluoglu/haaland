"""Alttan acilan yapragi asagi cekip kapatma icin sayfa testleri.

Davranisin kendisi (cekme, yarim birakma, hizli itme, kaydiricilarin ve basili
tutulan dugmelerin korunmasi) tarayicida denenir; burada sayfanin o parcalari
tasidigi ve koruma kurallarinin yerinde durdugu sabitlenir.
"""
import re

from ev import sunucu

SAYFA = (sunucu.KOK / "panel.html").read_text(encoding="utf-8")
BETIK = SAYFA[SAYFA.index("// --- yapragi asagi cekip kapatma (dokunmatik) ---"):
              SAYFA.index("// s: {guc (oge), baslik, alt, geri (islev), sag: [oge]}")]


def _islev(ad):
    i = SAYFA.index("function %s(" % ad)
    return SAYFA[i:SAYFA.index("\n}\n", i)]


def test_yaprak_dokunma_olaylarini_dinler():
    for olay in ("touchstart", "touchmove", "touchend", "touchcancel"):
        assert 'yaprak.addEventListener("%s"' % olay in BETIK


def test_cekme_icerigin_kaymasini_durdurabilir():
    """touchmove edilgen degildir: cekerken icerik kaymaz, sayfa esnemez."""
    assert re.search(r'addEventListener\("touchmove",[\s\S]*?preventDefault\(\)'
                     r'[\s\S]*?\{passive: false\}', BETIK)


def test_genis_ekranda_cekme_yok():
    """Genis ekranda yaprak ortada bir penceredir."""
    assert "GENIS.matches" in BETIK


def test_icerik_kaydirilmissa_cekme_baslamaz():
    assert "c.bastan || yaprak.scrollTop <= 0" in BETIK


def test_basili_tutulan_dugme_varken_cekme_baslamaz():
    """Basili tutunca calisan dugmeler (temizligi baslat, TV'yi kapat, ses)
    cekme sirasinda ateslenmesin: o an basili bir sey varsa yaprak cekilmez."""
    assert 'querySelector(".tutuluyor,.basildi")' in BETIK


def test_kendi_suruklemesi_olan_denetim_yapragi_cekmez():
    """Kaydirici, dokunmatik yuzey, kadran (touch-action'i dikey kaydirmaya
    izin vermeyenler) ve yazi kutulari cekmeyi baslatmaz."""
    govde = _islev("yaprakCekilebilir")
    assert 'ta === "none"' in govde
    assert '"input,textarea,select"' in govde
    assert "scrollTop > 0" in govde


def test_ac_ve_kapat_yarim_cekmenin_izini_siler():
    """Cekilirken baska bir yaprak acilirsa ya da yaprak kapanirsa eski
    konum yeni yapraga kalmaz."""
    assert "yaprakCekSifirla();" in _islev("yaprakAc")
    assert "yaprakCekSifirla();" in _islev("yaprakKapat")


def test_dokunusu_sahiplenen_denetim_yapragi_cekmez():
    """Klima kadrani touchstart'i kendisi keser (Safari SVG'de touch-action'a
    guvenilmez): sahiplenilmis dokunus yapragi cekmez."""
    bas = BETIK[BETIK.index('yaprak.addEventListener("touchstart"'):
                BETIK.index('yaprak.addEventListener("touchmove"')]
    assert "if (olay.defaultPrevented) return;" in bas
