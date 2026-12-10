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
    for pfad, text in [('/hm/hv', 'Heizung & Lüftung (1)'), ('/hm/raeume', 'Waschküche'), ('/hm/posteingang', 'Nichts zuzuordnen'),
                       ('/hm/erinnerungen', 'Keine Antwort der Hausverwaltung'), ('/hm/versand', 'Versand'), ('/neu', 'Wie dringend ist es?'), ('/hm/gewerke', 'Email an die HV vorbereiten')]:
        await user.open(pfad)
        await user.should_see(text)


async def test_melden_und_rechte(user: User, mit_daten) -> None:
    from nicegui import app

    await user.open('/neu')
    user.find('Heizung im Schlafzimmer bleibt kalt').type('Licht im Gang flackert')
    user.find('Meldung absenden').click()
    await user.should_see('Licht im Gang flackert')
    t = store.meldungen("WHERE title='Licht im Gang flackert'")[0]
    assert t['reporter_id'] == 'jonas' and t['trade'] == 'Elektrik'
    # Aylin (keine Hausmeisterei) sieht die Hausmeisterei-Seiten und fremde Meldungen nicht
    app.storage.user['dev_uid'] = 'aylin'
    await user.open('/hm')
    await user.should_see('nur für die Hausmeisterei')
    await user.open(f'/meldung/{t["id"]}')
    await user.should_see('Du darfst sie nicht sehen', retries=3)
