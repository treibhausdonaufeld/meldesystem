"""Meldungen an meine Teams (Wunsch vom 20.12.2026): ersetzt „Mein Bereich“, für alle Teammitglieder."""
from nicegui import app
from nicegui.testing import User

from meldesystem import org, store


def _p(pid: str) -> dict:
    return store.person(pid)


def _teams() -> None:
    """Ben ist einfaches Mitglied in zwei Raumteams, Aylin koordiniert die Waschküche, Mira ist in keinem Team."""
    org.uebernehmen(
        [{'username': 'mira', 'displayname': 'Mira Beispiel', 'top': '7', 'groups': []},
         {'username': 'ben', 'displayname': 'Ben Beispiel', 'top': '7',
          'groups': [{'name': 'Raumteam Waschküche', 'role': 'member'}, {'name': 'Raumteam Sauna', 'role': 'member'}]},
         {'username': 'aylin', 'displayname': 'Aylin Probe', 'top': '21', 'groups': [{'name': 'Raumteam Waschküche', 'role': 'coordination'}]},
         {'username': 'jonas', 'displayname': 'Jonas Muster', 'top': '14', 'groups': [{'name': 'Hausmeisterei', 'role': 'member'}]}],
        [{'name': 'Raumteam Waschküche', 'parent_group': None, 'members': []}, {'name': 'Raumteam Sauna', 'parent_group': None, 'members': []},
         {'name': 'Hausmeisterei', 'parent_group': None, 'members': []}])


def test_meldungen_an_teams(umgebung):
    _teams()
    assert store.raum('Waschküche')['group_name'] == 'Raumteam Waschküche' and store.raum('Sauna')['group_name'] == 'Raumteam Sauna'
    trockner = store.meldung_anlegen(_p('mira'), 'Trockner bleibt kalt', ort='Waschküche')
    sauna = store.meldung_anlegen(_p('mira'), 'Saunaofen geht aus', ort='Sauna')
    keller = store.meldung_anlegen(_p('mira'), 'Licht im Fahrradkeller kaputt', ort='Fahrradkeller')
    store.stand_setzen(sauna, 'erledigt', _p('jonas'))
    teams = {g: [t['id'] for t in ts] for g, _, ts in store.meldungen_an_teams(_p('ben'))}
    assert teams == {'Raumteam Sauna': [sauna['id']], 'Raumteam Waschküche': [trockner['id']]}
    # einfache Mitglieder dürfen die Meldungen ihrer Teams sehen, aber nicht die anderer Räume
    assert store.sichtbar(store.meldung(trockner['id']), _p('ben')) and not store.sichtbar(keller, _p('ben'))
    assert store.teams_mit_raeumen('mira') == [] and store.sichtbar(trockner, _p('aylin'))


async def test_seite_meldungen_an_meine_teams(user: User, umgebung) -> None:
    _teams()
    trockner = store.meldung_anlegen(_p('mira'), 'Trockner bleibt kalt', ort='Waschküche')
    sauna = store.meldung_anlegen(_p('mira'), 'Saunaofen geht aus', ort='Sauna')
    store.stand_setzen(sauna, 'erledigt', _p('jonas'))
    await user.open('/')
    app.storage.user['dev_uid'] = 'ben'
    await user.open('/meine')
    await user.should_see('Meldungen an meine Teams')  # Pille links
    await user.open('/bereich')  # alte Adresse leitet weiter
    await user.should_see('Meldungen aus den Räumen, für die Deine Teams zuständig sind.')
    await user.should_see('Raumteam Waschküche')
    await user.should_see('Raumteam Sauna')
    await user.should_see('Trockner bleibt kalt')
    await user.should_see('Keine offenen Meldungen.')  # Sauna: nur abgeschlossene, zum Aufklappen
    await user.should_see('Abgeschlossen')
    await user.should_not_see('Du bist Ansprechperson')  # Ben ist nur Mitglied
    # die Meldung selbst darf Ben lesen und der Hausmeisterei eine Info schreiben
    await user.open(f'/meldung/{trockner["id"]}')
    await user.should_see('weil Dein Team für Waschküche zuständig ist')
    await user.should_see('Weißt Du etwas dazu?')
    await user.should_not_see('fragen wir Dich alle zwei Wochen')  # Nachfragen nur für die meldende Person
    # Aylin koordiniert: sieht den Hinweis für Ansprechpersonen
    app.storage.user['dev_uid'] = 'aylin'
    await user.open('/teams')
    await user.should_see('Du bist Ansprechperson')
    # Mira ist in keinem Team: keine Pille
    app.storage.user['dev_uid'] = 'mira'
    await user.open('/meine')
    await user.should_not_see('Meldungen an meine Teams')
