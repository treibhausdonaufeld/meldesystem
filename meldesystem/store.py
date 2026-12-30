"""Fachlogik: Personen, Räume, Meldungen, Verlauf, Emails und Nachrichten.

Alles, was die Oberfläche, der Matrix-Bot und der Email-Eingang tun, läuft über diese Funktionen.
Jede Änderung erhöht die Versionsnummer, damit offene Seiten sich aktualisieren."""
import re
import uuid
from datetime import datetime
from email.utils import parseaddr
from pathlib import Path
from typing import Iterable

from . import texts
from .config import settings
from .db import dateien_ordner, datei_unterordner, get_db
from .domain import (DRINGLICHKEIT, ERFOLG_TAGE, GW_ERINNERN_AB, NUR_MELDEN, STATUS, TAG, TICKET_RE, anzeigename, gewerk_vorschlag, hv_nummer, hv_nummer_treffer, jetzt,
                     reihe, ticket_nr, vorname)


def neue_id(prefix: str) -> str:
    return prefix + uuid.uuid4().hex[:12]


# ---------- Version (für die Aktualisierung offener Seiten) ----------
def version() -> int:
    return int(kv_get('version', 0))


def bump() -> None:
    db = get_db()
    db.x("INSERT INTO kv(key,value) VALUES('version','1') ON CONFLICT(key) DO UPDATE SET value=CAST(value AS INTEGER)+1")


def kv_get(key: str, default=None):
    import json
    r = get_db().one('SELECT value FROM kv WHERE key=?', (key,))
    return json.loads(r['value']) if r else default


