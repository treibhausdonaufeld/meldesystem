# Meldesystem Treibhaus Donaufeld: Server (FastAPI + SQLite) und Oberfläche in einem Image
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/data \
    STATIC_DIR=/app/prototyp \
    TZ=Europe/Vienna

WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt \
 && useradd --system --uid 10001 --home /data meldesystem \
 && mkdir -p /data && chown meldesystem /data

COPY backend/app backend/app
COPY prototyp prototyp
# echte Daten aus der Mängelliste gehören nie ins Image
RUN rm -f prototyp/altbestand.js

USER meldesystem
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health').status == 200 else 1)"
WORKDIR /app/backend
# Ein Prozess: Hintergrundaufgaben (Email, Matrix, Organisation) laufen im selben Prozess und dürfen nicht doppelt starten
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
