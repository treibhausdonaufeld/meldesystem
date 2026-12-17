"""Lese-API für das Treibhaus-Dashboard: die offenen Meldungen der angemeldeten Person.

GET /api/v1/me/issues?relation=mine&status=open&limit=8   mit   Authorization: Bearer <Token>

Das Token stellt authentik aus (Token-Exchange vom Dashboard auf diese App). Geprüft werden Signatur gegen die JWKS
des Providers, Aussteller (API_ISSUER), Zielgruppe (API_AUDIENCE = Client-ID des Meldesystems) und Ablauf. Die Person
wird wie bei der Anmeldung über den Benutzernamen zugeordnet, aber nie angelegt: unbekannte oder inaktive Personen
bekommen 403. Die Antwort enthält nur Kopfdaten der Meldungen — keine Beschreibung, Kontaktdaten, Notizen, Anhänge
oder Maßnahmen."""
import logging
import threading
import time
from datetime import datetime, timezone

import httpx
from fastapi import Request
from fastapi.responses import JSONResponse
from joserfc import jwt
from joserfc.errors import InvalidKeyIdError, JoseError
from joserfc.jwk import KeySet
from nicegui import app

from . import store
from .config import settings
from .domain import DRINGLICHKEIT, STATUS_KURZ

log = logging.getLogger('meldesystem.api')

RELATIONEN = ('mine', 'reported', 'responsible')
STATI = ('open',)
LIMIT_MIN, LIMIT_MAX, LIMIT_STANDARD = 1, 50, 8
JWKS_TTL = 3600  # Sekunden
JWKS_MIN_ABSTAND = 30  # unbekannte Schlüssel-ID: höchstens so oft neu laden
LEEWAY = 30  # Sekunden Uhrenabweichung
DRINGLICHKEIT_CODE = {1: 'dringend', 2: 'bald', 3: 'hat_zeit'}
KEIN_CACHE = {'Cache-Control': 'no-store'}


class TokenFehler(Exception):
    """Token ungültig (401) oder Person nicht freigeschaltet (403)."""

    def __init__(self, status: int, code: str, text: str) -> None:
        super().__init__(text)
        self.status, self.code, self.text = status, code, text


