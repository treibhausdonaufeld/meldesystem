"""Organisationsstruktur aus der externen API von log.treibhausdonaufeld.at (Nextcloud-Bot).

GET /api/v1/members  -> alle Mitglieder mit Top-Nummer, Gruppen und Rolle (coordination, delegate, member)
GET /api/v1/groups   -> alle Gruppen mit Obergruppe und Mitgliedern

Daraus entstehen:
  - Personen: id = Nextcloud-Benutzername, Name, authentik-Name (für die Anmeldung), Top-Nummer
  - Gruppen mit Obergruppe und Mitgliedschaften samt Rolle; Hausmeisterei = Gruppe aus HAUSMEISTEREI_GROUPS oder deren Untergruppe
  - Ansprechperson einer Gruppe: Koordination, sonst Delegierte (von Hand gesetzte Ansprechpersonen haben Vorrang)

Räume und zuständige Gruppen: Die API hat (Stand der Spezifikation) keinen Endpunkt für Räume. Die Zuordnung
Raum -> Gruppe entsteht deshalb, mit absteigendem Vorrang, aus
  1. der Hausmeisterei (unter „Räume“ von Hand gesetzt, wird nie überschrieben)
  2. GET /api/v1/rooms, falls die API ihn künftig anbietet (wird ausprobiert, 404 wird ignoriert)
  3. ROOM_GROUPS (JSON: {"Werkstatt": "Werkstatt-Team"})
  4. automatisch: eine Gruppe, deren Name den Raumnamen enthält („Raumteam Werkstatt“ -> Werkstatt)

Was die Leute selbst eingetragen haben (Telefon, Email), bleibt erhalten. Wer nicht mehr Mitglied ist, bleibt für
alte Meldungen erhalten, wird aber inaktiv."""
import logging
import re

import httpx

from . import store
from .config import settings
from .db import get_db
from .domain import jetzt

log = logging.getLogger('meldesystem.org')
VORRANG = {'manual': 4, 'org': 3, 'config': 2, 'auto': 1, '': 0, None: 0}


def _client() -> httpx.Client:
    headers = {'Accept': 'application/json'}
    if settings.org_api_token:
        headers['Authorization'] = f'Bearer {settings.org_api_token}'
    return httpx.Client(base_url=settings.org_api_url, timeout=30, headers=headers)


def abrufen(client: httpx.Client | None = None) -> tuple[list[dict], list[dict], list[dict] | None]:
    c = client or _client()
    mitglieder = c.get('/api/v1/members')
    mitglieder.raise_for_status()
    gruppen = c.get('/api/v1/groups')
    gruppen.raise_for_status()
    raeume = None
    try:
        r = c.get('/api/v1/rooms')
        if r.status_code == 200:
            daten = r.json()
            raeume = daten.get('rooms', []) if isinstance(daten, dict) else daten
    except (httpx.HTTPError, ValueError):
        raeume = None
    return mitglieder.json().get('members', []), gruppen.json().get('groups', []), raeume


def _raum_gruppe(eintrag: dict) -> str | None:
    """Tolerant gegenüber der Form eines künftigen Raum-Endpunkts."""
    g = eintrag.get('group') or eintrag.get('responsible_group') or eintrag.get('group_name')
    if isinstance(g, dict):
        g = g.get('name')
    return g or None


def auto_gruppe(raum: str, gruppen: list[str]) -> str | None:
    muster = re.compile(rf'(?<!\w){re.escape(raum)}(?!\w)', re.I)
    treffer = [g for g in gruppen if muster.search(g)]
    # die kürzeste passende Gruppe ist meist die spezifischste („Raumteam Werkstatt“ statt „AG Werkstatt und Lager“)
    return min(treffer, key=len) if treffer else None


