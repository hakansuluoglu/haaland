"""`./haaland` komutlarinin systemd yolu (kurulu Linux makinesi) — testler.

Hicbir test gercek systemctl/journalctl/sudo calistirmaz: komutlar
SahteSistem'in kaydina duser. Mac davranisinin degismedigi `kip`
testleriyle sabitlenir (darwin'de bu yol hicbir kosulda secilmez).
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from arac import servis, servis_systemd as ss

SIMDI = 1800000000


def show(**alanlar):
    varsayilan = {"LoadState": "loaded", "ActiveState": "active",
                  "SubState": "running", "MainPID": "4321",
                  "ActiveEnterTimestamp": "@%d" % (SIMDI - 3600),
                  "UnitFileState": "enabled", "Result": "success",
                  "ExecMainStatus": "0", "NRestarts": "0"}
    varsayilan.update(alanlar)
    return "".join("%s=%s\n" % cift for cift in varsayilan.items())


class SahteSistem:
    def __init__(self, birimler=None, yonetici=False, sudo=True):
        # birim adi -> `systemctl show` ciktisi
        self.birimler = {ss.birim_adi(ad): show() for ad in
                         ("ev", "dinleyici")}
        self.birimler.update(birimler or {})
        self.komutlar = []
        self.cikti = []
        self.yonetici = yonetici
        self.sudo = sudo
        self.yonetim_kodu = 0
        self.surecler = []
        self.simdi = float(SIMDI)
        self.dolu_portlar = {servis.EV_PORT}
        self.ortam_metni = ""      # /etc/haaland/ortam; None = okunamadi

    def calistir(self, argv):
        self.komutlar.append(list(argv))
        temel = argv[1:] if argv[0] == "sudo" else argv
        if temel[:2] == ["systemctl", "show"]:
            return 0, self.birimler.get(temel[2], show(
                LoadState="not-found", ActiveState="inactive",
                SubState="dead", MainPID="0", UnitFileState=""))
        if temel[0] == "systemctl":
            return self.yonetim_kodu, ("Failed to start: Access denied\n"
                                       if self.yonetim_kodu else "")
        if temel[0] == "journalctl":
            return 0, "2026-01-01T12:00:00+0000 evpi python[1]: dinliyorum\n"
        raise AssertionError("beklenmeyen komut: %r" % (argv,))

    def yaz(self, *parcalar):
        self.cikti.append(" ".join(str(p) for p in parcalar))

    def saat(self):
        return self.simdi

    def uyu(self, sn):
        self.simdi += sn

    @property
    def metin(self):
        return "\n".join(self.cikti)

    def yonetimler(self):
        """show/journalctl disindaki (durum degistiren) komutlar."""
        return [k for k in self.komutlar
                if "show" not in k and "journalctl" not in k]


def sistem(sahte):
    return ss.Sistem(
        calistir=sahte.calistir, yaz=sahte.yaz,
        yonetici_mi=lambda: sahte.yonetici, sudo_var=lambda: sahte.sudo,
        listele=lambda: list(sahte.surecler),
        cwd_bul=lambda pid: None,
        lan_adresi=lambda: "192.0.2.31",
        port_dolu=lambda port: port in sahte.dolu_portlar,
        ortam_metni=lambda: sahte.ortam_metni,
        saat=sahte.saat, uyu=sahte.uyu,
        servisler=servis.varsayilan_servisler())


# --- kip: Mac davranisi degismez -------------------------------------------

@pytest.mark.parametrize("ortam", [{}, {"HAALAND_SYSTEMD": "1"},
                                   {"HAALAND_SYSTEMD": "evet"}])
def test_macte_systemd_yolu_hicbir_kosulda_secilmez(ortam):
    assert ss.kip(ortam, "darwin", birim_var=lambda: True) is False


def test_linuxta_birim_kuruluysa_systemd_yolu_secilir():
    assert ss.kip({}, "linux", birim_var=lambda: True) is True
    assert ss.kip({}, "linux", birim_var=lambda: False) is False


def test_linuxta_ortam_degiskeni_zorlar_ya_da_kapatir():
    assert ss.kip({"HAALAND_SYSTEMD": "1"}, "linux",
                  birim_var=lambda: False) is True
    assert ss.kip({"HAALAND_SYSTEMD": "0"}, "linux",
                  birim_var=lambda: True) is False


def test_birim_kurulu_yalniz_dosya_varligina_bakar():
    aranan = []

    def var_mi(yol):
        aranan.append(yol)
        return yol == "/etc/systemd/system/haaland-dinleyici.service"

    assert ss.birim_kurulu(var_mi=var_mi) is True
    assert ss.birim_kurulu(var_mi=lambda yol: False) is False
    assert "/etc/systemd/system/haaland-ev.service" in aranan


def test_servis_main_macte_eski_yoldan_gider(monkeypatch):
    """servis.main() darwin'de systemd modulunun main'ini CAGIRMAZ."""
    cagrildi = []
    monkeypatch.setattr(servis.sys, "platform", "darwin")
    monkeypatch.setenv("HAALAND_SYSTEMD", "1")
    monkeypatch.setattr(ss, "main", lambda argv=None: cagrildi.append(argv))
    monkeypatch.setattr(servis, "gercek_dunya", lambda: "DUNYA")
    monkeypatch.setattr(servis, "calis", lambda argv, dunya: 7)
    monkeypatch.setattr(servis.sys, "argv", ["servis", "durum"])
    assert servis.main() == 7
    assert cagrildi == []


def test_servis_main_linuxta_birim_varsa_systemd_yoluna_gider(monkeypatch):
    monkeypatch.setattr(servis.sys, "platform", "linux")
    monkeypatch.setenv("HAALAND_SYSTEMD", "1")
    monkeypatch.setattr(ss, "main", lambda argv=None: ("SYSTEMD", argv))
    monkeypatch.setattr(servis, "gercek_dunya",
                        lambda: pytest.fail("pidfile yoluna girildi"))
    monkeypatch.setattr(servis.sys, "argv", ["servis", "durum", "ev"])
    assert servis.main() == ("SYSTEMD", ["durum", "ev"])


# --- durum ------------------------------------------------------------------

def test_durum_calisan_iki_servisi_ve_panel_adresini_yazar():
    sahte = SahteSistem()
    assert ss.calis(["durum"], sistem(sahte)) == 0
    assert sahte.metin.count("✅") == 2
    assert "PID 4321, systemd" in sahte.metin
    assert "1 saat once" in sahte.metin
    assert "acilista kendiliginden baslar" in sahte.metin
    assert "http://192.0.2.31:8757" in sahte.metin
    assert sahte.yonetimler() == []          # durum hicbir seyi degistirmez
    assert not any(k[0] == "sudo" for k in sahte.komutlar)


def test_durum_hatasiz_cikmis_servisi_calismiyor_sayar_ve_kayda_yonlendirir():
    # Hatasiz (kod 0) cikmis ya da durdurulmus servis: systemd "inactive" der.
    sahte = SahteSistem({ss.birim_adi("dinleyici"): show(
        ActiveState="inactive", SubState="dead", MainPID="0")})
    ss.calis(["durum"], sistem(sahte))
    satir = [s for s in sahte.cikti if "Dinleyici" in s][0]
    assert "❌" in satir and "calismiyor" in satir
    assert "./haaland kayit dinleyici" in satir


def test_durum_hata_ile_kapanani_ve_kurulmamis_birimi_ayirir():
    sahte = SahteSistem({
        ss.birim_adi("ev"): show(ActiveState="failed", SubState="failed",
                                 Result="exit-code", ExecMainStatus="1",
                                 MainPID="0"),
        ss.birim_adi("dinleyici"): show(LoadState="not-found",
                                        ActiveState="inactive",
                                        SubState="dead", MainPID="0",
                                        UnitFileState="")})
    ss.calis(["durum"], sistem(sahte))
    assert "HATA ile kapandi (exit-code, cikis kodu 1)" in sahte.metin
    assert "systemd birimi kurulu degil (haaland-dinleyici.service)" in sahte.metin
    assert "Ev paneli su an KAPALI" in sahte.metin


def test_durum_acilista_baslamayacak_servisi_soyler():
    sahte = SahteSistem({ss.birim_adi("ev"): show(UnitFileState="disabled")})
    ss.calis(["durum"], sistem(sahte))
    assert "acilista BASLAMAZ (sudo systemctl enable haaland-ev.service)" \
        in sahte.metin


def test_durum_systemd_disinda_calisan_kopyayi_gosterir():
    sahte = SahteSistem()
    sahte.surecler = [
        servis.Surec(4321, 60, "python3.14",
                     "/opt/haaland/app/yazilim/.venv/bin/python -m "
                     "ses.dinleyici --kaynak ag --sohbet --ev"),
        servis.Surec(777, 60, "python3",
                     "python3 -m ses.dinleyici --kaynak ag --sohbet --ev")]
    ss.calis(["durum"], sistem(sahte))
    assert "systemd DISINDA calisan kopya var (PID 777)" in sahte.metin
    assert "PID 4321)" not in sahte.metin.split("DISINDA")[1].splitlines()[0]


# --- ses eklentisi istege bagli: yalniz ev birimi kurulu ------------------

def yalniz_ev():
    return SahteSistem({ss.birim_adi("dinleyici"): show(
        LoadState="not-found", ActiveState="inactive", SubState="dead",
        MainPID="0", UnitFileState="")})


def test_durum_kurulmamis_ses_eklentisini_ariza_saymaz_kurulumu_soyler():
    sahte = yalniz_ev()
    ss.calis(["durum"], sistem(sahte))
    satir = [s for s in sahte.cikti if "Dinleyici" in s][0]
    assert "❌" not in satir and "istege bagli" in satir
    assert "sudo kurulum/kur.sh --ses" in satir
    assert ss.durum(sistem(yalniz_ev())) is True    # ev calisiyor: hepsi iyi


def test_ad_verilmezse_yalniz_kurulu_birimler_yonetilir():
    sahte = yalniz_ev()
    sahte.yonetici = True
    assert ss.calis(["baslat"], sistem(sahte)) == 0
    assert sahte.yonetimler() == [["systemctl", "start", "haaland-ev.service"]]
    sahte = yalniz_ev()
    sahte.yonetici = True
    assert ss.calis(["durdur"], sistem(sahte)) == 0
    assert sahte.yonetimler() == [["systemctl", "stop", "haaland-ev.service"]]


def test_ad_verilirse_kurulu_degilse_de_systemctl_e_iletilir():
    """Acikca istenen servis suzulmez: systemctl'in kendi hatasi gorunur."""
    sahte = yalniz_ev()
    sahte.yonetici = True
    ss.calis(["yeniden", "dinleyici"], sistem(sahte))
    assert sahte.yonetimler() == [
        ["systemctl", "restart", "haaland-dinleyici.service"]]


