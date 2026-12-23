#!/bin/sh
# Kapsayicinin giris noktasi (Dockerfile, compose.yaml).
#
#   sunucu   (varsayilan) ev sunucusu: python -m ev.sunucu, port 8757.
#            EV_HOST verilmezse 0.0.0.0: kapsayicinin 127.0.0.1'i disaridan
#            erisilemez. Ana makine agiyla (network_mode: host) bu, paneli
#            ev agina acar — kendi kurulumdaki gibi.
#   demo     sahte cihazli onizleme (python -m ev.panel_demo). Onizleme
#            bilerek yalniz 127.0.0.1'i dinler; kurulum/docker/aktar.py onu
#            kapsayicinin 8780'ine aktarir (compose yalniz ana makinenin
#            127.0.0.1:8780'ine yayinlar).
#   baska    oldugu gibi calistirilir, ornek:
#            docker compose run --rm ev python -m ev.arac.kesfet
#   -h | --help   bu kullanimi yazar, hicbir sey baslatmaz.
set -eu
case "${1:-}" in
    -h|--help)
        sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'
        exit 0
        ;;
esac
cd /opt/haaland/app
komut="${1:-sunucu}"
if [ "$#" -gt 0 ]; then
    shift
fi
case "$komut" in
    sunucu)
        EV_HOST="${EV_HOST:-0.0.0.0}"
        export EV_HOST
        exec python -m ev.sunucu "$@"
        ;;
    demo)
        exec python kurulum/docker/aktar.py --dinle "0.0.0.0:${DEMO_PORT:-8780}" \
            -- python -m ev.panel_demo "$@"
        ;;
    *)
        exec "$komut" "$@"
        ;;
esac
