"""„Auf einen Blick“: Emails an eine Adresse der Hausverwaltung zählen als „an die HV gemeldet“, auch wenn sie nicht
über „An die Hausverwaltung melden“ gingen (Postfach-Altbestand, Vorstand mit der Hausmeisterei in Kopie)."""
import pytest

from meldesystem import config, store, texts

NICHTS = 'Die Hausverwaltung weiß davon bisher nichts.'


@pytest.fixture()
def meldung(umgebung, monkeypatch):
    monkeypatch.setattr(config.settings, 'hv_domains', ['verwaltung.example'])
    return store.meldung_anlegen(store.person('mira'), 'Heizung kalt', 'Heizkörper bleiben kalt', 'Wohnung')


def _email(t, wer, art, text, von, an, eingang=False):
    did = store.dokument_anlegen('email', von, an, 'Heizung', text, [t['id']], senden=False, eingang=eingang)
    store.eintrag(t['id'], wer, art, text, did)


def _blick(t):
    return texts.zusammenfassung(store.meldung(t['id']))


def test_altbestand_email_an_hv_zaehlt(meldung):
    _email(meldung, 'Hausmeisterei Treibhaus Donaufeld', 'hm', 'Email an … (Altbestand): Heizung\nBitte um Behebung.',
           'Hausmeisterei <hausmeisterei@treibhaus.example>', 'Frau Lagler <lagler@verwaltung.example>, peter@example.org')
    z = _blick(meldung)
    assert NICHTS not in z['quintessenz']
    assert any(s.startswith('Die Hausverwaltung ist seit ') and 'eine Antwort fehlt noch' in s for s in z['quintessenz'])
    assert [f['titel'] for f in z['faeden'] if f['art'] == 'raus'] == ['Hausmeisterei Treibhaus Donaufeld an die Hausverwaltung']
    # Stand noch „Noch nicht gemeldet“: kein Widerspruch „ist informiert“ / „noch nicht weitergegeben“
    assert not any('noch nicht weitergegeben' in s for s in z['quintessenz'])
    assert any('steht aber noch auf „Noch nicht gemeldet“' in s for s in z['quintessenz'])
    assert z['naechst'].startswith('Stand auf „Gemeldet und in Bearbeitung“ setzen')


def test_email_an_andere_zaehlt_nicht(meldung):
    _email(meldung, 'Hausmeisterei Treibhaus Donaufeld', 'hm', 'Email an … (Altbestand): Heizung',
           'hausmeisterei@treibhaus.example', 'peter@example.org')
    z = _blick(meldung)
    assert NICHTS in z['quintessenz'] and any('noch nicht weitergegeben' in s for s in z['quintessenz'])


def test_vorstand_an_hv_mit_hausmeisterei_in_kopie(meldung):
    _email(meldung, 'Treibhaus Donaufeld Vorstand', 'system', 'Sehr geehrte Damen und Herren, …',
           'Vorstand <vorstand@treibhaus.example>', 'hausverwaltung@verwaltung.example, hausmeisterei@treibhaus.example', eingang=True)
    z = _blick(meldung)
    assert NICHTS not in z['quintessenz']
    assert [f['titel'] for f in z['faeden'] if f['art'] == 'raus'] == ['Treibhaus Donaufeld Vorstand an die Hausverwaltung']


def test_email_der_hv_selbst_ist_keine_meldung_an_sie(meldung):
    """Schreibt die HV und hat eine Kollegin in Kopie, ist das keine Nachricht an die HV."""
    _email(meldung, 'Hausverwaltung', 'system', 'Email (Altbestand): Heizung',
           'Frau Lagler <lagler@verwaltung.example>', 'hausmeisterei@treibhaus.example, technik@verwaltung.example', eingang=True)
    assert NICHTS in _blick(meldung)['quintessenz']


def test_meldung_aus_der_app_zaehlt_weiter(meldung):
    store.an_hv_senden([meldung['id']], 'hv@verwaltung.example', 'Meldung', 'Text', [], store.person('jonas'))
    z = _blick(meldung)
    assert NICHTS not in z['quintessenz']
    assert len([f for f in z['faeden'] if f['art'] == 'raus']) == 1