class _Schluessel:
    """JWKS des Providers, zwischengespeichert; bei unbekannter Schlüssel-ID einmal neu geladen."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._keys: KeySet | None = None
        self._geladen = 0.0

    def _jwks_url(self, client: httpx.Client) -> str:
        if settings.api_jwks_url:
            return settings.api_jwks_url
        meta = client.get(settings.api_issuer.rstrip('/') + '/.well-known/openid-configuration').raise_for_status().json()
        return meta['jwks_uri']

    def laden(self) -> KeySet:
        with httpx.Client(timeout=5) as client:
            daten = client.get(self._jwks_url(client)).raise_for_status().json()
        return KeySet.import_key_set(daten)

    def holen(self, neu: bool = False) -> KeySet:
        with self._lock:
            alt = time.monotonic() - self._geladen
            if self._keys is None or alt > JWKS_TTL or (neu and alt > JWKS_MIN_ABSTAND):
                self._keys = self.laden()
                self._geladen = time.monotonic()
            return self._keys

    def zuruecksetzen(self) -> None:
        with self._lock:
            self._keys, self._geladen = None, 0.0


schluessel = _Schluessel()


def _dekodieren(token: str) -> dict:
    try:
        try:
            daten = jwt.decode(token, schluessel.holen(), algorithms=settings.api_algorithms)
        except InvalidKeyIdError:
            # unbekannte Schlüssel-ID (Schlüsselwechsel bei authentik): einmal frisch laden
            daten = jwt.decode(token, schluessel.holen(neu=True), algorithms=settings.api_algorithms)
    except (JoseError, ValueError) as e:
        raise TokenFehler(401, 'invalid_token', 'Token ungültig') from e
    except httpx.HTTPError as e:
        log.warning('JWKS nicht erreichbar: %s', type(e).__name__)
        raise TokenFehler(503, 'jwks_unavailable', 'Schlüssel des Anmeldedienstes nicht erreichbar') from e
    pruefung = jwt.JWTClaimsRegistry(
        leeway=LEEWAY,
        iss={'essential': True, 'value': settings.api_issuer},
        aud={'essential': True, 'value': settings.api_audience},
        exp={'essential': True},
    )
    try:
        pruefung.validate(daten.claims)
    except JoseError as e:
        raise TokenFehler(401, 'invalid_token', 'Token ungültig (Aussteller, Zielgruppe oder Ablauf)') from e
    return dict(daten.claims)


def person_zum_token(token: str) -> dict:
    """Prüft das Token und liefert die aktive Person; legt nie eine Person an."""
    if not settings.api_audience:
        raise TokenFehler(503, 'not_configured', 'API_AUDIENCE/OIDC_CLIENT_ID fehlt')
    claims = _dekodieren(token)
    name = claims.get('preferred_username') or claims.get('nickname') or claims.get('sub')
    if not name:
        raise TokenFehler(403, 'unknown_person', 'Token ohne Benutzernamen')
    from .db import get_db
    p = get_db().one('SELECT * FROM persons WHERE (authentik=? OR id=?) ORDER BY active DESC', (name, name))
    if not p or not p['active']:
        raise TokenFehler(403, 'unknown_person', 'Person im Meldesystem nicht bekannt oder nicht aktiv')
    return p


def _iso(ts: float | None) -> str | None:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z') if ts else None


def meldungen_fuer(p: dict, relation: str) -> list[dict]:
    """mine = wie „Meine Meldungen“; reported = selbst (mit-)gemeldet; responsible = Räume der eigenen Gruppen."""
    if relation == 'reported':
        return [t for t in store.meldungen() if store.gehoert_zu(t, p['id'])]
    if relation == 'responsible':
        return store.meldungen_im_bereich(p)
    return store.meldungen_von(p)


def issues_payload(p: dict, relation: str = 'mine', status: str = 'open', limit: int = LIMIT_STANDARD) -> dict:
    ts = [t for t in meldungen_fuer(p, relation) if t['status'] != 'erledigt']
    ts.sort(key=lambda t: (t['updated'] or t['created'] or 0, t['id']), reverse=True)
    issues = []
    for t in ts[:limit]:
        top_ort = store.ist_top_ort(t['room'])
        issues.append({
            'id': t['id'],
            'title': t['title'],
            'status': t['status'],
            'status_label': STATUS_KURZ.get(t['status'], t['status']),
            'urgency': DRINGLICHKEIT_CODE.get(t['urgency'], 'bald'),
            'urgency_label': DRINGLICHKEIT.get(t['urgency'], DRINGLICHKEIT[2])['kurz'],
            'room': t['room'] or None,
            'top': (t.get('top') or None) if top_ort else None,
            'created_at': _iso(t['created']),
            'updated_at': _iso(t['updated'] or t['created']),
            'url': f'{settings.public_url}/meldung/{t["id"]}',
        })
    return {'version': 1, 'generated_at': _iso(time.time()), 'relation': relation, 'issues': issues}


def _fehler(status: int, code: str, text: str) -> JSONResponse:
    headers = dict(KEIN_CACHE)
    if status == 401:
        headers['WWW-Authenticate'] = f'Bearer error="{code}"' if code != 'missing_token' else 'Bearer'
    return JSONResponse({'error': {'code': code, 'message': text}}, status_code=status, headers=headers)


def _zahl(wert: str | None) -> int | None:
    if wert in (None, ''):
        return LIMIT_STANDARD
    try:
        n = int(wert)
    except ValueError:
        return None
    return n if LIMIT_MIN <= n <= LIMIT_MAX else None


def meine_meldungen(request: Request) -> JSONResponse:
    if not settings.api_enabled:
        return _fehler(404, 'not_found', 'API ausgeschaltet')
    art, _, token = (request.headers.get('authorization') or '').partition(' ')
    if art.lower() != 'bearer' or not token.strip():
        return _fehler(401, 'missing_token', 'Bearer-Token fehlt')
    q = request.query_params
    relation = q.get('relation') or 'mine'
    status = q.get('status') or 'open'
    limit = _zahl(q.get('limit'))
    if relation not in RELATIONEN:
        return _fehler(400, 'invalid_relation', f'relation muss eines von {", ".join(RELATIONEN)} sein')
    if status not in STATI:
        return _fehler(400, 'invalid_status', 'status muss open sein')
    if limit is None:
        return _fehler(400, 'invalid_limit', f'limit muss zwischen {LIMIT_MIN} und {LIMIT_MAX} liegen')
    try:
        p = person_zum_token(token.strip())
    except TokenFehler as e:
        return _fehler(e.status, e.code, e.text)
    return JSONResponse(issues_payload(p, relation, status, limit), headers=KEIN_CACHE)


app.add_api_route('/api/v1/me/issues', meine_meldungen, methods=['GET'])