def test_hicbir_birim_kurulu_degilse_kurulumu_soyler_calistirmaz():
    sahte = SahteSistem({ss.birim_adi(ad): show(
        LoadState="not-found", ActiveState="inactive", SubState="dead",
        MainPID="0", UnitFileState="") for ad in ("ev", "dinleyici")})
    sahte.yonetici = True
    assert ss.calis(["baslat"], sistem(sahte)) == 1
    assert sahte.yonetimler() == []
    assert "sudo kurulum/kur.sh" in sahte.metin


def test_durum_port_cevap_vermiyorsa_uyarir():
    sahte = SahteSistem()
    sahte.dolu_portlar = set()
    ss.calis(["durum"], sistem(sahte))
    assert "8757 numarali port henuz cevap vermiyor" in sahte.metin


def test_durum_zaman_damgasi_cozulemezse_patlamaz():
    sahte = SahteSistem({ss.birim_adi("ev"): show(
        ActiveEnterTimestamp="Thu 2026-01-01 12:00:00 +00")})
    assert ss.calis(["durum"], sistem(sahte)) == 0
    assert "Ev sunucusu (panel + ev cihazlari): calisiyor (PID" in sahte.metin


# --- baslat / durdur / yeniden ----------------------------------------------

def test_yeniden_tek_servisi_sudo_ile_yeniden_baslatir():
    sahte = SahteSistem()
    assert ss.calis(["yeniden", "ev"], sistem(sahte)) == 0
    assert sahte.yonetimler() == [
        ["sudo", "systemctl", "restart", "haaland-ev.service"]]