def kv_set(key: str, value) -> None:
    import json
    get_db().x('INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (key, json.dumps(value, ensure_ascii=False)))


def einstellungen() -> dict:
    e = kv_get('einstellungen') or {}
    return {'hvName': e.get('hvName') or settings.hv_name, 'hvEmail': e.get('hvEmail') or settings.hv_email, 'absender': settings.mail_from}


# ---------- Personen und Gruppen ----------
def person(pid: str | None) -> dict | None:
    return get_db().one('SELECT * FROM persons WHERE id=?', (pid,)) if pid else None


def personen(nur_aktive: bool = True) -> list[dict]:
    return get_db().q(f'SELECT * FROM persons {"WHERE active=1" if nur_aktive else ""} ORDER BY name COLLATE NOCASE')


def mitglieder() -> list[dict]:
    """Personen aus dem Haus (ohne externe Absender), z. B. für Auswahllisten."""
    return get_db().q("SELECT * FROM persons WHERE active=1 AND source IN ('org','login','example') ORDER BY name COLLATE NOCASE")


def person_nach_email(addr: str) -> dict | None:
    a = (addr or '').strip().lower()
    return get_db().one("SELECT * FROM persons WHERE lower(email)=? AND email<>'' ORDER BY active DESC", (a,)) if a else None


def person_nach_matrix(mxid: str) -> dict | None:
    return get_db().one("SELECT * FROM persons WHERE matrix=? AND matrix<>'' ORDER BY active DESC", (mxid,)) if mxid else None


def person_nach_name(name: str) -> dict | None:
    n = (name or '').strip().lower()
    return get_db().one('SELECT * FROM persons WHERE lower(name)=? ORDER BY active DESC', (n,)) if n else None


def person_anlegen(p: dict) -> dict:
    felder = {'id': p['id'], 'name': anzeigename(p.get('name'), p['id']), 'authentik': p.get('authentik', ''), 'email': p.get('email', ''),
              'phone': p.get('phone', ''), 'matrix': p.get('matrix', ''), 'top': str(p.get('top', '') or ''), 'source': p.get('source', 'org'),
              'active': int(p.get('active', 1)), 'hm_claim': int(p.get('hm_claim', 0)), 'created': jetzt()}
    get_db().x(f'INSERT OR IGNORE INTO persons({",".join(felder)}) VALUES({",".join("?" * len(felder))})', list(felder.values()))
    return person(p['id'])


def person_aendern(pid: str, **felder) -> None:
    if felder:
        get_db().x(f'UPDATE persons SET {",".join(f"{k}=?" for k in felder)} WHERE id=?', [*felder.values(), pid])


def _vorfahren(gruppe: str) -> list[str]:
    kette, n = [], gruppe
    while n and n not in kette:
        kette.append(n)
        n = get_db().wert('SELECT parent FROM groups WHERE name=?', (n,))
    return kette


def gruppen_von(pid: str) -> list[dict]:
    return get_db().q('SELECT m.group_name AS name, m.role, g.parent FROM memberships m JOIN groups g ON g.name=m.group_name WHERE m.person_id=? AND g.active=1 ORDER BY m.group_name', (pid,))


def ist_hm(p: dict | None) -> bool:
    if not p or not p.get('active', 1):
        return False
    if p.get('hm_claim'):
        return True
    ziel = set(settings.hausmeisterei_groups)
    return any(ziel & set(_vorfahren(g['name'])) for g in gruppen_von(p['id']))


def hausmeisterei() -> list[dict]:
    return [p for p in mitglieder() if ist_hm(p)]


def gruppen() -> list[dict]:
    return get_db().q('SELECT * FROM groups WHERE active=1 ORDER BY name COLLATE NOCASE')


# ---------- Räume und Zuständigkeit ----------
def raeume(nur_aktive: bool = True) -> list[dict]:
    return get_db().q(f'SELECT * FROM rooms {"WHERE active=1" if nur_aktive else ""} ORDER BY sort, name')


def raum(name: str) -> dict:
    return get_db().one('SELECT * FROM rooms WHERE name=?', (name,)) or {'name': name, 'icon': '📍', 'kind': 'other', 'area': 'Sonstige Orte', 'group_name': None}


def raum_icon(name: str) -> str:
    return raum(name)['icon']


def ist_top_ort(name: str) -> bool:
    return raum(name)['kind'] == 'top'


def gruppen_kontakt(gruppe: str | None) -> dict | None:
    """Ansprechperson einer Gruppe: von Hand gesetzt (oder deren Vertretung), sonst Koordination, sonst Delegierte."""
    if not gruppe:
        return None
    gc = get_db().one('SELECT * FROM group_contacts WHERE group_name=?', (gruppe,))
    if gc:
        pid = gc['deputy_id'] if gc['deputy_active'] and gc['deputy_id'] else gc['person_id']
        p = person(pid) or person(gc['deputy_id'])
        if p and p['active']:
            return p
    for rolle in ('coordination', 'delegate'):
        r = get_db().one('SELECT p.* FROM memberships m JOIN persons p ON p.id=m.person_id WHERE m.group_name=? AND m.role=? AND p.active=1 ORDER BY p.name', (gruppe, rolle))
        if r:
            return r
    return None


def kontakt_stand(gruppe: str) -> dict:
    gc = get_db().one('SELECT * FROM group_contacts WHERE group_name=?', (gruppe,)) or {}
    rollen = get_db().q('SELECT m.person_id, m.role, p.name FROM memberships m JOIN persons p ON p.id=m.person_id WHERE m.group_name=? AND p.active=1 ORDER BY m.role, p.name', (gruppe,))
    return {'person_id': gc.get('person_id'), 'deputy_id': gc.get('deputy_id'), 'deputy_active': bool(gc.get('deputy_active')), 'manuell': bool(gc), 'rollen': rollen}


def kontakt_setzen(gruppe: str, person_id: str | None, deputy_id: str | None, deputy_active: bool) -> None:
    with get_db().tx():
        if not person_id and not deputy_id:
            get_db().x('DELETE FROM group_contacts WHERE group_name=?', (gruppe,))
        else:
            get_db().x('INSERT INTO group_contacts(group_name,person_id,deputy_id,deputy_active) VALUES(?,?,?,?) ON CONFLICT(group_name) DO UPDATE SET '
                       'person_id=excluded.person_id, deputy_id=excluded.deputy_id, deputy_active=excluded.deputy_active', (gruppe, person_id, deputy_id, int(deputy_active)))
        bump()


def raum_gruppe_setzen(name: str, gruppe: str | None) -> None:
    """Von Hand: eine Gruppe ist zuständig (hat Vorrang vor der API). Ohne Gruppe greift beim nächsten Abgleich wieder die API."""
    with get_db().tx():
        get_db().x("UPDATE rooms SET group_name=?, group_source=? WHERE name=?", (gruppe or None, 'manual' if gruppe else '', name))
        get_db().x('DELETE FROM room_groups WHERE room=?', (name,))
        if gruppe:
            get_db().x("INSERT INTO room_groups(room,group_name,source) VALUES(?,?,'manual')", (name, gruppe))
        bump()
    if not gruppe:
        from . import org
        org.raeume_zuordnen()


def raum_gruppen(name: str) -> list[str]:
    """Alle zuständigen Gruppen eines Raums; die erste ist maßgeblich (Ansprechperson, HV-Emails)."""
    r = raum(name)
    alle = [x['group_name'] for x in get_db().q('SELECT group_name FROM room_groups WHERE room=? ORDER BY rowid', (name,))]
    erste = r.get('group_name')
    return ([erste] if erste else []) + [g for g in alle if g != erste]


_UMLAUTE = str.maketrans({'ä': 'ae', 'ö': 'oe', 'ü': 'ue', 'ß': 'ss'})


def matrix_kanalname(gruppe: str) -> str:
    """Gruppenname als Teil eines Matrix-Raum-Alias: klein, Leer- und ungültige Zeichen werden zu „-“."""
    return re.sub(r'[^a-z0-9._=]+', '-', gruppe.lower().translate(_UMLAUTE)).strip('-')


def gruppen_matrix_raum(gruppe: str | None) -> str:
    """Matrix-Kanal einer Gruppe: aus der Organisations-API, sonst aus dem Gruppennamen (MATRIX_GROUP_ROOM_TEMPLATE)."""
    if not gruppe:
        return ''
    kanal = get_db().wert('SELECT matrix_room FROM groups WHERE name=?', (gruppe,))
    if kanal:
        return kanal
    name = matrix_kanalname(gruppe)
    return settings.matrix_group_room_template.format(name=name) if name and settings.matrix_group_room_template else ''


def raum_kontakte(name: str) -> list[tuple[str, dict]]:
    """(Gruppe, Ansprechperson) für alle zuständigen Gruppen eines Raums, ohne doppelte Personen."""
    aus, schon = [], set()
    for g in raum_gruppen(name):
        k = gruppen_kontakt(g)
        if k and k['id'] not in schon:
            schon.add(k['id'])
            aus.append((g, k))
    return aus


# ---------- Tops (Wohnungen) aus der Organisations-API ----------
def tops() -> list[dict]:
    ts = get_db().q('SELECT * FROM tops WHERE active=1')
    bewohner: dict[str, list[str]] = {}
    for r in get_db().q('SELECT tr.top, p.name FROM top_residents tr JOIN persons p ON p.id=tr.person_id WHERE p.active=1 ORDER BY p.name COLLATE NOCASE'):
        bewohner.setdefault(r['top'], []).append(r['name'])
    for t in ts:
        t['bewohner'] = bewohner.get(t['name'], [])
    return sorted(ts, key=lambda t: (int(t['name']) if t['name'].isdigit() else 10**6, t['name']))


def top_bewohner(top: str) -> list[dict]:
    return get_db().q('SELECT p.* FROM top_residents tr JOIN persons p ON p.id=tr.person_id WHERE tr.top=? AND p.active=1 ORDER BY p.name', (top,))


def raum_anlegen(name: str, icon: str = '📍', bereich: str = 'Sonstige Orte', art: str = 'common') -> None:
    with get_db().tx():
        get_db().x("INSERT OR IGNORE INTO rooms(name,icon,kind,area,sort,label,source) VALUES(?,?,?,?,500,?,'manual')",
                   (name.strip(), icon or '📍', art, bereich, name.strip()))
        bump()


def kontakt_gruppen(pid: str) -> list[str]:
    """Gruppen, für die eine Person Ansprechperson (oder Vertretung) ist."""
    hand = {r['group_name'] for r in get_db().q('SELECT group_name FROM group_contacts WHERE person_id=? OR deputy_id=?', (pid, pid))}
    rolle = {r['group_name'] for r in get_db().q("SELECT group_name FROM memberships WHERE person_id=? AND role IN ('coordination','delegate') "
                                                  'AND group_name NOT IN (SELECT group_name FROM group_contacts)', (pid,))}
    return sorted(hand | rolle)


def raeume_von(pid: str) -> list[str]:
    gr = kontakt_gruppen(pid)
    if not gr:
        return []
    return [r['room'] for r in get_db().q(f'SELECT DISTINCT room FROM room_groups WHERE group_name IN ({",".join("?" * len(gr))})', gr)]


def raum_kontakt(name: str) -> dict | None:
    return gruppen_kontakt(raum(name).get('group_name'))


# ---------- Meldungen ----------
def meldung(tid: str) -> dict | None:
    t = get_db().one('SELECT * FROM tickets WHERE id=?', (tid,))
    if t:
        t['mit'] = [r['person_id'] for r in get_db().q('SELECT person_id FROM ticket_people WHERE ticket_id=?', (tid,))]
        t['zusatz'] = [r['person_id'] for r in get_db().q('SELECT c.person_id FROM ticket_contacts c JOIN persons p ON p.id=c.person_id '
                                                          'WHERE c.ticket_id=? ORDER BY p.name COLLATE NOCASE', (tid,))]
        t['n_massnahmen'] = get_db().wert('SELECT COUNT(*) FROM measures WHERE ticket_id=?', (tid,), 0)
    return t


def echte_id(nr: str) -> str | None:
    """Ticketnummer aus einem Text: aktuelle Nummer oder eine ältere (vor der Umstellung auf Jahr-Monat-Nummer)."""
    if get_db().one('SELECT 1 FROM tickets WHERE id=?', (nr,)):
        return nr
    return get_db().wert('SELECT ticket_id FROM ticket_aliases WHERE old_id=?', (nr,))


def ids_im_text(text: str) -> list[str]:
    return [x for x in dict.fromkeys(echte_id(n) for n in TICKET_RE.findall(text or '')) if x]


def meldungen(where: str = '', args: Iterable = ()) -> list[dict]:
    ts = get_db().q(f'SELECT * FROM tickets {where} ORDER BY created DESC', list(args))
    mit: dict[str, list[str]] = {}
    for r in get_db().q('SELECT ticket_id, person_id FROM ticket_people'):
        mit.setdefault(r['ticket_id'], []).append(r['person_id'])
    zusatz: dict[str, list[str]] = {}
    for r in get_db().q('SELECT ticket_id, person_id FROM ticket_contacts'):
        zusatz.setdefault(r['ticket_id'], []).append(r['person_id'])
    massn = {r['ticket_id']: r['n'] for r in get_db().q('SELECT ticket_id, COUNT(*) AS n FROM measures GROUP BY ticket_id')}
    for t in ts:
        t['mit'] = mit.get(t['id'], [])
        t['zusatz'] = zusatz.get(t['id'], [])
        t['n_massnahmen'] = massn.get(t['id'], 0)
    return ts


# NEU = neu erstellt und noch von niemandem übernommen: nicht an die HV gemeldet, keine Ansprechperson eingetragen,
# keine Maßnahme „Hausmeister machen das“ (Beschluss Christian 13.12.2026). Öffnen allein nimmt die Marke nicht weg.
NEU_SQL = ("status='neu' AND reopened_at IS NULL AND NOT (alt_active=1 AND COALESCE(alt_name,'')<>'') "
           'AND NOT EXISTS (SELECT 1 FROM measures m WHERE m.ticket_id=tickets.id)')


def ist_neu(t: dict) -> bool:
    return (t['status'] == 'neu' and not t.get('reopened_at') and not (t.get('alt_active') and t.get('alt_name'))
            and not t.get('n_massnahmen'))


def wieder_geoeffnet(t: dict) -> bool:
    """Von der meldenden Person wieder geöffnet; die Marke bleibt, bis die Hausmeisterei wieder etwas tut."""
    return t['status'] != 'erledigt' and bool(t.get('reopened_at'))


def zahl_neu() -> int:
    return get_db().wert(f'SELECT COUNT(*) FROM tickets WHERE {NEU_SQL}', (), 0)


def zahl_wieder_geoeffnet() -> int:
    return get_db().wert("SELECT COUNT(*) FROM tickets WHERE reopened_at IS NOT NULL AND status<>'erledigt'", (), 0)


def nur_melden(t: dict) -> bool:
    """„Gar nicht, nur melden“: keine Nachfragen und keine Nachricht über geänderte Dringlichkeit; beim Abschluss durch die
    Hausmeisterei geht eine kurze Nachricht über Matrix an die meldende Person (ohne Matrix-Konto per Email)."""
    return (t.get('contact') or '') == NUR_MELDEN


def kontaktwege(t: dict) -> list[str]:
    if nur_melden(t):
        return ['matrix']
    return [k for k in (t.get('contact') or '').split(',') if k] or ['email']


def kontakt_text(kontakt: list[str] | None, ort: str) -> str:
    """Kontaktwege für tickets.contact. „Gar nicht, nur melden“ gilt nur außerhalb der Wohnung (nicht in Wohnung und Balkon)."""
    if NUR_MELDEN in (kontakt or []) and not ist_top_ort(ort or ''):
        return NUR_MELDEN
    return ','.join(k for k in (kontakt or []) if k in ('matrix', 'email'))


def melder(t: dict) -> dict:
    """Wer gemeldet hat; bei mehreren Mitgliedern eines Tops stehen alle Namen da."""
    alle = [p for p in (person(i) for i in [t['reporter_id'], *t.get('mit', [])]) if p]
    p = dict(alle[0]) if alle else {'id': t['reporter_id'], 'name': 'Unbekannt', 'email': '', 'phone': '', 'matrix': '', 'top': ''}
    p['vorname'] = vorname(p['name'])
    if len(alle) > 1:
        p['name'] = reihe([x['name'] for x in alle])
        p['vorname'] = reihe([vorname(x['name']) for x in alle])
    if t.get('reporter_name'):
        p['name'] = t['reporter_name']
        p['vorname'] = vorname(t['reporter_name'])
    if t.get('top'):
        p['top'] = t['top']
    return p


def gehoert_zu(t: dict, pid: str) -> bool:
    return t['reporter_id'] == pid or pid in t.get('mit', [])


def wohnt_mit(t: dict, p: dict) -> bool:
    """Mitwohnende im selben Top sehen Meldungen aus der Wohnung (nicht von Allgemeinflächen)."""
    return ist_top_ort(t['room']) and bool(p.get('top')) and p.get('top') == t.get('top')


def ist_zusatz(t: dict, pid: str) -> bool:
    """Zusätzliche Kontaktperson: beim Melden angegeben, bekommt alle Nachrichten mit und sieht die Meldung."""
    return pid in (t.get('zusatz') or [])


def zusatz_personen(t: dict) -> list[dict]:
    return [p for p in (person(i) for i in t.get('zusatz') or []) if p]


def ist_ansprech_person(t: dict, pid: str) -> bool:
    """Von der Hausmeisterei eingetragene Ansprechperson aus dem Haus: sieht die Meldung und bekommt alles mit wie zusätzliche Kontaktpersonen."""
    return bool(t.get('alt_active') and t.get('alt_person_id')) and t['alt_person_id'] == pid


def mitinformierte(t: dict) -> list[tuple[dict, str]]:
    """Wer Nachrichten der Hausmeisterei an die meldende Person mitbekommt (Person, Rolle): zusätzliche Kontaktpersonen,
    die eingetragene Ansprechperson und auf Allgemeinflächen die Ansprechpersonen der zuständigen Gruppen."""
    aus: list[tuple[dict, str]] = []
    schon = {t['reporter_id'], *t.get('mit', [])}

    def dazu(p: dict | None, rolle: str) -> None:
        if p and p.get('id') and p['id'] not in schon:
            schon.add(p['id'])
            aus.append((p, rolle))
    for z in zusatz_personen(t):
        dazu(z, 'zusätzliche Kontaktperson')
    if t.get('alt_active') and t.get('alt_person_id'):
        dazu(person(t['alt_person_id']), 'Ansprechperson')
    if not ist_top_ort(t['room']):
        for gruppe, k in raum_kontakte(t['room']):
            dazu(k, f'Ansprechperson {gruppe}')
    return aus


def zustaendig(t: dict, pid: str) -> bool:
    return bool(set(raum_gruppen(t['room'])) & set(kontakt_gruppen(pid)))


def sichtbar(t: dict, p: dict) -> bool:
    return (ist_hm(p) or gehoert_zu(t, p['id']) or wohnt_mit(t, p) or zustaendig(t, p['id']) or ist_zusatz(t, p['id'])
            or ist_ansprech_person(t, p['id']) or im_team(t, p['id']))


# ---------- Meldungen an meine Teams (Wunsch Christian 20.12.2026) ----------
def team_namen(pid: str) -> list[str]:
    """Alle Teams einer Person: Mitgliedschaften aus der Organisations-API und Gruppen, für die sie Ansprechperson ist."""
    return sorted({g['name'] for g in gruppen_von(pid)} | set(kontakt_gruppen(pid)), key=str.casefold)


def team_raeume(gruppe: str) -> list[str]:
    return [r['room'] for r in get_db().q('SELECT DISTINCT room FROM room_groups WHERE group_name=? ORDER BY room', (gruppe,))]


def teams_mit_raeumen(pid: str) -> list[str]:
    """Nur Teams, denen ein Raum zugeordnet ist, haben Meldungen."""
    return [g for g in team_namen(pid) if team_raeume(g)]


def im_team(t: dict, pid: str) -> bool:
    """Die Meldung betrifft einen Raum, für den ein Team der Person zuständig ist: alle Teammitglieder dürfen sie sehen."""
    return bool(set(raum_gruppen(t['room'])) & set(team_namen(pid)))


def meldungen_an_teams(p: dict) -> list[tuple[str, list[str], list[dict]]]:
    """Je Team: Name, Räume und Meldungen aus diesen Räumen. Gehört ein Raum mehreren Teams, steht die Meldung bei jedem."""
    alle = meldungen()
    aus = []
    for g in teams_mit_raeumen(p['id']):
        r = team_raeume(g)
        aus.append((g, r, [t for t in alle if t['room'] in r]))
    return aus


def meldungen_von(p: dict) -> list[dict]:
    return [t for t in meldungen() if gehoert_zu(t, p['id']) or wohnt_mit(t, p) or ist_zusatz(t, p['id']) or ist_ansprech_person(t, p['id'])]


def meldungen_im_bereich(p: dict) -> list[dict]:
    r = raeume_von(p['id'])
    return [t for t in meldungen() if t['room'] in r]


def bearbeitbar(t: dict) -> bool:
    """MieterInnen können bearbeiten, solange offen und nicht an die HV gemeldet."""
    return t['status'] != 'erledigt' and not t['hv_mail_sent']


def ansprech(t: dict) -> dict:
    """Ansprechperson für HV und Firmen: eine von der Hausmeisterei angegebene alternative Kontaktperson, sonst im Top
    die meldende Person, auf Allgemeinflächen die der zuständigen Gruppe."""
    if t.get('alt_active') and t.get('alt_name'):
        p = person(t.get('alt_person_id')) or {}
        return {**p, 'name': t['alt_name'], 'phone': t.get('alt_phone') or p.get('phone', ''), 'rolle': 'alternative Kontaktperson'}
    m = melder(t)
    if ist_top_ort(t['room']):
        return {**m, 'rolle': f'Top {m.get("top")}' if m.get('top') else 'hat gemeldet'}
    gruppe = raum(t['room']).get('group_name')
    k = gruppen_kontakt(gruppe)
    if k:
        return {**k, 'rolle': gruppe}
    if m.get('source') not in ('email', 'matrix') or not gruppe:
        if not gruppe:
            return {**m, 'rolle': 'hat gemeldet'}
    hm = hausmeisterei()
    return {**(hm[0] if hm else {'name': 'Hausmeisterei', 'phone': ''}), 'rolle': 'Hausmeisterei'}


def ansprech_text(t: dict) -> str:
    a = ansprech(t)
    return f'{a.get("name") or "Hausmeisterei"}{f" ({a["rolle"]})" if a.get("rolle") else ""}{f", Tel. {a["phone"]}" if a.get("phone") else ""}'


def _naechste_nummer(jahr: int) -> int:
    return int(get_db().wert('SELECT COALESCE(MAX(seq),0) FROM tickets WHERE year=?', (jahr,), 0)) + 1


def eintrag(tid: str, wer: str, art: str, text: str, dok: str | None = None, at: float | None = None,
            updated: float | None = None, zu: int | None = None) -> int:
    """Einen Verlaufseintrag anlegen. ``updated`` hält beim Altbestand-Import das historische Datum.
    ``zu``: Wer auf eine Aktion hin nur automatisch informiert wurde, steht als Unterpunkt im Rahmen dieser Aktion.
    Jede Aktion der Hausmeisterei beendet die Marke „Wieder geöffnet“."""
    db = get_db()
    eid = db.x('INSERT INTO events(ticket_id,at,who,kind,text,document_id,parent_id) VALUES(?,?,?,?,?,?,?)',
               (tid, at or jetzt(), wer, art, text, dok, zu)).lastrowid
    db.x('UPDATE tickets SET updated=? WHERE id=?', (updated or jetzt(), tid))
    if art == 'hm':
        db.x('UPDATE tickets SET reopened_at=NULL WHERE id=? AND reopened_at IS NOT NULL', (tid,))
    return eid


def letzter_eintrag(tid: str, enthaelt: str = '') -> int | None:
    """Letzter Haupteintrag im Verlauf (optional mit diesem Text), um eine spätere automatische Benachrichtigung darunter zu hängen."""
    return get_db().wert('SELECT id FROM events WHERE ticket_id=? AND parent_id IS NULL AND text LIKE ? ORDER BY at DESC, id DESC LIMIT 1',
                         (tid, f'%{enthaelt}%'))


def verlauf(tid: str) -> list[dict]:
    return get_db().q('SELECT * FROM events WHERE ticket_id=? ORDER BY at, id', (tid,))


def absender_arten(eintraege: list[dict]) -> list[str]:
    """Wer hinter jedem Verlaufseintrag steht, für die Farbe im Verlauf: hm, hv, gu, vorstand, mieter oder system.
    Bei Emails zählt der Absender (Adresse, Domain, Name), sonst die Art des Eintrags."""
    ids = [e['document_id'] for e in eintraege if e.get('document_id')]
    docs = {d['id']: d for d in get_db().q(f'SELECT id, sender FROM documents WHERE id IN ({",".join("?" * len(ids))})', ids)} if ids else {}
    arten = []
    for e in eintraege:
        d = docs.get(e.get('document_id'))
        adresse = parseaddr(d['sender'])[1].lower() if d else ''
        domain = adresse.rsplit('@', 1)[-1] if '@' in adresse else ''
        name = f'{e["who"]} {d["sender"] if d else ""}'.lower()
        if e['kind'] in ('hv', 'mieter'):
            art = e['kind']
        elif e['kind'] == 'hm':
            art = 'hm'
        elif not d:
            art = 'system'
        elif (adresse and (adresse in settings.hv_addresses or domain in settings.hv_domains)) or 'hausverwaltung' in name:
            art = 'hv'
        elif (domain and domain in settings.gu_domains) or any(n in name for n in settings.gu_namen):
            art = 'gu'
        elif 'vorstand' in name:
            art = 'vorstand'
        elif 'hausmeisterei' in name or adresse == settings.mail_from.lower():
            art = 'hm'
        else:
            art = 'system'
        arten.append(art)
    return arten


def meldung_anlegen(p: dict, titel: str, beschreibung: str = '', ort: str = 'Sonstiges', dringlichkeit: int = 2, kontakt: list[str] | None = None,
                    dateien: list[tuple[bytes, str, str]] | None = None, quelle: str = 'web', top: str | None = None, name: str = '',
                    wer: str | None = None, at: float | None = None, zusatz: list[str] | None = None) -> dict:
    """Neue Meldung. dateien = [(inhalt, name, mime)]. Die Ticketnummer vergibt der Server (Jahr-Monat-Nummer).
    zusatz = zusätzliche Kontaktpersonen (Personen-IDs), die informiert werden und alles mitbekommen."""
    db = get_db()
    at = at or jetzt()
    top = str(top if top is not None else p.get('top') or '').strip()
    with db.tx():
        jahr = datetime.fromtimestamp(at).year
        seq = _naechste_nummer(jahr)
        tid = ticket_nr(at, seq)
        dringlichkeit = dringlichkeit if dringlichkeit in DRINGLICHKEIT else 2
        wege = kontakt_text(kontakt or ['matrix'], ort) or 'email'
        titel = (titel or 'Ohne Titel').strip()[:200]
        db.x('INSERT INTO tickets(id,year,seq,reporter_id,reporter_name,top,title,description,room,urgency,contact,status,trade,source,created,updated,next_check) '
             'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
             (tid, jahr, seq, p['id'], name.strip(), top, titel, (beschreibung or '').strip(), (ort or 'Sonstiges').strip(), dringlichkeit, wege,
              'neu', gewerk_vorschlag(f'{titel} {beschreibung}'), quelle, at, at, None if wege == NUR_MELDEN else at + 14 * TAG))
        # Mitwohnende im selben Top (nur bei Meldungen in der Wohnung) bekommen die Meldung mit
        n = 0
        for inhalt, dname, mime in dateien or []:
            anhang_speichern(tid, inhalt, dname, mime, name or p['name'])
            n += 1
        weg = {'matrix': ' über den Matrix-Raum der Hausmeisterei', 'email': ' per Email'}.get(quelle, '')
        haupt = eintrag(tid, wer or name or p['name'], 'mieter', f'Meldung erstellt{weg}' + (f', {n} {"Datei" if n == 1 else "Dateien"} angehängt.' if n else '.'), at=at)
        # Allgemeinfläche: die Ansprechpersonen der zuständigen Gruppen erfahren per Email/Matrix davon
        for gruppe, k in ([] if ist_top_ort(ort) else raum_kontakte(ort)):
            if k['id'] == p['id']:
                continue
            t = meldung(tid)
            dok = dokument_anlegen('nachricht', 'Meldesystem', k['name'], f'Neue Meldung in Deinem Bereich: {tid}',
                                   texts.neu_im_bereich(t, k, gruppe, name or p['name']), [tid], empfaenger_id=k['id'])
            eintrag(tid, 'Meldesystem', 'system', f'{k["name"]} als Ansprechperson ({gruppe}) informiert.', dok, zu=haupt)
        # Allgemeinfläche: Nachricht in den Matrix-Kanal der maßgeblichen (ersten) zuständigen Gruppe
        gruppe = None if ist_top_ort(ort) else next(iter(raum_gruppen(ort)), None)
        kanal = gruppen_matrix_raum(gruppe) if settings.matrix_enabled else ''
        if kanal:
            dok = dokument_anlegen('nachricht', 'Meldesystem', kanal, f'Neue Meldung {tid}', texts.neu_fuer_gruppe(meldung(tid), gruppe, name or p['name']), [tid])
            eintrag(tid, 'Meldesystem', 'system', f'Matrix-Kanal von {gruppe} ({kanal}) informiert.', dok, zu=haupt)
        if top and not p.get('top') and p.get('source') in ('org', 'login'):
            person_aendern(p['id'], top=top)
        leute = _zusatz_speichern(tid, p['id'], zusatz or [])
        if leute:
            t = meldung(tid)
            for z in leute:
                dok = dokument_anlegen('nachricht', 'Meldesystem', z['name'], f'Neue Meldung {tid}', texts.zusatz_info(t, z, name or p['name']),
                                       [tid], empfaenger_id=z['id'])
                eintrag(tid, 'Meldesystem', 'system', f'{z["name"]} als zusätzliche Kontaktperson informiert.', dok, zu=haupt)
        if dringlichkeit == 1:
            push_dringend(meldung(tid), haupt)
        bump()
    return meldung(tid)


def meldung_importieren(p: dict, titel: str, beschreibung: str = '', ort: str = 'Sonstiges', dringlichkeit: int = 2,
                        kontakt: list[str] | None = None, at: float | None = None, status: str = 'erledigt',
                        top: str | None = None, name: str = '', trade: str = '', quelle: str = 'email',
                        hv_mail_sent: bool = False, last_hv_action: float | None = None, next_check: float | None = None,
                        aktualisiert_am: float | None = None, geschlossen_am: float | None = None,
                        notiz: str = '') -> dict:
    """Eine Meldung aus dem Postfach-Altbestand anlegen – ohne Benachrichtigungen.

    Anders als ``meldung_anlegen`` wird nichts versendet: keine Bestätigungsemail, keine
    Matrix-Nachricht, kein Push und kein outbox-Eintrag. Historische Meldungen sind
    standardmäßig abgeschlossen und haben keinen Nachfrage-Termin (``next_check=NULL``),
    damit der Worker nicht sofort alte AbsenderInnen anschreibt.
    """
    db = get_db()
    at = at or jetzt()
    status = status if status in STATUS else 'erledigt'
    top = str(top if top is not None else p.get('top') or '').strip()
    titel = (titel or 'Ohne Titel').strip()[:200]
    beschreibung = (beschreibung or '').strip()
    wege = [k for k in (kontakt or ['email']) if k in ('matrix', 'email')] or ['email']
    dringlichkeit = dringlichkeit if dringlichkeit in DRINGLICHKEIT else 2
    naechste = None if status == 'erledigt' else (next_check or jetzt() + 14 * TAG)
    geschlossen = geschlossen_am or (at if status == 'erledigt' else None)
    aktualisiert = aktualisiert_am or at
    with db.tx():
        jahr = datetime.fromtimestamp(at).year
        seq = _naechste_nummer(jahr)
        tid = ticket_nr(at, seq)
        db.x('INSERT INTO tickets(id,year,seq,reporter_id,reporter_name,top,title,description,room,urgency,contact,status,trade,source,'
             'created,updated,next_check,hv_mail_sent,last_hv_action,hv_reminder_paused,prio_locked,seen_hm,closed_at,closed_by,closed_note,closed_seen) '
             'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
             (tid, jahr, seq, p['id'], name.strip() or p['name'], top, titel, beschreibung, (ort or 'Sonstiges').strip(), dringlichkeit,
              ','.join(wege), status, trade or gewerk_vorschlag(f'{titel} {beschreibung}'), quelle, at, aktualisiert, naechste,
              int(hv_mail_sent), last_hv_action, 1, 1, 1, geschlossen, None, notiz, 1))
        eintrag(tid, 'Meldesystem', 'system', notiz or 'Meldung aus dem Postfach-Altbestand importiert.',
                at=at, updated=aktualisiert)
    return meldung(tid)


def _zusatz_speichern(tid: str, melder_id: str, ids: list[str]) -> list[dict]:
    """Setzt die zusätzlichen Kontaktpersonen; gibt die neu hinzugekommenen zurück."""
    db = get_db()
    vorher = {r['person_id'] for r in db.q('SELECT person_id FROM ticket_contacts WHERE ticket_id=?', (tid,))}
    leute = [p for p in (person(i) for i in dict.fromkeys(ids)) if p and p['id'] != melder_id]
    db.x('DELETE FROM ticket_contacts WHERE ticket_id=?', (tid,))
    for z in leute:
        db.x('INSERT OR IGNORE INTO ticket_contacts(ticket_id,person_id) VALUES(?,?)', (tid, z['id']))
    return [z for z in leute if z['id'] not in vorher]


# ---------- Push bei „dringend“ ----------
def in_nachtruhe(p: dict, at: float | None = None) -> bool:
    if not p.get('quiet_on'):
        return False
    d = datetime.fromtimestamp(at or jetzt())
    std, von, bis = d.hour + d.minute / 60, p['quiet_from'], p['quiet_to']
    return (std >= von or std < bis) if von > bis else (von <= std < bis)


def nachtruhe_ende(p: dict, at: float | None = None) -> float:
    d = datetime.fromtimestamp(at or jetzt())
    ende = d.replace(hour=p['quiet_to'] % 24, minute=0, second=0, microsecond=0)
    if ende <= d:
        from datetime import timedelta
        ende += timedelta(days=1)
    return ende.timestamp()


def nachtruhe_setzen(pid: str, an: bool, von: int, bis: int) -> None:
    with get_db().tx():
        person_aendern(pid, quiet_on=int(an), quiet_from=int(von) % 24, quiet_to=int(bis) % 24)
        bump()


def push_setzen(pid: str, an: bool) -> None:
    """Push bei „dringend“ für diese Person ein- oder ausschalten."""
    with get_db().tx():
        person_aendern(pid, push_on=int(an))
        bump()


def push_dringend(t: dict, zu: int | None = None) -> None:
    """Jede Person der Hausmeisterei, die Push eingeschaltet hat, bekommt eine Matrix-Nachricht; in ihrer Nachtruhe erst an deren Ende."""
    if not t or not hausmeisterei():
        return
    hm = [p for p in hausmeisterei() if p.get('push_on', 1)]
    if not hm:
        eintrag(t['id'], 'Meldesystem', 'system', 'Dringend: kein Push, niemand aus der Hausmeisterei hat Pushnachrichten eingeschaltet.', zu=zu)
        return
    w = melder(t)
    ort = t['room'] + (f', Top {w["top"]}' if ist_top_ort(t['room']) and w.get('top') else '')
    text = f'🚨 Dringende Meldung {t["id"]}\n{t["title"]}\nOrt: {ort}\nGemeldet von {w["name"]}\n\n{t["description"]}\n\n{texts.link(t["id"])}'
    sofort, spaeter, dok = [], [], None
    for p in hm:
        ruht = in_nachtruhe(p)
        dok = dokument_anlegen('push', 'Meldesystem', p['name'], f'Dringend: {t["id"]}', text, [t['id']], empfaenger_id=p['id'],
                               nicht_vor=nachtruhe_ende(p) if ruht else None)
        (spaeter if ruht else sofort).append(p)
    teile = [f'{reihe([vorname(p["name"]) for p in sofort])} sofort' if sofort else '',
             *[f'{vorname(p["name"])} um {p["quiet_to"]:02d}:00 Uhr (Nachtruhe)' for p in spaeter]]
    eintrag(t['id'], 'Meldesystem', 'system', f'Dringend: Push über Matrix an die Hausmeisterei, {", ".join(x for x in teile if x)}.', dok, zu=zu)


# ---------- Dateien ----------
def datei_speichern(inhalt: bytes, name: str, mime: str, at: float | None = None) -> str:
    fid = uuid.uuid4().hex
    created = at or jetzt()
    ordner = dateien_ordner() / datei_unterordner(created)
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / fid).write_bytes(inhalt)
    get_db().x('INSERT INTO files(id,name,mime,size,created) VALUES(?,?,?,?,?)', (fid, name, mime, len(inhalt), created))
    return fid


