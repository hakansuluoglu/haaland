#!/usr/bin/env bash
# Haaland servislerini KALDIRIR.
#
#   sudo kurulum/kaldir.sh
#       servisleri durdurur, acilista baslamalarini kapatir, birim dosyalarini
#       siler. Kod, veri, ayarlar ve kullanici YERINDE kalir (yeniden
#       kurmak: sudo kurulum/kur.sh).
#   sudo kurulum/kaldir.sh --disa-aktar ~/haaland-veri
#       ayrica verinin (cihazlar.json, gizli.json, rutinler.json, ...) bir
#       kopyasini verilen YENI klasore koyar (sahibi sudo'yu cagiran
#       kullanici, kip 700/600).
#   sudo kurulum/kaldir.sh --hepsi --disa-aktar ~/haaland-veri
#       once veriyi disari kopyalar, sonra HER SEYI siler: /opt/haaland,
#       /etc/haaland (API anahtarlari), /var/lib/haaland (durum, yedekler)
#       ve `haaland` kullanicisi.
#   sudo kurulum/kaldir.sh --hepsi --yedeksiz
#       ayni, veriyi disari kopyalamadan (GERI ALINAMAZ).
set -euo pipefail

BURASI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=kurulum/ortak.sh
. "$BURASI/ortak.sh"

HEPSI=0
YEDEKSIZ=0
DISA_AKTAR=""
TUM_SECENEKLER="$*"
while [ "$#" -gt 0 ]; do
    case "$1" in
        --hepsi) HEPSI=1 ;;
        --yedeksiz) YEDEKSIZ=1 ;;
        --disa-aktar)
            [ "$#" -ge 2 ] || hata "--disa-aktar bir klasor adi ister"
            DISA_AKTAR="$2"; shift ;;
        -h|--help|yardim) baslik_yardimi "$0"; exit 0 ;;
        *) hata "bilinmeyen secenek: $1" ;;
    esac
    shift
done

if [ "$HEPSI" = "1" ] && [ -z "$DISA_AKTAR" ] && [ "$YEDEKSIZ" = "0" ]; then
    hata "--hepsi veriyi de siler: ya --disa-aktar <yeni-klasor> ile once kopyala,
ya da bilerek --yedeksiz yaz."
fi
if [ -n "$DISA_AKTAR" ] && [ -e "$DISA_AKTAR" ]; then
    hata "klasor zaten var: $DISA_AKTAR (yeni bir ad ver)"
fi

# Sinama: yalniz disa aktarma yolu, hicbir servise / systemd'ye dokunmadan.
if [ "${DISA_AKTAR_SINAMA:-0}" = "1" ]; then
    [ -n "$DISA_AKTAR" ] || hata "DISA_AKTAR_SINAMA yalniz --disa-aktar ile kullanilir"
    veri_kopyala "${DISA_AKTAR_KAYNAK:?}" "$DISA_AKTAR" ""
    bilgi "hazir: $DISA_AKTAR (kip 700/600)"
    exit 0
fi

yonetici_iste "servisleri durdurur ve kaldirir" "$0 $TUM_SECENEKLER" "$BURASI/kur.sh"

YENIDEN_SECENEK=""
[ -e "$BIRIM_DIZINI/$SES_BIRIMI" ] && YENIDEN_SECENEK=" --ses"

adim "Servisler durduruluyor (once dinleyici)"
for birim in "$SES_BIRIMI" "$EV_BIRIMI"; do
    [ -e "$BIRIM_DIZINI/$birim" ] || continue
    if systemd_calisiyor; then
        systemctl disable --now "$birim" >/dev/null 2>&1 || uyari "$birim durdurulamadi"
        bilgi "durduruldu, acilista baslamaz: $birim"
    fi
    rm -f "$BIRIM_DIZINI/$birim"
    bilgi "birim dosyasi silindi: $BIRIM_DIZINI/$birim"
done
if systemd_calisiyor; then
    systemctl daemon-reload
    systemctl reset-failed "$SES_BIRIMI" "$EV_BIRIMI" >/dev/null 2>&1 || true
fi

if [ -n "$DISA_AKTAR" ]; then
    adim "Veri kopyalaniyor -> $DISA_AKTAR"
    if [ -d "$DEPO" ]; then
        veri_kopyala "$DEPO" "$DISA_AKTAR" "${SUDO_USER:-}"
        bilgi "hazir: $DISA_AKTAR (sahip ${SUDO_USER:-root}, kip 700/600)"
    else
        uyari "$DEPO yok — kopyalanacak veri yok"
    fi
fi

if [ "$HEPSI" = "1" ]; then
    adim "Her sey siliniyor"
    rm -rf "${KOK:?}" "${ORTAM_DIZINI:?}" "${DURUM_DIZINI:?}"
    bilgi "silindi: $KOK $ORTAM_DIZINI $DURUM_DIZINI"
    if getent passwd "$KULLANICI" >/dev/null 2>&1; then
        userdel "$KULLANICI" && bilgi "kullanici silindi: $KULLANICI"
    fi
    printf '\nHaaland bu makineden kaldirildi.\n'
    exit 0
fi

cat <<SON

Servisler kaldirildi. Kod, veri ve ayarlar yerinde:
  $DEPO  (kod + ev/ altindaki veri)
  $ORTAM_DOSYASI  (ortam + API anahtarlari)
  $DURUM_DIZINI  (durum, yedekler: $YEDEK_DIZINI)
Yeniden kurmak:     sudo $BURASI/kur.sh$YENIDEN_SECENEK
Hepsini silmek:     sudo $0 --hepsi --disa-aktar ~/haaland-veri
SON