def test_baslattiktan_sonra_durumu_okumadan_once_bekler():
    # `systemctl start` hemen doner; baslar baslamaz olen servis ancak
    # biraz sonra "failed" gorunur — ilk okuma o paydan sonra olmali.
    sahte = SahteSistem()
    ss.calis(["yeniden", "ev"], sistem(sahte))
    assert sahte.simdi - SIMDI >= ss.ILK_BEKLEME_SN


def test_yonetici_ise_sudo_kullanilmaz_ve_sira_baslatma_sirasidir():
    sahte = SahteSistem(yonetici=True)
    assert ss.calis(["baslat"], sistem(sahte)) == 0
    assert sahte.yonetimler() == [
        ["systemctl", "start", "haaland-ev.service",
         "haaland-dinleyici.service"]]


def test_durdur_once_dinleyiciyi_durdurur():
    sahte = SahteSistem(yonetici=True)
    assert ss.calis(["durdur"], sistem(sahte)) == 0
    assert sahte.yonetimler() == [
        ["systemctl", "stop", "haaland-dinleyici.service",
         "haaland-ev.service"]]
    assert sahte.metin.count("durduruldu") == 2


def test_sudo_yoksa_ve_yonetici_degilse_komutu_soyler_calistirmaz():
    sahte = SahteSistem(sudo=False)
    assert ss.calis(["yeniden", "dinleyici"], sistem(sahte)) == 1
    assert sahte.yonetimler() == []
    assert "systemctl restart haaland-dinleyici.service" in sahte.metin
    assert "yonetici" in sahte.metin


