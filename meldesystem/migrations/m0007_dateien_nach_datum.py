"""Hochgeladene Dateien liegen in Unterordnern nach Anlagedatum (UTC): data/files/JJJJ/MM/TT/<id>.

Bisher lagen alle Dateien direkt in data/files/. Dieser Schritt verschiebt sie in den Ordner ihres Anlagedatums
(files.created). Die Datenbank ändert sich nicht: der Pfad ergibt sich aus Id und Datum; was noch direkt in
data/files/ liegt, wird beim Ausliefern weiterhin gefunden."""
import sqlite3
import time
from pathlib import Path


def up(conn: sqlite3.Connection) -> None:
    db = next((Path(r[2]) for r in conn.execute('PRAGMA database_list') if r[1] == 'main' and r[2]), None)
    ordner = db.parent / 'files' if db else None
    if not ordner or not ordner.is_dir():
        return
    for fid, created in conn.execute('SELECT id, created FROM files'):
        alt = ordner / fid
        if not fid.isalnum() or not alt.is_file():
            continue
        ziel = ordner / time.strftime('%Y/%m/%d', time.gmtime(created)) / fid
        ziel.parent.mkdir(parents=True, exist_ok=True)
        alt.replace(ziel)
