# Meldesystem Treibhaus Donaufeld: NiceGUI-Oberfläche, SQLite und Hintergrundaufgaben in einem Image
FROM python:3.15-slim

# uv für Installation und Start aus dem offiziellen Image übernehmen
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    DATA_DIR=/data \
    NICEGUI_STORAGE_PATH=/data/.nicegui \
    PORT=8080 \
    TZ=Europe/Vienna \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app
COPY pyproject.toml uv.lock .python-version README.md LICENSE ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project --no-dev \
 && useradd --system --uid 10001 --home /data meldesystem \
 && mkdir -p /data && chown meldesystem /data

COPY meldesystem meldesystem
COPY main.py .

USER meldesystem
VOLUME ["/data"]
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import os,urllib.request,sys; sys.exit(0 if urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8080\")}/api/health').status == 200 else 1)"
# Ein Prozess: Hintergrundaufgaben (Email, Matrix, Organisation) laufen im selben Prozess und dürfen nicht doppelt starten.
# Beim Start werden fehlende Migrationen angewendet (vorher Sicherung nach /data/backups).
CMD ["python", "-m", "meldesystem"]
