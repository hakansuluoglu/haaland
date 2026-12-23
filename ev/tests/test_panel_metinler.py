"""Panelin sahibine konustugu cumleler: gunluk kaydi gibi degil, urun gibi.

Iki nokta zinciri yok, cihazin adi kendi yapraginda yinelenmez, bildirimde
ham veri (JSON) yok, Kelvin sayisi yerine ton adi. Saf yardimcilar node ile
gercekten kosturulur (node yoksa atlanir); gerisi sayfa metni uzerinden.
"""
import json
import re
import shutil
import subprocess

import pytest

from ev import sunucu

SAYFA = (sunucu.KOK / "panel.html").read_text(encoding="utf-8")
NODE = shutil.which("node")
node_gerek = pytest.mark.skipif(NODE is None, reason="node yok")


def _islev(ad):
    es = re.search(r"\n(?:async )?function %s\(.*?\n}\n" % re.escape(ad),
                   SAYFA, re.S)
    assert es, ad
    return es.group(0)


def _tek_satir(ad):
    """`function ad(...) { ... }` tek satirlik yardimci."""
    es = re.search(r"\nfunction %s\(.*\}\n" % re.escape(ad), SAYFA)
    assert es, ad
    return es.group(0)


def kostur(islevler, ifade):
    """Sayfadaki islevleri node'da tanimlar, `ifade`nin JSON degerini doner."""
    betik = "\n".join([_tek_satir("sayiMi")] + [_islev(a) for a in islevler] +
                      ["console.log(JSON.stringify(%s));" % ifade])
    sonuc = subprocess.run([NODE, "-e", betik], capture_output=True,
                           text=True, timeout=20)
    assert sonuc.returncode == 0, sonuc.stderr
    return json.loads(sonuc.stdout)


YARDIMCI = ("buyukBas", "cumle", "hataCumlesi", "kelvinAdi")


@node_gerek
def test_hata_cumlesi_iki_nokta_zinciri_kurmaz():
    sonuc = kostur(YARDIMCI, """[
      hataCumlesi("not yazılamadı: ekran meşgul"),
      hataCumlesi("not yazılamadı: ekran meşgul", "Çay makinesi"),
      hataCumlesi("cevap vermedi"),
      hataCumlesi("cevap vermedi.", "Iris"),
      hataCumlesi("a: b: c"),
      hataCumlesi("saat 18:30'da"),
      hataCumlesi("")]""")
    assert sonuc == [
        "Not yazılamadı — ekran meşgul.",
        "Çay makinesi: not yazılamadı — ekran meşgul.",
        "Cevap vermedi.",
        "Iris: cevap vermedi.",
        "A — b, c.",
        "Saat 18:30'da.",
        "Bir hata verdi."]


ONERILER = ('{oneriler: [{etiket: "Sıcak beyaz", deger: 2700}, '
            '{etiket: "Doğal beyaz", deger: 4000}, '
            '{etiket: "Soğuk beyaz", deger: 6500}]}')


@node_gerek
def test_kelvin_yerine_hazir_tonun_adi():
    cagrilar = ["kelvinAdi(%s, %s)" % (ONERILER, k)
                for k in (1700, 2700, 3000, 3350, 3700, 4000, 5000, 5800,
                          6500, 9000)]
    cagrilar += ["kelvinAdi({}, 3000)", "kelvinAdi(%s, null)" % ONERILER]
    sonuc = kostur(YARDIMCI, "[%s]" % ", ".join(cagrilar))
    assert sonuc == [
        "Sıcak beyaz", "Sıcak beyaz", "Sıcak beyaz", "Sıcak – doğal arası",
        "Doğal beyaz", "Doğal beyaz", "Doğal – soğuk arası",
        "Soğuk beyaz", "Soğuk beyaz", "Soğuk beyaz", "", ""]


def test_sahibin_gordugu_yerde_kelvin_sayisi_yok():
    assert '+ " K"' not in SAYFA
    assert "kelvinAdi(" in _islev("tonAdi")
    assert "kelvinAdi(" in _islev("degerYazisi")


