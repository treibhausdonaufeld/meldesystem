"""Fachlogik: Personen, Räume, Meldungen, Verlauf, Emails und Nachrichten.

Alles, was die Oberfläche, der Matrix-Bot und der Email-Eingang tun, läuft über diese Funktionen.
Jede Änderung erhöht die Versionsnummer, damit offene Seiten sich aktualisieren."""
import re
import uuid
from datetime import datetime
from typing import Iterable

from . import texts
from .config import settings
from .db import dateien_ordner, get_db
from .domain import (DRINGLICHKEIT, ERFOLG_TAGE, HVNR_RE, STATUS, TAG, TICKET_RE, gewerk_vorschlag, jetzt, reihe,
                     ticket_nr, vorname)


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
    felder = {'id': p['id'], 'name': p.get('name') or p['id'], 'authentik': p.get('authentik', ''), 'email': p.get('email', ''),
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
    with get_db().tx():
        get_db().x("UPDATE rooms SET group_name=?, group_source=? WHERE name=?", (gruppe or None, 'manual' if gruppe else '', name))
        bump()


def raum_anlegen(name: str, icon: str = '📍', bereich: str = 'Sonstige Orte', art: str = 'common') -> None:
    with get_db().tx():
        get_db().x('INSERT OR IGNORE INTO rooms(name,icon,kind,area,sort) VALUES(?,?,?,?,500)', (name.strip(), icon or '📍', art, bereich))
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
    return [r['name'] for r in get_db().q(f'SELECT name FROM rooms WHERE group_name IN ({",".join("?" * len(gr))})', gr)]


def raum_kontakt(name: str) -> dict | None:
    return gruppen_kontakt(raum(name).get('group_name'))


# ---------- Meldungen ----------
def meldung(tid: str) -> dict | None:
    t = get_db().one('SELECT * FROM tickets WHERE id=?', (tid,))
    if t:
        t['mit'] = [r['person_id'] for r in get_db().q('SELECT person_id FROM ticket_people WHERE ticket_id=?', (tid,))]
    return t


def meldungen(where: str = '', args: Iterable = ()) -> list[dict]:
    ts = get_db().q(f'SELECT * FROM tickets {where} ORDER BY created DESC', list(args))
    mit: dict[str, list[str]] = {}
    for r in get_db().q('SELECT ticket_id, person_id FROM ticket_people'):
        mit.setdefault(r['ticket_id'], []).append(r['person_id'])
    for t in ts:
        t['mit'] = mit.get(t['id'], [])
    return ts


def kontaktwege(t: dict) -> list[str]:
    return [k for k in (t.get('contact') or '').split(',') if k] or ['email']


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


def zustaendig(t: dict, pid: str) -> bool:
    g = raum(t['room']).get('group_name')
    return bool(g) and g in kontakt_gruppen(pid)


def sichtbar(t: dict, p: dict) -> bool:
    return ist_hm(p) or gehoert_zu(t, p['id']) or wohnt_mit(t, p) or zustaendig(t, p['id'])


def meldungen_von(p: dict) -> list[dict]:
    return [t for t in meldungen() if gehoert_zu(t, p['id']) or wohnt_mit(t, p)]


def meldungen_im_bereich(p: dict) -> list[dict]:
    r = raeume_von(p['id'])
    return [t for t in meldungen() if t['room'] in r]


def bearbeitbar(t: dict) -> bool:
    """MieterInnen können bearbeiten, solange offen und nicht an die HV gemeldet."""
    return t['status'] != 'erledigt' and not t['hv_mail_sent']


def ansprech(t: dict) -> dict:
    """Ansprechperson für HV und Firmen: im Top die meldende Person, auf Allgemeinflächen die der zuständigen Gruppe."""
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


def eintrag(tid: str, wer: str, art: str, text: str, dok: str | None = None, at: float | None = None) -> None:
    db = get_db()
    db.x('INSERT INTO events(ticket_id,at,who,kind,text,document_id) VALUES(?,?,?,?,?,?)', (tid, at or jetzt(), wer, art, text, dok))
    db.x('UPDATE tickets SET updated=? WHERE id=?', (jetzt(), tid))


def verlauf(tid: str) -> list[dict]:
    return get_db().q('SELECT * FROM events WHERE ticket_id=? ORDER BY at, id', (tid,))


def meldung_anlegen(p: dict, titel: str, beschreibung: str = '', ort: str = 'Sonstiges', dringlichkeit: int = 2, kontakt: list[str] | None = None,
                    dateien: list[tuple[bytes, str, str]] | None = None, quelle: str = 'web', top: str | None = None, name: str = '',
                    wer: str | None = None, at: float | None = None) -> dict:
    """Neue Meldung. dateien = [(inhalt, name, mime)]. Die Ticketnummer vergibt der Server (Top-Jahr-Nummer)."""
    db = get_db()
    at = at or jetzt()
    top = str(top if top is not None else p.get('top') or '').strip()
    with db.tx():
        jahr = datetime.fromtimestamp(at).year
        seq = _naechste_nummer(jahr)
        tid = ticket_nr(top, jahr, seq)
        dringlichkeit = dringlichkeit if dringlichkeit in DRINGLICHKEIT else 2
        wege = [k for k in (kontakt or ['matrix']) if k in ('matrix', 'email')] or ['email']
        titel = (titel or 'Ohne Titel').strip()[:200]
        db.x('INSERT INTO tickets(id,year,seq,reporter_id,reporter_name,top,title,description,room,urgency,contact,status,trade,source,created,updated,next_check) '
             'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
             (tid, jahr, seq, p['id'], name.strip(), top, titel, (beschreibung or '').strip(), (ort or 'Sonstiges').strip(), dringlichkeit, ','.join(wege),
              'neu', gewerk_vorschlag(f'{titel} {beschreibung}'), quelle, at, at, at + 14 * TAG))
        # Mitwohnende im selben Top (nur bei Meldungen in der Wohnung) bekommen die Meldung mit
        n = 0
        for inhalt, dname, mime in dateien or []:
            anhang_speichern(tid, inhalt, dname, mime, name or p['name'])
            n += 1
        weg = {'matrix': ' über den Matrix-Raum der Hausmeisterei', 'email': ' per Email'}.get(quelle, '')
        eintrag(tid, wer or name or p['name'], 'mieter', f'Meldung erstellt{weg}' + (f', {n} {"Datei" if n == 1 else "Dateien"} angehängt.' if n else '.'), at=at)
        # Allgemeinfläche: die Ansprechperson der zuständigen Gruppe erfährt per Email/Matrix davon
        gruppe = raum(ort).get('group_name')
        k = gruppen_kontakt(gruppe)
        if k and k['id'] != p['id'] and not ist_top_ort(ort):
            t = meldung(tid)
            dok = dokument_anlegen('nachricht', 'Meldesystem', k['name'], f'Neue Meldung in Deinem Bereich: {tid}',
                                   texts.neu_im_bereich(t, k, gruppe, name or p['name']), [tid], empfaenger_id=k['id'])
            eintrag(tid, 'Meldesystem', 'system', f'{k["name"]} als Ansprechperson ({gruppe}) informiert.', dok)
        if top and not p.get('top') and p.get('source') in ('org', 'login'):
            person_aendern(p['id'], top=top)
        bump()
    return meldung(tid)


# ---------- Dateien ----------
def datei_speichern(inhalt: bytes, name: str, mime: str) -> str:
    fid = uuid.uuid4().hex
    (dateien_ordner() / fid).write_bytes(inhalt)
    get_db().x('INSERT INTO files(id,name,mime,size,created) VALUES(?,?,?,?,?)', (fid, name, mime, len(inhalt), jetzt()))
    return fid


def anhang_speichern(tid: str | None, inhalt: bytes, name: str, mime: str, von: str) -> dict:
    if len(inhalt) > settings.max_upload_mb * 1024 * 1024:
        raise ValueError(f'„{name}“ ist größer als {settings.max_upload_mb} MB')
    aid = neue_id('a')
    fid = datei_speichern(inhalt, name, mime or 'application/octet-stream')
    get_db().x('INSERT INTO attachments(id,ticket_id,file_id,name,mime,size,uploaded_by,at) VALUES(?,?,?,?,?,?,?,?)',
               (aid, tid, fid, name, mime or 'application/octet-stream', len(inhalt), von, jetzt()))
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
                     message_id: str | None = None, at: float | None = None) -> str:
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
            db.x('INSERT INTO outbox(document_id,status,created) VALUES(?,?,?)', (did, 'offen', jetzt()))
    return did


