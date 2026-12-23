import json

from ev.arac import kesfet


def test_wiz_tara_cevaplari_toplar():
    cevaplar = [("192.0.2.1", {"result": {"mac": "a1b2"}}),
                ("192.0.2.9", {"result": {"mac": "ffee"}})]

    def sahte_gonder_al(mesaj):
        assert mesaj["method"] == "getPilot"
        return cevaplar

    bulunan = kesfet.wiz_tara(sahte_gonder_al)
    assert bulunan == [{"adres": "192.0.2.1", "mac": "a1b2"},
                       {"adres": "192.0.2.9", "mac": "ffee"}]


def test_yeelight_tara_ssdp_ayristirir():
    ham = ("HTTP/1.1 200 OK\r\nLocation: yeelight://192.0.2.2:55443\r\n"
           "model: color\r\n\r\n")

    def sahte_gonder_al(istek):
        assert "wifi_bulb" in istek
        return [("192.0.2.2", ham)]

    assert kesfet.yeelight_tara(sahte_gonder_al) == [
        {"adres": "192.0.2.2", "model": "color"}]


def test_ha_aktar_xiaomi_token_ve_ip_suzer(tmp_path):
    yedek = {"data": {"entries": [
        {"domain": "xiaomi_miio",
         "data": {"host": "192.0.2.3", "token": "gizlitoken"},
         "title": "Hava temizleyici"},
        {"domain": "hue", "data": {"host": "192.0.2.4"}, "title": "x"},
    ]}}
    dosya = tmp_path / "core.config_entries"
    dosya.write_text(json.dumps(yedek), encoding="utf-8")
    sonuc = kesfet.ha_aktar(dosya)
    taslak = sonuc["cihaz_taslaklari"]
    assert len(taslak) == 1
    (kimlik, cihaz), = taslak.items()
    assert cihaz["adres"] == "192.0.2.3"
    assert cihaz["surucu"] == "miio"
    assert cihaz["token_adi"] == "miio_token_" + kimlik
    assert sonuc["gizli_taslak"]["miio_token_" + kimlik] == "gizlitoken"


def test_ha_aktar_kimlik_cakismaz_model_ve_tur_tasinir(tmp_path):
    yedek = {"data": {"entries": [
        {"domain": "xiaomi_miio", "title": "Hava temizleyici",
         "data": {"host": "192.0.2.3", "token": "a" * 32,
                  "model": "zhimi.airp.mb5"}},
        {"domain": "xiaomi_miio", "title": "Hava Temizleyici",
         "data": {"host": "192.0.2.4", "token": "b" * 32}},
    ]}}
    dosya = tmp_path / "core.config_entries"
    dosya.write_text(json.dumps(yedek), encoding="utf-8")
    taslak = kesfet.ha_aktar(dosya)["cihaz_taslaklari"]
    assert len(taslak) == 2                       # ayni ad: ikinci _2 olur
    bir, iki = (taslak[k] for k in sorted(taslak))
    assert bir["model"] == "zhimi.airp.mb5" and bir["tur"] == "temizleyici"
    assert "model" not in iki and iki["tur"] == "diger"
    assert len({c["token_adi"] for c in taslak.values()}) == 2


def test_ha_aktar_supurge_dreame_surucusu_bilinmeyen_model_disarida(
        tmp_path, monkeypatch, capsys):
    """Dreame tablosundaki supurge `miio` alsaydi sunucu acilista dururdu
    ("modeli tabloda yok"): `dreame` + tur supurge alir. Hicbir tabloda
    olmayan model taslaga ve gizli.json'a girmez, nedeni yazilir. Cikan
    taslak sunucunun kurulum adimindan (surucu.olustur) gecer."""
    from ev import kayit, surucu
    gizli = tmp_path / "gizli.json"
    monkeypatch.setattr(kayit, "GIZLI_DOSYA", gizli)
    yedek = {"data": {"entries": [
        {"domain": "xiaomi_miio", "title": "Süpürge",
         "data": {"host": "192.0.2.5", "token": "d" * 32,
                  "model": "dreame.vacuum.r2394a"}},
        {"domain": "xiaomi_miio", "title": "Priz",
         "data": {"host": "192.0.2.6", "token": "e" * 32,
                  "model": "chuangmi.plug.v3"}},
        {"domain": "xiaomi_miio", "title": "Temizleyici",
         "data": {"host": "192.0.2.3", "token": "a" * 32,
                  "model": "zhimi.airp.mb5"}}]}}
    dosya = tmp_path / "core.config_entries"
    dosya.write_text(json.dumps(yedek), encoding="utf-8")
    sonuc = kesfet.ha_aktar(dosya)
    taslak = sonuc["cihaz_taslaklari"]
    assert sorted(taslak) == ["supurge", "temizleyici"]
    assert (taslak["supurge"]["surucu"], taslak["supurge"]["tur"]) == (
        "dreame", "supurge")
    assert (taslak["temizleyici"]["surucu"],
            taslak["temizleyici"]["tur"]) == ("miio", "temizleyici")
    assert sorted(sonuc["gizli_taslak"]) == ["miio_token_supurge",
                                             "miio_token_temizleyici"]
    assert sonuc["disarida"] == [
        "Priz (chuangmi.plug.v3): miio ve dreame tablosunda yok, "
        "taslaga girmedi"]
    surucu.olustur(taslak, sonuc["gizli_taslak"])    # acilista durmaz
    monkeypatch.setattr("sys.argv", ["kesfet", "--ha-yedek", str(dosya)])
    kesfet.main()
    cikti = capsys.readouterr().out
    assert "atlandi: Priz (chuangmi.plug.v3)" in cikti
    assert "miio_token_priz" not in json.loads(gizli.read_text())


