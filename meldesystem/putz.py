"""Putzsystem: Putztätigkeiten, Material und Lager, Verteilung der Putzdienste, Minga, Putzmeldungen, Statistik.

Plan und Entscheidungen: docs/putzsystem-plan.md. Kurz:
  - Mitglieder der Gruppen eines Gemeinschaftsraums erfassen Tätigkeiten (sofort aktiv), die UG Reinigung alle.
  - Der Planer legt Dienste bis zum Horizont an, nie näher als der Vorlauf, und verteilt sie gewichtet zufällig
    (Fairness nach Minuten der letzten 8 Wochen × Vorlieben) auf alle Mitglieder, außer Ausgenommenen und Pausierenden.
  - Überfällig nach 50 % der Zeit bis zum nächsten Termin, dann tägliche Erinnerung; beim nächsten Termin verpasst.
  - Jede Person sieht alle Dienste, kann sie übernehmen und als erledigt melden; zuteilen kann nur die UG Reinigung.

Termine sind Tage (date, in der Datenbank JJJJ-MM-TT). "Heute" kommt aus domain.jetzt(), damit Tests die Uhr stellen können."""
import calendar
import csv
import io
import logging
import random
from datetime import date, datetime, timedelta

from . import domain, store
from .config import settings
from .db import get_db

log = logging.getLogger('meldesystem.putz')

FAIRNESS_TAGE = 56
GEWICHT_MATERIAL, GEWICHT_RAUM, GEWICHT_TAETIGKEIT = 1.0, 1.0, 2.0
VERSCHIEBEN_TAGE = 3  # Ablehnung kurz vor dem Termin: neue Fälligkeit frühestens heute + 3
ABSENDER = 'Putzsystem'
_zufall = random.Random()

HAEUFIGKEIT = {'weekly': 'Wöchentlich', 'interval': 'Alle … Tage', 'monthly': 'Einmal im Monat', 'minga': 'Minga (gemeinsame Putzaktion)'}
FENSTER = {'woche': 'Irgendwann in der Woche (bis Sonntag)', 'tag': 'An einem festen Tag', 'monat': 'Irgendwann im Monat'}
WOCHENTAGE_LANG = ['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag', 'Sonntag']
STATUS = {'geplant': 'Offen', 'erledigt': 'Erledigt', 'beanstandet': 'Nicht ordentlich erledigt', 'verpasst': 'Verpasst',
          'ausgefallen': 'Ausgefallen', 'abgesagt': 'Abgesagt'}
PROBLEME = {'fehlt': 'fehlt', 'leer': 'ist leer', 'kaputt': 'ist kaputt'}


# ---------- Zeit ----------
def heute() -> date:
    return date.fromtimestamp(domain.jetzt())


def tag(d: date | str | None) -> date | None:
    if d is None or d == '':
        return None
    return d if isinstance(d, date) else date.fromisoformat(str(d)[:10])


def iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def tag_text(d: date | str | None, kurz: bool = False) -> str:
    d = tag(d)
    if not d:
        return ''
    return f'{domain.WOCHENTAGE[d.weekday()]} {d.strftime("%d.%m." if kurz else "%d.%m.%Y")}'


