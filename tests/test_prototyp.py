"""Anwendungsfälle aus dem Prototyp: Stand, Dringlichkeit und Gewerk für mehrere Meldungen, Gewerke bündeln,
Zusammenfassung weiterleiten, Schnellwahl für Maßnahmen, Anhänge je Meldung."""
from datetime import datetime

from meldesystem import store, texts


def _p(pid):
    return store.person(pid)


def _drei(umgebung):
    mira = _p('mira')
    return [store.meldung_anlegen(mira, f'Licht {i} flackert', 'Im Gang', 'Waschküche', 2) for i in range(3)]


def test_sammel_aenderungen(umgebung):
    ts = _drei(umgebung)
    ids = [t['id'] for t in ts]
    jonas = _p('jonas')
    assert store.sammel_stand(ids, 'gemeldet', jonas) == 3
    assert store.sammel_stand(ids, 'gemeldet', jonas) == 0  # schon so
    assert store.sammel_dringlichkeit(ids[:2], 1, jonas) == 2
    assert store.sammel_gewerk(ids, 'Sanitär', jonas) == 3
    neu = [store.meldung(i) for i in ids]
    assert [t['status'] for t in neu] == ['gemeldet'] * 3
    assert [t['urgency'] for t in neu] == [1, 1, 2]
    assert {t['trade'] for t in neu} == {'Sanitär'}


def test_gewerk_mail(umgebung):
    ts = _drei(umgebung)
    betreff = texts.gewerk_betreff('Elektrik', 3)
    text = texts.gewerk_mail('Elektrik', ts, 'Jonas Muster')
    assert betreff == 'Treibhaus Donaufeld: Elektrik, bitte 3 Meldungen bei einem Termin erledigen'
    assert text.count('Meldung 1 von 3') == 1 and 'Meldung 3 von 3' in text
    assert all(t['id'] in text for t in ts)
    assert 'Ansprechperson für Termine' in text and 'Jonas Muster' in text
    assert texts.gewerk_betreff('Aufzug', 1).endswith('bitte eine Meldung bei einem Termin erledigen')


def test_zusammenfassung_weiterleiten(umgebung):
    t = _drei(umgebung)[0]
    blatt = texts.zusammenfassung_text(t)
    assert blatt.startswith(f'Meldung {t["id"]}: {t["title"]}') and 'Nächster Schritt:' in blatt
    n = store.zusammenfassung_weiterleiten(t, ['Aylin Probe', 'firma@example.org', 'unbekannt'], 'Zusammenfassung', blatt, _p('jonas'))
    assert n == 2
    docs = store.get_db().q("SELECT kind, recipient FROM documents WHERE subject='Zusammenfassung' ORDER BY recipient")
    assert [(d['kind'], d['recipient']) for d in docs] == [('nachricht', 'Aylin Probe'), ('email', 'firma@example.org')]
    # keine Erinnerung: Weiterleiten wartet nicht auf Antwort
    assert not store.followups(t['id'])
    assert any('Zusammenfassung an Aylin Probe' in e['text'] for e in store.verlauf(t['id']))


def test_anhang_zahlen_und_hv_zusatzdatei(umgebung):
    mira = _p('mira')
    t = store.meldung_anlegen(mira, 'Fenster klemmt', '', 'Wohnung', 2, dateien=[(b'x' * 10, 'a.jpg', 'image/jpeg'), (b'y', 'b.pdf', 'application/pdf')])
    zusatz = store.anhang_speichern(None, b'plan', 'plan.pdf', 'application/pdf', 'Jonas')
    assert store.anhang_zahlen() == {t['id']: 2}
    did = store.an_hv_senden([t['id']], 'hv@verwaltung.example', 'Meldung', 'Text', [zusatz['id']], _p('jonas'))
    assert [a['name'] for a in store.dokument(did)['anhaenge']] == ['plan.pdf']


def test_schnellwahl():
    from meldesystem.ui.meldung import schnellwahl
    mittwoch = datetime(2026, 12, 9, 9, 30)
    w = dict(schnellwahl(mittwoch))
    assert w['Heute 18:00'] == datetime(2026, 12, 9, 18, 0)
    assert w['Morgen 10:00'] == datetime(2026, 12, 10, 10, 0)
    assert w['Samstag 10:00'] == datetime(2026, 12, 12, 10, 0)
    assert w['In 1 Woche'] == datetime(2026, 12, 16, 18, 0)
    abends = dict(schnellwahl(datetime(2026, 12, 12, 19, 0)))  # Samstagabend: heute vorbei, nächster Samstag
    assert 'Heute 18:00' not in abends and abends['Samstag 10:00'] == datetime(2026, 12, 19, 10, 0)
