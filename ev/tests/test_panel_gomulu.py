"""Panelin uygulama icindeki hali (?gomulu=1) icin sayfa testleri.

Haaland uygulamasi (Mac, ileride iPhone) paneli bir web gorunumune
`/?gomulu=1` ile gomer. O zaman: tema hep koyu, guvenli alan bosluklari 0,
alttaki konsol/dugme icin `--gomulu-alt`, 860 px'ten itibaren orta duzen ve
uygulamanin cagirdigi `panelVurgula(kimlik)`. Parametre yoksa sayfa bugunku
gibi kalir: yeni kurallarin hepsi `:root.gomulu` altindadir.
"""
import re

from ev import sunucu

SAYFA = (sunucu.KOK / "panel.html").read_text(encoding="utf-8")
BAS, _, GOVDE = SAYFA.partition("</head>")
STIL = SAYFA[SAYFA.index("<style>"):SAYFA.index("</style>")]


def _blok(metin, bas):
    """`bas` ile baslayan { ... } blogunun icini (dengeli parantezle) doner."""
    i = metin.index(bas)
    j = metin.index("{", i)
    derinlik = 0
    for k in range(j, len(metin)):
        if metin[k] == "{":
            derinlik += 1
        elif metin[k] == "}":
            derinlik -= 1
            if derinlik == 0:
                return metin[j + 1:k]
    raise AssertionError("kapanmayan blok: " + bas)


def _kurallar(blok):
    """Blogun icindeki (secici, govde) ciftleri."""
    return re.findall(r"([^{}]+)\{([^{}]*)\}", blok)


def test_gomulu_isareti_ilk_cizimden_once_konur():
    """Isaret <head>'de, stilden once konur: tema bir an acik gorunmez."""
    betik = BAS.index("<script>")
    assert betik < BAS.index("<style>")
    isaret = BAS[betik:BAS.index("</script>")]
    assert "location.search" in isaret
    assert 'classList.add("gomulu")' in isaret
    # yalniz tam deger: ?gomulu=10 ya da ?gomulu=0 gomulu sayilmaz
    desen = re.search(r"/(\[\?&\]gomulu=1\(&\|\$\))/", isaret)
    assert desen, isaret
    rx = re.compile(desen.group(1))
    for arama, beklenen in (("?gomulu=1", True), ("?a=b&gomulu=1", True),
                            ("?gomulu=1&x=2", True), ("?gomulu=10", False),
                            ("?gomulu=0", False), ("", False),
                            ("?xgomulu=1", False)):
        assert bool(rx.search(arama)) is beklenen, arama


def test_gomuluyken_tema_hep_koyu():
    """Acik tema yalniz gomulu DEGILKEN sistem ayarini izler."""
    acik = _blok(STIL, "@media (prefers-color-scheme:light)")
    secici = acik.split("{", 1)[0].strip()
    assert secici == ":root:not(.gomulu)", secici
    assert "--zemin:#ebe8e3" in acik
    # koyu palet hala varsayilan :root'ta
    kok = _blok(STIL, ":root{")
    assert "color-scheme:dark" in kok and "--zemin:#151311" in kok


def test_guvenli_alan_tek_yerden_ve_gomuluyken_sifir():
    """env(safe-area-*) yalniz :root degiskenlerinde; kurallar degiskeni
    kullanir, gomuluyken degiskenler 0px."""
    kok = _blok(STIL, ":root{")
    for ad, kisa in (("top", "ust"), ("right", "sag"), ("bottom", "alt"),
                     ("left", "sol")):
        assert f"--sg-{kisa}:env(safe-area-inset-{ad})" in kok
    assert STIL.count("env(") == 4, "env() yalniz :root'ta olmali"
    gomulu = _blok(STIL, ":root.gomulu{")
    for kisa in ("ust", "sag", "alt", "sol"):
        assert f"--sg-{kisa}:0px" in gomulu
    for secici in (".uyg{", ".yaprak{", ".serit{", ".bildirim{", ".ev-serit{"):
        assert "var(--sg-" in _blok(STIL, secici), secici