def datei_pfad(fid: str) -> Path | None:
    """Pfad der gespeicherten Datei: files/JJJJ/MM/TT/<id>, ältere Dateien notfalls noch direkt in files/."""
    f = datei(fid) if fid and fid.isalnum() else None
    if not f:
        return None
    for pfad in (dateien_ordner() / datei_unterordner(f['created']) / fid, dateien_ordner() / fid):
        if pfad.is_file():
            return pfad
    return None


def anhang_speichern(tid: str | None, inhalt: bytes, name: str, mime: str, von: str, at: float | None = None) -> dict:
    if len(inhalt) > settings.max_upload_mb * 1024 * 1024:
        raise ValueError(f'„{name}“ ist größer als {settings.max_upload_mb} MB')
    aid = neue_id('a')
    zeitpunkt = at or jetzt()
    fid = datei_speichern(inhalt, name, mime or 'application/octet-stream', at=zeitpunkt)
    get_db().x('INSERT INTO attachments(id,ticket_id,file_id,name,mime,size,uploaded_by,at) VALUES(?,?,?,?,?,?,?,?)',
               (aid, tid, fid, name, mime or 'application/octet-stream', len(inhalt), von, zeitpunkt))
    return anhang(aid)


def anhang(aid: str) -> dict | None:
    return get_db().one('SELECT * FROM attachments WHERE id=?', (aid,))


