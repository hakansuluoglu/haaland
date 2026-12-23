"""ev/ag.py — hicbir test gercek aga cikmaz, gercek `arp` calistirmaz:
komsu tablosu hazir metinlerden cozulur, supurme/kapi yoklamasi sahtedir."""
import pytest

from ev import ag

# macOS `arp -an`: bastaki sifirlar atilir (7 -> "7", 0c -> "c").
ARP_MACOS = """\
? (192.168.1.1) at 4c:ed:fb:1:2:3 on en0 ifscope [ethernet]
? (192.168.1.7) at 00:00:5e:00:53:91 on en0 ifscope [ethernet]
? (192.168.1.9) at 0:0:5e:0:53:52 on en0 ifscope [ethernet]
? (192.168.1.44) at (incomplete) on en0 ifscope [ethernet]
? (192.168.1.50) at a4:83:e7:aa:bb:cc on en0 ifscope permanent [ethernet]
? (192.168.1.255) at ff:ff:ff:ff:ff:ff on en0 ifscope [ethernet]
? (224.0.0.251) at 1:0:5e:0:0:fb on en0 ifscope permanent [ethernet]
"""

ARP_LINUX = """\
? (192.168.1.7) at 00:00:5e:00:53:91 [ether] on wlan0
? (192.168.1.44) at <incomplete> on wlan0
"""

IP_NEIGH = """\
192.168.1.1 dev wlan0 lladdr 4c:ed:fb:01:02:03 REACHABLE
192.168.1.7 dev wlan0 lladdr 00:00:5e:00:53:91 STALE
192.168.1.9 dev wlan0 lladdr 00:00:5e:00:53:52 DELAY
192.168.1.44 dev wlan0  FAILED
192.168.1.45 dev wlan0 INCOMPLETE
192.168.1.46 dev wlan0 lladdr 00:11:22:33:44:55 FAILED
fe80::1 dev wlan0 lladdr 4c:ed:fb:01:02:03 router STALE
"""

PROC_ARP = """\
IP address       HW type     Flags       HW address            Mask     Device
192.168.1.7      0x1         0x2         00:00:5e:00:53:91     *        wlan0
192.168.1.44     0x1         0x0         00:00:00:00:00:00     *        wlan0
192.168.1.9      0x1         0x6         00:00:5e:00:53:52     *        wlan0
"""


# --- MAC ---

@pytest.mark.parametrize("yazim", [
    "00:00:5e:00:53:91", "00:00:5E:00:53:91", "00-00-5e-00-53-91",
    "00005e005391", "00005E005391", "0000.5e00.5391", " 00:00:5e:00:53:91 "])
def test_mac_sade_her_yazimi_ayni_sonuca_cevirir(yazim):
    assert ag.mac_sade(yazim) == "00005e005391"


def test_mac_sade_macos_sifirsiz_yazimi_tamamlar():
    assert ag.mac_sade("0:0:5e:0:53:52") == "00005e005352"
    assert ag.mac_sade("0:1e:c0:0:0:9") == "001ec0000009"


@pytest.mark.parametrize("deger", [
    None, 12, "", "DOLDUR", "(incomplete)", "<incomplete>", "00:00:5e:00:53",
    "00:00:5e:00:53:91:01", "00:00:5e:00:53:zz", "00005e00539", "1234:5678",
    "00:00:00:00:00:00", "ff:ff:ff:ff:ff:ff", "01:00:5e:00:00:fb"])
def test_mac_sade_mac_olmayani_reddeder(deger):
    assert ag.mac_sade(deger) is None


def test_mac_yaz_ve_kume():
    assert ag.mac_yaz("00005e005352") == "00:00:5e:00:53:52"
    assert ag.mac_kumesi("00:00:5E:00:53:91") == {"00005e005391"}
    assert ag.mac_kumesi(["00:00:5e:00:53:0b", "00:00:5e:00:53:e3", "bozuk"]) \
        == {"00005e00530b", "00005e0053e3"}
    assert ag.mac_kumesi(None) == set() and ag.mac_kumesi(5) == set()


# --- komsu tablosu ---

def test_arp_coz_macos():
    assert ag.arp_coz(ARP_MACOS) == {
        "192.168.1.1": "4cedfb010203",
        "192.168.1.7": "00005e005391",
        "192.168.1.9": "00005e005352",
        "192.168.1.50": "a483e7aabbcc"}


