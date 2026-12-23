# shellcheck shell=bash
# kurulum/ betiklerinin ortak ayarlari ve yardimcilari.
# Dogrudan calistirilmaz; kur.sh / guncelle.sh / kaldir.sh / anahtar-gir.sh /
# arac.sh bunu `.` ile okur. bash ister.
#
# Yollar birim dosyalarinda (haaland-*.service) SABIT yazilidir; burada
# degistirirsen oralari da degistir (yazilim/tests/test_kurulum.py ikisinin
# tutarliligini denetler).
#
# Nerede ne durur:
#   /opt/haaland/app      kod + sanal ortam (yazilim/.venv) + KULLANICI VERISI
#                         (ev/cihazlar.json, ev/gizli.json ...; asagida VERI).
#                         Kod ev/ klasorundeki verinin yanina yazar (gecici
#                         dosya + yer degistirme), o yuzden veri orada yasar;
#                         kod esitlemesi ona DOKUNMAZ.
#   /opt/haaland/python   uv'nin indirdigi Python (sistem Python'una dokunulmaz)
#   /opt/haaland/bin/uv   sabit surumlu uv
#   /etc/haaland/ortam    servislerin ortam degiskenleri + API anahtarlari
#                         (sahip root, kip 600)
#   /var/lib/haaland      servis kullanicisinin evi ve durum klasoru
#                         (zamanlayici, kayitlar, klima sertifikasi
#                         .config/ev/), ve her guncellemeden onceki veri
#                         yedekleri: yedek/<tarih>/

# Asagidaki ayarlari bu dosyayi okuyan betikler kullanir.
# shellcheck disable=SC2034
KULLANICI=haaland
KOK=/opt/haaland
DEPO="$KOK/app"
DURUM_DIZINI=/var/lib/haaland
YEDEK_DIZINI="$DURUM_DIZINI/yedek"
YEDEK_SAYISI=5              # en yeni bu kadar yedek tutulur
ORTAM_DIZINI=/etc/haaland
ORTAM_DOSYASI="$ORTAM_DIZINI/ortam"
BIRIM_DIZINI=/etc/systemd/system
UV="$KOK/bin/uv"
UV_SURUMU=0.12.1            # bagimlilik dosyalarini cozen surum
PYTHON_SURUMU=3.14          # testlerin kostugu surum; en az 3.13 (requirements.txt)
PYTHON_DIZINI="$KOK/python" # uv'nin indirdigi yorumlayici (/home disinda: ProtectHome)
VENV="$DEPO/yazilim/.venv"
EV_BIRIMI=haaland-ev.service
SES_BIRIMI=haaland-dinleyici.service
BIRIMLER="haaland-ev.service haaland-dinleyici.service"
EV_PORT=8757
KONUS_PORT=8759             # dinleyicinin telefon ucu, YALNIZ 127.0.0.1 (ses/telefon.py)
MUZIK_PORT=8758             # dinleyicinin muzik kumandasi, YALNIZ 127.0.0.1 (ses/muzik_modu.py)