def anhaenge(tid: str) -> list[dict]:
    return get_db().q('SELECT * FROM attachments WHERE ticket_id=? ORDER BY at', (tid,))


def datei(fid: str) -> dict | None:
    return get_db().one('SELECT * FROM files WHERE id=?', (fid,))


def anhaenge_hinzufuegen(t: dict, dateien: list[tuple[bytes, str, str]], p: dict, als_hm: bool) -> int:
    with get_db().tx():
        for inhalt, name, mime in dateien:
            anhang_speichern(t['id'], inhalt, name, mime, p['name'])
        eintrag(t['id'], hm_name(p) if als_hm else p['name'], 'hm' if als_hm else 'mieter', f'{len(dateien)} {"Datei" if len(dateien) == 1 else "Dateien"} hinzugefügt.')
        bump()
    return len(dateien)


# ---------- Emails und Nachrichten ----------
def dokument_anlegen(art: str, von: str, an: str, betreff: str, text: str, ticket_ids: Iterable[str] = (), anhang_ids: Iterable[str] = (),
                     empfaenger_id: str | None = None, autor_id: str | None = None, senden: bool = True, eingang: bool = False,
                     message_id: str | None = None, at: float | None = None, nicht_vor: float | None = None) -> str:
    db = get_db()
    did = neue_id('d')
    with db.tx():
        db.x('INSERT INTO documents(id,kind,at,sender,recipient,recipient_id,subject,body,incoming,message_id,author_id,delivery_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
             (did, art, at or jetzt(), von, an, empfaenger_id, betreff, text, int(eingang), message_id, autor_id, 'offen' if senden else ''))
        for tid in dict.fromkeys(ticket_ids):
            db.x('INSERT OR IGNORE INTO document_tickets(document_id,ticket_id) VALUES(?,?)', (did, tid))
        for aid in dict.fromkeys(anhang_ids):
            db.x('INSERT OR IGNORE INTO document_attachments(document_id,attachment_id) VALUES(?,?)', (did, aid))
        if senden:
            db.x('INSERT INTO outbox(document_id,status,created,not_before) VALUES(?,?,?,?)', (did, 'offen', jetzt(), nicht_vor))
    return did


def dokument_arten(ids: list[str]) -> dict[str, str]:
    """Art je Dokument (email, nachricht, push), für die Beschriftung der Pillen im Verlauf."""
    ids = [i for i in ids if i]
    return {d['id']: d['kind'] for d in get_db().q(f'SELECT id, kind FROM documents WHERE id IN ({",".join("?" * len(ids))})', ids)} if ids else {}


def dokument(did: str) -> dict | None:
    d = get_db().one('SELECT * FROM documents WHERE id=?', (did,))
    if d:
        d['tickets'] = [r['ticket_id'] for r in get_db().q('SELECT ticket_id FROM document_tickets WHERE document_id=?', (did,))]
        d['anhaenge'] = get_db().q('SELECT a.* FROM document_attachments da JOIN attachments a ON a.id=da.attachment_id WHERE da.document_id=?', (did,))
    return d


def hm_name(p: dict) -> str:
    return f'{p["name"]} (Hausmeisterei)'


def nachricht_an_person(t: dict, ziel: dict, betreff: str, text: str, von: dict | None, wer_text: str | None = None, zu: int | None = None) -> str:
    """Nachricht an eine Person aus dem Haus (Matrix oder Email, je nach Kontaktweg); steht im Verlauf."""
    dok = dokument_anlegen('nachricht', hm_name(von) if von else 'Hausmeisterei', ziel['name'], betreff, text, [t['id']], empfaenger_id=ziel.get('id'),
                           autor_id=von and von['id'])
    wege = ' und '.join({'matrix': 'Matrix', 'email': 'Email'}[k] for k in kontaktwege(t)) if gehoert_zu(t, ziel.get('id', '')) else 'Matrix oder Email'
    eintrag(t['id'], hm_name(von) if von else 'Meldesystem', 'hm' if von else 'system', wer_text or f'Nachricht an {vorname(ziel["name"])} gesendet (per {wege}).', dok,
            zu=zu)
    return dok


def an_melder_senden(t: dict, betreff: str, text: str, von: dict | None) -> int:
    """Nachricht an die meldende Person; zusätzliche Kontaktpersonen und Ansprechpersonen bekommen sie mit (steht im Rahmen
    der Nachricht). {Vorname} wird je Person ersetzt."""
    m = melder(t)
    ziel = person(t['reporter_id']) or m
    n = 1
    with get_db().tx():
        nachricht_an_person(t, {**ziel, 'name': m['name']}, betreff, text.replace('{Vorname}', m['vorname']), von)
        haupt = letzter_eintrag(t['id'])
        for z, rolle in mitinformierte(t):
            if von and z['id'] == von.get('id'):
                continue
            inhalt = text.replace('{Vorname}', vorname(z['name']))
            if m['vorname'] and inhalt.startswith(f'Hallo {m["vorname"]},'):  # Anrede für die mitinformierte Person
                inhalt = f'Hallo {vorname(z["name"])},' + inhalt[len(f'Hallo {m["vorname"]},'):]
            nachricht_an_person(t, z, betreff, inhalt, von, f'Kopie an {z["name"]} ({rolle}).', zu=haupt)
            n += 1
        bump()
    return n


def hv_nachricht_raus(t: dict) -> bool:
    """Ist die Erstmeldung an die Hausverwaltung schon verschickt? Erst dann kann gebündelt werden."""
    return bool(t.get('hv_mail_sent'))


def info_empfaenger(ids: list[str]) -> list[dict]:
    """Vorschlag nach der Erstmeldung an die HV: wer informiert werden sollte (MelderIn, Mitwohnende, Ansprechperson,
    zusätzliche Kontaktpersonen). tel = die Telefonnummer dieser Person geht an die HV."""
    aus: list[dict] = []
    schon: set[tuple[str, str]] = set()

    def dazu(t: dict, p: dict | None, rolle: str, tel_id: str | None) -> None:
        if not p or not p.get('id') or (t['id'], p['id']) in schon:
            return
        schon.add((t['id'], p['id']))
        aus.append({'ticket': t, 'person': p, 'rolle': rolle, 'tel': p['id'] == tel_id})
    for tid in ids:
        t = meldung(tid)
        if not t:
            continue
        a = ansprech(t)
        for pid in [t['reporter_id'], *t['mit']]:
            dazu(t, person(pid), 'hat gemeldet', a.get('id'))
        if a.get('id') and a.get('rolle') != 'Hausmeisterei':
            dazu(t, person(a['id']), a['rolle'] if a['rolle'] == 'alternative Kontaktperson' else f'Ansprechperson {a["rolle"]}', a.get('id'))
        for z in zusatz_personen(t):
            dazu(t, z, 'zusätzliche Kontaktperson', a.get('id'))
    return aus


TELEFONSATZ = 'Wir melden Deine Telefonnummer zwecks Kontaktaufnahme an die Hausverwaltung weiter.'


def betroffene_informieren(auswahl: list[dict], text: str, von: dict) -> int:
    """Sendet die (bearbeitete) Info an die ausgewählten Betroffenen. Platzhalter {Vorname} {Ticket} {Titel} {Telefonsatz}."""
    n = 0
    with get_db().tx():
        for x in auswahl:
            t, p = x['ticket'], x['person']
            inhalt = (text.replace('{Vorname}', vorname(p['name'])).replace('{Ticket}', t['id']).replace('{Titel}', t['title'])
                      .replace('{Telefonsatz}', f'\n\n{TELEFONSATZ}' if x.get('tel') else ''))
            nachricht_an_person(t, p, f'Meldung {t["id"]} an die Hausverwaltung weitergegeben', inhalt, von,
                                f'Nachricht an {vorname(p["name"])} gesendet (Info: an die Hausverwaltung weitergegeben).',
                                zu=letzter_eintrag(t['id'], 'an die Hausverwaltung gesendet'))
            n += 1
        bump()
    return n


def abschluss_informiert_hv(t: dict) -> bool:
    """Geht beim Abschließen automatisch eine Email an die HV? Nur wenn sie die Meldung per Email aus der App kennt."""
    return hv_nachricht_raus(t) and bool(einstellungen()['hvEmail'])


def hv_abschluss_melden(t: dict, zu: int | None = None) -> None:
    """Kennt die HV die Meldung schon, bekommt sie beim Abschluss automatisch eine kurze, förmliche Email.
    Ging vorher keine Email an die HV (auch nicht nach einem Telefonat), geht auch beim Abschluss nichts an sie."""
    if not abschluss_informiert_hv(t):
        return
    e = einstellungen()
    nr = f' (Ihre Nummer: {t["hv_nr"]})' if t.get('hv_nr') else ''
    ort = texts.ort(t)
    dok = dokument_anlegen('email', settings.mail_from, e['hvEmail'], f'Erledigt: {t["id"]}{nr}: {t["title"]}',
                           f'Sehr geehrte Damen und Herren,\n\ndie Meldung {t["id"]}{nr} „{t["title"]}“ ({ort}) ist erledigt und wurde bei uns '
                           f'abgeschlossen.\n\nFreundliche Grüße\nHausmeisterei Treibhaus Donaufeld', [t['id']])
    eintrag(t['id'], 'Meldesystem', 'system', 'Abschluss automatisch an die Hausverwaltung gemeldet.', dok, zu=zu)


def an_hv_senden(ticket_ids: list[str], an: str, betreff: str, text: str, anhang_ids: list[str], von: dict, art: str = 'Meldung',
                 erinnerung_tage: int | None = None) -> str:
    """Email an die Hausverwaltung (eine oder mehrere Meldungen). Setzt den Stand auf „Gemeldet“."""
    db = get_db()
    with db.tx():
        dok = dokument_anlegen('email', settings.mail_from, an, betreff, text, ticket_ids, anhang_ids, autor_id=von['id'])
        weitere = [a for a in re.split(r'[,;]\s*', an) if a and a.lower() != (einstellungen()['hvEmail'] or '').lower()]
        for tid in ticket_ids:
            t = meldung(tid)
            if not t:
                continue
            felder = {'last_hv_action': jetzt(), 'hv_mail_sent': 1, 'hv_reminder_paused': 0}
            if t['status'] == 'neu':
                felder['status'] = 'gemeldet'
            if erinnerung_tage:
                felder['hv_reminder_days'] = erinnerung_tage
            db.x(f'UPDATE tickets SET {",".join(f"{k}=?" for k in felder)} WHERE id=?', [*felder.values(), tid])
            n_anh = len([a for a in anhang_ids if (anhang(a) or {}).get('ticket_id') == tid])
            eintrag(tid, hm_name(von), 'hm', f'{art} per Email an die Hausverwaltung gesendet'
                    f'{", außerdem an " + reihe(weitere) if weitere and len(weitere) < 4 else ""}{f", {n_anh} Anhang" if n_anh == 1 else f", {n_anh} Anhänge" if n_anh else ""}.', dok)
        bump()
    return dok


