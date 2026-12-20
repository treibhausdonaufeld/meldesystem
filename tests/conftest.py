import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('BACKGROUND', '0')
os.environ.setdefault('SEED_EXAMPLES', '0')
os.environ.setdefault('AUTH_ENABLED', 'false')  # Tests laufen im Probebetrieb ohne authentik

pytest_plugins = ['nicegui.testing.user_plugin']


@pytest.fixture()
def umgebung(tmp_path, monkeypatch):
    from meldesystem import config, db, store
    from meldesystem.ui import abgleich

    for k in abgleich.WARTEN:  # Abgleich beim Melden ohne Wartezeiten
        monkeypatch.setitem(abgleich.WARTEN, k, 0)
    monkeypatch.setattr(config.settings, 'data_dir', tmp_path)
    monkeypatch.setattr(config.settings, 'hv_addresses', ['hv@verwaltung.example'])
    monkeypatch.setattr(config.settings, 'hv_email', 'hv@verwaltung.example')
    monkeypatch.setattr(config.settings, 'mail_from', 'hausmeisterei@treibhaus.example')
    monkeypatch.setattr(config.settings, 'hausmeisterei_groups', ['Hausmeisterei'])
    monkeypatch.setattr(config.settings, 'room_groups', {})
    (tmp_path / 'files').mkdir()
    d = db.set_db_for_tests(tmp_path / 't.sqlite3')
    for p in [
        {'id': 'mira', 'name': 'Mira Beispiel', 'top': '7', 'email': 'mira@example.org', 'matrix': '@mira:treibhaus.example'},
        {'id': 'ben', 'name': 'Ben Beispiel', 'top': '7', 'email': 'ben@example.org'},
        {'id': 'jonas', 'name': 'Jonas Muster', 'top': '14', 'email': 'jonas@example.org', 'matrix': '@jonas:treibhaus.example'},
        {'id': 'aylin', 'name': 'Aylin Probe', 'top': '21', 'email': 'aylin@example.org'},
    ]:
        store.person_anlegen(p)
    # Räume gibt es nur aus der Organisations-API oder von Hand: hier wie von der API geliefert (Werkstatt von Hand)
    for name in ('Waschküche', 'Fahrradkeller', 'Sauna', 'Dachterrasse'):
        d.x("INSERT INTO rooms(name,icon,kind,area,sort,floor,label,source) VALUES(?,'📍','common','Keller',300,-1,?,'org')", (name, name))
    store.raum_anlegen('Werkstatt', '🔧', 'Keller')
    d.x("INSERT INTO groups(name) VALUES('Hausmeisterei')")
    d.x("INSERT INTO memberships(person_id, group_name, role) VALUES('jonas','Hausmeisterei','member')")
    yield d
    d.close()
