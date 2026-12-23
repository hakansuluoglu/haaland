#!/usr/bin/env bash
# Haaland'i bu Linux makinesine systemd servisi olarak KURAR.
#
#   kurulum/kur.sh --kontrol           yalniz bakar, hicbir seyi degistirmez;
#                                      yonetici yetkisi ISTEMEZ
#   sudo kurulum/kur.sh                ev sunucusunu kurar
#   sudo kurulum/kur.sh --ses          + ses eklentisi (dinleyici servisi)
#   sudo kurulum/kur.sh --testlerle    + pytest (bu makinede test kosmak icin:
#                                      sudo kurulum/arac.sh --test)
#   sudo kurulum/kur.sh --baslatma     calisan servisleri yeniden BASLATMAZ
#
# Kaynak: bu betigin icinde durdugu proje kopyasi (git clone). Hedef:
# /opt/haaland/app. Tekrar calistirmak zararsizdir; calistirmak guncellemedir
# (kurulum/guncelle.sh once `git pull` yapip bunu cagirir).
#
# Yaptiklari:
#   1. on kontrol (Linux, 64 bit, glibc, systemd, disk, portlar)
#   2. sistem paketleri (apt): ca-certificates curl rsync [+ mpg123]
#   3. `haaland` kullanicisi (yetkisiz, kabuksuz) + klasorler
#   4. verinin yedegi (varsa) + kodu /opt/haaland/app'e kopyalar; veriye
#      (cihazlar.json, gizli.json, rutinler.json ...) DOKUNMAZ, kurulu kopyada
#      yoksa senin kopyandakini bir kez yerlestirir
#   5. uv + Python 3.14 + sanal ortam + sabit surumlu bagimliliklar
#   6. /etc/haaland/ortam (kip 600; yoksa ornekten, saat dilimi bu makineden)
#   7. systemd birimleri: yerlestirir; servisi ilk kez ETKINLESTIRMEZ ve
#      BASLATMAZ (son ekrandaki komutla sen baslatirsin); zaten calisan
#      Haaland servislerini yeni kodla yeniden baslatir
# Docker'a, Home Assistant'a ve baska hicbir servise dokunmaz.
set -euo pipefail

BURASI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
KAYNAK="$(cd "$BURASI/.." && pwd -P)"
# shellcheck source=kurulum/ortak.sh
. "$BURASI/ortak.sh"

YALNIZ_KONTROL=0
TESTLERLE=0
SES=0
BASLAT=1
KURULUM_SECENEKLERI=""     # --kontrol disindakiler: "kurmak icin" ipucunda
for secenek in "$@"; do
    case "$secenek" in
        --kontrol) YALNIZ_KONTROL=1 ;;
        --testlerle) TESTLERLE=1; KURULUM_SECENEKLERI="$KURULUM_SECENEKLERI $secenek" ;;
        --ses) SES=1; KURULUM_SECENEKLERI="$KURULUM_SECENEKLERI $secenek" ;;
        --baslatma) BASLAT=0; KURULUM_SECENEKLERI="$KURULUM_SECENEKLERI $secenek" ;;
        -h|--help|yardim) baslik_yardimi "$0"; exit 0 ;;
        *) hata "bilinmeyen secenek: $secenek (kullanim: $0 [--kontrol] [--ses] [--testlerle] [--baslatma])" ;;
    esac
done
export TESTLERLE SES

SORUN=0
sorun() { printf '    SORUN: %s\n' "$*"; SORUN=$((SORUN + 1)); }
tamam() { printf '    tamam: %s\n' "$*"; }

# procps: `ps` (./haaland durum, systemd disi yol); tzdata: saat dilimi.
PAKETLER="ca-certificates curl procps rsync tzdata"
# mpg123: dinleyicinin "ses dugumunde calinamadi, bu makineden caliyorum"
# yedegi bu komutu arar; yoksa o cumle atlanir, dinleyici ayakta kalir.
if ses_kurulacak; then
    PAKETLER="$PAKETLER mpg123"