def nachricht_an_weitere(t: dict, an: str, betreff: str, text: str, von: dict, erinnern: bool, tage: int) -> None:
    p = person_nach_name(an) or person_nach_matrix(an) or (person_nach_email(an) if '@' in an and not an.startswith('@') else None)
    art = 'email' if (not p and '@' in an and not an.startswith('@')) else 'nachricht'
    with get_db().tx():
        dok = dokument_anlegen(art, settings.mail_from if art == 'email' else hm_name(von), p['name'] if p else an, betreff, text, [t['id']],
                               empfaenger_id=p and p['id'], autor_id=von['id'])
        ziel = p['name'] if p else an
        offen = get_db().one('SELECT id FROM followups WHERE ticket_id=? AND lower(recipient)=lower(?) AND done_at IS NULL', (t['id'], ziel))
        if offen:
            get_db().x('UPDATE followups SET at=?, days=?, remind=? WHERE id=?', (jetzt(), tage, int(erinnern), offen['id']))
        else:
            get_db().x('INSERT INTO followups(ticket_id,recipient,at,days,remind) VALUES(?,?,?,?,?)', (t['id'], ziel, jetzt(), tage, int(erinnern)))
        eintrag(t['id'], hm_name(von), 'hm', f'Nachricht an {ziel} gesendet (per {"Email" if art == "email" else "Matrix oder Email"}).'
                f'{f" Erinnerung, falls bis in {tage} Tagen keine Antwort kommt." if erinnern else ""}', dok)
        bump()


def followups(tid: str) -> list[dict]:
    return get_db().q('SELECT * FROM followups WHERE ticket_id=? ORDER BY at', (tid,))


def followup_erledigt(fid: int, von: dict) -> None:
    with get_db().tx():
        f = get_db().one('SELECT * FROM followups WHERE id=?', (fid,))
        get_db().x('UPDATE followups SET done_at=? WHERE id=?', (jetzt(), fid))
        eintrag(f['ticket_id'], hm_name(von), 'system', f'Antwort von {f["recipient"]} ist da, Erinnerung beendet.')
        bump()


def followup_spaeter(fid: int, tage: int) -> None:
    with get_db().tx():
        f = get_db().one('SELECT * FROM followups WHERE id=?', (fid,))
        get_db().x('UPDATE followups SET at=? WHERE id=?', (jetzt() - (f['days'] - tage) * TAG, fid))
        bump()


def gespraech_eintragen(t: dict, von: dict, art: str, partner: str, tel: str, text: str, hv_nr: str = '') -> None:
    db = get_db()
    with db.tx():
        db.x('INSERT INTO conversations(ticket_id,at,by_name,partner_kind,partner,phone,text) VALUES(?,?,?,?,?,?,?)', (t['id'], jetzt(), von['name'], art, partner, tel, text))
        hv = art == 'hv'
        felder = {}
        if hv:
            felder['last_hv_action'] = jetzt()
            if t['status'] == 'neu':
                felder['status'] = 'gemeldet'
        if hv_nr.strip():
            felder['hv_nr'] = hv_nr.strip()
        if felder:
            db.x(f'UPDATE tickets SET {",".join(f"{k}=?" for k in felder)} WHERE id=?', [*felder.values(), t['id']])
        namen = {'hv': 'der Hausverwaltung', 'firma': 'einer Firma', 'melder': melder(t)['name'], 'rt': 'der Ansprechperson', 'sonstige': ''}
        mit = ' '.join(x for x in [namen.get(art, ''), f'({partner})' if partner else ''] if x) or partner
        eintrag(t['id'], hm_name(von), 'hv' if hv else 'hm', f'📞 Gespräch mit {mit}{f", Tel. {tel}" if tel else ""}:\n{text}')
        bump()


def gespraeche(tid: str) -> list[dict]:
    return get_db().q('SELECT * FROM conversations WHERE ticket_id=? ORDER BY at', (tid,))


def massnahme_eintragen(t: dict, von: dict, wer_ids: list[str], was: str, bis: float | None, benachrichtigen: list[str], text: str) -> None:
    db = get_db()
    leute = [p for p in (person(i) for i in wer_ids) if p]
    with db.tx():
        db.x('INSERT INTO measures(ticket_id,at,by_name,assignees,what,due) VALUES(?,?,?,?,?,?)', (t['id'], jetzt(), von['name'], ','.join(wer_ids), was, bis))
        wer = reihe([p['name'] for p in leute]) or 'die Hausmeisterei'
        bis_text = f', bis {datetime.fromtimestamp(bis).strftime("%d.%m.%Y %H:%M")}' if bis else ''
        haupt = eintrag(t['id'], hm_name(von), 'hm', f'🧰 Hausmeister machen das: {wer}{bis_text}.{chr(10) + was if was else ""}')
        for z in [z for z in map(person, benachrichtigen) if z] if text.strip() else []:
            dok = dokument_anlegen('nachricht', hm_name(von), z['name'], f'Nachricht zu {t["id"]}: {t["title"]}', text.replace('{Vorname}', vorname(z['name'])),
                                   [t['id']], empfaenger_id=z['id'], autor_id=von['id'])
            eintrag(t['id'], 'Meldesystem', 'system', f'{z["name"]} benachrichtigt.', dok, zu=haupt)
        for x in [p for p in leute if p['id'] != von['id']]:
            sonst = [p['name'] for p in leute if p['id'] != x['id']]
            dok = dokument_anlegen('nachricht', hm_name(von), x['name'], f'Aufgabe für Dich: {t["id"]}', texts.aufgabe(t, x, von, was, bis_text, sonst),
                                   [t['id']], empfaenger_id=x['id'], autor_id=von['id'])
            eintrag(t['id'], 'Meldesystem', 'system', f'{x["name"]} über die übertragene Aufgabe informiert.', dok, zu=haupt)
        bump()


def massnahmen(tid: str) -> list[dict]:
    return get_db().q('SELECT * FROM measures WHERE ticket_id=? ORDER BY at', (tid,))


def massnahme_erledigt(mid: int, von: dict, fertig: bool) -> None:
    with get_db().tx():
        m = get_db().one('SELECT * FROM measures WHERE id=?', (mid,))
        get_db().x('UPDATE measures SET done_at=? WHERE id=?', (jetzt() if fertig else None, mid))
        eintrag(m['ticket_id'], hm_name(von), 'hm', f'Maßnahme {"erledigt" if fertig else "wieder offen"}: {m["what"] or "Hausmeister machen das"}.')
        bump()


# ---------- Stand, Dringlichkeit, Ort, Beschreibung ----------
def stand_setzen(t: dict, neu: str, von: dict) -> bool:
    if t['status'] == neu or neu not in STATUS:
        return False
    db = get_db()
    with db.tx():
        felder: dict = {'status': neu}
        if neu == 'erledigt':
            felder['next_check'] = None
        else:
            felder.update(closed_at=None, closed_by=None, closed_note='', closed_seen=1)
            if not t['next_check'] and not nur_melden(t):
                felder['next_check'] = jetzt() + t['check_days'] * TAG
        if neu == 'gemeldet' and not t['last_hv_action']:
            felder['last_hv_action'] = jetzt()
        db.x(f'UPDATE tickets SET {",".join(f"{k}=?" for k in felder)} WHERE id=?', [*felder.values(), t['id']])
        haupt = eintrag(t['id'], hm_name(von), 'hm', f'Stand geändert: {STATUS[t["status"]]} → {STATUS[neu]}.')
        if neu == 'erledigt':
            hv_abschluss_melden(t, haupt)
            abschluss_an_melder(t, von, haupt)
        bump()
    return True


def abschluss_an_melder(t: dict, von: dict, zu: int | None = None) -> None:
    """Nur bei „Gar nicht, nur melden“: kurze Nachricht über den Abschluss an die meldende Person, fest über Matrix
    (ohne Matrix-Konto per Email). Bei den anderen Kontaktwegen schickt die App beim Abschluss nichts von selbst."""
    ziel = person(t['reporter_id'])
    if not nur_melden(t) or not ziel or ziel['id'] == von.get('id'):
        return
    m = melder(t)
    nachricht_an_person(t, {**ziel, 'name': m['name']}, f'Erledigt: {t["id"]}: {t["title"]}', texts.abschluss_nur_melden(t, m['vorname']), von,
                        f'{m["vorname"]} über den Abschluss informiert (per {"Matrix" if ziel.get("matrix") else "Email"}).', zu=zu)


def dringlichkeit_setzen(t: dict, neu: int, von: dict) -> None:
    """Durch die Hausmeisterei: die meldende Person wird 2 Minuten später informiert (bis dahin korrigierbar)."""
    if t['urgency'] == neu:
        return
    urspruenglich = t['prio_change_from'] if t['prio_change_at'] else t['urgency']
    with get_db().tx():
        if urspruenglich == neu:
            get_db().x('UPDATE tickets SET urgency=?, prio_locked=1, prio_change_at=NULL, prio_change_from=NULL WHERE id=?', (neu, t['id']))
        else:
            get_db().x('UPDATE tickets SET urgency=?, prio_locked=1, prio_change_at=?, prio_change_from=? WHERE id=?', (neu, jetzt(), urspruenglich, t['id']))
        eintrag(t['id'], hm_name(von), 'hm', f'Dringlichkeit geändert: {DRINGLICHKEIT[t["urgency"]]["kurz"]} → {DRINGLICHKEIT[neu]["kurz"]}.')
        bump()


def feld_setzen(t: dict, feld: str, wert, von: dict, text: str | None = None) -> None:
    erlaubt = {'trade': 'Gewerk', 'room': 'Ort', 'hv_nr': 'Ticketnummer der Hausverwaltung', 'hv_reminder_days': None, 'hv_reminder_paused': None, 'title': 'Titel'}
    if feld not in erlaubt or t.get(feld) == wert:
        return
    with get_db().tx():
        get_db().x(f'UPDATE tickets SET {feld}=? WHERE id=?', (wert, t['id']))
        if text or erlaubt[feld]:
            eintrag(t['id'], hm_name(von), 'hm', text or f'{erlaubt[feld]} geändert: {t.get(feld) or "–"} → {wert}.')
        bump()


def beschreibung_aendern(t: dict, neu: str, von: dict) -> None:
    if neu.strip() == t['description'].strip():
        return
    with get_db().tx():
        get_db().x('UPDATE tickets SET description=? WHERE id=?', (neu.strip(), t['id']))
        eintrag(t['id'], hm_name(von), 'hm', f'Beschreibung geändert.\nVorher: {t["description"]}')
        bump()


def frisch_abgeschlossen(t: dict) -> bool:
    """Von der meldenden Person abgeschlossen und von der Hausmeisterei noch nicht geöffnet (grüne Marke in der Liste)."""
    return t['status'] == 'erledigt' and bool(t.get('closed_by')) and not t['closed_seen']


def als_gesehen(t: dict) -> None:
    if not t['seen_hm'] or not t['closed_seen']:
        with get_db().tx():
            get_db().x('UPDATE tickets SET seen_hm=1, closed_seen=1 WHERE id=?', (t['id'],))
            bump()


# ---------- Aktionen der meldenden Person ----------
def mieter_bearbeiten(t: dict, p: dict, titel: str, beschreibung: str, ort: str, dringlichkeit: int | None, kontakt: list[str],
                      zusatz: list[str] | None = None) -> bool:
    if not bearbeitbar(t) or not (gehoert_zu(t, p['id']) or wohnt_mit(t, p)):
        return False
    neue_prio = t['urgency'] if t['prio_locked'] or not dringlichkeit else dringlichkeit
    vorher = [f'{n} vorher: {a}' for n, a, b in [('Titel', t['title'], titel), ('Beschreibung', t['description'], beschreibung), ('Ort', t['room'], ort)] if str(a).strip() != str(b).strip()]
    with get_db().tx():
        neu_kontakt = kontakt_text(kontakt, ort) or ('email' if nur_melden(t) else t['contact'])
        get_db().x('UPDATE tickets SET title=?, description=?, room=?, urgency=?, contact=? WHERE id=?',
                   (titel.strip(), beschreibung.strip(), ort.strip(), neue_prio, neu_kontakt, t['id']))
        if neu_kontakt == NUR_MELDEN:
            get_db().x('UPDATE tickets SET next_check=NULL WHERE id=?', (t['id'],))
        elif nur_melden(t) and not t['next_check']:
            get_db().x('UPDATE tickets SET next_check=? WHERE id=?', (jetzt() + t['check_days'] * TAG, t['id']))
        haupt = eintrag(t['id'], p['name'], 'mieter', 'Meldung bearbeitet.' + ('\n' + '\n'.join(vorher) if vorher else ''))
        if zusatz is not None:
            neu = _zusatz_speichern(t['id'], t['reporter_id'], zusatz)
            x = meldung(t['id'])
            for z in neu:
                dok = dokument_anlegen('nachricht', 'Meldesystem', z['name'], f'Neue Meldung {t["id"]}', texts.zusatz_info(x, z, p['name']),
                                       [t['id']], empfaenger_id=z['id'])
                eintrag(t['id'], 'Meldesystem', 'system', f'{z["name"]} als zusätzliche Kontaktperson informiert.', dok, zu=haupt)
        if neue_prio == 1 and t['urgency'] != 1:
            push_dringend(meldung(t['id']), haupt)
        bump()
    return True