def test_ha_yedek_token_ekrana_yazilmaz_gizliye_600_yazilir(
        tmp_path, monkeypatch, capsys):
    """README "Araclar": sirlari ekrana yazmaz. Token'lar gizli.json'a
    (600) gider, ekrana yalniz adlari."""
    from ev import kayit
    gizli = tmp_path / "gizli.json"
    monkeypatch.setattr(kayit, "GIZLI_DOSYA", gizli)
    yedek = {"data": {"entries": [
        {"domain": "xiaomi_miio", "title": "Temizleyici",
         "data": {"host": "192.0.2.3", "token": "c0ffee" * 5 + "ab"}}]}}
    dosya = tmp_path / "core.config_entries"
    dosya.write_text(json.dumps(yedek), encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["kesfet", "--ha-yedek", str(dosya)])
    kesfet.main()
    cikti = capsys.readouterr().out
    assert "c0ffee" not in cikti and "miio_token_temizleyici" in cikti
    assert json.loads(gizli.read_text())["miio_token_temizleyici"] == \
        "c0ffee" * 5 + "ab"
    assert gizli.stat().st_mode & 0o777 == 0o600


def test_ha_yedek_var_olan_tokeni_ezmez_bozuk_tokeni_yazmaz(
        tmp_path, monkeypatch, capsys):
    """gizli.json'da ayni adla token varsa dokunulmaz (soylenir); 32
    onaltilik olmayan token hic yazilmaz."""
    from ev import kayit
    gizli = tmp_path / "gizli.json"
    gizli.write_text(json.dumps({"miio_token_temizleyici": "eski"}))
    monkeypatch.setattr(kayit, "GIZLI_DOSYA", gizli)
    yedek = {"data": {"entries": [
        {"domain": "xiaomi_miio", "title": "Temizleyici",
         "data": {"host": "192.0.2.3", "token": "a" * 32}},
        {"domain": "xiaomi_miio", "title": "Bozuk",
         "data": {"host": "192.0.2.4", "token": "kisa"}}]}}
    dosya = tmp_path / "core.config_entries"
    dosya.write_text(json.dumps(yedek), encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["kesfet", "--ha-yedek", str(dosya)])
    kesfet.main()
    cikti = capsys.readouterr().out
    assert json.loads(gizli.read_text()) == {"miio_token_temizleyici": "eski"}
    assert "zaten var" in cikti and "miio_token_bozuk" in cikti
    assert "a" * 32 not in cikti and "kisa" not in cikti


def test_smartthings_yer_tutucu_token_gonderilmez(monkeypatch, capsys):
    from ev import kayit
    monkeypatch.setattr(kayit, "gizli_oku", lambda *a: {
        "smartthings_token": "SmartThings kisisel erisim belirteci buraya"})

    def ag_yasak(*a, **k):
        raise AssertionError("yer tutucu token buluta gitti")

    monkeypatch.setattr(kesfet, "_st_http", ag_yasak)
    monkeypatch.setattr("sys.argv", ["kesfet", "--smartthings"])
    kesfet.main()
    assert "gecerli bicimde degil" in capsys.readouterr().out


def test_smartthings_listele():
    def sahte_http(yontem, yol):
        assert (yontem, yol) == ("GET", "/devices")
        return {"items": [{"deviceId": "abc", "label": "Klima"}]}

    assert kesfet.smartthings_listele("TKN", sahte_http) == [
        {"st_id": "abc", "ad": "Klima"}]
