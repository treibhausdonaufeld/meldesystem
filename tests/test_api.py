"""Lese-API für das Dashboard: Bearer-Token prüfen, Person zuordnen, offene Meldungen ohne fremde Daten."""
import time

import pytest
from joserfc import jwt
from joserfc.jwk import KeySet, RSAKey
from starlette.requests import Request

from meldesystem import api, config, store

ISSUER = 'https://auth.example/application/o/meldesystem/'
AUDIENCE = 'melde-client-id'


@pytest.fixture()
def schluessel(monkeypatch):
    key = RSAKey.generate_key(2048, parameters={'kid': 'k1'}, private=True)
    oeffentlich = KeySet.import_key_set({'keys': [key.as_dict(private=False)]})
    monkeypatch.setattr(config.settings, 'api_enabled', True)
    monkeypatch.setattr(config.settings, 'api_issuer', ISSUER)
    monkeypatch.setattr(config.settings, 'api_audience', AUDIENCE)
    monkeypatch.setattr(config.settings, 'api_algorithms', ['RS256'])
    monkeypatch.setattr(config.settings, 'public_url', 'https://melde.example')
    geladen = []

    def laden():
        geladen.append(1)
        return oeffentlich
    monkeypatch.setattr(api.schluessel, 'laden', laden)
    api.schluessel.zuruecksetzen()
    key.geladen = geladen
    yield key
    api.schluessel.zuruecksetzen()


def token(key, **claims) -> str:
    jetzt = int(time.time())
    daten = {'iss': ISSUER, 'aud': AUDIENCE, 'sub': 'hash123', 'preferred_username': 'mira', 'iat': jetzt, 'exp': jetzt + 300}
    daten.update(claims)
    daten = {k: v for k, v in daten.items() if v is not None}
    return jwt.encode({'alg': 'RS256', 'kid': key.kid}, daten, key)


def anfrage(query: str = '', auth: str | None = None) -> Request:
    headers = [(b'authorization', auth.encode())] if auth is not None else []
    return Request({'type': 'http', 'method': 'GET', 'path': '/api/v1/me/issues', 'query_string': query.encode(), 'headers': headers})


def aufruf(query: str = '', auth: str | None = None):
    import json
    r = api.meine_meldungen(anfrage(query, auth))
    return r.status_code, json.loads(r.body), r.headers


def _p(pid):
    return store.person(pid)


# --- Anmeldung -----------------------------------------------------------------------------------------------------

def test_ohne_token_401(umgebung, schluessel):
    status, body, headers = aufruf()
    assert status == 401 and body['error']['code'] == 'missing_token'
    assert headers['www-authenticate'] == 'Bearer' and headers['cache-control'] == 'no-store'
    assert aufruf(auth='Basic abc')[0] == 401


def test_gueltiges_token(umgebung, schluessel):
    store.meldung_anlegen(_p('mira'), 'Tropft', ort='Wohnung')
    status, body, headers = aufruf(auth=f'Bearer {token(schluessel)}')
    assert status == 200 and headers['cache-control'] == 'no-store'
    assert [i['title'] for i in body['issues']] == ['Tropft']


@pytest.mark.parametrize('claims', [
    {'iss': 'https://auth.example/application/o/andere/'},
    {'aud': 'dashboard-client-id'},
    {'aud': None},
    {'exp': int(time.time()) - 3600},
    {'exp': None},
])
def test_falscher_aussteller_zielgruppe_ablauf(umgebung, schluessel, claims):
    status, body, _ = aufruf(auth=f'Bearer {token(schluessel, **claims)}')
    assert status == 401 and body['error']['code'] == 'invalid_token'


def test_fremder_schluessel(umgebung, schluessel):
    fremd = RSAKey.generate_key(2048, parameters={'kid': 'k1'}, private=True)
    assert aufruf(auth=f'Bearer {token(fremd)}')[0] == 401
    assert aufruf(auth='Bearer kein.jwt.token')[0] == 401


def test_unbekannte_schluessel_id_laedt_einmal_neu(umgebung, schluessel, monkeypatch):
    fremd = RSAKey.generate_key(2048, parameters={'kid': 'k2'}, private=True)
    monkeypatch.setattr(api, 'JWKS_MIN_ABSTAND', -1)
    assert aufruf(auth=f'Bearer {token(fremd)}')[0] == 401
    assert len(schluessel.geladen) == 2  # erster Abruf + ein erneuter Versuch, keine Schleife


def test_unbekannte_person_403_ohne_anlegen(umgebung, schluessel):
    status, body, _ = aufruf(auth=f'Bearer {token(schluessel, preferred_username="fremd")}')
    assert status == 403 and body['error']['code'] == 'unknown_person'
    assert store.person('fremd') is None


def test_inaktive_person_403(umgebung, schluessel):
    store.person_aendern('mira', active=0)
    assert aufruf(auth=f'Bearer {token(schluessel)}')[0] == 403