def test_arp_coz_linux_net_tools():
    assert ag.arp_coz(ARP_LINUX) == {"192.168.1.7": "00005e005391"}


def test_ip_neigh_coz_basarisizlari_ve_ipv6yi_atlar():
    assert ag.ip_neigh_coz(IP_NEIGH) == {
        "192.168.1.1": "4cedfb010203",
        "192.168.1.7": "00005e005391",
        "192.168.1.9": "00005e005352"}


def test_proc_arp_coz_tamamlanmamisi_atlar():
    assert ag.proc_arp_coz(PROC_ARP) == {
        "192.168.1.7": "00005e005391", "192.168.1.9": "00005e005352"}


def test_komsu_tablosu_macos_arp_calistirir():
    komutlar = []

    def calistir(komut):
        komutlar.append(komut)
        return ARP_MACOS

    tablo = ag.komsu_tablosu(calistir=calistir, platform="darwin")
    assert komutlar == [["arp", "-an"]]
    assert tablo["192.168.1.9"] == "00005e005352"


def test_komsu_tablosu_linux_once_ip_neigh():
    komutlar = []

    def calistir(komut):
        komutlar.append(komut[0])
        return IP_NEIGH

    tablo = ag.komsu_tablosu(calistir=calistir, platform="linux")
    assert komutlar == ["ip"]
    assert "192.168.1.44" not in tablo and len(tablo) == 3


def test_komsu_tablosu_linux_ip_yoksa_proc_dosyasi():
    tablo = ag.komsu_tablosu(calistir=lambda komut: None, platform="linux",
                             proc_oku=lambda: PROC_ARP)
    assert set(tablo) == {"192.168.1.7", "192.168.1.9"}


def test_komsu_tablosu_linux_ikisi_de_yoksa_arp():
    def proc_yok():
        raise FileNotFoundError("/proc/net/arp")

    komutlar = []

    def calistir(komut):
        komutlar.append(komut[0])
        return ARP_LINUX if komut[0] == "arp" else None

    tablo = ag.komsu_tablosu(calistir=calistir, platform="linux",
                             proc_oku=proc_yok)
    assert komutlar == ["ip", "arp"]
    assert tablo == {"192.168.1.7": "00005e005391"}


def test_komsu_tablosu_komut_yoksa_bos():
    assert ag.komsu_tablosu(calistir=lambda komut: None,
                            platform="darwin") == {}


def test_calistir_olmayan_komutta_none(monkeypatch):
    monkeypatch.setattr(ag, "_komut_yolu", lambda ad: None)
    assert ag._calistir(["arp", "-an"]) is None


def test_calistir_kabuksuz_ve_zaman_asimli(monkeypatch):
    gorulen = {}

    class Sonuc:
        returncode = 0
        stdout = "cikti"

    def sahte_run(komut, **secenekler):
        gorulen["komut"], gorulen["secenekler"] = komut, secenekler
        return Sonuc()

    monkeypatch.setattr(ag, "_komut_yolu", lambda ad: "/usr/sbin/" + ad)
    monkeypatch.setattr(ag.subprocess, "run", sahte_run)
    assert ag._calistir(["arp", "-an"]) == "cikti"
    assert gorulen["komut"] == ["/usr/sbin/arp", "-an"]   # liste: kabuk yok
    assert gorulen["secenekler"]["timeout"] == ag.KOMUT_ZAMANASIMI_SN
    assert "shell" not in gorulen["secenekler"]


def test_calistir_hata_kodunda_none(monkeypatch):
    class Sonuc:
        returncode = 1
        stdout = "yarim"

    monkeypatch.setattr(ag, "_komut_yolu", lambda ad: "/usr/sbin/" + ad)
    monkeypatch.setattr(ag.subprocess, "run", lambda *a, **k: Sonuc())
    assert ag._calistir(["arp", "-an"]) is None


def test_komut_yolu_dar_pathte_sistem_dizinlerine_bakar(monkeypatch):
    monkeypatch.setattr(ag.shutil, "which", lambda ad: None)
    monkeypatch.setattr(ag.os, "access",
                        lambda yol, kip: yol == "/usr/sbin/arp")
    assert ag._komut_yolu("arp") == "/usr/sbin/arp"
    assert ag._komut_yolu("yok") is None


# --- adres ---