def test_bildirim_ham_veri_gostermez():
    gonder = _islev("eylemGonder")
    assert "JSON.stringify" not in gonder
    assert "duzYazi(" in gonder


def test_cihaz_adi_kendi_yapraginda_yinelenmez():
    coklu = _islev("cokluGonder")
    assert "kendiYapragi(" in coklu and "hataCumlesi(" in coklu
    assert 'cihaz.ad + ": "' not in SAYFA
    assert "acikYaprak.hedef === kart" in _islev("kendiYapragi")


def test_ev_disi_seridi_sunucuyu_ozne_yapar():
    ciz = _islev("evAgiCiz")
    assert "evAgi.mesaj" in ciz                  # sunucunun cumlesi aynen
    assert "Ev ağında değilim" not in ciz
    assert "yine çalışır" in ciz                 # buluttan calisanlar adiyla
    assert "kilitli(" in ciz


# --- yaprak / kutucuk duzeltmeleri ---

def test_temizleyici_ayari_yalniz_kendi_modunda():
    """Fan hizi yalniz "elle", favori hiz yalniz "favori" modda gecerli:
    surucu bunu `yalniz_mod` ile soyler, yaprak o modda degilken gizler
    (mod bilinmiyorsa gosterir). Etikette kural yazmaz."""
    from ev.suruculer import miio
    s = miio.MiioSurucu({"surucu": "miio", "adres": "192.0.2.1",
                         "model": "zhimi.airp.mb5", "token_adi": "t"},
                        {"t": "00" * 16})
    bilgi = s.EYLEM_BILGI
    assert bilgi["fan_hizi"]["yalniz_mod"] == "elle"
    assert bilgi["favori_hiz"]["yalniz_mod"] == "favori"
    assert "(" not in bilgi["fan_hizi"]["etiket"]
    kur = _islev("denetimleriKur")
    assert "b.yalniz_mod" in kur and "modaBagla(" in kur
    bagla = _islev("modaBagla")
    assert "bilinen && !ayniDeger(v, mod)" in bagla


def test_soundbar_caliyorsa_calan_ve_durdur():
    blok = _islev("calanBlogu")
    assert "Çalan: " in blok and "Yayını durdur" in blok
    assert "kok.hidden = !u" in blok          # yalniz bir sey calarken
    assert "calanBlogu(" in _islev("cihazYapragi")
    # kutucuk: simge cihazin; sessiz hali deger yuvasinda
    kutu = _islev("cihazKutusu")
    assert '(sessiz ? "sessiz" : "ses")' not in kutu
    assert 'ikonDegistir(ikS, kirmizi ? "kopuk" : ikAd)' in kutu


def test_temizleyici_kutucugu_insan_diliyle():
    kutu = _islev("cihazKutusu")
    assert '"PM2.5 "' not in kutu
    assert '"Hava " + havaDurumu(' in kutu


@node_gerek
def test_rutinler_odanin_cihazlarina_dokunanlar_once():
    sonuc = kostur(("rutinSirasi",), """rutinSirasi({
      film: {adimlar: [{cihaz: "tv"}]},
      kahve: {adimlar: [{cihaz: "kahve"}]},
      gece: {adimlar: [{cihaz: "tv"}, {cihaz: "lamba"}]},
      bos: {}}, ["kahve", "lamba"])""")
    assert sonuc == ["kahve", "gece", "film", "bos"]
    assert "rutinleriCiz()" in _islev("odaCiz")


@node_gerek
def test_film_rutinleri_ayri_simge_alir():
    tablo = re.search(r"const RUTIN_IKONU = \[.*?\];", SAYFA, re.S).group(0)
    betik = "\n".join([tablo, _islev("ipucuIkonu"), "console.log(JSON.stringify(["
                       "'Film modu film_modu', 'Film bitti film_bitti', "
                       "'Film keyfi film_keyfi', 'İyi geceler iyi_geceler'"
                       "].map(function (m) { return ipucuIkonu(RUTIN_IKONU, m, 'oynat'); })));"])
    sonuc = subprocess.run([NODE, "-e", betik], capture_output=True,
                           text=True, timeout=20)
    assert sonuc.returncode == 0, sonuc.stderr
    assert json.loads(sonuc.stdout) == ["oynat", "tamam", "tv", "ay"]