def test_systemctl_hata_verirse_cikis_kodu_bir_ve_nedeni_yazilir():
    sahte = SahteSistem()
    sahte.yonetim_kodu = 4
    assert ss.calis(["baslat", "ev"], sistem(sahte)) == 1
    assert "basarisiz (cikis kodu 4)" in sahte.metin
    assert "Access denied" in sahte.metin


def test_baslat_komut_tamam_ama_servis_ayakta_degilse_sorun_sayar():
    sahte = SahteSistem({ss.birim_adi("ev"): show(
        ActiveState="failed", SubState="failed", Result="exit-code",
        ExecMainStatus="1", MainPID="0")})
    assert ss.calis(["baslat", "ev"], sistem(sahte)) == 1
    assert "Bir seyler eksik kaldi" in sahte.metin


def test_ayikla_systemd_yolunda_yok_sayilir_ve_soylenir():
    sahte = SahteSistem()
    ss.calis(["yeniden", "dinleyici", "--ayikla"], sistem(sahte))
    assert "--ayikla" in sahte.metin and "SES_AYIKLA=1" in sahte.metin
    assert sahte.yonetimler() == [
        ["sudo", "systemctl", "restart", "haaland-dinleyici.service"]]


# --- kayit / kullanim -------------------------------------------------------

def test_kayit_journalctl_ile_okur_ve_satir_sayisini_gecirir():
    sahte = SahteSistem()
    assert ss.calis(["kayit", "dinleyici", "-n", "80"], sistem(sahte)) == 0
    assert ["journalctl", "-u", "haaland-dinleyici.service", "-n", "80",
            "--no-pager", "-o", "short-iso"] in sahte.komutlar
    assert "dinliyorum" in sahte.metin
    assert "sudo" not in sahte.metin     # kayit okundu: ipucu yok


JOURNAL_YETKISIZ = (
    "Hint: You are currently not seeing messages from other users and the "
    "system.\n      Users in groups 'adm', 'systemd-journal' can see all "
    "messages.\n      Pass -q to turn off this notice.\n-- No entries --\n")


def test_kayit_yetkisiz_bos_donerse_sudo_ile_calistirmayi_soyler():
    """journalctl yetkisiz kullaniciya hata vermez: 0 koduyla
    '-- No entries --' der. Yonetici degilsek sudo ile tekrar denenmeli."""
    sahte = SahteSistem(yonetici=False)
    sahte.calistir = lambda argv: (sahte.komutlar.append(list(argv))
                                   or (0, JOURNAL_YETKISIZ))
    assert ss.calis(["kayit", "dinleyici"], sistem(sahte)) == 0
    assert ("    Kayit bos gorunuyor; bu kullanici servisin kaydini "
            "goremiyor olabilir. Sudo ile calistir: sudo ./haaland kayit "
            "dinleyici") in sahte.cikti
    # yonetici olarak bos kayit: yetki degil, servis bir sey yazmamis
    sahte = SahteSistem(yonetici=True)
    sahte.calistir = lambda argv: (0, "-- No entries --\n")
    ss.calis(["kayit", "dinleyici"], sistem(sahte))
    assert "Sudo ile calistir" not in sahte.metin