# Kullanicinin VERISI (depo kokune gore, kabuk kalibi). Kod esitlenirken
# bunlara dokunulmaz: kaynaktan kopyalanmaz, kurulu kopyada silinmez. Kurulu
# kopyada YOKSA kaynaktaki (kurulumu calistirdigin kopyadaki) bir kez
# yerlestirilir. Her kurulum/guncellemeden once $YEDEK_DIZINI altina
# yedeklenir. Listeyi degistirirsen .gitignore'u da degistir.
VERI="
ev/cihazlar.json
ev/odalar.json
ev/rutinler.json
ev/gizli.json
ev/gizli-yedek
ev/ogrenilen.json
ev/erisim.json
ev/erisim-gorulen.json
ev/kahve_profil.zip
ev/*.pem
ev/*/*-cihazlar.json
ev/*/*-plan.svg
yazilim/ses-dugumu/cihaz.json
yazilim/sohbet/hafiza.md
yazilim/sohbet/arsiv
"

# Indirilen / yeniden uretilebilen dosyalar: VERI gibi korunur ve ilk kez
# yerlestirilir, ama yedeklenmez.
ONBELLEK="
yazilim/ses/silero_vad.onnx
yazilim/ses/onay_onbellek
"

# Kod esitlemesinin ayrica atladiklari (rsync kalibi): yan dosyalar, sanal
# ortam, kutuye gerekmeyen klasorler.
ESITLENMEYEN="
/.git
/ios
/yazilim/.venv
/ev/*.yeni
/ev/*.yedek
/ev/*.bozuk
/ev/rutinler.json.*
/ev/ogrenilen.json.*
/ev/erisim*.json.*
/ev/gizli.json.*
__pycache__
.pytest_cache
.DS_Store
"

adim()  { printf '\n==> %s\n' "$*"; }
bilgi() { printf '    %s\n' "$*"; }
uyari() { printf '    UYARI: %s\n' "$*" >&2; }
hata()  { printf '\nHATA: %s\n' "$*" >&2; exit 1; }
# Betigin bastaki yorum blogunu (kullanim) yazar.
baslik_yardimi() { awk 'NR == 1 { next } !/^#/ { exit } { sub(/^# ?/, ""); print }' "$1"; }

yonetici_mi() { [ "$(id -u)" -eq 0 ]; }

# systemd bu makinede gercekten calisiyor mu (kapsayici / chroot icinde
# calismaz; o zaman birimler yerlestirilir ama systemctl cagrilmaz).
systemd_calisiyor() { [ -d /run/systemd/system ]; }

# Yonetici degilse ne yapilacagini soyleyip cikar.
yonetici_iste() {
    yonetici_mi && return 0
    {
        printf '\nBu betik yonetici (root) yetkisi ister: %s\n' "$1"
        printf 'Iki yoldan biri:\n'
        printf '  1) sudo %s\n' "$2"
        printf '  2) Once neyin eksik oldugunu gormek icin (yetki istemez):\n'
        printf '     %s --kontrol\n' "$3"
        printf 'sudo yoksa yonetici (root) olarak baglanip ayni komutu sudo olmadan calistir.\n'
    } >&2
    exit 1
}

# Komutu servis kullanicisi olarak, onun eviyle kosar (uv, python).
kullanici_olarak() {
    # Alt kabukta `cd`: betik baska bir kullanicinin evinden cagrilabilir,
    # o klasoru servis kullanicisi okuyamaz.
    (
        cd "$DURUM_DIZINI" || exit 1
        runuser -u "$KULLANICI" -- env HOME="$DURUM_DIZINI" \
            UV_PYTHON_INSTALL_DIR="$PYTHON_DIZINI" UV_CACHE_DIR="$DURUM_DIZINI/.cache/uv" \
            UV_NO_MODIFY_PATH=1 PYTHONDONTWRITEBYTECODE=1 \
            PATH="$KOK/bin:/usr/local/bin:/usr/bin:/bin" "$@"
    )
}

# $1 klasorunde $2 kaliplarindan VAR OLANLARI (goreli yol) satir satir yazar.
veri_yollari() {
    (
        cd "$1" 2>/dev/null || exit 0
        shopt -s nullglob
        # Bilerek tirnaksiz: kelimelere bolunur ve kalip acilir.
        # shellcheck disable=SC2086
        for yol in $2; do
            if [ -e "$yol" ] && [ ! -L "$yol" ]; then
                printf '%s\n' "$yol"
            fi
        done
    )
}

# $1 depo kokundeki VERI'yi $2 klasorune kopyalar (goreli yollar korunur,
# kip 700/600; $3 verilirse sahibi o olur). Icerik okunmaz/yazdirilmaz.
veri_kopyala() {
    kaynak_depo="$1"; hedef="$2"; sahip="${3:-}"
    ( umask 077; mkdir -p "$hedef" )
    veri_yollari "$kaynak_depo" "$VERI" | while IFS= read -r goreli; do
        ( umask 077
          mkdir -p "$hedef/$(dirname "$goreli")"
          cp -R "$kaynak_depo/$goreli" "$hedef/$goreli" )
        bilgi "kopyalandi: $goreli"
    done
    find "$hedef" -type d -exec chmod 700 {} +
    find "$hedef" -type f -exec chmod 600 {} +
    if [ -n "$sahip" ]; then
        chown -R "$sahip:" "$hedef"
    fi
}

# Kurulu kopyadaki VERI'nin yedegi: $YEDEK_DIZINI/<tarih>/ (yalniz root ve
# servis kullanicisi okur). En yeni $YEDEK_SAYISI yedek kalir.
yedekle() {
    [ -d "$DEPO/ev" ] || return 0
    if [ -z "$(veri_yollari "$DEPO" "$VERI")" ]; then
        bilgi "yedeklenecek veri yok"
        return 0
    fi
    install -d -o "$KULLANICI" -g "$KULLANICI" -m 0700 "$YEDEK_DIZINI"
    hedef="$YEDEK_DIZINI/$(date -u +%Y%m%d-%H%M%S)"
    [ ! -e "$hedef" ] || hedef="$hedef-$$"
    veri_kopyala "$DEPO" "$hedef" "$KULLANICI" | sed 's/kopyalandi/yedeklendi/'
    bilgi "yedek: $hedef"
    eski_yedekleri_sil
}

eski_yedekleri_sil() {
    # Adlar tarih: sozluk sirasi = zaman sirasi. En yeni YEDEK_SAYISI kalir.
    local toplam fazla ad
    # shellcheck disable=SC2012
    toplam=$(ls -1 "$YEDEK_DIZINI" 2>/dev/null | wc -l)
    fazla=$(( toplam - YEDEK_SAYISI ))
    [ "$fazla" -gt 0 ] || return 0
    # shellcheck disable=SC2012
    ls -1 "$YEDEK_DIZINI" | sort | head -n "$fazla" | while IFS= read -r ad; do
        rm -rf "${YEDEK_DIZINI:?}/$ad"
        bilgi "eski yedek silindi: $ad"
    done
}

# Kaynaktaki VERI/ONBELLEK kurulu kopyada YOKSA yerlestirir; ikisinde de
# varsa ve farkliysa kurulu kopyaya dokunmaz, yalniz soyler.
veri_yerlestir() {
    kaynak="$1"
    farkli=""
    while IFS= read -r goreli; do
        hedef="$DEPO/$goreli"
        if [ -e "$hedef" ]; then
            if [ -f "$hedef" ] && ! cmp -s "$kaynak/$goreli" "$hedef"; then
                farkli="$farkli $goreli"
            fi
            continue
        fi
        ust="$(dirname "$hedef")"
        [ -d "$ust" ] || install -d -o "$KULLANICI" -g "$KULLANICI" -m 0755 "$ust"
        if [ -d "$kaynak/$goreli" ]; then
            install -d -o "$KULLANICI" -g "$KULLANICI" -m 0700 "$hedef"
            rsync -a --chown="$KULLANICI:$KULLANICI" --chmod=D0700,F0600 \
                "$kaynak/$goreli"/ "$hedef"/
        else
            install -o "$KULLANICI" -g "$KULLANICI" -m 0600 "$kaynak/$goreli" "$hedef"
        fi
        bilgi "ilk kez yerlestirildi: $goreli"
    done < <(veri_yollari "$kaynak" "$VERI $ONBELLEK")
    if [ -n "$farkli" ]; then
        bilgi "kurulu kopyada FARKLI oldugu icin korundu (kurulu olan gecerli):$farkli"
        ilk="${farkli# }"; ilk="${ilk%% *}"
        birim="$EV_BIRIMI"
        case "$ilk" in yazilim/*) birim="$SES_BIRIMI" ;; esac
        bilgi "kendi kopyandakini kurmak icin, ornek:"
        bilgi "  sudo install -o $KULLANICI -g $KULLANICI -m 0600 $kaynak/$ilk $DEPO/$ilk"
        bilgi "  sudo systemctl restart $birim"
    fi
}

# rsync'e verilecek dislama kaliplari (her biri ayri satir).
esitleme_dislamalari() {
    # shellcheck disable=SC2086
    for kalip in $(set -f; printf '%s\n' $VERI $ONBELLEK); do
        printf '/%s\n' "$kalip"
    done
    printf '%s\n' "$ESITLENMEYEN" | sed '/^$/d'
}

# Kaynak agaci (bu betigin icinde durdugu kopya) -> $DEPO. Veriye dokunmaz.
kodu_esitle() {
    kaynak="$1"
    [ -f "$kaynak/haaland" ] && [ -d "$kaynak/ev" ] && [ -d "$kaynak/yazilim" ] \
        || hata "kaynak klasoru proje gibi durmuyor: $kaynak"
    if [ "$(cd "$kaynak" && pwd -P)" = "$(cd "$DEPO" 2>/dev/null && pwd -P)" ]; then
        bilgi "kaynak zaten $DEPO — kopyalama atlandi"
        return 0
    fi
    dislama="$(mktemp)"
    esitleme_dislamalari > "$dislama"
    install -d -o "$KULLANICI" -g "$KULLANICI" -m 0755 "$DEPO"
    # --chmod: kaynak kopyanin kipleri TASINMAZ. `umask 077` altinda
    # klonlanmis (ya da `cp -a` ile kapali geri yuklenmis) bir kopya 700/600
    # klasor/dosya verir; kurulu kod herkese okunur olmali (`haaland durum`,
    # SURUM), hicbir yeri baskasina yazilabilir olmamali. Calistirilabilir
    # betikler asagida yeniden 0755 yapilir.
    rsync -a --exclude-from="$dislama" --chown="$KULLANICI:$KULLANICI" \
        --chmod=D0755,F0644 "$kaynak"/ "$DEPO"/
    rm -f "$dislama"
    # Kaynakta artik olmayan *.py dosyalari (silinmis / tasinmis kod) silinir;
    # baska hicbir dosya silinmez (adini bilmedigimiz durum dosyalari kalsin).
    (cd "$DEPO" && find . -path ./yazilim/.venv -prune -o -type f -name '*.py' -print) \
        | while IFS= read -r goreli; do
            if [ ! -e "$kaynak/$goreli" ]; then
                rm -f "$DEPO/$goreli"
                bilgi "bayat kod silindi: $goreli"
            fi
        done
    veri_yerlestir "$kaynak"
    chmod 0755 "$DEPO/haaland" "$DEPO"/kurulum/*.sh "$DEPO"/kurulum/docker/*.sh \
        2>/dev/null || true
}

# Ses eklentisi kurulacak mi: --ses verildiyse ya da birimi zaten kuruluysa
# (guncelleme onu sessizce kaldirmasin).
ses_kurulacak() {
    [ "${SES:-0}" = "1" ] || [ -e "$BIRIM_DIZINI/$SES_BIRIMI" ]
}

# Sanal ortami bagimlilik dosyalarina BIREBIR esitler (fazlayi siler,
# eksigi kurar). Hep hazir tekerlek: bu makinede hicbir sey derlenmez.
#
# Damga ($VENV/.haaland-bagimliliklar): son BASARILI esitlemede secilen
# dosyalarin adi ve icerigi. Ayniysa esitleme atlanir: `uv pip sync`, uv'nin
# paket dizini onbellegi bayatlayinca kurulu paketler icin bile pypi.org'a
# sorar, internetsiz guncelleme (orn. yalniz karakter.md degisikligi) orada
# dururdu. Damga sanal ortamin icindedir: ortam yeniden kurulunca kendiliginden
# gider. Elle eklenen paketler (sounddevice ...) bu yuzden ancak bagimlilik
# dosyalari degistiginde silinir.
bagimliliklari_esitle() {
    set -- "$DEPO/requirements.txt"
    if ses_kurulacak; then
        set -- "$@" "$DEPO/requirements-ses.txt"
        bilgi "ses eklentisi paketleri dahil"
    fi
    # Test paketleri: --testlerle istendiyse ya da ONCEDEN kuruluysa
    # (esitleme birebirdir; yoksa her guncelleme pytest'i sessizce kaldirirdi).
    # Yoklama servis kullanicisi olarak: kok olarak kossa ortama kok sahipli
    # __pycache__ yazar, sonraki esitleme onu silemezdi.
    if [ "${TESTLERLE:-0}" = "1" ] \
            || kullanici_olarak "$VENV/bin/python" -c 'import pytest' 2>/dev/null; then
        set -- "$@" "$DEPO/requirements-test.txt"
        bilgi "test paketleri dahil (pytest)"
    fi
    damga_dosyasi="$VENV/.haaland-bagimliliklar"
    damga="$(for dosya in "$@"; do printf '== %s\n' "${dosya##*/}"; cat "$dosya"; done)"
    if [ -f "$damga_dosyasi" ] && [ "$damga" = "$(cat "$damga_dosyasi")" ]; then
        bilgi "bagimlilik dosyalari son esitlemeden beri degismedi — paket adimi atlandi (internet gerekmedi)"
        bilgi "zorla esitlemek icin: sudo rm $damga_dosyasi ve betigi yeniden calistir"
        return 0
    fi
    # Eski surumlerin kok olarak kosan yoklamalari ortamda kok sahipli dosya
    # birakmis olabilir; uv (servis kullanicisi) onlari silemez. Devret.
    find "$VENV" -user root -exec chown -h "$KULLANICI:" {} + 2>/dev/null || true
    kullanici_olarak "$UV" pip sync --python "$VENV/bin/python" --only-binary :all: "$@"
    printf '%s\n' "$damga" | kullanici_olarak tee "$damga_dosyasi" >/dev/null
}

