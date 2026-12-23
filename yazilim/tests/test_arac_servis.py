"""Servis baslaticisi testleri.

Buradaki hicbir test gercek bir servisi baslatmaz, durdurmaz, ona sinyal
gondermez: surec listesi, baslatma, sinyal, saat, port ve durum klasoru
SahteDunya'dan gelir. Dosyanin sonundaki tek "gercek dikis" testi yalniz
kendi baslattigi uyuyan surece dokunur (bkz. oradaki koruma).
"""
import os
import shutil
import signal
import stat
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from arac import servis

# Bu sahte anahtar hicbir ciktida, kayitta, argv'de gorunmemeli.
GIZLI = "sk_test_COK_GIZLI_0123456789"

MAC_PYTHON = ("/Library/Frameworks/Python.framework/Versions/3.14/Resources/"
              "Python.app/Contents/MacOS/Python")


def surec(pid, komut, ad="Python", yas_sn=600):
    return servis.Surec(pid, yas_sn, ad, komut)


def mac_dinleyici(pid=14612):
    return surec(pid, MAC_PYTHON + " -m ses.dinleyici --kaynak ag --sohbet --ev")


def mac_ev(pid=12880):
    return surec(pid, MAC_PYTHON + " -m ev.sunucu")


class SahteSurec:
    """dunya.calistir'in dondurdugu tutamak (Popen yerine)."""

    def __init__(self, pid, sahte):
        self.pid = pid
        self._sahte = sahte

    def poll(self):
        return None if self.pid in self._sahte.tablo else 1


class SahteDunya:
    def __init__(self, tmp_path, surecler=()):
        self.tablo = {s.pid: s for s in surecler}
        self.cwdler = {}
        self.adresler = {}   # pid -> [(host, port)]; yoksa "bilinmiyor"
        self.sinyaller = []
        self.baslatilanlar = []   # (argv, dizin, ortam, kayit_yolu)
        self.simdi = 1800000000.0
        self.dolu_portlar = set()
        self.term_oldurur = True
        self.kill_oldurur = True
        self.hemen_olenler = set()  # bu servis adlari baslar baslamaz olur
        self.port_acmayanlar = set()
        self.cikti = []
        self.sonraki_pid = 5000
        self.liste_bozuk = False
        self.ev = tmp_path / "ev-dizini"
        self.ev.mkdir()
        self.kok = tmp_path / "durum"
        self.depo = tmp_path / "depo"
        (self.depo / "yazilim").mkdir(parents=True)
        (self.depo / "ev").mkdir()
        (self.depo / "ev" / "cihazlar.json").write_text("{}")   # sahte, bos
        self.cihaz_json = tmp_path / "cihaz.json"
        self.cihaz_json.write_text('{"adres": "192.0.2.7", "port": 6053}')
        self.ortam = {"HOME": str(self.ev), "PATH": "/usr/bin:/bin"}
        self.servisler = servis.varsayilan_servisler()

    # --- hazir durumlar ---
    def anahtari_yaz(self, satir='export ELEVENLABS_API_KEY="%s"' % GIZLI):
        (self.ev / ".zshrc").write_text("# ayarlar\n" + satir + "\n")

    def claude_girisi_yap(self):
        klasor = self.ev / ".config" / "anthropic" / "credentials"
        klasor.mkdir(parents=True)
        (klasor / "varsayilan.json").write_text("{}")

    def hazirla(self):
        self.anahtari_yaz()
        self.claude_girisi_yap()
        return self

    # --- dikisler ---
    def _listele(self):
        if self.liste_bozuk:
            raise servis.SurecListesiHatasi("ps yok")
        return list(self.tablo.values())

    def _sinyal(self, pid, sinyal):
        self.sinyaller.append((pid, sinyal))
        if pid not in self.tablo:
            raise ProcessLookupError(pid)
        if sinyal == signal.SIGTERM and self.term_oldurur:
            del self.tablo[pid]
        elif sinyal == signal.SIGKILL and self.kill_oldurur:
            del self.tablo[pid]

    def _calistir(self, argv, dizin, ortam, kayit_yolu):
        self.baslatilanlar.append((list(argv), dizin, dict(ortam), kayit_yolu))
        pid = self.sonraki_pid
        self.sonraki_pid += 1
        ad = self._servis_adi(argv)
        if ad in self.hemen_olenler:
            with open(kayit_yolu, "a") as f:
                f.write("Traceback (most recent call last):\n"
                        "OSError: [Errno 48] Address already in use\n")
            return SahteSurec(pid, self)
        self.tablo[pid] = surec(pid, " ".join(argv), yas_sn=0)
        port = {s.ad: s.port for s in self.servisler}.get(ad)
        if port and ad not in self.port_acmayanlar:
            self.dolu_portlar.add(port)
        return SahteSurec(pid, self)

    def _servis_adi(self, argv):
        metin = " ".join(argv)
        if "ev.sunucu" in metin:
            return "ev"
        if "ses.dinleyici" in metin:
            return "dinleyici"
        return None

    def _uyu(self, sn):
        self.simdi += sn

    def dunya(self):
        return servis.Dunya(
            listele=self._listele,
            cwd_bul=lambda pid: self.cwdler.get(pid),
            dinlenen_adresler=lambda pid: self.adresler.get(pid),
            sinyal=self._sinyal,
            calistir=self._calistir,
            saat=lambda: self.simdi,
            uyu=self._uyu,
            port_dolu=lambda port: port in self.dolu_portlar,
            port_sahibi=lambda port: None,
            lan_adresi=lambda: "192.0.2.50",
            kok=self.kok,
            ortam=self.ortam,
            ev_dizini=self.ev,
            depo=self.depo,
            python="/sahte/venv/bin/python",
            cihaz_json=self.cihaz_json,
            servisler=self.servisler,
            yaz=lambda *p: self.cikti.append(" ".join(str(x) for x in p)),
        )

    def kos(self, *argv):
        return servis.calis(list(argv), self.dunya())

    @property
    def metin(self):
        return "\n".join(self.cikti)

    def servis(self, ad):
        return next(s for s in self.servisler if s.ad == ad)

    def ornekler(self, ad):
        return servis.ornekleri_bul(self.dunya(), self.servis(ad))


@pytest.fixture
def sahte(tmp_path):
    return SahteDunya(tmp_path)


# --- dikis guvenligi -------------------------------------------------------

def test_dunya_eksik_dikisle_kurulamaz(sahte):
    """Unutulan dikis sessizce gercek os.kill'e dusmesin: TypeError."""
    with pytest.raises(TypeError):
        servis.Dunya(listele=lambda: [])


def test_cekirdek_fonksiyonlar_dunyasiz_cagrilamaz():
    with pytest.raises(TypeError):
        servis.calis(["durum"])