def test_gomulu_alt_boslugu_varsayilan_sifir_ve_kullanilir():
    """--gomulu-alt 0px (calc icinde birimsiz 0 gecersiz olurdu); .uyg alt
    boslugu (telefon ve genis duzen) ve bildirimin yeri onu ekler."""
    assert "--gomulu-alt:0px" in _blok(STIL, ":root{")
    telefon = _blok(STIL, ".uyg{")
    assert "var(--gomulu-alt)" in telefon
    genis = _blok(STIL, "@media (min-width:1000px)")
    assert "var(--gomulu-alt)" in {s.strip(): g for s, g in _kurallar(genis)}[".uyg"]
    bildirim = _blok(STIL, ".bildirim{")
    assert re.search(r"bottom:calc\([^;]*var\(--gomulu-alt\)", bildirim)


def test_orta_duzen_yalniz_gomuluyken():
    """860-999 px arasi orta duzen: her kural :root.gomulu altinda (tarayicida
    bugunku telefon duzeni degismez). Kutucuklar + 340 px kroki karti,
    rutinler ust sirada serit (kenara tasmaz)."""
    orta = _blok(STIL, "@media (min-width:860px) and (max-width:999px)")
    kurallar = _kurallar(orta)
    assert len(kurallar) > 10
    for secici, _ in kurallar:
        for parca in secici.split(","):
            assert parca.strip().startswith(":root.gomulu "), parca
    d = {s.strip(): g for s, g in kurallar}
    uyg = d[":root.gomulu .uyg"]
    assert "grid-template-columns:minmax(0,1fr) 340px" in uyg
    assert '"bas plan" "rutin plan" "govde plan"' in uyg
    assert "max-width:none" in uyg and "var(--gomulu-alt)" in uyg
    assert "margin:0" in d[":root.gomulu .rutin-sira"]
    assert "padding:0" in d[":root.gomulu .rutin-sira"]
    assert "grid-area:plan" in d[":root.gomulu .sahne"]
    # telefon kuralinin "cihaz acikken kroki zeminsiz" hali orta duzende ezilir
    assert "background:var(--yuzey)" in d[":root.gomulu body.cihaz-acik .sahne"]
    assert "display:none" in d[":root.gomulu .serit"]
    assert "translate(-50%,-50%)" in d[":root.gomulu .yaprak"]


def test_tarayicida_duzen_esikleri_degismez():
    """Gomulu degilken genis duzen yine 1000 px'te, telefon sutunu 560 px."""
    assert "@media (min-width:1000px)" in STIL
    assert "max-width:560px" in _blok(STIL, ".uyg{")
    assert ('matchMedia(GOMULU ? "(min-width:860px)" : "(min-width:1000px)")'
             in GOVDE)


def test_panel_vurgula_yalniz_gomuluyken_ve_var_olan_halkayla():
    """Uygulama cevaptan sonra panelVurgula(kimlik | [kimlik, ...]) cagirir
    (/konus `degisen`); ayri bir isaretleme yok, var olan vurgula()
    (.kutu.vurgu / .k-dugme.vurgu) ve onun kendiliginden sonmesi
    kullanilir — birden cok cihaz birlikte yanar."""
    i = GOVDE.index("window.panelVurgula")
    once = GOVDE[:i]
    assert once.rstrip().endswith("if (GOMULU) {")
    tanim = GOVDE[i:GOVDE.index("};", i)]
    assert "vurgula(liste)" in tanim
    # yalniz metin kimlikler, sinirli sayida
    assert 'typeof k === "string"' in tanim and ".slice(0, 32)" in tanim
    assert "Array.isArray(kimlik)" in tanim
    assert GOVDE.count("panelVurgula") == 1
    # vurgula() bir liste tutar: ikinci kimlik ilkini sondurmez
    v = GOVDE[GOVDE.index("function vurgula("):]
    v = v[:v.index("\n}\n")]
    assert "Array.isArray(kimlik)" in v and "vurguKimlikler.indexOf" in v
    assert "vurguKimlikler.indexOf(kimlik) >= 0" in GOVDE    # vurguBagla
    # GOMULU betigin basinda tanimli (sonra tanimlansa TDZ hatasi olurdu)
    assert GOVDE.index("const GOMULU") < GOVDE.index("if (GOMULU)")
    assert ".kutu.vurgu{outline" in STIL and ".k-dugme.vurgu .k-yuz{outline" in STIL