def dokument(did: str) -> dict | None:
    d = get_db().one('SELECT * FROM documents WHERE id=?', (did,))
    if d:
        d['tickets'] = [r['ticket_id'] for r in get_db().q('SELECT ticket_id FROM document_tickets WHERE document_id=?', (did,))]
        d['anhaenge'] = get_db().q('SELECT a.* FROM document_attachments da JOIN attachments a ON a.id=da.attachment_id WHERE da.document_id=?', (did,))
    return d


def hm_name(p: dict) -> str:
    return f'{p["name"]} (Hausmeisterei)'


def nachricht_an_person(t: dict, ziel: dict, betreff: str, text: str, von: dict | None, wer_text: str | None = None) -> str:
    """Nachricht an eine Person aus dem Haus (Matrix oder Email, je nach Kontaktweg); steht im Verlauf."""
    dok = dokument_anlegen('nachricht', hm_name(von) if von else 'Hausmeisterei', ziel['name'], betreff, text, [t['id']], empfaenger_id=ziel.get('id'),
                           autor_id=von and von['id'])
    wege = ' und '.join({'matrix': 'Matrix', 'email': 'Email'}[k] for k in kontaktwege(t)) if gehoert_zu(t, ziel.get('id', '')) else 'Matrix oder Email'
    eintrag(t['id'], hm_name(von) if von else 'Meldesystem', 'hm' if von else 'system', wer_text or f'Nachricht an {vorname(ziel["name"])} gesendet (per {wege}).', dok)
    return dok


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
        dok = None
        for pid in benachrichtigen:
            z = person(pid)
            if z:
                dok = dokument_anlegen('nachricht', hm_name(von), z['name'], f'Nachricht zu {t["id"]}: {t["title"]}', text.replace('{Vorname}', vorname(z['name'])),
                                       [t['id']], empfaenger_id=z['id'], autor_id=von['id']) if text.strip() else None
        eintrag(t['id'], hm_name(von), 'hm', f'🧰 Hausmeister machen das: {wer}{bis_text}.{chr(10) + was if was else ""}'
                f'{chr(10) + "Benachrichtigt: " + reihe([person(i)["name"] for i in benachrichtigen if person(i)]) + "." if benachrichtigen and text.strip() else ""}', dok)
        andere = [p for p in leute if p['id'] != von['id']]
        for x in andere:
            sonst = [p['name'] for p in leute if p['id'] != x['id']]
            dokument_anlegen('nachricht', hm_name(von), x['name'], f'Aufgabe für Dich: {t["id"]}', texts.aufgabe(t, x, von, was, bis_text, sonst),
                             [t['id']], empfaenger_id=x['id'], autor_id=von['id'])
        if andere:
            eintrag(t['id'], 'Meldesystem', 'system', f'{reihe([p["name"] for p in andere])} über die übertragene Aufgabe informiert.')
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
            if not t['next_check']:
                felder['next_check'] = jetzt() + t['check_days'] * TAG
        if neu == 'gemeldet' and not t['last_hv_action']:
            felder['last_hv_action'] = jetzt()
        db.x(f'UPDATE tickets SET {",".join(f"{k}=?" for k in felder)} WHERE id=?', [*felder.values(), t['id']])
        eintrag(t['id'], hm_name(von), 'hm', f'Stand geändert: {STATUS[t["status"]]} → {STATUS[neu]}.')
        bump()
    return True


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
    erlaubt = {'trade': 'Gewerk', 'room': 'Ort', 'hv_nr': 'Nummer der HV', 'hv_reminder_days': None, 'hv_reminder_paused': None, 'title': 'Titel'}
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


