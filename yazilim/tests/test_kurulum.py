"""Kurulum malzemesinin (kurulum/, Dockerfile, compose.yaml, requirements*,
.gitignore, CI) tutarlilik testleri.

Bu testler hicbir sey kurmaz, hicbir servis baslatmaz, systemd'ye / aga
dokunmaz. Denetlenen: birim dosyalari `./haaland` baslaticisiyla ayni
komutu/ortami mi kosuyor, anahtarlar yalniz dinleyicide mi, sertlestirme
yerinde mi, kodun yazdigi klasorler yazilabilir mi, kullanici verisi kod
esitlemesinde korunuyor ve git'e girmiyor mu, bagimlilik dosyalari kodun ice
aktardiklarini kapsiyor mu; betikler sozdizimi olarak saglam mi; dosya
isleyen betikler gecici klasorlerde dogru davraniyor mu. Yalniz onizleme
aktaricisi (kurulum/docker/aktar.py) 127.0.0.1'de gercek soket acar.

⚠️ kur.sh'nin gercek bir Debian'daki kosusu burada SINANMAZ (yonetici,
apt, systemd ister); o, kabul denemesinde bir Debian kapsayicisinda kosar.
"""
import ast
import importlib.metadata
import importlib.util
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

YAZILIM = Path(__file__).resolve().parent.parent
DEPO = YAZILIM.parent
KURULUM = DEPO / "kurulum"
sys.path.insert(0, str(YAZILIM))
sys.path.insert(0, str(DEPO))

from arac import servis  # noqa: E402

HEDEF_DEPO = "/opt/haaland/app"
HEDEF_PYTHON = HEDEF_DEPO + "/yazilim/.venv/bin/python"
ANA_BIRIMLER = ("ev", "dinleyici")
BETIKLER = ("kur.sh", "guncelle.sh", "kaldir.sh", "anahtar-gir.sh", "arac.sh")
SAHTE_ANAHTAR = "sk-ant-api03-SAHTE_TEST_DEGERI-0123456789"
EN_AZ_PYTHON = (3, 13)

BASH = shutil.which("bash")
bash_gerek = pytest.mark.skipif(BASH is None, reason="bash yok")


# --- yardimcilar -----------------------------------------------------------

def birim_oku(ad):
    """Birim dosyasi -> {bolum: [(anahtar, deger), ...]} (sira korunur)."""
    bolumler, bolum = {}, None
    for satir in (KURULUM / ad).read_text(encoding="utf-8").splitlines():
        satir = satir.strip()
        if not satir or satir.startswith("#"):
            continue
        if satir.startswith("["):
            bolum = satir.strip("[]")
            bolumler.setdefault(bolum, [])
            continue
        anahtar, _, deger = satir.partition("=")
        bolumler[bolum].append((anahtar.strip(), deger.strip()))
    return bolumler


def degerler(birim, bolum, anahtar):
    return [d for a, d in birim.get(bolum, []) if a == anahtar]


def tek(birim, bolum, anahtar):
    bulunan = degerler(birim, bolum, anahtar)
    assert len(bulunan) == 1, "%s/%s: %r" % (bolum, anahtar, bulunan)
    return bulunan[0]


def ortam(birim):
    """Environment= satirlari -> sozluk."""
    sonuc = {}
    for deger in degerler(birim, "Service", "Environment"):
        for parca in deger.split():
            ad, _, d = parca.partition("=")
            sonuc[ad] = d
    return sonuc


class HedefDunya:
    """varsayilan_servisler()'in komut/dizin lambdalarina kurulu yollari verir."""
    depo = HEDEF_DEPO
    python = HEDEF_PYTHON


def ortak_metni():
    return (KURULUM / "ortak.sh").read_text(encoding="utf-8")


def ortak_degiskenleri():
    """ortak.sh'deki duz `AD=deger` atamalari."""
    sonuc = {}
    for satir in ortak_metni().splitlines():
        eslesme = re.match(r'^([A-Z_]+)="?([^"#]*?)"?\s*(#.*)?$', satir)
        if eslesme:
            sonuc[eslesme.group(1)] = eslesme.group(2).strip()
    return sonuc


def ortak_listesi(ad):
    """ortak.sh'deki cok satirli `AD="..."` listesi."""
    return ortak_metni().split('\n%s="' % ad, 1)[1].split('"', 1)[0].split()


def modul_yukle(yol, ad):
    tanim = importlib.util.spec_from_file_location(ad, str(yol))
    modul = importlib.util.module_from_spec(tanim)
    tanim.loader.exec_module(modul)
    return modul


def bash(betik, *argumanlar, girdi=None, ortam_eki=None):
    cevre = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
             "HOME": os.environ.get("HOME", "/"), "LC_ALL": "C"}
    cevre.update(ortam_eki or {})
    return subprocess.run(
        [BASH, str(KURULUM / betik)] + list(argumanlar), input=girdi,
        capture_output=True, text=True, timeout=60, env=cevre)


def ortak_ile(kod, ortam_eki=None):
    """ortak.sh'yi okuyup verilen bash kodunu kosar."""
    cevre = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C"}
    cevre.update(ortam_eki or {})
    return subprocess.run(
        [BASH, "-c", 'set -euo pipefail; . "$1"; ' + kod, "bash",
         str(KURULUM / "ortak.sh")],
        capture_output=True, text=True, timeout=60, env=cevre)


def _kod_satirlari(betik):
    """Yorumlar ve son bilgilendirme metni (heredoc) disindaki satirlar."""
    satirlar, heredoc = [], False
    for satir in (KURULUM / betik).read_text(encoding="utf-8").splitlines():
        if heredoc:
            heredoc = satir.strip() != "SON"
            continue
        if re.search(r"<<-?\s*'?SON'?\s*$", satir):
            heredoc = True
            continue
        if not satir.strip().startswith("#"):
            satirlar.append(satir)
    return satirlar


# --- birimler: baslaticiyla ayni is -----------------------------------------

def test_yalniz_iki_birim_var():
    assert sorted(p.name for p in KURULUM.glob("*.service")) == [
        "haaland-dinleyici.service", "haaland-ev.service"]


@pytest.mark.parametrize("ad", ANA_BIRIMLER)
def test_birim_baslaticiyla_ayni_komutu_kosar(ad):
    s = {x.ad: x for x in servis.varsayilan_servisler()}[ad]
    birim = birim_oku("haaland-%s.service" % ad)
    assert tek(birim, "Service", "ExecStart").split() == \
        s.komut(HedefDunya, False)
    assert tek(birim, "Service", "WorkingDirectory") == s.dizin(HedefDunya)


@pytest.mark.parametrize("ad", ANA_BIRIMLER)
def test_birim_baslaticinin_sabit_ortamini_tasir(ad):
    s = {x.ad: x for x in servis.varsayilan_servisler()}[ad]
    birim_ortami = ortam(birim_oku("haaland-%s.service" % ad))
    for anahtar, deger in s.ortam.items():
        assert birim_ortami.get(anahtar) == deger, anahtar
    assert birim_ortami.get("PYTHONUNBUFFERED") == "1"


@pytest.mark.parametrize("ad", ANA_BIRIMLER)
def test_birim_ortak_kurallar(ad):
    birim = birim_oku("haaland-%s.service" % ad)
    assert tek(birim, "Service", "User") == "haaland"
    assert tek(birim, "Service", "Group") == "haaland"
    assert tek(birim, "Service", "EnvironmentFile") == "/etc/haaland/ortam"
    assert tek(birim, "Service", "StateDirectory") == "haaland"
    assert "network-online.target" in tek(birim, "Unit", "After").split()
    assert "network-online.target" in tek(birim, "Unit", "Wants").split()
    # sertlestirme
    assert tek(birim, "Service", "NoNewPrivileges") == "yes"
    assert tek(birim, "Service", "ProtectSystem") == "strict"
    assert tek(birim, "Service", "ProtectHome") == "yes"
    assert tek(birim, "Service", "PrivateTmp") == "yes"
    assert tek(birim, "Service", "CapabilityBoundingSet") == ""
    assert tek(birim, "Service", "AmbientCapabilities") == ""
    aileler = tek(birim, "Service", "RestrictAddressFamilies").split()
    assert {"AF_INET", "AF_NETLINK"} <= set(aileler)   # ip neigh / ip route
    birim_ortami = ortam(birim)
    # Saat dilimi sabit YAZILMAZ: ortam dosyasindan (kur.sh makineden yazar).
    assert "TZ" not in birim_ortami and "EV_SAAT_DILIMI" not in birim_ortami
    # ProtectHome ile celismesin: ev /home altinda olamaz
    assert birim_ortami.get("HOME") == "/var/lib/haaland"
    assert birim_ortami.get("XDG_STATE_HOME", "").startswith("/var/lib/haaland")