fi

# --- 1. on kontrol (hicbir seyi degistirmez) --------------------------------
on_kontrol() {
    adim "1/7 On kontrol (hicbir sey degistirilmiyor)"
    bilgi "kaynak: $KAYNAK    hedef: $DEPO"
    if ses_kurulacak; then
        bilgi "kurulacak: ev sunucusu + ses eklentisi (dinleyici)"
    else
        bilgi "kurulacak: ev sunucusu (ses eklentisi icin: --ses)"
    fi

    cekirdek="$(uname -s)"; mimari="$(uname -m)"
    if [ "$cekirdek" != "Linux" ]; then
        # Baska hicbir seye bakmadan cik: geri kalan denetimler Linux'a ozgu.
        sorun "bu makine Linux degil ($cekirdek) — bu betik Linux'ta systemd servisi kurar"
        printf '\nBu betik yalniz Linux da calistirilir; hicbir sey degistirilmedi.\n'
        printf 'Bu makinede denemek icin: ./haaland demo (sahte cihazlar) ya da ./haaland baslat ev\n'
        return 1
    fi
    case "$mimari" in
        aarch64|x86_64) tamam "Linux $mimari" ;;
        *) sorun "islemci mimarisi $mimari; yalniz aarch64 (64-bit Raspberry Pi OS) ve x86_64 desteklenir" ;;
    esac

    if command -v getconf >/dev/null 2>&1 && [ "$(getconf LONG_BIT 2>/dev/null)" != "64" ]; then
        sorun "kullanici alani 64-bit degil (getconf LONG_BIT) — 64-bit isletim sistemi gerekli"
    fi

    glibc="$(getconf GNU_LIBC_VERSION 2>/dev/null | awk '{print $2}' || true)"
    if [ -n "$glibc" ]; then
        buyuk="${glibc%%.*}"; kucuk="${glibc#*.}"; kucuk="${kucuk%%.*}"
        if [ "$buyuk" -gt 2 ] || { [ "$buyuk" -eq 2 ] && [ "$kucuk" -ge 28 ]; }; then
            tamam "glibc $glibc (hazir tekerlekler en az 2.28 ister)"
        else
            sorun "glibc $glibc cok eski (en az 2.28)"
        fi
    else
        sorun "glibc surumu okunamadi (musl tabanli bir sistem olabilir; desteklenmez)"
    fi

    if command -v systemctl >/dev/null 2>&1; then
        tamam "systemd var ($(systemctl --version 2>/dev/null | head -n 1))"
        if ! systemd_calisiyor; then
            uyari "systemd su an CALISMIYOR (kapsayici / chroot?): kurulum birimleri yerlestirir ama servis bu ortamda baslatilamaz"
        fi
    else
        sorun "systemctl yok — birimler kurulamaz (Debian/Ubuntu: apt install systemd; kapsayicida Docker yolu icin compose.yaml)"
    fi

    sayfa="$(getconf PAGESIZE 2>/dev/null || echo '?')"
    bilgi "bellek sayfa boyu: $sayfa bayt (Pi 5'te 16384 olagandir; ice aktarma denemesi 5. adimda)"

    gereken_mb=600
    if ses_kurulacak; then
        gereken_mb=1500
    fi
    bos_kb="$(df -Pk /opt 2>/dev/null | awk 'NR==2 {print $4}' || echo 0)"
    if [ "${bos_kb:-0}" -ge $((gereken_mb * 1024)) ]; then
        tamam "/opt altinda bos yer: $((bos_kb / 1024)) MB"
    else
        sorun "/opt altinda bos yer az ($((${bos_kb:-0} / 1024)) MB; en az ~$gereken_mb MB)"
    fi

    portlar="$EV_PORT"
    if ses_kurulacak; then
        portlar="$EV_PORT $KONUS_PORT $MUZIK_PORT"
    fi
    for port in $portlar; do
        if ! command -v ss >/dev/null 2>&1; then
            bilgi "port $port denetlenemedi (ss yok; iproute2 paketinde)"
        elif ss -Hltn "sport = :$port" 2>/dev/null | grep -q .; then
            # shellcheck disable=SC2086
            if systemd_calisiyor && systemctl is-active --quiet $BIRIMLER 2>/dev/null; then
                bilgi "port $port dolu (Haaland servisi calisiyor olabilir)"
            else
                sorun "port $port baska bir program tarafindan kullaniliyor (ss -ltnp ile bak)"
            fi
        else
            tamam "port $port bos"
        fi
    done

    if command -v apt-get >/dev/null 2>&1; then
        for paket in $PAKETLER; do
            if dpkg -s "$paket" >/dev/null 2>&1; then
                tamam "$paket kurulu"
            else
                bilgi "$paket kurulu degil — 2. adimda apt ile kurulacak"
            fi
        done
    else
        bilgi "apt yok (Debian/Ubuntu disi): paketleri kendin kurmalisin"
        for komut in curl rsync; do
            if command -v "$komut" >/dev/null 2>&1; then
                tamam "$komut kurulu"
            else
                sorun "$komut yok — paket yoneticinle kur"
            fi
        done
    fi
    # runuser / useradd /usr/sbin'dedir; yonetici olmayanin PATH'inde o klasor
    # olmayabilir (--kontrol yetki istemez). Orada da aranir.
    for komut in runuser useradd install; do
        ( PATH="$PATH:/usr/sbin:/sbin"; command -v "$komut" ) >/dev/null 2>&1 \
            || sorun "$komut komutu yok"
    done

    dilim="$(sistem_saat_dilimi)"
    if [ -n "$dilim" ]; then
        tamam "saat dilimi: $dilim (zamanli rutinler bunu kullanir)"
    else
        bilgi "saat dilimi okunamadi: kurulumdan sonra /etc/haaland/ortam'a TZ ve EV_SAAT_DILIMI yaz"
    fi
    bilgi "Python $PYTHON_SURUMU uv ile /opt/haaland/python'a indirilecek (sistem Python'una dokunulmaz)"
    if command -v docker >/dev/null 2>&1; then
        bilgi "Docker var — dokunulmayacak"
    fi
    if command -v ufw >/dev/null 2>&1; then
        bilgi "ufw kurulu: ev agindan $EV_PORT'a gelen baglantilara izin verildigini kontrol et (sudo ufw status)"
    fi
    if getent passwd "$KULLANICI" >/dev/null 2>&1; then
        bilgi "kullanici '$KULLANICI' zaten var"
    fi
    if [ -d "$DEPO" ]; then
        bilgi "$DEPO zaten var — kod guncellenecek, veri yedeklenip korunacak"
    fi
    if yonetici_mi; then
        tamam "yonetici olarak calisiyor"
    elif command -v sudo >/dev/null 2>&1 && sudo -n true 2>/dev/null; then
        tamam "sudo sifresiz calisiyor"
    elif command -v sudo >/dev/null 2>&1; then
        bilgi "sudo var — kurulumda sifre sorulur"
    else
        bilgi "sudo YOK — kurulum icin yonetici (root) olarak baglanmak gerekir"
    fi

    if [ "$SORUN" -gt 0 ]; then
        printf '\n%d sorun var; kurulumdan once bunlar cozulmeli.\n' "$SORUN"
        return 1
    fi
    printf '\nOn kontrol temiz.\n'
}