def als_gesehen(t: dict) -> None:
    if not t['seen_hm'] or not t['closed_seen']:
        with get_db().tx():
            get_db().x('UPDATE tickets SET seen_hm=1, closed_seen=1 WHERE id=?', (t['id'],))
            bump()


# ---------- Aktionen der meldenden Person ----------
def mieter_bearbeiten(t: dict, p: dict, titel: str, beschreibung: str, ort: str, dringlichkeit: int | None, kontakt: list[str]) -> bool:
    if not bearbeitbar(t) or not (gehoert_zu(t, p['id']) or wohnt_mit(t, p)):
        return False
    vorher = [f'{n} vorher: {a}' for n, a, b in [('Titel', t['title'], titel), ('Beschreibung', t['description'], beschreibung), ('Ort', t['room'], ort)] if str(a).strip() != str(b).strip()]
    with get_db().tx():
        get_db().x('UPDATE tickets SET title=?, description=?, room=?, urgency=?, contact=? WHERE id=?',
                   (titel.strip(), beschreibung.strip(), ort.strip(), t['urgency'] if t['prio_locked'] or not dringlichkeit else dringlichkeit,
                    ','.join(k for k in kontakt if k in ('matrix', 'email')) or t['contact'], t['id']))
        eintrag(t['id'], p['name'], 'mieter', 'Meldung bearbeitet.' + ('\n' + '\n'.join(vorher) if vorher else ''))
        bump()
    return True


