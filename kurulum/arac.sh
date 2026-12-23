#!/usr/bin/env bash
# Kurulu Haaland'in bir aracini SERVIS KULLANICISI (haaland) olarak
# calistirir.
#
#   sudo kurulum/arac.sh ev.arac.kesfet
#   sudo kurulum/arac.sh ev.arac.hue_esle
#   sudo kurulum/arac.sh ev.arac.erisim liste
#   sudo kurulum/arac.sh ev.arac.erisim ekle a4:83:e7:11:22:33 "Deniz telefon"
#   sudo kurulum/arac.sh ev.arac.onar --ev-agi-ogren
#   sudo kurulum/arac.sh --test          tum testler (once: kur.sh --testlerle)
#
# Neden bu betik: araclar ev/gizli.json, ev/cihazlar.json, ev/erisim.json
# gibi dosyalari YAZAR. root ya da kendi kullanicinla calistirirsan dosyanin
# sahibi degisir ve servis onu bir daha okuyamaz/yazamaz. Bu betik araci
# servislerle AYNI kullanici, AYNI klasor, AYNI saat dilimiyle kosar.
#
# `ev.` ile baslayan modul /opt/haaland/app'ten, digerleri (ses., arac.,
# sohbet.) yazilim/ klasorunden kosar. Bulut anahtarlari (ANTHROPIC /
# ELEVENLABS) araca VERILMEZ; onlar yalniz dinleyici servisinin ortamindadir.
set -euo pipefail

BURASI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=kurulum/ortak.sh
. "$BURASI/ortak.sh"

[ "$#" -ge 1 ] || { baslik_yardimi "$0"; exit 2; }
case "$1" in -h|--help|yardim) baslik_yardimi "$0"; exit 0 ;; esac

yonetici_iste "araci haaland kullanicisi olarak calistirir" "$0 $*" "$BURASI/kur.sh"
[ -x "$VENV/bin/python" ] || hata "kurulum bulunamadi ($VENV) — once: sudo $BURASI/kur.sh"

# Saat dilimi ve ev ayarlari servislerinkiyle ayni: /etc/haaland/ortam
# (kur.sh saat dilimini bu makinenin ayarindan yazar). EV_* satirlarinin
# hepsi (EV_KONUM, EV_LANI, EV_PORT, EV_SAAT_DILIMI ...) araca gecer;
# anahtarlar gecmez.
SAAT_DILIMI="$(ortam_degeri TZ)"
EV_AYARLARI=()
while IFS= read -r satir; do
    EV_AYARLARI+=("$satir")
done < <(ev_ayarlari)

kos() {   # kos <klasor> <komut...>
    klasor="$1"; shift
    (
        cd "$klasor"
        runuser -u "$KULLANICI" -- env -i HOME="$DURUM_DIZINI" \
            XDG_STATE_HOME="$DURUM_DIZINI/.local/state" \
            ${SAAT_DILIMI:+TZ="$SAAT_DILIMI"} \
            ${EV_AYARLARI[@]+"${EV_AYARLARI[@]}"} \
            PYTHONDONTWRITEBYTECODE=1 PATH=/usr/local/bin:/usr/bin:/bin \
            TERM="${TERM:-dumb}" LANG="${LANG:-C.UTF-8}" "$@"
    )
}

if [ "$1" = "--test" ]; then
    kos "$DEPO" "$VENV/bin/python" -c 'import pytest' 2>/dev/null \
        || hata "pytest kurulu degil — once: sudo kurulum/kur.sh --testlerle"
    kos "$DEPO" "$VENV/bin/python" -c 'import numpy' 2>/dev/null \
        || hata "testler ses paketlerini de ister — once: sudo kurulum/kur.sh --ses --testlerle"
    adim "ev/tests"
    sonuc=0
    kos "$DEPO" "$VENV/bin/python" -m pytest ev/tests -q -p no:cacheprovider || sonuc=1
    adim "yazilim/tests"
    kos "$DEPO/yazilim" "$VENV/bin/python" -m pytest tests -q -p no:cacheprovider || sonuc=1
    if [ "$sonuc" = "0" ]; then
        printf '\nIki test takimi da gecti (%s).\n' "$("$VENV/bin/python" --version)"
    else
        printf '\nTESTLERDE HATA VAR — ciktiyi sakla.\n' >&2
    fi
    exit "$sonuc"
fi

MODUL="$1"; shift
case "$MODUL" in
    ""|*[!a-z0-9_.]*|.*|*.|*..*) hata "modul adi beklenir (ornek: ev.arac.erisim), '$MODUL' degil" ;;
esac
case "$MODUL" in
    ev.*) KLASOR="$DEPO" ;;
    *)    KLASOR="$DEPO/yazilim" ;;
esac
kos "$KLASOR" "$VENV/bin/python" -m "$MODUL" "$@"
