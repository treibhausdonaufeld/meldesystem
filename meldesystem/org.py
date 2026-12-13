"""Organisationsstruktur aus der externen API von log.treibhausdonaufeld.at (Nextcloud-Bot).

GET /api/v1/members  -> alle Mitglieder mit Top-Nummer, Gruppen und Rolle (coordination, delegate, member)
GET /api/v1/groups   -> alle Gruppen mit Obergruppe und Mitgliedern

Daraus entstehen:
  - Personen: id = Nextcloud-Benutzername, Name, authentik-Name (für die Anmeldung), Top-Nummer
  - Gruppen mit Obergruppe und Mitgliedschaften samt Rolle; Hausmeisterei = Gruppe aus HAUSMEISTEREI_GROUPS oder deren Untergruppe
  - Ansprechperson einer Gruppe: Koordination, sonst Delegierte (von Hand gesetzte Ansprechpersonen haben Vorrang)
  - Matrix-Kanal einer Gruppe (Feld matrix_room, z. B. #rt-bewegung:treibhausdonaufeld.at); fehlt er, wird er aus dem
    Gruppennamen abgeleitet (MATRIX_GROUP_ROOM_TEMPLATE)

GET /api/v1/rooms    -> alle Räume mit Stockwerk: Tops (kind=private) mit Bewohner*innen, Gemeinschaftsräume
                        (kind=community) mit den Gruppen, die den Raum auf ihrer Seite nennen, samt Koordination

Räume: Gemeinschaftsräume kommen nur aus der API oder werden von Hand angelegt; es gibt keine fest eingebauten mehr
(Räume, die die API nicht mehr liefert, werden ausgeblendet; von Hand angelegte bleiben immer). Tops landen in eigenen Tabellen; ihre Bewohner*innen bekommen die
Top-Nummer, damit sie die Meldungen ihrer Wohnung sehen. Wohnung, Balkon und Sonstiges bleiben als Orte zum Melden.

Zuständige Gruppe(n) je Raum, mit absteigendem Vorrang:
  1. von Hand unter „Räume“ gesetzt (wird nie überschrieben)
  2. GET /api/v1/rooms (alle genannten Gruppen; die erste ist maßgeblich für Ansprechperson und HV-Emails)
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


def mitglieder_filter(c: httpx.Client, alle: list[dict]) -> set[str] | None:
    """Benutzernamen der Mitglieder (authentik-Gruppe PUTZ_MITGLIEDER_GRUPPE) für den Putz-Pool:
    GET /api/v1/members?authentik_group=Mitglieder. Liefert die API den Filter nicht (Fehler oder ungefiltert), None."""
    if not settings.putz_mitglieder_gruppe:
        return None
    try:
        r = c.get('/api/v1/members', params={'authentik_group': settings.putz_mitglieder_gruppe})
        if r.status_code != 200:
            log.warning('Mitglieder-Filter nicht abrufbar: HTTP %s', r.status_code)
            return None
        namen = {(m.get('username') or '').strip() for m in r.json().get('members', [])} - {''}
    except (httpx.HTTPError, ValueError) as e:
        log.warning('Mitglieder-Filter nicht abrufbar: %s', e)
        return None
    if alle and len(namen) >= len(alle) and len(alle) > 1:
        log.warning('Mitglieder-Filter authentik_group=%s scheint ungefiltert zu sein – Putz-Pool bleibt unverändert', settings.putz_mitglieder_gruppe)
        return None
    return namen


def abrufen(client: httpx.Client | None = None) -> tuple[list[dict], list[dict], list[dict] | None]:
    c = client or _client()
    mitglieder = c.get('/api/v1/members')
    mitglieder.raise_for_status()
    gruppen = c.get('/api/v1/groups')
    gruppen.raise_for_status()
    raeume = None
    try:
        r = c.get('/api/v1/rooms', params={'kind': 'all'})
        if r.status_code == 200:
            daten = r.json()
            raeume = daten.get('rooms', []) if isinstance(daten, dict) else daten
        else:
            log.warning('Räume nicht abrufbar: HTTP %s', r.status_code)
    except (httpx.HTTPError, ValueError) as e:
        log.warning('Räume nicht abrufbar: %s', e)
    return mitglieder.json().get('members', []), gruppen.json().get('groups', []), raeume


SYMBOLE = [(r'wasch', '🧺'), (r'küche|kochen', '🍳'), (r'sauna', '🧖'), (r'werkstatt', '🔧'), (r'fahrrad|rad', '🚲'), (r'garten|grün', '🌻'),
           (r'außen|hof|terrasse|dach', '🌳'), (r'saal|multifunktion|veranstaltung', '🎪'), (r'gäste', '🛏️'), (r'bibliothek|lese', '📚'),
           (r'jugend', '🎧'), (r'spiel|kinder', '🧸'), (r'lager|einlagerung|keller|abstell', '📦'), (r'food|speis', '🥕'), (r'bewegung|yoga|sport', '🤸'),
           (r'ruhe', '🛋️'), (r'stiege|treppe', '🪜'), (r'gang|flur|eingang|tür', '🚪'), (r'büro|arbeit|cowork', '💻'), (r'musik|probe', '🎵'),
           (r'galerie', '🖼️'), (r'viertel', '🏘️'), (r'müll', '🗑️')]


def symbol(name: str) -> str:
    n = name.lower()
    return next((s for muster, s in SYMBOLE if re.search(muster, n)), '📍')


def stockwerk(floor: int | None) -> str:
    if floor is None:
        return 'Sonstige Orte'
    if floor < 0:
        return 'Keller' if floor == -1 else f'{-floor}. Untergeschoss'
    return 'Erdgeschoss' if floor == 0 else f'{floor}. Stock'


def _gruppen_aus_raum(eintrag: dict) -> list[str]:
    aus = []
    for g in eintrag.get('groups') or []:
        n = g.get('name') if isinstance(g, dict) else g
        if n and n not in aus:
            aus.append(n)
    return aus


def auto_gruppe(raum: str, gruppen: list[str]) -> str | None:
    muster = re.compile(rf'(?<!\w){re.escape(raum)}(?!\w)', re.I)
    treffer = [g for g in gruppen if muster.search(g)]
    # die kürzeste passende Gruppe ist meist die spezifischste („Raumteam Werkstatt“ statt „AG Werkstatt und Lager“)
    return min(treffer, key=len) if treffer else None


def raeume_uebernehmen(api_raeume: list[dict]) -> dict:
    """Legt Gemeinschaftsräume und Tops aus der API an, ordnet Bewohner*innen ihrem Top zu."""
    db = get_db()
    gemeinschaft = [r for r in api_raeume if r.get('kind') != 'private' and (r.get('name') or '').strip()]
    tops = [r for r in api_raeume if r.get('kind') == 'private' and str(r.get('name') or '').strip()]
    with db.tx():
        for r in gemeinschaft:
            name, floor = r['name'].strip(), r.get('floor')
            alt = db.one('SELECT * FROM rooms WHERE name=?', (name,))
            # eine Gruppe, die die API nennt, aber /groups nicht kennt (z. B. ohne Mitglieder), trotzdem anlegen
            for g in r.get('groups') or []:
                if isinstance(g, dict) and g.get('name'):
                    db.x('INSERT INTO groups(name,parent,active) VALUES(?,NULL,1) ON CONFLICT(name) DO UPDATE SET active=1', (g['name'],))
            if alt:
                db.x("UPDATE rooms SET floor=?, label=?, active=1, source=CASE WHEN source='manual' THEN 'manual' ELSE 'org' END, "
                     "area=CASE WHEN source='manual' THEN area ELSE ? END WHERE name=?", (floor, r.get('label') or name, stockwerk(floor), name))
            else:
                db.x("INSERT INTO rooms(name,icon,kind,area,sort,floor,label,source) VALUES(?,?,'common',?,?,?,?,'org')",
                     (name, symbol(name), stockwerk(floor), 300 + (floor or 0), floor, r.get('label') or name))
        # Gemeinschaftsräume gibt es nur aus der API oder von Hand: was die API nicht mehr liefert, wird ausgeblendet
        # (alte Meldungen behalten ihren Ort); von Hand angelegte Räume bleiben immer
        namen = [r['name'].strip() for r in gemeinschaft] or ['']
        db.x(f"UPDATE rooms SET active=0 WHERE kind='common' AND source IN ('org','seed') AND name NOT IN ({','.join('?' * len(namen))})", namen)
        if tops:
            db.x('UPDATE tops SET active=0')
            db.x('DELETE FROM top_residents')
            for r in tops:
                top = str(r['name']).strip()
                db.x('INSERT INTO tops(name,label,floor,active) VALUES(?,?,?,1) ON CONFLICT(name) DO UPDATE SET label=excluded.label, floor=excluded.floor, active=1',
                     (top, r.get('label') or f'Top {top}', r.get('floor')))
                for b in r.get('residents') or []:
                    uid = (b.get('username') or '').strip()
                    if uid and store.person(uid):
                        db.x('INSERT OR IGNORE INTO top_residents(top,person_id) VALUES(?,?)', (top, uid))
                        store.person_aendern(uid, top=top)
    return {'gemeinschaftsraeume': len(gemeinschaft), 'tops': len(tops)}


def raeume_zuordnen(api_raeume: list[dict] | None = None) -> int:
    """Setzt die zuständige(n) Gruppe(n) je Raum nach Vorrang. Gibt die Zahl geänderter Räume zurück."""
    db = get_db()
    aktive = [g['name'] for g in db.q('SELECT name FROM groups WHERE active=1')]
    vorhanden = set(aktive)
    if api_raeume is not None:
        api = {(r.get('name') or '').strip(): _gruppen_aus_raum(r) for r in api_raeume if r.get('kind') != 'private'}
        store.kv_set('org_raum_gruppen', api)
    else:  # ohne frischen Abruf gilt der letzte Stand der API (z. B. wenn eine Zuordnung von Hand zurückgesetzt wird)
        api = store.kv_get('org_raum_gruppen') or {}
    n = 0
    with db.tx():
        for raum in db.q("SELECT name, group_name, group_source FROM rooms WHERE kind<>'top'"):
            if raum['group_source'] == 'manual' and raum['group_name'] in vorhanden:
                continue
            org = [g for g in api.get(raum['name'], []) if g in vorhanden]
            kandidaten = [('config', settings.room_groups.get(raum['name'])),
                          ('auto', auto_gruppe(raum['name'], aktive) if raum['name'] != 'Sonstiges' else None)]
            if org:
                quelle, alle = 'org', org
            else:
                quelle, g = next(((q, g) for q, g in kandidaten if g and g in vorhanden), ('', None))
                alle = [g] if g else []
            vorher = [r['group_name'] for r in db.q('SELECT group_name FROM room_groups WHERE room=? ORDER BY rowid', (raum['name'],))]
            erste = alle[0] if alle else None
            if erste != raum['group_name'] or quelle != (raum['group_source'] or '') or vorher != alle:
                db.x('UPDATE rooms SET group_name=?, group_source=? WHERE name=?', (erste, quelle, raum['name']))
                db.x('DELETE FROM room_groups WHERE room=?', (raum['name'],))
                for g in alle:
                    db.x('INSERT OR IGNORE INTO room_groups(room,group_name,source) VALUES(?,?,?)', (raum['name'], g, quelle))
                n += 1
    return n


def mitglieder_markieren(namen: set[str] | None) -> int:
    """persons.member_kind='mitglied' für alle Mitglieder laut Filter, '' für alle anderen. None = nichts ändern."""
    if namen is None:
        return -1
    db = get_db()
    with db.tx():
        db.x("UPDATE persons SET member_kind='' WHERE member_kind='mitglied'")
        for uid in namen:
            db.x("UPDATE persons SET member_kind='mitglied' WHERE id=?", (uid,))
    return len(namen)


def uebernehmen(mitglieder: list[dict], gruppen: list[dict], api_raeume: list[dict] | None = None) -> dict:
    db = get_db()
    eltern: dict[str, str | None] = {g['name']: g.get('parent_group') for g in gruppen}
    kanaele = {g['name']: str(g.get('matrix_room') or '').strip() for g in gruppen}
    for m in mitglieder:
        for g in m.get('groups', []):
            eltern.setdefault(g['name'], g.get('parent_group'))
    n_neu = 0
    with db.tx():
        db.x('UPDATE groups SET active=0')
        for name in eltern:
            db.x('INSERT INTO groups(name,parent,active) VALUES(?,NULL,1) ON CONFLICT(name) DO UPDATE SET active=1', (name,))
        for name, parent in eltern.items():  # zweiter Durchgang, damit jede Obergruppe schon existiert
            db.x('UPDATE groups SET parent=?, matrix_room=? WHERE name=?', (parent if parent in eltern else None, kanaele.get(name, ''), name))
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
        api_stand = raeume_uebernehmen(api_raeume) if api_raeume is not None else {}
        geaendert = raeume_zuordnen(api_raeume)
        store.kv_set('org_stand', {'mitglieder': len(gesehen), 'neu': n_neu, 'gruppen': len(eltern), 'raeume_geaendert': geaendert,
                                   'raum_api': api_raeume is not None, **api_stand, 'zeit': jetzt()})
        store.bump()
    log.info('Organisation: %d Mitglieder (%d neu), %d Gruppen, %d Raumzuordnungen geändert', len(gesehen), n_neu, len(eltern), geaendert)
    return {'mitglieder': len(gesehen), 'neu': n_neu, 'gruppen': len(eltern), 'raeume': geaendert, **api_stand}


def synchronisieren() -> dict | None:
    if not settings.org_api_url:
        raeume_zuordnen()  # ROOM_GROUPS gilt auch ohne API
        return None
    c = _client()
    mitglieder, gruppen, raeume = abrufen(c)
    stand = uebernehmen(mitglieder, gruppen, raeume)
    stand['putz_pool'] = mitglieder_markieren(mitglieder_filter(c, mitglieder))
    return stand


def schleife(stop) -> None:
    while not stop.is_set():
        try:
            synchronisieren()
        except Exception:
            log.exception('Organisationsdaten nicht abrufbar')
        stop.wait(max(5, settings.org_sync_minutes) * 60)
