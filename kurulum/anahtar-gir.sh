#!/usr/bin/env bash
# Bulut anahtarini /etc/haaland/ortam dosyasina (root, kip 600) yazar.
# Deger EKRANDA GORUNMEZ, komut satirina (argv) ve kabuk gecmisine GIRMEZ,
# hicbir yere basilmaz. Anahtarlari yalniz ses eklentisi (dinleyici) kullanir.
#
#   sudo kurulum/anahtar-gir.sh ANTHROPIC_API_KEY      (sorar, gizli okur)
#   sudo kurulum/anahtar-gir.sh ELEVENLABS_API_KEY
#   ... | sudo kurulum/anahtar-gir.sh ELEVENLABS_API_KEY --stdin
#                                     (degeri borudan okur)
#   sudo kurulum/anahtar-gir.sh --durum     hangi anahtar yazili (yalniz AD)
#
# Anahtari bir sohbete / sorun kaydina YAPISTIRMA; bu betigi kendi
# terminalinde calistir. Yazdiktan sonra:
#   sudo systemctl restart haaland-dinleyici
set -euo pipefail
set +x   # izleme acik gelirse deger sizmasin

BURASI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
ONCEKI_ORTAM_DOSYASI="${ORTAM_DOSYASI:-}"
# shellcheck source=kurulum/ortak.sh
. "$BURASI/ortak.sh"
# Sinama icin: ORTAM_DOSYASI disaridan verilmisse o kullanilir.
[ -n "$ONCEKI_ORTAM_DOSYASI" ] && ORTAM_DOSYASI="$ONCEKI_ORTAM_DOSYASI"

IZINLI_ADLAR="ANTHROPIC_API_KEY ELEVENLABS_API_KEY"

kullanim() {
    baslik_yardimi "$0"
    exit "${1:-2}"
}

[ "$#" -ge 1 ] || kullanim 2
case "$1" in -h|--help|yardim) kullanim 0 ;; esac

if [ "$1" = "--durum" ]; then
    [ -r "$ORTAM_DOSYASI" ] || hata "$ORTAM_DOSYASI okunamiyor (sudo ile calistir; dosya yoksa once kur.sh)"
    for ad in $IZINLI_ADLAR; do
        if grep -q "^$ad=." "$ORTAM_DOSYASI"; then
            printf '  %s: yazili\n' "$ad"
        else
            printf '  %s: YOK\n' "$ad"
        fi
    done
    exit 0
fi

AD="$1"
KAYNAK_STDIN=0
[ "${2:-}" = "--stdin" ] && KAYNAK_STDIN=1
[ "$#" -le 2 ] || kullanim 2
case " $IZINLI_ADLAR " in
    *" $AD "*) ;;
    *) hata "bilinmeyen anahtar adi: $AD (olanlar: $IZINLI_ADLAR). Deger ASLA komut satirina yazilmaz." ;;
esac
if [ "$#" -eq 2 ] && [ "$KAYNAK_STDIN" = "0" ]; then
    hata "ikinci arguman yalniz --stdin olabilir; deger komut satirina yazilmaz"
fi

[ -e "$ORTAM_DOSYASI" ] || hata "$ORTAM_DOSYASI yok — once: sudo $BURASI/kur.sh"
[ -w "$ORTAM_DOSYASI" ] || hata "$ORTAM_DOSYASI yazilamiyor — sudo ile calistir (sudo yoksa root olarak baglan)"

DEGER=""
if [ "$KAYNAK_STDIN" = "1" ]; then
    IFS= read -r DEGER || true
else
    [ -t 0 ] || hata "terminal yok: degeri elle girmek icin betigi kendi terminalinde calistir (ya da --stdin)"
    printf '%s degerini yapistir ve Enter a bas (ekranda gorunmeyecek): ' "$AD" >&2
    IFS= read -rs DEGER || true
    printf '\n' >&2
fi

# Bosluk/satir sonu temizligi; icerik denetimi (deger hata metnine GIRMEZ).
DEGER="${DEGER#"${DEGER%%[![:space:]]*}"}"
DEGER="${DEGER%"${DEGER##*[![:space:]]}"}"
[ -n "$DEGER" ] || hata "bos deger — hicbir sey yazilmadi"
case "$DEGER" in
    *[!A-Za-z0-9_.-]*) hata "deger beklenmeyen karakter iceriyor (yalniz harf, rakam, _ . - olmali; tirnak ya da 'export' yapistirmis olabilirsin) — hicbir sey yazilmadi" ;;
esac
[ "${#DEGER}" -ge 20 ] || hata "deger cok kisa (${#DEGER} karakter) — eksik kopyalanmis olabilir; hicbir sey yazilmadi"

umask 077
GECICI="$(mktemp "$ORTAM_DOSYASI.XXXXXX")"
trap 'rm -f "$GECICI"' EXIT
grep -v "^$AD=" "$ORTAM_DOSYASI" > "$GECICI" || true
printf '%s=%s\n' "$AD" "$DEGER" >> "$GECICI"
DEGER=""
chmod 0600 "$GECICI"
if yonetici_mi; then chown root:root "$GECICI"; fi
mv -f "$GECICI" "$ORTAM_DOSYASI"
trap - EXIT

printf '%s yazildi: %s (kip 600). Deger hicbir yere basilmadi.\n' "$AD" "$ORTAM_DOSYASI"
printf 'Etkili olmasi icin: sudo systemctl restart %s\n' "$SES_BIRIMI"