@pytest.mark.parametrize("ad,durdurucu", [("ev", "2"), ("dinleyici", "78")])
def test_birimler_hata_olunca_yeniden_baslar_ama_ayar_hatasinda_dongu_yok(
        ad, durdurucu):
    birim = birim_oku("haaland-%s.service" % ad)
    assert tek(birim, "Service", "Restart") == "on-failure"
    assert tek(birim, "Service", "RestartPreventExitStatus") == durdurucu
    assert tek(birim, "Install", "WantedBy") == "multi-user.target"
    assert int(tek(birim, "Unit", "StartLimitBurst")) <= 10
    assert int(tek(birim, "Unit", "StartLimitIntervalSec")) >= 60


def test_ev_sunucusu_ayar_hatasinda_iki_ile_cikar():
    """RestartPreventExitStatus=2 sunucunun kendi cikis koduyla ayni olmali."""
    from ev import sunucu
    import inspect
    assert "SystemExit(2)" in inspect.getsource(sunucu.kayit_ac)


@pytest.mark.parametrize("ad", ANA_BIRIMLER)
def test_birimlerde_kullaniciya_ozgu_yol_yok(ad):
    metin = (KURULUM / ("haaland-%s.service" % ad)).read_text(encoding="utf-8")
    kod = "\n".join(s for s in metin.splitlines()
                    if not s.strip().startswith("#"))
    assert "/Users/" not in kod and "/home/" not in kod
    for yol in re.findall(r"(?<![\w.:/])/[A-Za-z0-9_./-]+", kod):
        assert yol.startswith(("/opt/haaland/app", "/var/lib/haaland",
                               "/etc/haaland")), yol


@pytest.mark.parametrize("ad", ANA_BIRIMLER)
def test_birim_belge_baglantisi_var_olan_bir_yer(ad):
    belge = tek(birim_oku("haaland-%s.service" % ad), "Unit", "Documentation")
    assert belge.startswith("https://"), belge


# --- anahtarlar yalniz dinleyicide -----------------------------------------

