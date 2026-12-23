"""Odayi yana kaydirip degistirme icin sayfa testleri.

Davranisin kendisi (parmagi izleme, komsu odaya gecis, uclarda esneme, lamba
kutucugu ve seritlerle cakismama) tarayicida denenir; burada sayfanin o
parcalari tasidigi ve koruma kurallarinin yerinde durdugu sabitlenir.
"""
import re

from ev import sunucu

SAYFA = (sunucu.KOK / "panel.html").read_text(encoding="utf-8")
STIL = SAYFA[SAYFA.index("<style>"):SAYFA.index("</style>")]
BETIK = SAYFA[SAYFA.index("// --- odayi yana kaydirip degistirme"):
              SAYFA.index('// Ustteki oda sekmeleri + "butun odalar"')]


def _islev(ad):
    i = SAYFA.index("function %s(" % ad)
    return SAYFA[i:SAYFA.index("\n}\n", i)]


def test_sekmeler_yerinde_icerik_kayar():
    """Kayan, sekmeler disindaki her seydir; suruklerken soldurma yok."""
    assert ".uyg.kayiyor>:not(.odalar){transform:translateX(var(--kx,0px))}" in STIL
    assert ".uyg.kayiyor.gecis>:not(.odalar){transition:transform" in STIL


def test_gecis_sayfa_cevirir_gibi():
    """Cikan odanin goruntusu (kopya) kaydigi yone cikar, yeni oda onun
    bitisiginden ayni hareketle girer: sola kaydirinca sagdan, saga
    kaydirinca soldan. Hareket acik baslangic / bitisle verilir (yeni gorunen
    kroki de digerleriyle ayni yerden baslar)."""
    bitir = _islev("odaKayBitir")
    assert "const yon = ileri ? 1 : -1;" in bitir
    assert '"translateX(" + (-yon * en) + "px)"' in bitir          # eski: ters yana
    assert '"translateX(" + (c.dx + yon * en) + "px)"' in bitir   # yeni: bitisikten
    assert bitir.index("odaHayaleti(u)") < bitir.index("odaSec(komsu.kimlik)")
    assert "AZ_HAREKET.matches" in bitir                           # az hareket: gecis yok
    hayalet = _islev("odaHayaleti")
    assert 'h.removeAttribute("id")' in hayalet and "ic.inert = true" in hayalet
    assert "document.body.appendChild(kap)" in hayalet             # belgenin sonunda
    assert ".oda-hayalet-kap{position:fixed" in STIL and "pointer-events:none" in STIL
    assert ".oda-hayalet>.odalar{visibility:hidden}" in STIL       # sekmeler canli kalir
    assert 'querySelector(".oda-hayalet-kap")' in _islev("odaKayTemizle")


def test_odanin_altindaki_bos_alandan_da_kaydirilir():
    """Kisa odada (mutfak) icerigin altinda kalan bos alan da kaydirir:
    dinleyiciler belgededir; ustteki katmanlar (serit, bildirim, uyari) haric."""
    bas = BETIK[BETIK.index('document.addEventListener("touchstart"'):
                BETIK.index('document.addEventListener("touchmove"')]
    assert "t !== document.body && t !== document.documentElement" in bas
    assert '$("kapali").hidden' in bas


def test_dokunma_olaylari_ve_dikey_kaydirmanin_korunmasi():
    for olay in ("touchstart", "touchmove", "touchend", "touchcancel"):
        assert 'document.addEventListener("%s"' % olay in BETIK
    # yalniz yana harekette sayfanin kaymasi durdurulur; capraz baslayan
    # kaydirma da yana sayilir (esik 1'in altinda), belirgin dikey sayilmaz
    assert "Math.abs(hx) > Math.abs(hy) * ODA_KAY_EGIM" in BETIK
    egim = float(re.search(r"const ODA_KAY_EGIM = ([0-9.]+);", BETIK).group(1))
    assert 0.6 <= egim < 1
    assert re.search(r'addEventListener\("touchmove",[\s\S]*?preventDefault\(\)'
                     r'[\s\S]*?\{passive: false\}', BETIK)