kurulacak_birimler() {
    printf '%s\n' "$EV_BIRIMI"
    if ses_kurulacak; then
        printf '%s\n' "$SES_BIRIMI"
    fi
}

birimleri_yerlestir() {
    degisti=0
    for birim in $(kurulacak_birimler); do
        if ! cmp -s "$DEPO/kurulum/$birim" "$BIRIM_DIZINI/$birim"; then
            install -d -m 0755 "$BIRIM_DIZINI"
            install -o root -g root -m 0644 "$DEPO/kurulum/$birim" "$BIRIM_DIZINI/$birim"
            bilgi "yerlestirildi: $BIRIM_DIZINI/$birim"
            degisti=1
        fi
    done
    if [ "$degisti" = "0" ]; then
        bilgi "birim dosyalari zaten guncel"
    elif systemd_calisiyor; then
        systemctl daemon-reload
    else
        bilgi "systemd calismiyor (kapsayici / chroot?) — daemon-reload atlandi"
    fi
}

# Calisma zamani icin en kritik ice aktarmalar: tekerlek kuruldu ama bu
# islemcide / cekirdekte calisiyor mu (Pi 5 cekirdegi 16K sayfa kullanir).
ice_aktarma_denemesi() {
    kullanici_olarak "$VENV/bin/python" -c '
import sys
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/yazilim"]
import zoneinfo
zoneinfo.ZoneInfo("Etc/UTC")
import aiowebostv, certifi, cryptography
import ev.sunucu
print("    python %s; cryptography %s; ev.sunucu yuklendi" % (
    sys.version.split()[0], cryptography.__version__))
if sys.argv[2] == "1":
    import numpy, onnxruntime, aioesphomeapi, anthropic, requests
    import ses.dinleyici, sohbet.beyin
    print("    ses: numpy %s; onnxruntime %s; ses.dinleyici yuklendi" % (
        numpy.__version__, onnxruntime.__version__))
' "$DEPO" "$(ses_kurulacak && echo 1 || echo 0)"
}

