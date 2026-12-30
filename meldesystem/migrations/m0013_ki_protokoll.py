"""Protokoll der Anfragen an das Sprachmodell (KI-Anbindung, Konzept 20.12.2026): wann, wofür, ob es geklappt hat, wie lange
es gedauert hat und wie viele Tokens abgerechnet wurden. Der gesendete Text wird nicht gespeichert."""
import sqlite3


def up(conn: sqlite3.Connection) -> None:
    conn.execute("""
CREATE TABLE ki_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at REAL NOT NULL,
    purpose TEXT NOT NULL,
    ok INTEGER NOT NULL,
    ms INTEGER NOT NULL DEFAULT 0,
    tokens_in INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    error TEXT NOT NULL DEFAULT ''
)
""")