def test_anahtarlar_ev_servisinin_ortamina_girmez():
    birim = birim_oku("haaland-ev.service")
    silinen = set(tek(birim, "Service", "UnsetEnvironment").split())
    assert set(servis.YASAK_ORTAM) <= silinen
    assert {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"} <= silinen


def test_dinleyici_anahtarlari_alir_ama_ses_kaydi_kipini_almaz():
    birim = birim_oku("haaland-dinleyici.service")
    silinen = set(tek(birim, "Service", "UnsetEnvironment").split())
    assert "SES_AYIKLA_KAYIT" in silinen
    assert not silinen & {"ELEVENLABS_API_KEY", "ANTHROPIC_API_KEY"}


def test_dinleyici_konusmaci_secimini_acar():
    """Kod varsayilani kapali; servis acik getirir (kapatma: ortam dosyasinda
    SES_STT_KONUSMACI=0). Kodun okudugu ad ile ayni olmali."""
    import inspect
    from ses import stt
    birim_ortami = ortam(birim_oku("haaland-dinleyici.service"))
    assert birim_ortami.get("SES_STT_KONUSMACI") == "1"
    assert 'os.environ.get("SES_STT_KONUSMACI") == "1"' in inspect.getsource(stt)


def test_dinleyici_efendimi_sessiz_getirir():
    import inspect
    from ses import dinleyici
    birim_ortami = ortam(birim_oku("haaland-dinleyici.service"))
    assert birim_ortami.get("SES_EFENDIM") == "0"
    assert 'os.environ.get("SES_EFENDIM") != "0"' in inspect.getsource(dinleyici)


def test_dinleyici_uyaninca_kismayi_acmaz():
    from ses import ev_koprusu
    birim_ortami = ortam(birim_oku("haaland-dinleyici.service"))
    assert "SES_UYANINCA_KIS" not in birim_ortami
    assert ev_koprusu.kisma_ayari_oku(birim_ortami) is None
    assert ev_koprusu.kisma_ayari_oku({"SES_UYANINCA_KIS": "1"}) is not None


def test_dinleyici_erken_denemeyi_acmaz_ama_ornek_anlatir():
    """Kod varsayilani kapali; servis de acmaz (acma: ortam dosyasinda
    SES_ERKEN_DENEME=1). Kodun okudugu ad ile ayni olmali; birim, acilinca
    gerekenleri (bulut STT, --ev) zaten verir."""
    import inspect
    from ses import dinleyici
    birim = birim_oku("haaland-dinleyici.service")
    birim_ortami = ortam(birim)
    assert "SES_ERKEN_DENEME" not in birim_ortami
    assert 'os.environ.get("SES_ERKEN_DENEME") != "1"' in \
        inspect.getsource(dinleyici)
    metin = (KURULUM / "ortam.ornek").read_text(encoding="utf-8")
    assert re.search(r"^# SES_ERKEN_DENEME=1$", metin, flags=re.M)
    assert birim_ortami.get("SES_STT") == "bulut"
    assert "--ev" in tek(birim, "Service", "ExecStart").split()


def test_birim_dosyalarinda_anahtar_degeri_yok():
    for dosya in list(KURULUM.glob("*.service")) + [KURULUM / "ortam.ornek"]:
        for satir in dosya.read_text(encoding="utf-8").splitlines():
            if satir.strip().startswith("#"):
                continue
            assert not re.search(r"(API_KEY|AUTH_TOKEN)\s*=\s*\S", satir), \
                "%s: %s" % (dosya.name, satir)


# --- ortam.ornek -------------------------------------------------------------

def test_ortam_orneginde_deger_satirinin_sonunda_aciklama_yok():
    """systemd EnvironmentFile satir sonu yorumu tanimaz: `AD=1   aciklama`
    yazilirsa deger "1   aciklama" olur."""
    atama = re.compile(r"^(# )?[A-Z][A-Z0-9_]*=")
    bulunan = 0
    for satir in (KURULUM / "ortam.ornek").read_text(encoding="utf-8").splitlines():
        if atama.match(satir):
            bulunan += 1
            assert re.fullmatch(r"(# )?[A-Z][A-Z0-9_]*=\S+", satir), satir
    assert bulunan >= 8


def test_ortam_ornegi_saat_dilimini_kur_betiginin_acabilecegi_bicimde_tutar():
    metin = (KURULUM / "ortam.ornek").read_text(encoding="utf-8")
    assert re.search(r"^# TZ=\S+$", metin, flags=re.M)
    assert re.search(r"^# EV_SAAT_DILIMI=\S+$", metin, flags=re.M)
    kur = (KURULUM / "kur.sh").read_text(encoding="utf-8")
    assert "s|^# TZ=.*|TZ=$dilim|" in kur
    assert "s|^# EV_SAAT_DILIMI=.*|EV_SAAT_DILIMI=$dilim|" in kur


def test_ortam_ornegi_ev_lanini_ve_kilidi_anlatir_ve_sunucu_onlari_okur():
    from ev import erisim
    metin = (KURULUM / "ortam.ornek").read_text(encoding="utf-8")
    deger = re.search(r"^# EV_LANI=(\S+)$", metin, flags=re.M).group(1)
    assert erisim.ev_lani_oku({"EV_LANI": deger})   # gecerli bir ornek
    assert re.search(r"^# EV_ERISIM_KILIT=1$", metin, flags=re.M)
    assert erisim.kilit_acik({"EV_ERISIM_KILIT": "1"})


def test_ortam_ornegindeki_ev_ayarlarini_sunucu_gercekten_okur():
    """EV_ONARIM=0 / EV_HOST koddaki anahtarla ayni mi (yazim hatasi sessiz)."""
    from ev import sunucu
    assert sunucu.onarim_acik({"EV_ONARIM": "0"}) is False
    assert sunucu.host_oku({"EV_HOST": "127.0.0.1"}) == "127.0.0.1"


# --- dinleyici: ev sunucusunu bekler ---------------------------------------

def test_dinleyici_ev_sunucusundan_sonra_baslar_ve_portunu_bekler():
    birim = birim_oku("haaland-dinleyici.service")
    assert "haaland-ev.service" in tek(birim, "Unit", "After").split()
    on = tek(birim, "Service", "ExecStartPre").split()
    assert on[0] == HEDEF_PYTHON
    assert on[1] == HEDEF_DEPO + "/kurulum/port_bekle.py"
    assert (KURULUM / "port_bekle.py").exists()


# --- yazilabilir klasorler: kodun yazdigi her yer --------------------------

def _hedef_yolu(yol):
    return HEDEF_DEPO + "/" + str(Path(yol).resolve().relative_to(DEPO))


def test_ev_biriminde_kodun_yazdigi_klasor_yazilabilir():
    from ev import erisim, kayit, rutin
    yazilan = {_hedef_yolu(kayit.GIZLI_DOSYA.parent),
               _hedef_yolu(kayit.KOK),
               _hedef_yolu(Path(rutin.RUTIN_DOSYA).parent),
               _hedef_yolu(Path(erisim.dosya_yolu()).parent)}
    acik = set(tek(birim_oku("haaland-ev.service"), "Service",
                   "ReadWritePaths").split())
    assert yazilan <= acik, yazilan - acik


def test_dinleyici_biriminde_kodun_yazdigi_klasorler_yazilabilir():
    from ses import tts, vad
    from sohbet import hafiza
    yazilan = {_hedef_yolu(Path(hafiza.HAFIZA_DOSYASI).parent),
               _hedef_yolu(Path(hafiza.ARSIV_KLASORU).parent),
               _hedef_yolu(Path(tts.ONBELLEK_KLASORU).parent),
               _hedef_yolu(Path(vad.MODEL_DOSYASI).parent)}
    acik = set(tek(birim_oku("haaland-dinleyici.service"), "Service",
                   "ReadWritePaths").split())
    assert yazilan <= acik, yazilan - acik


def test_dinleyici_tur_kaydini_acmaz_ve_klasoru_durum_dizininde():
    from ses import tur_kayit
    birim = birim_oku("haaland-dinleyici.service")
    birim_ortami = ortam(birim)
    assert not any(ad.startswith("SES_TUR_KAYIT") for ad in birim_ortami)
    klasor = tur_kayit.klasor_varsayilan(birim_ortami)
    assert str(klasor).startswith("/var/lib/haaland/")
    assert tek(birim, "Service", "UMask") == "0077"


def test_klima_sertifikasi_klasoru_kurulumda_olusur():
    """Surucunun varsayilan yolu servis kullanicisinin evinde (HOME)."""
    from ev.suruculer import samsung_klima
    assert samsung_klima.VARSAYILAN_SERTIFIKA == "~/.config/ev/ac14k_m.pem"
    assert '"$DURUM_DIZINI/.config/ev"' in (KURULUM / "kur.sh").read_text()


# --- ortak.sh <-> birimler / kod -------------------------------------------

def test_ortak_ayarlar_birim_dosyalariyla_tutarli():
    d = ortak_degiskenleri()
    assert d["KULLANICI"] == "haaland"
    assert d["KOK"] == "/opt/haaland"
    assert d["DEPO"] == "$KOK/app"
    assert d["DURUM_DIZINI"] == "/var/lib/haaland"
    assert d["YEDEK_DIZINI"] == "$DURUM_DIZINI/yedek"
    assert d["ORTAM_DOSYASI"] == "$ORTAM_DIZINI/ortam"
    assert d["ORTAM_DIZINI"] == "/etc/haaland"
    assert d["VENV"] == "$DEPO/yazilim/.venv"
    assert d["BIRIMLER"].split() == ["haaland-%s.service" % a
                                     for a in ANA_BIRIMLER]
    assert d["EV_BIRIMI"] == "haaland-ev.service"
    assert d["SES_BIRIMI"] == "haaland-dinleyici.service"
    assert d["EV_PORT"] == str(servis.EV_PORT)
    for birim in d["BIRIMLER"].split():
        assert (KURULUM / birim).exists()
    # /home disinda: ProtectHome=yes yorumlayiciyi gizlemesin
    assert not d["PYTHON_DIZINI"].startswith(("/home", "$HOME", "~"))


def test_python_surumu_en_az_destekleneni_ve_her_yerde_ayni():
    surum = ortak_degiskenleri()["PYTHON_SURUMU"]
    assert tuple(int(p) for p in surum.split(".")) >= EN_AZ_PYTHON
    dockerfile = (DEPO / "Dockerfile").read_text(encoding="utf-8")
    assert "ARG PYTHON_SURUMU=%s\n" % surum in dockerfile


def test_en_az_python_her_yerde_ayni_soylenir():
    """Kahve surucusu TLS-PSK icin 3.13 ister (ssl.set_psk_client_callback)."""
    import inspect
    from ev.homeconnect_yerel import websoket
    assert "Python 3.13+" in inspect.getsource(websoket.tls_psk_baglami)
    assert "Python 3.13 ya da daha yenisi" in (DEPO / "requirements.txt").read_text()
    baslatici = (DEPO / "haaland").read_text(encoding="utf-8")
    assert "sys.version_info < (3, 13)" in baslatici
    ci = (DEPO / ".github" / "workflows" / "test.yml").read_text(encoding="utf-8")
    assert '"3.13"' in ci


def test_veri_listesi_kodun_okudugu_ve_yazdigi_dosyalari_kapsar():
    from ev import erisim, kayit, rutin
    from sohbet import hafiza
    from ses import ag_kaynak
    veri = set(ortak_listesi("VERI"))
    for yol in (kayit.CIHAZ_DOSYA, kayit.GIZLI_DOSYA,
                kayit.ogrenilen_dosyasi(kayit.CIHAZ_DOSYA),
                rutin.RUTIN_DOSYA, erisim.dosya_yolu(),
                DEPO / "ev" / "odalar.json", DEPO / "ev" / "kahve_profil.zip",
                ag_kaynak.CIHAZ_JSON, hafiza.HAFIZA_DOSYASI,
                hafiza.ARSIV_KLASORU):
        goreli = str(Path(yol).resolve().relative_to(DEPO))
        assert goreli in veri, goreli
    # oda krokileri: ev/<oda>/<oda>-cihazlar.json + -plan.svg
    assert {"ev/*/*-cihazlar.json", "ev/*/*-plan.svg"} <= veri


def test_esitleme_veriyi_ve_onbellegi_kopyalamaz_ve_silmez():
    sonuc = ortak_ile("esitleme_dislamalari")
    assert sonuc.returncode == 0, sonuc.stderr
    kaliplar = sonuc.stdout.split()
    for ad in ortak_listesi("VERI") + ortak_listesi("ONBELLEK"):
        assert "/" + ad in kaliplar, ad
    assert "/yazilim/.venv" in kaliplar and "/.git" in kaliplar
    kod = "\n".join(s for s in ortak_metni().splitlines()
                    if not s.strip().startswith("#"))
    assert "--delete" not in kod


@pytest.mark.skipif(shutil.which("rsync") is None, reason="rsync yok")
def test_esitleme_kaliplari_rsync_ile_dogru_dosyalari_atlar(tmp_path):
    """Gercek rsync (kuru kosu): kullanici verisi gitmez; test fikstürleri ve
    ornek dosyalar gider."""
    kaynak = tmp_path / "kaynak"
    gidenler = ["haaland", "ev/sunucu.py", "ev/cihazlar.ornek.json",
                "ev/arac/kroki_ciz.py", "ev/salon/README.md",
                "ev/salon/salon-kroki-cihazlar.ornek.json",
                "ev/tests/veri/salon/salon-cihazlar.json",
                "ev/tests/veri/salon/salon-plan.svg",
                "yazilim/ses/vad.py", "kurulum/kur.sh"]
    kalanlar = ["ev/cihazlar.json", "ev/gizli.json", "ev/gizli.json.yeni",
                "ev/rutinler.json", "ev/rutinler.json.yedek",
                "ev/odalar.json", "ev/ogrenilen.json", "ev/erisim.json",
                "ev/erisim-gorulen.json", "ev/erisim.json.bozuk",
                "ev/kahve_profil.zip", "ev/gizli-yedek/1.json",
                "ev/salon/salon-cihazlar.json", "ev/salon/salon-plan.svg",
                "ev/salon/salon-kroki-cihazlar.json",
                "ev/mutfak/mutfak-plan.svg", "ev/mutfak/mutfak-cihazlar.json",
                "ev/mutfak/mutfak-kroki-cihazlar.json", "ev/klima.pem",
                "yazilim/ses-dugumu/cihaz.json", "yazilim/sohbet/hafiza.md",
                "yazilim/sohbet/arsiv/2026-01-01.jsonl",
                "yazilim/ses/silero_vad.onnx", "yazilim/ses/onay_onbellek/a.mp3",
                "yazilim/.venv/bin/python", "ev/__pycache__/x.pyc",
                ".git/HEAD", "ios/README.md"]
    for goreli in gidenler + kalanlar:
        (kaynak / goreli).parent.mkdir(parents=True, exist_ok=True)
        (kaynak / goreli).write_text("x")
    liste = tmp_path / "dislama"
    sonuc = ortak_ile("esitleme_dislamalari > %s" % liste)
    assert sonuc.returncode == 0, sonuc.stderr
    kuru = subprocess.run(
        ["rsync", "-an", "--exclude-from=%s" % liste, "--out-format=%n",
         str(kaynak) + "/", str(tmp_path / "hedef") + "/"],
        capture_output=True, text=True, timeout=60)
    assert kuru.returncode == 0, kuru.stderr
    giden = {s.rstrip("/") for s in kuru.stdout.split()}
    for goreli in gidenler:
        assert goreli in giden, goreli
    for goreli in kalanlar:
        assert goreli not in giden, goreli


def test_veri_listesi_git_e_ve_docker_imajina_girmez(tmp_path):
    """Her VERI/ONBELLEK kalibi .gitignore'da (git'in kendisi sorulur) ve
    .dockerignore'da; ornekler ve test fikstürleri izlenir."""
    if shutil.which("git") is None:
        pytest.skip("git yok")
    kok = tmp_path / "depo"
    kok.mkdir()
    shutil.copy(DEPO / ".gitignore", kok / ".gitignore")
    shutil.copy(YAZILIM / ".gitignore", kok / "yazilim.gitignore")
    subprocess.run(["git", "init", "-q", str(kok)], check=True)
    (kok / "yazilim").mkdir()
    shutil.move(str(kok / "yazilim.gitignore"), str(kok / "yazilim" / ".gitignore"))

    def yok_sayilir(goreli):
        return subprocess.run(
            ["git", "-C", str(kok), "check-ignore", "--no-index", "-q", goreli],
            timeout=30).returncode == 0

    ornek = {"ev/*/*-cihazlar.json": "ev/salon/salon-cihazlar.json",
             "ev/*/*-plan.svg": "ev/mutfak/mutfak-plan.svg",
             "ev/*.pem": "ev/klima.pem"}
    dockerignore = (DEPO / ".dockerignore").read_text(encoding="utf-8").split()
    for kalip in ortak_listesi("VERI") + ortak_listesi("ONBELLEK"):
        assert yok_sayilir(ornek.get(kalip, kalip)), kalip
        assert kalip in dockerignore, kalip
    for goreli in ("ev/gizli.json.yeni", "ev/rutinler.json.yedek",
                   "ev/erisim.json.bozuk", "yazilim/.venv/bin/python",
                   "ev/__pycache__/sunucu.cpython-314.pyc",
                   "ios/Haaland/Config/Yerel.xcconfig", ".env",
                   # oda krokisi: her oda icin tarif, cizim, liste, onizleme
                   "ev/salon/salon-kroki-cihazlar.json",
                   "ev/yatak_odasi/yatak_odasi-kroki-cihazlar.json",
                   "ev/yatak_odasi/yatak_odasi-plan.svg",
                   "ev/yatak_odasi/yatak_odasi-cihazlar.json",
                   "ev/yatak_odasi/yatak_odasi-ustten.svg",
                   "ev/yatak_odasi/yatak_odasi-ustten.png",
                   ".claude/settings.local.json", "compose.override.yaml"):
        assert yok_sayilir(goreli), goreli
    for goreli in ("ev/cihazlar.ornek.json", "ev/gizli.ornek.json",
                   "ev/rutinler.ornek.json", "ev/odalar.ornek.json",
                   "ev/salon/salon-kroki-cihazlar.ornek.json",
                   "ev/arac/kroki_ciz.py", ".claude/CLAUDE.md",
                   "ev/tests/veri/salon/salon-cihazlar.json",
                   "ev/tests/veri/salon/salon-plan.svg",
                   "kurulum/ortam.ornek", "ios/Haaland/Config/Yerel.ornek.xcconfig",
                   "requirements.txt", "ev/simge/simge-192.png"):
        assert not yok_sayilir(goreli), goreli


# --- ortak.sh yardimcilari (yetki istemeyenler) ------------------------------

@bash_gerek
def test_veri_yollari_yalniz_var_olanlari_ve_kisayol_olmayanlari_verir(tmp_path):
    (tmp_path / "ev" / "salon").mkdir(parents=True)
    (tmp_path / "ev" / "cihazlar.json").write_text("{}")
    (tmp_path / "ev" / "salon" / "salon-plan.svg").write_text("<svg/>")
    (tmp_path / "ev" / "salon" / "salon-kroki-cihazlar.ornek.json").write_text("{}")
    (tmp_path / "ev" / "gizli.json").symlink_to(tmp_path / "yok.json")
    sonuc = ortak_ile('veri_yollari "$KOKU" "$VERI"',
                      {"KOKU": str(tmp_path)})
    assert sonuc.returncode == 0, sonuc.stderr
    assert sonuc.stdout.split() == ["ev/cihazlar.json", "ev/salon/salon-plan.svg"]


@bash_gerek
def test_eski_yedekler_silinir_en_yenileri_kalir(tmp_path):
    for ad in ("20261201-000000", "20261203-000000", "20261202-000000",
               "20261204-000000"):
        (tmp_path / ad).mkdir()
    sonuc = ortak_ile('YEDEK_DIZINI="$Y"; YEDEK_SAYISI=2; eski_yedekleri_sil',
                      {"Y": str(tmp_path)})
    assert sonuc.returncode == 0, sonuc.stderr
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "20261203-000000", "20261204-000000"]