on_kontrol || exit 1
if [ "$YALNIZ_KONTROL" = "1" ]; then
    printf 'Yalniz kontrol istendi; hicbir sey degistirilmedi. Kurmak icin: sudo %s%s\n' \
        "$0" "$KURULUM_SECENEKLERI"
    exit 0
fi

yonetici_iste "paket kurar, kullanici ve klasor olusturur, systemd birimi yerlestirir" \
    "$0 $*" "$0"

# --- 2. sistem paketleri -----------------------------------------------------
adim "2/7 Sistem paketleri ($PAKETLER)"
if command -v apt-get >/dev/null 2>&1; then
    eksik=""
    for paket in $PAKETLER; do
        dpkg -s "$paket" >/dev/null 2>&1 || eksik="$eksik $paket"
    done
    if [ -n "$eksik" ]; then
        bilgi "kuruluyor:$eksik"
        apt-get update -q || uyari "apt-get update hata verdi (ucuncu taraf bir depo olabilir); devam ediliyor"
        # shellcheck disable=SC2086
        DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends $eksik
    else
        bilgi "hepsi zaten kurulu"
    fi
else
    bilgi "apt yok — atlandi (curl ve rsync on kontrolde bulundu)"
fi

# --- 3. kullanici + klasorler ------------------------------------------------
adim "3/7 Servis kullanicisi ve klasorler"
if getent passwd "$KULLANICI" >/dev/null; then
    bilgi "kullanici '$KULLANICI' zaten var"
