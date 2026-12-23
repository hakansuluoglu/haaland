"""Panel sayfasi ve sahte cihazli onizleme (panel_demo) icin testler."""
import http.client
import json
import re
import socket
import threading
import time

import pytest

from ev import kamera as kamera_, panel_demo, sunucu
from ev.homeconnect_yerel.oturum import KahveHatasi
from ev.suruculer import dreame, miio, xiaomi_kamera


@pytest.fixture(autouse=True)
def _sunucu_durumu_geri_gelsin(monkeypatch):
    """Onizleme sunucuya zamanlayici / mod takibi takar (gercek servisteki
    gibi); test bitince eski hale doner ki sonraki testlere sizmasin."""
    monkeypatch.setattr(sunucu, "_ZAMANLAYICI", None)
    monkeypatch.setattr(sunucu, "_MOD", None)
    monkeypatch.setattr(sunucu, "_ODA_DOSYASI", None)
    monkeypatch.setattr(sunucu.Istek, "kamera", None)
    for ad in ("EV_DEMO_ONAR", "EV_DEMO_DUZEY", "EV_DEMO_KILIT",
               "EV_DEMO_EV_AGI"):
        monkeypatch.delenv(ad, raising=False)

    def tuzak():
        raise AssertionError("onizleme kayitli Xiaomi oturumunu okudu")

    monkeypatch.setattr(xiaomi_kamera, "oturum_oku", tuzak)

SAYFA = (sunucu.KOK / "panel.html").read_text(encoding="utf-8")


def test_sayfa_dis_kaynak_kullanmaz():
    """Ev interneti kesikken de acilmali: CDN, font, dis betik yok."""
    assert "http://" not in SAYFA and "https://" not in SAYFA
    assert not re.search(r"<script[^>]*\ssrc=", SAYFA)
    assert not re.search(r"<link[^>]*stylesheet", SAYFA)
    assert "@import" not in SAYFA
    assert not re.search(r"url\(", SAYFA)
    assert 'src="//' not in SAYFA and "src='//" not in SAYFA


def test_sayfa_cihaz_metnini_html_olarak_basmaz():
    """Cihaz/kayit metni textContent ile basilir (XSS'e kapi acilmaz)."""
    for yasak in ("innerHTML", "outerHTML", "insertAdjacentHTML",
                  "document.write", "eval("):
        assert yasak not in SAYFA.replace("(innerHTML yok)", ""), yasak


def test_sayfa_csp_ile_uyumlu():
    """Sunucunun CSP'si satir ici olay ozniteligine izin vermez."""
    assert not re.search(r"<[^>]+\son\w+=", SAYFA)


def test_sayfa_sunucu_uclarini_kullanir():
    for uc in ('"/cihazlar"', '"/rutinler"', '"/durum/"', '"/eylem/"',
               '"/rutin/"', '"/odalar"', '"/kroki/"'):
        assert uc in SAYFA, uc
    assert "encodeURIComponent" in SAYFA
    assert "visibilitychange" in SAYFA


def test_sayfa_odaya_ya_da_krokiye_ozel_bir_sey_tasimaz():
    """Oda adi, bolge adi, kroki kimligi ve koordinat sayfaya gomulmez:
    hepsi /odalar ve /kroki/<oda>'dan gelir (yeni oda / degisen cizim
    sayfaya dokunmadan gorunsun)."""
    kucuk = SAYFA.lower()
    for yasak in ("salon", "tv_sol", "tv köşesi", "tv_kosesi", "hue_iris",
                  "ayna_lambasi", "viewbox=\""):
        assert yasak not in kucuk, yasak


def test_sayfa_isik_grubunu_turden_cikarir():
    """Hangi cihazlarin isik oldugu elle tutulan bir listeden degil cihaz
    turunden gelir; grup var olan /eylem ucunu kullanir (ayri uc yok)."""
    assert 'tur === "isik"' in SAYFA
    assert '"/grup' not in SAYFA and "/isiklar" not in SAYFA


@pytest.fixture()
def agsiz(monkeypatch):
    def yasak(*a, **k):
        raise AssertionError("onizleme aga cikmaya calisti")

    monkeypatch.setattr(socket.socket, "connect", yasak)
    monkeypatch.setattr(socket.socket, "sendto", yasak)
    monkeypatch.setattr(socket, "create_connection", yasak)


def test_onizleme_aga_cikmaz_ve_gercek_kaydi_okumaz(agsiz, monkeypatch):
    def okuma(*a, **k):
        raise AssertionError("onizleme gercek kaydi okudu")

    monkeypatch.setattr(sunucu.kayit, "yukle", okuma)
    monkeypatch.setattr(sunucu.rutin, "yukle", okuma)
    panel_demo.kur()
    ozet = sunucu._cihaz_ozeti(YONETICI())
    assert ozet["tv"]["tur"] == "tv"
    assert set(ozet) == set(panel_demo.TANIMLAR)
    for kimlik, cihaz in ozet.items():
        for e in cihaz["eylemler"]:           # her eylem, degerli/degersiz
            deger = None
            if e["deger"]:
                deger = _ornek_deger(e, cihaz["panel"]["eylemler"])
            try:
                sunucu._SURUCULER[kimlik].eylem(e["ad"], deger)
            except OSError:
                assert kimlik in KOPUKLAR        # bilerek kopuk cihazlar
            except webos_kapali():
                pass                             # TV kapaliyken ses vb.
            except xiaomi_kamera.Desteklenmiyor:
                assert e["ad"] == "don"          # kameranin yonu: henuz yok
            except miio.MiioHatasi as hata:
                # kucuk modelde olmayan ozellik: surucunun kendi reddi
                assert "bu modelde" in str(hata), hata
            except dreame.SupurgeUygunDegil:
                assert kimlik == "supurge"       # o an yapilamayan is
            except KahveHatasi:
                assert kimlik == "kahve"         # uykudaki makine: once hazirla
    for ad in panel_demo.RUTINLER:
        sonuc = sunucu._rutin_calistir(ad, None, YONETICI())
        assert sonuc["adimlar"]
    for kimlik in ozet:
        beklenen = 502 if kimlik in KOPUKLAR else 200
        assert sunucu._durum_oku(kimlik, YONETICI())[0] == beklenen, kimlik
    saglik = sunucu._saglik_ozeti(YONETICI())
    assert {k for k, s in saglik.items() if s["kopuk"]} == KOPUKLAR


KOPUKLAR = {"sari_lamba", "tavan_isigi"}


def YONETICI():
    return sunucu._gorunum("yonetici")


def _ornek_deger(e, bilgiler):
    """Eylem bilgisinden gecerli bir deger: ilk hazir secenek, yoksa
    araligin ortasi, yoksa kisa bir metin."""
    b = bilgiler.get(e["ad"]) or {}
    ozel = {"tus": "yukari", "renk": "#112233", "bildirim": "selam",
            "kaynak": "HDMI 1"}
    if e["ad"] in ozel:
        return ozel[e["ad"]]
    if b.get("oneriler"):
        return b["oneriler"][0]["deger"]
    if b.get("tip") == "aralik":
        return (b["en_az"] + b["en_cok"]) // 2
    return "selam" if b.get("tip") == "metin" else 50


def webos_kapali():
    from ev.suruculer import webos
    return webos.TvKapali


def test_onizleme_gercek_surucu_eylemlerini_gosterir():
    panel_demo.kur()
    ozet = sunucu._cihaz_ozeti()
    tv = {e["ad"] for e in ozet["tv"]["eylemler"]}
    assert {"ac", "kapat", "ses", "ses_kis", "uygulama", "durum"} <= tv
    assert {e["ad"] for e in ozet["sol_lambader"]["eylemler"]} == {
        "ac", "kapat", "parlaklik", "durum", "renk", "renk_sicakligi",
        "parlaklik_kis", "parlaklik_yukselt"}
    # soundbar: gercek Cast surucusu — ac/kapat YOK, yalniz ses
    soundbar = {e["ad"] for e in ozet["soundbar"]["eylemler"]}
    assert {"ses", "sessiz", "sesi_ac"} <= soundbar
    assert not {"ac", "kapat"} & soundbar
    klima = {e["ad"] for e in ozet["klima"]["eylemler"]}
    assert {"ac", "kapat", "sicaklik_ayarla", "mod", "fan_hizi"} <= klima
    temizleyici = {e["ad"] for e in ozet["temizleyici"]["eylemler"]}
    assert {"ac", "kapat", "mod", "cocuk_kilidi"} <= temizleyici
    durum = sunucu._durum_oku("temizleyici")[1]["durum"]
    assert {"hava_kalitesi", "filtre_omru", "sicaklik", "nem"} <= set(durum)
    # sayfanin tanimadigi tur: her denetim tipinden bir eylem
    tipler = {b["tip"] for b in ozet["demlik"]["panel"]["eylemler"].values()}
    assert {"dugme", "aralik", "secenek", "metin", "durum"} <= tipler