def _monatsende(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def _wochenanfang(d: date) -> date:
    return d - timedelta(days=d.weekday())


# ---------- Einstellungen (UG Reinigung in der App, Startwerte aus der Umgebung) ----------
def einstellungen() -> dict:
    e = store.kv_get('putz.einstellungen') or {}
    return {'erinnerung_uhrzeit': int(e.get('erinnerung_uhrzeit', settings.putz_erinnerung_uhrzeit)),
            'lager_raum': e.get('lager_raum') or settings.putz_lager_raum,
            'vorlauf': int(e.get('vorlauf', settings.putz_vorlauf_tage)),
            'horizont': int(e.get('horizont', settings.putz_horizont_tage)),
            'gruppe_tage': int(e.get('gruppe_tage', settings.putz_gruppe_tage)),
            'automatik': bool(e.get('automatik', settings.putz_automatik))}


def einstellungen_setzen(p: dict, **werte) -> None:
    _admin_pruefen(p)
    e = {**einstellungen(), **{k: v for k, v in werte.items() if v is not None}}
    e['erinnerung_uhrzeit'] = max(0, min(23, int(e['erinnerung_uhrzeit'])))
    e['vorlauf'] = max(0, int(e['vorlauf']))
    e['horizont'] = max(e['vorlauf'] + 1, int(e['horizont']))
    e['automatik'] = bool(e['automatik'])
    store.kv_set('putz.einstellungen', e)
    store.bump()


# ---------- Rechte ----------
class KeinRecht(PermissionError):
    pass


def ist_admin(p: dict | None) -> bool:
    """UG Reinigung (PUTZ_GROUPS, mit Untergruppen): Koordination und Verwaltung des Putzsystems."""
    if not p or not p.get('active', 1):
        return False
    ziel = set(settings.putz_groups)
    return any(ziel & set(store._vorfahren(g['name'])) for g in store.gruppen_von(p['id']))


def _admin_pruefen(p: dict | None) -> None:
    if not ist_admin(p):
        raise KeinRecht('Nur für die UG Reinigung.')


def admins() -> list[dict]:
    return [p for p in store.mitglieder() if ist_admin(p)]


def putz_raeume() -> list[dict]:
    """Gemeinschaftsräume (nur dort wird geputzt)."""
    return get_db().q("SELECT * FROM rooms WHERE active=1 AND kind='common' ORDER BY area, sort, name")


def raeume_als_mitglied(pid: str) -> list[str]:
    """Gemeinschaftsräume, deren zuständige Gruppen die Person als Mitglied hat (jede Rolle)."""
    return [r['room'] for r in get_db().q(
        "SELECT DISTINCT rg.room FROM room_groups rg JOIN memberships m ON m.group_name=rg.group_name JOIN rooms r ON r.name=rg.room "
        "WHERE m.person_id=? AND r.kind='common' AND r.active=1 ORDER BY rg.room", (pid,))]


def raeume_fuer(p: dict) -> list[str]:
    """Räume, deren Tätigkeiten eine Person pflegen darf: die ihrer Gruppen; die UG Reinigung alle (auch ohne Gruppe)."""
    return [r['name'] for r in putz_raeume()] if ist_admin(p) else raeume_als_mitglied(p['id'])


def darf_taetigkeiten(p: dict, raum: str) -> bool:
    return raum in raeume_fuer(p)


def darf_kommentieren(p: dict, d: dict) -> bool:
    return ist_admin(p) or d['room'] in raeume_als_mitglied(p['id'])


# ---------- Personen-Pool, Pause, Ausnahme ----------
def pool() -> list[dict]:
    """Alle Mitglieder (authentik-Gruppe „Mitglieder“ laut Org-API). Solange die API das noch nicht geliefert hat:
    alle aktiven Personen aus dem Haus."""
    db = get_db()
    if db.wert("SELECT COUNT(*) FROM persons WHERE active=1 AND member_kind='mitglied'", (), 0):
        return db.q("SELECT * FROM persons WHERE active=1 AND member_kind='mitglied' ORDER BY name COLLATE NOCASE")
    return store.mitglieder()


def ausgenommen(p: dict, am: date | None = None) -> bool:
    am = am or heute()
    return bool(p.get('cleaning_exempt')) and (not p.get('cleaning_exempt_until') or tag(p['cleaning_exempt_until']) >= am)


def pausiert(p: dict, am: date | None = None) -> bool:
    am = am or heute()
    von, bis = tag(p.get('cleaning_pause_from')), tag(p.get('cleaning_pause_until'))
    return bool(von and bis and von <= am <= bis)


def pause_setzen(p: dict, von: date | None, bis: date | None) -> int:
    """Selbst gesetzte Pause (höchstens PUTZ_PAUSE_MAX_WOCHEN). Eingetragene Dienste in der Pause werden weitergegeben."""
    if von and bis:
        if bis < von:
            raise ValueError('Das Ende der Pause liegt vor dem Anfang.')
        if (bis - von).days > settings.putz_pause_max_wochen * 7:
            raise ValueError(f'Eine Pause darf höchstens {settings.putz_pause_max_wochen} Wochen dauern.')
    else:
        von = bis = None
    with get_db().tx():
        store.person_aendern(p['id'], cleaning_pause_from=iso(von), cleaning_pause_until=iso(bis))
        n = 0
        if von:
            for d in dienste("WHERE d.status='geplant' AND d.person_id=? AND d.minga_id IS NULL AND d.due>=? AND d.earliest<=?", (p['id'], iso(von), iso(bis))):
                ablehnen(d['id'], store.person(p['id']), 'Pause', verschieben=False)
                n += 1
        store.bump()
    return n


def ausnahme_setzen(admin: dict, pid: str, an: bool, grund: str = '', bis: date | None = None) -> None:
    _admin_pruefen(admin)
    with get_db().tx():
        store.person_aendern(pid, cleaning_exempt=int(an), cleaning_exempt_reason=(grund or '').strip() if an else '',
                             cleaning_exempt_until=iso(bis) if an else None, cleaning_exempt_by=admin['id'] if an else None)
        if an:
            for d in dienste("WHERE d.status='geplant' AND d.person_id=? AND d.minga_id IS NULL", (pid,)):
                ablehnen(d['id'], store.person(pid), 'vom Putzdienst ausgenommen', verschieben=False, wer=admin['name'])
        store.bump()


def ausgenommene() -> list[dict]:
    return [p for p in pool() if p.get('cleaning_exempt')]


def pausierende() -> list[dict]:
    return [p for p in pool() if p.get('cleaning_pause_until') and tag(p['cleaning_pause_until']) >= heute()]


# ---------- Vorlieben ----------
def vorlieben(pid: str) -> dict[tuple[str, str], str]:
    return {(r['kind'], r['ref']): r['mode'] for r in get_db().q('SELECT * FROM cleaning_prefs WHERE person_id=?', (pid,))}


def vorlieben_setzen(pid: str, art: str, modus: str, refs: list) -> None:
    """Ersetzt alle Vorlieben einer Art (material | room | task) mit einem Modus (gern | nicht)."""
    if art not in ('material', 'room', 'task') or modus not in ('gern', 'nicht'):
        raise ValueError('Unbekannte Vorliebe')
    with get_db().tx():
        get_db().x('DELETE FROM cleaning_prefs WHERE person_id=? AND kind=? AND mode=?', (pid, art, modus))
        for ref in dict.fromkeys(str(r) for r in refs or []):
            get_db().x('INSERT OR REPLACE INTO cleaning_prefs(person_id,kind,ref,mode) VALUES(?,?,?,?)', (pid, art, ref, modus))
        store.bump()


# ---------- Material und Lager ----------
def materialien(nur_aktive: bool = True) -> list[dict]:
    ms = get_db().q(f'SELECT * FROM materials {"WHERE active=1" if nur_aktive else ""} ORDER BY name COLLATE NOCASE')
    offen: dict[int, list[dict]] = {}
    for r in get_db().q("SELECT * FROM material_reports WHERE status='offen' ORDER BY at"):
        offen.setdefault(r['material_id'], []).append(r)
    for m in ms:
        m['meldungen'] = offen.get(m['id'], [])
        m['einkaufen'] = bool(m['meldungen'] and any(r['problem'] in ('fehlt', 'leer') for r in m['meldungen'])) or (
            m['stock'] is not None and m['min_stock'] is not None and m['stock'] < m['min_stock'])
    return ms


def material(mid: int) -> dict | None:
    return next((m for m in materialien(False) if m['id'] == int(mid)), None)


def material_anlegen(name: str, p: dict | None, art: str = 'verbrauch', einheit: str = 'Stück') -> int:
    name = ' '.join((name or '').split())[:60]
    if not name:
        raise ValueError('Bitte einen Namen für das Material angeben.')
    db = get_db()
    with db.tx():
        alt = db.one('SELECT id FROM materials WHERE name=? COLLATE NOCASE', (name,))
        if alt:
            db.x('UPDATE materials SET active=1 WHERE id=?', (alt['id'],))
            return alt['id']
        cur = db.x('INSERT INTO materials(name,kind,unit,created_by,created) VALUES(?,?,?,?,?)',
                   (name, art if art in ('verbrauch', 'geraet') else 'verbrauch', einheit or 'Stück', p and p['id'], domain.jetzt()))
        store.bump()
        return cur.lastrowid


def material_aendern(admin: dict, mid: int, **felder) -> None:
    _admin_pruefen(admin)
    erlaubt = {k: v for k, v in felder.items() if k in ('name', 'kind', 'unit', 'min_stock', 'active', 'state')}
    if erlaubt:
        with get_db().tx():
            get_db().x(f'UPDATE materials SET {",".join(f"{k}=?" for k in erlaubt)} WHERE id=?', [*erlaubt.values(), mid])
            store.bump()


def bestand_buchen(admin: dict, mid: int, art: str, menge: int, notiz: str = '') -> int:
    """eingekauft (+menge), verbraucht (−menge) oder inventur (Bestand = menge). Nur die UG Reinigung."""
    _admin_pruefen(admin)
    db = get_db()
    with db.tx():
        alt = db.wert('SELECT stock FROM materials WHERE id=?', (mid,)) or 0
        neu = {'eingekauft': alt + menge, 'verbraucht': max(0, alt - menge), 'inventur': menge}[art]
        db.x('UPDATE materials SET stock=? WHERE id=?', (neu, mid))
        db.x('INSERT INTO material_stock_events(material_id,at,person_id,delta,kind,note) VALUES(?,?,?,?,?,?)',
             (mid, domain.jetzt(), admin['id'], neu - alt, art, notiz.strip()))
        if art == 'eingekauft':
            db.x("UPDATE material_reports SET status='erledigt', done_by=?, done_at=? WHERE material_id=? AND status='offen' AND problem IN ('fehlt','leer')",
                 (admin['id'], domain.jetzt(), mid))
            db.x("UPDATE materials SET state='ok' WHERE id=? AND state IN ('leer','knapp')", (mid,))
        store.bump()
    return neu


def bestand_verlauf(mid: int) -> list[dict]:
    return get_db().q('SELECT e.*, p.name AS person FROM material_stock_events e LEFT JOIN persons p ON p.id=e.person_id WHERE material_id=? ORDER BY at DESC', (mid,))


def material_melden(mid: int, problem: str, p: dict, notiz: str = '') -> int:
    """Fehlendes, leeres oder kaputtes Material melden: kommt auf die Liste der UG Reinigung (Matrix-Kanal)."""
    if problem not in PROBLEME:
        raise ValueError('Unbekanntes Problem')
    m = material(mid)
    if not m:
        raise ValueError('Unbekanntes Material')
    db = get_db()
    with db.tx():
        cur = db.x('INSERT INTO material_reports(material_id,person_id,at,problem,note) VALUES(?,?,?,?,?)', (mid, p['id'], domain.jetzt(), problem, notiz.strip()))
        db.x('UPDATE materials SET state=? WHERE id=?', ({'fehlt': 'leer', 'leer': 'leer', 'kaputt': 'kaputt'}[problem], mid))
        _ug_info(f'Material: {m["name"]} {PROBLEME[problem]}',
                 f'🧴 {p["name"]} meldet: {m["name"]} {PROBLEME[problem]}.' + (f'\n„{notiz.strip()}“' if notiz.strip() else '')
                 + f'\n\n{settings.public_url}/putzen/material')
        store.bump()
        return cur.lastrowid


def material_meldung_erledigt(admin: dict, rid: int) -> None:
    _admin_pruefen(admin)
    db = get_db()
    with db.tx():
        r = db.one('SELECT * FROM material_reports WHERE id=?', (rid,))
        if not r:
            return
        db.x("UPDATE material_reports SET status='erledigt', done_by=?, done_at=? WHERE id=?", (admin['id'], domain.jetzt(), rid))
        if not db.wert("SELECT COUNT(*) FROM material_reports WHERE material_id=? AND status='offen'", (r['material_id'],), 0):
            db.x("UPDATE materials SET state='ok' WHERE id=?", (r['material_id'],))
        store.bump()


def einkaufsliste() -> list[dict]:
    return [m for m in materialien() if m['einkaufen']]


def material_probleme(material_ids: list[int]) -> list[dict]:
    """Materialien einer Tätigkeit, die gerade als fehlend, leer oder kaputt gemeldet sind (Hinweis am Dienst)."""
    ids = {int(i) for i in material_ids}
    return [m for m in materialien() if m['id'] in ids and m['state'] in ('leer', 'kaputt')]


# ---------- Tätigkeiten ----------
def _taetigkeit_ergaenzen(ts: list[dict]) -> list[dict]:
    if not ts:
        return ts
    mat: dict[int, list[int]] = {}
    for r in get_db().q('SELECT task_id, material_id FROM cleaning_task_materials'):
        mat.setdefault(r['task_id'], []).append(r['material_id'])
    namen = {m['id']: m['name'] for m in materialien(False)}
    for t in ts:
        t['material_ids'] = mat.get(t['id'], [])
        t['material'] = [namen[i] for i in t['material_ids'] if i in namen]
        t['haeufigkeit'] = haeufigkeit_text(t)
    return ts


def taetigkeit(tid: int) -> dict | None:
    ts = _taetigkeit_ergaenzen(get_db().q('SELECT * FROM cleaning_tasks WHERE id=?', (tid,)))
    if not ts:
        return None
    t = ts[0]
    t['dateien'] = get_db().q('SELECT * FROM cleaning_task_files WHERE task_id=? ORDER BY at', (tid,))
    return t


def taetigkeiten(raum: str | None = None, nur_aktive: bool = True, mit_einmalig: bool = False) -> list[dict]:
    bed, args = [], []
    if raum:
        bed.append('room=?')
        args.append(raum)
    if nur_aktive:
        bed.append('active=1')
    if not mit_einmalig:
        bed.append("freq<>'once'")
    return _taetigkeit_ergaenzen(get_db().q(f'SELECT * FROM cleaning_tasks {"WHERE " + " AND ".join(bed) if bed else ""} ORDER BY room, title COLLATE NOCASE', args))


def haeufigkeit_text(t: dict) -> str:
    f = t['freq']
    if f == 'minga':
        return 'Bei der Minga'
    if f == 'once':
        return 'Einmalig'
    if f == 'interval':
        n = t.get('interval_days') or 7
        text = f'Alle {n} Tage'
    elif f == 'weekly':
        jede = t.get('every_weeks') or 1
        wann = 'Woche' if jede == 1 else f'{jede}. Woche' if jede > 2 else '2 Wochen'
        text = f'Jede {wann}' if t.get('window') == 'woche' else f'Jeden {WOCHENTAGE_LANG[t.get("weekday") or 0]}' + ('' if jede == 1 else f' (jede {jede}. Woche)')
        if t.get('window') == 'woche':
            text += ', irgendwann bis Sonntag'
        return text
    else:
        regel = t.get('month_rule') or 'any'
        if regel == 'any':
            return 'Einmal im Monat, irgendwann'
        art, _, wert = regel.partition(':')
        if art == 'day':
            return f'Einmal im Monat, am {wert}.'
        return f'Einmal im Monat, am {"ersten" if art == "first" else "letzten"} {WOCHENTAGE_LANG[int(wert)]}'
    if t.get('window') == 'woche':
        text += ', irgendwann in der Woche'
    return text


def taetigkeit_speichern(p: dict, daten: dict, tid: int | None = None) -> int:
    """Neue oder geänderte Tätigkeit; sofort aktiv (ohne Freigabe). Material: Liste von IDs oder neuen Namen."""
    alt = taetigkeit(tid) if tid else None
    raum = (daten.get('room') or (alt or {}).get('room') or '').strip()
    if not darf_taetigkeiten(p, raum) and not (alt and alt['freq'] == 'once' and ist_admin(p)):
        raise KeinRecht('Du kannst nur Tätigkeiten für die Räume Deiner Gruppen erfassen.')
    titel = ' '.join((daten.get('title') or '').split())[:80]
    if not titel:
        raise ValueError('Bitte einen kurzen Titel angeben.')
    freq = daten.get('freq') or 'weekly'
    if freq not in ('interval', 'weekly', 'monthly', 'minga', 'once'):
        raise ValueError('Unbekannte Häufigkeit')
    minuten = max(1, min(600, int(daten.get('minutes') or 30)))
    fenster = daten.get('window') or ('monat' if freq == 'monthly' and (daten.get('month_rule') or 'any') == 'any' else 'woche' if freq in ('weekly', 'interval') else 'tag')
    if freq == 'monthly' and (daten.get('month_rule') or 'any') == 'any':
        fenster = 'monat'
    felder = {'room': raum, 'title': titel, 'description': (daten.get('description') or '').strip(), 'instructions': (daten.get('instructions') or '').strip(),
              'minutes': minuten, 'freq': freq,
              'interval_days': max(1, int(daten.get('interval_days') or 7)) if freq == 'interval' else None,
              'weekday': int(daten.get('weekday') or 0) % 7 if freq == 'weekly' else None,
              'every_weeks': max(1, int(daten.get('every_weeks') or 1)) if freq == 'weekly' else 1,
              'month_rule': (daten.get('month_rule') or 'any') if freq == 'monthly' else None, 'window': fenster, 'updated': domain.jetzt()}
    db = get_db()
    with db.tx():
        if alt:
            db.x(f'UPDATE cleaning_tasks SET {",".join(f"{k}=?" for k in felder)} WHERE id=?', [*felder.values(), tid])
        else:
            felder.update(created_by=p['id'], created=domain.jetzt(), ticket_id=daten.get('ticket_id'))
            tid = db.x(f'INSERT INTO cleaning_tasks({",".join(felder)}) VALUES({",".join("?" * len(felder))})', list(felder.values())).lastrowid
        ids = []
        for m in daten.get('materials') or []:
            ids.append(int(m) if str(m).isdigit() else material_anlegen(str(m), p))
        db.x('DELETE FROM cleaning_task_materials WHERE task_id=?', (tid,))
        for mid in dict.fromkeys(ids):
            db.x('INSERT OR IGNORE INTO cleaning_task_materials(task_id,material_id) VALUES(?,?)', (tid, mid))
        store.bump()
    return tid


def taetigkeit_deaktivieren(p: dict, tid: int) -> int:
    """Tätigkeit beenden (bleibt für die Statistik); noch offene, nicht fällige Dienste werden abgesagt."""
    t = taetigkeit(tid)
    if not t or not darf_taetigkeiten(p, t['room']):
        raise KeinRecht('Keine Berechtigung')
    db = get_db()
    with db.tx():
        db.x('UPDATE cleaning_tasks SET active=0, updated=? WHERE id=?', (domain.jetzt(), tid))
        n = 0
        for d in dienste("WHERE d.task_id=? AND d.status='geplant' AND d.minga_id IS NULL", (tid,)):
            _absagen(d, p['name'], 'Tätigkeit beendet')
            n += 1
        store.bump()
    return n


def taetigkeit_datei(p: dict, tid: int, inhalt: bytes, name: str, mime: str) -> str:
    t = taetigkeit(tid)
    if not t or not darf_taetigkeiten(p, t['room']):
        raise KeinRecht('Keine Berechtigung')
    if len(inhalt) > settings.max_upload_mb * 1024 * 1024:
        raise ValueError(f'„{name}“ ist größer als {settings.max_upload_mb} MB')
    with get_db().tx():
        fid = store.datei_speichern(inhalt, name, mime or 'application/octet-stream')
        get_db().x('INSERT INTO cleaning_task_files(task_id,file_id,name,mime,uploaded_by,at) VALUES(?,?,?,?,?,?)',
                   (tid, fid, name, mime or 'application/octet-stream', p['id'], domain.jetzt()))
        store.bump()
    return fid


def taetigkeit_datei_entfernen(p: dict, tid: int, fid: str) -> None:
    t = taetigkeit(tid)
    if not t or not darf_taetigkeiten(p, t['room']):
        raise KeinRecht('Keine Berechtigung')
    with get_db().tx():
        get_db().x('DELETE FROM cleaning_task_files WHERE task_id=? AND file_id=?', (tid, fid))
        store.bump()


def ist_taetigkeits_datei(fid: str) -> bool:
    return bool(get_db().one('SELECT 1 FROM cleaning_task_files WHERE file_id=?', (fid,)))


# ---------- Termine ----------
def _monats_termin(jahr: int, monat: int, regel: str) -> date:
    erster = date(jahr, monat, 1)
    art, _, wert = (regel or 'any').partition(':')
    if art == 'day':
        return erster.replace(day=min(int(wert or 1), calendar.monthrange(jahr, monat)[1]))
    if art == 'first':
        return erster + timedelta(days=(int(wert) - erster.weekday()) % 7)
    if art == 'last':
        ende = _monatsende(erster)
        return ende - timedelta(days=(ende.weekday() - int(wert)) % 7)
    return erster


def naechster_termin(t: dict, nach: date, inklusiv: bool = False) -> date | None:
    """Nächster planmäßiger Termin einer Tätigkeit nach (bzw. ab) einem Tag."""
    f = t['freq']
    if f == 'interval':
        return nach if inklusiv else nach + timedelta(days=t.get('interval_days') or 7)
    if f == 'weekly':
        jede = max(1, t.get('every_weeks') or 1)
        anker = _wochenanfang(date.fromtimestamp(t['created']))
        d = nach if inklusiv else nach + timedelta(days=1)
        for _ in range(7 * jede + 7):
            if d.weekday() == (t.get('weekday') or 0) and ((_wochenanfang(d) - anker).days // 7) % jede == 0:
                return d
            d += timedelta(days=1)
        return None
    if f == 'monthly':
        j, m = nach.year, nach.month
        for _ in range(3):
            d = _monats_termin(j, m, t.get('month_rule') or 'any')
            if d > nach or (inklusiv and d == nach):
                return d
            j, m = (j + 1, 1) if m == 12 else (j, m + 1)
    return None


def fenster(t: dict, geplant: date) -> tuple[date, date]:
    """(frühestens, fällig) eines Termins nach dem Zeitfenster der Tätigkeit."""
    w = t.get('window') or 'tag'
    if t['freq'] == 'monthly' and (t.get('month_rule') or 'any') == 'any':
        w = 'monat'
    if w == 'woche':
        anfang = _wochenanfang(geplant)
        return anfang, anfang + timedelta(days=6)
    if w == 'monat':
        return geplant.replace(day=1), _monatsende(geplant)
    return geplant, geplant


def grenzen(t: dict, geplant: date, faellig: date) -> tuple[date, date]:
    """(überfällig ab, verpasst ab): überfällig nach PUTZ_UEBERFAELLIG_ANTEIL (50 %) der Zeit bis zum nächsten Termin,
    verpasst beim nächsten Termin."""
    nxt = naechster_termin(t, geplant)
    schluss = fenster(t, nxt)[1] if nxt else faellig + timedelta(days=14)
    spanne = max(2, (schluss - faellig).days)
    return faellig + timedelta(days=max(1, int(spanne * settings.putz_ueberfaellig_anteil))), faellig + timedelta(days=spanne)


# ---------- Sperrzeiten ----------
def sperrzeiten(nur_kommende: bool = False) -> list[dict]:
    return get_db().q(f'SELECT * FROM cleaning_blackouts {"WHERE date_until>=?" if nur_kommende else ""} ORDER BY date_from',
                      (iso(heute()),) if nur_kommende else ())


def in_sperrzeit(d: date) -> bool:
    return bool(get_db().one('SELECT 1 FROM cleaning_blackouts WHERE date_from<=? AND date_until>=?', (iso(d), iso(d))))


def sperrzeit_anlegen(admin: dict, titel: str, von: date, bis: date) -> int:
    """Zeitraum ohne Putzplan; bereits eingetragene Dienste darin werden abgesagt (mit Info an die Personen)."""
    _admin_pruefen(admin)
    if bis < von:
        raise ValueError('Das Ende liegt vor dem Anfang.')
    db = get_db()
    with db.tx():
        sid = db.x('INSERT INTO cleaning_blackouts(title,date_from,date_until,created_by,created) VALUES(?,?,?,?,?)',
                   ((titel or 'Sperrzeit').strip(), iso(von), iso(bis), admin['id'], domain.jetzt())).lastrowid
        for d in dienste("WHERE d.status='geplant' AND d.minga_id IS NULL AND d.planned>=? AND d.planned<=? AND d.ticket_id IS NULL", (iso(von), iso(bis))):
            _absagen(d, admin['name'], f'Sperrzeit „{titel}“', benachrichtigen=True)
        store.bump()
    return sid


def sperrzeit_loeschen(admin: dict, sid: int) -> None:
    _admin_pruefen(admin)
    with get_db().tx():
        get_db().x('DELETE FROM cleaning_blackouts WHERE id=?', (sid,))
        store.bump()


# ---------- Dienste lesen ----------
DIENST_SQL = ('SELECT d.*, t.title, t.room, t.minutes AS estimate, t.freq, t.description, t.instructions, t.window, '
              'p.name AS person_name, b.name AS done_by_name FROM cleaning_duties d JOIN cleaning_tasks t ON t.id=d.task_id '
              'LEFT JOIN persons p ON p.id=d.person_id LEFT JOIN persons b ON b.id=d.done_by ')


def dienste(where: str = '', args: tuple | list = (), order: str = 'ORDER BY d.due, d.id') -> list[dict]:
    ds = get_db().q(f'{DIENST_SQL}{where} {order}', args)
    h = heute()
    for d in ds:
        d['ueberfaellig'] = d['status'] == 'geplant' and bool(d['overdue_at']) and tag(d['overdue_at']) <= h
        d['faellig'] = d['status'] == 'geplant' and tag(d['due']) <= h
        d['dauer'] = d['minutes'] if d['minutes'] is not None else d['estimate']
    return ds


def dienst(did: int) -> dict | None:
    ds = dienste('WHERE d.id=?', (did,))
    if not ds:
        return None
    d = ds[0]
    d['material_ids'] = [r['material_id'] for r in get_db().q('SELECT material_id FROM cleaning_task_materials WHERE task_id=?', (d['task_id'],))]
    return d


def meine_dienste(pid: str, alle: bool = False) -> list[dict]:
    if alle:
        return dienste('WHERE d.person_id=? OR d.done_by=?', (pid, pid), 'ORDER BY d.due DESC, d.id DESC')
    return dienste("WHERE d.status='geplant' AND d.person_id=?", (pid,))


def offene_dienste() -> list[dict]:
    return dienste("WHERE d.status='geplant'")


def unverteilte_dienste() -> list[dict]:
    return dienste("WHERE d.status='geplant' AND d.person_id IS NULL")


def verlauf(did: int) -> list[dict]:
    return get_db().q('SELECT * FROM cleaning_duty_events WHERE duty_id=? ORDER BY at, id', (did,))


def kommentare(did: int) -> list[dict]:
    return get_db().q('SELECT c.*, p.name AS person FROM cleaning_duty_comments c LEFT JOIN persons p ON p.id=c.person_id WHERE duty_id=? ORDER BY at, id', (did,))


def _ereignis(did: int, wer: str, art: str, text: str = '') -> None:
    get_db().x('INSERT INTO cleaning_duty_events(duty_id,at,who,kind,text) VALUES(?,?,?,?,?)', (did, domain.jetzt(), wer, art, text))


# ---------- Benachrichtigungen ----------
def link_dienst(did: int) -> str:
    return f'{settings.public_url}/putzen/dienst/{did}'


def _nachricht(pid: str | None, betreff: str, text: str) -> str | None:
    p = store.person(pid) if pid else None
    if not p:
        return None
    ruht = store.in_nachtruhe(p)
    return store.dokument_anlegen('nachricht', ABSENDER, p['name'], betreff, text, empfaenger_id=p['id'],
                                  nicht_vor=store.nachtruhe_ende(p) if ruht else None)


def _kanal(gruppe: str | None, betreff: str, text: str) -> bool:
    kanal = store.gruppen_matrix_raum(gruppe) if settings.matrix_enabled and gruppe else ''
    if kanal:
        store.dokument_anlegen('nachricht', ABSENDER, kanal, betreff, text)
    return bool(kanal)


def _ug_info(betreff: str, text: str) -> None:
    """An die UG Reinigung: in ihren Matrix-Kanal, ohne Kanal als Direktnachricht an ihre Mitglieder."""
    gruppe = get_db().wert(f'SELECT name FROM groups WHERE name IN ({",".join("?" * len(settings.putz_groups))}) AND active=1',
                           settings.putz_groups) if settings.putz_groups else None
    if _kanal(gruppe or (settings.putz_groups or [None])[0], betreff, text):
        return
    for p in admins():
        _nachricht(p['id'], betreff, text)


def _dienst_text(d: dict) -> str:
    wann = f'am {tag_text(d["due"])}' if d['earliest'] == d['due'] else f'zwischen {tag_text(d["earliest"], True)} und {tag_text(d["due"])}'
    mat = taetigkeit(d['task_id'])['material']
    return f'*{d["room"]}: {d["title"]}* {wann} (ca. {d["dauer"]} min' + (f', Material: {", ".join(mat)}' if mat else '') + ')'


def _eingetragen_info(d: dict, weitergegeben: bool = False, von: str = '') -> None:
    p = store.person(d['person_id'])
    if not p:
        return
    zusatz = ' (weitergegeben, weil die ursprünglich eingetragene Person nicht kann)' if weitergegeben else (f' (zugeteilt von {von})' if von else '')
    _nachricht(p['id'], f'Putzdienst: {d["room"]} – {d["title"]}',
               f'🧹 Hallo {domain.vorname(p["name"])}, Du bist für {_dienst_text(d)} eingetragen{zusatz}.\n'
               f'Erledigt melden oder ablehnen: {link_dienst(d["id"])}')
    get_db().x('UPDATE cleaning_duties SET assigned_at=? WHERE id=?', (domain.jetzt(), d['id']))


# ---------- Verteilung ----------
def belastung(tage: int = FAIRNESS_TAGE) -> dict[str, float]:
    """Minuten je Person (geplant oder erledigt) der letzten Wochen, Grundlage der Fairness."""
    seit = iso(heute() - timedelta(days=tage))
    aus: dict[str, float] = {}
    for r in get_db().q("SELECT COALESCE(d.done_by, d.person_id) AS pid, SUM(COALESCE(d.minutes, t.minutes)) AS m FROM cleaning_duties d "
                        "JOIN cleaning_tasks t ON t.id=d.task_id WHERE d.status IN ('geplant','erledigt') AND d.due>=? "
                        "AND COALESCE(d.done_by, d.person_id) IS NOT NULL GROUP BY 1", (seit,)):
        aus[r['pid']] = float(r['m'] or 0)
    return aus


def kandidaten(d: dict, nur: set[str] | None = None) -> list[tuple[dict, float]]:
    """Wer kommt für einen Dienst in Frage, mit Gewicht (Fairness × Vorliebe)."""
    db = get_db()
    am = tag(d['due'])
    abgelehnt = {r['person_id'] for r in db.q('SELECT person_id FROM cleaning_declines WHERE duty_id=?', (d['id'],))}
    material_ids = {str(r['material_id']) for r in db.q('SELECT material_id FROM cleaning_task_materials WHERE task_id=?', (d['task_id'],))}
    am_tag = set() if d.get('minga_id') else {r['person_id'] for r in db.q(
        "SELECT person_id FROM cleaning_duties WHERE status='geplant' AND planned=? AND person_id IS NOT NULL AND id<>?", (d['planned'], d['id']))}
    prefs: dict[str, dict] = {}
    for r in db.q('SELECT * FROM cleaning_prefs'):
        prefs.setdefault(r['person_id'], {})[(r['kind'], r['ref'])] = r['mode']
    leute = [p for p in pool() if (nur is None or p['id'] in nur) and p['id'] not in abgelehnt and p['id'] not in am_tag
             and not ausgenommen(p, am) and not pausiert(p, am)]
    last = belastung()
    werte = [last.get(p['id'], 0.0) for p in leute]
    schnitt = (sum(werte) / len(werte)) if werte else 0.0
    aus = []
    for p in leute:
        v = prefs.get(p['id'], {})
        if v.get(('task', str(d['task_id']))) == 'nicht' or v.get(('room', d['room'])) == 'nicht' or any(v.get(('material', m)) == 'nicht' for m in material_ids):
            continue
        minuten = last.get(p['id'], 0.0)
        seit = (domain.jetzt() - (p.get('created') or 0)) / domain.TAG
        if seit < FAIRNESS_TAGE:  # neue Mitglieder: neutraler Start mit dem Durchschnitt für die Zeit vor dem Eintritt
            minuten += schnitt * (FAIRNESS_TAGE - max(0.0, seit)) / FAIRNESS_TAGE
        fair = 1.0 / (1.0 + minuten / schnitt) if schnitt > 0 else 1.0
        gern = 1.0 + GEWICHT_MATERIAL * any(v.get(('material', m)) == 'gern' for m in material_ids) \
            + GEWICHT_RAUM * (v.get(('room', d['room'])) == 'gern') + GEWICHT_TAETIGKEIT * (v.get(('task', str(d['task_id']))) == 'gern')
        aus.append((p, fair * gern))
    return aus


def verteilen(did: int, nur: set[str] | None = None, weitergegeben: bool = False, benachrichtigen: bool = True) -> dict | None:
    """Wählt gewichtet zufällig eine Person für einen Dienst. Findet sich niemand, erfährt es die UG Reinigung."""
    d = dienst(did)
    if not d or d['status'] != 'geplant':
        return None
    leute = kandidaten(d, nur)
    with get_db().tx():
        if not leute:
            get_db().x('UPDATE cleaning_duties SET person_id=NULL WHERE id=?', (did,))
            _ereignis(did, ABSENDER, 'eingetragen', 'Niemand gefunden – an die UG Reinigung.')
            if not d.get('minga_id'):
                _ug_info(f'Putzdienst ohne Person: {d["room"]} – {d["title"]}',
                         f'⚠️ Für {_dienst_text(d)} hat sich niemand gefunden. Bitte zuteilen: {link_dienst(did)}')
                _kanal(store.raum(d['room']).get('group_name'), f'Putzdienst ohne Person: {d["title"]}',
                       f'⚠️ Für {_dienst_text(d)} hat sich niemand gefunden. Wer übernimmt? {link_dienst(did)}')
            store.bump()
            return None
        p = _zufall.choices([x for x, _ in leute], weights=[w for _, w in leute], k=1)[0]
        get_db().x('UPDATE cleaning_duties SET person_id=?, group_name=NULL, assigned_at=? WHERE id=?', (p['id'], domain.jetzt(), did))
        _ereignis(did, ABSENDER, 'eingetragen', f'{p["name"]} eingetragen' + (' (weitergegeben).' if weitergegeben else '.'))
        if benachrichtigen:
            _eingetragen_info(dienst(did), weitergegeben)
        store.bump()
    return p


def dienst_anlegen(t: dict, geplant: date, minga_id: int | None = None, ticket_id: str | None = None,
                   frueh: date | None = None, faellig: date | None = None, ueber: date | None = None, schluss: date | None = None) -> int:
    if frueh is None or faellig is None:
        frueh, faellig = fenster(t, geplant)
    if ueber is None and schluss is None and not minga_id and t['freq'] not in ('once', 'minga'):
        ueber, schluss = grenzen(t, geplant, faellig)
    return get_db().x('INSERT INTO cleaning_duties(task_id,minga_id,ticket_id,planned,earliest,due,overdue_at,close_at,created) VALUES(?,?,?,?,?,?,?,?,?)',
                      (t['id'], minga_id, ticket_id, iso(geplant), iso(frueh), iso(faellig), iso(ueber), iso(schluss), domain.jetzt())).lastrowid


def _naechster_plantermin(t: dict, start: date) -> date | None:
    """Termin, den der Planer für eine Tätigkeit als nächstes anlegen würde (None: es gibt schon einen offenen Dienst)."""
    letzte = get_db().one('SELECT * FROM cleaning_duties WHERE task_id=? AND minga_id IS NULL ORDER BY planned DESC, id DESC LIMIT 1', (t['id'],))
    if letzte and letzte['status'] == 'geplant' and tag(letzte['due']) >= heute():
        return None  # höchstens ein noch nicht fälliger Dienst je Tätigkeit
    if letzte:
        basis = date.fromtimestamp(letzte['done_at']) if t['freq'] == 'interval' and letzte['done_at'] else tag(letzte['planned'])
        nxt = naechster_termin(t, basis)
    else:
        nxt = naechster_termin(t, start, inklusiv=True)
    if nxt and nxt < start:
        nxt = naechster_termin(t, start, inklusiv=True)
    for _ in range(400):
        if not nxt or not in_sperrzeit(nxt):
            break
        nxt = naechster_termin(t, nxt)
    return nxt


def automatik() -> bool:
    """Automatisches Anlegen und Verteilen der regelmäßigen Dienste (zum Start aus, die UG Reinigung schaltet es ein)."""
    return einstellungen()['automatik']


def planen(erzwingen: bool = False) -> int:
    """Legt für alle regelmäßigen Tätigkeiten die nächsten Dienste an (bis zum Horizont, nie näher als der Vorlauf)
    und verteilt sie. Nur mit eingeschalteter Automatik (oder erzwingen). Gibt die Zahl neuer Dienste zurück."""
    if not (automatik() or erzwingen):
        return 0
    e = einstellungen()
    start, ende = heute() + timedelta(days=e['vorlauf']), heute() + timedelta(days=e['horizont'])
    n = 0
    for t in taetigkeiten():
        if t['freq'] not in ('interval', 'weekly', 'monthly'):
            continue
        nxt = _naechster_plantermin(t, start)
        if nxt and nxt <= ende:
            with get_db().tx():
                did = dienst_anlegen(t, nxt)
                _ereignis(did, ABSENDER, 'eingetragen', f'Dienst für {tag_text(nxt)} angelegt.')
            verteilen(did)
            n += 1
    if n:
        store.bump()
    return n


def vorschau(weitere: int = 3) -> list[dict]:
    """Was der Planer jetzt anlegen würde, ohne etwas zu speichern oder zu verteilen: je regelmäßiger Tätigkeit der
    nächste Termin mit Fenster und die folgenden Termine; dazu, wer derzeit dafür in Frage käme."""
    e = einstellungen()
    start, ende = heute() + timedelta(days=e['vorlauf']), heute() + timedelta(days=e['horizont'])
    menschen = [p for p in pool() if not ausgenommen(p) and not pausiert(p)]
    aus = []
    for t in taetigkeiten():
        if t['freq'] not in ('interval', 'weekly', 'monthly'):
            continue
        nxt = _naechster_plantermin(t, start)
        offen = None if nxt else get_db().one("SELECT * FROM cleaning_duties WHERE task_id=? AND status='geplant' AND minga_id IS NULL "
                                               'ORDER BY planned DESC LIMIT 1', (t['id'],))
        folgende, x = [], nxt
        for _ in range(weitere):
            x = naechster_termin(t, x) if x else None
            if not x:
                break
            folgende.append(x)
        nicht = {r['person_id'] for r in get_db().q(
            "SELECT person_id FROM cleaning_prefs WHERE mode='nicht' AND ((kind='task' AND ref=?) OR (kind='room' AND ref=?) OR (kind='material' "
            "AND ref IN (SELECT CAST(material_id AS TEXT) FROM cleaning_task_materials WHERE task_id=?)))", (str(t['id']), t['room'], t['id']))}
        frueh, faellig = fenster(t, nxt) if nxt else (None, None)
        aus.append({'task': t, 'termin': nxt, 'frueh': frueh, 'faellig': faellig, 'im_horizont': bool(nxt and nxt <= ende),
                    'folgende': folgende, 'offen': offen, 'kandidaten': sum(1 for p in menschen if p['id'] not in nicht)})
    aus.sort(key=lambda v: (v['termin'] or date.max, v['task']['room'], v['task']['title']))
    return aus


# ---------- Aktionen an Diensten ----------
def _absagen(d: dict, wer: str, grund: str, benachrichtigen: bool = False) -> None:
    get_db().x("UPDATE cleaning_duties SET status='abgesagt' WHERE id=?", (d['id'],))
    _ereignis(d['id'], wer, 'abgesagt', grund)
    if benachrichtigen and d.get('person_id'):
        _nachricht(d['person_id'], f'Putzdienst abgesagt: {d["title"]}', f'🧹 Dein Putzdienst {_dienst_text(d)} entfällt ({grund}).')


def ablehnen(did: int, p: dict, grund: str = '', verschieben: bool = True, wer: str | None = None) -> dict | None:
    """„Kann ich nicht“: der Dienst geht sofort an jemand anderen. Liegt die Fälligkeit näher als 3 Tage, wird sie
    verschoben (überfällig und verpasst rücken mit). Ablehnungen sind nicht begrenzt."""
    d = dienst(did)
    if not d or d['status'] != 'geplant' or d['person_id'] != p['id']:
        raise ValueError('Diesen Dienst kannst Du nicht ablehnen.')
    db = get_db()
    with db.tx():
        db.x('INSERT OR REPLACE INTO cleaning_declines(duty_id,person_id,at,reason) VALUES(?,?,?,?)', (did, p['id'], domain.jetzt(), (grund or '').strip()))
        _ereignis(did, wer or p['name'], 'abgelehnt', f'{p["name"]} kann nicht' + (f': {grund.strip()}' if (grund or '').strip() else '.'))
        neu_faellig = heute() + timedelta(days=VERSCHIEBEN_TAGE)
        if verschieben and not d.get('minga_id') and tag(d['due']) < neu_faellig:
            delta = (neu_faellig - tag(d['due'])).days
            verschoben = {k: iso(tag(d[k]) + timedelta(days=delta)) if d[k] else None for k in ('due', 'overdue_at', 'close_at')}
            db.x('UPDATE cleaning_duties SET due=?, overdue_at=?, close_at=?, earliest=MIN(earliest, ?) WHERE id=?',
                 (verschoben['due'], verschoben['overdue_at'], verschoben['close_at'], iso(heute()), did))
            _ereignis(did, ABSENDER, 'verschoben', f'Fällig neu: {tag_text(neu_faellig)}.')
        db.x('UPDATE cleaning_duties SET person_id=NULL WHERE id=?', (did,))
        neu = verteilen(did, weitergegeben=True) if not d.get('minga_id') else None
        store.bump()
    return neu


def uebernehmen(did: int, p: dict) -> None:
    """Jede Person kann jeden offenen Dienst von sich aus übernehmen; die bisher eingetragene Person ist dann frei."""
    d = dienst(did)
    if not d or d['status'] != 'geplant':
        raise ValueError('Dieser Dienst ist nicht mehr offen.')
    if d['person_id'] == p['id']:
        return
    with get_db().tx():
        get_db().x('UPDATE cleaning_duties SET person_id=?, group_name=NULL, assigned_at=? WHERE id=?', (p['id'], domain.jetzt(), did))
        _ereignis(did, p['name'], 'übernommen', f'{p["name"]} übernimmt' + (f' (statt {d["person_name"]}).' if d['person_name'] else '.'))
        if d['person_id']:
            _nachricht(d['person_id'], f'Putzdienst übernommen: {d["title"]}',
                       f'🧹 {p["name"]} hat Deinen Putzdienst {_dienst_text(d)} übernommen. Du bist frei – danke!')
        store.bump()


def abgeben(did: int, p: dict) -> None:
    """Bei der Minga: eine Aufgabe wieder freigeben (andere können sie nehmen)."""
    d = dienst(did)
    if not d or d['status'] != 'geplant' or (d['person_id'] != p['id'] and not ist_admin(p)):
        raise ValueError('Diesen Dienst kannst Du nicht abgeben.')
    with get_db().tx():
        get_db().x('UPDATE cleaning_duties SET person_id=NULL WHERE id=?', (did,))
        _ereignis(did, p['name'], 'abgegeben', 'Wieder frei.')
        store.bump()


def zuteilen(admin: dict, did: int, pid: str | None) -> None:
    """Nur die UG Reinigung teilt Dienste anderen Personen zu."""
    _admin_pruefen(admin)
    d = dienst(did)
    if not d or d['status'] != 'geplant':
        raise ValueError('Dieser Dienst ist nicht mehr offen.')
    ziel = store.person(pid) if pid else None
    with get_db().tx():
        get_db().x('UPDATE cleaning_duties SET person_id=?, group_name=NULL, assigned_at=? WHERE id=?', (pid or None, domain.jetzt(), did))
        _ereignis(did, admin['name'], 'zugeteilt', f'Zugeteilt an {ziel["name"]}.' if ziel else 'Zuteilung aufgehoben.')
        if ziel and ziel['id'] != admin['id'] and not d.get('minga_id'):
            _eingetragen_info(dienst(did), von=admin['name'])
        store.bump()


def erledigen(did: int, p: dict, minuten: int | None = None, notiz: str = '') -> None:
    """Erledigt melden (jede Person; auch überfällige Dienste bis zum Schließen). Die Dauer ist mit der Schätzung vorbelegt."""
    d = dienst(did)
    if not d or d['status'] != 'geplant':
        raise ValueError('Dieser Dienst ist nicht mehr offen.')
    # früher erledigen ist erlaubt; der nächste Termin rechnet bei „alle … Tage“ ab dem Erledigt-Tag
    m = max(1, min(600, int(minuten))) if minuten else d['estimate']
    db = get_db()
    with db.tx():
        db.x("UPDATE cleaning_duties SET status='erledigt', done_at=?, done_by=?, minutes=?, note=? WHERE id=?",
             (domain.jetzt(), p['id'], m, (notiz or '').strip(), did))
        _ereignis(did, p['name'], 'erledigt', f'Erledigt in {m} min' + (f'. {notiz.strip()}' if (notiz or '').strip() else '.'))
        if d['person_id'] and d['person_id'] != p['id']:
            _nachricht(d['person_id'], f'Putzdienst erledigt: {d["title"]}', f'✨ {p["name"]} hat Deinen Putzdienst {_dienst_text(d)} erledigt. Danke!')
        if d['ticket_id']:
            _meldung_schliessen(d['ticket_id'], p, f'Erledigt von {p["name"]}.', f'✨ Hallo {{Vorname}}, Deine Putzmeldung ist erledigt: {d["title"]} ({d["room"]}). Danke fürs Melden!')
        store.bump()


def kommentieren(did: int, p: dict, text: str, nicht_ordentlich: bool = False) -> None:
    """UG Reinigung und Raumgruppe kommentieren Dienste oder markieren sie als „nicht ordentlich erledigt“ (selten;
    die Zeit zählt dann nicht in der Statistik)."""
    d = dienst(did)
    if not d or not darf_kommentieren(p, d):
        raise KeinRecht('Kommentieren können die UG Reinigung und die Gruppe des Raums.')
    text = (text or '').strip()
    if not text:
        raise ValueError('Bitte einen Kommentar schreiben.')
    if nicht_ordentlich and d['status'] != 'erledigt':
        raise ValueError('Nur erledigte Dienste können beanstandet werden.')
    db = get_db()
    with db.tx():
        db.x('INSERT INTO cleaning_duty_comments(duty_id,person_id,at,text,failed) VALUES(?,?,?,?,?)', (did, p['id'], domain.jetzt(), text, int(nicht_ordentlich)))
        if nicht_ordentlich:
            db.x("UPDATE cleaning_duties SET status='beanstandet' WHERE id=?", (did,))
            _ereignis(did, p['name'], 'beanstandet', f'Nicht ordentlich erledigt: {text}')
        wer = d['done_by'] or d['person_id']
        if wer and wer != p['id']:
            _nachricht(wer, f'{"Beanstandung" if nicht_ordentlich else "Kommentar"} zu Deinem Putzdienst: {d["title"]}',
                       f'{"⚠️ Nicht ordentlich erledigt" if nicht_ordentlich else "💬 Kommentar"} von {p["name"]} zu {_dienst_text(d)}:\n„{text}“\n{link_dienst(did)}')
        store.bump()


# ---------- Hintergrund: schließen, erinnern, Gruppen-Rückfall ----------
def schliessen() -> int:
    """Beim nächsten planmäßigen Termin: offene Dienste als verpasst schließen."""
    n = 0
    with get_db().tx():
        for d in dienste("WHERE d.status='geplant' AND d.minga_id IS NULL AND d.close_at IS NOT NULL AND d.close_at<=?", (iso(heute()),)):
            get_db().x("UPDATE cleaning_duties SET status='verpasst' WHERE id=?", (d['id'],))
            _ereignis(d['id'], ABSENDER, 'verpasst', 'Nicht erledigt, als verpasst geschlossen.')
            if d['ticket_id']:
                _ug_info(f'Putzmeldung nicht erledigt: {d["title"]}',
                         f'⚠️ Der einmalige Dienst zur Putzmeldung {d["ticket_id"]} ({_dienst_text(d)}) wurde nicht erledigt und ist zurück bei der UG Reinigung.\n'
                         f'{settings.public_url}/putzen/meldungen')
                get_db().x("UPDATE tickets SET status='neu' WHERE id=? AND status<>'erledigt'", (d['ticket_id'],))
            n += 1
        if n:
            store.bump()
    return n


def erinnern() -> int:
    """Überfällige Dienste: täglich eine Erinnerung zur eingestellten Uhrzeit (Nachtruhe geht vor)."""
    jetzt = datetime.fromtimestamp(domain.jetzt())
    if jetzt.hour < einstellungen()['erinnerung_uhrzeit']:
        return 0
    n = 0
    h = iso(heute())
    with get_db().tx():
        for d in dienste("WHERE d.status='geplant' AND d.minga_id IS NULL AND d.person_id IS NOT NULL AND d.overdue_at<=? "
                         "AND (d.reminded_on IS NULL OR d.reminded_on<>?)", (h, h)):
            _nachricht(d['person_id'], f'Erinnerung Putzdienst: {d["title"]}',
                       f'⏰ {_dienst_text(d)} war bis {tag_text(d["due"])} fällig. Schon erledigt? Dann bitte kurz melden – '
                       f'oder ablehnen, wenn Du nicht kannst: {link_dienst(d["id"])}')
            get_db().x('UPDATE cleaning_duties SET reminded_on=?, reminders=reminders+1 WHERE id=?', (h, d['id']))
            _ereignis(d['id'], ABSENDER, 'erinnert', f'Erinnerung an {d["person_name"]}.')
            n += 1
        if n:
            store.bump()
    return n


def vortag_setzen(p: dict, an: bool) -> None:
    """Profil: Erinnerung am Vortag eines Dienstes (bzw. am letzten Tag des Fensters) ein/aus."""
    get_db().x('UPDATE persons SET cleaning_remind_eve=? WHERE id=?', (1 if an else 0, p['id']))
    store.bump()


def vortag_erinnern() -> int:
    """Wer es im Profil eingestellt hat, bekommt am Tag vor der Fälligkeit eine Erinnerung (zur eingestellten Uhrzeit)."""
    jetzt = datetime.fromtimestamp(domain.jetzt())
    if jetzt.hour < einstellungen()['erinnerung_uhrzeit']:
        return 0
    morgen = iso(heute() + timedelta(days=1))
    n = 0
    with get_db().tx():
        for d in dienste("WHERE d.status='geplant' AND d.minga_id IS NULL AND d.person_id IS NOT NULL AND d.due=? AND d.eve_reminded=0 "
                         "AND d.person_id IN (SELECT id FROM persons WHERE cleaning_remind_eve=1)", (morgen,)):
            _nachricht(d['person_id'], f'Morgen fällig: {d["title"]}',
                       f'🧹 Erinnerung: {_dienst_text(d)} ist morgen ({tag_text(d["due"])}) fällig. {link_dienst(d["id"])}')
            get_db().x('UPDATE cleaning_duties SET eve_reminded=1 WHERE id=?', (d['id'],))
            _ereignis(d['id'], ABSENDER, 'erinnert', f'Erinnerung am Vortag an {d["person_name"]}.')
            n += 1
    return n


def gruppen_rueckfall() -> int:
    """An eine Gruppe vergeben und niemand übernimmt: nach PUTZ_GRUPPE_TAGE zurück an die UG Reinigung."""
    grenze = domain.jetzt() - einstellungen()['gruppe_tage'] * domain.TAG
    n = 0
    with get_db().tx():
        for d in dienste("WHERE d.status='geplant' AND d.group_name IS NOT NULL AND d.person_id IS NULL AND d.assigned_at<=?", (grenze,)):
            get_db().x('UPDATE cleaning_duties SET group_name=NULL WHERE id=?', (d['id'],))
            _ereignis(d['id'], ABSENDER, 'zugeteilt', f'Niemand aus {d["group_name"]} hat übernommen – zurück an die UG Reinigung.')
            _ug_info(f'Zurück an die UG Reinigung: {d["title"]}',
                     f'↩️ Niemand aus {d["group_name"]} hat {_dienst_text(d)} übernommen. Bitte neu vergeben: {link_dienst(d["id"])}')
            n += 1
        if n:
            store.bump()
    return n


def hintergrund() -> dict:
    """Aus der Worker-Schleife: Planen höchstens stündlich (nur mit Automatik), Schließen, Rückfall und Erinnerungen bei jedem Lauf."""
    aus = {}
    if not settings.putz_enabled:
        return aus
    zuletzt = store.kv_get('putz.geplant_um') or 0
    if automatik() and domain.jetzt() - zuletzt >= 3600:
        store.kv_set('putz.geplant_um', domain.jetzt())
        aus['geplant'] = planen()
    aus['verpasst'] = schliessen()
    aus['rueckfall'] = gruppen_rueckfall()
    aus['erinnert'] = erinnern()
    aus['vortag'] = vortag_erinnern()
    return aus


# ---------- Putzmeldungen ----------
def putzmeldungen(offen: bool = True) -> list[dict]:
    return store.meldungen("WHERE kind='putz'" + (" AND status<>'erledigt'" if offen else ''))


def neue_putzmeldung_info(t: dict, von: str) -> None:
    _ug_info(f'Neue Putzmeldung {t["id"]}', f'🧽 Neue Putzmeldung von {von}: {t["title"]} ({t["room"]})'
             + (f'\n{t["description"]}' if t['description'] else '') + f'\n\n{settings.public_url}/putzen/meldungen')


def _meldung_schliessen(tid: str, p: dict, notiz: str, nachricht: str) -> None:
    t = store.meldung(tid)
    if not t or t['status'] == 'erledigt':
        return
    db = get_db()
    db.x("UPDATE tickets SET status='erledigt', next_check=NULL, closed_by=?, closed_at=?, closed_note=?, closed_seen=1 WHERE id=?",
         (p['id'], domain.jetzt(), notiz, tid))
    store.eintrag(tid, f'{p["name"]} (UG Reinigung)' if ist_admin(p) else p['name'], 'hm', f'Abgeschlossen: {notiz}')
    m = store.melder(t)
    dok = store.dokument_anlegen('nachricht', 'UG Reinigung', m['name'], f'Putzmeldung {tid}: {t["title"]}', nachricht.replace('{Vorname}', m['vorname']),
                                 [tid], empfaenger_id=t['reporter_id'])
    store.eintrag(tid, ABSENDER, 'system', f'{m["vorname"]} informiert.', dok)


def meldung_zu_taetigkeit(admin: dict, tid: str, daten: dict) -> int:
    """Aus einer Putzmeldung eine regelmäßige Tätigkeit machen; die Meldung ist damit abgeschlossen."""
    _admin_pruefen(admin)
    t = store.meldung(tid)
    if not t or t.get('kind') != 'putz':
        raise ValueError('Keine Putzmeldung')
    with get_db().tx():
        task = taetigkeit_speichern(admin, {'room': t['room'], 'title': t['title'], 'description': t['description'], **daten, 'ticket_id': tid})
        _meldung_schliessen(tid, admin, f'Als regelmäßige Tätigkeit übernommen ({haeufigkeit_text(taetigkeit(task))}).',
                            f'🧹 Hallo {{Vorname}}, danke für Deine Putzmeldung „{t["title"]}“! Die UG Reinigung hat daraus eine regelmäßige Putztätigkeit '
                            f'gemacht: {haeufigkeit_text(taetigkeit(task))}.')
        store.bump()
    return task


def meldung_einmalig(admin: dict, tid: str, ziel: str, wert: str | None, faellig: date, minuten: int = 30, titel: str = '',
                     materialien_: list | None = None) -> int:
    """Putzmeldung einmalig vergeben: an eine Gruppe (ein Mitglied übernimmt), eine bestimmte oder eine zufällige Person.
    Der 7-Tage-Vorlauf gilt hier nicht; die UG Reinigung wählt die Fälligkeit."""
    _admin_pruefen(admin)
    t = store.meldung(tid)
    if not t or t.get('kind') != 'putz':
        raise ValueError('Keine Putzmeldung')
    if ziel not in ('gruppe', 'person', 'zufall') or (ziel != 'zufall' and not wert):
        raise ValueError('Bitte wählen, an wen der Dienst geht.')
    h = heute()
    faellig = max(faellig, h)
    spanne = max(1, (faellig - h).days)
    db = get_db()
    with db.tx():
        task_id = db.x("INSERT INTO cleaning_tasks(room,title,description,minutes,freq,window,ticket_id,created_by,created) VALUES(?,?,?,?,'once','tag',?,?,?)",
                       (t['room'], (titel or t['title'])[:80], t['description'], max(1, int(minuten or 30)), tid, admin['id'], domain.jetzt())).lastrowid
        for mid in materialien_ or []:
            db.x('INSERT OR IGNORE INTO cleaning_task_materials(task_id,material_id) VALUES(?,?)',
                 (task_id, int(mid) if str(mid).isdigit() else material_anlegen(str(mid), admin)))
        did = dienst_anlegen(taetigkeit(task_id), h, ticket_id=tid, frueh=h, faellig=faellig,
                             ueber=faellig + timedelta(days=max(1, spanne // 2)), schluss=faellig + timedelta(days=2 * spanne))
        _ereignis(did, admin['name'], 'eingetragen', f'Aus Putzmeldung {tid}.')
        db.x("UPDATE tickets SET status='gemeldet' WHERE id=?", (tid,))
        if ziel == 'gruppe':
            db.x('UPDATE cleaning_duties SET group_name=?, assigned_at=? WHERE id=?', (wert, domain.jetzt(), did))
            _ereignis(did, admin['name'], 'zugeteilt', f'An die Gruppe {wert} vergeben.')
            d = dienst(did)
            if not _kanal(wert, f'Wer übernimmt? {d["title"]}', f'🧽 Putzmeldung für {wert}: {_dienst_text(d)}. Wer übernimmt? {link_dienst(did)}'):
                for m in db.q('SELECT person_id FROM memberships WHERE group_name=?', (wert,)):
                    _nachricht(m['person_id'], f'Wer übernimmt? {d["title"]}', f'🧽 Putzmeldung für {wert}: {_dienst_text(d)}. Wer übernimmt? {link_dienst(did)}')
            wer = f'die Gruppe {wert}'
        elif ziel == 'person':
            zuteilen(admin, did, wert)
            wer = (store.person(wert) or {}).get('name', wert)
        else:
            p = verteilen(did)
            wer = p['name'] if p else 'niemand (keine Person verfügbar)'
        store.eintrag(tid, f'{admin["name"]} (UG Reinigung)', 'hm', f'Einmaliger Putzdienst bis {tag_text(faellig)} an {wer} vergeben.')
        store.bump()
    return did


def meldung_ablehnen(admin: dict, tid: str, notiz: str) -> None:
    _admin_pruefen(admin)
    with get_db().tx():
        _meldung_schliessen(tid, admin, notiz.strip() or 'Ohne Putzdienst abgeschlossen.',
                            'Hallo {Vorname}, danke für Deine Putzmeldung. Die UG Reinigung hat sie abgeschlossen'
                            + (f': {notiz.strip()}' if notiz.strip() else '.'))
        store.bump()


def meldung_zu_schaden(admin: dict, tid: str) -> None:
    """Kein Putzthema: wird zur Schadensmeldung für die Hausmeisterei."""
    _admin_pruefen(admin)
    with get_db().tx():
        get_db().x("UPDATE tickets SET kind='schaden', seen_hm=0, next_check=? WHERE id=?", (domain.jetzt() + 14 * domain.TAG, tid))
        store.eintrag(tid, f'{admin["name"]} (UG Reinigung)', 'hm', 'Kein Putzthema: an die Hausmeisterei weitergegeben (jetzt Schadensmeldung).')
        store.bump()


# ---------- Minga ----------
def mingas(nur_offene: bool = False) -> list[dict]:
    wo = "WHERE status IN ('geplant','aktiv')" if nur_offene else ''
    ms = get_db().q(f'SELECT * FROM mingas {wo} ORDER BY date DESC')
    for m in ms:
        m['raeume'] = [r['room'] for r in get_db().q('SELECT room FROM minga_rooms WHERE minga_id=?', (m['id'],))]
        m['dabei'] = [r['person_id'] for r in get_db().q('SELECT person_id FROM minga_people WHERE minga_id=?', (m['id'],))]
    return ms


def minga(mid: int) -> dict | None:
    return next((m for m in mingas() if m['id'] == int(mid)), None)


def minga_anlegen(admin: dict, titel: str, datum: date, raeume: list[str], verteilen_: bool = True) -> int:
    _admin_pruefen(admin)
    db = get_db()
    with db.tx():
        mid = db.x('INSERT INTO mingas(title,date,distribute,created_by,created) VALUES(?,?,?,?,?)',
                   ((titel or 'Minga').strip(), iso(datum), int(verteilen_), admin['id'], domain.jetzt())).lastrowid
        for r in raeume or []:
            db.x('INSERT OR IGNORE INTO minga_rooms(minga_id,room) VALUES(?,?)', (mid, r))
        m = minga(mid)
        text = (f'🧹 Minga „{m["title"]}“ am {tag_text(datum)}' + (f' ({", ".join(m["raeume"])})' if m['raeume'] else '')
                + f'. Bist Du dabei? {settings.public_url}/putzen/minga/{mid}')
        for g in {store.raum(r).get('group_name') for r in (m['raeume'] or [x['name'] for x in putz_raeume()])} - {None}:
            _kanal(g, f'Minga {m["title"]}', text)
        _ug_info(f'Minga {m["title"]}', text)
        store.bump()
    return mid


def minga_dabei(mid: int, pid: str, an: bool) -> None:
    with get_db().tx():
        if an:
            get_db().x('INSERT OR IGNORE INTO minga_people(minga_id,person_id) VALUES(?,?)', (mid, pid))
        else:
            get_db().x('DELETE FROM minga_people WHERE minga_id=? AND person_id=?', (mid, pid))
        store.bump()


def minga_aktivieren(admin: dict, mid: int) -> int:
    """Legt für alle Minga-Tätigkeiten der Räume Dienste an; verteilt sie zufällig (auf die Angemeldeten, sonst alle)
    oder lässt sie unverteilt – je nach Wahl beim Anlegen."""
    _admin_pruefen(admin)
    m = minga(mid)
    if not m or m['status'] != 'geplant':
        raise ValueError('Diese Minga ist nicht (mehr) geplant.')
    d0 = tag(m['date'])
    raeume = set(m['raeume'] or [r['name'] for r in putz_raeume()])
    tasks = [t for t in taetigkeiten() if t['freq'] == 'minga' and t['room'] in raeume]
    nur = set(m['dabei']) or None
    db = get_db()
    with db.tx():
        ids = []
        for t in tasks:
            did = dienst_anlegen(t, d0, minga_id=mid, frueh=d0, faellig=d0)
            _ereignis(did, admin['name'], 'eingetragen', f'Minga „{m["title"]}“.')
            ids.append(did)
        db.x("UPDATE mingas SET status='aktiv' WHERE id=?", (mid,))
        if m['distribute']:
            for did in ids:
                verteilen(did, nur=nur, benachrichtigen=False)
            meine: dict[str, list[dict]] = {}
            for d in dienste('WHERE d.minga_id=? AND d.person_id IS NOT NULL', (mid,)):
                meine.setdefault(d['person_id'], []).append(d)
            for pid, ds in meine.items():
                _nachricht(pid, f'Deine Aufgaben bei der Minga {m["title"]}',
                           f'🧹 Minga „{m["title"]}“ am {tag_text(d0)} – Deine Aufgaben:\n' + '\n'.join(f'• {d["room"]}: {d["title"]} (ca. {d["dauer"]} min)' for d in ds)
                           + f'\nTauschen oder abgeben kannst Du hier: {settings.public_url}/putzen/minga/{mid}')
        store.bump()
    return len(ids)


def minga_abschliessen(admin: dict, mid: int, absagen: bool = False) -> int:
    _admin_pruefen(admin)
    db = get_db()
    with db.tx():
        n = 0
        for d in dienste("WHERE d.minga_id=? AND d.status='geplant'", (mid,)):
            db.x("UPDATE cleaning_duties SET status='ausgefallen' WHERE id=?", (d['id'],))
            _ereignis(d['id'], admin['name'], 'ausgefallen', 'Minga abgeschlossen, nicht erledigt.')
            n += 1
        db.x('UPDATE mingas SET status=? WHERE id=?', ('abgesagt' if absagen else 'abgeschlossen', mid))
        store.bump()
    return n


# ---------- Statistik ----------
def zeitraum(art: str) -> tuple[date | None, date | None]:
    h = heute()
    if art == 'monat':
        return h.replace(day=1), h
    if art == 'quartal':
        return date(h.year, 3 * ((h.month - 1) // 3) + 1, 1), h
    if art == 'jahr':
        return date(h.year, 1, 1), h
    if art == 'vormonat':
        ende = h.replace(day=1) - timedelta(days=1)
        return ende.replace(day=1), ende
    return None, None


def statistik(von: date | None = None, bis: date | None = None) -> dict:
    """Wer hat wann was geputzt; Summen je Person, Raum und Tätigkeit (Minga getrennt ausgewiesen). Beanstandete
    Dienste zählen nicht."""
    bed, args = ["d.status='erledigt'"], []
    if von:
        bed.append('d.done_at>=?')
        args.append(datetime.combine(von, datetime.min.time()).timestamp())
    if bis:
        bed.append('d.done_at<?')
        args.append(datetime.combine(bis + timedelta(days=1), datetime.min.time()).timestamp())
    liste = dienste('WHERE ' + ' AND '.join(bed), args, 'ORDER BY d.done_at DESC')

    def summe(schluessel) -> list[dict]:
        aus: dict[str, dict] = {}
        for d in liste:
            k = schluessel(d)
            s = aus.setdefault(k, {'name': k, 'minuten': 0, 'anzahl': 0, 'minga': 0})
            s['minuten'] += d['dauer'] or 0
            s['anzahl'] += 1
            s['minga'] += (d['dauer'] or 0) if d['minga_id'] else 0
        return sorted(aus.values(), key=lambda s: (-s['minuten'], s['name']))
    personen = summe(lambda d: d['done_by_name'] or '?')
    # verpasst, abgelehnt, beanstandet je Person (im selben Zeitraum nach Fälligkeit bzw. Datum)
    zusatz: dict[str, dict] = {}
    for art, sql in [('verpasst', "SELECT p.name, COUNT(*) AS n FROM cleaning_duties d JOIN persons p ON p.id=d.person_id WHERE d.status='verpasst' {z} GROUP BY 1"),
                     ('beanstandet', "SELECT p.name, COUNT(*) AS n FROM cleaning_duties d JOIN persons p ON p.id=d.done_by WHERE d.status='beanstandet' {z} GROUP BY 1"),
                     ('abgelehnt', "SELECT p.name, COUNT(*) AS n FROM cleaning_declines c JOIN persons p ON p.id=c.person_id JOIN cleaning_duties d ON d.id=c.duty_id WHERE 1=1 {z} GROUP BY 1")]:
        z, a = '', []
        if von:
            z += ' AND d.due>=?'
            a.append(iso(von))
        if bis:
            z += ' AND d.due<=?'
            a.append(iso(bis))
        for r in get_db().q(sql.format(z=z), a):
            zusatz.setdefault(r['name'], {})[art] = r['n']
    namen = {s['name'] for s in personen} | set(zusatz)
    gekennzeichnet = {p['name']: ('ausgenommen' if ausgenommen(p) else 'Pause' if pausiert(p) else '') for p in pool()}
    personen_voll = []
    for n in namen:
        s = next((x for x in personen if x['name'] == n), {'name': n, 'minuten': 0, 'anzahl': 0, 'minga': 0})
        personen_voll.append({**s, **{k: zusatz.get(n, {}).get(k, 0) for k in ('verpasst', 'beanstandet', 'abgelehnt')}, 'hinweis': gekennzeichnet.get(n, '')})
    personen_voll.sort(key=lambda s: (-s['minuten'], s['name']))
    return {'liste': liste, 'personen': personen_voll, 'raeume': summe(lambda d: d['room']), 'taetigkeiten': summe(lambda d: f'{d["room"]}: {d["title"]}'),
            'gesamt': sum(d['dauer'] or 0 for d in liste), 'minga': sum(d['dauer'] or 0 for d in liste if d['minga_id'])}


def statistik_csv(von: date | None = None, bis: date | None = None) -> str:
    out = io.StringIO()
    w = csv.writer(out, delimiter=';')
    w.writerow(['Datum', 'Person', 'Raum', 'Tätigkeit', 'Minuten', 'Minga'])
    for d in statistik(von, bis)['liste']:
        w.writerow([domain.datum(d['done_at']), d['done_by_name'] or '', d['room'], d['title'], d['dauer'], 'ja' if d['minga_id'] else ''])
    return out.getvalue()


def minuten_text(m: int | float) -> str:
    m = int(round(m or 0))
    return f'{m} min' if m < 60 else f'{m // 60} h {m % 60:02d} min'