def raeume_zuordnen(api_raeume: list[dict] | None = None) -> int:
    """Setzt die zuständige Gruppe je Raum nach Vorrang. Gibt die Zahl geänderter Räume zurück."""
    db = get_db()
    aktive = [g['name'] for g in db.q('SELECT name FROM groups WHERE active=1')]
    vorhanden = set(aktive)
    n = 0
    with db.tx():
        for r in api_raeume or []:
            name = (r.get('name') or '').strip()
            if name:
                db.x("INSERT OR IGNORE INTO rooms(name,icon,kind,area,sort) VALUES(?,?,?,?,400)",
                     (name, r.get('icon') or '📍', r.get('kind') or 'common', r.get('area') or 'Sonstige Orte'))
        api = {(r.get('name') or '').strip(): _raum_gruppe(r) for r in api_raeume or []}
        for raum in db.q('SELECT name, group_name, group_source FROM rooms'):
            kandidaten = [('org', api.get(raum['name'])), ('config', settings.room_groups.get(raum['name'])),
                          ('auto', auto_gruppe(raum['name'], aktive) if raum['name'] not in ('Wohnung', 'Balkon', 'Sonstiges') else None)]
            neu = next(((q, g) for q, g in kandidaten if g and g in vorhanden), (None, None))
            if raum['group_source'] == 'manual' and raum['group_name'] in vorhanden:
                continue
            if neu[1] != raum['group_name'] or (neu[0] or '') != (raum['group_source'] or ''):
                db.x('UPDATE rooms SET group_name=?, group_source=? WHERE name=?', (neu[1], neu[0] or '', raum['name']))
                n += 1
    return n


def uebernehmen(mitglieder: list[dict], gruppen: list[dict], api_raeume: list[dict] | None = None) -> dict:
    db = get_db()
    eltern: dict[str, str | None] = {g['name']: g.get('parent_group') for g in gruppen}
    for m in mitglieder:
        for g in m.get('groups', []):
            eltern.setdefault(g['name'], g.get('parent_group'))
    n_neu = 0
    with db.tx():
        db.x('UPDATE groups SET active=0')
        for name in eltern:
            db.x('INSERT INTO groups(name,parent,active) VALUES(?,NULL,1) ON CONFLICT(name) DO UPDATE SET active=1', (name,))
        for name, parent in eltern.items():  # zweiter Durchgang, damit jede Obergruppe schon existiert
            db.x('UPDATE groups SET parent=? WHERE name=?', (parent if parent in eltern else None, name))
        gesehen = set()
        for mg in mitglieder:
            uid = (mg.get('username') or '').strip()
            if not uid:
                continue
            gesehen.add(uid)
            alt = store.person(uid)
            authentik = mg.get('authentik_username') or (alt or {}).get('authentik', '')
            felder = {'name': mg.get('displayname') or uid, 'authentik': authentik, 'top': str(mg.get('top') or (alt or {}).get('top', '') or '').strip(),
                      'active': 1, 'source': 'org'}
            if not alt:
                n_neu += 1
                store.person_anlegen({'id': uid, **felder,
                                      'email': settings.email_template.format(username=uid) if settings.email_template else '',
                                      'matrix': settings.matrix_user_template.format(username=authentik or uid) if settings.matrix_user_template else ''})
            else:
                if not alt['matrix'] and settings.matrix_user_template:
                    felder['matrix'] = settings.matrix_user_template.format(username=authentik or uid)
                if not alt['email'] and settings.email_template:
                    felder['email'] = settings.email_template.format(username=uid)
                store.person_aendern(uid, **felder)
            db.x('DELETE FROM memberships WHERE person_id=?', (uid,))
            for g in mg.get('groups', []):
                db.x('INSERT OR REPLACE INTO memberships(person_id,group_name,role) VALUES(?,?,?)', (uid, g['name'], g.get('role') or 'member'))
        for p in db.q("SELECT id FROM persons WHERE source='org' AND active=1"):
            if p['id'] not in gesehen:
                store.person_aendern(p['id'], active=0, hm_claim=0)
                db.x('DELETE FROM memberships WHERE person_id=?', (p['id'],))
        geaendert = raeume_zuordnen(api_raeume)
        store.kv_set('org_stand', {'mitglieder': len(gesehen), 'neu': n_neu, 'gruppen': len(eltern), 'raeume_geaendert': geaendert,
                                   'raum_api': api_raeume is not None, 'zeit': jetzt()})
        store.bump()
    log.info('Organisation: %d Mitglieder (%d neu), %d Gruppen, %d Raumzuordnungen geändert', len(gesehen), n_neu, len(eltern), geaendert)
    return {'mitglieder': len(gesehen), 'neu': n_neu, 'gruppen': len(eltern), 'raeume': geaendert}


def synchronisieren() -> dict | None:
    if not settings.org_api_url:
        raeume_zuordnen()  # ROOM_GROUPS gilt auch ohne API
        return None
    return uebernehmen(*abrufen())


def schleife(stop) -> None:
    while not stop.is_set():
        try:
            synchronisieren()
        except Exception:
            log.exception('Organisationsdaten nicht abrufbar')
        stop.wait(max(5, settings.org_sync_minutes) * 60)