def test_onizleme_ornek_krokiyi_sahte_cihazlara_esler(agsiz):
    """Onizlemede salonun krokisi depodaki ORNEK tariftir
    (ev/salon/salon-kroki-cihazlar.ornek.json, ev.arac.kroki_ciz ile gecici
    klasore cizilir): README'deki ekran goruntulerinin odasi. Sahte salon
    cihazlarinin "kroki" alani cizimdeki kimliklere baglanir (ayni adla da,
    farkli adla da). Oda adlari ve sirasi ORNEK oda dosyasindan."""
    panel_demo.kur()
    assert panel_demo.ODA_DOSYASI == sunucu.KOK / "odalar.ornek.json"
    klasor = sunucu._kroki_klasorleri()["salon"]
    assert klasor != panel_demo.ORNEK_SALON and klasor != sunucu.KOK / "salon"
    assert (klasor / "salon-plan.svg").is_file()
    odalar = sunucu._oda_ozeti()
    assert [o["kimlik"] for o in odalar] == [
        "salon", "mutfak", "yatak", "calisma"]
    assert [o["ad"] for o in odalar] == [
        "Salon", "Mutfak", "Yatak odası", "Çalışma odası"]
    odalar = {o["kimlik"]: o for o in odalar}
    assert odalar["salon"]["kroki"] is True
    assert odalar["yatak"]["kroki"] is False
    kroki = sunucu._kroki_ozeti("salon")
    eslesme = {c["id"]: c["kimlik"] for c in kroki["cihazlar"]}
    assert eslesme == {
        "tv": "tv", "soundbar": "soundbar",
        "tv_sol_lamba": "sol_lambader", "tv_sag_lamba": "sag_lambader",
        "hue_iris": "renkli_lamba", "klima": "klima",
        "temizleyici_salon": "temizleyici", "ayna_lambasi": "ayna_lambasi",
        "sari_lamba": "sari_lamba",
        "oyun_konsolu": None}                # cizimde var, kayitta yok
    # kayitta olup krokide olmayan cihaz (`ozel` kamera: yalniz yonetici /
    # izinli gorur) yine odanin listesinde
    tam = {o["kimlik"]: o for o in sunucu._oda_ozeti(YONETICI())}
    assert panel_demo.KAMERA_KIMLIGI in tam["salon"]["cihazlar"]
    assert panel_demo.KAMERA_KIMLIGI not in eslesme.values()
    assert sunucu._kroki_ozeti("yatak") is None


def test_onizleme_ornek_krokiyi_surecte_bir_kez_cizer(agsiz):
    panel_demo.kur()
    ilk = sunucu._kroki_klasorleri()["salon"]
    panel_demo.kur()
    assert sunucu._kroki_klasorleri()["salon"] == ilk == panel_demo.ornek_kroki()


def test_onizleme_baska_kroki_klasoruyle_acilir(agsiz, tmp_path):
    panel_demo.kur(salon=tmp_path / "yok")
    assert sunucu._kroki_ozeti("salon") is None
    assert sunucu._cihaz_ozeti()["tv"]["tur"] == "tv"   # panel yine calisir
    panel_demo.kur(salon=str(panel_demo.ORNEK_SALON))
    assert sunucu._kroki_ozeti("salon")["oda"]["ad"] == "Salon"


def test_onizleme_baska_odanin_krokisini_kendi_adiyla_gosterir(agsiz,
                                                               tmp_path):
    """--salon KLASOR: klasordeki cizim (kroki_ciz'in yazdigi <oda>-plan.svg
    + <oda>-cihazlar.json) kendi odasi olarak gorunur, "Salon" diye degil;
    salon o zaman krokisiz kalir."""
    from ev.arac import kroki_ciz
    tarif = json.loads((sunucu.KOK / "salon" / "salon-kroki-cihazlar.ornek"
                        ".json").read_text(encoding="utf-8"))
    tarif["oda"]["ad"] = "Misafir odası"
    kroki_ciz.dosyalari_yaz(kroki_ciz.uret(tarif), tmp_path, "misafir_odasi")
    panel_demo.kur(salon=tmp_path)
    assert sunucu._kroki_ozeti("salon") is None
    assert sunucu._kroki_ozeti("misafir_odasi")["oda"]["ad"] == "Misafir odası"
    oda = {o["kimlik"]: o for o in sunucu._oda_ozeti()}["misafir_odasi"]
    assert oda["kroki"] is True and oda["cihazlar"] == []


def test_onizleme_rutinleri_gecici_dosyaya_yazar(agsiz):
    """Onizlemede rutin duzenlemek kullanicinin ev/rutinler.json'una da
    ornek dosyaya da dokunmaz (dosya makinede olsa da olmasa da)."""
    from ev import rutin
    from ev.tests import ornekler

    onceki = ornekler.hal(rutin.RUTIN_DOSYA)
    ornek_once = ornekler.hal(ornekler.RUTINLER)
    panel_demo.kur()
    dosya = sunucu._RUTIN_DOSYASI
    assert dosya.parent != sunucu.KOK and "onizleme" in dosya.name
    try:
        kimlik, _ = sunucu._rutin_ekle({
            "baslik": "Deneme", "tetik": ["deneme zamanı"],
            "adimlar": [{"cihaz": "sol_lambader", "eylem": "parlaklik",
                         "deger": 30}]})
        assert kimlik == "deneme" and "deneme" in rutin.yukle(dosya)
        assert "iyi_geceler" in rutin.yukle(dosya)
        assert sunucu._komut_calistir("deneme zamanı") == "deneme — tamam"
        sunucu._rutin_sil("deneme")
    finally:
        for artik in (dosya, dosya.with_name(dosya.name + ".yedek")):
            artik.unlink(missing_ok=True)
    assert ornekler.hal(rutin.RUTIN_DOSYA) == onceki
    assert ornekler.hal(ornekler.RUTINLER) == ornek_once
    assert "deneme" not in panel_demo.RUTINLER


def test_sayfa_hazir_tonlari_eylem_bilgisinden_alir():
    """Renk alani: hazir tonlar /cihazlar'daki `oneriler`den; sayfada gomulu
    renk listesi yok. Serbest secim ikincil bir dugmenin ("Başka renk")
    arkasindadir ve tarayicinin ham renk secicisi kullanilmaz."""
    sayfa = SAYFA
    assert "oneriler" in sayfa and "Geri al" in sayfa
    assert "Başka renk" in sayfa
    assert 'type="color"' not in sayfa and '"color"' not in sayfa
    for gomulu in ("#ff3b30", "#007aff", "Sıcak beyaz", "2700", "6500"):
        assert gomulu not in sayfa, gomulu
    assert "secici.onchange" not in sayfa and "secici.oninput" not in sayfa


def _onarim_bitsin():
    for _ in range(500):
        if not sunucu._onar_ozeti(YONETICI())["calisiyor"]:
            return
        time.sleep(0.01)
    raise AssertionError("sahte kontrol turu bitmedi")


def _hizli_kur(**ek):
    panel_demo.kur(**ek)
    panel_demo.ONARICI._bekle = lambda sn: None


def test_onizleme_sahte_onarim_senaryosu(agsiz):
    """Onizlemenin "cihazlari kontrol et"i aga cikmaz; /onar ve /saglik
    SUNUCUNUN KENDI kodundan gelir (sahte olan yalniz altindaki onarici),
    ilk tur fisi cekilmis salon lambasini "bulur"."""
    _hizli_kur(onar="sahte")
    g = YONETICI()
    saglik = sunucu._saglik_ozeti(g)
    assert saglik["sari_lamba"]["durum"] == "kopuk" and saglik["sari_lamba"]["kopuk"]
    assert 12 * 60 <= saglik["sari_lamba"]["kopuk_sure_sn"] < 13 * 60
    assert saglik["sari_lamba"]["son_basari"] is not None   # 14 dk once cevapli
    assert saglik["tavan_isigi"]["son_basari"] is None
    assert saglik["tv"]["durum"] == "tamam" and saglik["tv"]["ulasiliyor"]
    ozet = sunucu._onar_ozeti(g)
    assert ozet["ev_agi"]["evde"] is True and ozet["ev_agi"]["durum"] == "evde"
    assert {k: v for k, v in ozet.items() if k != "ev_agi"} == {
        "calisiyor": False, "baslangic": None, "onarim": True, "son": None}
    assert sunucu._TAKIP.elle_baslat() is True
    _onarim_bitsin()
    d = sunucu._onar_ozeti(g)
    son = d["son"]
    assert son["baslangic"] == d["baslangic"] and son["hata"] is None
    assert son["cihazlar"]["sari_lamba"]["durum"] == "onarildi"
    assert son["cihazlar"]["sari_lamba"]["eski_adres"].startswith("192.0.2.")
    assert son["cihazlar"]["tavan_isigi"]["durum"] == "kopuk"
    assert son["ozet"] == {"toplam": len(panel_demo.TANIMLAR),
                           "tamam": len(panel_demo.TANIMLAR) - 2,
                           "onarildi": 1, "kapali": 0, "ag_yok": 0,
                           "sorunlu": 1}
    assert set(son["cihazlar"]["tv"]) == {
        "ad", "durum", "mesaj", "hata", "eski_adres", "yeni_adres",
        "onarilabilir", "kimlik_var", "kimlik_turu", "ogrenildi", "kalici"}
    # lamba artik cevap veriyor; saglik kaydi da bunu soyluyor
    assert sunucu._durum_oku("sari_lamba", g)[0] == 200
    saglik = sunucu._saglik_ozeti(g)
    assert saglik["sari_lamba"]["kopuk"] is False
    assert saglik["sari_lamba"]["onarim"]["durum"] == "onarildi"
    assert saglik["tavan_isigi"]["kopuk"] is True
    # ikinci tur: herkes oldugu gibi
    assert sunucu._TAKIP.elle_baslat() is True
    _onarim_bitsin()
    son = sunucu._onar_ozeti(g)["son"]
    assert son["cihazlar"]["sari_lamba"]["durum"] == "tamam"


def _http(port, yontem, yol, govde=None):
    baglanti = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        basliklar = {}
        if govde is not None:
            govde = json.dumps(govde).encode("utf-8")
            basliklar["Content-Type"] = "application/json"
        elif yontem == "POST":
            govde = b""
        baglanti.request(yontem, yol, body=govde, headers=basliklar)
        yanit = baglanti.getresponse()
        metin = yanit.read()
        try:
            return yanit.status, json.loads(metin or b"null")
        except ValueError:
            return yanit.status, metin.decode("utf-8")
    finally:
        baglanti.close()