@bash_gerek
def test_ses_eklentisi_secenekle_ya_da_kurulu_biriminden_anlasilir(tmp_path):
    def kurulacak(ses, birim_var):
        if birim_var:
            (tmp_path / "haaland-dinleyici.service").write_text("")
        sonuc = ortak_ile('BIRIM_DIZINI="$B"; SES=%s; kurulacak_birimler' % ses,
                          {"B": str(tmp_path)})
        for p in tmp_path.iterdir():
            p.unlink()
        return sonuc.stdout.split()
    assert kurulacak(0, False) == ["haaland-ev.service"]
    assert kurulacak(1, False) == ["haaland-ev.service", "haaland-dinleyici.service"]
    assert kurulacak(0, True) == ["haaland-ev.service", "haaland-dinleyici.service"]


def test_bagimlilik_esitlemesi_ses_ve_test_paketlerini_sessizce_kaldirmaz():
    kod = "\n".join(_kod_satirlari("ortak.sh"))
    govde = kod.split("bagimliliklari_esitle() {", 1)[1].split("\n}", 1)[0]
    assert "requirements.txt" in govde
    assert "ses_kurulacak" in govde and "requirements-ses.txt" in govde
    assert "import pytest" in govde and "requirements-test.txt" in govde
    assert "--only-binary :all:" in govde


def test_kok_olarak_venv_pythonu_bayt_kodu_birakmaz():
    """Kok olarak kosan `"$VENV/bin/python" -c 'import pytest'` yoklamasi
    servis kullanicisinin sanal ortamina kok sahipli __pycache__ yazar;
    sonraki `uv pip sync` (servis kullanicisi) onu silemez ve kurulum
    "Permission denied" ile durur (Debian 12 kapsayicisinda goruldu). Her
    `-c` yoklamasi servis kullanicisi olarak (kullanici_olarak / kos) ya da
    -B ile kosar."""
    for betik in ("ortak.sh", "arac.sh", "kur.sh"):
        for satir in _kod_satirlari(betik):
            if re.search(r'"\$VENV/bin/python"\s+(-B\s+)?-c\b', satir):
                assert (re.search(r"\b(kullanici_olarak|kos)\s", satir)
                        or '"$VENV/bin/python" -B -c' in satir), (betik, satir)


def test_esitlemeden_once_kok_sahipli_ortam_dosyalari_servis_kullanicisina_doner():
    """Eski surumun kok yoklamalarinin biraktigi dosyalar (zaten kurulu
    kutular) esitlemeden once servis kullanicisina devredilir."""
    kod = "\n".join(_kod_satirlari("ortak.sh"))
    govde = kod.split("bagimliliklari_esitle() {", 1)[1].split("\n}", 1)[0]
    devir = govde.index('find "$VENV" -user root')
    assert 'chown -h "$KULLANICI:"' in govde[devir:devir + 120]
    assert devir < govde.index('"$UV" pip sync')


@bash_gerek
def test_bagimlilik_dosyalari_degismediyse_paket_adimi_internetsiz_atlanir(tmp_path):
    """Guncelleme internetsiz de gecsin (karakter.md degisikligi): son
    BASARILI esitlemeden beri secilen dosyalar ve icerikleri ayniysa uv hic
    cagrilmaz. Dosya degisince, secim degisince (--ses) ya da onceki
    esitleme basarisizsa yeniden esitlenir. uv ve kullanici sahte."""
    depo = tmp_path / "app"
    venv = depo / "yazilim" / ".venv"
    (venv / "bin").mkdir(parents=True)
    sahte_py = venv / "bin" / "python"
    sahte_py.write_text("#!/bin/sh\nexit 1\n")     # 'import pytest' yok
    sahte_py.chmod(0o755)
    for ad in ("requirements.txt", "requirements-ses.txt",
               "requirements-test.txt"):
        (depo / ad).write_text("paket==1.0\n")
    kayit = tmp_path / "uv-cagrilari"
    uv = tmp_path / "uv"
    uv.write_text('#!/bin/sh\n[ -e "%s" ] && exit 2\necho "$*" >> "%s"\n'
                  % (tmp_path / "ag-yok", kayit))
    uv.chmod(0o755)
    ses = ["0"]

    def esitle():
        sonuc = ortak_ile(
            'DEPO="$D/app"; VENV="$D/app/yazilim/.venv"; UV="$D/uv"; '
            'BIRIM_DIZINI="$D/birim"; kullanici_olarak() { "$@"; }; '
            'bagimliliklari_esitle', {"D": str(tmp_path), "SES": ses[0]})
        cagri = kayit.read_text().splitlines() if kayit.exists() else []
        return sonuc, len(cagri)

    sonuc, n = esitle()
    assert sonuc.returncode == 0 and n == 1, sonuc.stderr   # ilk: esitler
    sonuc, n = esitle()
    assert sonuc.returncode == 0 and n == 1                  # ayni: atlar
    assert "paket adimi atlandi" in sonuc.stdout
    assert ".haaland-bagimliliklar" in sonuc.stdout          # zorlama yolu
    (depo / "requirements.txt").write_text("paket==2.0\n")
    sonuc, n = esitle()
    assert n == 2 and "atlandi" not in sonuc.stdout          # degisti: esitler
    ses[0] = "1"
    sonuc, n = esitle()
    assert n == 3                                            # --ses: secim degisti
    assert "requirements-ses.txt" in kayit.read_text().splitlines()[-1]
    (depo / "requirements-ses.txt").write_text("paket==3.0\n")
    (tmp_path / "ag-yok").write_text("")                     # uv basarisiz
    sonuc, _ = esitle()
    assert sonuc.returncode != 0
    (tmp_path / "ag-yok").unlink()
    sonuc, n = esitle()
    assert n == 4                       # basarisiz esitleme damga birakmadi