def abschliessen_durch_melder(t: dict, p: dict, notiz: str = '') -> None:
    with get_db().tx():
        get_db().x("UPDATE tickets SET status='erledigt', next_check=NULL, closed_by=?, closed_at=?, closed_note=?, closed_seen=0 WHERE id=?",
                   (p['id'], jetzt(), notiz.strip(), t['id']))
        get_db().x('DELETE FROM banner_dismissed WHERE ticket_id=?', (t['id'],))
        eintrag(t['id'], p['name'], 'mieter', 'Als abgeschlossen markiert.' + (f'\n{notiz.strip()}' if notiz.strip() else ''))
        bump()


def wieder_oeffnen(t: dict, p: dict, notiz: str) -> None:
    with get_db().tx():
        get_db().x("UPDATE tickets SET status=?, next_check=?, closed_by=NULL, closed_at=NULL, closed_note='', closed_seen=1, seen_hm=0 WHERE id=?",
                   ('gemeldet' if t['last_hv_action'] else 'neu', jetzt() + t['check_days'] * TAG, t['id']))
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


def faellige_nachfragen(p: dict) -> list[dict]:
    return [t for t in meldungen_von(p) if t['status'] != 'erledigt' and t['next_check'] and t['next_check'] <= jetzt()]


# ---------- Erfolgsbanner und Erinnerungen ----------
def erfolge(pid: str) -> list[dict]:
    grenze = jetzt() - ERFOLG_TAGE * TAG
    return meldungen("WHERE status='erledigt' AND closed_by IS NOT NULL AND closed_at>? AND id NOT IN (SELECT ticket_id FROM banner_dismissed WHERE person_id=?)", (grenze, pid))


def erfolg_wegklicken(tid: str, pid: str) -> None:
    get_db().x('INSERT OR IGNORE INTO banner_dismissed(ticket_id,person_id) VALUES(?,?)', (tid, pid))