@pytest.fixture()
def demo(agsiz_dinleyen):
    """Calisan onizleme sunucusu -> kur(**ek) cagrilinca port doner."""
    acik = []

    def baslat(**ek):
        _hizli_kur(**ek)
        panel_demo.kamera_tak()
        s = panel_demo.sunucu_olustur(0)
        threading.Thread(target=s.serve_forever, daemon=True,
                         kwargs={"poll_interval": 0.02}).start()
        acik.append(s)
        return s.server_address[1]
    yield baslat
    for s in acik:
        s.shutdown()
        s.server_close()


@pytest.fixture()
def agsiz_dinleyen(monkeypatch):
    """Onizleme sunucusu calisirken: 127.0.0.1 disina cikis yok."""
    asil = socket.socket.connect

    def yalniz_yerel(soket, adres):
        assert adres[0] == "127.0.0.1", "onizleme aga cikmaya calisti"
        return asil(soket, adres)

    def yasak(*a, **k):
        raise AssertionError("onizleme aga cikmaya calisti")

    monkeypatch.setattr(socket.socket, "connect", yalniz_yerel)
    monkeypatch.setattr(socket.socket, "sendto", yasak)


@pytest.mark.parametrize("kip", ["sahte", "yok"])
def test_onizleme_onar_uclari(demo, kip):
    """sahte: GET/POST /onar sozlesmedeki gibi; yok: eski sunucu (/onar ve
    /erisim 404, /saglik yalniz {kopuk, hata}) — sayfa ikisiyle de
    calismali."""
    port = demo(onar=kip)
    kod, saglik = _http(port, "GET", "/saglik")
    assert kod == 200 and saglik["sari_lamba"]["kopuk"] is True
    if kip == "yok":
        assert set(saglik["sari_lamba"]) == {"kopuk", "hata"}
        for yol in ("/onar", "/erisim", "/erisim/cihazlar"):
            assert _http(port, "GET", yol)[0] == 404, yol
        assert _http(port, "POST", "/onar")[0] == 404
        assert _http(port, "GET", "/cihazlar")[0] == 200
        return
    assert saglik["sari_lamba"]["durum"] == "kopuk"
    kod, govde = _http(port, "GET", "/onar")
    assert kod == 200 and govde["calisiyor"] is False
    assert govde["ev_agi"]["evde"] is True
    kod, govde = _http(port, "POST", "/onar")
    assert kod == 202 and govde["basladi"] is True
    assert isinstance(govde["baslangic"], int)
    _onarim_bitsin()
    kod, son = _http(port, "GET", "/onar")
    assert son["son"]["baslangic"] == govde["baslangic"]
    assert _http(port, "GET", "/cihazlar")[0] == 200   # diger yollar ayni


def test_onizleme_paneli_kokte_ve_yeni_adresinde_verir(demo):
    """"/" ve takma adi "/yeni" ayni sayfayi verir; bilinmeyen yol 404."""
    port = demo()
    assert _http(port, "GET", "/")[1] == SAYFA
    assert _http(port, "GET", "/yeni")[1] == SAYFA
    assert _http(port, "GET", "/yok")[0] == 404


def test_onizleme_erisim_duzeyleri(demo, monkeypatch):
    """EV_DEMO_DUZEY sayfayi acanin kim sayilacagini secer; gerisini
    sunucunun kendi erisim kodu yapar: misafir `ozel` kamerayi hicbir
    yanitta gormez, yonetim uclari yalniz yoneticiye acik."""
    port = demo()
    assert _http(port, "GET", "/erisim") == (
        200, {"duzey": "yonetici", "ad": None, "kilit": False})
    cihazlar = _http(port, "GET", "/cihazlar")[1]
    assert cihazlar["kamera_salon"]["ozel"] is True
    assert "ozel" not in cihazlar["tv"]
    liste = _http(port, "GET", "/erisim/cihazlar")[1]
    assert [c["ad"] for c in liste["izinli"]] == [
        "Eski dizüstü", "Mutfak telefonu", "Salon tableti"]
    assert liste["izinli"][0]["son_gorulme"] is None
    assert [c["ipucu"] for c in liste["gorulen"]] == ["iPhone", "Windows",
                                                      None]
    for c in liste["izinli"] + liste["gorulen"]:    # hepsi uydurma adres
        assert (c["son_adres"] or "192.0.2.").startswith("192.0.2.")

    # izin ver -> listede; kaldir -> "son gorulenler"e geri duser
    mac = liste["gorulen"][0]["mac"]
    kod, yanit = _http(port, "POST", "/erisim/izin",
                       {"mac": mac, "ad": "Deneme telefonu"})
    assert kod == 200 and yanit["cihaz"]["ad"] == "Deneme telefonu"
    liste = _http(port, "GET", "/erisim/cihazlar")[1]
    assert "Deneme telefonu" in [c["ad"] for c in liste["izinli"]]
    assert mac not in [c["mac"] for c in liste["gorulen"]]
    assert _http(port, "POST", "/erisim/kaldir", {"mac": mac})[0] == 200
    liste = _http(port, "GET", "/erisim/cihazlar")[1]
    assert mac in [c["mac"] for c in liste["gorulen"]]
    assert sunucu._ERISIM.dosya is None             # hicbir dosyaya yazilmaz

    assert _http(port, "POST", "/demo", {"duzey": "izinli"})[1][
        "duzey"] == "izinli"
    assert _http(port, "GET", "/erisim") == (
        200, {"duzey": "izinli", "ad": "Salon tableti"})
    assert "kamera_salon" in _http(port, "GET", "/cihazlar")[1]
    assert _http(port, "GET", "/erisim/cihazlar")[0] == 404

    _http(port, "POST", "/demo", {"duzey": "misafir"})
    assert _http(port, "GET", "/erisim") == (200, {"duzey": "misafir"})
    for yol in ("/cihazlar", "/odalar", "/saglik", "/rutinler", "/onar"):
        kod, yanit = _http(port, "GET", yol)
        assert kod == 200 and "kamera" not in json.dumps(yanit), yol
    assert _http(port, "GET", "/durum/kamera_salon")[0] == 404
    assert _http(port, "GET", "/erisim/cihazlar")[0] == 404

    # kilit kipi: misafire her yol 403; onizleme dugmesi yine calisir
    _http(port, "POST", "/demo", {"kilit": True})
    kod, yanit = _http(port, "GET", "/cihazlar")
    assert (kod, yanit) == (403, {"hata": sunucu.KILIT_MESAJI,
                                  "duzey": "misafir"})
    assert _http(port, "GET", "/yeni") == (403, sunucu.KILIT_SAYFASI)
    _http(port, "POST", "/demo", {"kilit": False, "duzey": "yonetici"})
    assert _http(port, "GET", "/cihazlar")[0] == 200


def test_onizleme_ortamdan_duzey_ve_kilit(demo):
    port = demo(ortam={"EV_DEMO_DUZEY": "misafir", "EV_DEMO_KILIT": "1"})
    assert _http(port, "GET", "/erisim")[0] == 403
    assert _http(port, "POST", "/demo", {"duzey": "bilinmeyen"})[0] == 400
    assert _http(port, "POST", "/demo", {"olmayan": 1})[0] == 400


def test_onizleme_ev_agi_halleri(demo):
    """Ev agi denetimi sahte ama onu OKUYAN kod sunucunun kendisi: kesin
    evde degilken yerel cihazlar yoklanmaz (ag_yok), /durum ve /eylem 503,
    rutinde yerel adimlar atlanir; bulut cihazi (supurge) calismaya devam
    eder. Belirsiz hallerde engel yok. Eve donunce her sey eski haline
    gelir."""
    port = demo()
    onceki = _http(port, "GET", "/saglik")[1]
    yanit = _http(port, "POST", "/demo", {"ev_agi": "baska_ag"})[1]
    assert yanit["ev_agi"] == "baska_ag"
    ev_agi = _http(port, "GET", "/onar")[1]["ev_agi"]
    assert ev_agi["evde"] is False and ev_agi["durum"] == "baska_ag"
    assert "ev ağında değil" in ev_agi["mesaj"]
    saglik = _http(port, "GET", "/saglik")[1]
    assert saglik["tv"]["durum"] == "ag_yok"
    assert saglik["supurge"]["durum"] == "tamam"       # bulut: yoklanir
    # kopuk / son_basari donar: evdeki son hal kalir
    assert saglik["sari_lamba"]["durum"] == "ag_yok"
    assert saglik["sari_lamba"]["kopuk"] is True
    assert saglik["sari_lamba"]["son_basari"] == onceki["sari_lamba"]["son_basari"]
    assert _http(port, "GET", "/durum/tv") == (
        503, {"hata": sunucu.EVDE_DEGIL})
    assert _http(port, "POST", "/eylem/sol_lambader/kapat")[0] == 503
    assert _http(port, "GET", "/durum/supurge")[0] == 200
    assert _http(port, "POST", "/eylem/supurge/supur")[0] == 200
    kod, sonuc = _http(port, "POST", "/rutin/film_keyfi")
    assert kod == 200 and sonuc["ozet"] == sunucu.EVDE_DEGIL
    assert all(a["atlandi"] and not a["tamam"] for a in sonuc["adimlar"])
    # elle kontrol turu: yerel cihazlar "ag_yok", sorun sayilmaz
    assert _http(port, "POST", "/onar")[0] == 202
    _onarim_bitsin()
    son = _http(port, "GET", "/onar")[1]["son"]
    assert son["cihazlar"]["tv"]["durum"] == "ag_yok"
    assert son["ozet"]["ag_yok"] == len(panel_demo.TANIMLAR) - 1
    assert son["ozet"]["sorunlu"] == 0
    # baska bir cihazdan gelen istek: her yol ayni 403
    _http(port, "POST", "/demo", {"yabanci": True})
    for yol in ("/cihazlar", "/onar", "/erisim", "/yeni"):
        assert _http(port, "GET", yol) == (
            403, {"hata": sunucu.ISTEMCI_REDDI}), yol
    _http(port, "POST", "/demo", {"yabanci": False})

    for kod_ in ("okunamadi", "ogrenilmedi"):          # belirsiz: engel yok
        _http(port, "POST", "/demo", {"ev_agi": kod_})
        ev_agi = _http(port, "GET", "/onar")[1]["ev_agi"]
        assert ev_agi["evde"] is None and ev_agi["durum"] == kod_
        assert _http(port, "GET", "/durum/tv")[0] == 200
        assert _http(port, "GET", "/saglik")[1]["tv"]["durum"] == "tamam"

    _http(port, "POST", "/demo", {"ev_agi": "evde"})
    assert _http(port, "GET", "/durum/tv")[0] == 200
    saglik = _http(port, "GET", "/saglik")[1]
    assert saglik["tv"]["durum"] == "tamam"
    assert saglik["sari_lamba"]["durum"] == "kopuk"
    _http(port, "POST", "/demo", {"ev_agi": "yok"})
    assert _http(port, "GET", "/onar")[1]["ev_agi"] is None