# --- betikler ---------------------------------------------------------------

@bash_gerek
@pytest.mark.parametrize("betik", BETIKLER + ("ortak.sh",))
def test_betik_sozdizimi_saglam(betik):
    sonuc = subprocess.run([BASH, "-n", str(KURULUM / betik)],
                           capture_output=True, text=True, timeout=30)
    assert sonuc.returncode == 0, sonuc.stderr


@pytest.mark.parametrize("betik", ("haaland", "kurulum/docker/giris.sh"))
def test_posix_betikler_sozdizimi_saglam(betik):
    sonuc = subprocess.run(["sh", "-n", str(DEPO / betik)],
                           capture_output=True, text=True, timeout=30)
    assert sonuc.returncode == 0, sonuc.stderr
    assert os.access(str(DEPO / betik), os.X_OK)


def _sahte_python(yol, surum):
    """`-c` surum denetimine surume gore cevap veren, `-m` ile cagrilinca
    argumanlarini yazan sahte yorumlayici."""
    yol.parent.mkdir(parents=True, exist_ok=True)
    yeni = "0" if tuple(int(p) for p in surum.split(".")[:2]) >= (3, 13) else "1"
    yol.write_text('#!/bin/sh\n'
                   'case "$1" in\n'
                   '  -c) exit %s ;;\n'
                   '  --version) echo "Python %s" ;;\n'
                   '  -m) echo "SAHTE $*" ;;\n'
                   'esac\n' % (yeni, surum))
    yol.chmod(0o755)


def _baslatici(tmp_path, venv=None, sistem=None):
    kok = tmp_path / "kopya"
    (kok / "yazilim").mkdir(parents=True)
    shutil.copy(DEPO / "haaland", kok / "haaland")
    if venv:
        _sahte_python(kok / "yazilim" / ".venv" / "bin" / "python", venv)
    yol_dizini = tmp_path / "bin"
    yol_dizini.mkdir()
    if sistem:
        _sahte_python(yol_dizini / "python3", sistem)
    return subprocess.run(
        ["/bin/sh", str(kok / "haaland"), "durum"], capture_output=True,
        text=True, timeout=30,
        env={"PATH": "%s:/usr/bin:/bin" % yol_dizini, "LC_ALL": "C"})


def test_baslatici_sanal_ortam_yoksa_onu_soyler_eski_pythondan_yakinmaz(tmp_path):
    sonuc = _baslatici(tmp_path, sistem="3.9.6")
    assert sonuc.returncode == 1
    assert "yazilim/.venv yok" in sonuc.stderr
    assert "-m venv yazilim/.venv" in sonuc.stderr
    assert "-r requirements.txt" in sonuc.stderr
    assert "SAHTE" not in sonuc.stdout


def test_baslatici_sanal_ortam_yoksa_yeni_sistem_pythonuyla_not_dusup_calisir(
        tmp_path):
    sonuc = _baslatici(tmp_path, sistem="3.14.2")
    assert sonuc.returncode == 0, sonuc.stderr
    assert "SAHTE -m arac.servis durum" in sonuc.stdout
    assert "yazilim/.venv yok" in sonuc.stderr


def test_baslatici_eski_sanal_ortami_soyler(tmp_path):
    sonuc = _baslatici(tmp_path, venv="3.9.6", sistem="3.14.2")
    assert sonuc.returncode == 1
    assert "yazilim/.venv" in sonuc.stderr and "3.9.6" in sonuc.stderr
    assert "SAHTE" not in sonuc.stdout


def test_baslatici_sanal_ortamla_sessizce_calisir(tmp_path):
    sonuc = _baslatici(tmp_path, venv="3.14.2")
    assert sonuc.returncode == 0, sonuc.stderr
    assert "SAHTE -m arac.servis durum" in sonuc.stdout
    assert sonuc.stderr == ""


@pytest.mark.parametrize("betik", BETIKLER)
def test_betik_hata_olunca_durur_ve_calistirilabilir(betik):
    yol = KURULUM / betik
    metin = yol.read_text(encoding="utf-8")
    assert metin.startswith("#!/usr/bin/env bash\n")
    assert "\nset -euo pipefail\n" in metin
    assert os.access(str(yol), os.X_OK)


@bash_gerek
@pytest.mark.parametrize("betik", BETIKLER)
def test_betik_yardimi_baslik_yorumunu_gosterir(betik):
    sonuc = bash(betik, "--help")
    assert sonuc.returncode == 0, sonuc.stderr
    assert "sudo kurulum/" in sonuc.stdout
    assert "set -euo" not in sonuc.stdout      # yardim kodun icine tasmaz


def test_kur_betigi_servisi_ilk_kez_baslatmaz_ya_da_etkinlestirmez():
    """kur.sh birim yerlestirir; ilk baslatma/etkinlestirme kullanicinin
    komutudur (son ekranda yazar). Yalniz CALISAN servisleri yeni kodla
    yeniden baslatir ve systemd gercekten calisiyorsa."""
    satirlar = _kod_satirlari("kur.sh") + _kod_satirlari("ortak.sh")
    for satir in satirlar:
        assert not re.search(r"systemctl\s+(start|enable|reenable)\b", satir), satir
    kod = "\n".join(_kod_satirlari("kur.sh"))
    assert "is-active" in kod and re.search(r"systemctl restart \$calisanlar", kod)
    assert "if systemd_calisiyor; then" in kod
    son = (KURULUM / "kur.sh").read_text().split("cat <<SON", 1)[1]
    assert "sudo systemctl enable --now $EV_BIRIMI" in son


def test_guncelle_kur_betigini_cagirir_ve_ses_secenegini_aktarir():
    kod = "\n".join(_kod_satirlari("guncelle.sh"))
    assert 'exec "$KAYNAK/kurulum/kur.sh"' in kod
    assert "git -C \"$KAYNAK\" pull --ff-only" in kod
    assert "--ses" in kod


def test_kaldir_veriyi_ancak_acik_secenekle_siler():
    satirlar = _kod_satirlari("kaldir.sh")
    kod = "\n".join(satirlar)
    assert "systemctl disable --now" in kod
    assert not re.search(r"systemctl\s+(start|enable)\b", kod)
    # Klasor silen tek satir --hepsi dalinda
    silenler = [i for i, s in enumerate(satirlar) if re.search(r"\brm -rf\b", s)]
    assert len(silenler) == 1, silenler
    dal = satirlar.index('if [ "$HEPSI" = "1" ]; then')
    dal_sonu = next(i for i in range(dal, len(satirlar)) if satirlar[i] == "fi")
    assert dal < silenler[0] < dal_sonu
    assert satirlar[silenler[0]].strip() == \
        'rm -rf "${KOK:?}" "${ORTAM_DIZINI:?}" "${DURUM_DIZINI:?}"'


@bash_gerek
def test_kaldir_hepsi_yedeksiz_ya_da_disa_aktarsiz_reddedilir():
    sonuc = bash("kaldir.sh", "--hepsi")
    assert sonuc.returncode == 1
    assert "--disa-aktar" in sonuc.stderr and "--yedeksiz" in sonuc.stderr


@bash_gerek
def test_kaldir_disa_aktar_yalniz_veriyi_kopyalar(tmp_path):
    kaynak = tmp_path / "kaynak"
    for goreli, icerik in (("ev/cihazlar.json", "{}"), ("ev/gizli.json", "GIZLI"),
                           ("ev/sunucu.py", "kod"), ("ev/erisim.json", "{}"),
                           ("ev/salon/salon-plan.svg", "<svg/>"),
                           ("ev/arac/kroki_ciz.py", "kod"),
                           ("ev/salon/salon-kroki-cihazlar.ornek.json", "{}"),
                           ("yazilim/sohbet/arsiv/2026-01-01.jsonl", ""),
                           ("yazilim/sohbet/hafiza.md", "not"),
                           ("yazilim/ses/silero_vad.onnx", "model")):
        (kaynak / goreli).parent.mkdir(parents=True, exist_ok=True)
        (kaynak / goreli).write_text(icerik)
    hedef = tmp_path / "disari"
    sonuc = bash("kaldir.sh", "--disa-aktar", str(hedef), ortam_eki={
        "DISA_AKTAR_SINAMA": "1", "DISA_AKTAR_KAYNAK": str(kaynak)})
    assert sonuc.returncode == 0, sonuc.stderr
    assert sorted(str(p.relative_to(hedef)) for p in hedef.rglob("*")
                  if p.is_file()) == [
        "ev/cihazlar.json", "ev/erisim.json", "ev/gizli.json",
        "ev/salon/salon-plan.svg", "yazilim/sohbet/arsiv/2026-01-01.jsonl",
        "yazilim/sohbet/hafiza.md"]
    for yol in [hedef] + list(hedef.rglob("*")):
        kip = stat.S_IMODE(yol.stat().st_mode)
        assert kip == (0o700 if yol.is_dir() else 0o600), yol
    assert "GIZLI" not in sonuc.stdout + sonuc.stderr
    # ikinci kez ayni klasore: ustune yazmaz
    sonuc = bash("kaldir.sh", "--disa-aktar", str(hedef), ortam_eki={
        "DISA_AKTAR_SINAMA": "1", "DISA_AKTAR_KAYNAK": str(kaynak)})
    assert sonuc.returncode == 1 and "zaten var" in sonuc.stderr


