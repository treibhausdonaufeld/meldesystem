"""Push bei „dringend“ kann jede Person der Hausmeisterei selbst ein- und ausschalten (persons.push_on).

Voreinstellung: an, damit sich für alle, die bisher Pushes bekommen, nichts ändert."""
import sqlite3


def up(conn: sqlite3.Connection) -> None:
    conn.execute('ALTER TABLE persons ADD COLUMN push_on INTEGER NOT NULL DEFAULT 1')