def test_onizleme_supurgesi_gercek_surucu_sozlugunu_konusur(agsiz):
    """Sahte supurge gercek Dreame yuzuyle (denenen model: L20 Ultra'nin
    gelismis eylemleri, durum metinleri) calisir; bulut oturumu acilmaz,
    kayitta adresi yoktur."""
    from ev.suruculer import dreame

    panel_demo.kur()
    g = YONETICI()
    kayit = sunucu._cihaz_ozeti(g)["supurge"]
    assert kayit["tur"] == "supurge" and kayit["surucu"] == "dreame"
    assert (panel_demo.TANIMLAR["supurge"][0]["model"]
            in dreame.GELISMIS_MODELLER)
    adlar = {e["ad"] for e in kayit["eylemler"]}
    assert {"supur", "duraklat", "devam", "durdur", "sarja_gonder", "durum",
            "oda_temizle", "emis", "kip", "paspas_yika", "bul"} <= adlar
    assert not panel_demo.TANIMLAR["supurge"][0].get("adres")
    s = sunucu._SURUCULER["supurge"]
    assert not isinstance(s, dreame.DreamehomeSupurge)
    temel = lambda: {a: s.durum()[a] for a in ("acik", "durum", "pil", "hata")}
    assert temel() == {"acik": False, "durum": "şarjı doldu", "pil": 100,
                       "hata": None}
    assert s.durum()["emis"] and s.durum()["kip"]      # gelismis alanlar
    s.eylem("supur")
    assert s.durum()["acik"] is True
    s.eylem("duraklat")
    assert temel() == {"acik": False, "durum": "duraklatıldı", "pil": 100,
                       "hata": None}
    s.eylem("devam")                           # duraklatilmis isi surdurur
    assert s.durum()["acik"] is True
    s.eylem("sarja_gonder")
    assert s.durum()["durum"] == "istasyona dönüyor"
    s._an -= s.DONUS_SN + 1                    # yol bitti
    assert s.durum()["durum"] in ("şarj oluyor", "şarjı doldu")
    with pytest.raises(dreame.SupurgeUygunDegil):
        s.eylem("devam")                       # duraklatilmamis: baslatmaz
    assert s.eylem("oda_temizle", "mutfak") == "oda temizliği: Mutfak"
    assert s.durum()["acik"] is True
    s.eylem("durdur")
    s.eylem("emis", "turbo")
    assert s.durum()["emis"] == "turbo"
    s.eylem("cleangenius", "kapalı")
    assert s.durum()["cleangenius"] == "kapalı"
    panel_demo.ayarla(supurge={"durum": 4, "hata": 12, "pil": 37})
    assert temel() == {"acik": False, "durum": "hata verdi", "pil": 37,
                       "hata": "ana fırça sıkışmış (kod 12)"}


def test_onizleme_supurgesi_harita_yarim_is_ve_iptal_gosterir(agsiz, tmp_path,
                                                             monkeypatch):
    """Onizlemenin sahte supurgesi yeni yapragin her halini verir: sentetik
    harita (testlerin evi), temizlikte canli kare, "yarim" is ve iptalin
    durust cumlesi, harita yok (diskteki son harita da silinir)."""
    from ev import supurge_harita
    from ev.suruculer import dreame

    monkeypatch.setattr(supurge_harita, "DURUM_DIZINI", str(tmp_path))
    panel_demo.kur()
    s = sunucu._SURUCULER["supurge"]
    servis = supurge_harita.servis("supurge", s)
    st = servis.statik()
    assert st["durum"] == "tamam"
    assert [o["ad"] for o in st["cizim"]["odalar"]] == [
        "Salon", "Mutfak", "Koridor", "Banyo", "İkinci yatak odası",
        "Yatak odası"]
    assert (tmp_path / "dreame_harita_supurge.json").exists()
    assert servis.canli("rihtim")["durum"] == "bosta"
    s.eylem("oda_temizle", "2, 4; 2 kez")       # numarayla, haritadan
    d = s.durum()
    assert d["hal"] == "calisiyor"
    c = servis.canli(d["hal"], zorla=True)
    assert c["durum"] == "tamam" and c["canli"]["robot"]
    # biten tur yeniden baslatilinca bastan baslar (hemen bitmez)
    s._ilerleme = 1.0
    panel_demo.ayarla(supurge={"durum": 1})
    assert s.durum()["hal"] == "calisiyor"
    # yarim is: iptal bitirir ve tek cumleyle soyler
    panel_demo.ayarla(supurge={"yarim": 1})
    assert s.durum()["hal"] == "yarim"
    assert s.eylem("iptal") == "bitti, robot istasyonda"
    assert s.durum()["hal"] == "rihtim"
    # inat: iptal kapatamaz, durust soyler
    panel_demo.ayarla(supurge={"yarim": 1, "inat": 1})
    assert s.eylem("iptal").startswith("hâlâ")
    panel_demo.ayarla(supurge={"durum": 13, "inat": 0})
    # harita yok: servis unutulur, diskteki son harita silinir
    panel_demo.ayarla(supurge={"harita": 0})
    assert not (tmp_path / "dreame_harita_supurge.json").exists()
    assert supurge_harita.servis("supurge", s).statik()["durum"] == "yok"
    panel_demo.ayarla(supurge={"harita": 1})
    assert supurge_harita.servis("supurge", s).statik()["durum"] == "tamam"
    assert dreame.IPTAL_BEKLEME_SN < 1          # onizlemede kisa bekler


def test_onizleme_rutinleri_ornek_dosyanin_bicimini_tasir(agsiz):
    """Zamanli / kosullu rutinler ve aktif mod onizlemede GERCEK kodla
    kosar (zamanlayici baslatilmaz: hicbiri kendiliginden ateslemez)."""
    panel_demo.kur()
    assert sunucu._ZAMANLAYICI is None and sunucu._MOD is None
    mod = panel_demo.mod_tak()          # calistir() boyle takar
    g = YONETICI()
    rutinler = sunucu._rutin_ozeti(g)
    aksam = rutinler["aksam_isigi"]
    assert aksam["tetik"] == [] and aksam["zaman"] == {
        "tur": "gun_batimi", "kayma_dk": -15}
    assert aksam["sonraki"] is None                     # sunucuda hesap yok
    assert aksam["kosul"] == {"ayna_lambasi": "kapaliysa",
                              "renkli_lamba": "kapaliysa"}
    assert rutinler["gece_kisma"]["zaman"]["saat"] == "01:30"
    assert "zaman" not in rutinler["film_keyfi"]
    assert rutinler["film_modu"]["mod_baslat"] == "film"
    # kosul: acik lambaya "kapaliysa" adimi kosmaz -> tamam + "atlandı: …"
    adimlar = sunucu._rutin_calistir("aksam_isigi", None, g)["adimlar"]
    assert [(a["tamam"], a["hata"]) for a in adimlar] == [
        (True, "atlandı: zaten açık")] * 2
    # aktif mod: film modu baslar, "film bitti" bitis adimini ekler
    sunucu._rutin_calistir("film_modu", None, g)
    adimlar = sunucu._rutin_calistir("film_bitti", None, g)["adimlar"]
    assert [a.get("mod_bitis") for a in adimlar] == [None, None, True]
    assert adimlar[-1]["cihaz"] == "temizleyici" and adimlar[-1]["tamam"]
    assert mod._dosya.parent != sunucu.KOK and "onizleme" in mod._dosya.name
    mod._dosya.unlink(missing_ok=True)


def test_onizleme_zamanli_rutinin_sonraki_anini_gosterir(demo):
    """/rutinler'deki "sonraki" onizlemede yalniz etiket icin hesaplanir
    (hep gelecekte); zamansiz rutinde alan yoktur."""
    import datetime

    port = demo()
    rutinler = _http(port, "GET", "/rutinler")[1]
    for kimlik in ("aksam_isigi", "gece_kisma"):
        fark = rutinler[kimlik]["sonraki"] - time.time()
        assert 0 < fark < 86400 + 60, kimlik
    assert "sonraki" not in rutinler["film_keyfi"]
    assert sunucu._ZAMANLAYICI is None
    # hesap: Istanbul'da 21 Aralik gun batimi 17:38 -> 15 dk once 17:23
    dilim = panel_demo.gunes.dilim_oku({})
    ogle = datetime.datetime(2026, 12, 21, 12, 0, tzinfo=dilim)
    an = panel_demo.sonraki_an({"tur": "gun_batimi", "kayma_dk": -15}, ogle)
    yerel = datetime.datetime.fromtimestamp(an, dilim)
    assert (yerel.day, yerel.hour) == (21, 17) and 15 <= yerel.minute <= 30
    an = panel_demo.sonraki_an({"tur": "saat", "saat": "01:30",
                                "gunler": ["cmt"]}, ogle)
    yerel = datetime.datetime.fromtimestamp(an, dilim)
    assert (yerel.weekday(), yerel.hour, yerel.minute) == (5, 1, 30)
    assert panel_demo.sonraki_an({"tur": "saat"}) is None


