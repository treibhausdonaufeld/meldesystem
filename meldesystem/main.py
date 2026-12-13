"""App: Seiten (NiceGUI), Dateien, Email-Eingang per HTTP und Hintergrundaufgaben.

Start: python -m meldesystem   (Migrationen laufen beim Start automatisch, mit Sicherung der Datenbank vorher)"""
import logging
import os
import secrets
import threading

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from nicegui import app

from . import auth, beispiele, mailer, matrix, org, putz, store, worker
from .config import settings
from .db import get_db
from .migrations import stand
from .ui import hm, meldung, mieter, putzen, theme  # noqa: F401  (registriert die Seiten)

logging.basicConfig(level=os.environ.get('LOG_LEVEL', 'INFO'), format='%(asctime)s %(levelname)s %(name)s: %(message)s')
log = logging.getLogger('meldesystem')
STATIC = os.path.join(os.path.dirname(__file__), 'static')
_stop = threading.Event()

app.add_static_files('/static', STATIC, max_cache_age=86400)
theme.anwenden()
auth.einrichten()


def _hintergrund() -> None:
    aufgaben = [('organisation', org.schleife, True), ('versand', worker.schleife, True),
                ('imap', mailer.imap_schleife, settings.imap_enabled), ('matrix', matrix.starte, settings.matrix_enabled)]
    gestartet = []
    for name, ziel, an in aufgaben:
        if an:
            threading.Thread(target=ziel, args=(_stop,), name=name, daemon=True).start()
            gestartet.append(name)
    log.info('Hintergrund: %s', ', '.join(gestartet))


@app.on_startup
def starten() -> None:
    get_db()  # Migrationen
    if settings.seed_examples and beispiele.laden():
        log.info('Beispieldaten angelegt (Probebetrieb ohne Anmeldung)')
    if settings.background:
        _hintergrund()
    if not settings.session_secret:
        log.warning('SESSION_SECRET fehlt: Anmeldungen gelten nur bis zum Neustart')


@app.on_shutdown
def beenden() -> None:
    _stop.set()


OFFEN = ('/auth/', '/static/', '/_nicegui/', '/api/health', '/api/inbound/', '/favicon')


@app.middleware('http')
async def anmeldung_pruefen(request: Request, call_next):
    """Mit Anmeldung: ohne Sitzung geht jede Seite zuerst zu authentik (die Sitzung kommt von NiceGUIs SessionMiddleware)."""
    if settings.auth_enabled and not request.url.path.startswith(OFFEN) and 'session' in request.scope and not request.session.get('uid'):
        if request.method == 'GET' and not request.url.path.startswith('/api/'):
            return RedirectResponse(f'/auth/login?weiter={request.url.path}')
        return JSONResponse({'detail': 'Bitte anmelden'}, status_code=401)
    return await call_next(request)


@app.get('/api/health')
def gesund():
    get_db().one('SELECT 1')
    s = stand(get_db().path)
    return {'ok': True, 'schema': s['aktuell'], 'auth': settings.auth_enabled, 'smtp': settings.smtp_enabled, 'imap': settings.imap_enabled,
            'matrix': settings.matrix_enabled, 'org': bool(settings.org_api_url), 'sentry': settings.sentry_enabled}


@app.get('/datei/{aid}')
def datei(aid: str, request: Request):
    p = auth.aktuelle_person(request)
    a = store.anhang(aid)
    if not p or not a:
        raise HTTPException(404)
    t = store.meldung(a['ticket_id']) if a['ticket_id'] else None
    if not (store.ist_hm(p) or (t and store.sichtbar(t, p))):
        raise HTTPException(404)
    pfad = store.datei_pfad(a['file_id'])
    if not pfad:
        raise HTTPException(404)
    return FileResponse(pfad, media_type=a['mime'], filename=a['name'], content_disposition_type='inline',
                        # hochgeladene Dateien (z. B. SVG) dürfen nie Skripte auf unserer Seite ausführen
                        headers={'Cache-Control': 'private, max-age=86400', 'X-Content-Type-Options': 'nosniff',
                                 'Content-Security-Policy': "default-src 'none'; img-src 'self' data:; media-src 'self'; style-src 'unsafe-inline'; sandbox"})


@app.get('/putzdatei/{fid}')
def putz_datei(fid: str, request: Request):
    """Fotos und Dateien zur Anleitung einer Putztätigkeit: für alle Angemeldeten."""
    p = auth.aktuelle_person(request)
    f = store.datei(fid) if p and putz.ist_taetigkeits_datei(fid) else None
    pfad = store.datei_pfad(fid) if f else None
    if not pfad:
        raise HTTPException(404)
    return FileResponse(pfad, media_type=f['mime'], filename=f['name'], content_disposition_type='inline',
                        headers={'Cache-Control': 'private, max-age=86400', 'X-Content-Type-Options': 'nosniff',
                                 'Content-Security-Policy': "default-src 'none'; img-src 'self' data:; media-src 'self'; style-src 'unsafe-inline'; sandbox"})


@app.post('/api/inbound/email')
async def email_eingang(request: Request):
    """Für Mailserver, die Emails per HTTP weiterreichen (statt IMAP). Rohdaten (RFC 822) im Body, Token im Header X-Inbound-Token."""
    if not settings.inbound_token or not secrets.compare_digest(request.headers.get('X-Inbound-Token', ''), settings.inbound_token):
        raise HTTPException(403)
    return JSONResponse(mailer.verarbeite(await request.body()))


def storage_secret() -> str:
    return settings.session_secret or secrets.token_hex(32)