# --- taniyici (surec listesinde servis bulma) ------------------------------

def test_macos_komut_satiri_tanir(sahte):
    """pgrep'in kacirdigi bicim: buyuk P'li Python.app yolu."""
    sahte.tablo = {14612: mac_dinleyici(), 12880: mac_ev()}
    assert [o.pid for o in sahte.ornekler("dinleyici")] == [14612]
    assert [o.pid for o in sahte.ornekler("ev")] == [12880]


def test_yalniz_iki_servis_var(sahte):
    assert [s.ad for s in sahte.servisler] == ["ev", "dinleyici"]


@pytest.mark.parametrize("ad,komut", [
    ("python3", "/opt/haaland/app/yazilim/.venv/bin/python -m ses.dinleyici "
                "--kaynak ag --sohbet --ev"),
    ("python3.11", "python3 -u -m ses.dinleyici --sohbet"),
    ("Python", ".venv/bin/python -um ses.dinleyici"),
    ("PYTHON", "PYTHON -m SES.DINLEYICI --sohbet"),
    ("Python", "/Users/x/Ev Projesi/yazilim/.venv/bin/python -m ses.dinleyici"),
    ("python", "python -X dev -W ignore -m ses.dinleyici --ev"),
    ("python3.14t", "python3.14t -m ses.dinleyici --ev"),
])
def test_dinleyici_farkli_yorumlayici_yollariyla_tanir(sahte, ad, komut):
    sahte.tablo = {77: surec(77, komut, ad=ad)}
    assert [o.pid for o in sahte.ornekler("dinleyici")] == [77]


@pytest.mark.parametrize("ad,komut", [
    # kabuk sarmalayicisi: metinde gecer ama surec python degil
    ("zsh", "/bin/zsh -c cd yazilim; python -m ses.dinleyici --kaynak ag"),
    ("grep", "grep -f python -m ses.dinleyici"),
    ("tail", "tail -f /x/durum/dinleyici.log"),
    ("vim", "vim yazilim/ses/dinleyici.py"),
    # dinleyiciyi cocuk olarak baslatan sarmalayicilar: komut satirlari
    # ayni yapida, onlari yalniz surecin kendi adi (python degil) eler
    ("caffeinate", "caffeinate .venv/bin/python -m ses.dinleyici --sohbet"),
    ("sudo", "sudo /usr/bin/python3 -m ses.dinleyici"),
    ("bash", "bash calistir.sh /usr/bin/python -m ses.dinleyici"),
    # python ama baska is
    ("Python", "python -m pytest tests/test_ses_dinleyici.py"),
    ("Python", "python -m arac.servis durdur dinleyici"),
    ("Python", "python -m arac.servis kayit dinleyici"),
    ("Python", "python -m ses.dinleyici_eski"),
    ("Python", "python -c import ses.dinleyici -m ses.dinleyici"),
    ("Python", "python sarmal.py python -m ses.dinleyici"),
    ("Python", "python sarmal.py -- /usr/bin/python -m ses.dinleyici"),
    # olu (zombi) surec
    ("Python", "(Python)"),
    ("python3", "[python3] <defunct>"),
])
def test_dinleyici_olmayan_surecler_taninmaz(sahte, ad, komut):
    sahte.tablo = {77: surec(77, komut, ad=ad)}
    assert sahte.ornekler("dinleyici") == []


def test_ev_sunucusu_demo_paneliyle_karismaz(sahte):
    sahte.tablo = {1: surec(1, "python -m ev.panel_demo"),
                   2: surec(2, "python -m ev.sunucu")}
    assert [o.pid for o in sahte.ornekler("ev")] == [2]


# --- anahtar okuma ---------------------------------------------------------

@pytest.mark.parametrize("satir", [
    'export ELEVENLABS_API_KEY=%s' % GIZLI,
    'export ELEVENLABS_API_KEY="%s"' % GIZLI,
    "export ELEVENLABS_API_KEY='%s'" % GIZLI,
    '   export   ELEVENLABS_API_KEY="%s"   # ses anahtari' % GIZLI,
    'export ELEVENLABS_API_KEY=%s; export BASKA=1' % GIZLI,
])
def test_anahtar_zshrc_satirindan_okunur(sahte, satir):
    sahte.anahtari_yaz(satir)
    assert servis.anahtar_bul({}, sahte.ev) == GIZLI


def test_anahtar_son_satir_kazanir(sahte):
    (sahte.ev / ".zshrc").write_text(
        "export ELEVENLABS_API_KEY=eski\n"
        "#export ELEVENLABS_API_KEY=yorumda\n"
        "export ELEVENLABS_API_KEY=%s\n" % GIZLI)
    assert servis.anahtar_bul({}, sahte.ev) == GIZLI


def test_anahtar_ortamda_varsa_o_kullanilir(sahte):
    sahte.anahtari_yaz("export ELEVENLABS_API_KEY=dosyadaki")
    assert servis.anahtar_bul({"ELEVENLABS_API_KEY": GIZLI}, sahte.ev) == GIZLI


@pytest.mark.parametrize("icerik", [
    None, "", "export BASKA=1\n", "ELEVENLABS_API_KEY=atamasiz_export\n",
    "export ELEVENLABS_API_KEY=\n", "export ELEVENLABS_API_KEY=$BASKA\n",
    'export ELEVENLABS_API_KEY="kapanmayan\n',
])
def test_anahtar_yoksa_none(sahte, icerik):
    if icerik is not None:
        (sahte.ev / ".zshrc").write_text(icerik)
    assert servis.anahtar_bul({}, sahte.ev) is None


def test_anahtar_linuxta_bashrcden_de_okunur(sahte):
    (sahte.ev / ".bashrc").write_text("export ELEVENLABS_API_KEY=%s\n" % GIZLI)
    assert servis.anahtar_bul({}, sahte.ev) == GIZLI


# --- durum -----------------------------------------------------------------

def test_durum_hicbir_sey_calismiyorken(sahte):
    assert sahte.kos("durum") == 0
    assert sahte.metin.count("calismiyor") == 2
    assert "./haaland baslat" in sahte.metin


def test_durum_salt_okunur(sahte):
    """durum hicbir sey baslatmaz, sinyal gondermez, klasor acmaz."""
    sahte.tablo = {14612: mac_dinleyici()}
    sahte.kos("durum")
    assert sahte.sinyaller == [] and sahte.baslatilanlar == []
    assert not sahte.kok.exists()


def test_durum_elle_baslatilani_ve_panel_adresini_gosterir(sahte):
    sahte.tablo = {14612: mac_dinleyici(), 12880: mac_ev()}
    sahte.kos("durum")
    assert "14612" in sahte.metin and "12880" in sahte.metin
    assert "elle" in sahte.metin
    assert "http://192.0.2.50:8757" in sahte.metin
    assert sahte.metin.count("calismiyor") == 0


