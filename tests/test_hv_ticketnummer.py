"""Wunsch Christian (13.12.2026): Feld „Ticketnummer der Hausverwaltung“, automatisch aus dem Emailverkehr übernommen."""
from email.message import EmailMessage

import pytest
from nicegui.testing import User

from meldesystem import mailer, store
from meldesystem.domain import hv_nummer


def _p(pid):
    return store.person(pid)


def _email_an_hv(ticket_ids):
    dok = store.an_hv_senden(ticket_ids, 'hv@verwaltung.example', 'Schadensmeldung Treibhaus Donaufeld', 'Bitte um Erledigung', [], _p('jonas'))
    msg = mailer.baue_email(store.dokument(dok), ticket_ids, ['hv@verwaltung.example'])
    store.mail_merken(msg['Message-ID'], 'aus', ticket_ids, dok)
    return msg


def _hv_email(text, betreff, antwort_auf=None):
    a = EmailMessage()
    a['From'] = 'Hausverwaltung <hv@verwaltung.example>'
    a['To'] = 'hausmeisterei@treibhaus.example'
    a['Subject'] = betreff
    a['Message-ID'] = f'<hv-{abs(hash(text + betreff))}@verwaltung.example>'
    if antwort_auf is not None:
        a['In-Reply-To'] = antwort_auf['Message-ID']
    a.set_content(text)
    return a.as_bytes()


def _hv_eintraege(tid):
    return [e for e in store.verlauf(tid) if e['kind'] == 'hv']


@pytest.mark.parametrize('text, nummer', [
    ('Unsere Vorgangsnummer: HV-4711', 'HV-4711'),
    ('Ihre Vorgangsnummer lautet 98765.', '98765'),
    ('Ticketnummer ist 4711', '4711'),
    ('AW: Meldung 2026-12-213 [Ticket#2026121310000012]', '2026121310000012'),
    ('Ticket-Id [12345] Heizung', '12345'),
    ('Vorgangs-Nr.: SAG-2026/1234, Termin Montag', 'SAG-2026/1234'),
    # unsere eigene Nummer, die die HV zitiert, ist keine Nummer der HV
    ('Zu Ihrer Ticketnummer 2026-12-213: Techniker kommt. Unsere Vorgangsnummer ist 4711.', '4711'),
    ('Bitte nennen Sie unsere Ticketnummer 2026-12-213.', ''),
    ('Ticketnummer 07-2026-052', ''),
    ('Wir melden uns am 13.12.2026.', ''),
])
def test_hv_nummer_erkennen(text, nummer):
    assert hv_nummer(text) == nummer


def test_nummer_aus_dem_betreff_wird_eingetragen(umgebung):
    m = store.meldung_anlegen(_p('mira'), 'Heizung kalt', ort='Wohnung')
    gesendet = _email_an_hv([m['id']])
    erg = mailer.verarbeite(_hv_email('Wir kümmern uns darum.', f'AW: {gesendet["Subject"]} [Ticket#4455667]', gesendet))
    assert erg['tickets'] == [m['id']]
    assert store.meldung(m['id'])['hv_nr'] == '4455667'
    assert 'Ticketnummer der Hausverwaltung: 4455667' in _hv_eintraege(m['id'])[-1]['text']


def test_spaetere_email_nur_mit_der_nummer_der_hv(umgebung):
    m = store.meldung_anlegen(_p('mira'), 'Heizung kalt', ort='Wohnung')
    gesendet = _email_an_hv([m['id']])
    mailer.verarbeite(_hv_email('Ihre Vorgangsnummer lautet 4455667.', f'AW: {gesendet["Subject"]}', gesendet))
    assert store.meldung(m['id'])['hv_nr'] == '4455667'
    # neue Email der HV ohne Bezug auf unsere Email und ohne unsere Nummer
    erg = mailer.verarbeite(_hv_email('Der Installateur kommt am Dienstag um 9 Uhr.', '[Ticket#4455667] Terminbestätigung'))
    assert erg['tickets'] == [m['id']] and erg['grund'] == 'Ticketnummer der HV'
    assert _hv_eintraege(m['id'])[-1]['text'].startswith('Der Installateur kommt am Dienstag')


def test_eingetragene_nummer_bleibt(umgebung):
    m = store.meldung_anlegen(_p('mira'), 'Heizung kalt', ort='Wohnung')
    store.feld_setzen(m, 'hv_nr', 'HV-1111', _p('jonas'))
    gesendet = _email_an_hv([m['id']])
    mailer.verarbeite(_hv_email('Unsere Vorgangsnummer: HV-2222', f'AW: {gesendet["Subject"]}', gesendet))
    assert store.meldung(m['id'])['hv_nr'] == 'HV-1111'
    assert 'Ticketnummer der Hausverwaltung laut Email: HV-2222 (eingetragen bleibt HV-1111)' in _hv_eintraege(m['id'])[-1]['text']
    assert 'Ticketnummer der Hausverwaltung geändert: – → HV-1111.' in [e['text'] for e in store.verlauf(m['id'])]


def test_unsere_eigene_nummer_wird_nicht_eingetragen(umgebung):
    m = store.meldung_anlegen(_p('mira'), 'Heizung kalt', ort='Wohnung')
    gesendet = _email_an_hv([m['id']])
    mailer.verarbeite(_hv_email(f'Zu Ihrer Ticketnummer {m["id"]}: wir haben den Installateur beauftragt.', f'AW: {gesendet["Subject"]}', gesendet))
    assert store.meldung(m['id'])['hv_nr'] == ''


def test_posteingang_von_hand_mit_nummer_im_betreff(umgebung):
    m = store.meldung_anlegen(_p('mira'), 'Heizung kalt', ort='Wohnung')
    erg = mailer.verarbeite(_hv_email('Wir haben Ihre Meldung aufgenommen.', 'Ihre Anfrage – Ticket-Id [778899]'))
    assert erg['ergebnis'] == 'HV-Email im Posteingang'
    offen = [i for i in store.posteingang() if not i['processed']][0]
    store.posteingang_zuordnen(offen['id'], [m['id']], _p('jonas'))
    assert store.meldung(m['id'])['hv_nr'] == '778899'


async def test_feld_heisst_ticketnummer_der_hausverwaltung(user: User, umgebung) -> None:
    m = store.meldung_anlegen(_p('mira'), 'Heizung kalt', ort='Wohnung')
    await user.open(f'/meldung/{m["id"]}')
    await user.should_see('Weitere Angaben')
    await user.should_see('Ticketnummer der Hausverwaltung')
    await user.should_not_see('Nummer der HV')
