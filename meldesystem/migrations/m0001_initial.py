"""Grundaufbau: Personen, Gruppen, Räume, Meldungen mit Verlauf, Emails und Nachrichten, Anhänge, Versand."""
import sqlite3

SQL = """
CREATE TABLE kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);

-- Mitglieder (aus log.treibhausdonaufeld.at), angemeldete Personen und Absender von außen
CREATE TABLE persons (
    id TEXT PRIMARY KEY,               -- Nextcloud-Benutzername; 'mx:@…' Matrix, 'mail:…' Email
    name TEXT NOT NULL,
    authentik TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    matrix TEXT NOT NULL DEFAULT '',
    top TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'org', -- org | login | matrix | email | example
    active INTEGER NOT NULL DEFAULT 1,
    hm_claim INTEGER NOT NULL DEFAULT 0, -- Hausmeisterei laut authentik-Gruppen
    last_login REAL,
    created REAL NOT NULL
);
CREATE INDEX persons_email ON persons(lower(email));
CREATE INDEX persons_matrix ON persons(matrix);
CREATE INDEX persons_authentik ON persons(authentik);

CREATE TABLE groups (
    name TEXT PRIMARY KEY,
    parent TEXT,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE memberships (
    person_id TEXT NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    group_name TEXT NOT NULL REFERENCES groups(name) ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT 'member', -- coordination | delegate | member
    PRIMARY KEY (person_id, group_name)
);
-- Ansprechperson einer Gruppe für Hausverwaltung und Firmen (von Hand gesetzt hat Vorrang vor den Rollen)
CREATE TABLE group_contacts (
    group_name TEXT PRIMARY KEY REFERENCES groups(name) ON DELETE CASCADE,
    person_id TEXT REFERENCES persons(id) ON DELETE SET NULL,
    deputy_id TEXT REFERENCES persons(id) ON DELETE SET NULL,
    deputy_active INTEGER NOT NULL DEFAULT 0
);

-- Räume und Orte im Haus; zuständige Gruppe = wer sich kümmert und Ansprechperson stellt
CREATE TABLE rooms (
    name TEXT PRIMARY KEY,
    icon TEXT NOT NULL DEFAULT '📍',
    kind TEXT NOT NULL DEFAULT 'common',  -- top (Wohnung, Balkon) | common | other
    area TEXT NOT NULL DEFAULT '',        -- Bereich zum Gruppieren, z. B. "Keller"
    group_name TEXT REFERENCES groups(name) ON DELETE SET NULL,
    group_source TEXT NOT NULL DEFAULT '', -- org | config | auto | manual
    sort INTEGER NOT NULL DEFAULT 100,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE files (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    mime TEXT NOT NULL,
    size INTEGER NOT NULL,
    created REAL NOT NULL
);

CREATE TABLE tickets (
    id TEXT PRIMARY KEY,                  -- Top-Jahr-Nummer, z. B. 07-2026-052
    year INTEGER NOT NULL,
    seq INTEGER NOT NULL,
    reporter_id TEXT NOT NULL REFERENCES persons(id),
    reporter_name TEXT NOT NULL DEFAULT '', -- wie beim Melden eingetragen
    top TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    room TEXT NOT NULL DEFAULT 'Sonstiges',
    urgency INTEGER NOT NULL DEFAULT 2,     -- 1 dringend, 2 bald, 3 hat Zeit
    contact TEXT NOT NULL DEFAULT 'matrix', -- Kontaktwege, durch Komma getrennt
    status TEXT NOT NULL DEFAULT 'neu',     -- neu | gemeldet | erledigt
    trade TEXT NOT NULL DEFAULT 'Sonstiges',
    hv_nr TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'web',     -- web | matrix | email | example
    created REAL NOT NULL,
    updated REAL NOT NULL,
    check_days INTEGER NOT NULL DEFAULT 14,
    next_check REAL,
    check_sent_for REAL,
    hv_reminder_days INTEGER NOT NULL DEFAULT 7,
    hv_reminder_paused INTEGER NOT NULL DEFAULT 0,
    last_hv_action REAL,
    hv_mail_sent INTEGER NOT NULL DEFAULT 0,
    prio_locked INTEGER NOT NULL DEFAULT 0,
    prio_change_at REAL,
    prio_change_from INTEGER,
    seen_hm INTEGER NOT NULL DEFAULT 0,
    closed_by TEXT REFERENCES persons(id),
    closed_at REAL,
    closed_note TEXT NOT NULL DEFAULT '',
    closed_seen INTEGER NOT NULL DEFAULT 1,
    UNIQUE (year, seq)
);
CREATE INDEX tickets_status ON tickets(status);
CREATE INDEX tickets_reporter ON tickets(reporter_id);
CREATE INDEX tickets_top ON tickets(top);
-- weitere Mitglieder desselben Tops, denen die Meldung ebenfalls gehört
CREATE TABLE ticket_people (
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    person_id TEXT NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    PRIMARY KEY (ticket_id, person_id)
);

CREATE TABLE documents (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,                    -- email | nachricht
    at REAL NOT NULL,
    sender TEXT NOT NULL DEFAULT '',
    recipient TEXT NOT NULL DEFAULT '',
    recipient_id TEXT,
    subject TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    incoming INTEGER NOT NULL DEFAULT 0,
    message_id TEXT,
    author_id TEXT,
    delivery_status TEXT NOT NULL DEFAULT '', -- offen | gesendet | nur_gespeichert | fehler
    delivery_info TEXT NOT NULL DEFAULT ''
);
CREATE TABLE document_tickets (
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    PRIMARY KEY (document_id, ticket_id)
);

CREATE TABLE attachments (
    id TEXT PRIMARY KEY,
    ticket_id TEXT REFERENCES tickets(id) ON DELETE CASCADE,
    file_id TEXT NOT NULL REFERENCES files(id),
    name TEXT NOT NULL,
    mime TEXT NOT NULL,
    size INTEGER NOT NULL,
    uploaded_by TEXT NOT NULL DEFAULT '',
    at REAL NOT NULL
);
CREATE INDEX attachments_ticket ON attachments(ticket_id);
CREATE TABLE document_attachments (
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    attachment_id TEXT NOT NULL REFERENCES attachments(id) ON DELETE CASCADE,
    PRIMARY KEY (document_id, attachment_id)
);

-- Verlauf: alles, was mit einer Meldung passiert (nur ergänzen, nie ändern)
CREATE TABLE events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    at REAL NOT NULL,
    who TEXT NOT NULL,
    kind TEXT NOT NULL,                    -- mieter | hm | hv | system
    text TEXT NOT NULL,
    document_id TEXT REFERENCES documents(id)
);
CREATE INDEX events_ticket ON events(ticket_id, at);

-- Maßnahmen der Hausmeisterei („Hausmeister machen das“)
CREATE TABLE measures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    at REAL NOT NULL,
    by_name TEXT NOT NULL,
    assignees TEXT NOT NULL DEFAULT '',    -- Personen-IDs, durch Komma getrennt
    what TEXT NOT NULL DEFAULT '',
    due REAL,
    done_at REAL
);
-- Gesprächsprotokoll
CREATE TABLE conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    at REAL NOT NULL,
    by_name TEXT NOT NULL,
    partner_kind TEXT NOT NULL,            -- hv | firma | melder | rt | sonstige
    partner TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL
);
-- Anfragen an weitere Personen mit eigener Erinnerung
CREATE TABLE followups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    recipient TEXT NOT NULL,
    at REAL NOT NULL,
    days INTEGER NOT NULL DEFAULT 7,
    remind INTEGER NOT NULL DEFAULT 1,
    done_at REAL
);
-- Erfolgsbanner, die eine Person aus der Hausmeisterei weggeklickt hat
CREATE TABLE banner_dismissed (
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    person_id TEXT NOT NULL,
    PRIMARY KEY (ticket_id, person_id)
);

-- Posteingang: Emails, die nicht automatisch zugeordnet werden konnten (und die zugeordneten HV-Antworten)
CREATE TABLE inbox (
    id TEXT PRIMARY KEY,
    document_id TEXT REFERENCES documents(id),
    sender TEXT NOT NULL,
    subject TEXT NOT NULL DEFAULT '',
    at REAL NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    message_id TEXT,
    from_hv INTEGER NOT NULL DEFAULT 0,
    processed INTEGER NOT NULL DEFAULT 0,
    auto INTEGER NOT NULL DEFAULT 0,
    reason TEXT NOT NULL DEFAULT ''
);
CREATE TABLE inbox_tickets (
    inbox_id TEXT NOT NULL REFERENCES inbox(id) ON DELETE CASCADE,
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    PRIMARY KEY (inbox_id, ticket_id)
);

-- Jede gesendete und empfangene Email mit Message-ID, damit Antworten ihrer Meldung zugeordnet werden
CREATE TABLE mails (
    message_id TEXT PRIMARY KEY,
    direction TEXT NOT NULL,               -- aus | ein
    document_id TEXT,
    created REAL NOT NULL
);
CREATE TABLE mail_tickets (
    message_id TEXT NOT NULL REFERENCES mails(message_id) ON DELETE CASCADE,
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    PRIMARY KEY (message_id, ticket_id)
);

-- Versand-Warteschlange (Email, Matrix)
CREATE TABLE outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'offen',
    error TEXT NOT NULL DEFAULT '',
    tries INTEGER NOT NULL DEFAULT 0,
    created REAL NOT NULL,
    sent REAL
);

CREATE TABLE matrix_events (event_id TEXT PRIMARY KEY, ticket_id TEXT REFERENCES tickets(id) ON DELETE CASCADE);
CREATE TABLE matrix_dm (user_id TEXT PRIMARY KEY, room_id TEXT NOT NULL);
"""


def up(conn):
    # einzeln ausführen (executescript würde die Transaktion der Migration beenden)
    stmt = ''
    for zeile in SQL.splitlines(keepends=True):
        stmt += zeile
        if sqlite3.complete_statement(stmt):
            conn.execute(stmt)
            stmt = ''