def abschliessen_durch_melder(t: dict, p: dict, notiz: str = '') -> None:
    with get_db().tx():
        get_db().x("UPDATE tickets SET status='erledigt', next_check=NULL, closed_by=?, closed_at=?, closed_note=?, closed_seen=0 WHERE id=?",
                   (p['id'], jetzt(), notiz.strip(), t['id']))
        get_db().x('DELETE FROM banner_dismissed WHERE ticket_id=?', (t['id'],))
        haupt = eintrag(t['id'], p['name'], 'mieter', 'Als abgeschlossen markiert.' + (f'\n{notiz.strip()}' if notiz.strip() else ''))
        hv_abschluss_melden(t, haupt)
        bump()


def wieder_oeffnen(t: dict, p: dict, notiz: str) -> None:
    with get_db().tx():
        get_db().x("UPDATE tickets SET status=?, next_check=?, closed_by=NULL, closed_at=NULL, closed_note='', closed_seen=1, seen_hm=0, reopened_at=? "
                   'WHERE id=?', ('gemeldet' if t['last_hv_action'] else 'neu', None if nur_melden(t) else jetzt() + t['check_days'] * TAG, jetzt(), t['id']))
        eintrag(t['id'], p['name'], 'mieter', 'Meldung wieder geöffnet.' + (f'\n{notiz.strip()}' if notiz.strip() else ''))
        bump()


def nachfrage_beantworten(t: dict, p: dict, geloest: bool, notiz: str, tage: int = 14) -> None:
    if geloest:
        return abschliessen_durch_melder(t, p, notiz)
    with get_db().tx():
        get_db().x('UPDATE tickets SET check_days=?, next_check=? WHERE id=?', (tage, jetzt() + tage * TAG, t['id']))
        eintrag(t['id'], p['name'], 'mieter', f'Nachfrage beantwortet: noch offen. Nächste Nachfrage in {tage // 7} Wochen.' + (f'\n{notiz.strip()}' if notiz.strip() else ''))
        bump()


def notiz_an_hm(t: dict, p: dict, text: str) -> None:
    with get_db().tx():
        eintrag(t['id'], p['name'], 'mieter', f'Notiz an die Hausmeisterei:\n{text.strip()}')
        get_db().x('UPDATE tickets SET seen_hm=0 WHERE id=?', (t['id'],))
        bump()


def info_an_hm(t: dict, p: dict, text: str) -> bool:
    """Info zu einer fremden Meldung auf einer Allgemeinfläche (Willkommensseite, Wunsch Christian 20.12.2026): steht im Verlauf,
    und die Meldung gilt für die Hausmeisterei wieder als ungelesen."""
    if not text.strip() or not (allgemein(t) or sichtbar(t, p)):
        return False
    with get_db().tx():
        eintrag(t['id'], p['name'], 'mieter', f'Info an die Hausmeisterei{f" (Top {p["top"]})" if p.get("top") else ""}:\n{text.strip()}')
        get_db().x('UPDATE tickets SET seen_hm=0 WHERE id=?', (t['id'],))
        bump()
    return True


def faellige_nachfragen(p: dict) -> list[dict]:
    return [t for t in meldungen_von(p) if t['status'] != 'erledigt' and t['next_check'] and t['next_check'] <= jetzt() and not nur_melden(t)
            and (gehoert_zu(t, p['id']) or wohnt_mit(t, p))]


# ---------- Erfolgsbanner und Erinnerungen ----------
def erfolge(pid: str) -> list[dict]:
    grenze = jetzt() - ERFOLG_TAGE * TAG
    return meldungen("WHERE status='erledigt' AND closed_by IS NOT NULL AND closed_at>? AND id NOT IN (SELECT ticket_id FROM banner_dismissed WHERE person_id=?)", (grenze, pid))


def erfolg_wegklicken(tid: str, pid: str) -> None:
    get_db().x('INSERT OR IGNORE INTO banner_dismissed(ticket_id,person_id) VALUES(?,?)', (tid, pid))


def faellige_hv_erinnerungen() -> list[dict]:
    return meldungen("WHERE status='gemeldet' AND hv_reminder_paused=0 AND warranty=0 AND hv_mail_sent=1 AND last_hv_action IS NOT NULL AND last_hv_action + hv_reminder_days*86400 <= ?", (jetzt(),))


def gw_offen() -> list[dict]:
    """Offene Meldungen, die unter die Gewährleistung des Generalunternehmers fallen."""
    return meldungen("WHERE warranty=1 AND status<>'erledigt'")


def gw_erinnerung_faellig() -> bool:
    return jetzt() >= GW_ERINNERN_AB and bool(gw_offen())


def gewaehrleistung_setzen(t: dict, an: bool, von: dict) -> bool:
    if bool(t.get('warranty')) == an:
        return False
    with get_db().tx():
        get_db().x('UPDATE tickets SET warranty=? WHERE id=?', (int(an), t['id']))
        eintrag(t['id'], hm_name(von), 'hm', 'Als Gewährleistung GU markiert.' if an else 'Markierung Gewährleistung GU entfernt.')
        bump()
    return True


def alt_kontakt_setzen(t: dict, name: str, tel: str, von: dict) -> None:
    """Andere Kontaktperson für HV und Firmen, nur für diese Meldung: Person aus dem Haus oder frei mit Telefon."""
    name = name.strip()
    p = person_nach_name(name)
    tel = tel.strip() or (p or {}).get('phone', '')
    with get_db().tx():
        get_db().x('UPDATE tickets SET alt_name=?, alt_person_id=?, alt_phone=?, alt_active=1 WHERE id=?', (p['name'] if p else name, p and p['id'], tel, t['id']))
        haupt = eintrag(t['id'], hm_name(von), 'hm', f'Alternative Kontaktperson für HV und Firmen: {p["name"] if p else name}{f", Tel. {tel}" if tel else ""}.')
        # Neue Ansprechperson aus dem Haus: bekommt Bescheid und ab jetzt alle Nachrichten an die meldende Person mit
        neu = p and not (t.get('alt_active') and t.get('alt_person_id') == p['id']) and p['id'] not in (t['reporter_id'], *t.get('mit', []))
        if neu:
            dok = dokument_anlegen('nachricht', hm_name(von), p['name'], f'Du bist Ansprechperson für {t["id"]}: {t["title"]}',
                                   texts.ansprech_info(t, p, von['name']), [t['id']], empfaenger_id=p['id'], autor_id=von['id'])
            eintrag(t['id'], 'Meldesystem', 'system', f'{p["name"]} als Ansprechperson informiert.', dok, zu=haupt)
        bump()


def alt_kontakt_aktiv(t: dict, aktiv: bool, von: dict) -> None:
    with get_db().tx():
        get_db().x('UPDATE tickets SET alt_active=? WHERE id=?', (int(aktiv), t['id']))
        eintrag(t['id'], hm_name(von), 'hm', f'Alternative Kontaktperson {t["alt_name"]} {"wieder aktiv" if aktiv else "deaktiviert"}.')
        bump()


def alt_kontakt_entfernen(t: dict, von: dict) -> None:
    with get_db().tx():
        get_db().x("UPDATE tickets SET alt_name='', alt_person_id=NULL, alt_phone='', alt_active=0 WHERE id=?", (t['id'],))
        eintrag(t['id'], hm_name(von), 'hm', f'Alternative Kontaktperson {t["alt_name"]} entfernt.')
        bump()


def faellige_weitere() -> list[dict]:
    return get_db().q("SELECT f.*, t.title, t.urgency, t.room FROM followups f JOIN tickets t ON t.id=f.ticket_id "
                      "WHERE t.status<>'erledigt' AND f.done_at IS NULL AND f.remind=1 AND f.at + f.days*86400 <= ?", (jetzt(),))


def hv_erinnerung_spaeter(t: dict, tage: int, von: dict) -> None:
    with get_db().tx():
        get_db().x('UPDATE tickets SET last_hv_action=? WHERE id=?', (jetzt() - (t['hv_reminder_days'] - tage) * TAG, t['id']))
        eintrag(t['id'], hm_name(von), 'system', f'Erinnerung verschoben: wieder in {tage} Tagen.')
        bump()


def hv_erinnerung_pausieren(t: dict, pause: bool, von: dict) -> None:
    with get_db().tx():
        get_db().x('UPDATE tickets SET hv_reminder_paused=? WHERE id=?', (int(pause), t['id']))
        eintrag(t['id'], hm_name(von), 'system', 'Erinnerung pausiert.' if pause else 'Erinnerung wieder aktiv.')
        bump()


# ---------- Posteingang und Zuordnung eingehender Emails ----------
def posteingang() -> list[dict]:
    items = get_db().q('SELECT * FROM inbox ORDER BY at DESC')
    for i in items:
        i['tickets'] = [r['ticket_id'] for r in get_db().q('SELECT ticket_id FROM inbox_tickets WHERE inbox_id=?', (i['id'],))]
    return items


def mail_merken(message_id: str, richtung: str, ticket_ids: Iterable[str], doc_id: str | None) -> None:
    if not message_id:
        return
    db = get_db()
    db.x('INSERT OR IGNORE INTO mails(message_id,direction,document_id,created) VALUES(?,?,?,?)', (message_id, richtung, doc_id, jetzt()))
    for tid in ticket_ids:
        db.x('INSERT OR IGNORE INTO mail_tickets(message_id,ticket_id) VALUES(?,?)', (message_id, tid))


def tickets_zu_message_ids(ids: list[str]) -> list[str]:
    aus: list[str] = []
    for mid in ids:
        for r in get_db().q('SELECT ticket_id FROM mail_tickets WHERE message_id=?', (mid.strip(),)):
            if r['ticket_id'] not in aus:
                aus.append(r['ticket_id'])
    return aus


def message_ids_zu_tickets(ticket_ids: list[str]) -> list[str]:
    if not ticket_ids:
        return []
    return [r['message_id'] for r in get_db().q(f'SELECT DISTINCT m.message_id FROM mails m JOIN mail_tickets mt ON mt.message_id=m.message_id '
                                                f'WHERE mt.ticket_id IN ({",".join("?" * len(ticket_ids))}) ORDER BY m.created', ticket_ids)]


def abschnitte_je_ticket(text: str, ticket_ids: list[str]) -> dict[str, dict]:
    """Je Ticketnummer der passende Absatz einer Antwort und eine HV-Vorgangsnummer."""
    treffer: dict[str, dict] = {}
    for absatz in re.split(r'\n\s*\n', text):
        for tid in ids_im_text(absatz):
            if tid in ticket_ids and tid not in treffer:
                hv = hv_nummer_treffer(absatz)
                info = absatz
                if hv:  # die Nummer steht im Feld, im Text stört sie nur
                    vor, nach = absatz[:hv.start()].rstrip(' \t'), re.sub(r'^[ \t]*[.,;]?[ \t]*', '', absatz[hv.end():])
                    info = vor + (' ' if vor and nach and not vor.endswith('\n') else '') + nach
                info = re.sub(r'^Zu\s+' + TICKET_RE.pattern + r'\s*(\([^)]*\))?\s*:?\s*', '', info.strip(), flags=re.I).strip()
                treffer[tid] = {'info': info, 'hvNr': hv.group(1) if hv else ''}
    return treffer


def ohne_zitat(text: str) -> str:
    aus = []
    for zeile in text.splitlines():
        if re.match(r'^\s*(-{2,}\s*(Original|Ursprüngliche)|Am .+ schrieb|On .+ wrote|Von:\s|From:\s)', zeile, re.I):
            break
        if not zeile.startswith('>'):
            aus.append(zeile)
    return '\n'.join(aus).strip()


def ist_hv_adresse(addr: str) -> bool:
    a = (addr or '').lower()
    e = (einstellungen().get('hvEmail') or '').lower()
    return bool(a) and (a in settings.hv_addresses or (bool(e) and a == e) or any(a.endswith('@' + d) for d in settings.hv_domains))