def test_durum_cift_kopyayi_yuksek_sesle_soyler(sahte):
    sahte.tablo = {1: mac_dinleyici(1), 2: mac_dinleyici(2)}
    sahte.kos("durum")
    assert "2 KOPYA" in sahte.metin
    assert "./haaland yeniden dinleyici" in sahte.metin


def test_durum_ayarlanmamis_ses_eklentisini_ariza_saymaz(sahte):
    """Yalniz ev sunucusu kurulumu: ses dugumu ayari (cihaz.json) yoksa
    dinleyici "calismiyor" (❌) degil, "kurulu degil" (istege bagli) gorunur;
    ev sunucusu her zamanki gibi."""
    sahte.cihaz_json.unlink()
    assert sahte.kos("durum") == 0
    satirlar = sahte.cikti
    dinleyici = [s for s in satirlar if "Dinleyici" in s]
    assert len(dinleyici) == 1
    assert "kurulu degil" in dinleyici[0] and "❌" not in dinleyici[0]
    assert "cihaz.json yok" in dinleyici[0]
    assert "yazilim/README.md" in dinleyici[0]
    assert "skills/setting-up-voice" in dinleyici[0]
    assert sahte.metin.count("calismiyor") == 1      # yalniz ev
    assert "./haaland baslat ev" in sahte.metin


def test_durum_calisan_dinleyiciyi_ayar_dosyasi_yoksa_da_gosterir(sahte):
    """Calisan kopya her seyden once gelir: dosya silinmis olsa da ✅."""
    sahte.cihaz_json.unlink()
    sahte.tablo = {14612: mac_dinleyici()}
    sahte.kos("durum")
    dinleyici = [s for s in sahte.cikti if "Dinleyici" in s]
    assert len(dinleyici) == 1 and "✅" in dinleyici[0]
    assert "kurulu degil" not in sahte.metin


def test_durum_ayar_dosyasi_depo_icindeyse_goreli_yazar(sahte):
    yol = sahte.depo / "yazilim" / "ses-dugumu" / "cihaz.json"
    sahte.cihaz_json = yol          # yok: ses-dugumu klasoru bile yok
    sahte.kos("durum")
    assert "yazilim/ses-dugumu/cihaz.json yok" in sahte.metin
    assert str(sahte.depo) not in sahte.metin.split("kurulu degil", 1)[1]


def test_sure_metni():
    assert servis.sure_metni(20) == "az once"
    assert servis.sure_metni(125) == "2 dakika once"
    assert servis.sure_metni(2 * 3600 + 13 * 60) == "2 saat 13 dakika once"
    assert servis.sure_metni(3 * 86400 + 5 * 3600 + 60) == "3 gun 5 saat once"


# --- baslat ----------------------------------------------------------------

def test_baslat_ikisini_de_baslatir(sahte):
    sahte.hazirla()
    assert sahte.kos("baslat") == 0
    assert len(sahte.baslatilanlar) == 2
    ev, dinleyici = sahte.baslatilanlar
    assert ev[0] == ["/sahte/venv/bin/python", "-m", "ev.sunucu"]
    assert ev[1] == str(sahte.depo)
    assert ev[2]["EV_HOST"] == "0.0.0.0" and ev[2]["EV_PORT"] == "8757"
    assert dinleyici[0] == ["/sahte/venv/bin/python", "-m", "ses.dinleyici",
                            "--kaynak", "ag", "--sohbet", "--ev"]
    assert dinleyici[1] == str(sahte.depo / "yazilim")
    ortam = dinleyici[2]
    assert (ortam["SES_STT"], ortam["SES_TTS"], ortam["EV_PORT"],
            ortam["SOHBET_ZAMANASIMI_SN"]) == ("bulut", "bulut", "8757", "90")
    # ozet: ikisi de calisiyor, panel adresi
    assert sahte.metin.count("calismiyor") == 0
    assert "http://192.0.2.50:8757" in sahte.metin
    # kendi baslattigini kendi taniyicisi da tanir (ikinci kopya korumasi)
    for ad in ("ev", "dinleyici"):
        assert len(sahte.ornekler(ad)) == 1 and sahte.ornekler(ad)[0].bizim


def test_baslat_pidfile_yazar_ve_klasor_baskasina_kapali(sahte):
    sahte.hazirla()
    sahte.kos("baslat")
    assert stat.S_IMODE(sahte.kok.stat().st_mode) == 0o700
    for ad in ("ev", "dinleyici"):
        pid_dosyasi = sahte.kok / (ad + ".pid")
        assert int(pid_dosyasi.read_text()) in sahte.tablo
        assert stat.S_IMODE(pid_dosyasi.stat().st_mode) == 0o600
        assert stat.S_IMODE((sahte.kok / (ad + ".log")).stat().st_mode) == 0o600


def test_baslat_elle_calisan_dinleyici_varken_ikincisini_baslatmaz(sahte):
    """Elle baslatilmis dinleyici (macOS bicimi) varken ikincisi
    baslatilmaz, PID soylenir."""
    sahte.hazirla()
    sahte.tablo = {14612: mac_dinleyici()}
    assert sahte.kos("baslat", "dinleyici") == 0
    assert sahte.baslatilanlar == []
    assert sahte.sinyaller == []
    assert "14612" in sahte.metin and "zaten calisiyor" in sahte.metin


def test_baslat_pidfile_ile_de_ikinci_kopyayi_engeller(sahte):
    sahte.hazirla()
    sahte.kos("baslat")
    ilk = len(sahte.baslatilanlar)
    assert sahte.kos("baslat") == 0
    assert len(sahte.baslatilanlar) == ilk
    assert sahte.metin.count("zaten calisiyor") == 2


def test_bayat_pidfile_baslatmayi_engellemez(sahte):
    """Pidfile'daki surec coktan olmus: dosya temizlenir, servis baslar."""
    sahte.hazirla()
    sahte.kok.mkdir(mode=0o700)
    (sahte.kok / "ev.pid").write_text("4242\n")
    assert sahte.kos("baslat", "ev") == 0
    assert len(sahte.baslatilanlar) == 1
    assert int((sahte.kok / "ev.pid").read_text()) == 5000


