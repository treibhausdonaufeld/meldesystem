"""„Habe alles kontrolliert“: Jeder Haushalt (Top) bestätigt einmal, dass seine Meldungen stimmen und nichts fehlt
(Wunsch Christian 19.12.2026, nach dem Altbestand-Import). Es zählt die erste Person aus dem Top, die bestätigt.
reminded_at: wann die Hausmeisterei den Haushalt zuletzt erinnert hat (Matrix und Email)."""
import sqlite3


def up(conn: sqlite3.Connection) -> None:
    # einzelne Anweisung (executescript würde die Transaktion der Migration vorzeitig abschließen)
    conn.execute("""
CREATE TABLE household_checks (
    top TEXT PRIMARY KEY,
    confirmed_by TEXT REFERENCES persons(id) ON DELETE SET NULL,
    confirmed_at REAL,
    reminded_at REAL,
    reminded_by TEXT REFERENCES persons(id) ON DELETE SET NULL
)
""")