def test_betikler_home_assistant_ve_dockera_dokunmaz():
    for betik in BETIKLER + ("ortak.sh",):
        for satir in _kod_satirlari(betik):
            assert not re.search(r"\b(docker|podman)\s+(stop|rm|restart|"
                                 r"compose|kill|run)\b", satir), satir
            assert "homeassistant" not in satir.lower()


@bash_gerek
def test_kur_kontrol_linux_disinda_hicbir_sey_yapmadan_cikar():
    if sys.platform.startswith("linux"):
        pytest.skip("Linux'ta --kontrol gercek denetim yapar")
    sonuc = bash("kur.sh", "--kontrol")
    assert sonuc.returncode == 1
    assert "Linux degil" in sonuc.stdout
    assert "hicbir sey degistirilmedi" in sonuc.stdout
    assert "./haaland demo" in sonuc.stdout


@bash_gerek
def test_kur_bilinmeyen_secenegi_reddeder():
    sonuc = bash("kur.sh", "--zipla")
    assert sonuc.returncode == 1
    assert "bilinmeyen secenek" in sonuc.stderr


@bash_gerek
@pytest.mark.parametrize("betik,arg", [("guncelle.sh", ()), ("kaldir.sh", ()),
                                       ("arac.sh", ("ev.arac.erisim", "liste"))])
def test_yetkisiz_calisinca_hicbir_sey_yapmadan_yol_gosterir(betik, arg):
    if os.geteuid() == 0:
        pytest.skip("yonetici olarak kosuluyor")
    sonuc = bash(betik, *arg)
    assert sonuc.returncode == 1
    assert "yonetici (root) yetkisi" in sonuc.stderr
    assert "sudo" in sonuc.stderr and "--kontrol" in sonuc.stderr


def test_arac_servislerle_ayni_kullanici_ve_saat_dilimiyle_kosar():
    kod = "\n".join(_kod_satirlari("arac.sh"))
    assert 'runuser -u "$KULLANICI"' in kod
    assert 'HOME="$DURUM_DIZINI"' in kod
    assert "env -i" in kod                    # cagiranin ortami (anahtar) gecmez
    assert "API_KEY" not in kod
    assert "ortam_degeri TZ" in kod and "ev_ayarlari" in kod
    assert '"${EV_AYARLARI[@]}"' in kod
    assert "Istanbul" not in kod


@bash_gerek
def test_ev_ayarlari_ortam_dosyasindaki_ev_satirlarini_son_atamayla_verir(tmp_path):
    """arac.sh araca /etc/haaland/ortam'daki EV_* ayarlarini (EV_KONUM,
    EV_LANI, EV_PORT ...) verir; anahtarlar ve yorum satirlari cikmaz."""
    dosya = tmp_path / "ortam"
    dosya.write_text("# EV_KONUM=41.01,28.98\nTZ=Europe/Berlin\n"
                     "EV_KONUM=1,2\nEV_SAAT_DILIMI=Europe/Berlin\n"
                     "ANTHROPIC_API_KEY=%s\nEV_LANI=192.168.0.0/22\n"
                     "EV_KONUM=52.52,13.40\nEVX=1\n" % SAHTE_ANAHTAR)
    sonuc = ortak_ile('ORTAM_DOSYASI="$O"; ev_ayarlari', {"O": str(dosya)})
    assert sonuc.returncode == 0, sonuc.stderr
    assert sonuc.stdout.splitlines() == [
        "EV_KONUM=52.52,13.40", "EV_SAAT_DILIMI=Europe/Berlin",
        "EV_LANI=192.168.0.0/22"]
    bos = ortak_ile('ORTAM_DOSYASI="$O"; ev_ayarlari; echo "|"',
                    {"O": str(tmp_path / "yok")})
    assert bos.returncode == 0 and bos.stdout == "|\n"


def test_kod_esitlemesi_kaynagin_kapali_kiplerini_tasimaz():
    """`umask 077` ile klonlanmis kopya 700/600 verir; kurulu kod yine de
    herkese okunur, kimseye yazilabilir degil, betikler calistirilabilir."""
    kod = "\n".join(_kod_satirlari("ortak.sh"))
    govde = kod.split("kodu_esitle() {", 1)[1].split("\n}", 1)[0]
    assert "--chmod=D0755,F0644" in govde
    assert '"$DEPO/haaland" "$DEPO"/kurulum/*.sh "$DEPO"/kurulum/docker/*.sh' in govde


def test_kur_surum_dosyasini_her_kurulumda_yazar():
    """git kopyasi degilse de SURUM yazilir ("bilinmiyor"); eski bir git
    kurulumundan kalan bayat deger kalmaz."""
    kod = "\n".join(_kod_satirlari("kur.sh"))
    adim = kod.split('kodu_esitle "$KAYNAK"', 1)[1].split("# --- 5.", 1)[0]
    assert adim.count('> "$DEPO/SURUM"') == 2
    assert "printf 'bilinmiyor (%s)\\n'" in adim
    assert 'chmod 0644 "$DEPO/SURUM"' in adim


def test_kur_on_kontrolu_sbin_komutlarini_yetkisiz_kullanicida_da_bulur():
    kod = "\n".join(_kod_satirlari("kur.sh"))
    assert 'PATH="$PATH:/usr/sbin:/sbin"; command -v "$komut"' in kod


def test_kur_yalniz_kontrol_ipucu_verilen_secenekleri_tekrarlar():
    kod = "\n".join(_kod_satirlari("kur.sh"))
    assert "Kurmak icin: sudo %s%s" in kod
    assert '"$0" "$KURULUM_SECENEKLERI"' in kod
    for secenek in ("--ses", "--testlerle", "--baslatma"):
        assert re.search(r"%s\).*KURULUM_SECENEKLERI=" % secenek, kod), secenek


def test_kur_systemd_yokken_baslatma_ipucu_vermez_acikca_uyarir():
    metin = (KURULUM / "kur.sh").read_text(encoding="utf-8")
    son = metin.split("Kurulum bitti.", 1)[1].split("\n", 1)[1]
    calisirken, calismazken = son.split("\nelse\n", 1)
    assert calisirken.startswith("if systemd_calisiyor; then")
    assert "sudo systemctl enable --now $EV_BIRIMI" in calisirken
    calismazken = calismazken.split("\nfi\n", 1)[0]
    assert 'uyari "systemd bu makinede CALISMIYOR' in calismazken
    assert "\n      sudo systemctl enable" not in calismazken
    ses = son.split("Ses eklentisi (dinleyici):", 1)[1]
    assert re.search(r"if systemd_calisiyor; then\s+cat <<SON\s+"
                     r"baslat:\s+sudo systemctl enable --now \$SES_BIRIMI", ses)


def test_kur_yeniden_baslatmadan_once_baslatma_sinirini_sifirlar():
    """StartLimitBurst=5/300 sn: art arda kurulumlar birimi start-limit-hit
    ile durdurmasin."""
    kod = "\n".join(_kod_satirlari("kur.sh"))
    sifirla = kod.index("systemctl reset-failed $calisanlar")
    assert sifirla < kod.index("systemctl restart $calisanlar")


@bash_gerek
def test_ortam_degeri_son_atamayi_okur(tmp_path):
    dosya = tmp_path / "ortam"
    dosya.write_text("# TZ=Europe/Istanbul\nTZ=Europe/Berlin\nX=1\nTZ=UTC\n")
    sonuc = ortak_ile('ORTAM_DOSYASI="$O"; ortam_degeri TZ; echo "|"; '
                      'ortam_degeri YOK; echo "|"', {"O": str(dosya)})
    assert sonuc.returncode == 0, sonuc.stderr
    assert sonuc.stdout == "UTC\n|\n|\n"


# --- anahtar-gir.sh: deger hicbir yere sizmaz ------------------------------