# --- acilis: son bilinen durum (yerel onbellek) ---

ONBELLEK = ("onbellekKapsami", "onbellegeUygun", "onbellekSec", "onbellekDiske",
            "onbellekSil", "onbellekYaz", "onbellekUygula")
SAHTE_TARAYICI = """
const ONBELLEK_ANAHTARI = "ev.durumlar", ONBELLEK_OMUR_MS = 12 * 3600 * 1000,
      ONBELLEK_BEKLEME_MS = 12000;
let onbellek = null, onbellekZamani = null, tahminZamani = null;
const depo = {};
const localStorage = {getItem: k => (k in depo ? depo[k] : null),
                      setItem: (k, v) => { depo[k] = String(v); },
                      removeItem: k => { delete depo[k]; }};
let erisim = null, kartlar = {};
const cizilen = [];
function yenidenCiz(k) { cizilen.push(k.kimlik); }
function sayacGuncelle() {}
function kart(kimlik, cihaz) {
  return {kimlik, cihaz, durumVar: true, sonDurum: null, sonKopuk: null, tahmini: false};
}
"""


def _onbellek(senaryo):
    betik = "\n".join([SAHTE_TARAYICI, _tek_satir("sayiMi")] +
                      [_islev(a) for a in ONBELLEK] + [senaryo])
    sonuc = subprocess.run([NODE, "-e", betik], capture_output=True,
                           text=True, timeout=20)
    assert sonuc.returncode == 0, sonuc.stderr
    return json.loads(sonuc.stdout)


@node_gerek
def test_onbellek_kapsami_ve_secim():
    sonuc = _onbellek("""
      const kayit = {kapsam: "yonetici|", cihazlar: {
        lamba: {d: {acik: true}, t: 50e6},
        eski: {d: {acik: true}, t: 1},
        gelecek: {d: {acik: true}, t: 99e6},
        gizli: {d: {acik: true}, t: 50e6},
        kamera: {d: {acik: true}, t: 50e6},
        gonderilmeyen: {d: {acik: true}, t: 50e6},
        bozuk: {d: [1], t: 50e6}, constructor: {d: {}, t: 50e6}}};
      const izinli = {lamba: {tur: "isik"}, eski: {tur: "isik"},
        gelecek: {tur: "isik"}, gizli: {tur: "isik", ozel: true},
        kamera: {tur: "kamera"}, bozuk: {tur: "isik"}};
      console.log(JSON.stringify([
        onbellekKapsami(null), onbellekKapsami({duzey: "yonetici"}),
        onbellekKapsami({duzey: "izinli", ad: "Salon tableti"}),
        Object.keys(onbellekSec(kayit, "yonetici|", izinli, 50e6 + 5000)),
        onbellekSec(kayit, "misafir|", izinli, 50e6),
        onbellekSec(null, "yonetici|", izinli, 50e6)]));""")
    assert sonuc == ["?", "yonetici|", "izinli|Salon tableti", ["lamba"],
                     None, None]


