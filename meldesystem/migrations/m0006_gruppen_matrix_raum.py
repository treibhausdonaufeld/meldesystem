"""Matrix-Kanal je Gruppe (groups.matrix_room), z. B. #rt-bewegung:treibhausdonaufeld.at.

Kommt aus der Organisations-API (GET /api/v1/groups, Feld matrix_room). Ist er leer, wird er aus dem Gruppennamen
abgeleitet (MATRIX_GROUP_ROOM_TEMPLATE). Über neue Meldungen in einem Raum wird der Kanal der zuständigen Gruppe informiert."""
import sqlite3


def up(conn: sqlite3.Connection) -> None:
    conn.execute("ALTER TABLE groups ADD COLUMN matrix_room TEXT NOT NULL DEFAULT ''")
