"""Putzsystem: Putztätigkeiten je Gemeinschaftsraum, Material mit Lager, zufällig verteilte Putzdienste, Minga
(gemeinsame Putzaktion), Vorlieben, Pause und Ausnahme, Sperrzeiten, Kommentare und Beanstandungen, Putzmeldungen.

Plan und Entscheidungen: docs/putzsystem-plan.md. Termine sind Tage im Format JJJJ-MM-TT (Ortszeit)."""
import sqlite3
import time

SQL = """
CREATE TABLE materials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    kind TEXT NOT NULL DEFAULT 'verbrauch',     -- verbrauch | geraet
    unit TEXT NOT NULL DEFAULT 'Stück',
    stock INTEGER,                              -- Bestand im Lager (NULL = wird nicht gezählt)
    min_stock INTEGER,                          -- darunter: Einkaufsliste
    state TEXT NOT NULL DEFAULT 'ok',           -- ok | knapp | leer | kaputt
    active INTEGER NOT NULL DEFAULT 1,
    created_by TEXT REFERENCES persons(id) ON DELETE SET NULL,
    created REAL NOT NULL
);
CREATE TABLE material_stock_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    material_id INTEGER NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    at REAL NOT NULL,
    person_id TEXT REFERENCES persons(id) ON DELETE SET NULL,
    delta INTEGER NOT NULL,
    kind TEXT NOT NULL,                         -- eingekauft | verbraucht | inventur
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE material_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    material_id INTEGER NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    person_id TEXT REFERENCES persons(id) ON DELETE SET NULL,
    at REAL NOT NULL,
    problem TEXT NOT NULL,                      -- fehlt | leer | kaputt
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'offen',       -- offen | erledigt
    done_by TEXT REFERENCES persons(id) ON DELETE SET NULL,
    done_at REAL
);

CREATE TABLE cleaning_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room TEXT NOT NULL REFERENCES rooms(name) ON DELETE CASCADE ON UPDATE CASCADE,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    instructions TEXT NOT NULL DEFAULT '',
    minutes INTEGER NOT NULL DEFAULT 30,
    freq TEXT NOT NULL DEFAULT 'weekly',        -- interval | weekly | monthly | minga | once
    interval_days INTEGER,
    weekday INTEGER,                            -- 0 = Montag … 6 = Sonntag
    every_weeks INTEGER NOT NULL DEFAULT 1,
    month_rule TEXT,                            -- any | day:15 | first:4 | last:4
    window TEXT NOT NULL DEFAULT 'woche',       -- tag | woche | monat
    ticket_id TEXT REFERENCES tickets(id) ON DELETE SET NULL ON UPDATE CASCADE,
    active INTEGER NOT NULL DEFAULT 1,
    created_by TEXT REFERENCES persons(id) ON DELETE SET NULL,
    created REAL NOT NULL,
    updated REAL
);
CREATE INDEX cleaning_tasks_room ON cleaning_tasks(room);
CREATE TABLE cleaning_task_materials (
    task_id INTEGER NOT NULL REFERENCES cleaning_tasks(id) ON DELETE CASCADE,
    material_id INTEGER NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    PRIMARY KEY (task_id, material_id)
);
CREATE TABLE cleaning_task_files (
    task_id INTEGER NOT NULL REFERENCES cleaning_tasks(id) ON DELETE CASCADE,
    file_id TEXT NOT NULL REFERENCES files(id),
    name TEXT NOT NULL,
    mime TEXT NOT NULL,
    uploaded_by TEXT REFERENCES persons(id) ON DELETE SET NULL,
    at REAL NOT NULL,
    PRIMARY KEY (task_id, file_id)
);

CREATE TABLE mingas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'geplant',     -- geplant | aktiv | abgeschlossen | abgesagt
    distribute INTEGER NOT NULL DEFAULT 1,      -- beim Aktivieren verteilen (1) oder unverteilt lassen (0)
    created_by TEXT REFERENCES persons(id) ON DELETE SET NULL,
    created REAL NOT NULL
);
CREATE TABLE minga_rooms (
    minga_id INTEGER NOT NULL REFERENCES mingas(id) ON DELETE CASCADE,
    room TEXT NOT NULL REFERENCES rooms(name) ON DELETE CASCADE ON UPDATE CASCADE,
    PRIMARY KEY (minga_id, room)
);
CREATE TABLE minga_people (
    minga_id INTEGER NOT NULL REFERENCES mingas(id) ON DELETE CASCADE,
    person_id TEXT NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    PRIMARY KEY (minga_id, person_id)
);

CREATE TABLE cleaning_duties (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES cleaning_tasks(id) ON DELETE CASCADE,
    minga_id INTEGER REFERENCES mingas(id) ON DELETE CASCADE,
    person_id TEXT REFERENCES persons(id) ON DELETE SET NULL,
    group_name TEXT REFERENCES groups(name) ON DELETE SET NULL,
    ticket_id TEXT REFERENCES tickets(id) ON DELETE SET NULL ON UPDATE CASCADE,
    planned TEXT NOT NULL,                      -- planmäßiger Termin (Grundlage für den nächsten)
    earliest TEXT NOT NULL,                     -- Zeitfenster von
    due TEXT NOT NULL,                          -- Zeitfenster bis (fällig)
    overdue_at TEXT,                            -- ab hier überfällig (Erinnerungen)
    close_at TEXT,                              -- hier als verpasst geschlossen
    status TEXT NOT NULL DEFAULT 'geplant',     -- geplant | erledigt | beanstandet | verpasst | ausgefallen | abgesagt
    assigned_at REAL,
    done_at REAL,
    done_by TEXT REFERENCES persons(id) ON DELETE SET NULL,
    minutes INTEGER,
    note TEXT NOT NULL DEFAULT '',
    reminded_on TEXT,
    reminders INTEGER NOT NULL DEFAULT 0,
    created REAL NOT NULL
);
CREATE INDEX cleaning_duties_person ON cleaning_duties(person_id, status, due);
CREATE INDEX cleaning_duties_task ON cleaning_duties(task_id, planned);
CREATE INDEX cleaning_duties_status ON cleaning_duties(status, due);
CREATE TABLE cleaning_declines (
    duty_id INTEGER NOT NULL REFERENCES cleaning_duties(id) ON DELETE CASCADE,
    person_id TEXT NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    at REAL NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (duty_id, person_id)
);
CREATE TABLE cleaning_duty_comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    duty_id INTEGER NOT NULL REFERENCES cleaning_duties(id) ON DELETE CASCADE,
    person_id TEXT REFERENCES persons(id) ON DELETE SET NULL,
    at REAL NOT NULL,
    text TEXT NOT NULL,
    failed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE cleaning_duty_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    duty_id INTEGER NOT NULL REFERENCES cleaning_duties(id) ON DELETE CASCADE,
    at REAL NOT NULL,
    who TEXT NOT NULL,
    kind TEXT NOT NULL,                         -- eingetragen | abgelehnt | übernommen | zugeteilt | erinnert | erledigt | beanstandet | verpasst | abgesagt
    text TEXT NOT NULL DEFAULT ''
);
CREATE INDEX cleaning_duty_events_duty ON cleaning_duty_events(duty_id, at);
CREATE TABLE cleaning_blackouts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    date_from TEXT NOT NULL,
    date_until TEXT NOT NULL,
    created_by TEXT REFERENCES persons(id) ON DELETE SET NULL,
    created REAL NOT NULL
);
CREATE TABLE cleaning_prefs (
    person_id TEXT NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,                         -- material | room | task
    ref TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'gern',          -- gern | nicht
    PRIMARY KEY (person_id, kind, ref)
);

ALTER TABLE persons ADD COLUMN member_kind TEXT NOT NULL DEFAULT '';
ALTER TABLE persons ADD COLUMN cleaning_exempt INTEGER NOT NULL DEFAULT 0;
ALTER TABLE persons ADD COLUMN cleaning_exempt_reason TEXT NOT NULL DEFAULT '';
ALTER TABLE persons ADD COLUMN cleaning_exempt_until TEXT;
ALTER TABLE persons ADD COLUMN cleaning_exempt_by TEXT;
ALTER TABLE persons ADD COLUMN cleaning_pause_from TEXT;
ALTER TABLE persons ADD COLUMN cleaning_pause_until TEXT;
ALTER TABLE persons ADD COLUMN cleaning_remind_eve INTEGER NOT NULL DEFAULT 0;
ALTER TABLE cleaning_duties ADD COLUMN eve_reminded INTEGER NOT NULL DEFAULT 0;
ALTER TABLE tickets ADD COLUMN kind TEXT NOT NULL DEFAULT 'schaden';
"""

MATERIAL = [('Staubsauger', 'geraet', 'Stück'), ('Wischmopp', 'geraet', 'Stück'), ('Besen', 'geraet', 'Stück'), ('Leiter', 'geraet', 'Stück'),
            ('Putzlappen', 'verbrauch', 'Stück'), ('Allzweckreiniger', 'verbrauch', 'Flasche'), ('Glasreiniger', 'verbrauch', 'Flasche'),
            ('WC-Reiniger', 'verbrauch', 'Flasche'), ('Müllsäcke', 'verbrauch', 'Rolle')]


def up(conn: sqlite3.Connection) -> None:
    stmt = ''
    for zeile in SQL.splitlines(keepends=True):
        stmt += zeile
        if sqlite3.complete_statement(stmt):
            conn.execute(stmt)
            stmt = ''
    for name, art, einheit in MATERIAL:
        conn.execute('INSERT OR IGNORE INTO materials(name,kind,unit,created) VALUES(?,?,?,?)', (name, art, einheit, time.time()))