def test_ipv4_mu():
    assert ag.ipv4_mu("192.168.1.7")
    for deger in (None, "", "DOLDUR", "haaland.local", "::1", "1.2.3", 7):
        assert not ag.ipv4_mu(deger)


def test_ag_adresleri_kendini_saymaz():
    adresler = ag.ag_adresleri("192.168.1.50")
    assert len(adresler) == 253
    assert adresler[0] == "192.168.1.1" and adresler[-1] == "192.168.1.254"
    assert "192.168.1.50" not in adresler


# --- supurme ---

def test_supur_her_adrese_bir_datagram_kendine_degil():
    giden, uykular, kapandi = [], [], []

    def gonder_ac():
        return giden.append, lambda: kapandi.append(True)

    adet = ag.supur("192.168.1.50", gonder_ac=gonder_ac, uyu=uykular.append)
    assert adet == 253 and len(giden) == 253 and len(set(giden)) == 253
    assert "192.168.1.50" not in giden
    assert all(a.startswith("192.168.1.") for a in giden)   # /24 disina yok
    assert kapandi == [True]
    # nazik: her datagramdan sonra bekleme + sonda yanit beklemesi
    assert uykular.count(ag.SUPURME_ARALIK_SN) == 253
    assert uykular[-1] == ag.SUPURME_BEKLEME_SN


def test_supur_gonderilemeyen_adresi_atlar():
    giden = []

    def gonder(adres):
        if adres.endswith(".7"):
            raise OSError(64, "Host is down")
        giden.append(adres)

    ag.supur("192.168.1.50", gonder_ac=lambda: (gonder, lambda: None),
             uyu=lambda sn: None)
    assert len(giden) == 252


# --- Ag ---

def _ag(tablo=None, benim="192.168.1.50", **secenekler):
    nesne = ag.Ag(benim_bul=lambda: benim, tablo_oku=lambda: tablo or {},
                  **secenekler)
    nesne.yenile()
    return nesne


def test_ag_icinde_yalniz_kendi_24u():
    a = _ag()
    assert a.icinde("192.168.1.7")
    for adres in ("192.168.1.50",    # kendisi
                  "192.168.1.0", "192.168.1.255", "192.168.2.7", "10.0.0.7",
                  "8.8.8.8", "DOLDUR", None, "haaland.local"):
        assert not a.icinde(adres)


def test_ag_baglanti_yoksa_hicbir_adres_icinde_degil():
    a = _ag(benim=None)
    assert a.benim is None
    assert not a.icinde("192.168.1.7")
    assert a.supur(zorla=True) is False
    assert a.kapisi_aciklar(8888) == []


def test_ag_tablo_24_disini_ve_kendini_suzer():
    a = _ag({"192.168.1.7": "00005e005391", "192.168.1.50": "a483e7aabbcc",
             "10.0.0.9": "00005e005352"})
    assert a.tablo() == {"192.168.1.7": "00005e005391"}
    assert a.mac_bul("192.168.1.7") == "00005e005391"
    assert a.mac_bul("192.168.1.8") is None
    assert a.canli() == ["192.168.1.7"]


def test_ag_adresler_mac_ile_bulur_sirali():
    a = _ag({"192.168.1.100": "00005e00530b", "192.168.1.9": "00005e0053e3",
             "192.168.1.7": "00005e005391"})
    assert a.adresler({"00005e00530b", "00005e0053e3"}) == [
        "192.168.1.9", "192.168.1.100"]
    assert a.adresler(set()) == [] and a.adresler(None) == []


def test_ag_tablo_okunamazsa_bos():
    def patla():
        raise RuntimeError("arp bozuk")

    a = ag.Ag(benim_bul=lambda: "192.168.1.50", tablo_oku=patla)
    a.yenile()
    assert a.tablo() == {} and a.mac_bul("192.168.1.7") is None


def test_ag_supurme_arka_planda_seyrek_elle_daha_sik():
    simdi = [1000.0]
    supurulen = []
    a = _ag(supurucu=supurulen.append, saat=lambda: simdi[0])
    assert a.supur() is True
    simdi[0] += 60
    assert a.supur() is False                 # arka planda 10 dakikada bir
    assert a.supur(zorla=True) is True        # dugmeye basildi
    simdi[0] += 5
    assert a.supur(zorla=True) is False       # art arda basma
    simdi[0] += ag.SUPURME_ARASI_SN
    assert a.supur() is True
    assert supurulen == ["192.168.1.50"] * 3


