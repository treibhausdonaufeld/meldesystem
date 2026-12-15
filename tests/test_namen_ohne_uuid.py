"""Benutzer-UUIDs aus Nextcloud/authentik sind nirgends zu sehen, auch wenn kein Anzeigename geliefert wird."""
import importlib
import sqlite3

from meldesystem import auth, migrations, store
from meldesystem.domain import anzeigename

U = '3f2b8c1e-1234-4abc-9def-0123456789ab'


def test_anzeigename():
    assert anzeigename(U, f'{U}@example.org') == 'Unbekannt'
    assert anzeigename('', U, 'max@example.org') == 'max'
    assert anzeigename(f'Max Muster ({U})') == 'Max Muster'
    assert anzeigename(f'@{U}:matrix.org', ersatz='–') == '–'
    assert anzeigename('Anna Beispiel', U) == 'Anna Beispiel'


def test_anmeldung_ohne_namen_zeigt_keine_uuid(umgebung):
    p = auth.person_zur_anmeldung({'sub': U, 'email': 'neu@example.org', 'groups': []})
    assert p['id'] == U and p['name'] == 'neu'
    p = store.person_anlegen({'id': U.replace('3f', '4f'), 'source': 'login'})
    assert U[2:] not in p['name']


def test_migration_bereinigt_namen(tmp_path):
    pfad = tmp_path / 'm.sqlite3'
    migrations.migrieren(pfad, sichern=False)
    con = sqlite3.connect(pfad)
    con.execute("INSERT INTO persons(id,name,authentik,email,matrix,top,source,active,created) VALUES(?,?,?,?,?,'','login',1,0)",
                (U, U, U, 'lisa@example.org', ''))
    con.execute("INSERT INTO persons(id,name,authentik,email,matrix,top,source,active,created) VALUES('ok','Ole','','','','','org',1,0)")
    importlib.import_module('meldesystem.migrations.m0011_namen_ohne_uuid').up(con)
    assert dict(con.execute('SELECT id, name FROM persons WHERE id IN (?, ?)', (U, 'ok')).fetchall()) == {U: 'lisa', 'ok': 'Ole'}