def faellige_hv_erinnerungen() -> list[dict]:
    return meldungen("WHERE status='gemeldet' AND hv_reminder_paused=0 AND hv_mail_sent=1 AND last_hv_action IS NOT NULL AND last_hv_action + hv_reminder_days*86400 <= ?", (jetzt(),))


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
        for tid in dict.fromkeys(TICKET_RE.findall(absatz)):
            if tid in ticket_ids and tid not in treffer:
                hv = HVNR_RE.search(absatz)
                info = re.sub(r'\s*(?:Unsere\s+)?(?:Vorgangs|Ticket|Auftrags|Bearbeitungs)(?:nummer|nr\.?)\s*:?\s*\S+', '', absatz, count=1, flags=re.I)
                info = re.sub(r'^Zu\s+\d{2,3}-\d{4}-\d{3,}\s*(\([^)]*\))?\s*:?\s*', '', info.strip(), flags=re.I).strip()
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
                        wer: dict | None = None) -> list[str]:
    """Hängt eine Antwort an die Meldungen: Verlauf, HV-Nummer, Stand und Erinnerungsfrist."""
    db = get_db()
    abschnitte = abschnitte_je_ticket(text, ticket_ids)
    kurz = ohne_zitat(text)
    fertig = []
    with db.tx():
        for tid in ticket_ids:
            t = meldung(tid)
            if not t:
                continue
            nr = HVNR_RE.search(kurz)
            x = abschnitte.get(tid) or {'info': kurz, 'hvNr': nr.group(1) if nr else ''}
            felder: dict = {}
            if x['hvNr']:
                felder['hv_nr'] = x['hvNr']
            if von_hv:
                felder['last_hv_action'] = jetzt()
                if t['status'] == 'neu':
                    felder['status'] = 'gemeldet'
            if felder:
                db.x(f'UPDATE tickets SET {",".join(f"{k}=?" for k in felder)} WHERE id=?', [*felder.values(), tid])
            db.x('INSERT OR IGNORE INTO document_tickets(document_id,ticket_id) VALUES(?,?)', (dok_id, tid))
            eintrag(tid, 'Hausverwaltung' if von_hv else absender, 'hv' if von_hv else 'system',
                    (x['info'] or 'Antwort (siehe Email).') + (f'\nVorgangsnummer der HV: {x["hvNr"]}' if x['hvNr'] else ''), dok_id, at)
            eintrag(tid, hm_name(wer) if wer else 'Meldesystem', 'system',
                    'Email von Hand zugeordnet.' if wer else 'Antwort der Hausverwaltung automatisch zugeordnet.')
            fertig.append(tid)
        bump()
    return fertig


def posteingang_zuordnen(item_id: str, ticket_ids: list[str], von: dict) -> list[str]:
    db = get_db()
    i = db.one('SELECT * FROM inbox WHERE id=?', (item_id,))
    if not i:
        return []
    with db.tx():
        zu = hv_antwort_zuordnen(ticket_ids, i['document_id'], i['body'], i['at'], bool(i['from_hv']), i['sender'], von)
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
            m = melder(t)
            ziel = person(t['reporter_id']) or m
            nachricht_an_person(t, {**ziel, 'name': m['name']}, f'Nachricht zu {t["id"]}: {t["title"]}',
                                text.replace('{Vorname}', m['vorname']).replace('{Ticket}', t['id']).replace('{Titel}', t['title']), von)
            n += 1
        bump()
    return n


def csv_export(ts: list[dict]) -> str:
    import csv
    import io
    out = io.StringIO()
    w = csv.writer(out, delimiter=';')
    w.writerow(['Ticket', 'Titel', 'Ort', 'Bereich', 'Top', 'Gemeldet von', 'Ansprechperson', 'Gewerk', 'Dringlichkeit', 'Stand', 'Nummer der HV', 'Gemeldet am', 'Beschreibung'])
    for t in ts:
        w.writerow([t['id'], t['title'], t['room'], raum(t['room'])['area'], t['top'] if ist_top_ort(t['room']) else '', melder(t)['name'], ansprech_text(t),
                    t['trade'], DRINGLICHKEIT[t['urgency']]['kurz'], STATUS[t['status']], t['hv_nr'], datetime.fromtimestamp(t['created']).strftime('%d.%m.%Y'), t['description']])
    return '﻿' + out.getvalue()  # BOM, damit Excel die Umlaute erkennt
