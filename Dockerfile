# Haaland ev sunucusu (python -m ev.sunucu) icin imaj. Kullanimi compose.yaml
# basinda; kisaca:
#
#   docker compose up -d --build ev            ev sunucusu (Linux, ana makine agi)
#   docker compose --profile demo up --build demo
#                                              sahte cihazli onizleme:
#                                              http://127.0.0.1:8780
#   docker build --target test -t haaland:test . && docker run --rm haaland:test
#                                              iki test takimi
#
# Ses eklentisi (dinleyici) bu imajda YOK; o kurulum/kur.sh --ses ile kurulur.
# Kamera goruntusu go2rtc + ffmpeg ister; onlar da imajda yok.
ARG PYTHON_SURUMU=3.14

FROM python:${PYTHON_SURUMU}-slim AS taban
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PATH=/opt/haaland/venv/bin:$PATH \
    HOME=/var/lib/haaland
# iproute2: ev/ag.py `ip neigh` / `ip route` (MAC ile erisim duzeyi);
# procps: `ps`; tzdata: TZ / EV_SAAT_DILIMI.
RUN apt-get update \
 && apt-get install -y --no-install-recommends iproute2 procps tzdata \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 1000 --user-group --no-create-home \
        --home-dir /var/lib/haaland --shell /usr/sbin/nologin haaland \
 && install -d -m 1777 /var/lib/haaland \
 && python -m venv /opt/haaland/venv
COPY requirements.txt /opt/haaland/app/requirements.txt
RUN pip install --only-binary=:all: -r /opt/haaland/app/requirements.txt
WORKDIR /opt/haaland/app

# --- iki test takimi (ses testleri ses paketlerini ister) ------------------
FROM taban AS test
RUN apt-get update \
 && apt-get install -y --no-install-recommends git rsync \
 && rm -rf /var/lib/apt/lists/*
COPY requirements-ses.txt requirements-test.txt ./
RUN pip install --only-binary=:all: -r requirements-ses.txt -r requirements-test.txt
COPY . .
USER haaland
CMD ["sh", "-c", "python -m pytest -q -p no:cacheprovider ev/tests && cd yazilim && python -m pytest -q -p no:cacheprovider tests"]

# --- ev sunucusu (varsayilan hedef) ----------------------------------------
FROM taban AS sunucu
COPY . .
USER haaland
EXPOSE 8757
ENTRYPOINT ["sh", "/opt/haaland/app/kurulum/docker/giris.sh"]
CMD ["sunucu"]