# Sistemin saat dilimi (IANA adi); bulunamazsa bos.
sistem_saat_dilimi() {
    d="$(timedatectl show -p Timezone --value 2>/dev/null || true)"
    [ -n "$d" ] || d="$(cat /etc/timezone 2>/dev/null || true)"
    if [ -z "$d" ] && [ -L /etc/localtime ]; then
        d="$(readlink /etc/localtime | sed -n 's|.*/zoneinfo/||p')"
    fi
    case "$d" in
        ""|*[!A-Za-z0-9_+/-]*) return 0 ;;
    esac
    printf '%s\n' "$d"
}

# Ortam dosyasindaki bir degiskenin (son) degeri; yoksa bos.
ortam_degeri() {
    sed -n "s/^$1=//p" "$ORTAM_DOSYASI" 2>/dev/null | tail -n 1
}

# Ortam dosyasindaki EV_* ayarlari (EV_KONUM, EV_LANI, EV_PORT ...), her
# biri bir satirda `AD=deger`; ayni ad birden cok kez varsa SON atama
# (systemd gibi). Yalniz EV_ ile baslayan adlar: anahtarlar
# (ANTHROPIC_API_KEY, ELEVENLABS_API_KEY) asla cikmaz.
ev_ayarlari() {
    { grep -E '^EV_[A-Z0-9_]+=' "$ORTAM_DOSYASI" 2>/dev/null || true; } \
        | awk -F= '{ son[$1] = $0; if (!($1 in sira)) { sira[$1] = ++n; ad[n] = $1 } }
                   END { for (i = 1; i <= n; i++) print son[ad[i]] }'
}