@node_gerek
def test_onbellek_tahmini_cizer_baska_kapsamda_siler():
    sonuc = _onbellek("""
      // yonetici bakti: lamba ve TV'nin gercek durumu yazildi
      erisim = {duzey: "yonetici"};
      kartlar = {lamba: kart("lamba", {tur: "isik"}), tv: kart("tv", {tur: "tv"}),
                 kam: kart("kam", {tur: "kamera"})};
      onbellekUygula({lamba: {tur: "isik"}, tv: {tur: "tv"}, kam: {tur: "kamera"}});
      onbellekYaz(kartlar.lamba, {acik: true, parlaklik: 40});
      onbellekYaz(kartlar.tv, {acik: false});
      onbellekYaz(kartlar.kam, {acik: true});        // kamera yazilmaz
      onbellekDiske();
      const yazilan = Object.keys(JSON.parse(depo["ev.durumlar"]).cihazlar).sort();
      // ayni tarayici, yeni sayfa, yine yonetici: once son bilinen cizilir
      onbellek = null;
      kartlar = {lamba: kart("lamba", {tur: "isik"}), tv: kart("tv", {tur: "tv"})};
      onbellekUygula({lamba: {tur: "isik"}, tv: {tur: "tv"}});
      const tahmin = [kartlar.lamba.tahmini, kartlar.lamba.sonDurum, kartlar.tv.sonDurum];
      // kopan cihazin kaydi silinir
      onbellekYaz(kartlar.tv, null); onbellekDiske();
      const tvSonra = Object.keys(JSON.parse(depo["ev.durumlar"]).cihazlar);
      // misafir ayni tarayicidan: kapsam baska -> hicbir sey cizilmez, kayit silinir
      onbellek = null; erisim = {duzey: "misafir"};
      kartlar = {lamba: kart("lamba", {tur: "isik"})};
      onbellekUygula({lamba: {tur: "isik"}});
      const misafir = [kartlar.lamba.sonDurum, kartlar.lamba.tahmini,
                       JSON.parse(depo["ev.durumlar"]).cihazlar];
      // yonetici donse de eski kayit gitmis
      onbellek = null; erisim = {duzey: "yonetici"};
      kartlar = {lamba: kart("lamba", {tur: "isik"})};
      onbellekUygula({lamba: {tur: "isik"}});
      clearTimeout(tahminZamani);
      console.log(JSON.stringify([yazilan, tahmin, tvSonra, misafir,
                                  kartlar.lamba.sonDurum]));""")
    assert sonuc == [
        ["lamba", "tv"],
        [True, {"acik": True, "parlaklik": 40}, {"acik": False}],
        ["lamba"],
        [None, False, {}],
        None]


@node_gerek
def test_onbellek_bu_bakana_gelmeyen_cihazi_cizmez_ve_atar():
    sonuc = _onbellek("""
      erisim = {duzey: "izinli", ad: "Tablet"};
      kartlar = {lamba: kart("lamba", {tur: "isik"}), kasa: kart("kasa", {tur: "diger"})};
      onbellekUygula({lamba: {tur: "isik"}, kasa: {tur: "diger"}});
      onbellekYaz(kartlar.lamba, {acik: true}); onbellekYaz(kartlar.kasa, {acik: true});
      onbellekDiske();
      // sunucu artik kasayi yollamiyor (izin daraldi)
      onbellek = null;
      kartlar = {lamba: kart("lamba", {tur: "isik"})};
      onbellekUygula({lamba: {tur: "isik"}});
      clearTimeout(tahminZamani);
      console.log(JSON.stringify(Object.keys(JSON.parse(depo["ev.durumlar"]).cihazlar)));""")
    assert sonuc == ["lamba"]


def test_onbellek_yalniz_gercek_cevabi_yazar_ve_tahmin_denetimsiz():
    assert "onbellekYaz(kart, sonuc.veri.durum)" in _islev("yokla")
    assert "onbellekYaz(" not in _islev("iyimser")
    assert "onbellekYaz(" not in _islev("durumUygula")
    assert "kart.tahmini = false" in _islev("durumUygula")
    assert "kart.tahmini" in _islev("iyimser")
    assert "onbellekSil()" in _islev("kapaliGoster")
    assert "o.tahmini" in _islev("gucDegistir")
    assert "kart.tahmini" in _islev("klimaGuc")
    assert "kart.tahmini = eski[kimlik].tahmini" in _islev("modelKur")
    yukle = _islev("yukle")
    assert "erisimOku()" in yukle and "onbellekUygula(c.veri)" in yukle
    assert yukle.index("erisimOku()") < yukle.index("onbellekUygula(")
    for kutu in ("isikKutusu", "cihazKutusu", "klimaKutusu", "supurgeKutusu"):
        assert '"bekliyor"' in _islev(kutu), kutu


# --- dokunus hissi (uygulama icinde) ---

