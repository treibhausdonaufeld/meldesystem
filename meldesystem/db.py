"""SQLite-Zugriff. Der Aufbau der Tabellen steht in den Migrationen (meldesystem/migrations/)."""
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .config import settings


class Database:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute('PRAGMA journal_mode=WAL')
        self.conn.execute('PRAGMA foreign_keys=ON')
        self.conn.execute('PRAGMA busy_timeout=5000')
        self._tiefe = 0

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        """Eine Transaktion; verschachtelte Aufrufe laufen in der äußeren mit."""
        with self.lock:
            if self._tiefe:
                self._tiefe += 1
                try:
                    yield self.conn
                finally:
                    self._tiefe -= 1
                return
            self.conn.execute('BEGIN IMMEDIATE')
            self._tiefe = 1
            try:
                yield self.conn
                self.conn.execute('COMMIT')
            except BaseException:
                self.conn.execute('ROLLBACK')
                raise
            finally:
                self._tiefe = 0

    def q(self, sql: str, args: tuple | list = ()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, tuple(args)).fetchall()]

    def one(self, sql: str, args: tuple | list = ()) -> dict | None:
        with self.lock:
            r = self.conn.execute(sql, tuple(args)).fetchone()
            return dict(r) if r else None

    def wert(self, sql: str, args: tuple | list = (), default: Any = None) -> Any:
        r = self.one(sql, args)
        return next(iter(r.values())) if r else default

    def x(self, sql: str, args: tuple | list = ()) -> sqlite3.Cursor:
        with self.lock:
            return self.conn.execute(sql, tuple(args))

    def close(self) -> None:
        with self.lock:
            self.conn.close()


_db: Database | None = None


def dateien_ordner() -> Path:
    return settings.data_dir / 'files'


def datei_unterordner(created: float) -> str:
    """Relativer Ordner einer Datei nach ihrem Anlagedatum (UTC), z. B. 2026/12/11 – damit nicht alles in einem Ordner liegt."""
    return time.strftime('%Y/%m/%d', time.gmtime(created))


def db_pfad() -> Path:
    return settings.data_dir / 'meldesystem.sqlite3'


def get_db() -> Database:
    """Öffnet die Datenbank und bringt sie mit den Migrationen auf den neuesten Stand."""
    global _db
    if _db is None:
        from .migrations import migrieren

        settings.data_dir.mkdir(parents=True, exist_ok=True)
        dateien_ordner().mkdir(exist_ok=True)
        migrieren(db_pfad())
        _db = Database(db_pfad())
    return _db


def set_db_for_tests(path: str | Path) -> Database:
    global _db
    from .migrations import migrieren

    migrieren(Path(path), sichern=False)
    _db = Database(path)
    return _db
