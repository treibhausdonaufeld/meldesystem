"""Verlauf bündeln und Marke „Wieder geöffnet“ (Wünsche Christian, 13.12.2026).

- events.parent_id: Wer auf eine Aktion hin nur automatisch informiert wurde, steht unten im Rahmen dieser Aktion
  statt als eigener Punkt im Verlauf. Bestehende Einträge werden einmalig zugeordnet (gleiche Meldung, gleich danach).
- tickets.reopened_at: von der meldenden Person wieder geöffnet; die Marke bleibt, bis die Hausmeisterei wieder etwas tut.
  Bestehende wieder geöffnete Meldungen ohne spätere Aktion der Hausmeisterei bekommen die Marke ebenfalls."""
import re
import sqlite3

# Automatische Benachrichtigungen, die direkt auf eine Aktion folgen (Texte wie in store.py, worker.py, mailer.py)
_FOLGE = re.compile(r'( informiert\.$|^Eingangsbestätigung per Email gesendet\.$|^Abschluss automatisch an die Hausverwaltung gemeldet\.$'
                    r'|\(zusätzliche Kontaktperson\)\.$|^Dringend: )')
_PRIO = re.compile(r'über die geänderte Dringlichkeit informiert\.$')
_INFO_HV = re.compile(r'\(Info: an die Hausverwaltung weitergegeben\)\.$')


def up(conn: sqlite3.Connection) -> None:
    conn.execute('ALTER TABLE events ADD COLUMN parent_id INTEGER')
    conn.execute('CREATE INDEX IF NOT EXISTS events_parent ON events(parent_id)')
    conn.execute('ALTER TABLE tickets ADD COLUMN reopened_at REAL')
    cur = conn.cursor()
    cur.row_factory = sqlite3.Row
    zeilen = cur.execute('SELECT id, ticket_id, at, kind, text FROM events ORDER BY ticket_id, at, id').fetchall()
    haupt: dict[str, list] = {}
    for e in zeilen:
        text = e['text'] or ''
        vorige = haupt.get(e['ticket_id'], [])
        ziel = None
        if e['kind'] in ('system', 'hm') and vorige:
            if _PRIO.search(text):
                ziel = next((v for v in reversed(vorige) if v['text'].startswith('Dringlichkeit geändert') and e['at'] - v['at'] < 3600), None)
            elif _INFO_HV.search(text):
                ziel = next((v for v in reversed(vorige) if 'an die Hausverwaltung gesendet' in v['text'] and e['at'] - v['at'] < 3600), None)
            elif _FOLGE.search(text) and e['at'] - vorige[-1]['at'] < 10:
                ziel = vorige[-1]
        if ziel is not None:
            conn.execute('UPDATE events SET parent_id=? WHERE id=?', (ziel['id'], e['id']))
        else:
            haupt.setdefault(e['ticket_id'], []).append(e)
    # Wieder geöffnet und seitdem nichts von der Hausmeisterei
    for (tid,) in conn.execute("SELECT id FROM tickets WHERE status<>'erledigt'").fetchall():
        auf = conn.execute("SELECT MAX(at) FROM events WHERE ticket_id=? AND kind='mieter' AND text LIKE 'Meldung wieder geöffnet%'", (tid,)).fetchone()[0]
        if auf and not conn.execute("SELECT 1 FROM events WHERE ticket_id=? AND kind='hm' AND at>?", (tid, auf)).fetchone():
            conn.execute('UPDATE tickets SET reopened_at=? WHERE id=?', (auf, tid))