def test_pid_yeniden_kullanilmissa_dokunulmaz(sahte):
    """Pidfile'daki numara artik baska bir programa ait (pid yeniden
    kullanimi): o programa sinyal gitmez, servis 'calisiyor' sayilmaz."""
    sahte.hazirla()
    sahte.kok.mkdir(mode=0o700)
    (sahte.kok / "dinleyici.pid").write_text("4242\n")
    sahte.tablo = {4242: surec(4242, "/Applications/Safari.app/Safari",
                               ad="Safari")}
    assert sahte.ornekler("dinleyici") == []
    assert sahte.kos("durdur", "dinleyici") == 0
    assert sahte.sinyaller == []
    assert 4242 in sahte.tablo
    assert not (sahte.kok / "dinleyici.pid").exists()


def test_pid_yeniden_kullanilmis_python_bile_olsa_dokunulmaz(sahte):
    sahte.hazirla()
    sahte.kok.mkdir(mode=0o700)
    (sahte.kok / "dinleyici.pid").write_text("4242\n")
    sahte.tablo = {4242: surec(4242, "python -m http.server 9000")}
    assert sahte.kos("yeniden", "dinleyici") == 0
    assert sahte.sinyaller == []
    assert 4242 in sahte.tablo
    assert len(sahte.baslatilanlar) == 1


def test_baslat_surec_hemen_olurse_basarisiz_ve_kayit_gosterir(sahte):
    sahte.hazirla()
    sahte.hemen_olenler = {"ev"}
    assert sahte.kos("baslat") != 0
    assert "Address already in use" in sahte.metin
    assert "Ev sunucusu" in sahte.metin
    assert not (sahte.kok / "ev.pid").exists()
    # digerleri yine de baslar, ozet ev'i calismiyor gosterir
    assert len(sahte.baslatilanlar) == 2
    assert sahte.metin.count("calismiyor") == 1


def test_baslat_dinleyici_hemen_olurse_basarisiz(sahte):
    """dinleyici cihaz.json yokken kod 0 ile doner: cikis koduna degil
    'hala ayakta mi'ya bakilir."""
    sahte.hazirla()
    sahte.hemen_olenler = {"dinleyici"}
    assert sahte.kos("baslat", "dinleyici") != 0
    assert sahte.ornekler("dinleyici") == []


def test_baslat_port_baskasindaysa_baslatmaz(sahte):
    sahte.hazirla()
    sahte.dolu_portlar = {8757}
    assert sahte.kos("baslat", "ev") != 0
    assert sahte.baslatilanlar == []
    assert "8757" in sahte.metin and "baska bir program" in sahte.metin


def test_baslat_port_sahibini_soyler(sahte):
    sahte.hazirla()
    sahte.dolu_portlar = {8757}
    dunya = sahte.dunya()
    dunya.port_sahibi = lambda port: "PID 321 (Code Helper)"
    assert servis.calis(["baslat", "ev"], dunya) != 0
    assert "PID 321 (Code Helper)" in sahte.metin


def test_baslat_port_acilmazsa_uyarir_ama_olmus_saymaz(sahte):
    sahte.hazirla()
    sahte.port_acmayanlar = {"ev"}
    assert sahte.kos("baslat", "ev") == 0
    assert "henuz cevap vermiyor" in sahte.metin


def test_baslat_surec_listesi_okunamazsa_hicbir_sey_yapmaz(sahte):
    sahte.hazirla()
    sahte.liste_bozuk = True
    assert sahte.kos("baslat") != 0
    assert sahte.baslatilanlar == [] and sahte.sinyaller == []


def test_baslat_calistirilamazsa_duzgun_soyler(sahte):
    """Yorumlayici yok / izin yok: iz dokumu degil, tek satir."""
    sahte.hazirla()
    dunya = sahte.dunya()

    def calistir(argv, dizin, ortam, kayit_yolu):
        raise FileNotFoundError(2, "No such file or directory", argv[0])

    dunya.calistir = calistir
    assert servis.calis(["baslat", "ev"], dunya) == 1
    assert "baslatilamadi" in sahte.metin
    assert not (sahte.kok / "ev.pid").exists()


def test_durum_klasoru_yazilamazsa_duzgun_soyler(sahte, tmp_path):
    engel = tmp_path / "dosya"
    engel.write_text("")
    dunya = sahte.dunya()
    dunya.kok = engel / "altinda-klasor-olamaz"
    assert servis.calis(["baslat"], dunya) == 1
    assert sahte.baslatilanlar == []


# --- hazirlik kontrolleri --------------------------------------------------

def test_anahtar_yoksa_tek_cumleyle_soyler_ve_dinleyiciyi_baslatmaz(sahte):
    sahte.claude_girisi_yap()
    assert sahte.kos("baslat") != 0
    baslayanlar = [sahte._servis_adi(b[0]) for b in sahte.baslatilanlar]
    assert baslayanlar == ["ev"]
    satirlar = [s for s in sahte.cikti if "ELEVENLABS_API_KEY" in s]
    assert len(satirlar) == 1
    assert "anahtari bulunamadi" in satirlar[0]
    assert ".zshrc" in satirlar[0]


def test_claude_girisi_yoksa_dinleyici_baslamaz(sahte):
    sahte.anahtari_yaz()
    assert sahte.kos("baslat", "dinleyici") != 0
    assert sahte.baslatilanlar == []
    assert "ant auth login" in sahte.metin


def test_cihaz_ayari_yoksa_dinleyici_baslamaz(sahte):
    sahte.hazirla()
    sahte.cihaz_json.unlink()
    assert sahte.kos("baslat", "dinleyici") != 0
    assert sahte.baslatilanlar == []
    assert "cihaz.json" in sahte.metin


def test_cihaz_kaydi_yoksa_ev_sunucusu_baslamaz_ne_yapilacagini_soyler(sahte):
    """ev/cihazlar.json git'e girmez: onsuz sunucu bos evle acilirdi (yanlis
    kopyadan baslatildigini da gizlerdi)."""
    sahte.hazirla()
    (sahte.depo / "ev" / "cihazlar.json").unlink()
    assert sahte.kos("baslat", "ev") != 0
    assert sahte.baslatilanlar == []
    assert "ev/cihazlar.json" in sahte.metin
    assert "cihazlar.ornek.json" in sahte.metin
    assert "./haaland demo" in sahte.metin


def test_gizli_json_olmadan_ev_sunucusu_baslar(sahte):
    """Sifre isteyen cihazi olmayan ev de olur: gizli.json sart degil."""
    sahte.hazirla()
    assert not (sahte.depo / "ev" / "gizli.json").exists()
    assert sahte.kos("baslat", "ev") == 0
    assert [sahte._servis_adi(b[0]) for b in sahte.baslatilanlar] == ["ev"]


def test_demo_komutu_depo_kokunden_panel_demoyu_kosar(tmp_path):
    assert servis.demo_komutu(["durum"], tmp_path, "/py") is None
    assert servis.demo_komutu([], tmp_path, "/py") is None
    argv, dizin = servis.demo_komutu(["demo", "--salon", "ev/salon"],
                                     tmp_path, "/venv/bin/python")
    assert argv == ["/venv/bin/python", "-m", "ev.panel_demo",
                    "--salon", "ev/salon"]
    assert dizin == str(tmp_path)


