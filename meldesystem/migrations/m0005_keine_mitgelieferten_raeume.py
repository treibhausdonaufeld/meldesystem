"""Keine fest eingebauten Gemeinschaftsräume mehr: Räume kommen nur aus der Organisations-API (GET /api/v1/rooms)
oder werden von der Hausmeisterei von Hand angelegt.

Die mitgelieferten Gemeinschaftsräume aus m0002 werden gelöscht; auf die schon Meldungen verweisen, werden nur
ausgeblendet (die Meldungen behalten Ort und Symbol). Liefert die API einen gleichnamigen Raum, wird er wieder aktiv.
Von Hand angelegte Räume (source='manual') und die Orte zum Melden (Wohnung, Balkon, Sonstiges) bleiben."""
import sqlite3


def up(conn: sqlite3.Connection) -> None:
    benutzt = "SELECT room FROM tickets"
    conn.execute(f"DELETE FROM room_groups WHERE room IN (SELECT name FROM rooms WHERE source='seed' AND kind='common' AND name NOT IN ({benutzt}))")
    conn.execute(f"DELETE FROM rooms WHERE source='seed' AND kind='common' AND name NOT IN ({benutzt})")
    conn.execute("UPDATE rooms SET active=0 WHERE source='seed' AND kind='common'")
