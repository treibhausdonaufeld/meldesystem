"""Sentry: ohne DSN aus, mit DSN genau einmal initialisiert."""
from meldesystem import sentry
from meldesystem.config import Settings


def test_sentry_ohne_dsn_aus(monkeypatch) -> None:
    monkeypatch.setattr(sentry, '_eingerichtet', False)
    monkeypatch.setattr(sentry.settings, 'sentry_dsn', '')
    aufrufe = []
    monkeypatch.setattr(sentry.sentry_sdk, 'init', lambda **kwargs: aufrufe.append(kwargs))

    assert sentry.einrichten() is False
    assert aufrufe == []


def test_sentry_mit_dsn_einmal_einrichten(monkeypatch) -> None:
    monkeypatch.setattr(sentry, '_eingerichtet', False)
    monkeypatch.setattr(sentry.settings, 'sentry_dsn', 'https://key@example.invalid/1')
    monkeypatch.setattr(sentry.settings, 'sentry_environment', 'test')
    monkeypatch.setattr(sentry.settings, 'sentry_release', 'abc123')
    monkeypatch.setattr(sentry.settings, 'sentry_traces_sample_rate', 0.25)
    aufrufe = []
    monkeypatch.setattr(sentry.sentry_sdk, 'init', lambda **kwargs: aufrufe.append(kwargs))

    assert sentry.einrichten() is True
    assert sentry.einrichten() is True  # ein zweiter Aufruf initialisiert nicht erneut
    assert len(aufrufe) == 1
    assert aufrufe[0]['dsn'] == 'https://key@example.invalid/1'
    assert aufrufe[0]['environment'] == 'test'
    assert aufrufe[0]['release'] == 'abc123'
    assert aufrufe[0]['traces_sample_rate'] == 0.25


def test_sentry_einstellungen_aus_umgebung(monkeypatch) -> None:
    monkeypatch.setenv('SENTRY_DSN', 'https://key@example.invalid/1')
    monkeypatch.setenv('SENTRY_ENVIRONMENT', 'staging')
    monkeypatch.setenv('SENTRY_RELEASE', 'v1.2.3')
    monkeypatch.setenv('SENTRY_TRACES_SAMPLE_RATE', '0.5')

    s = Settings()
    assert s.sentry_dsn == 'https://key@example.invalid/1'
    assert s.sentry_environment == 'staging'
    assert s.sentry_release == 'v1.2.3'
    assert s.sentry_traces_sample_rate == 0.5
    assert s.sentry_enabled is True