else
    useradd --system --user-group --home-dir "$DURUM_DIZINI" --no-create-home \
        --shell /usr/sbin/nologin --comment "Haaland ev asistani" "$KULLANICI"
    bilgi "kullanici '$KULLANICI' olusturuldu (yetkisiz, giris kabugu yok)"
fi
install -d -o root -g root -m 0755 "$KOK" "$KOK/bin"
install -d -o "$KULLANICI" -g "$KULLANICI" -m 0755 "$PYTHON_DIZINI"
install -d -o "$KULLANICI" -g "$KULLANICI" -m 0750 "$DURUM_DIZINI"
install -d -o "$KULLANICI" -g "$KULLANICI" -m 0700 \
    "$DURUM_DIZINI/.config" "$DURUM_DIZINI/.config/ev" \
    "$DURUM_DIZINI/.local" "$DURUM_DIZINI/.local/state" "$DURUM_DIZINI/.cache"
install -d -o root -g root -m 0755 "$ORTAM_DIZINI"
bilgi "$KOK, $DURUM_DIZINI, $ORTAM_DIZINI hazir"

# --- 4. yedek + kod ------------------------------------------------------------
adim "4/7 Veri yedegi + kod -> $DEPO (veri korunur)"
yedekle
kodu_esitle "$KAYNAK"
# SURUM her kurulumda yeniden yazilir (eski bir git kurulumundan kalan bayat
# deger kalmasin): git kopyasiysa kisa commit, degilse "bilinmiyor (neden)".
surum=""
neden="kaynak bir git kopyasi degil, ZIP indirmesi olabilir"
if [ -d "$KAYNAK/.git" ]; then
    if command -v git >/dev/null 2>&1; then
        # Depo sahibinin adiyla: git, baskasina ait depoda root'a "dubious
        # ownership" der ve sessizce bos doner.
        surum="$(runuser -u "$(stat -c %U "$KAYNAK")" -- \
            git -C "$KAYNAK" rev-parse --short HEAD 2>/dev/null || true)"
        neden="git surumu okunamadi"
    else
        neden="git kurulu degil"
    fi
fi
if [ -n "$surum" ]; then
    printf '%s\n' "$surum" > "$DEPO/SURUM"
    bilgi "kurulan surum: $surum"
else
    printf 'bilinmiyor (%s)\n' "$neden" > "$DEPO/SURUM"
    bilgi "kurulan surum bilinmiyor: $neden"
fi
chmod 0644 "$DEPO/SURUM"

# --- 5. uv + python + sanal ortam + bagimliliklar -----------------------------
adim "5/7 Python $PYTHON_SURUMU + bagimliliklar (sistem Python'una dokunulmaz)"
if [ -x "$UV" ] && [ "$("$UV" --version 2>/dev/null | awk '{print $2}')" = "$UV_SURUMU" ]; then
    bilgi "uv $UV_SURUMU zaten kurulu"