def test_dokunus_yalniz_kullanici_eyleminden():
    d = _islev("dokunus")
    assert "messageHandlers.dokunus" in d and "postMessage(tur)" in d
    # yoklama / saglik / durum cizimi asla titretmez
    for islev in ("yokla", "saglikYenile", "durumUygula", "izle",
                  "onbellekUygula", "yukle"):
        assert "dokunus(" not in _islev(islev), islev
    for islev in ("eylemGonder", "isikEylemi", "klimaGonder", "hataGoster",
                  "rutinCalistir", "surukleBagla"):
        assert "dokunus(" in _islev(islev), islev
    # basili tutma: kahve, supurge, TV gucu baslarken ve tamamlaninca
    assert SAYFA.count('dokunus("tut")') == 3
    assert SAYFA.count('dokunus("ates")') == 3
    kullanilan = set(re.findall(r'dokunus\("([a-z]+)"\)', SAYFA))
    assert kullanilan == {"hafif", "tut", "ates", "basari", "hata"}


def test_uygulama_dokunus_mesajini_yalniz_panelden_alir():
    dosya = (sunucu.KOK.parent / "ios" / "Haaland" / "Haaland" /
             "PanelGorunumu.swift")
    if not dosya.exists():
        pytest.skip("uygulama kaynagi yok (yalniz ev/ kurulu)")
    swift = dosya.read_text(encoding="utf-8")
    assert "WKScriptMessageHandler" in swift
    assert 'static let ad = "dokunus"' in swift
    assert "frameInfo.isMainFrame" in swift
    assert "EvAdresi.ayniKaynak(kaynak, taban)" in swift
    assert "mesaj.body as? String" in swift
    assert "#if os(iOS)" in swift and "default: break" in swift
    kullanilan = set(re.findall(r'dokunus\("([a-z]+)"\)', SAYFA))
    for tur in kullanilan:
        assert 'case "%s":' % tur in swift, tur


# --- baskasinin cihazi: priz simgesi ve guc olcumu (ham anahtar yazilmaz) ---

@node_gerek
def test_guc_olcumu_okunur_birimle():
    """Sablon priz surucusunun (skills/writing-device-drivers ornek_priz)
    `guc_w` alani: yaprakta "Güç" etiketiyle "42 W", kucuk degerde ondalik
    virgulle; ham "Guc w" satiri cikmaz."""
    betik = (_tek_satir("watt") + "console.log(JSON.stringify("
             "[watt(42.4), watt(0.4), watt(3.25), watt(1500)]));")
    cikti = subprocess.run([NODE, "-e", betik], capture_output=True,
                           text=True, timeout=20)
    assert cikti.returncode == 0, cikti.stderr
    sonuc = json.loads(cikti.stdout)
    assert sonuc == ["42 W", "0,4 W", "3,3 W", "1500 W"]
    olcum = re.search(r"const OLCUM = \{.*?\};", SAYFA, re.S).group(0)
    assert 'guc_w: ["Güç", watt]' in olcum and 'watts: ["Güç", watt]' in olcum


def test_genel_kutucuk_acik_prizin_gucunu_yazar():
    kutu = _islev("cihazKutusu")
    assert "acik && (sayiMi(d.guc_w) || sayiMi(d.watts))" in kutu
    assert "alt = watt(sayiMi(d.guc_w) ? d.guc_w : d.watts)" in kutu
    # ulasiliyor (cevapsiz TV / soundbar) yaprakta satir olmaz
    disi = re.search(r"const OLCUM_DISI = \{.*?\};", SAYFA, re.S).group(0)
    assert "ulasiliyor: 1" in disi


def test_izleyici_ve_kutucuk_hatalari_konsola_iz_birakir():
    """Bir izleyici / kutucuk islevi patlarsa sayfa durur ama hata yutulmaz:
    tarayici konsolunda gorunur (kendi kutucugunu yazan icin)."""
    for ad in ("durumUygula", "izle", "yenidenCiz", "bolumlerCiz"):
        assert "console.error(h)" in _islev(ad), ad