@bash_gerek
def test_anahtar_gir_degeri_yazar_kipi_600_ve_degeri_basmaz(tmp_path):
    dosya = tmp_path / "ortam"
    dosya.write_text("# yorum\nTZ=Europe/Istanbul\nANTHROPIC_API_KEY=eski\n")
    sonuc = bash("anahtar-gir.sh", "ANTHROPIC_API_KEY", "--stdin",
                 girdi="  " + SAHTE_ANAHTAR + "\n",
                 ortam_eki={"ORTAM_DOSYASI": str(dosya)})
    assert sonuc.returncode == 0, sonuc.stderr
    assert SAHTE_ANAHTAR not in sonuc.stdout + sonuc.stderr
    satirlar = dosya.read_text().splitlines()
    assert satirlar.count("ANTHROPIC_API_KEY=" + SAHTE_ANAHTAR) == 1
    assert "ANTHROPIC_API_KEY=eski" not in satirlar     # eskisi degisti
    assert "TZ=Europe/Istanbul" in satirlar and "# yorum" in satirlar
    assert stat.S_IMODE(dosya.stat().st_mode) == 0o600
    assert [p.name for p in tmp_path.iterdir()] == ["ortam"]  # gecici kalmadi
    assert "systemctl restart haaland-dinleyici" in sonuc.stdout


@bash_gerek
@pytest.mark.parametrize("girdi,beklenen", [
    ("", "bos deger"),
    ("abc12\n", "cok kisa"),
    ('export ANTHROPIC_API_KEY="sk-ant-api03-0123456789abcdef"\n',
     "beklenmeyen karakter"),
])
def test_anahtar_gir_bozuk_degeri_yazmaz(tmp_path, girdi, beklenen):
    dosya = tmp_path / "ortam"
    dosya.write_text("TZ=Europe/Istanbul\n")
    sonuc = bash("anahtar-gir.sh", "ANTHROPIC_API_KEY", "--stdin",
                 girdi=girdi, ortam_eki={"ORTAM_DOSYASI": str(dosya)})
    assert sonuc.returncode == 1
    assert beklenen in sonuc.stderr
    assert dosya.read_text() == "TZ=Europe/Istanbul\n"
    if girdi.strip():
        assert girdi.strip() not in sonuc.stdout + sonuc.stderr


@bash_gerek
def test_anahtar_gir_bilinmeyen_adi_ve_argv_degerini_reddeder(tmp_path):
    dosya = tmp_path / "ortam"
    dosya.write_text("")
    sonuc = bash("anahtar-gir.sh", "PATH", "--stdin", girdi=SAHTE_ANAHTAR,
                 ortam_eki={"ORTAM_DOSYASI": str(dosya)})
    assert sonuc.returncode == 1 and "bilinmeyen anahtar adi" in sonuc.stderr
    # Deger komut satirindan verilemez: ikinci arguman yalniz --stdin olabilir.
    sonuc = bash("anahtar-gir.sh", "ANTHROPIC_API_KEY", SAHTE_ANAHTAR,
                 girdi="", ortam_eki={"ORTAM_DOSYASI": str(dosya)})
    assert sonuc.returncode != 0
    assert SAHTE_ANAHTAR not in sonuc.stdout + sonuc.stderr
    assert dosya.read_text() == ""


@bash_gerek
def test_anahtar_gir_durum_yalniz_adlari_soyler(tmp_path):
    dosya = tmp_path / "ortam"
    dosya.write_text("ELEVENLABS_API_KEY=%s\n" % SAHTE_ANAHTAR)
    sonuc = bash("anahtar-gir.sh", "--durum",
                 ortam_eki={"ORTAM_DOSYASI": str(dosya)})
    assert sonuc.returncode == 0
    assert "ELEVENLABS_API_KEY: yazili" in sonuc.stdout
    assert "ANTHROPIC_API_KEY: YOK" in sonuc.stdout
    assert SAHTE_ANAHTAR not in sonuc.stdout + sonuc.stderr


# --- port_bekle.py ----------------------------------------------------------

def port_bekle():
    return modul_yukle(KURULUM / "port_bekle.py", "kurulum_port_bekle")


def test_port_bekle_port_acilinca_doner():
    pb = port_bekle()
    an = [0.0]
    denemeler = []

    def acik_mi(port):
        denemeler.append(port)
        return len(denemeler) >= 3

    assert pb.bekle(8757, 60, acik_mi=acik_mi, saat=lambda: an[0],
                    uyu=lambda sn: an.__setitem__(0, an[0] + sn)) is True
    assert denemeler == [8757] * 3


def test_port_bekle_sure_dolunca_vazgecer_ama_cikis_kodu_sifir():
    pb = port_bekle()
    an = [0.0]
    satirlar = []
    kod = pb.main(["5"], ortam={"EV_PORT": "8799"}, yaz=satirlar.append,
                  acik_mi=lambda port: False, saat=lambda: an[0],
                  uyu=lambda sn: an.__setitem__(0, an[0] + sn))
    assert kod == 0                       # dinleyici yine de baslar
    assert 5 <= an[0] <= 6
    assert "8799" in satirlar[0] and "acilmadi" in satirlar[0]


def test_port_bekle_bozuk_girdide_varsayilana_duser():
    pb = port_bekle()
    gorulen = []
    pb.main(["abc"], ortam={"EV_PORT": "x"}, yaz=lambda s: None,
            acik_mi=lambda port: gorulen.append(port) or True)
    assert gorulen == [pb.VARSAYILAN_PORT]


@pytest.mark.parametrize("secenek", ["--help", "-h"])
def test_kapsayici_girisi_help_ile_hicbir_sey_baslatmaz(secenek):
    """`docker run <imaj> --help`: kullanim yazilir, cd/exec yok (ana
    makinede /opt/haaland/app olmasa da 0 doner)."""
    sonuc = subprocess.run(["sh", str(KURULUM / "docker" / "giris.sh"),
                            secenek], capture_output=True, text=True,
                           timeout=30)
    assert sonuc.returncode == 0, sonuc.stderr
    assert "sunucu" in sonuc.stdout and "demo" in sonuc.stdout


def test_port_bekle_help_beklemeden_ve_baglanmadan_cikar(capsys):
    pb = port_bekle()

    def dokunmamali(port):
        raise AssertionError("--help porta baglanmamali")
    assert pb.main(["--help"], ortam={}, acik_mi=dokunmamali) == 0
    assert "SANIYE" in capsys.readouterr().out
    assert pb.main(["--bilinmeyen"], ortam={}, acik_mi=dokunmamali) == 2


def test_port_bekle_yalniz_baglanmayi_dener_dinlemez():
    pb = port_bekle()
    cagri = []

    def baglan(adres, timeout):
        cagri.append(adres)
        raise ConnectionRefusedError()

    assert pb.port_acik(8757, baglan=baglan) is False
    assert cagri == [("127.0.0.1", 8757)]


# --- portlar ----------------------------------------------------------------

def test_dinleyici_portlari_kodla_ayni_birbirinden_farkli_ve_on_kontrolde():
    from arac import muzik_kumanda
    from ses import muzik_modu, telefon
    d = ortak_degiskenleri()
    assert d["KONUS_PORT"] == str(telefon.VARSAYILAN_PORT)
    assert d["MUZIK_PORT"] == str(muzik_modu.VARSAYILAN_PORT)
    assert muzik_kumanda.VARSAYILAN_PORT == muzik_modu.VARSAYILAN_PORT
    portlar = [d[ad] for ad in ("EV_PORT", "KONUS_PORT", "MUZIK_PORT")]
    assert len(set(portlar)) == len(portlar), portlar
    kur = (KURULUM / "kur.sh").read_text(encoding="utf-8")
    assert 'portlar="$EV_PORT $KONUS_PORT $MUZIK_PORT"' in kur


# --- bagimlilik dosyalari -----------------------------------------------------

def kilit(dosya):
    """requirements dosyasi -> ({ad: surum}, [-r ...])."""
    sonuc, icerilen = {}, []
    for satir in (DEPO / dosya).read_text(encoding="utf-8").splitlines():
        satir = satir.split("#", 1)[0].strip()
        if not satir:
            continue
        if satir.startswith("-r "):
            icerilen.append(satir[3:].strip())
            continue
        gereksinim = satir.split(";", 1)[0].strip()
        ad, _, surum = gereksinim.partition("==")
        assert surum, "surum sabitlenmemis: %r" % satir
        ad = ad.strip().lower().replace("_", "-")
        assert ad not in sonuc, "iki kez: %s" % ad
        sonuc[ad] = surum.strip()
    return sonuc, icerilen


# Kodun calisma zamaninda ice aktardigi ucuncu taraf paketler taranirken
# disarida tutulanlar: testler, secmeli yollar.
SECMELI = {"faster_whisper",   # yerel STT (SES_STT=yerel), elle kurulur
           "sounddevice"}      # bu makinenin mikrofonu, elle kurulur
TARANMAYAN = ("tests", ".venv", "__pycache__", "ses-dugumu", "salon")
YEREL_MODULLER = {"ev", "ses", "sohbet", "arac"}