else
    bilgi "uv $UV_SURUMU indiriliyor (astral.sh)"
    kurucu="$(mktemp)"
    curl -fsSL --proto '=https' --tlsv1.2 "https://astral.sh/uv/$UV_SURUMU/install.sh" -o "$kurucu"
    chmod 0644 "$kurucu"
    # Kurucu yonetici olarak DEGIL, yetkisiz kullaniciyla kosar; yalniz
    # ikili dosyayi gecici klasore indirir, biz yerine koyariz.
    gecici_bin="$(mktemp -d)"
    chown "$KULLANICI:$KULLANICI" "$gecici_bin"
    # UV_UNMANAGED_INSTALL: ikiliyi verilen klasore koyar, kabuk ayarlarina
    # dokunmaz, kendini guncellemeyi kapatir (surum sabit kalsin).
    kullanici_olarak env UV_UNMANAGED_INSTALL="$gecici_bin" sh "$kurucu"
    [ -x "$gecici_bin/uv" ] || hata "uv kurucusu ikiliyi beklenen yere koymadi ($gecici_bin).
Elle kurulum: https://docs.astral.sh/uv/getting-started/installation/ — ikiliyi $UV olarak koyup betigi yeniden calistir."
    install -o root -g root -m 0755 "$gecici_bin/uv" "$UV"
    rm -rf "$kurucu" "$gecici_bin"
    bilgi "kuruldu: $("$UV" --version)"
fi

# --no-bin: ~/.local/bin'e python3.x baglantisi koymaz (PATH uyarisi da yok).
kullanici_olarak "$UV" python install --no-bin "$PYTHON_SURUMU"
if [ -x "$VENV/bin/python" ] \
        && "$VENV/bin/python" -B -c "import sys; sys.exit(0 if '%d.%d' % sys.version_info[:2] == '$PYTHON_SURUMU' else 1)"; then
    bilgi "sanal ortam zaten var ($("$VENV/bin/python" --version))"
else
    temizle=""
    if [ -e "$VENV" ]; then
        bilgi "eski sanal ortam Python $PYTHON_SURUMU degil — yeniden kuruluyor"
        temizle="--clear"
    fi
    # shellcheck disable=SC2086
    kullanici_olarak "$UV" venv $temizle --python "$PYTHON_SURUMU" \
        --python-preference only-managed "$VENV"
fi
bagimliliklari_esitle
bilgi "ice aktarma denemesi:"
ice_aktarma_denemesi || hata "kurulan paketler bu makinede ice aktarilamadi (yukaridaki hataya bak).
Calisan servisler YENIDEN BASLATILMADI (eski kodla suruyorlar)."

# --- 6. ortam dosyasi ---------------------------------------------------------
adim "6/7 Ortam dosyasi ($ORTAM_DOSYASI, kip 600)"
if [ -e "$ORTAM_DOSYASI" ]; then
    bilgi "zaten var — icerigine dokunulmadi"
else
    gecici="$(mktemp)"
    cp "$DEPO/kurulum/ortam.ornek" "$gecici"
    dilim="$(sistem_saat_dilimi)"
    if [ -n "$dilim" ]; then
        sed -i -e "s|^# TZ=.*|TZ=$dilim|" -e "s|^# EV_SAAT_DILIMI=.*|EV_SAAT_DILIMI=$dilim|" "$gecici"
        bilgi "saat dilimi: $dilim (bu makinenin ayari)"
    else
        uyari "saat dilimi okunamadi — $ORTAM_DOSYASI icinde TZ ve EV_SAAT_DILIMI satirlarini ac"
    fi
    install -o root -g root -m 0600 "$gecici" "$ORTAM_DOSYASI"
    rm -f "$gecici"
    bilgi "ornekten olusturuldu"
