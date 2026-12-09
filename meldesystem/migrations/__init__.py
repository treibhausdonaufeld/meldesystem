"""Migrationen: bringen die Datenbank bei jedem Start auf den Stand der installierten Version.

Jede Datei mNNNN_name.py enthält eine Funktion up(conn), die genau einmal läuft. Welche schon gelaufen sind,
steht in der Tabelle schema_migrations. Vor dem ersten neuen Schritt wird die Datenbank nach data/backups/
gesichert; schlägt ein Schritt fehl, wird er zurückgerollt und die App startet nicht (die Sicherung bleibt).

Neue Migration: nächste Nummer, nie eine bestehende Datei ändern, die schon ausgeliefert wurde.

Befehle:  python -m meldesystem.migrations status | upgrade"""
import importlib
import logging
import pkgutil
import re
import sqlite3
import time
from pathlib import Path

log = logging.getLogger('meldesystem.migrationen')


def verfuegbar() -> list[tuple[int, str]]:
    aus = []
    for m in pkgutil.iter_modules(__path__):
        x = re.match(r'^m(\d{4})_(\w+)$', m.name)
        if x:
            aus.append((int(x.group(1)), m.name))
    aus.sort()
    nummern = [n for n, _ in aus]
    if len(set(nummern)) != len(nummern):
        raise RuntimeError(f'Doppelte Migrationsnummer: {nummern}')
    return aus


def angewendet(conn: sqlite3.Connection) -> set[int]:
    conn.execute('CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at REAL NOT NULL)')
    return {r[0] for r in conn.execute('SELECT version FROM schema_migrations')}


def _sichern(pfad: Path, version_vorher: int, keep: int) -> Path | None:
    if not pfad.exists() or pfad.stat().st_size == 0:
        return None
    ordner = pfad.parent / 'backups'
    ordner.mkdir(exist_ok=True)
    ziel = ordner / f'{pfad.stem}-v{version_vorher:04d}-{time.strftime("%Y%m%d-%H%M%S")}.sqlite3'
    quelle = sqlite3.connect(str(pfad))
    try:
        with sqlite3.connect(str(ziel)) as kopie:
            quelle.backup(kopie)  # konsistente Kopie, auch mit WAL
    finally:
        quelle.close()
    alte = sorted(ordner.glob(f'{pfad.stem}-v*.sqlite3'))
    for x in alte[:-keep] if keep > 0 else []:
        x.unlink(missing_ok=True)
    return ziel


def migrieren(pfad: Path, sichern: bool = True) -> list[int]:
    """Wendet alle fehlenden Migrationen an. Gibt die neu angewendeten Nummern zurück."""
    from ..config import settings

    conn = sqlite3.connect(str(pfad), isolation_level=None)
    conn.execute('PRAGMA foreign_keys=OFF')  # Migrationen dürfen Tabellen umbauen
    try:
        fertig = angewendet(conn)
        offen = [(n, name) for n, name in verfuegbar() if n not in fertig]
        if not offen:
            return []
        if fertig and max(fertig) > offen[-1][0] and any(n < max(fertig) for n, _ in offen):
            log.warning('Migrationen außer der Reihe: %s', [n for n, _ in offen])
        if sichern and fertig:
            ziel = _sichern(pfad, max(fertig), settings.backup_keep)
            if ziel:
                log.info('Sicherung vor dem Update: %s', ziel)
        neu = []
        for n, name in offen:
            modul = importlib.import_module(f'{__name__}.{name}')
            conn.execute('BEGIN IMMEDIATE')
            try:
                modul.up(conn)
                conn.execute('INSERT INTO schema_migrations(version,name,applied_at) VALUES(?,?,?)', (n, name, time.time()))
                conn.execute('COMMIT')
            except BaseException:
                conn.execute('ROLLBACK')
                log.exception('Migration %s fehlgeschlagen, zurückgerollt', name)
                raise
            log.info('Migration %s angewendet', name)
            neu.append(n)
        fk = conn.execute('PRAGMA foreign_key_check').fetchall()
        if fk:
            raise RuntimeError(f'Fremdschlüssel nach der Migration verletzt: {fk[:5]}')
        return neu
    finally:
        conn.close()


def stand(pfad: Path) -> dict:
    conn = sqlite3.connect(str(pfad))
    try:
        fertig = angewendet(conn)
    finally:
        conn.close()
    alle = verfuegbar()
    return {'aktuell': max(fertig) if fertig else 0, 'neueste': alle[-1][0] if alle else 0,
            'offen': [name for n, name in alle if n not in fertig]}
