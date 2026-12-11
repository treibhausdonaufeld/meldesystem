"""Räume aus der Organisations-API (GET /api/v1/rooms).

- Gemeinschaftsräume mit Stockwerk und Anzeigename; ein Raum kann mehreren Gruppen gehören (room_groups).
  rooms.group_name bleibt die erste (maßgebliche) Gruppe für Ansprechperson und HV-Emails.
- Tops (Wohnungen) mit Stockwerk und Bewohner*innen (tops, top_residents).
- rooms.source: 'seed' (mitgeliefert), 'org' (aus der API), 'manual' (unter „Räume“ angelegt)."""
import sqlite3

SCHEMA = """
ALTER TABLE rooms ADD COLUMN floor INTEGER;
ALTER TABLE rooms ADD COLUMN label TEXT NOT NULL DEFAULT '';
ALTER TABLE rooms ADD COLUMN source TEXT NOT NULL DEFAULT 'seed';
CREATE TABLE room_groups (
    room TEXT NOT NULL REFERENCES rooms(name) ON DELETE CASCADE,
    group_name TEXT NOT NULL REFERENCES groups(name) ON DELETE CASCADE,
    source TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (room, group_name)
);
CREATE INDEX room_groups_group ON room_groups(group_name);
CREATE TABLE tops (
    name TEXT PRIMARY KEY,               -- "33"
    label TEXT NOT NULL DEFAULT '',      -- "Top 33"
    floor INTEGER,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE top_residents (
    top TEXT NOT NULL REFERENCES tops(name) ON DELETE CASCADE,
    person_id TEXT NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    PRIMARY KEY (top, person_id)
);
CREATE INDEX top_residents_person ON top_residents(person_id);
"""


def up(conn: sqlite3.Connection) -> None:
    for stmt in SCHEMA.split(';'):
        if stmt.strip():
            conn.execute(stmt)
    # bisherige Zuordnungen übernehmen
    conn.execute("INSERT OR IGNORE INTO room_groups(room, group_name, source) SELECT name, group_name, group_source FROM rooms WHERE group_name IS NOT NULL")