def test_bilinmeyen_komut_kullanimi_yazar_ve_hicbir_sey_calistirmaz():
    sahte = SahteSistem()
    assert ss.calis(["zipla"], sistem(sahte)) == 2
    assert sahte.komutlar == []
    assert "./haaland durum" in sahte.metin


def test_sistem_eksik_dikisi_kabul_etmez():
    with pytest.raises(TypeError):
        ss.Sistem(calistir=lambda argv: (0, ""))


# --- panel adresi: /etc/haaland/ortam'daki EV_PORT / EV_HOST ------------------

def test_durum_ortam_dosyasindaki_portu_kullanir():
    sahte = SahteSistem()
    sahte.ortam_metni = "# EV_PORT=8757\nEV_PORT=8791\n"
    sahte.dolu_portlar = {8791}
    ss.durum(sistem(sahte))
    assert "http://192.0.2.31:8791" in sahte.metin
    assert "8757" not in sahte.metin


def test_durum_ortam_dosyasi_okunamazsa_portun_yanlis_olabilecegini_soyler():
    """/etc/haaland/ortam kip 600 (yalniz root): yetkisiz `durum` EV_PORT'u
    goremez. 8757 cevap vermiyorsa nedenin bu olabilecegini soyler."""
    sahte = SahteSistem()
    sahte.ortam_metni = None
    sahte.dolu_portlar = set()
    ss.durum(sistem(sahte))
    assert "8757 numarali port henuz cevap vermiyor" in sahte.metin
    assert "sudo ./haaland durum" in sahte.metin


def test_durum_ortam_dosyasi_okunamasa_da_port_cevap_veriyorsa_not_yok():
    sahte = SahteSistem()
    sahte.ortam_metni = None
    ss.durum(sistem(sahte))
    assert "sudo ./haaland durum" not in sahte.metin
    assert "http://192.0.2.31:8757" in sahte.metin


def test_durum_yalniz_yerelde_dinleyen_sunucu_icin_ev_agi_adresi_vermez():
    sahte = SahteSistem()
    sahte.ortam_metni = "EV_HOST=127.0.0.1\n"
    ss.durum(sistem(sahte))
    assert "192.0.2.31" not in sahte.metin
    assert "EV_HOST=127.0.0.1" in sahte.metin


def test_ortamdan_ev_ayarlari_son_atamayi_okur():
    assert ss.ortamdan_ev_ayarlari("") == (servis.EV_PORT, "0.0.0.0")
    assert ss.ortamdan_ev_ayarlari(
        "EV_PORT=1\n# EV_PORT=2\nEV_PORT=8792\nEV_HOST=127.0.0.1\n") == (
        8792, "127.0.0.1")
    assert ss.ortamdan_ev_ayarlari("EV_PORT=bozuk\n") == (
        servis.EV_PORT, "0.0.0.0")


def test_baslatma_siniri_dolunca_sifirlama_komutunu_soyler():
    """StartLimitBurst: 5 dakikada 5'ten fazla baslatma birimi
    'start-limit-hit' ile durdurur; nasil sifirlanacagi yazilir."""
    sahte = SahteSistem(birimler={ss.birim_adi("ev"): show(
        ActiveState="failed", SubState="failed", Result="start-limit-hit",
        MainPID="0")})
    ss.durum(sistem(sahte))
    assert "sudo systemctl reset-failed haaland-ev.service" in sahte.metin


def test_ses_eklentisi_kurulu_degilse_belgeyi_de_gosterir():
    sahte = SahteSistem()
    del sahte.birimler[ss.birim_adi("dinleyici")]
    ss.durum(sistem(sahte))
    assert "skills/setting-up-voice" in sahte.metin