def test_zuordnung_ueber_authentik_namen(umgebung, schluessel):
    store.person_aendern('mira', authentik='mira.b')
    store.meldung_anlegen(_p('mira'), 'Tropft', ort='Wohnung')
    status, body, _ = aufruf(auth=f'Bearer {token(schluessel, preferred_username="mira.b")}')
    assert status == 200 and len(body['issues']) == 1


def test_api_ausgeschaltet(umgebung, schluessel, monkeypatch):
    monkeypatch.setattr(config.settings, 'api_enabled', False)
    assert aufruf(auth=f'Bearer {token(schluessel)}')[0] == 404


# --- Parameter -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('query, code', [
    ('relation=assigned', 'invalid_relation'),
    ('status=all', 'invalid_status'),
    ('limit=0', 'invalid_limit'),
    ('limit=51', 'invalid_limit'),
    ('limit=x', 'invalid_limit'),
])
def test_ungueltige_parameter(umgebung, schluessel, query, code):
    status, body, _ = aufruf(query, auth=f'Bearer {token(schluessel)}')
    assert status == 400 and body['error']['code'] == code


# --- Inhalt --------------------------------------------------------------------------------------------------------

def test_nur_offene_und_keine_details(umgebung, schluessel):
    offen = store.meldung_anlegen(_p('mira'), 'Heizung kalt', 'Geheime Beschreibung', 'Wohnung', 1, ['email'])
    zu = store.meldung_anlegen(_p('mira'), 'Erledigt', ort='Wohnung')
    store.stand_setzen(store.meldung(zu['id']), 'erledigt', _p('jonas'))
    body = api.issues_payload(_p('mira'))
    assert [i['id'] for i in body['issues']] == [offen['id']]
    issue = body['issues'][0]
    assert set(issue) == {'id', 'title', 'status', 'status_label', 'urgency', 'urgency_label', 'room', 'top', 'created_at', 'updated_at', 'url'}
    assert issue['urgency'] == 'dringend' and issue['status'] == 'neu'
    assert issue['url'] == f'https://melde.example/meldung/{offen["id"]}'
    assert issue['created_at'].endswith('Z')
    assert 'Geheime' not in str(body)


def test_relation_mine_wie_meine_meldungen(umgebung, schluessel):
    eigen = store.meldung_anlegen(_p('mira'), 'Eigen', ort='Wohnung')
    store.meldung_anlegen(_p('aylin'), 'Fremd', ort='Wohnung')
    # Ben wohnt mit Mira in Top 7: sieht ihre Wohnungsmeldung unter „Meine Meldungen“
    ben = [i['id'] for i in api.issues_payload(_p('ben'), 'mine')['issues']]
    assert ben == [eigen['id']]
    assert ben == [t['id'] for t in store.meldungen_von(_p('ben')) if t['status'] != 'erledigt']


def test_relation_reported_nur_selbst_gemeldet(umgebung, schluessel):
    eigen = store.meldung_anlegen(_p('mira'), 'Eigen', ort='Wohnung')
    assert [i['id'] for i in api.issues_payload(_p('mira'), 'reported')['issues']] == [eigen['id']]
    # Ben sieht die Meldung über den Top, hat sie aber nicht gemeldet
    assert api.issues_payload(_p('ben'), 'reported')['issues'] == []


def test_relation_responsible_raeume_der_gruppe(umgebung, schluessel):
    umgebung.x("INSERT INTO groups(name) VALUES('Raumteam Waschküche')")
    umgebung.x("INSERT INTO memberships(person_id, group_name, role) VALUES('aylin','Raumteam Waschküche','coordination')")
    store.raum_gruppe_setzen('Waschküche', 'Raumteam Waschküche')
    store.kontakt_setzen('Raumteam Waschküche', 'aylin', None, False)
    w = store.meldung_anlegen(_p('mira'), 'Licht', ort='Waschküche')
    store.meldung_anlegen(_p('mira'), 'Tropft', ort='Wohnung')
    assert [i['id'] for i in api.issues_payload(_p('aylin'), 'responsible')['issues']] == [w['id']]
    assert api.issues_payload(_p('aylin'), 'mine')['issues'] == []


def test_keine_fremden_meldungen(umgebung, schluessel):
    store.meldung_anlegen(_p('mira'), 'Mira privat', ort='Wohnung')
    store.meldung_anlegen(_p('jonas'), 'Jonas privat', ort='Wohnung')
    for relation in api.RELATIONEN:
        titel = [i['title'] for i in api.issues_payload(_p('aylin'), relation)['issues']]
        assert titel == []


def test_sortierung_und_limit(umgebung, schluessel):
    ids = [store.meldung_anlegen(_p('mira'), f'M{i}', ort='Wohnung')['id'] for i in range(4)]
    for i, tid in enumerate(ids):
        umgebung.x('UPDATE tickets SET updated=? WHERE id=?', (1000.0 + (i % 2), tid))
    body = api.issues_payload(_p('mira'), limit=3)
    # neueste Änderung zuerst, bei Gleichstand die höhere Nummer
    assert [i['id'] for i in body['issues']] == [ids[3], ids[1], ids[2]]
    status, body, _ = aufruf('limit=2', auth=f'Bearer {token(schluessel)}')
    assert status == 200 and len(body['issues']) == 2