def calisma_zamani_ice_aktarmalari(*koklar):
    bulunan = {}
    for kok in koklar:
        for yol in kok.rglob("*.py"):
            goreli = yol.relative_to(DEPO).parts
            if any(p in TARANMAYAN for p in goreli):
                continue
            agac = ast.parse(yol.read_text(encoding="utf-8"))
            for dugum in ast.walk(agac):
                adlar = []
                if isinstance(dugum, ast.Import):
                    adlar = [a.name for a in dugum.names]
                elif (isinstance(dugum, ast.ImportFrom) and dugum.level == 0
                      and dugum.module):
                    adlar = [dugum.module]
                for ad in adlar:
                    tepe = ad.split(".")[0]
                    if (tepe in sys.stdlib_module_names
                            or tepe in YEREL_MODULLER or tepe in SECMELI):
                        continue
                    bulunan.setdefault(tepe, str(yol.relative_to(DEPO)))
    return bulunan


def test_ev_sunucusunun_ice_aktardigi_her_paket_requirements_txt_de():
    """Ev sunucusu yalniz requirements.txt ile kurulur (Docker, kur.sh)."""
    kilitli, _ = kilit("requirements.txt")
    for paket, nerede in sorted(calisma_zamani_ice_aktarmalari(
            DEPO / "ev", KURULUM).items()):
        assert paket.lower().replace("_", "-") in kilitli, (
            "%s (%s) requirements.txt'te yok" % (paket, nerede))


def test_ses_eklentisinin_ice_aktardigi_her_paket_kilitlerde():
    ev, _ = kilit("requirements.txt")
    ses, icerilen = kilit("requirements-ses.txt")
    assert icerilen == ["requirements.txt"]
    assert not set(ev) & set(ses), set(ev) & set(ses)   # tek yerde sabit
    for paket, nerede in sorted(calisma_zamani_ice_aktarmalari(YAZILIM).items()):
        ad = paket.lower().replace("_", "-")
        assert ad in ev or ad in ses, (
            "%s (%s) requirements-ses.txt'te yok" % (paket, nerede))


def test_calisma_zamani_kilitleri_gelistirme_paketlerini_tasimaz():
    for dosya in ("requirements.txt", "requirements-ses.txt"):
        kilitli, _ = kilit(dosya)
        for ad in ("pytest", "faster-whisper", "sounddevice", "mpremote",
                   "ctranslate2", "pip", "setuptools"):
            assert ad not in kilitli, (dosya, ad)
    assert "pytest" in kilit("requirements-test.txt")[0]


def test_kilitteki_dogrudan_bagimliliklar_bu_ortamla_ayni_surumde():
    """Kurulan, testlerin kostugu surumler olsun."""
    kilitli = dict(kilit("requirements.txt")[0])
    kilitli.update(kilit("requirements-ses.txt")[0])
    for ad in ("aioesphomeapi", "aiowebostv", "anthropic", "cryptography",
               "numpy", "onnxruntime", "requests"):
        try:
            kurulu = importlib.metadata.version(ad)
        except importlib.metadata.PackageNotFoundError:
            continue
        assert kilitli[ad] == kurulu, (
            "%s: kilit %s, bu ortam %s — kilidi yeniden uret "
            "(requirements.txt basindaki yontem)" % (ad, kilitli[ad], kurulu))


# --- Docker / compose / CI ----------------------------------------------------

def test_dockerfile_ev_sunucusunu_yetkisiz_kullaniciyla_kosar():
    metin = (DEPO / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:${PYTHON_SURUMU}-slim AS taban" in metin
    son = metin.split("AS sunucu", 1)[1]
    assert "USER haaland" in son
    assert 'ENTRYPOINT ["sh", "/opt/haaland/app/kurulum/docker/giris.sh"]' in son
    assert "-r /opt/haaland/app/requirements.txt" in metin
    assert "--only-binary=:all:" in metin
    assert "requirements-ses.txt" not in son        # ses eklentisi imajda yok


def test_compose_ev_ana_makine_agi_ve_veri_klasoruyle_demo_yalniz_yerelde():
    metin = (DEPO / "compose.yaml").read_text(encoding="utf-8")
    ev = metin.split("\n  ev:\n", 1)[1].split("\n  demo:\n", 1)[0]
    demo = metin.split("\n  demo:\n", 1)[1]
    assert "network_mode: host" in ev
    assert "- ./ev:/opt/haaland/app/ev" in ev
    assert "network_mode" not in demo
    assert '"127.0.0.1:${HAALAND_DEMO_PORT:-8780}:8780"' in demo
    assert "command: demo" in demo


def test_onizleme_portu_her_yerde_8780_ve_dinleyicinin_portlarindan_ayri():
    """Onizleme (ev.panel_demo) 8780'de; 8758 dinleyicinin muzik kumandasi,
    8759 telefon ucu, 8757 ev sunucusu. Ayni makinede birlikte calisirlar."""
    demo = (DEPO / "ev" / "panel_demo.py").read_text(encoding="utf-8")
    assert 'os.environ.get("EV_DEMO_PORT", "8780")' in demo
    assert "${DEMO_PORT:-8780}" in (KURULUM / "docker" / "giris.sh").read_text(
        encoding="utf-8")
    assert aktar().VARSAYILAN_DINLE == "0.0.0.0:8780"
    assert "127.0.0.1:8780" in (DEPO / "haaland").read_text(encoding="utf-8")
    assert "127.0.0.1:8780" in servis.KULLANIM
    from ses import muzik_modu, telefon
    assert 8780 not in (muzik_modu.VARSAYILAN_PORT, telefon.VARSAYILAN_PORT,
                        servis.EV_PORT)


def test_ci_uc_bagimlilik_dosyasini_kurar_ve_iki_takimi_kosar():
    ci = (DEPO / ".github" / "workflows" / "test.yml").read_text(encoding="utf-8")
    for parca in ("requirements.txt", "requirements-ses.txt",
                  "requirements-test.txt", "pytest ev/tests",
                  "pytest tests", "swift test"):
        assert parca in ci, parca


# --- onizleme aktaricisi (kurulum/docker/aktar.py) ----------------------------

def aktar():
    return modul_yukle(KURULUM / "docker" / "aktar.py", "kurulum_aktar")


def test_aktar_adres_ve_secenekleri_cozer():
    a = aktar()
    assert a.adres_coz("0.0.0.0:8780") == ("0.0.0.0", 8780)
    for bozuk in ("8780", ":8780", "h:0", "h:99999", "h:x"):
        with pytest.raises(ValueError):
            a.adres_coz(bozuk)
    s = a.secenekler(["--ic-port", "19000", "--", "python", "-m", "x"])
    assert s.ic_port == 19000 and s.komut == ["python", "-m", "x"]
    assert a.secenekler([]).komut[1:] == ["-m", "ev.panel_demo"]


def test_aktar_istenen_durusu_basari_sayar_baska_sinyali_128_n():
    import signal
    a = aktar()
    assert a.cikis_kodu(0, []) == 0
    assert a.cikis_kodu(3, [signal.SIGTERM]) == 3
    assert a.cikis_kodu(-signal.SIGTERM, [signal.SIGTERM]) == 0
    assert a.cikis_kodu(-signal.SIGKILL, [signal.SIGTERM]) == 128 + 9
    assert a.cikis_kodu(-signal.SIGTERM, []) == 128 + 15


def _bos_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_aktar_yalniz_yerelde_dinleyen_sureci_disariya_aktarir(tmp_path):
    """Alt surec (onizleme yerine kucuk bir HTTP sunucusu) EV_DEMO_PORT'ta,
    yalniz 127.0.0.1'de dinler; aktarici baska porttan ona ulastirir ve
    TERM'de alt sureci de kapatir."""
    dis, ic = _bos_port(), _bos_port()
    sunucu = ("import os, http.server\n"
              "class I(http.server.BaseHTTPRequestHandler):\n"
              "    def do_GET(self):\n"
              "        govde = ('merhaba ' + self.client_address[0]).encode()\n"
              "        self.send_response(200)\n"
              "        self.send_header('Content-Length', str(len(govde)))\n"
              "        self.end_headers(); self.wfile.write(govde)\n"
              "    def log_message(self, *a): pass\n"
              "http.server.HTTPServer(('127.0.0.1', int(os.environ['EV_DEMO_PORT'])),"
              " I).serve_forever()\n")
    surec = subprocess.Popen(
        [sys.executable, str(KURULUM / "docker" / "aktar.py"),
         "--dinle", "127.0.0.1:%d" % dis, "--ic-port", str(ic), "--",
         sys.executable, "-c", sunucu],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        bitis = time.monotonic() + 20
        while True:
            try:
                yanit = urllib.request.urlopen(
                    "http://127.0.0.1:%d/" % dis, timeout=2).read()
                break
            except OSError:
                assert surec.poll() is None, surec.communicate()
                assert time.monotonic() < bitis, "aktarici acilmadi"
                time.sleep(0.2)
        assert yanit == b"merhaba 127.0.0.1"
    finally:
        surec.terminate()
        kod = surec.wait(timeout=15)
    assert kod == 0           # istenen durus: alt surec TERM ile bitti
    # TERM alt surece de iletildi: ic port kapandi
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", ic), timeout=1).close()