def test_ag_kapi_acik_24_disina_bakmaz():
    denenen = []

    def dene(adres, kapi):
        denenen.append((adres, kapi))
        return True

    a = _ag(kapi_dene=dene)
    assert a.kapi_acik("192.168.1.7", 8888) is True
    assert a.kapi_acik("10.0.0.7", 8888) is False
    assert denenen == [("192.168.1.7", 8888)]


def test_ag_kapisi_aciklar_verilen_adresleri_yoklar():
    denenen = []

    def dene(adres, kapi):
        denenen.append(adres)
        return adres in ("192.168.1.6", "192.168.1.30")

    a = _ag(kapi_dene=dene)
    acik = a.kapisi_aciklar(8888, ["192.168.1.30", "192.168.1.6",
                                   "192.168.1.9", "10.0.0.1", "192.168.1.50"])
    assert acik == ["192.168.1.6", "192.168.1.30"]
    assert sorted(denenen) == ["192.168.1.30", "192.168.1.6", "192.168.1.9"]


def test_ag_kapisi_aciklar_adres_verilmezse_tum_24():
    denenen = []
    a = _ag(kapi_dene=lambda adres, kapi: denenen.append(adres))
    assert a.kapisi_aciklar(8888) == []
    assert len(denenen) == 253 and "192.168.1.50" not in denenen


# --- varsayilan ag gecidi (hazir ciktilardan; gercek `route` calismaz) ---

ROUTE_MACOS = """\
   route to: default
destination: default
       mask: default
    gateway: 192.168.1.1
  interface: en0
      flags: <UP,GATEWAY,DONE,STATIC,PRCLONING,GLOBAL>
 recvpipe  sendpipe  ssthresh  rtt,msec    rttvar  hopcount      mtu     expire
       0         0         0         0         0         0      1500         0
"""

# Tum trafigi tasiyan VPN: varsayilan yol bir tunel arayuzu, gecit IPv4 degil.
ROUTE_MACOS_TUNEL = """\
   route to: default
destination: default
       mask: default
    gateway: link#22
  interface: utun4
      flags: <UP,DONE,CLONING,STATIC,GLOBAL>
"""

ROUTE_MACOS_GECITSIZ = """\
   route to: default
destination: default
       mask: default
  interface: utun4
      flags: <UP,DONE,CLONING,STATIC,GLOBAL>
"""

PROC_ROUTE = """\
Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT
wlan0\t00000000\t0101A8C0\t0003\t0\t0\t600\t00000000\t0\t0\t0
wlan0\t0001A8C0\t00000000\t0001\t0\t0\t600\t00FFFFFF\t0\t0\t0
"""


def test_route_get_coz_macos():
    assert ag.route_get_coz(ROUTE_MACOS) == "192.168.1.1"
    assert ag.route_get_coz(ROUTE_MACOS_TUNEL) is None      # VPN tuneli
    assert ag.route_get_coz(ROUTE_MACOS_GECITSIZ) is None
    assert ag.route_get_coz("") is None
    assert ag.route_get_coz("route: writing to routing socket: not in table"
                            ) is None


@pytest.mark.parametrize("cikti, beklenen", [
    ("default via 192.168.1.1 dev wlan0 proto dhcp src 192.168.1.51 "
     "metric 600\n", "192.168.1.1"),
    # kablo + Wi-Fi ayni modeme: tek gecit sayilir
    ("default via 192.168.1.1 dev eth0 proto dhcp metric 100\n"
     "default via 192.168.1.1 dev wlan0 proto dhcp metric 600\n",
     "192.168.1.1"),
    # iki FARKLI gecit: hangisi ev? belirsiz
    ("default via 192.168.1.1 dev eth0 metric 100\n"
     "default via 10.0.0.1 dev wlan0 metric 600\n", None),
    # tunel (gecitsiz varsayilan yol) varsa belirsiz
    ("default dev tun0 scope link\n", None),
    ("default dev tun0 scope link\n"
     "default via 192.168.1.1 dev wlan0 metric 600\n", None),
    ("default via fe80::1 dev wlan0\n", None),
    ("", None),
    ("192.168.1.0/24 dev wlan0 proto kernel scope link\n", None),
])
def test_ip_route_coz_linux(cikti, beklenen):
    assert ag.ip_route_coz(cikti) == beklenen


