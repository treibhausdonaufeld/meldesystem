"""Oberfläche (NiceGUI, simuliert ohne Browser): Seiten laden, melden, Rechte."""
import pytest
from nicegui.testing import User

from meldesystem import store


@pytest.fixture()
def mit_daten(umgebung):
    store.meldung_anlegen(store.person('mira'), 'Kein Warmwasser im Bad', 'Seit gestern kalt', 'Wohnung', 1)
    return umgebung


async def test_seiten(user: User, mit_daten) -> None:
    await user.open('/')  # ohne Anmeldung: erste Person der Hausmeisterei
    await user.should_see('Herzlich Willkommen auf der Seite der Hausmeisterei')
    await user.should_see('Meine Meldungen ansehen')
    await user.open('/meine')
    await user.should_see('Meine Meldungen')
    await user.should_see('Jonas Muster')
    await user.open('/hm')
    await user.should_see('Kein Warmwasser im Bad')
    await user.should_see('NEU')
    t = store.meldungen()[0]
    await user.open(f'/meldung/{t["id"]}')
    await user.should_see('Auf einen Blick')
    await user.should_see('An HV melden')
    assert store.meldung(t['id'])['seen_hm'] == 1
    for pfad, text in [('/hm/hv', 'Heizung & Lüftung (1)'), ('/hm/raeume', 'Waschküche'), ('/hm/posteingang', 'Alles zugeordnet'),
                       ('/hm/erinnerungen', 'Keine Antwort der Hausverwaltung'), ('/hm/versand', 'Versand'), ('/neu', 'Wie dringend ist es?'), ('/hm/gewerke', 'Email an die HV vorbereiten')]:
        await user.open(pfad)
        await user.should_see(text)


async def test_melden_und_rechte(user: User, mit_daten) -> None:
    from nicegui import app

    await user.open('/neu')
    await user.should_see('pro Schaden oder Mangel eine eigene Meldung')
    user.find('Heizung im Schlafzimmer bleibt kalt').type('Licht im Gang flackert')
    user.find('Meldung absenden').click()
    await user.should_see('🖨 PDF / Drucken')  # erst nach dem Abgleich (Fenster) geht es zur neuen Meldung
    await user.should_see('Licht im Gang flackert')
    t = store.meldungen("WHERE title='Licht im Gang flackert'")[0]
    assert t['reporter_id'] == 'jonas' and t['trade'] == 'Elektrik'
    # Aylin (keine Hausmeisterei) sieht die Hausmeisterei-Seiten und fremde Meldungen nicht
    app.storage.user['dev_uid'] = 'aylin'
    await user.open('/hm')
    await user.should_see('nur für die Hausmeisterei')
    await user.open(f'/meldung/{t["id"]}')
    await user.should_see('Du darfst sie nicht sehen', retries=3)


async def test_ort_ausserhalb_der_raumliste(user: User, mit_daten) -> None:
    # Listen-Import oder umbenannter/gelöschter Raum: Die Meldung hat einen Ort, den es in der Raumliste nicht gibt.
    # Vorher brach die Seite der Hausmeisterei mit „Invalid value“ ab (Fehler 500).
    t = store.meldung_anlegen(store.person('mira'), 'Feststeller hält nicht', 'Tür fällt zu', 'Viertelküche', 2)
    assert not store.get_db().one('SELECT 1 FROM rooms WHERE name=?', ('Viertelküche',))
    await user.open(f'/meldung/{t["id"]}')
    await user.should_see('Weitere Angaben')
    await user.should_see('Viertelküche')