def test_kaydirma_baslamayan_yerler():
    """Acik yaprak, genis duzen, tek oda, ekran kenari, baska bir denetimin
    sahiplendigi dokunus ve yana suruklemeyi bekleyen kutucuk."""
    bas = BETIK[BETIK.index('document.addEventListener("touchstart"'):
                BETIK.index('document.addEventListener("touchmove"')]
    for kosul in ("acikYaprak", "GENIS.matches", "odaListesi.length < 2",
                  "olay.defaultPrevented", "surukAday", "ODA_KAY_KENAR"):
        assert kosul in bas, kosul
    olur = _islev("odaKayOlur")
    assert 'closest(".odalar")' in olur            # sekme seridi
    assert "scrollWidth > o.clientWidth + 1" in olur   # yana kayan seritler


def test_kutucuk_kaydiricisi_dokunusu_isaretler():
    """Lamba / ses kutucugu yana suruklemeyi kendi kullanir: dokunus onda
    baslayinca `surukAday` dolar, bitince bosalir."""
    bagla = _islev("surukleBagla")
    assert "surukAday = oge;" in bagla
    assert "if (surukAday === oge) surukAday = null;" in bagla


def test_uc_odada_esner_basa_sarmaz():
    assert "odaListesi[sira - 1] || null" in BETIK
    assert "odaListesi[sira + 1] || null" in BETIK
    assert "dx *= 0.25" in BETIK
    assert "!komsu" in _islev("odaKayBitir")


def test_kaydirmanin_ardindan_gelen_tik_yutulur():
    assert re.search(r'addEventListener\("click",[\s\S]*?odaKaySonu[\s\S]*?'
                     r'stopPropagation[\s\S]*?\}, true\)', BETIK)
    assert "sonSurukleme = odaKaySonu;" in _islev("odaKayBitir")


def test_uzun_basis_sayaci_birakilir():
    """Kaydirma baslayinca dokunulan ogeye pointercancel gider: krokide
    uzun basis yapragi kaydirirken acilmaz."""
    assert 'new PointerEvent("pointercancel", {bubbles: true})' in BETIK


def test_eski_dokunustan_kalan_isaret_kaydirmayi_kilitlemez():
    """Kutucuk dokunus surerken yeniden kurulursa `surukAday` bosalmaz; yeni
    dokunus o kutucukta baslamadiysa isaret silinir."""
    assert "if (surukAday && !surukAday.contains(olay.target)) surukAday = null;" in BETIK


def test_ustteki_kroki_seridi_odayla_birlikte_kayar():
    """Sayfa asagi kaydirilmisken ustte duran kroki seridi #uyg'un disindadir:
    suruklerken odayla birlikte kayar, sayfa cevrilirken kopyasi eski odayla
    cikar, canlisi kendi gecisiyle araya girmeden kapanir."""
    assert ".serit.anlik{transition:none}" in STIL
    assert '$("serit").style.transform = "translateX(" + Math.round(dx) + "px)"' in BETIK
    hayalet = _islev("odaHayaleti")
    assert 'serit.classList.contains("acik")' in hayalet and "serit.cloneNode(true)" in hayalet
    bitir = _islev("odaKayBitir")
    assert bitir.index("odaSec(komsu.kimlik)") < bitir.index("seritGuncelle()")
    assert '$("serit").classList.remove("anlik")' in _islev("odaKayTemizle")


def test_art_arda_kaydirmada_beklenmez():
    """Gecis surerken gelen yeni dokunus yok sayilmaz: suren gecis aninda
    tamamlanir (hareketler iptal, kopya silinir) ve kaydirma baslar."""
    bas = BETIK[BETIK.index('document.addEventListener("touchstart"'):
                BETIK.index('document.addEventListener("touchmove"')]
    assert "if (odaKayZaman) odaKayHemenBitir();" in bas
    assert "odaKayZaman ||" not in bas
    hemen = _islev("odaKayHemenBitir")
    assert "a.cancel()" in hemen and "odaKayTemizle();" in hemen