def hv_antwort_zuordnen(ticket_ids: list[str], dok_id: str, text: str, at: float, von_hv: bool = True, absender: str = 'Hausverwaltung',
                        wer: dict | None = None, betreff: str = '') -> list[str]:
    """Hängt eine Antwort an die Meldungen: Verlauf, Ticketnummer der HV, Stand und Erinnerungsfrist.

    Die Ticketnummer der HV kommt aus dem Absatz zur Meldung, sonst aus Betreff oder Text. Sie wird nur eingetragen,
    wenn das Feld noch leer ist; eine abweichende Nummer steht nur im Verlauf."""
    db = get_db()
    abschnitte = abschnitte_je_ticket(text, ticket_ids)
    kurz = ohne_zitat(text)
    nr_betreff = hv_nummer(betreff)
    nr_gesamt = nr_betreff or hv_nummer(kurz)
    fertig = []
    with db.tx():
        for tid in ticket_ids:
            t = meldung(tid)
            if not t:
                continue
            x = dict(abschnitte[tid]) if tid in abschnitte else {'info': kurz, 'hvNr': ''}
            x['hvNr'] = x['hvNr'] or (nr_betreff if tid in abschnitte else nr_gesamt)
            felder: dict = {}
            alt = t.get('hv_nr') or ''
            if x['hvNr'] and not alt:
                felder['hv_nr'] = x['hvNr']
            if von_hv:
                felder['last_hv_action'] = jetzt()
                if t['status'] == 'neu':
                    felder['status'] = 'gemeldet'
            if felder:
                db.x(f'UPDATE tickets SET {",".join(f"{k}=?" for k in felder)} WHERE id=?', [*felder.values(), tid])
            db.x('INSERT OR IGNORE INTO document_tickets(document_id,ticket_id) VALUES(?,?)', (dok_id, tid))
            eintrag(tid, 'Hausverwaltung' if von_hv else absender, 'hv' if von_hv else 'system',
                    (x['info'] or 'Antwort (siehe Email).') + hv_nummer_zeile(x['hvNr'], alt), dok_id, at)
            eintrag(tid, hm_name(wer) if wer else 'Meldesystem', 'system',
                    'Email von Hand zugeordnet.' if wer else 'Antwort der Hausverwaltung automatisch zugeordnet.')
            fertig.append(tid)
        bump()
    return fertig


def hv_nummer_zeile(nr: str, alt: str = '') -> str:
    """Zeile für den Verlauf: welche Ticketnummer der HV in der Email stand."""
    if not nr:
        return ''
    if alt and alt != nr:
        return f'\nTicketnummer der Hausverwaltung laut Email: {nr} (eingetragen bleibt {alt})'
    return f'\nTicketnummer der Hausverwaltung: {nr}'


def meldungen_mit_hv_nr(nr: str) -> list[str]:
    """Meldungen, bei denen diese Ticketnummer der HV eingetragen ist (offene zuerst)."""
    if not nr:
        return []
    return [r['id'] for r in get_db().q("SELECT id FROM tickets WHERE hv_nr=? ORDER BY status='erledigt', created DESC", (nr,))]


def posteingang_zuordnen(item_id: str, ticket_ids: list[str], von: dict) -> list[str]:
    db = get_db()
    i = db.one('SELECT * FROM inbox WHERE id=?', (item_id,))
    if not i:
        return []
    with db.tx():
        zu = hv_antwort_zuordnen(ticket_ids, i['document_id'], i['body'], i['at'], bool(i['from_hv']), i['sender'], von,
                                 betreff=i.get('subject') or '')
        db.x('UPDATE inbox SET processed=1 WHERE id=?', (item_id,))
        for tid in zu:
            db.x('INSERT OR IGNORE INTO inbox_tickets(inbox_id,ticket_id) VALUES(?,?)', (item_id, tid))
        if i['message_id']:
            mail_merken(i['message_id'], 'ein', zu, i['document_id'])
        bump()
    return zu


def nachricht_anhaengen(tid: str, wer: str, art: str, text: str, dok_id: str | None = None, dateien: list[tuple[bytes, str, str]] | None = None,
                        at: float | None = None) -> None:
    with get_db().tx():
        for inhalt, name, mime in dateien or []:
            anhang_speichern(tid, inhalt, name, mime, wer)
        if dok_id:
            get_db().x('INSERT OR IGNORE INTO document_tickets(document_id,ticket_id) VALUES(?,?)', (dok_id, tid))
        eintrag(tid, wer, art, text, dok_id, at)
        if art in ('mieter', 'system'):
            get_db().x('UPDATE tickets SET seen_hm=0 WHERE id=?', (tid,))
        bump()


# ---------- Mehrere Meldungen auf einmal ----------
def sammel_nachricht(ids: list[str], text: str, von: dict) -> int:
    n = 0
    with get_db().tx():
        for tid in ids:
            t = meldung(tid)
            if not t:
                continue
            an_melder_senden(t, f'Nachricht zu {t["id"]}: {t["title"]}', text.replace('{Ticket}', t['id']).replace('{Titel}', t['title']), von)
            n += 1
        bump()
    return n


def sammel_gewaehrleistung(ids: list[str], an: bool, von: dict) -> int:
    with get_db().tx():
        n = sum(gewaehrleistung_setzen(t, an, von) for t in (meldung(i) for i in ids) if t)
        bump()
    return n


def anhang_zahlen() -> dict[str, int]:
    """Anzahl der Anhänge je Meldung, für die Listen (📎 n)."""
    return {r['ticket_id']: r['n'] for r in get_db().q('SELECT ticket_id, COUNT(*) n FROM attachments WHERE ticket_id IS NOT NULL GROUP BY ticket_id')}


def sammel_stand(ids: list[str], neu: str, von: dict) -> int:
    return sum(stand_setzen(t, neu, von) for t in filter(None, map(meldung, ids)))


def sammel_dringlichkeit(ids: list[str], neu: int, von: dict) -> int:
    n = 0
    for t in filter(None, map(meldung, ids)):
        if t['urgency'] != neu:
            dringlichkeit_setzen(t, neu, von)
            n += 1
    return n


def sammel_gewerk(ids: list[str], gewerk: str, von: dict) -> int:
    n = 0
    for t in filter(None, map(meldung, ids)):
        if t['trade'] != gewerk:
            feld_setzen(t, 'trade', gewerk, von)
            n += 1
    return n


def zusammenfassung_weiterleiten(t: dict, an: list[str], betreff: str, text: str, von: dict) -> int:
    """Zusammenfassung an Personen aus dem Haus (Matrix oder Email) oder an Email-Adressen; ohne Erinnerung."""
    n = 0
    with get_db().tx():
        for ziel in an:
            ziel = ziel.strip()
            p = person_nach_name(ziel) or (person_nach_email(ziel) if '@' in ziel and not ziel.startswith('@') else None)
            if p:
                nachricht_an_person(t, p, betreff, text, von, f'Zusammenfassung an {p["name"]} gesendet.')
            elif '@' in ziel and not ziel.startswith('@'):
                dok = dokument_anlegen('email', settings.mail_from, ziel, betreff, text, [t['id']], autor_id=von['id'])
                eintrag(t['id'], hm_name(von), 'hm', f'Zusammenfassung per Email an {ziel} gesendet.', dok)
            else:
                continue
            n += 1
        if n:
            bump()
    return n


def csv_export(ts: list[dict]) -> str:
    import csv
    import io
    out = io.StringIO()
    w = csv.writer(out, delimiter=';')
    w.writerow(['Ticket', 'Titel', 'Ort', 'Bereich', 'Top', 'Gemeldet von', 'Ansprechperson', 'Gewerk', 'Dringlichkeit', 'Stand', 'Gewährleistung GU', 'Ticketnummer der Hausverwaltung', 'Gemeldet am', 'Beschreibung'])
    for t in ts:
        w.writerow([t['id'], t['title'], t['room'], raum(t['room'])['area'], t['top'] if ist_top_ort(t['room']) else '', melder(t)['name'], ansprech_text(t),
                    t['trade'], DRINGLICHKEIT[t['urgency']]['kurz'], STATUS[t['status']], 'ja' if t.get('warranty') else '', t['hv_nr'], datetime.fromtimestamp(t['created']).strftime('%d.%m.%Y'), t['description']])
    return '﻿' + out.getvalue()  # BOM, damit Excel die Umlaute erkennt


# ---------- Allgemeinflächen: für alle im Haus sichtbar, damit nichts doppelt gemeldet wird ----------
def allgemein(t: dict) -> bool:
    """Meldung auf einer Allgemeinfläche (nicht Wohnung oder Balkon). Alle im Haus sehen sie samt Fotos und Namen
    (Beschluss Christian 19.12.2026), aber nur zum Lesen."""
    return not ist_top_ort(t['room'])


def allgemein_dringend() -> list[dict]:
    """Offene Meldungen auf Allgemeinflächen, die dringend sind oder bald erledigt werden sollen (Dringlichkeit 1 und 2)."""
    return sorted([t for t in meldungen("WHERE status<>'erledigt' AND urgency IN (1,2)") if allgemein(t)],
                  key=lambda t: (t['urgency'], -t['created']))


# Abgleich beim Melden: Wörter ohne Umlaute, ohne Füllwörter. Zwei Wörter gelten als gleich, wenn sie gleich anfangen und sich
# nur in der Endung unterscheiden (flackert/flackerndes, Tür/Türe, Licht/Lichter), nicht aber Waschmaschine/Waschbecken.
_FUELLWOERTER = set("""
aber alle allem allen aller alles als also am an auch auf aus bei beim bin bis bitte da dabei damit dann das dass dem den der des dessen die dies
diese diesem diesen dieser dieses doch dort du durch ein eine einem einen einer eines er es etwa etwas fuer gegen geht gibt hab habe haben hat hatte
hier ich ihr im immer in ist ja jetzt kann kein keine man mehr mein meine mich mir mit muss nach nicht noch nur ob oder ohne schon sehr sein seit sich
sie sind so sowie ueber um und uns unser unsere vom von vor war waren was weil wenn wer wie wieder wir wird wo zu zum zur mal ganz gerade leider
seitdem gestern heute morgen tag tage tagen woche wochen hallo danke liebe lieber gruesse lg bzw usw sowas wurde wurden worden werden
""".split())
AEHNLICH_GRENZE = 0.55  # ab hier fragt die App nach: „Handelt es sich um denselben Fall?“ (Wahrscheinlichkeit soll sehr hoch sein)
AEHNLICH_GRENZE_WOHNUNG = 0.6  # in der Wohnung stehen oft viele ähnliche Mängel nebeneinander (z. B. Kratzer im Parkett in mehreren Zimmern)
AEHNLICH_GRENZE_TEXT = 0.6  # Vorschläge im Posteingang HV (ohne Ort, nur zum Anklicken)
# Nennen zwei Titel verschiedene Seiten, Zimmer oder Stockwerke, ist es kaum derselbe Schaden („Fenster links undicht“ und
# „Fenster rechts undicht“): dann zählt die Ähnlichkeit nur zu einem Teil.
_GEGENSAETZE = [
    dict.fromkeys(('links', 'linke', 'linken', 'linker', 'linkes'), 'L') | dict.fromkeys(('rechts', 'rechte', 'rechten', 'rechter', 'rechtes'), 'R'),
    dict.fromkeys(('oben', 'obere', 'oberen', 'oberer'), 'O') | dict.fromkeys(('unten', 'untere', 'unteren', 'unterer'), 'U'),
    dict.fromkeys(('vorne', 'vordere', 'vorderen', 'vorderer'), 'V') | dict.fromkeys(('hinten', 'hintere', 'hinteren', 'hinterer'), 'H'),
    dict.fromkeys(('wohnzimmer', 'wz', 'wohnraum', 'wozi', 'wohnbereich'), 'WZ') | dict.fromkeys(('schlafzimmer', 'sz', 'schlafraum'), 'SZ')
    | dict.fromkeys(('kinderzimmer', 'kiz'), 'KZ') | dict.fromkeys(('kueche',), 'K') | dict.fromkeys(('bad', 'badezimmer'), 'B')
    | dict.fromkeys(('wc', 'klo', 'toilette'), 'WC') | dict.fromkeys(('flur', 'vorraum', 'diele'), 'F'),
]
_STOCK_RE = re.compile(r'\b(\d{1,2})\s*\.?\s*(?:og|stock|obergeschoss|etage)\b|\b(eg|ug|dg|erdgeschoss|untergeschoss|dachgeschoss)\b', re.I)
GEGENSATZ_FAKTOR = 0.4


def _falten(text: str) -> str:
    return (text or '').lower().replace('ß', 'ss').replace('ä', 'ae').replace('ö', 'oe').replace('ü', 'ue')


# Wörter, die im Haus dasselbe meinen
_GLEICH = {'aufzug': 'lift', 'fahrstuhl': 'lift', 'eingangstuer': 'haustuer', 'eingangstuere': 'haustuer', 'haustor': 'haustuer', 'klo': 'wc',
           'toilette': 'wc', 'lampe': 'licht', 'lampen': 'licht', 'leuchte': 'licht', 'beleuchtung': 'licht', 'fahrradraum': 'fahrradkeller'}


def _woerter(text: str) -> set[str]:
    return {_GLEICH.get(w, w) for w in re.findall(r'[a-z0-9]+', _falten(text)) if w not in _FUELLWOERTER and len(w) >= 2 or w.isdigit()}