def test_main_demoyu_systemd_ve_pidfile_yolundan_once_ele_alir(monkeypatch):
    from arac import servis_systemd
    cagri = []
    monkeypatch.setattr(servis.sys, "argv", ["servis", "demo"])
    monkeypatch.setattr(servis.sys, "platform", "linux")
    monkeypatch.setenv("HAALAND_SYSTEMD", "1")
    monkeypatch.setattr(servis_systemd, "main",
                        lambda argv=None: pytest.fail("systemd yoluna girildi"))
    monkeypatch.setattr(servis, "gercek_dunya",
                        lambda: pytest.fail("pidfile yoluna girildi"))
    monkeypatch.setattr(servis.os, "chdir", lambda d: cagri.append(("cd", d)))
    monkeypatch.setattr(servis.os, "execv",
                        lambda yol, argv: cagri.append(("exec", argv)))
    servis.main()
    depo = str(Path(servis.__file__).resolve().parent.parent.parent)
    assert cagri[0] == ("cd", depo)
    assert cagri[1][1][1:] == ["-m", "ev.panel_demo"]


def test_kullanim_demoyu_anlatir(sahte):
    assert sahte.kos("--help") == 0
    assert "./haaland demo" in sahte.metin


@pytest.mark.parametrize("eksik", ["anahtar", "cihaz", "claude"])
def test_yeniden_hazirlik_eksikse_calisan_dinleyiciye_dokunmaz(sahte, eksik):
    """Yenisi baslatilamayacaksa calisan kopya oldurulmez: kontrol sinyalden
    ONCE yapilir."""
    if eksik != "anahtar":
        sahte.anahtari_yaz()
    if eksik != "claude":
        sahte.claude_girisi_yap()
    if eksik == "cihaz":
        sahte.cihaz_json.unlink()
    sahte.tablo = {14612: mac_dinleyici()}
    assert sahte.kos("yeniden", "dinleyici") != 0
    assert sahte.sinyaller == []
    assert 14612 in sahte.tablo
    assert sahte.baslatilanlar == []
    assert "dokunulmadi" in sahte.metin


def test_yeniden_hepsi_bir_servis_hazir_degilse_yalniz_ona_dokunmaz(sahte):
    sahte.hazirla()
    (sahte.depo / "ev" / "cihazlar.json").unlink()
    sahte.tablo = {14612: mac_dinleyici(), 12880: mac_ev()}
    assert sahte.kos("yeniden") != 0
    assert 12880 in sahte.tablo                      # ev: dokunulmadi
    assert (12880, signal.SIGTERM) not in sahte.sinyaller
    assert sahte.sinyaller == [(14612, signal.SIGTERM)]
    baslayanlar = [sahte._servis_adi(b[0]) for b in sahte.baslatilanlar]
    assert baslayanlar == ["dinleyici"]


def test_baska_kopyadan_calisan_servis_soylenir(sahte):
    """Servis kodun baska bir kopyasindan (worktree) baslatilmissa `durum`
    ve `yeniden` hangi kopyanin calistigini soyler."""
    sahte.hazirla()
    sahte.tablo = {14612: mac_dinleyici()}
    sahte.cwdler = {14612: "/x/haaland-dal/yazilim"}
    sahte.kos("durum")
    assert "/x/haaland-dal/yazilim" in sahte.metin
    sahte.cikti.clear()
    assert sahte.kos("yeniden", "dinleyici") == 0
    assert "haaland-dal/yazilim" in sahte.metin
    assert str(sahte.depo / "yazilim") in sahte.metin


def test_baska_kopyadan_calisan_servis_bu_kopyada_calisiyor_sayilmaz(sahte):
    """Yalniz kodun baska bir kopyasindan calisan servis bu kopya icin ✅
    gorunmez: hangi klasorden calistigi ve buradan nasil baslatilacagi
    soylenir."""
    sahte.tablo = {14612: mac_dinleyici()}
    sahte.cwdler = {14612: "/x/haaland-dal/yazilim"}
    sahte.kos("durum")
    dinleyici = [s for s in sahte.cikti if "Dinleyici" in s]
    assert len(dinleyici) == 1
    assert "✅" not in dinleyici[0] and "calismiyor" not in dinleyici[0]
    assert "bu kopyadan degil" in dinleyici[0]
    assert "/x/haaland-dal/yazilim" in dinleyici[0]
    assert "./haaland yeniden dinleyici" in dinleyici[0]


def test_cift_kopyada_her_kopyanin_klasoru_soylenir(sahte):
    sahte.tablo = {12880: mac_ev(12880), 12881: mac_ev(12881)}
    sahte.cwdler = {12880: str(sahte.depo), 12881: "/x/baska-kopya"}
    sahte.kos("durum")
    assert "2 KOPYA" in sahte.metin
    assert "PID 12881: /x/baska-kopya" in sahte.metin
    assert "PID 12880: bu kopya" in sahte.metin


def test_panel_adresi_sunucunun_gercekten_dinledigi_porttan(sahte):
    """Elle EV_PORT=8791 ile baslatilmis sunucu: adres 8791'i gosterir."""
    sahte.tablo = {12880: mac_ev()}
    sahte.adresler = {12880: [("0.0.0.0", 8791)]}
    sahte.kos("durum")
    assert "http://192.0.2.50:8791" in sahte.metin
    assert "http://127.0.0.1:8791" in sahte.metin
    assert ":8757" not in sahte.metin


def test_yalniz_yerelde_dinleyen_sunucu_icin_ev_agi_adresi_verilmez(sahte):
    """`python -m ev.sunucu` varsayilani 127.0.0.1: evdeki telefon ulasamaz,
    o adres yanlis yere gondermesin."""
    sahte.tablo = {12880: mac_ev()}
    sahte.adresler = {12880: [("127.0.0.1", 8757)]}
    sahte.kos("durum")
    assert "192.0.2.50" not in sahte.metin
    assert "http://127.0.0.1:8757" in sahte.metin
    assert "yalniz 127.0.0.1" in sahte.metin and "EV_HOST" in sahte.metin


def test_dinlenen_adres_bilinmiyorsa_varsayilan_port(sahte):
    sahte.tablo = {12880: mac_ev()}
    sahte.adresler = {12880: []}
    sahte.kos("durum")
    assert "http://192.0.2.50:8757" in sahte.metin


