"""Zuordnung der angemeldeten Person: nur über den Benutzernamen, nie über die (unbestätigte) Email aus authentik."""
from meldesystem import auth, config, store


def test_zuordnung_ueber_benutzernamen(umgebung):
    p = auth.person_zur_anmeldung({'preferred_username': 'jonas', 'email': 'anders@example.org', 'groups': []})
    assert p['id'] == 'jonas'
    assert store.ist_hm(p)  # über die Gruppe Hausmeisterei aus den Organisationsdaten
    assert p['email'] == 'jonas@example.org'  # vorhandene Email bleibt


def test_zuordnung_ueber_authentik_namen(umgebung):
    store.person_aendern('mira', authentik='mira.b')
    assert auth.person_zur_anmeldung({'preferred_username': 'mira.b', 'email': 'mira@example.org'})['id'] == 'mira'


def test_email_uebernimmt_kein_fremdes_konto(umgebung):
    """Wer in authentik die Email der Hausmeisterei einträgt, bekommt trotzdem nur eine eigene Person ohne Rechte."""
    p = auth.person_zur_anmeldung({'preferred_username': 'eindringling', 'email': 'jonas@example.org', 'groups': []})
    assert p['id'] == 'eindringling'
    assert not store.ist_hm(p)
    assert store.person('jonas')['authentik'] in ('', None)


def test_anmeldung_ist_voreingestellt(monkeypatch):
    monkeypatch.delenv('AUTH_ENABLED', raising=False)
    s = config.Settings()
    assert s.auth_enabled and not s.dev_mode and not s.seed_examples
    monkeypatch.setenv('AUTH_ENABLED', 'false')
    assert config.Settings().dev_mode


def test_keine_firmennamen_voreingestellt(monkeypatch):
    monkeypatch.delenv('GU_NAMEN', raising=False)
    assert config.Settings().gu_namen == []