def test_sayfa_eski_iphone_safaride_olmayan_css_kullanmaz():
    """Asil istemci iPhone Safari (16+): 16.0'da olmayan ya da SVG icinde
    guvenilmez teknikler sayfaya girmez; lamba renginden tureyen tonlari
    betik hesaplar, kroki isiklari HTML'dir."""
    for yasak in ("color-mix(", "mix-blend-mode", "animation-timeline",
                  "feGaussianBlur", "<filter", "clip-path", "@container",
                  ":has(", "inset:"):
        assert yasak not in SAYFA, yasak


def test_sayfa_saglik_ve_kontrol_uclarini_kullanir():
    """Baglanti hali /saglik'tan, "cihazlari kontrol et" /onar'dan; uc
    yoksa (eski sunucu, 404) dugme gizli kalir."""
    assert '"/saglik"' in SAYFA and '"/onar"' in SAYFA
    assert 'class="kontrol-yok"' in SAYFA        # dugme varsayilan gizli
    assert "kopuk_baslangic" in SAYFA and "hata_ozeti" in SAYFA
    assert "calisiyor" in SAYFA and "son.baslangic" in SAYFA


def test_sayfa_ham_hatayi_ana_gorunume_koymaz():
    """Sunucudan gelen hata/ozet metinleri suzgecten gecer: adres ya da ham
    istisna kokusu tasiyan metin ana gorunume yazilmaz; ag hatasi duz soze
    cevrilir. Ham metin yalniz eski sunucuda, kapali "Teknik ayrıntı"da."""
    assert "function duzYazi(" in SAYFA and "function okunurHata(" in SAYFA
    assert "duzYazi(s.hata_ozeti)" in SAYFA
    assert "duzYazi(s.onarim.mesaj)" in SAYFA
    assert "return okunurHata(sonuc.veri.hata)" in SAYFA
    assert "cumle(s.hata_ozeti)" not in SAYFA
    assert "Teknik ayrıntı" in SAYFA


def test_sayfa_ac_kapat_ciftini_tek_anahtar_yapar():
    """"Aç" ve "Kapat" ayri dugmeler olarak cizilmez: guc tek dugmedir,
    ac/kapat secenekli eylem tek anahtar (role=switch)."""
    assert '"switch"' in SAYFA
    assert "gucDegistir" in SAYFA


def test_sayfa_kaydiriciyi_birakinca_gonderir():
    """Kaydiricilar surerken yalniz ekrani degistirir; deger parmak
    kalkinca (`birak`) gonderilir. Tarayicinin kendi kaydiricisi
    (input type=range) kullanilmaz."""
    assert 'type="range"' not in SAYFA and '"range"' not in SAYFA
    assert "birak:" in SAYFA and "surukle:" in SAYFA


# --- kamera ---

def _ham(port, yontem, yol, basliklar=None):
    """(kod, basliklar, govde bayt): ikili yanitlar ve baslik karsilastirmasi."""
    baglanti = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        baglanti.request(yontem, yol, body=b"" if yontem == "POST" else None,
                         headers=basliklar or {})
        yanit = baglanti.getresponse()
        govde = yanit.read()
        return yanit.status, {ad.lower(): deger for ad, deger
                              in yanit.getheaders()
                              if ad.lower() != "date"}, govde
    finally:
        baglanti.close()


def test_onizleme_kamerasi_gercek_kamera_koduyla_cevap_verir(demo):
    """/kamera yollarina sunucunun ve ev/kamera.py'nin KENDI kodu cevap
    verir; sahte olan gecit (go2rtc yok) ve surucunun bulut dikisidir.
    Kimlik, oda ve `ozel` gercek kayittaki gibidir."""
    port = demo()
    kam = panel_demo.KAMERA
    assert isinstance(kam, kamera_.Kamera) and sunucu.Istek.kamera is kam
    kayit = _http(port, "GET", "/cihazlar")[1]["kamera_salon"]
    assert (kayit["tur"], kayit["oda"], kayit["ozel"]) == ("kamera", "salon",
                                                           True)
    kod, ozet = _http(port, "GET", "/kamera")
    assert kod == 200
    assert ozet["kamera"] == {"ad": "Salon kamerası", "oda": "salon",
                              "tur": "kamera"}
    assert (ozet["durum"], ozet["neden"], ozet["izlenebilir"]) == (
        "hazir", None, True)
    assert ozet["ayarlar"] == {"acik": True, "gece_gorusu": "otomatik",
                               "gosterge": True, "hareket_algilama": False}
    assert ozet["anons"] == {"var": True, "neden": None, "en_cok": 200}
    assert ozet["panel"]["yoklama_sn"] == 30
    bilgiler = ozet["panel"]["eylemler"]
    assert bilgiler["don"]["desteklenmiyor"] is True
    assert [o["deger"] for o in bilgiler["gece_gorusu"]["oneriler"]] == [
        "otomatik", "acik", "kapali"]
    assert kam.gecit.sayac == {"kare": 0, "canli": 0, "anons": 0,
                               "durdur": 0}      # ozet goruntu istemez

    # tek kare: cizilmis ornek resim (JPEG); canli yayin yok
    kod, basliklar, govde = _ham(port, "GET", "/kamera/kare.jpg")
    assert kod == 200 and basliklar["content-type"] == "image/jpeg"
    assert govde[:3] == b"\xff\xd8\xff"
    assert govde == panel_demo.ORNEK_KARE.read_bytes()
    kod, yanit = _http(port, "GET", "/kamera/canli.m3u8")
    assert kod == 503 and yanit["durum"] == "onizleme" and yanit["hata"]
    assert kam.gecit.sayac["kare"] == 1 and kam.gecit.sayac["canli"] == 1

    # ayarlar: gercek surucunun sozlugu; yon henuz yok (501)
    assert _http(port, "POST", "/kamera/eylem/gece_gorusu",
                 {"deger": "acik"}) == (200, {"tamam": True})
    assert _http(port, "POST", "/kamera/eylem/gosterge",
                 {"deger": "kapat"})[0] == 200
    ayarlar = _http(port, "GET", "/kamera")[1]["ayarlar"]
    assert ayarlar["gece_gorusu"] == "acik" and ayarlar["gosterge"] is False
    kod, yanit = _http(port, "POST", "/kamera/eylem/don", {"deger": "sol"})
    assert kod == 501 and yanit["durum"] == "desteklenmiyor"
    assert _http(port, "POST", "/kamera/eylem/gece_gorusu",
                 {"deger": "mor"})[0] == 400

    # anons: yalniz kaydedilir (ses yok); metin denetimi gercek gecitteki gibi
    assert _http(port, "POST", "/kamera/anons",
                 {"metin": "  Yemek   hazır "}) == (200, {"tamam": True})
    assert kam.gecit.son_anons == "Yemek hazır"
    kod, yanit = _http(port, "POST", "/kamera/anons", {"metin": "x" * 201})
    assert kod == 400 and yanit["durum"] == "gecersiz"

    # kapatinca: goruntu istenmez (409), gecit durdurulur, kart da kapali
    durdur = kam.gecit.sayac["durdur"]
    assert _http(port, "POST", "/kamera/eylem/kapat")[0] == 200
    assert kam.gecit.sayac["durdur"] > durdur
    ozet = _http(port, "GET", "/kamera")[1]
    assert (ozet["durum"], ozet["izlenebilir"]) == ("kapali", False)
    kod, yanit = _http(port, "GET", "/kamera/kare.jpg")
    assert kod == 409 and yanit["durum"] == "kapali"
    assert _http(port, "POST", "/kamera/anons", {"metin": "a"})[0] == 409
    assert _http(port, "GET", "/durum/kamera_salon")[1]["durum"][
        "acik"] is False
    assert _http(port, "POST", "/kamera/eylem/ac")[0] == 200
    assert _http(port, "POST", "/kamera/yayin/kapat") == (200,
                                                          {"tamam": True})


def test_onizleme_kamera_halleri(demo):
    """POST /demo {"kamera": ...}: GET /kamera'nin butun `durum`lari
    (README "Panel hangi durumda ne gostermeli")."""
    port = demo()
    for hal, izlenebilir in (("kapali", False), ("internet_yok", False),
                             ("giris_dusmus", True), ("ulasilamiyor", False),
                             ("kurulmamis", False), ("bilinmiyor", True),
                             ("hazir", True)):
        kod, yanit = _http(port, "POST", "/demo", {"kamera": hal})
        assert kod == 200 and yanit["kamera"] == hal
        ozet = _http(port, "GET", "/kamera")[1]
        assert (ozet["durum"], ozet["izlenebilir"]) == (hal, izlenebilir), hal
        assert (ozet["neden"] is None) == (hal == "hazir"), hal
        assert "192.0.2." not in json.dumps(ozet), hal     # adres sizmaz
    assert _http(port, "POST", "/demo", {"kamera": "olmayan"})[0] == 400
    _http(port, "POST", "/demo", {"kamera": "kurulmamis"})
    kod, yanit = _http(port, "GET", "/kamera/kare.jpg")
    assert kod == 503 and yanit["durum"] == "kurulmamis"