def test_proc_route_coz_linux():
    assert ag.proc_route_coz(PROC_ROUTE) == "192.168.1.1"
    baslik = PROC_ROUTE.splitlines()[0] + "\n"
    # gecit bayragi olmayan varsayilan yol (tunel): belirsiz
    assert ag.proc_route_coz(
        baslik + "tun0\t00000000\t00000000\t0001\t0\t0\t0\t00000000\t0\t0\t0\n"
    ) is None
    # kapali yol (RTF_UP yok) sayilmaz
    assert ag.proc_route_coz(
        baslik + "wlan0\t00000000\t0101A8C0\t0002\t0\t0\t0\t00000000\t0\t0\t0\n"
    ) is None
    assert ag.proc_route_coz(baslik) is None
    assert ag.proc_route_coz("") is None
    assert ag.proc_route_coz(baslik + "bozuk satir\n") is None


def test_varsayilan_gecit_macos_route_komutunu_kullanir():
    komutlar = []

    def calistir(komut):
        komutlar.append(komut)
        return ROUTE_MACOS

    assert ag.varsayilan_gecit(calistir=calistir,
                               platform="darwin") == "192.168.1.1"
    assert komutlar == [["route", "-n", "get", "default"]]
    assert ag.varsayilan_gecit(calistir=lambda komut: None,
                               platform="darwin") is None


def test_varsayilan_gecit_linux_ip_yoksa_proc():
    komutlar = []

    def ip_var(komut):
        komutlar.append(komut)
        return "default via 192.168.1.1 dev wlan0\n"

    assert ag.varsayilan_gecit(calistir=ip_var,
                               platform="linux") == "192.168.1.1"
    assert komutlar == [["ip", "-4", "route", "show", "default"]]
    assert ag.varsayilan_gecit(calistir=lambda komut: None, platform="linux",
                               proc_oku=lambda: PROC_ROUTE) == "192.168.1.1"

    def proc_yok():
        raise OSError("yok")

    assert ag.varsayilan_gecit(calistir=lambda komut: None, platform="linux",
                               proc_oku=proc_yok) is None


def test_durt_tek_adrese_tek_datagram():
    giden, uykular, kapandi = [], [], []
    ag.durt("192.168.1.1",
            gonder_ac=lambda: (giden.append, lambda: kapandi.append(1)),
            uyu=uykular.append)
    assert giden == ["192.168.1.1"] and kapandi == [1]
    assert uykular == [ag.DURTME_BEKLEME_SN]


def test_ag_gecit_yalniz_kendi_24unde():
    assert _ag(gecit_bul=lambda: "192.168.1.1").gecit() == "192.168.1.1"
    assert _ag(gecit_bul=lambda: "10.8.0.1").gecit() is None      # VPN
    assert _ag(gecit_bul=lambda: None).gecit() is None
    assert _ag(gecit_bul=lambda: "192.168.1.50").gecit() is None  # kendimiz
    assert _ag(benim=None, gecit_bul=lambda: "192.168.1.1").gecit() is None

    def patla():
        raise RuntimeError("route patladi")

    assert _ag(gecit_bul=patla).gecit() is None


def test_ag_ham_mac_izne_bakmaz_ama_24_disina_cikmaz():
    tablo = {"192.168.1.1": "aabbccddee01", "10.0.0.1": "aabbccddee02"}
    a = _ag(tablo)
    a.izin = ag.IZIN_YOK
    assert a.ham_mac("192.168.1.1") == "aabbccddee01"
    assert a.ham_mac("10.0.0.1") is None
    assert a.ham_mac("192.168.1.99") is None
    assert a.mac_bul("192.168.1.1") is None       # olagan yol kapali


def test_ag_durt_seyrek_ve_yalniz_kendi_aginda():
    simdi, giden = [100.0], []
    a = _ag(durtucu=giden.append, saat=lambda: simdi[0])
    assert a.durt("10.0.0.1") is False
    assert a.durt("192.168.1.1") is True
    assert a.durt("192.168.1.1") is False           # hemen ardindan: yok
    simdi[0] += ag.DURTME_ARASI_SN
    assert a.durt("192.168.1.1") is True
    assert giden == ["192.168.1.1", "192.168.1.1"]


# --- izin: ev agi dogrulanmadikca aga cikilmaz (en altta denetim) ---

