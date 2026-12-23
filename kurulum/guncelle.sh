#!/usr/bin/env bash
# Kurulu Haaland'i gunceller: (istenirse) `git pull`, sonra kur.sh — veri
# yedeklenir ve korunur, bagimliliklar esitlenir, CALISAN servisler yeni
# kodla yeniden baslatilir (duran servis durmus kalir).
#
#   sudo kurulum/guncelle.sh              bu kopyadaki kodu kurar
#   sudo kurulum/guncelle.sh --cek        once `git pull --ff-only`
#   sudo kurulum/guncelle.sh --baslatma   calisanlari yeniden baslatmaz
#
# Ses eklentisi kuruluysa (dinleyici birimi varsa) o da guncellenir; --ses
# yazmak gerekmez. Ayni secenekler kur.sh'ye aktarilir (--testlerle ...).
#
# Geri donmek (onceki surume): git checkout <onceki-surum> ve
# `sudo kurulum/kur.sh`. Her calismadan onceki veri yedegi:
# /var/lib/haaland/yedek/<tarih>/.
set -euo pipefail

BURASI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
KAYNAK="$(cd "$BURASI/.." && pwd -P)"
# shellcheck source=kurulum/ortak.sh
. "$BURASI/ortak.sh"

CEK=0
AKTARILAN=()
for secenek in "$@"; do
    case "$secenek" in
        --cek) CEK=1 ;;
        --baslatma|--testlerle|--ses) AKTARILAN+=("$secenek") ;;
        -h|--help|yardim) baslik_yardimi "$0"; exit 0 ;;
        *) hata "bilinmeyen secenek: $secenek" ;;
    esac
done

yonetici_iste "kodu /opt/haaland altina kopyalar, servisleri yeniden baslatir" \
    "$0 $*" "$BURASI/kur.sh"

[ -x "$VENV/bin/python" ] || hata "kurulum bulunamadi ($VENV) — once: sudo $BURASI/kur.sh"

if [ "$(cd "$KAYNAK" && pwd -P)" = "$(cd "$DEPO" && pwd -P)" ]; then
    hata "bu betik $DEPO icinden calistirildi; orada yeni kod yok.
Projeyi klonladigin kopyadan calistir (ornek: sudo ~/haaland/kurulum/guncelle.sh --cek)."
fi

if [ "$CEK" = "1" ]; then
    adim "Depo cekiliyor (git pull --ff-only)"
    [ -d "$KAYNAK/.git" ] || hata "$KAYNAK bir git kopyasi degil; --cek kullanilamaz"
    sahip="$(stat -c %U "$KAYNAK")"
    if ! runuser -u "$sahip" -- git -C "$KAYNAK" diff --quiet HEAD --; then
        hata "$KAYNAK icinde kaydedilmemis degisiklik var; cekmeden once temizle (git -C $KAYNAK status)"
    fi
    runuser -u "$sahip" -- git -C "$KAYNAK" pull --ff-only
fi

# Betiklerin kendisi de degismis olabilir: kur.sh yeni kopyadan kosar.
exec "$KAYNAK/kurulum/kur.sh" "${AKTARILAN[@]+"${AKTARILAN[@]}"}"
