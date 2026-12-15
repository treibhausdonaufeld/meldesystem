"""Keine Benutzer-UUIDs als Namen: Personen, deren Name eine UUID enthält (weil Nextcloud/authentik keinen Anzeigenamen
lieferte und die ID eingesetzt wurde), bekommen einmalig einen Namen ohne UUID – aus authentik-Name, Benutzername,
Email oder Matrix-ID, sonst „Unbekannt“. Neue Namen bereinigt domain.anzeigename."""
import re
import sqlite3

_UUID = re.compile(r'\b[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}\b', re.I)


def _ohne(text: str) -> str:
    t = re.sub(r'\(\s*\)|\[\s*\]|<\s*>', '', _UUID.sub('', text or ''))
    return re.sub(r'\s{2,}', ' ', t).strip(' -·,@')


def _name(*kandidaten: str) -> str:
    for k in kandidaten:
        k = str(k or '').strip()
        if k and ' ' not in k:
            k = k.removeprefix('mx:').removeprefix('@').split('@')[0].split(':')[0]
        if n := _ohne(k):
            return n
    return 'Unbekannt'


def up(conn: sqlite3.Connection) -> None:
    for pid, name, authentik, email, matrix in conn.execute('SELECT id, name, authentik, email, matrix FROM persons').fetchall():
        if _UUID.search(name or ''):
            conn.execute('UPDATE persons SET name=? WHERE id=?', (_name(name, authentik, pid, email, matrix), pid))