fi
chown root:root "$ORTAM_DOSYASI"
chmod 0600 "$ORTAM_DOSYASI"

# --- 7. systemd birimleri -----------------------------------------------------
adim "7/7 systemd birimleri"
birimleri_yerlestir
if command -v systemd-analyze >/dev/null 2>&1; then
    for birim in $(kurulacak_birimler); do
        if ! systemd-analyze verify "$BIRIM_DIZINI/$birim" 2>&1 | sed 's/^/    /'; then
            uyari "systemd-analyze $birim icin uyari verdi (yukarida)"
        fi
    done
fi

calisanlar=""
if systemd_calisiyor; then
    for birim in $(kurulacak_birimler); do
        if systemctl is-active --quiet "$birim"; then
            calisanlar="$calisanlar $birim"
        fi
    done
fi
if [ -z "$calisanlar" ]; then
    bilgi "calisan Haaland servisi yok — hicbiri baslatilmadi"
elif [ "$BASLAT" = "0" ]; then
    bilgi "yeniden baslatma atlandi (--baslatma); eski kodla calisanlar:$calisanlar"
else
    bilgi "calisan servisler yeni kodla yeniden baslatiliyor:$calisanlar"
    # Birimlerin baslatma siniri (StartLimitBurst=5 / 5 dk): art arda
    # kur.sh / guncelle.sh her biri bir baslatma sayar; altincisi birimi
    # "start-limit-hit" ile durdururdu. Bizim yeniden baslatmamiz sayaci
    # sifirlar (bir arizanin kendi tekrarlari yine sinirlanir).
    # shellcheck disable=SC2086
    systemctl reset-failed $calisanlar 2>/dev/null || true
    # shellcheck disable=SC2086
    systemctl restart $calisanlar
fi

printf '\nKurulum bitti.\n'
if systemd_calisiyor; then
    cat <<SON

  Ev sunucusunu simdi baslat ve acilista baslasin:
      sudo systemctl enable --now $EV_BIRIMI
SON
else
    uyari "systemd bu makinede CALISMIYOR (kapsayici / chroot?)."
    cat <<SON

  Birimler $BIRIM_DIZINI altina yerlestirildi ama servis BU ORTAMDA
  baslatilamaz: systemctl burada reddedilir. Servisi systemd ile acilan
  bir Linux makinesinde kur (orada son adim 'sudo systemctl enable --now
  $EV_BIRIMI' olur). Kapsayicida calistirmak icin Docker yolu: compose.yaml.
SON
fi
cat <<SON
  Durum ve panel adresi:   $DEPO/haaland durum
  Kayitlar:                $DEPO/haaland kayit ev

  Evini tanit (ayrinti: ev/README.md "Kurulum"):
      cihaz kaydi:  $DEPO/ev/cihazlar.json — kendi kopyanda ev/cihazlar.json
                    olusturup bu betigi yeniden calistirirsan buraya gelir
      eslestirme:   sudo $DEPO/kurulum/arac.sh ev.arac.<arac> ...
  Panel ev agina SIFRESIZ aciktir (EV_HOST=0.0.0.0). Izinli olmayanlari
  kapatmak icin $ORTAM_DOSYASI icinde EV_ERISIM_KILIT=1.
SON
if ses_kurulacak; then
    cat <<SON

  Ses eklentisi (dinleyici):
      anahtarlar:  sudo $DEPO/kurulum/anahtar-gir.sh ANTHROPIC_API_KEY
                   sudo $DEPO/kurulum/anahtar-gir.sh ELEVENLABS_API_KEY
      ses dugumu:  $DEPO/yazilim/ses-dugumu/cihaz.json (yazilim/README.md
                   ya da skills/setting-up-voice)
SON
    if systemd_calisiyor; then
        cat <<SON
      baslat:      sudo systemctl enable --now $SES_BIRIMI
SON
    fi
fi