def test_dinlenen_adresler_lsof_ciktisini_cozer():
    cikti = ("p12880\nf5\nn*:8757\nf6\nn127.0.0.1:8791\nf7\nn[::1]:8792\n"
             "f8\nn[::]:8793\n")
    assert servis.lsof_adresleri(cikti) == [
        ("0.0.0.0", 8757), ("127.0.0.1", 8791), ("::1", 8792), ("::", 8793)]
    assert servis.lsof_adresleri("") == []


def test_dinlenen_adresler_proc_net_tcp_satirlarini_cozer():
    tcp = ("  sl  local_address rem_address   st tx_queue rx_queue tr tm->when "
           "retrnsmt   uid  timeout inode\n"
           "   0: 00000000:223D 00000000:0000 0A 00000000:00000000 00:00000000 "
           "00000000  1000        0 4242 1 0000000000000000 100 0 0 10 0\n"
           "   1: 0100007F:2257 00000000:0000 0A 00000000:00000000 00:00000000 "
           "00000000  1000        0 4343 1 0000000000000000 100 0 0 10 0\n"
           "   2: 0100007F:2258 0100007F:9999 01 00000000:00000000 00:00000000 "
           "00000000  1000        0 4444 1 0000000000000000 100 0 0 10 0\n")
    assert servis.proc_tcp_adresleri(tcp, {"4242", "4343", "4444"}) == [
        ("0.0.0.0", 8765), ("127.0.0.1", 8791)]       # 4444 dinlemiyor
    assert servis.proc_tcp_adresleri(tcp, {"4343"}) == [("127.0.0.1", 8791)]
    tcp6 = ("  sl  local_address ...\n"
            "   0: 00000000000000000000000001000000:2259 "
            "00000000000000000000000000000000:0000 0A 00000000:00000000 "
            "00:00000000 00000000  1000        0 5151 1\n")
    assert servis.proc_tcp_adresleri(tcp6, {"5151"}) == [("::1", 8793)]


def test_ayni_kopyadan_calisan_servis_icin_not_yok(sahte):
    sahte.tablo = {14612: mac_dinleyici()}
    sahte.cwdler = {14612: str(sahte.depo / "yazilim")}
    sahte.kos("durum")
    assert "kopyasindan" not in sahte.metin


# --- anahtar hicbir yere sizmaz --------------------------------------------

def _tum_dosyalar(kok):
    return [p for p in kok.rglob("*") if p.is_file()]


@pytest.mark.parametrize("kaynak", ["zshrc", "ortam"])
def test_anahtar_yalniz_dinleyicinin_ortaminda(sahte, kaynak):
    sahte.claude_girisi_yap()
    if kaynak == "zshrc":
        sahte.anahtari_yaz()
    else:
        sahte.ortam["ELEVENLABS_API_KEY"] = GIZLI
    sahte.hemen_olenler = {"ev"}   # hata yolu da ayni testten gecsin
    sahte.kos("baslat")
    sahte.kos("durum")
    sahte.kos("kayit")
    sahte.kos("yeniden", "dinleyici")
    sahte.kos("durdur")
    assert len(sahte.baslatilanlar) == 3
    for argv, _dizin, ortam, _kayit in sahte.baslatilanlar:
        assert GIZLI not in " ".join(argv)
        if sahte._servis_adi(argv) == "dinleyici":
            assert ortam["ELEVENLABS_API_KEY"] == GIZLI
        else:
            assert "ELEVENLABS_API_KEY" not in ortam
            assert GIZLI not in ortam.values()
    assert GIZLI not in sahte.metin
    for dosya in _tum_dosyalar(sahte.kok):
        assert GIZLI not in dosya.read_text(errors="replace"), dosya


def test_kayit_gosterilirken_anahtar_maskelenir(sahte):
    """Bir servis anahtari yanlislikla kendi kaydina bassa bile ekrana
    cikmaz."""
    sahte.hazirla()
    sahte.kos("baslat", "dinleyici")
    with open(sahte.kok / "dinleyici.log", "a") as f:
        f.write("hata: anahtar=%s reddedildi\n" % GIZLI)
    sahte.cikti.clear()
    sahte.kos("kayit", "dinleyici")
    assert "reddedildi" in sahte.metin
    assert GIZLI not in sahte.metin


# --- ayiklama degiskenleri -------------------------------------------------

def test_ayiklama_degiskenleri_varsayilan_kapali(sahte):
    """Kabukta onceden kalmis olsa bile servise gecmez."""
    sahte.hazirla()
    sahte.ortam["SES_AYIKLA"] = "1"
    sahte.ortam["SES_AYIKLA_KAYIT"] = "/tmp/sesler"
    sahte.kos("baslat")
    for _argv, _dizin, ortam, _kayit in sahte.baslatilanlar:
        assert "SES_AYIKLA" not in ortam
        assert "SES_AYIKLA_KAYIT" not in ortam


def test_ayikla_bayragi_yalniz_ses_ayiklayi_acar(sahte):
    sahte.hazirla()
    sahte.ortam["SES_AYIKLA_KAYIT"] = "/tmp/sesler"
    sahte.kos("baslat", "--ayikla")
    for argv, _dizin, ortam, _kayit in sahte.baslatilanlar:
        assert "SES_AYIKLA_KAYIT" not in ortam
        if sahte._servis_adi(argv) == "dinleyici":
            assert ortam["SES_AYIKLA"] == "1"
        else:
            assert "SES_AYIKLA" not in ortam


# --- durdur ----------------------------------------------------------------

def test_durdur_term_gonderir_ve_gittigini_dogrular(sahte):
    sahte.hazirla()
    sahte.kos("baslat")
    assert sahte.kos("durdur") == 0
    assert [s for _, s in sahte.sinyaller] == [signal.SIGTERM] * 2
    # ters sirada: once dinleyici, en son ev
    assert [p for p, _ in sahte.sinyaller] == [5001, 5000]
    assert sahte.tablo == {}
    assert not list(sahte.kok.glob("*.pid"))


def test_durdur_elle_baslatilani_da_durdurur(sahte):
    sahte.tablo = {14612: mac_dinleyici()}
    assert sahte.kos("durdur", "dinleyici") == 0
    assert sahte.sinyaller == [(14612, signal.SIGTERM)]


def test_durdur_term_yetmezse_bekleyip_kill_gonderir(sahte):
    """Sinyal gitti ama surec kapanmadi: KILL'e gecilir."""
    sahte.tablo = {14612: mac_dinleyici()}
    sahte.term_oldurur = False
    baslangic = sahte.simdi
    assert sahte.kos("durdur", "dinleyici") == 0
    assert sahte.sinyaller == [(14612, signal.SIGTERM),
                               (14612, signal.SIGKILL)]
    assert sahte.simdi - baslangic >= servis.TERM_BEKLEME_SN
    assert sahte.tablo == {}
    assert "zorla" in sahte.metin