def test_izin_varsayilan_tam():
    assert ag.Ag(benim_bul=lambda: None, tablo_oku=dict).izin == ag.IZIN_TAM


def test_izin_yokken_hicbir_sey_aga_cikmaz():
    supurmeler, denenen = [], []
    a = _ag({"192.168.1.7": "00005e005391"},
            supurucu=supurmeler.append,
            kapi_dene=lambda adres, kapi: denenen.append(adres) or True)
    a.izin = ag.IZIN_YOK
    assert a.icinde("192.168.1.7") is False
    assert a.kapi_acik("192.168.1.7", 8888) is False
    assert a.supur() is False and a.supur(zorla=True) is False
    assert a.kapisi_aciklar(8888) == []
    assert a.kapisi_aciklar(8888, ["192.168.1.7"]) == []
    assert a.tablo() == {} and a.canli() == []
    assert a.adresler({"00005e005391"}) == []
    assert supurmeler == [] and denenen == []


def test_izin_yoklamada_tek_adres_olur_supurme_ve_tarama_olmaz():
    supurmeler, denenen = [], []
    a = _ag({"192.168.1.7": "00005e005391"},
            supurucu=supurmeler.append,
            kapi_dene=lambda adres, kapi: denenen.append(adres) or True)
    a.izin = ag.IZIN_YOKLAMA
    assert a.icinde("192.168.1.7") is True
    assert a.kapi_acik("192.168.1.7", 8888) is True
    assert a.mac_bul("192.168.1.7") == "00005e005391"
    assert a.supur(zorla=True) is False
    assert a.kapisi_aciklar(8888) == []
    assert supurmeler == [] and denenen == ["192.168.1.7"]


@pytest.mark.parametrize("cihaz, beklenen", [
    ({"adres": "192.168.1.7"}, True),
    ({"adres": "lamba.local"}, True),          # IPv4 olmasa da yerel
    ({"adres": "192.168.1.7:8080"}, True),
    ({"adres": ""}, False), ({"adres": None}, False),
    ({"surucu": "smartthings"}, False),        # bulut: adresi yok
    ({}, False), (None, False)])
def test_yerel_cihaz(cihaz, beklenen):
    assert ag.yerel_cihaz(cihaz) is beklenen


def test_ham_gecit_ve_komsu_mac_24e_bakmaz_yalniz_okur():
    """Genis agda (otel /16) ag gecidi baska bir /24'te: gecit() onu vermez
    (ogrenilmez, durtulmez) ama ham_gecit() / komsu_mac() okur."""
    durtulen = []
    a = ag.Ag(benim_bul=lambda: "10.20.37.5",
              tablo_oku=lambda: {"10.20.0.1": "001122334455"},
              gecit_bul=lambda: "10.20.0.1", durtucu=durtulen.append,
              supurucu=lambda b: None, kapi_dene=lambda a_, k: False)
    a.yenile()
    assert a.gecit() is None and a.ham_mac("10.20.0.1") is None
    assert a.ham_gecit() == "10.20.0.1"
    assert a.komsu_mac("10.20.0.1") == "001122334455"
    assert a.komsu_mac("10.20.0.2") is None
    assert a.durt("10.20.0.1") is False and durtulen == []
    a.izin = ag.IZIN_YOK                       # izne de bagli degil
    assert a.komsu_mac("10.20.0.1") == "001122334455"


@pytest.mark.parametrize("bulunan", [None, "fe80::1", "link#17", "",
                                     "10.20.37.5"])
def test_ham_gecit_ipv4_degilse_ya_da_kendimizse_none(bulunan):
    a = ag.Ag(benim_bul=lambda: "10.20.37.5", tablo_oku=dict,
              gecit_bul=lambda: bulunan, durtucu=lambda adres: None,
              supurucu=lambda b: None, kapi_dene=lambda a_, k: False)
    a.yenile()
    assert a.ham_gecit() is None


def test_ham_gecit_ve_komsu_mac_okuma_patlarsa_none():
    def patla():
        raise OSError("x")

    a = ag.Ag(benim_bul=lambda: "10.20.37.5", tablo_oku=patla,
              gecit_bul=patla, durtucu=lambda adres: None,
              supurucu=lambda b: None, kapi_dene=lambda a_, k: False)
    a.yenile()
    assert a.ham_gecit() is None and a.komsu_mac("10.20.0.1") is None
