"""Beschlüsse des Hausmeistereitreffens (10.12.2026).

- Ticketnummern Jahr-Monat-Nummer (z. B. 2026-12-052): bestehende Meldungen werden nach Datum neu
  durchnummeriert, auch in Texten, Betreffzeilen und Verlauf. Die alten Nummern bleiben als Verweis
  (ticket_aliases), damit Antworten auf ältere Emails weiter zugeordnet werden.
- Gewährleistung GU, alternative Kontaktperson je Meldung, zusätzliche Kontaktpersonen beim Melden.
- Nachtruhe je Person für den Push bei „dringend“; Versand frühestens zu einer Zeit (outbox.not_before)."""
import re
import sqlite3
from datetime import datetime

SCHEMA = """
ALTER TABLE tickets ADD COLUMN warranty INTEGER NOT NULL DEFAULT 0;
ALTER TABLE tickets ADD COLUMN alt_name TEXT NOT NULL DEFAULT '';
ALTER TABLE tickets ADD COLUMN alt_person_id TEXT;
ALTER TABLE tickets ADD COLUMN alt_phone TEXT NOT NULL DEFAULT '';
ALTER TABLE tickets ADD COLUMN alt_active INTEGER NOT NULL DEFAULT 0;
ALTER TABLE persons ADD COLUMN quiet_on INTEGER NOT NULL DEFAULT 0;
ALTER TABLE persons ADD COLUMN quiet_from INTEGER NOT NULL DEFAULT 22;
ALTER TABLE persons ADD COLUMN quiet_to INTEGER NOT NULL DEFAULT 7;
ALTER TABLE outbox ADD COLUMN not_before REAL;
CREATE TABLE ticket_contacts (
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE ON UPDATE CASCADE,
    person_id TEXT NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    PRIMARY KEY (ticket_id, person_id)
);
CREATE INDEX ticket_contacts_person ON ticket_contacts(person_id);
CREATE TABLE ticket_aliases (old_id TEXT PRIMARY KEY, ticket_id TEXT NOT NULL);
CREATE INDEX tickets_warranty ON tickets(warranty);
"""

ALT_RE = re.compile(r'\b\d{2,3}-\d{4}-\d{3,}\b')
# Textspalten, in denen Ticketnummern vorkommen können
TEXTE = {'tickets': ['title', 'description', 'closed_note'], 'documents': ['subject', 'body'], 'events': ['text'],
         'inbox': ['subject', 'body'], 'conversations': ['text'], 'measures': ['what']}


def neue_nummer(at: float, nr: int) -> str:
    d = datetime.fromtimestamp(at)
    return f'{d.year}-{d.month:02d}-{nr:03d}'


def _spalten(conn: sqlite3.Connection, tabelle: str) -> list[str]:
    return [r[1] for r in conn.execute(f'PRAGMA table_info({tabelle})')]


def up(conn: sqlite3.Connection) -> None:
    for stmt in SCHEMA.split(';'):
        if stmt.strip():
            conn.execute(stmt)

    # Neu durchnummerieren: nach Meldedatum, je Jahr ab 001
    zaehler: dict[int, int] = {}
    um: dict[str, tuple[str, int, int]] = {}
    for tid, created in conn.execute('SELECT id, created FROM tickets ORDER BY created, seq, id').fetchall():
        jahr = datetime.fromtimestamp(created).year
        zaehler[jahr] = zaehler.get(jahr, 0) + 1
        um[tid] = (neue_nummer(created, zaehler[jahr]), jahr, zaehler[jahr])
    um = {alt: x for alt, x in um.items() if alt != x[0]}
    if not um:
        return

    tabellen = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    mit_ticket = [t for t in tabellen if 'ticket_id' in _spalten(conn, t) and t != 'ticket_aliases']
    # Zwei Schritte über eine Zwischennummer, damit sich alte und neue Nummern nie überschneiden
    for schritt in ('tmp', 'neu'):
        for i, (alt, (neu, jahr, seq)) in enumerate(um.items()):
            von, nach = (alt, 'tmp:' + alt) if schritt == 'tmp' else ('tmp:' + alt, neu)
            # (year, seq) ist eindeutig: im ersten Schritt eine freie negative Nummer
            conn.execute('UPDATE tickets SET id=?, year=?, seq=? WHERE id=?', (nach, jahr, -(i + 1) if schritt == 'tmp' else seq, von))
            for t in mit_ticket:
                conn.execute(f'UPDATE {t} SET ticket_id=? WHERE ticket_id=?', (nach, von))
    for alt, (neu, _, _) in um.items():
        conn.execute('INSERT OR REPLACE INTO ticket_aliases(old_id, ticket_id) VALUES(?,?)', (alt, neu))

    def ersetzen(text: str) -> str:
        return ALT_RE.sub(lambda m: um[m.group(0)][0] if m.group(0) in um else m.group(0), text)

    for tabelle, spalten in TEXTE.items():
        if tabelle not in tabellen:
            continue
        vorhanden = [s for s in spalten if s in _spalten(conn, tabelle)]
        schluessel = 'rowid'
        for row in conn.execute(f'SELECT {schluessel}, {",".join(vorhanden)} FROM {tabelle}').fetchall():
            neu = [ersetzen(v) if isinstance(v, str) else v for v in row[1:]]
            if list(row[1:]) != neu:
                conn.execute(f'UPDATE {tabelle} SET {",".join(f"{s}=?" for s in vorhanden)} WHERE rowid=?', [*neu, row[0]])