def test_onizleme_kamerasi_misafire_hic_yok(demo):
    """Misafir icin kamera OLMAYAN bir yolla ayni: ayni kod, ayni govde, ayni
    basliklar; hicbir listede adi gecmez ve goruntu gecidine hic gidilmez.
    Evde degilken yonetici 503 alir (goruntu yine istenmez)."""
    port = demo(ortam={"EV_DEMO_DUZEY": "misafir"})
    olmayan = _ham(port, "GET", "/boyle-bir-yol-yok")
    assert olmayan[0] == 404
    for yol in ("/kamera", "/kamera/kare.jpg", "/kamera/canli.m3u8",
                "/kamera/hls/playlist.m3u8?id=abcdefgh"):
        assert _ham(port, "GET", yol) == olmayan, yol
    olmayan = _ham(port, "POST", "/boyle-bir-yol-yok")
    for yol in ("/kamera/eylem/kapat", "/kamera/anons",
                "/kamera/yayin/kapat"):
        assert _ham(port, "POST", yol) == olmayan, yol
    for yol in ("/cihazlar", "/odalar", "/saglik", "/rutinler", "/onar",
                "/kroki/salon"):
        kod, yanit = _http(port, "GET", yol)
        assert kod == 200 and "kamera" not in json.dumps(
            yanit, ensure_ascii=False).lower(), yol
    assert panel_demo.KAMERA.gecit.sayac == {"kare": 0, "canli": 0,
                                             "anons": 0, "durdur": 0}

    _http(port, "POST", "/demo", {"duzey": "yonetici", "ev_agi": "baska_ag"})
    kod, yanit = _http(port, "GET", "/kamera")
    assert (kod, yanit) == (503, {"hata": sunucu.EVDE_DEGIL})
    assert _http(port, "GET", "/kamera/kare.jpg")[0] == 503
    assert panel_demo.KAMERA.gecit.sayac["kare"] == 0


def test_onizleme_kamerayi_kendiliginden_takmaz(agsiz):
    """kur() sunucunun kamera yuvasina dokunmaz (baska testlere sizmasin);
    calistir() ve onizleme fixture'i kamera_tak() ile takar. Eski sunucu
    kipinde /kamera da yoktur."""
    panel_demo.kur()
    assert sunucu.Istek.kamera is None and panel_demo.KAMERA is not None
    kaynak = open(panel_demo.__file__, encoding="utf-8").read()
    assert "acilista_kur(" not in kaynak.replace("acilista_kur() KULLANILMAZ",
                                                 "")


# --- sayfa: rutinler (zamanli / kosullu / modlu) ---

def _islev(ad):
    """Sayfadaki ust duzey `function ad(...) { ... }` metni."""
    es = re.search(r"\n(?:async )?function %s\(.*?\n}\n" % re.escape(ad),
                   SAYFA, re.S)
    assert es, ad
    return es.group(0)


SAYFANIN_BILMEDIGI_RUTIN_ALANLARI = (
    "zaman", "kosul", "sonraki", "mod_baslat", "mod_en_cok_saat",
    "mod_bitis", "surekli", "mod_bitir", "modda_da_kos")


def test_sayfa_rutin_kaydinda_duzenlemedigi_alani_gondermez():
    """Duzenleyici zamani / kosulu / mod ayarlarini DEGISTIREMEZ; kaydederken
    bu anahtarlari hic gondermez (sunucu: gonderilmeyen alan korunur, null
    gonderilen silinir). Kayit govdesi tek yerde, sabit uc alandan kurulur."""
    govde = _islev("rutinGovdesi")
    assert set(re.findall(r"\b(\w+):", govde)) == {
        "baslik", "tetik", "adimlar", "cihaz", "eylem"}
    assert "adim.deger = a.deger" in govde
    for alan in SAYFANIN_BILMEDIGI_RUTIN_ALANLARI:
        assert alan not in govde, alan
    duzen = _islev("rutinDuzenle")
    assert "const govde = rutinGovdesi(adKutusu.value.trim(), taslak);" in duzen
    assert re.findall(r'"/rutinler"\s*,\s*\{post: true, govde: (\w+)\}',
                      duzen) == ["govde"]
    assert duzen.count("govde: ") == 1          # baska kayit istegi yok
    # taslak da yalniz bu uc alani tasir; rutinin geri kalani kopyalanmaz
    taslak = duzen[duzen.index("const taslak = {"):duzen.index("yaprakAc(")]
    assert set(re.findall(r"\b(\w+):", taslak)) == {
        "baslik", "tetik", "adimlar", "cihaz", "eylem", "deger"}
    assert "Object.assign" not in duzen and "..." not in duzen


def test_onizlemede_uc_alanli_kayit_zamani_ve_kosulu_korur(demo):
    """Sayfanin yolladigi govdeyle (yalniz baslik / tetik / adimlar) kayit:
    zaman, kosul ve mod ayarlari sunucuda oldugu gibi kalir."""
    port = demo()
    once = _http(port, "GET", "/rutinler")[1]
    for kimlik in ("aksam_isigi", "film_modu"):
        r = once[kimlik]
        govde = {"baslik": r["baslik"] + " 2", "tetik": r["tetik"],
                 "adimlar": [{a: adim[a] for a in ("cihaz", "eylem", "deger")
                              if a in adim} for adim in r["adimlar"]]}
        kod, yanit = _http(port, "POST", "/rutinler/" + kimlik, govde)
        assert kod == 200, yanit
    sonra = _http(port, "GET", "/rutinler")[1]
    assert sonra["aksam_isigi"]["baslik"] == "Akşam ışığı 2"
    for kimlik, alanlar in (("aksam_isigi", ("zaman", "kosul")),
                            ("film_modu", ("mod_baslat", "kosul",
                                           "mod_bitis"))):
        for alan in alanlar:
            assert sonra[kimlik][alan] == once[kimlik][alan], (kimlik, alan)


def test_sayfa_zamanli_rutini_ayirir_ve_atlanan_adimi_hata_saymaz():
    assert "Kendiliğinden çalışır" in SAYFA
    for islev in ("zamanYazisi", "sonrakiYazisi", "rutinZamani",
                  "rutinEkAyarlari"):
        _islev(islev)
    # atlanan adim (kosul tutmadi / ev disinda) "olmadi" sayilmaz
    hal = _islev("adimHali")
    assert "a.atlandi === true" in hal and "atland" in hal
    assert hal.index("atlandi") < hal.index('a.tamam ? "iyi" : "kotu"')
    assert "a.mod_bitis === true" in _islev("rutinSonucYapragi")
    # "film modu acik" gostergesi YOK: aktif mod API'de yayinlanmiyor
    assert "aktif_mod" not in SAYFA and "modu açık" not in SAYFA.lower()


def test_sayfa_oda_adini_sunucudan_alir():
    """Gorunen ad once sunucunun `ad`i (ev/odalar.json), sonra kroki; `simge`
    yalniz bilinen bir ikonsa kullanilir. Oda kimligi degismez."""
    ad = _islev("odaAdi")
    assert ad.index("oda.ad !== oda.kimlik") < ad.index("oda.kroki.oda.ad")
    assert "IK[oda.simge]" in _islev("odaIkonu")


def test_sayfa_odalari_sunucunun_sirasiyla_dizer():
    """`sira` (ev/odalar.json) varsa odalar ona gore; sirasi olmayanlar
    sonda, eski kuralla (krokisi olan once, sonra ada gore)."""
    i = SAYFA.index("const odaSirasi = function (o)")
    parca = SAYFA[i:i + 500]
    assert 'typeof o.sira === "number" ? o.sira : Infinity' in parca
    assert parca.index("sa !== sb") < parca.index("localeCompare")


def test_sayfa_isteklerini_kokten_yapar():
    """Sayfa / ve /yeni adreslerinden ayni calisir: her istek kokten
    baslar ("/durum/..." gibi), goreli yol ya da tam adres yok."""
    yollar = re.findall(r'\biste\(\s*"([^"]*)"', SAYFA)
    assert len(yollar) > 10
    assert all(y.startswith("/") for y in yollar), yollar
    assert re.search(r'const ONAR_UCU = "/onar"', SAYFA)
    # fetch yalniz uc yerde: genel `iste`, kamera oturumu ve supurge
    # haritasi (If-None-Match); hepsi kokten baslayan `yol`u kullanir
    assert re.findall(r"\bfetch\(([^,)]*)", SAYFA) == ["yol", "yol", "yol"]
    assert 'const yol = "/harita/" + encodeURIComponent(k);' in SAYFA
    assert not re.search(r'\.src\s*=\s*"(?!/)', SAYFA)
    assert "location.pathname" not in SAYFA and "location.href" not in SAYFA