def test_durdur_kill_de_yetmezse_acikca_basarisiz(sahte):
    sahte.tablo = {14612: mac_dinleyici()}
    sahte.term_oldurur = sahte.kill_oldurur = False
    assert sahte.kos("durdur", "dinleyici") != 0
    assert "14612" in sahte.metin and "hala calisiyor" in sahte.metin


def test_durdur_cift_kopyanin_ikisini_de_durdurur(sahte):
    sahte.tablo = {1: mac_dinleyici(1), 2: mac_dinleyici(2)}
    assert sahte.kos("durdur", "dinleyici") == 0
    assert sorted(p for p, _ in sahte.sinyaller) == [1, 2]
    assert sahte.tablo == {}


def test_durdur_yalniz_servislere_dokunur(sahte):
    """Benzeyen ama servis olmayan hicbir surece sinyal gitmez."""
    masumlar = {
        10: surec(10, "/bin/zsh -c python -m ses.dinleyici", ad="zsh"),
        11: surec(11, "python -m pytest tests/"),
        12: surec(12, "python -m arac.servis durdur"),
        14: surec(14, "python /baska/proje/server.py"),
        16: surec(16, "python -m ev.panel_demo"),
    }
    sahte.tablo = dict(masumlar)
    sahte.tablo[20] = mac_ev(20)
    sahte.kos("durdur")
    assert sahte.sinyaller == [(20, signal.SIGTERM)]
    assert set(sahte.tablo) == set(masumlar)


def test_durdur_calismayan_servis_hata_degil(sahte):
    assert sahte.kos("durdur") == 0
    assert sahte.sinyaller == []


def test_durdur_kill_oncesi_pid_el_degistirdiyse_kill_gitmez(sahte):
    """TERM sonrasi surec oldu ve ayni PID baska programa verildi: KILL
    gonderilmez."""
    sahte.tablo = {14612: mac_dinleyici()}

    def sinyal(pid, s):
        sahte.sinyaller.append((pid, s))
        sahte.tablo[pid] = surec(pid, "/usr/bin/vim notlar.txt", ad="vim")

    dunya = sahte.dunya()
    dunya.sinyal = sinyal
    assert servis.calis(["durdur", "dinleyici"], dunya) == 0
    assert sahte.sinyaller == [(14612, signal.SIGTERM)]


# --- yeniden ---------------------------------------------------------------

def test_yeniden_once_durdurur_sonra_baslatir(sahte):
    sahte.hazirla()
    sahte.tablo = {14612: mac_dinleyici()}
    assert sahte.kos("yeniden", "dinleyici") == 0
    assert sahte.sinyaller == [(14612, signal.SIGTERM)]
    assert len(sahte.baslatilanlar) == 1
    assert [o.pid for o in sahte.ornekler("dinleyici")] == [5000]


def test_yeniden_eskisi_olmezse_yenisini_baslatmaz(sahte):
    """Asla cift kopya: eski dinleyici kapatilamadiysa yenisi baslamaz."""
    sahte.hazirla()
    sahte.tablo = {14612: mac_dinleyici()}
    sahte.term_oldurur = sahte.kill_oldurur = False
    assert sahte.kos("yeniden", "dinleyici") != 0
    assert sahte.baslatilanlar == []


def test_yeniden_hepsi(sahte):
    sahte.hazirla()
    sahte.tablo = {14612: mac_dinleyici(), 12880: mac_ev()}
    sahte.dolu_portlar = {8757}

    def sinyal(pid, s):
        ad = sahte._servis_adi([sahte.tablo[pid].komut])
        port = {"ev": 8757}.get(ad)
        sahte.dolu_portlar.discard(port)
        sahte._sinyal(pid, s)

    dunya = sahte.dunya()
    dunya.sinyal = sinyal
    assert servis.calis(["yeniden"], dunya) == 0
    assert len(sahte.baslatilanlar) == 2
    assert set(sahte.tablo) == {5000, 5001}


# --- kayit -----------------------------------------------------------------

def test_kayit_son_satirlari_gosterir(sahte):
    sahte.hazirla()
    sahte.kos("baslat", "ev")
    with open(sahte.kok / "ev.log", "a") as f:
        for i in range(100):
            f.write("satir %d\n" % i)
    sahte.cikti.clear()
    assert sahte.kos("kayit", "ev", "-n", "5") == 0
    assert "satir 99" in sahte.metin and "satir 95" in sahte.metin
    assert "satir 94" not in sahte.metin


def test_kayit_yoksa_duzgun_soyler(sahte):
    assert sahte.kos("kayit", "dinleyici") == 0
    assert "kayit yok" in sahte.metin


def test_kayit_buyuyunce_baslangicta_cevrilir(sahte):
    """Kayit sinirsiz buyumez: sinir asilmissa baslatirken .1'e tasinir,
    ondan eskisi silinir."""
    sahte.hazirla()
    sahte.kok.mkdir(mode=0o700)
    (sahte.kok / "ev.log").write_text("x" * (servis.KAYIT_SINIRI + 1))
    (sahte.kok / "ev.log.1").write_text("cok eski")
    sahte.kos("baslat", "ev")
    assert (sahte.kok / "ev.log.1").stat().st_size == servis.KAYIT_SINIRI + 1
    assert (sahte.kok / "ev.log").stat().st_size < 1000
    assert sorted(p.name for p in sahte.kok.glob("ev.log*")) == [
        "ev.log", "ev.log.1"]


# --- komut satiri ----------------------------------------------------------

@pytest.mark.parametrize("argv", [[], ["zipla"], ["baslat", "kedi"],
                                  ["kayit", "-n", "cok"], ["durum", "--bilinmez"]])
def test_yanlis_kullanim_yardim_basar(sahte, argv):
    assert sahte.kos(*argv) == 2
    assert "./haaland baslat" in sahte.metin
    assert sahte.baslatilanlar == [] and sahte.sinyaller == []


def test_yardim(sahte):
    assert sahte.kos("yardim") == 0
    for komut in ("baslat", "durdur", "durum", "yeniden", "kayit"):
        assert komut in sahte.metin


def test_ayni_anda_iki_komut_calismaz(sahte):
    """Iki `baslat` yarisirsa ikisi de 'calisan yok' gorup cift kopya
    baslatabilirdi; kilit bunu engeller."""
    sahte.hazirla()
    dunya = sahte.dunya()
    servis.dizin_hazirla(dunya.kok)
    with servis.kilit(dunya.kok):
        assert servis.calis(["baslat"], dunya) != 0
    assert sahte.baslatilanlar == []
    assert "baska bir haaland komutu" in sahte.metin


# --- durum klasoru ve yorumlayici secimi -----------------------------------

