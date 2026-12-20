"""Wunsch Christian (15.12.2026): Außerhalb der Wohnung gibt es den Kontaktweg „Gar nicht, nur melden“. Dann gehen keine
Nachfragen und Nachrichten an die meldende Person, nur beim Abschluss durch die Hausmeisterei eine kurze Nachricht über Matrix."""
from nicegui import ui
from nicegui.testing import User

from meldesystem import store, worker
from meldesystem.domain import NUR_MELDEN, PRIO_WARTEZEIT, jetzt


def _p(pid):
    return store.person(pid)


def _nachrichten_an(pid: str, tid: str) -> list[dict]:
    return store.get_db().q("SELECT d.* FROM documents d JOIN document_tickets x ON x.document_id=d.id WHERE x.ticket_id=? AND d.recipient_id=?",
                            (tid, pid))


def test_nur_melden_nur_ausserhalb_der_wohnung(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Licht flackert', ort='Waschküche', kontakt=[NUR_MELDEN])
    assert t['contact'] == NUR_MELDEN and store.nur_melden(t)
    assert t['next_check'] is None  # keine Nachfragen „Ist das Problem gelöst?“
    assert store.kontaktwege(t) == ['matrix']
    for ort in ('Wohnung', 'Balkon'):  # der Balkon gehört zur Wohnung
        x = store.meldung_anlegen(_p('mira'), 'Tür klemmt', ort=ort, kontakt=[NUR_MELDEN])
        assert x['contact'] == 'email' and not store.nur_melden(x) and x['next_check']


def test_abschluss_geht_fest_ueber_matrix(umgebung):
    jonas = _p('jonas')
    t = store.meldung_anlegen(_p('mira'), 'Licht flackert', ort='Waschküche', kontakt=[NUR_MELDEN])
    andere = store.meldung_anlegen(_p('mira'), 'Trockner laut', ort='Waschküche', kontakt=['matrix', 'email'])
    store.stand_setzen(store.meldung(t['id']), 'erledigt', jonas)
    store.stand_setzen(store.meldung(andere['id']), 'erledigt', jonas)
    (dok,) = _nachrichten_an('mira', t['id'])
    assert dok['subject'].startswith(f'Erledigt: {t["id"]}') and dok['body'].startswith('Hallo Mira,')
    assert 'ist erledigt' in dok['body']
    assert worker._wege(store.dokument(dok['id']), _p('mira')) == ['matrix']
    assert store.get_db().wert("SELECT COUNT(*) FROM events WHERE ticket_id=? AND text LIKE 'Mira über den Abschluss informiert (per Matrix)%'",
                               (t['id'],), 0) == 1
    # mit den anderen Kontaktwegen schickt die App beim Abschluss weiterhin nichts von selbst
    assert _nachrichten_an('mira', andere['id']) == []


def test_ohne_matrix_konto_per_email(umgebung):
    t = store.meldung_anlegen(_p('ben'), 'Licht flackert', ort='Waschküche', kontakt=[NUR_MELDEN])
    store.stand_setzen(store.meldung(t['id']), 'erledigt', _p('jonas'))
    (dok,) = _nachrichten_an('ben', t['id'])
    assert worker._wege(store.dokument(dok['id']), _p('ben')) == ['email']


def test_keine_nachfragen_und_keine_prio_nachricht(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Licht flackert', ort='Waschküche', kontakt=[NUR_MELDEN])
    store.get_db().x('UPDATE tickets SET next_check=? WHERE id=?', (jetzt() - 10, t['id']))  # auch wenn doch ein Termin da wäre
    assert worker.nachfragen_senden() == 0
    assert store.faellige_nachfragen(_p('mira')) == []
    store.dringlichkeit_setzen(store.meldung(t['id']), 1, _p('jonas'))
    store.get_db().x('UPDATE tickets SET prio_change_at=? WHERE id=?', (jetzt() - PRIO_WARTEZEIT - 1, t['id']))
    worker.prio_nachrichten_senden()
    assert _nachrichten_an('mira', t['id']) == []
    assert store.meldung(t['id'])['prio_change_at'] is None
    # Wieder öffnen nach dem Abschluss bringt keine Nachfragen zurück
    store.stand_setzen(store.meldung(t['id']), 'erledigt', _p('jonas'))
    store.stand_setzen(store.meldung(t['id']), 'neu', _p('jonas'))
    assert store.meldung(t['id'])['next_check'] is None


def test_bearbeiten_wechselt_kontaktweg(umgebung):
    mira = _p('mira')
    t = store.meldung_anlegen(mira, 'Licht flackert', ort='Waschküche', kontakt=[NUR_MELDEN])
    # in die Wohnung verschoben: „nur melden“ gilt dort nicht, wieder mit Nachfragen
    store.mieter_bearbeiten(store.meldung(t['id']), mira, 'Licht flackert', '', 'Wohnung', 2, [NUR_MELDEN])
    x = store.meldung(t['id'])
    assert x['contact'] == 'email' and x['next_check']
    store.mieter_bearbeiten(x, mira, 'Licht flackert', '', 'Sauna', 2, [NUR_MELDEN])
    x = store.meldung(t['id'])
    assert x['contact'] == NUR_MELDEN and x['next_check'] is None


async def test_meldeseite_zeigt_option_nur_ausserhalb_der_wohnung(user: User, umgebung) -> None:
    await user.open('/neu')
    await user.should_see('Wo ist es?')
    await user.should_see('pro Schaden oder Mangel eine eigene Meldung')
    await user.should_not_see('Gar nicht, nur melden')
    ort = next(s for s in user.find(kind=ui.select).elements if s.value == 'Wohnung')
    ort.value = 'Balkon'
    await user.should_not_see('Gar nicht, nur melden')
    ort.value = 'Waschküche'
    await user.should_see('Gar nicht, nur melden')
    user.find('Gar nicht, nur melden').click()
    await user.should_see('nur eine kurze Nachricht über Matrix')
    user.find('Heizung im Schlafzimmer bleibt kalt').type('Licht im Gang flackert')
    user.find('Meldung absenden').click()
    await user.should_see('🖨 PDF / Drucken')  # erst nach dem Abgleich (Fenster) geht es zur neuen Meldung
    await user.should_see('Licht im Gang flackert')
    t = store.meldungen("WHERE title='Licht im Gang flackert'")[0]
    assert t['contact'] == NUR_MELDEN and t['room'] == 'Waschküche'
