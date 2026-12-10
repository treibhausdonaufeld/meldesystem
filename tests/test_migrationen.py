"""Migrationen: frische Datenbank, Sicherung vor dem Update, Rollback bei Fehlern."""
import sqlite3
import sys
import types

import pytest

from meldesystem import config, migrations


def test_frisch_und_wiederholt(tmp_path):
    pfad = tmp_path / 'm.sqlite3'
    assert migrations.migrieren(pfad, sichern=False) == [n for n, _ in migrations.verfuegbar()]
    s = migrations.stand(pfad)
    assert s['aktuell'] == s['neueste'] and s['offen'] == []
    assert migrations.migrieren(pfad) == []  # nichts zu tun
    assert sqlite3.connect(pfad).execute("SELECT COUNT(*) FROM rooms").fetchone()[0] > 30


def test_sicherung_und_rollback(tmp_path, monkeypatch):
    monkeypatch.setattr(config.settings, 'data_dir', tmp_path)
    pfad = tmp_path / 'm.sqlite3'
    migrations.migrieren(pfad, sichern=False)
    neueste = migrations.verfuegbar()[-1][0]
    con = sqlite3.connect(pfad)
    con.execute("INSERT INTO kv VALUES('x','1')")
    con.commit()
    con.close()

    kaputt = types.ModuleType('meldesystem.migrations.m0999_kaputt')

    def up(conn):
        conn.execute('CREATE TABLE neu (a)')
        raise RuntimeError('absichtlich')
    kaputt.up = up
    monkeypatch.setitem(sys.modules, kaputt.__name__, kaputt)
    alt = migrations.verfuegbar()
    monkeypatch.setattr(migrations, 'verfuegbar', lambda: [*alt, (999, 'm0999_kaputt')])
    with pytest.raises(RuntimeError):
        migrations.migrieren(pfad)
    con = sqlite3.connect(pfad)
    assert not con.execute("SELECT 1 FROM sqlite_master WHERE name='neu'").fetchone()  # zurückgerollt
    assert con.execute("SELECT value FROM kv WHERE key='x'").fetchone()[0] == '1'
    assert list((tmp_path / 'backups').glob(f'm-v{neueste:04d}-*.sqlite3'))  # Sicherung vor dem Versuch