def test_sayfa_ev_disinda_cihazlari_bekletir():
    """`ev_agi.evde === false`: ustte sakin serit (sunucunun cumlesi), yerel
    cihazlar kilitli, /durum yoklamasi durur (503 firtinasi yok). 403 +
    {"hata"} govdesi yalniz GET'te tam sayfa bilgi ekranini acar."""
    assert 'id="ev-serit" role="status" hidden' in SAYFA
    assert 'id="kapali" role="alert" hidden' in SAYFA
    assert "evAgi.evde === false" in _islev("disarida")
    kilit = _islev("kilitli")
    assert "if (!disarida()) return false" in kilit and '"ag_yok"' in kilit
    # serit sunucunun `mesaj`ini yazar; kendi cumlesini uydurmaz
    assert "evAgi.mesaj" in _islev("evAgiCiz")
    yokla = _islev("yokla")
    assert "!kapali && !kilitli(kart)" in yokla
    assert "evDisiYaniti(sonuc)" in yokla
    # 503 "ev aginda degilim" tanimi sunucunun cumlesinden
    assert "503" in _islev("evDisiYaniti")
    kalip = re.search(r"const EVDE_DEGIL = /(.+?)/i;", SAYFA).group(1)
    for cumle in (sunucu.EVDE_DEGIL, sunucu.ISTEMCI_REDDI):
        assert re.match(kalip, cumle, re.I), cumle
    assert not re.match(kalip, "Cihaz cevap vermiyor", re.I)
    # tam sayfa: yalniz GET + 403 + hata metni
    iste = _islev("iste")
    assert "yanit.status === 403 && !secenek.post" in iste
    assert "kapaliGoster(veri)" in iste
    # kapaliyken yalniz yavas bir yoklama (GET /erisim) surer
    dene = _islev("kapaliDene")
    assert 'iste("/erisim")' in dene and "/durum" not in dene
    # kapali ekranin sinifi baska bilesenlerin `.kapali`siyla karismaz
    assert 'class="tam-kapali" id="kapali"' in SAYFA


def test_sayfa_erisim_duzeyini_okur():
    """Duzey GET /erisim'den: misafire ek bir sey cizilmez, izinli adini
    gorur, `ozel` kart kilit rozeti tasir."""
    oku = _islev("erisimOku")
    assert 'iste("/erisim")' in oku and '"izinli"' in oku
    assert "k-ozel" in _islev("bolumlerCiz")
    assert "cihaz.ozel === true" in _islev("bolumlerCiz")


def test_sayfa_kamerayi_genel_kart_olarak_cizmez():
    """Kamera kutucugu yalniz GET /kamera ozeti varsa cizilir (misafire o yol
    404: kutucuk da bolum de yok); genel kart yolu (/durum/<kamera>, buluta
    30 sn'de bir soru) kamera icin hic calismaz."""
    kur = _islev("kartKur")
    assert 'tur === "kamera"' in kur and "durumVar = false" in kur
    yokla = _islev("yokla")
    kamera_dali = yokla.index("if (kart.kamera)")
    assert kamera_dali < yokla.index('iste("/durum/"')
    assert "return;" in yokla[kamera_dali:yokla.index('iste("/durum/"')]
    ciz = _islev("bolumlerCiz")
    dal = ciz[ciz.index("if (kart.kamera)"):]
    dal = dal[:dal.index("try {\n      kutu =")]
    assert "if (kameraOzeti && kart === kameraKarti())" in dal
    assert dal.rstrip().endswith("return;\n    }")
    # rutin duzenleyicisinin "Adım ekle" listesi de kamerayi sunmaz
    assert 'cihazBilgisi[x] && cihazBilgisi[x].tur !== "kamera"' in _islev("rutinDuzenle")
    # 404 (misafir / kamera yok): ozet silinir, kutucuk kalkar
    uygula = _islev("kameraUygula")
    assert "kameraOzeti = null;" in uygula
    # kutucukta goruntu ogesi yok: durum yazisi + gizlilik notu
    kutu = _islev("kameraKutusu")
    assert '"img"' not in kutu and '"video"' not in kutu
    assert "Yalnız izinli cihazlar görür" in kutu
    assert "Yalnız izinli cihazlar görür" in _islev("kameraYapragi")


def test_sayfa_kamerayi_arka_planda_yoklamaz():
    """Her izleme oturumu Xiaomi'ye bir giris: kare ve yayin yalniz kullanici
    dokununca istenir. Arka planda yalniz ozet (GET /kamera) yoklanir."""
    assert "setInterval" not in SAYFA
    # kare ve yayin adresleri yalniz kendi islevlerinde gecer
    assert SAYFA.count("/kamera/kare.jpg") == 1
    assert "/kamera/kare.jpg" in _islev("kameraKare")
    oynat = _islev("kameraOynat")
    assert SAYFA.count("/kamera/canli.m3u8") == oynat.count("/kamera/canli.m3u8") == 2
    assert SAYFA.count('"/kamera/hls/"') == oynat.count('"/kamera/hls/"') == 1
    # ... ve o islevler yalniz kamera sayfasindan cagrilir
    yaprak = _islev("kameraYapragi")
    for ad in ("kameraKare(", "kameraOynat(", "kameraOturumu("):
        assert SAYFA.count(ad) == yaprak.count(ad) + 1, ad      # +1: tanimi
    # ozet yoklamasi baska bir sey istemez
    ozet = _islev("kameraYokla")
    assert re.findall(r'iste\("([^"]*)"', ozet) == ["/kamera"]
    assert "kameraSayfasiAcik() ? kart.aralikMs : 2 * kart.aralikMs" in ozet
    assert "kart.oda === seciliOda || kameraSayfasiAcik()" in ozet
    # yayini herkes icin kapatan uc sayfadan hic cagrilmaz (bosta kalinca
    # gecit kendisi kapatir); sayfa gizlenince goruntu birakilir
    assert "yayin/kapat" not in SAYFA
    assert "visibilitychange" in yaprak and "pagehide" in yaprak
    # kare kendiliginden yenilenmez: sayfadaki zamanlayicilar kare cekmez
    for es in re.finditer(r"setTimeout\(function \(\) \{(.*?)\}", yaprak, re.S):
        assert "kare" not in es.group(1).lower(), es.group(0)


def test_sayfa_kamerada_desteklenmeyen_eyleme_dugme_koymaz():
    """`don` (PTZ) ozetin `desteklenmiyor` isaretiyle elenir — ada gore
    degil; yarin baska bir eylem de ayni isaretle kendiliginden gizlenir."""
    yaprak = _islev("kameraYapragi")
    assert "desteklenmiyor !== true" in yaprak
    assert '"don"' not in SAYFA
    # anons: hazir cumleler + serbest metin, kameranin ucuna
    assert "ANONS_HAZIRLARI" in yaprak and 'iste("/kamera/anons"' in yaprak
    # eylemler genel /eylem yerine kameranin kendi ucuna gider
    assert '"/kamera/eylem/"' in _islev("cihazaGonder")


def test_sayfa_supurge_yapragi_robotun_haritasini_ve_tek_ana_karti_cizer():
    """Supurge yapragi: ortada robotun KENDI haritasi (/harita/<kimlik>,
    ETag sayfada tutulur; /canli yalniz yaprak acikken ve robot calisirken
    ~5 sn'de bir), altinda tek ana kart. Robotu disari yollayan her sey ve
    "Gorevi bitir" basili tutulur; duraklat / eve don / istasyon isleri tek
    dokunus. Kutucuk yalniz durumu gosterir. Hal surucudan (d.hal)."""
    mi = _islev("supurgeMi")
    assert 'tur === "supurge"' in mi and "e.supur && e.duraklat" in mi
    kutu = _islev("supurgeKutusu")
    assert "eylemGonder" not in kutu and "cihazaGonder" not in kutu
    assert "cihazAc(kart)" in kutu and "d.pil" in kutu and "d.hata" in kutu
    # kopukken de supurge yapragi acilir (son gorulen harita soluk)
    ac = _islev("cihazAc")
    assert ac.index("supurgeMi(hedef)) return supurgeYapragi(hedef)") < ac.index("kopukYapragi(hedef)")
    # robotun "ses" eylemi (konusma sesi) supurgeyi "Ses ve görüntü"ye tasimaz
    bol = _islev("bolumBul")
    assert bol.index('tur === "supurge") return "diger"') < bol.index("e.ses")
    harita = _islev("supurgeHaritasi")
    assert '"If-None-Match"' in harita and 'cache: "no-store"' in harita
    assert "yanit.status === 304" in harita and "yanit.status === 404" in harita
    y = _islev("supurgeYapragi")
    # canli kare yalniz calisirken sik; yaprak kapaninca durur
    assert "SUPURGE_CANLI_MS" in y and '"/canli"' in y
    assert "clearTimeout(zaman)" in y and "acikYaprak !== kayit" in y
    assert 'const SUPURGE_HIZLI = ["calisiyor", "donuyor"];' in SAYFA
    assert "const SUPURGE_CANLI_MS = 5000" in SAYFA
    # basili tut: baslatma, devam, yarim is ve "Gorevi bitir"; KAHVE_TUT_MS
    assert "KAHVE_TUT_MS" in y and "tutKur({" in y
    assert 'baslik: adlar.length ? "Seçili odaları temizle" : "Bütün evi temizle"' in y
    assert 'tutKur({baslik: "Görevi bitir"' in y and 'gonder(ad, null, null)' in y
    assert 'baslik: "Yarım işi bitir"' in y and 'gonder("iptal", null, null)' in y
    # baslatma ve devam yalniz basili tutla gider (tek dokunusla degil)
    for ad in ('"supur"', '"devam"', '"oda_temizle"'):
        for satir in y.splitlines():
            if ad in satir and "onclick" in satir:
                raise AssertionError("tek dokunusla gidiyor: " + satir)
    # tek dokunus: duraklat, eve don (sarja_gonder), istasyon isleri
    assert 'gonder("duraklat"' in y and 'gonder("sarja_gonder"' in y
    assert 'm.onclick = function () { gonder(x[0]' in y
    # oda secimi: haritada numaralar, haritasizda adlar; tekrar yalniz odayla
    assert 'secim.join(", ") + (tekrar > 1 ? "; " + tekrar + " kez" : "")' in y
    assert 'if (secim.length && e.oda_temizle) j.appendChild(jeton("tekrar"' in y
    # ayrinti (hazneler, sarf, acik/kapali) POST /eylem/<kimlik>/ayrinti'dan
    assert '"/ayrinti", {post: true}' in y
    # surucu hata cumlesi aynen (yalniz "(kod N)" ayri satira)
    assert 'String(d.hata)' in y and '"Hata kodu "' in y
    # yalniz yapraga ait eylemler (iptal, cocuk kilidi...) rutin adimi olmaz
    assert 'e[ad].tip === "durum" || e[ad].rutin === false' in _islev("rutinDuzenle")
    # azaltilmis hareket: robotun halesi ve baslik halkasi durur
    assert "@media (prefers-reduced-motion:reduce){.sp-robot .hale{display:none}" in SAYFA