def _gegensatz(titel_a: str, titel_b: str) -> bool:
    """Nennen beide Titel eine Seite, ein Zimmer oder ein Stockwerk, aber nicht dasselbe?"""
    wa, wb = set(re.findall(r'[a-z0-9]+', _falten(titel_a))), set(re.findall(r'[a-z0-9]+', _falten(titel_b)))
    for gruppe in _GEGENSAETZE:
        ga, gb = {gruppe[w] for w in wa if w in gruppe}, {gruppe[w] for w in wb if w in gruppe}
        if ga and gb and not ga & gb:
            return True
    sa = {(m.group(1) or m.group(2)[:1]).lower() for m in _STOCK_RE.finditer(_falten(titel_a))}
    sb = {(m.group(1) or m.group(2)[:1]).lower() for m in _STOCK_RE.finditer(_falten(titel_b))}
    return bool(sa and sb and not sa & sb)


def _passt(a: str, b: str) -> bool:
    if a == b:
        return True
    if a.isdigit() or b.isdigit() or min(len(a), len(b)) < 4:
        return False
    n = 0
    for x, y in zip(a, b, strict=False):
        if x != y:
            break
        n += 1
    return n >= 4 and n >= min(len(a), len(b)) - 1


def _gewichte(texte: list[set[str]]) -> dict[str, float]:
    """Seltene Wörter zählen mehr als solche, die in vielen Meldungen stehen (kaputt, defekt …)."""
    import math
    df: dict[str, int] = {}
    for ws in texte:
        for w in ws:
            df[w] = df.get(w, 0) + 1
    n = len(texte)
    return {w: math.log((n + 1) / (d + 1)) + 1 for w, d in df.items()}


def _deckung(a: set[str], b: set[str], idf: dict[str, float]) -> float:
    """Wie viel (gewichtet) von a sich in b wiederfindet, und umgekehrt: harmonisches Mittel beider Anteile."""
    if not a or not b:
        return 0.0
    standard = max(idf.values(), default=1.0)
    ga = sum(idf.get(w, standard) for w in a)
    gb = sum(idf.get(w, standard) for w in b)
    ta = sum(idf.get(w, standard) for w in a if any(_passt(w, v) for v in b)) / ga
    tb = sum(idf.get(w, standard) for w in b if any(_passt(w, v) for v in a)) / gb
    return 2 * ta * tb / (ta + tb) if ta + tb else 0.0


def aehnlichkeit(titel_a: str, text_a: str, titel_b: str, text_b: str, idf: dict[str, float]) -> float:
    """0 bis 1; der Titel zählt mehr als die Beschreibung."""
    ta, tb = _woerter(titel_a), _woerter(titel_b)
    alle_a, alle_b = ta | _woerter(text_a), tb | _woerter(text_b)
    wert = 0.6 * _deckung(ta, tb, idf) + 0.4 * _deckung(alle_a, alle_b, idf)
    return wert * GEGENSATZ_FAKTOR if _gegensatz(titel_a, titel_b) else wert


def _idf_aller_meldungen() -> dict[str, float]:
    return _gewichte([_woerter(f'{t["title"]} {t["description"]}') for t in get_db().q('SELECT title, description FROM tickets')])


def abgleich_kandidaten(titel: str, beschreibung: str, ort: str, top: str, p: dict, hoechstens: int | None = None) -> list[dict]:
    """Offene Meldungen, die für den Abgleich in Frage kommen: gleicher Ort (in der Wohnung auch derselbe Top und nur
    Meldungen, die p sehen darf), nach Ähnlichkeit sortiert; t['aehnlich'] = Wert 0 bis 1."""
    if ist_top_ort(ort) and not top:
        return []
    kandidaten = [t for t in meldungen("WHERE status<>'erledigt' AND room=?", (ort,))
                  if ((t['top'] == top and sichtbar(t, p)) if ist_top_ort(ort) else allgemein(t))]
    if not kandidaten:
        return []
    idf = _idf_aller_meldungen()
    for t in kandidaten:
        t['aehnlich'] = aehnlichkeit(titel, beschreibung, t['title'], t['description'], idf)
    return sorted(kandidaten, key=lambda t: -t['aehnlich'])[:hoechstens]


def aehnliche_meldungen(titel: str, beschreibung: str, ort: str, top: str, p: dict, grenze: float | None = None,
                        hoechstens: int = 3) -> list[dict]:
    """Offene Meldungen, die sehr wahrscheinlich denselben Schaden meinen (Wortsuche, ohne KI): Kandidaten wie oben mit sehr
    ähnlichem Text. Die ähnlichste zuerst."""
    if grenze is None:
        grenze = AEHNLICH_GRENZE_WOHNUNG if ist_top_ort(ort) else AEHNLICH_GRENZE
    return [t for t in abgleich_kandidaten(titel, beschreibung, ort, top, p) if t['aehnlich'] >= grenze][:hoechstens]


def aehnliche_zu_text(betreff: str, text: str, ausser: Iterable[str] = (), grenze: float = AEHNLICH_GRENZE_TEXT, hoechstens: int = 3) -> list[dict]:
    """Vorschläge für eine Email im Posteingang HV: offene Meldungen, deren Titel sich in der Email wiederfindet.
    Nennt die Email ein Top („Top 12“), zählen Meldungen aus diesem Top mehr und solche aus anderen Tops weniger."""
    schon = set(ausser)
    kandidaten = [t for t in meldungen("WHERE status<>'erledigt'") if t['id'] not in schon]
    roh = f'{betreff}\n{ohne_zitat(text)}'
    ws = _woerter(roh)
    if not kandidaten or not ws:
        return []
    tops_im_text = set(re.findall(r'\btop\s*(\d+)', _falten(roh)))
    idf = _idf_aller_meldungen()
    standard = max(idf.values(), default=1.0)
    for t in kandidaten:
        tw = _woerter(t['title'])
        gesamt = sum(idf.get(w, standard) for w in tw)
        wert = sum(idf.get(w, standard) for w in tw if any(_passt(w, v) for v in ws)) / gesamt if gesamt else 0.0
        if tops_im_text and t['top']:
            wert += 0.25 if t['top'] in tops_im_text else -0.25
        t['aehnlich'] = max(0.0, min(wert, 1.0))
    return sorted([t for t in kandidaten if t['aehnlich'] >= grenze], key=lambda t: -t['aehnlich'])[:hoechstens]


# ---------- „Habe alles kontrolliert“: jeder Haushalt bestätigt einmal ----------
def haushalt_kontrolle(top: str) -> dict | None:
    return get_db().one('SELECT * FROM household_checks WHERE top=?', (str(top),)) if top else None


def haushalt_bestaetigt(top: str) -> bool:
    k = haushalt_kontrolle(top)
    return bool(k and k['confirmed_at'])


def haushalt_von(p: dict) -> str:
    """Top der Person: aus dem Konto, sonst aus der Organisations-API (top_residents)."""
    top = str(p.get('top') or '').strip()
    return top or str(get_db().wert('SELECT top FROM top_residents WHERE person_id=? ORDER BY top LIMIT 1', (p['id'],), '') or '')


def haushalt_bestaetigen(p: dict) -> bool:
    """Für den ganzen Haushalt (Top) der Person; es zählt die erste Bestätigung."""
    top = haushalt_von(p)
    if not top:
        return False
    with get_db().tx():
        get_db().x('INSERT INTO household_checks(top, confirmed_by, confirmed_at) VALUES(?,?,?) ON CONFLICT(top) DO UPDATE SET '
                   'confirmed_by=COALESCE(household_checks.confirmed_by, excluded.confirmed_by), '
                   'confirmed_at=COALESCE(household_checks.confirmed_at, excluded.confirmed_at)', (top, p['id'], jetzt()))
        bump()
    return True


def haushalt_bewohner(top: str) -> list[dict]:
    """Wer in einem Top wohnt: aus der Organisations-API (top_residents), dazu alle mit diesem Top im Konto."""
    leute = {p['id']: p for p in top_bewohner(top)}
    for p in get_db().q("SELECT * FROM persons WHERE active=1 AND top=? AND source IN ('org','login','example')", (str(top),)):
        leute.setdefault(p['id'], p)
    return sorted(leute.values(), key=lambda p: p['name'].lower())


def haushalte() -> list[dict]:
    """Alle Haushalte mit Bewohner*innen, Zahl der Meldungen und Stand der Kontrolle. Haushalte sind die Tops aus der
    Organisations-API; gibt es (noch) keine, die Tops, die bei Personen eingetragen sind."""
    namen = {t['name']: t.get('label') or '' for t in get_db().q('SELECT name, label FROM tops WHERE active=1')}
    if not namen:
        namen = {r['top']: '' for r in get_db().q("SELECT DISTINCT top FROM persons WHERE active=1 AND top<>'' AND source IN ('org','login','example')")}
    ks = {r['top']: r for r in get_db().q('SELECT * FROM household_checks')}
    zahl = {r['top']: r['n'] for r in get_db().q("SELECT top, COUNT(*) AS n FROM tickets WHERE top<>'' GROUP BY top")}
    aus = []
    for name, label in namen.items():
        k = ks.get(name) or {}
        aus.append({'top': name, 'label': label or f'Top {name}', 'bewohner': haushalt_bewohner(name), 'meldungen': zahl.get(name, 0),
                    'bestaetigt': bool(k.get('confirmed_at')), 'confirmed_by': k.get('confirmed_by'), 'confirmed_at': k.get('confirmed_at'),
                    'reminded_at': k.get('reminded_at')})
    return sorted(aus, key=lambda h: (int(h['top']) if h['top'].isdigit() else 10**6, h['top']))


def haushalte_stand() -> tuple[int, int]:
    """(noch nicht bestätigt, alle Haushalte)."""
    hs = haushalte()
    return sum(not h['bestaetigt'] for h in hs), len(hs)


def haushalte_erinnern(tops_: list[str], betreff: str, text: str, von: dict) -> int:
    """Erinnerung an alle Bewohner*innen der Haushalte, über Matrix und Email (je nachdem, was eingetragen ist).
    {Vorname} und {Top} werden je Person ersetzt. Gibt die Zahl der Nachrichten zurück."""
    n = 0
    with get_db().tx():
        for top in tops_:
            for b in haushalt_bewohner(top):
                inhalt = text.replace('{Vorname}', vorname(b['name'])).replace('{Top}', str(top))
                dokument_anlegen('nachricht', hm_name(von), b['name'], betreff, inhalt, empfaenger_id=b['id'], autor_id=von['id'])
                n += 1
            get_db().x('INSERT INTO household_checks(top, reminded_at, reminded_by) VALUES(?,?,?) ON CONFLICT(top) DO UPDATE SET '
                       'reminded_at=excluded.reminded_at, reminded_by=excluded.reminded_by', (str(top), jetzt(), von['id']))
        bump()
    return n


def abschluss_info(t: dict) -> tuple[str, float | None] | None:
    """Wer eine abgeschlossene Meldung abgeschlossen hat und wann, für die Kopfleiste: die meldende Person (closed_by),
    sonst der letzte Eintrag „Stand geändert: … → Abgeschlossen.“ im Verlauf (Hausmeisterei)."""
    if t['status'] != 'erledigt':
        return None
    if t.get('closed_by'):
        wer = person(t['closed_by'])
        return (wer or {}).get('name', ''), t['closed_at']
    e = get_db().one('SELECT who, at FROM events WHERE ticket_id=? AND text LIKE ? ORDER BY at DESC, id DESC LIMIT 1',
                     (t['id'], f'Stand geändert:%→ {STATUS["erledigt"]}.'))
    if e:
        return e['who'], e['at']
    return ('', t['closed_at']) if t.get('closed_at') else None


# ---------- Posteingang: Fenster zum Auswählen der Meldung ----------
def suchtext(t: dict) -> str:
    """Alles, wonach man eine Meldung im Auswahlfenster finden kann: Nummer, Titel, Text, Ort, Bereich, Top, Namen, HV-Nummer, Gewerk."""
    teile = [t['id'], t['title'], t.get('description') or '', t['room'], raum(t['room'])['area'], melder(t)['name'],
             t.get('hv_nr') or '', t.get('trade') or '', t.get('alt_name') or '']
    if ist_top_ort(t['room']) and t.get('top'):
        teile += [f'top {t["top"]}', f'top{t["top"]}']
    return ' '.join(teile).casefold()


def passt_zur_suche(heuhaufen: str, suche: str) -> bool:
    """Jedes Wort der Suche muss vorkommen, egal in welcher Reihenfolge."""
    return all(w in heuhaufen for w in (suche or '').casefold().split())


def bereiche_reihenfolge() -> list[str]:
    """Bereiche (Wohnungen, Keller, Erdgeschoss …) in der Reihenfolge der Orte."""
    return list(dict.fromkeys(r['area'] or 'Sonstige Orte' for r in raeume(nur_aktive=False)))