def test_durum_dizini_kullaniciya_ozel(tmp_path):
    ev = tmp_path / "ev"
    assert servis.durum_dizini({}, ev) == ev / ".local" / "state" / "haaland"
    assert (servis.durum_dizini({"XDG_STATE_HOME": str(tmp_path / "x")}, ev)
            == tmp_path / "x" / "haaland")
    assert (servis.durum_dizini({"HAALAND_DURUM_DIZINI": str(tmp_path / "y")},
                                ev) == tmp_path / "y")


def test_dizin_hazirla_izinleri_daraltir(tmp_path):
    kok = tmp_path / "durum"
    kok.mkdir(mode=0o755)
    servis.dizin_hazirla(kok)
    assert stat.S_IMODE(kok.stat().st_mode) == 0o700


def test_dizin_hazirla_sembolik_baglantiyi_reddeder(tmp_path):
    (tmp_path / "gercek").mkdir()
    (tmp_path / "durum").symlink_to(tmp_path / "gercek")
    with pytest.raises(servis.ServisHatasi):
        servis.dizin_hazirla(tmp_path / "durum")


def test_python_bul_yandaki_venv(tmp_path):
    depo = tmp_path / "depo"
    hedef = depo / "yazilim" / ".venv" / "bin"
    hedef.mkdir(parents=True)
    (hedef / "python").write_text("")
    assert servis.python_bul(depo, "/usr/bin/python3") == str(hedef / "python")


def test_python_bul_worktree_ana_kopyanin_venvini_bulur(tmp_path):
    """Worktree'de .venv olmaz; ana kopyadaki kullanilir."""
    ana = tmp_path / "ana"
    hedef = ana / "yazilim" / ".venv" / "bin"
    hedef.mkdir(parents=True)
    (hedef / "python").write_text("")
    git_dizini = ana / ".git" / "worktrees" / "dal"
    git_dizini.mkdir(parents=True)
    agac = tmp_path / "haaland-dal"            # git worktree add ../haaland-dal
    agac.mkdir(parents=True)
    (agac / ".git").write_text("gitdir: %s\n" % git_dizini)
    assert servis.python_bul(agac, "/usr/bin/python3") == str(hedef / "python")


def test_python_bul_venv_yoksa_calisan_yorumlayici(tmp_path):
    assert servis.python_bul(tmp_path, "/usr/bin/python3") == "/usr/bin/python3"


# --- gercek dikisler (yalniz kendi baslattigi uyuyan surece dokunur) -------

# Gercek `ps` ister (Debian'da procps; kur.sh kurar). Asgari kapsayicida yok.
ps_gerek = pytest.mark.skipif(shutil.which("ps") is None, reason="ps yok")

@ps_gerek
def test_gercek_listele_bu_test_surecini_gorur():
    """Salt okunur: `ps` ciktisini ayristirabiliyor muyuz?"""
    liste = servis.gercek_listele()
    ben = [s for s in liste if s.pid == os.getpid()]
    assert len(ben) == 1
    assert servis.PYTHON_ADI.match(os.path.basename(ben[0].ad))
    assert "pytest" in ben[0].komut or "py.test" in ben[0].komut
    assert ben[0].yas_sn >= 0


@ps_gerek
@pytest.mark.parametrize("term_dinler", [True, False])
def test_gercek_dikislerle_uctan_uca(tmp_path, term_dinler):
    """Gercek ps + gercek Popen + gercek sinyal, ama SAHTE bir servisle:
    benzersiz adli, yalniz uyuyan bir modul. Gercek servislerin imzasi bu
    tabloda yok; ustune sinyal dikisi yalniz bu testin baslattigi PID'lere
    izin verir — baska bir PID gelirse sinyal GONDERILMEZ, test kalir."""
    modul = "haaland_sahte_" + uuid.uuid4().hex
    kaynak = "import time\nprint('basladim', flush=True)\ntime.sleep(60)\n"
    if not term_dinler:
        kaynak = ("import signal\n"
                  "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n") + kaynak
    (tmp_path / (modul + ".py")).write_text(kaynak)
    sahte_servis = servis.Servis(
        ad="sahte", baslik="Sahte servis",
        tanir=servis.modul_tanir(modul),
        komut=lambda dunya, ayikla: [dunya.python, "-m", modul],
        dizin=lambda dunya: str(tmp_path),
        ortam={}, bekleme_sn=1.5)
    tutamaklar = []
    cikti = []

    def calistir(argv, dizin, ortam, kayit_yolu):
        assert argv[-1] == modul
        t = servis.gercek_calistir(argv, dizin, ortam, kayit_yolu)
        tutamaklar.append(t)
        return t

    def sinyal(pid, s):
        assert pid in [t.pid for t in tutamaklar], "yabanci PID: %r" % pid
        os.kill(pid, s)

    import time
    dunya = servis.Dunya(
        listele=servis.gercek_listele, cwd_bul=lambda pid: None,
        dinlenen_adresler=lambda pid: None, sinyal=sinyal,
        calistir=calistir, saat=time.time, uyu=time.sleep,
        port_dolu=lambda port: False, port_sahibi=lambda port: None,
        lan_adresi=lambda: None, kok=tmp_path / "durum",
        ortam={"PATH": os.environ.get("PATH", "")}, ev_dizini=tmp_path,
        depo=tmp_path, python=sys.executable,
        cihaz_json=tmp_path / "yok.json", servisler=(sahte_servis,),
        yaz=lambda *p: cikti.append(" ".join(str(x) for x in p)))
    dunya.term_bekleme_sn = 2.0
    try:
        assert servis.calis(["baslat"], dunya) == 0, cikti
        assert len(tutamaklar) == 1
        pid = tutamaklar[0].pid
        bulunan = servis.ornekleri_bul(dunya, sahte_servis)
        assert [(o.pid, o.bizim) for o in bulunan] == [(pid, True)]
        # terminalden kopuk: kendi oturumunun lideri
        assert os.getsid(pid) == pid
        kayit = tmp_path / "durum" / "sahte.log"
        assert "basladim" in kayit.read_text()
        assert stat.S_IMODE(kayit.stat().st_mode) == 0o600
        # ikinci baslat ikinci kopya acmaz
        assert servis.calis(["baslat"], dunya) == 0
        assert len(tutamaklar) == 1
        assert servis.calis(["durdur"], dunya) == 0, cikti
        assert servis.ornekleri_bul(dunya, sahte_servis) == []
        tutamaklar[0].wait(timeout=5)
        beklenen = signal.SIGTERM if term_dinler else signal.SIGKILL
        assert tutamaklar[0].returncode == -beklenen
    finally:
        for t in tutamaklar:
            if t.poll() is None:
                t.kill()
            t.wait(timeout=5)