def test_sayfa_cihaz_izinlerini_yalniz_yoneticiye_acar():
    """"Cihaz izinleri" girisi yalniz `duzey == "yonetici"` iken cizilir;
    liste ve yazma uclari yalniz o sayfadan cagrilir. Izin: {mac, ad} — tam
    bu iki alan. Kaldirmak iki dokunus + geri al."""
    odalar = _islev("odalarCiz")
    assert 'erisim.duzey === "yonetici"' in odalar
    assert "izin.onclick = erisimYapragi" in odalar
    yaprak = _islev("erisimYapragi")
    for uc in ("/erisim/cihazlar", "/erisim/izin", "/erisim/kaldir"):
        assert SAYFA.count('"%s"' % uc) == yaprak.count('"%s"' % uc) >= 1, uc
    assert "{mac: mac, ad: ad}" in yaprak
    assert "ikiDokunus(sil," in yaprak and "geri: async function" in yaprak
    # son gorulenlerde MAC kisaltilir; modemin adresi icin uyari + iki dokunus
    assert "kisaMac(c.mac)" in yaprak and "modeminki" in yaprak
    assert "if (modem) ikiDokunus(" in yaprak
    # zaten izinli cihaza yeniden izin = AD DEGISIKLIGI: "Geri al" eski adi
    # geri yazar, izni kaldirmaz
    assert "govde: {mac: eski.mac, ad: eski.ad}" in yaprak
    # modem adresinde "Başka ad…" yolu da ikinci bir onay ister
    assert "if (modem && Date.now() > modemOnayi)" in yaprak
    # elle adres ikincil: kapali acilirin icinde
    assert 'acilir("Adresini yazarak ekle"' in yaprak
    # onerilen adlar sunucunun ipucu sozlugunden
    from ev import erisim
    adlar = re.search(r"const IPUCU_ADLARI = \{(.*?)\};", SAYFA, re.S).group(1)
    assert set(re.findall(r"(\w+): \[", adlar)) == set(erisim.IPUCU_ADLARI)
    for oneri in re.findall(r'"([^"]+)"', adlar):
        assert erisim.ad_dogrula(oneri) == oneri


def test_onizleme_kahve_makinesi_gercek_surucuyle(demo):
    """Onizlemedeki kahve makinesi gercek homeconnect_yerel surucusu
    (bellekteki makine): hal, menu ve "yalniz ev agindan" kapisi gercek
    koddan; onizleme dugmesi halleri gezdirir."""
    port = demo()
    kayit = _http(port, "GET", "/cihazlar")[1]["kahve"]
    assert kayit["tur"] == "kahve" and kayit["surucu"] == "homeconnect_yerel"
    assert len(_http(port, "GET", "/menu/kahve")[1]["icecekler"]) == 35
    durum = _http(port, "GET", "/durum/kahve")[1]["durum"]
    assert durum["hal"] == "uyku"
    assert [f["ad"] for f in durum["favoriler"]] == [
        "Sabah", "Cappuccino", "Öğle"]
    for hal in panel_demo.KAHVE_HALLERI:
        assert _http(port, "POST", "/demo", {"kahve": hal})[0] == 200
        kod, yanit = _http(port, "GET", "/durum/kahve")
        assert kod == 200 and yanit["durum"]["hal"] == hal, hal
    _http(port, "POST", "/demo", {"kahve": "hazir"})
    deger = json.dumps({"program": "Espresso", "ml": 40})
    _http(port, "POST", "/demo", {"kahve_uzak": True})
    kod, yanit = _http(port, "POST", "/eylem/kahve/icecek", {"deger": deger})
    assert kod == 403 and "yalnız evdeyken" in yanit["hata"]
    _http(port, "POST", "/demo", {"kahve_uzak": False})
    assert _http(port, "POST", "/eylem/kahve/icecek", {"deger": deger}) == (
        200, {"tamam": True, "sonuc": "Espresso hazırlanıyor"})
    durum = _http(port, "GET", "/durum/kahve")[1]["durum"]
    assert durum["hal"] == "hazirlaniyor"
    assert durum["hal_metni"].startswith("Espresso")


# --- sayfa: kahve makinesi ---

def test_sayfa_kahveyi_yalniz_basili_tutunca_baslatir():
    """Kahve kutucugu yalniz sayfayi acar (eylem gondermez); icecek basili
    tut ile baslar; icecek listesi GET /menu'den, favori adlari /durum'dan
    gelir (sayfaya gomulu ad yok); durdurma dugmesi yok (makine izin
    vermez)."""
    assert '"/menu/"' in SAYFA
    assert "Fincan yerinde mi?" in SAYFA and "İki fincan da yerinde mi?" in SAYFA
    assert "Sabah" not in SAYFA and "Öğle" not in SAYFA
    kutu = _islev("kahveKutusu")
    for yasak in ("/eylem/", "eylemGonder", "cihazaGonder", "iste("):
        assert yasak not in kutu, yasak
    yaprak = _islev("kahveYapragi")
    assert "KAHVE_TUT_MS" in yaprak and "pointercancel" in yaprak
    assert "visibilitychange" in yaprak
    assert "AbortProgram" not in SAYFA and '"durdur"' not in yaprak
    # yalniz ev agindan: 403 cumlesi sunucudan gelir, sayfa onu gosterir
    assert "sonuc.kod === 403" in yaprak
    # bakim yalniz gosterilir: bakim sayfasi hicbir istek gondermez
    bakim = _islev("kahveBakimi")
    assert "post: true" not in bakim and "cihazaGonder" not in bakim


def test_onizleme_tv_dokunmatik_yazi_ve_logolar(agsiz):
    """Onizlemenin TV'si gercek surucuyle (kalici oturum, imlec paketi,
    logo deposu) bellekteki sahte TV'ye gider; logolar URETILMIS PNG."""
    panel_demo.kur()
    tv = sunucu._SURUCULER["tv"]
    durum = tv.durum()
    assert durum["acik"] and durum["uygulama"] == "Netflix"
    tv.isaretci([["m", 30, -20], ["c"], ["t", "selam"], ["d", 1], ["e"],
                 ["b", "BACK"]])
    hal = panel_demo.ayarla()["tv"]
    assert hal["imlec"] == [990, 520] and hal["tik"] == 1
    assert hal["aranan"] == "sela" and hal["tuslar"] == ["BACK"]
    son = time.monotonic() + 5
    while tv.logo("plex") is None and time.monotonic() < son:
        time.sleep(0.05)
    veri, tur = tv.logo("plex")
    assert veri.startswith(b"\x89PNG") and tur == "image/png"
    menu = tv.menu()
    assert menu["sabitler"] == ["plex", "com.smartiptv.app",
                                "youtube.leanback.v4", "netflix"]
    assert tv.logo("com.smartiptv.app") is None      # bilerek logosuz
    assert panel_demo.ayarla(tv="kapali")["tv"]["kip"] == "kapali"
    assert tv.durum() == {"acik": False, "ulasiliyor": False}
    with pytest.raises(webos_kapali()):
        tv.isaretci([["c"]])
    tv.eylem("uygulama", "Plex")         # kapali TV'yi uyandirir
    assert panel_demo.ayarla()["tv"]["kip"] == "kapali"   # ~2 sn acilir
    with pytest.raises(ValueError):
        panel_demo.ayarla(tv="bozuk")


def test_sayfa_tv_yapragi_dokunmatik_ve_logolar():
    """TV yapragi: imlec / tus / yazi yalniz POST /isaretci'den, toplu ve
    tek istek yolda; logolar /logo/'dan (uygulama kimligi sayfada yok,
    sabit uygulamalar sunucudan); ulasilamayan TV baglanti notuna gider."""
    ac = _islev("cihazAc")
    assert ac.index("kopukYapragi(hedef)") < ac.index("tvYapragi(hedef)")
    tv = _islev("tvYapragi")
    assert '"/isaretci/"' in tv and '"/logo/"' in tv and '"/menu/"' in tv
    assert "h.ucusta" in tv and "TV_PAKET_MS" in tv and "TV_PAKET_EN_COK" in tv
    assert "setPointerCapture" in tv and "pointercancel" in tv
    assert '"wheel"' in tv and "passive: false" in tv
    assert "TV_TUT_MS" in tv            # kapatmak basili tutunca
    assert 'removeEventListener("keydown", tusBasildi)' in tv
    assert 'classList.remove("tv-acik")' in SAYFA
    assert "AZ_HAREKET.matches" in tv
    # imlec paketi durum onbellegini bozmaz: cihazaGonder'den gitmez
    yolla = tv[tv.index("const yolla"):tv.index("const gonderSirasi")]
    assert "cihazaGonder" not in yolla and "zamanAsimiMs" in yolla
    for ad in ("Plex", "Smart IPTV", "Netflix", "YouTube"):
        assert ad not in tv, ad
    # yuzey sayfayi kaydirmaz
    assert re.search(r"\.tv-ped\{[^}]*touch-action:none", SAYFA)
    assert re.search(r"\.yaprak\.tv-y\{[^}]*var\(--gomulu-alt\)", SAYFA)
    assert "tvMi(hedef)" in ac and "e.ses_arti" in _islev("tvMi")
