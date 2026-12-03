"""SQLite-Speicher. Meldungen, Personen und Dokumente liegen als JSON (so wie die Oberfläche sie kennt),
dazu ein paar Tabellen für Email-Zuordnung, Versand und Matrix."""
import json
import sqlite3
import threading
from contextlib import contextmanager
from typing import Any, Iterator

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS persons   (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tickets   (id TEXT PRIMARY KEY, data TEXT NOT NULL, updated REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS documents (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS inbox     (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kv        (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS files     (id TEXT PRIMARY KEY, name TEXT, typ TEXT, size INTEGER, created REAL);
-- Jede gesendete und empfangene Email mit ihrer Message-ID und den Tickets, zu denen sie gehört
CREATE TABLE IF NOT EXISTS mails     (message_id TEXT PRIMARY KEY, direction TEXT, ticket_ids TEXT, doc_id TEXT, created REAL);
-- Warteschlange für den Versand (Email, Matrix)
CREATE TABLE IF NOT EXISTS outbox    (id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id TEXT, ticket_ids TEXT, status TEXT,
                                      error TEXT, tries INTEGER DEFAULT 0, created REAL, sent REAL);
CREATE TABLE IF NOT EXISTS matrix_events (event_id TEXT PRIMARY KEY, ticket_id TEXT);
CREATE TABLE IF NOT EXISTS matrix_dm (user_id TEXT PRIMARY KEY, room_id TEXT);
"""


class Database:
    def __init__(self, path: str) -> None:
        self.path = path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        """Eine Transaktion; der Lock sorgt dafür, dass Hintergrund-Aufgaben und Anfragen sich nicht überholen."""
        with self.lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield self.conn
                self.conn.execute("COMMIT")
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise

    def q(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self.conn.execute(sql, args).fetchall()

    def x(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self.lock:
            return self.conn.execute(sql, args)

    # ---------- JSON-Dokumente ----------
    def get(self, table: str, id_: str) -> dict | None:
        r = self.q(f"SELECT data FROM {table} WHERE id=?", (id_,))
        return json.loads(r[0]["data"]) if r else None

    def all(self, table: str) -> list[dict]:
        return [json.loads(r["data"]) for r in self.q(f"SELECT data FROM {table} ORDER BY rowid")]

    def put(self, table: str, obj: dict) -> None:
        data = json.dumps(obj, ensure_ascii=False)
        if table == "tickets":
            import time
            self.x("INSERT INTO tickets(id,data,updated) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data, updated=excluded.updated",
                   (obj["id"], data, time.time()))
        else:
            self.x(f"INSERT INTO {table}(id,data) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data", (obj["id"], data))

    def delete(self, table: str, id_: str) -> None:
        self.x(f"DELETE FROM {table} WHERE id=?", (id_,))

    # ---------- Schlüssel/Wert ----------
    def kv_get(self, key: str, default: Any = None) -> Any:
        r = self.q("SELECT value FROM kv WHERE key=?", (key,))
        return json.loads(r[0]["value"]) if r else default

    def kv_set(self, key: str, value: Any) -> None:
        self.x("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (key, json.dumps(value, ensure_ascii=False)))


_db: Database | None = None


def get_db() -> Database:
    global _db
    if _db is None:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        (settings.data_dir / "files").mkdir(exist_ok=True)
        _db = Database(str(settings.data_dir / "meldesystem.sqlite3"))
    return _db


def reset_db_for_tests(path: str) -> Database:
    global _db
    _db = Database(path)
    return _db
