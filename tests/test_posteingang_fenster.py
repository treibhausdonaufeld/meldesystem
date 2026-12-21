"""Posteingang HV: Meldung in einem eigenen Fenster suchen, geordnet nach Stand und Bereich (Wunsch Christian 21.12.2026)."""
from email.message import EmailMessage

from nicegui.testing import User

from meldesystem import mailer, store


def _p(pid: str) -> dict:
    return store.person(pid)


def _hv_email(betreff: str, text: str, mid: str) -> None:
    a = EmailMessage()
    a['From'] = 'Hausverwaltung <hv@verwaltung.example>'
    a['To'] = 'hausmeisterei@treibhaus.example'
    a['Subject'] = betreff
    a['Message-ID'] = f'<{mid}@verwaltung.example>'
    a.set_content(text)
    assert mailer.verarbeite(a.as_bytes())['ergebnis'] == 'HV-Email im Posteingang'


def test_suche_findet_ueber_alle_felder(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Briefkastenschloss klemmt', 'Der Schlüssel dreht sich schwer', ort='Wohnung')
    heu = store.suchtext(t)
    for suche in (t['id'], 'briefkasten', 'SCHLÜSSEL schwer', 'top 7', 'mira', 'wohnung klemmt'):
        assert store.passt_zur_suche(heu, suche), suche
    assert not store.passt_zur_suche(heu, 'heizung')
    assert store.passt_zur_suche(heu, '')
    assert 'Wohnungen' in store.bereiche_reihenfolge() or store.raum('Wohnung')['area'] in store.bereiche_reihenfolge()


async def test_fenster_suchen_filtern_und_uebernehmen(user: User, umgebung) -> None:
    keller = store.meldung_anlegen(_p('aylin'), 'Licht im Fahrradkeller flackert', ort='Fahrradkeller')
    wasch = store.meldung_anlegen(_p('ben'), 'Trockner bleibt stehen', ort='Waschküche')
    zu = store.meldung_anlegen(_p('mira'), 'Klingel summt', ort='Wohnung')
    store.stand_setzen(zu, 'erledigt', _p('jonas'))
    _hv_email('Ihre Anfrage', 'Sehr geehrte Damen und Herren, wir kümmern uns darum.', 'fenster-1')

    await user.open('/hm/posteingang')
    await user.should_see('Die App hat keinen passenden Fall gefunden.')
    user.find(marker='pe-suchen').click()
    await user.should_see('Zu welchem Fall gehört die Email?')
    # Stand „Offen“ ist vorgewählt: die abgeschlossene Meldung fehlt, die offenen stehen nach Bereich geordnet da
    await user.should_see(marker=f'fa-{keller["id"]}')
    await user.should_see(marker=f'fa-{wasch["id"]}')
    await user.should_not_see(marker=f'fa-{zu["id"]}')
    await user.should_see(store.raum('Fahrradkeller')['area'])
    user.find(marker='stand-erledigt').click()
    await user.should_see(marker=f'fa-{zu["id"]}')
    await user.should_not_see(marker=f'fa-{keller["id"]}')
    user.find(marker='stand-offen').click()
    # Suche über Ort und Text
    user.find(marker='fa-suche').type('trockner')
    await user.should_see(marker=f'fa-{wasch["id"]}')
    await user.should_not_see(marker=f'fa-{keller["id"]}')
    user.find(marker=f'fa-{wasch["id"]}').click()
    await user.should_see(f'1 ausgewählt: {wasch["id"]}')
    user.find(marker='fa-ok').click()
    # zurück auf der Seite: ausgewählt, Knopf für weitere Suche, dann übernehmen
    await user.should_see(marker=f'gewaehlt-{wasch["id"]}')
    await user.should_see('Weitere Meldung suchen')
    user.find('In Meldung übernehmen').click()
    await user.should_see('Alles zugeordnet')
    assert store.posteingang()[0]['tickets'] == [wasch['id']]


async def test_ausgewaehlte_wieder_herausnehmen(user: User, umgebung) -> None:
    t = store.meldung_anlegen(_p('mira'), 'Briefkastenschloss klemmt', ort='Wohnung')
    _hv_email('Rückfrage', 'Bitte um Rückmeldung zum Briefkastenschloss, das klemmt.', 'fenster-3')
    await user.open('/hm/posteingang')
    await user.should_see('Passt vielleicht:')
    user.find(marker=f'vorschlag-{t["id"]}').click()
    await user.should_see(marker=f'gewaehlt-{t["id"]}')
    # nach der Wahl keine Vorschläge mehr auf der Seite
    await user.should_not_see('Passt vielleicht:')
    user.find(marker=f'weg-{t["id"]}').click()
    await user.should_not_see(marker=f'gewaehlt-{t["id"]}')
    await user.should_see(marker=f'vorschlag-{t["id"]}')
