"""KI-Anbindung (docs/KI-ANBINDUNG.md): ohne Einstellung aus, Platzhalter statt Namen, Protokoll ohne Text, bei jeder Störung
weiter ohne KI. Die Antworten des Modells sind nachgebaut (httpx.MockTransport): kein echter Dienst, keine Kosten."""
import json

import httpx
import pytest
from nicegui import ui
from nicegui.testing import User

from meldesystem import config, ki, store
from meldesystem.ui import abgleich


def _p(pid: str) -> dict:
    return store.person(pid)


class FakeModell:
    """Nimmt Anfragen entgegen und antwortet der Reihe nach mit den hinterlegten Antworten (Text, Funktion oder Fehler)."""

    def __init__(self) -> None:
        self.anfragen: list[dict] = []
        self.koepfe: list[httpx.Headers] = []
        self.antworten: list = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        daten = json.loads(request.content)
        self.anfragen.append(daten)
        self.koepfe.append(request.headers)
        a = self.antworten.pop(0) if self.antworten else '{}'
        if isinstance(a, Exception):
            raise a
        if isinstance(a, int):
            return httpx.Response(a, json={'error': 'kaputt'})
        inhalt = a(daten['messages'][-1]['content']) if callable(a) else a
        return httpx.Response(200, json={'choices': [{'message': {'role': 'assistant', 'content': inhalt}}],
                                         'usage': {'prompt_tokens': 120, 'completion_tokens': 30}})


@pytest.fixture()
def modell(umgebung, monkeypatch) -> FakeModell:
    f = FakeModell()
    monkeypatch.setattr(config.settings, 'llm_base_url', 'https://llm.example/v1')
    monkeypatch.setattr(config.settings, 'llm_model', 'testmodell')
    monkeypatch.setattr(config.settings, 'llm_api_key', 'test-schluessel')
    monkeypatch.setattr(ki, 'TRANSPORT', httpx.MockTransport(f))
    return f


def test_ohne_einstellung_keine_ki(umgebung):
    assert not ki.aktiv()
    assert ki.ausfuehren(ki.formulieren('Hallo', 'freundlich')) is None
    assert umgebung.wert('SELECT COUNT(*) FROM ki_log', (), 0) == 0


def test_maske_ersetzt_und_setzt_wieder_ein():
    m = ki.Maske(['Mira Beispiel', 'Jonas Muster'])
    roh = ('Liebe Mira, Frau Beispiel aus Top 7 meldet 2026-12-031. Erreichbar unter mira@example.org oder 0660 1234567. '
           'Mira Beispiel wohnt in top 7.')
    weg = m(roh)
    for privat in ('Mira', 'Beispiel', 'Top 7', 'top 7', 'mira@example.org', '0660 1234567'):
        assert privat not in weg
    assert '2026-12-031' in weg  # Meldungsnummern bleiben
    assert weg.count('[Top A]') == 2 and '[Email 1]' in weg and '[Telefon 1]' in weg
    assert m.zurueck(weg).replace('top 7', 'Top 7') == roh.replace('top 7', 'Top 7')


def test_anfrage_platzhalter_und_protokoll_ohne_text(modell):
    modell.antworten = [lambda text: 'Überarbeitet: ' + text]
    neu = ki.ausfuehren(ki.formulieren('Liebe Mira, der Schlosser kommt am Montag zu Top 7.', 'freundlich'))
    assert neu == 'Überarbeitet: Liebe Mira, der Schlosser kommt am Montag zu Top 7.'
    gesendet = json.dumps(modell.anfragen[0], ensure_ascii=False)
    assert 'Mira' not in gesendet and 'Top 7' not in gesendet and '[Person 1]' in gesendet
    assert modell.anfragen[0]['model'] == 'testmodell'
    assert modell.koepfe[0]['authorization'] == 'Bearer test-schluessel'
    log = store.get_db().q('SELECT * FROM ki_log')
    assert len(log) == 1 and log[0]['purpose'] == 'formulieren' and log[0]['ok'] == 1
    assert (log[0]['tokens_in'], log[0]['tokens_out']) == (120, 30)
    assert 'Schlosser' not in json.dumps(log, ensure_ascii=False)
    assert ki.nutzung()['heute']['n'] == 1


def test_fehler_zeitueberschreitung_und_tageslimit(modell, monkeypatch):
    modell.antworten = [500, httpx.ReadTimeout('zu langsam'), 'kein JSON']
    assert ki.ausfuehren(ki.formulieren('Text', 'sachlich')) is None
    assert ki.ausfuehren(ki.formulieren('Text', 'sachlich')) is None
    assert ki.ausfuehren(ki.gleicher_schaden('Licht', '', 'Waschküche', [])) is None  # unbrauchbare Antwort
    fehler = [r['error'] for r in store.get_db().q('SELECT error FROM ki_log ORDER BY id')]
    assert fehler[:2] == ['HTTP 500', 'ReadTimeout']
    monkeypatch.setattr(config.settings, 'llm_max_per_day', 3)
    assert ki.ausfuehren(ki.formulieren('Text', 'sachlich')) is None
    assert len(modell.anfragen) == 3  # die vierte Anfrage ging gar nicht hinaus


async def test_abgleich_mit_ki_findet_umschreibung(modell):
    alt = store.meldung_anlegen(_p('aylin'), 'Trockner bleibt stehen', 'Mitten im Programm geht er aus', 'Waschküche', 2)
    anders = store.meldung_anlegen(_p('ben'), 'Licht flackert', ort='Waschküche')
    titel = 'Wäschetrockner hört nach zehn Minuten auf'
    assert not store.aehnliche_meldungen(titel, '', 'Waschküche', '', _p('mira'))  # die Wortsuche allein findet ihn nicht
    modell.antworten = [json.dumps({'gleich': [{'nr': alt['id'], 'sicherheit': 0.93}, {'nr': anders['id'], 'sicherheit': 0.2},
                                               {'nr': '2099-01-001', 'sicherheit': 1}]})]
    faelle = await abgleich.gleiche_faelle(titel, '', 'Waschküche', '', _p('mira'))
    assert [t['id'] for t in faelle] == [alt['id']]
    gesendet = json.loads(modell.anfragen[0]['messages'][1]['content'])
    assert {k['nr'] for k in gesendet['kandidaten']} == {alt['id'], anders['id']}
    assert modell.anfragen[0]['response_format'] == {'type': 'json_object'}
    # nicht sicher genug: keine Nachfrage
    modell.antworten = [json.dumps({'gleich': [{'nr': alt['id'], 'sicherheit': 0.6}]})]
    assert await abgleich.gleiche_faelle(titel, '', 'Waschküche', '', _p('mira')) == []
    # KI gestört: Wortsuche wie bisher
    modell.antworten = [503]
    faelle = await abgleich.gleiche_faelle('Trockner bleibt stehen', '', 'Waschküche', '', _p('mira'))
    assert [t['id'] for t in faelle] == [alt['id']]


def test_matrix_meldung_mit_ki(modell):
    from tests.test_mail_matrix_org import FakeMatrix

    bot = FakeMatrix()()
    modell.antworten = [json.dumps({'titel': 'Wasser tropft von der Decke', 'ort': 'Fahrradkeller', 'dringlichkeit': 1}),
                        json.dumps({'titel': 'Irgendwas', 'ort': 'Mond', 'dringlichkeit': 1})]
    erg = bot.ereignis({'type': 'm.room.message', 'event_id': '$k1', 'sender': '@mira:treibhaus.example',
                        'content': {'msgtype': 'm.text', 'body': 'Hallo, bei den Rädern unten tropft es seit heute stark von der Decke!'}})
    t = store.meldung(erg['ticket'])
    assert (t['title'], t['room'], t['urgency']) == ('Wasser tropft von der Decke', 'Fahrradkeller', 1)
    assert 'Rädern unten tropft' in t['description']
    # Ort, den es nicht gibt: wie ohne KI
    erg2 = bot.ereignis({'type': 'm.room.message', 'event_id': '$k2', 'sender': '@mira:treibhaus.example',
                         'content': {'msgtype': 'm.text', 'body': 'Sauna wird nicht warm'}})
    t2 = store.meldung(erg2['ticket'])
    assert (t2['title'], t2['room'], t2['urgency']) == ('Sauna wird nicht warm', 'Sauna', 2)


def test_zusammenfassung_setzt_namen_wieder_ein(modell):
    modell.antworten = [lambda text: 'Kurz: ' + text.split('\n')[0]]
    neu = ki.ausfuehren(ki.zusammenfassung('Mira Beispiel meldet: Heizung kalt.\nWeiteres.'))
    assert neu == 'Kurz: Mira Beispiel meldet: Heizung kalt.'
    assert 'Mira' not in json.dumps(modell.anfragen[0], ensure_ascii=False)


def test_maske_haus_ist_keine_person_und_platzhalter_ohne_klammern():
    m = ki.Maske(['Mira Beispiel', 'Hausmeisterei Treibhaus Donaufeld', 'Treibhaus Donaufeld Vorstand'])
    weg = m('Hausmeisterei Treibhaus Donaufeld (Top 7) schreibt für Mira Beispiel.')
    assert 'Hausmeisterei Treibhaus Donaufeld' in weg and '[Person 1]' in weg and '[Top A]' in weg
    # Das Modell lässt die Klammern weg oder nennt einen Platzhalter, den es nie gab
    assert m.zurueck('Die Hausmeisterei (Top A) schreibt für Person 1, nicht für Top B.') == \
        'Die Hausmeisterei (Top 7) schreibt für Mira Beispiel, nicht für Top B.'


def test_zusammenfassung_ohne_standzeile_und_ohne_klammern_um_daten(modell):
    modell.antworten = ['Am [03.02.2099] meldete [Person 1] einen Heizungsausfall (HV-Nummer [4711], Meldung [2099-01-001]).']
    entwurf = 'Mira Beispiel meldet am 03.02. einen Heizungsausfall.\n\nStand: 04.02.2099, 10:00 · Meldesystem Treibhaus Donaufeld'
    neu = ki.ausfuehren(ki.zusammenfassung(entwurf, lang=True))
    assert neu == ('Am 03.02.2099 meldete Mira Beispiel einen Heizungsausfall (HV-Nummer 4711, Meldung 2099-01-001).'
                   '\n\nStand: 04.02.2099, 10:00 · Meldesystem Treibhaus Donaufeld')
    assert 'Stand:' not in modell.anfragen[0]['messages'][1]['content']


def test_formulieren_laesst_gruss_und_unterschrift_stehen(modell):
    entwurf = ('Sehr geehrte Damen und Herren,\n\nbitte teilen Sie uns den Stand mit.\n\n'
               'Freundliche Grüße\nMira Beispiel\nHausmeisterei Treibhaus Donaufeld')
    modell.antworten = ['Sehr geehrte Damen und Herren,\n\nwir bitten freundlich um eine kurze Rückmeldung.\n\nBeste Grüße\n[Person 1]']
    neu = ki.ausfuehren(ki.formulieren(entwurf, 'freundlich'))
    assert neu == ('Sehr geehrte Damen und Herren,\n\nwir bitten freundlich um eine kurze Rückmeldung.\n\n'
                   'Freundliche Grüße\nMira Beispiel\nHausmeisterei Treibhaus Donaufeld')
    gesendet = modell.anfragen[0]['messages'][1]['content']
    assert 'Grüße' not in gesendet and 'Hausmeisterei' not in gesendet
    # Ohne Gruß im Entwurf bleibt alles, wie das Modell es schreibt
    modell.antworten = [lambda text: text + ' Danke!']
    assert ki.ausfuehren(ki.formulieren('Hallo {Vorname}, der Schlosser kommt am Montag.', 'freundlich')).endswith('Montag. Danke!')


async def test_posteingang_ki_vorschlag(user: User, modell) -> None:
    from email.message import EmailMessage

    from meldesystem import mailer

    t = store.meldung_anlegen(_p('mira'), 'Klingel summt', ort='Wohnung')
    store.meldung_anlegen(_p('aylin'), 'Trockner bleibt stehen', ort='Waschküche')
    a = EmailMessage()
    a['From'] = 'Hausverwaltung <hv@verwaltung.example>'
    a['To'] = 'hausmeisterei@treibhaus.example'
    a['Subject'] = 'Ihre Anfrage'
    a['Message-ID'] = '<ki-1@verwaltung.example>'
    a.set_content('Der Elektriker sieht sich die Gegensprechanlage bei Frau Beispiel an.')
    assert mailer.verarbeite(a.as_bytes())['ergebnis'] == 'HV-Email im Posteingang'
    modell.antworten = [json.dumps({'passend': [{'nr': t['id'], 'sicherheit': 0.8}]})]
    await user.open('/hm/posteingang')
    user.find(marker='ki-posteingang').click()
    await user.should_see(marker=f'ki-vorschlag-{t["id"]}')
    assert 'Beispiel' not in json.dumps(modell.anfragen[0], ensure_ascii=False)
    user.find(marker=f'ki-vorschlag-{t["id"]}').click()
    await user.should_see(marker=f'gewaehlt-{t["id"]}')
    await user.open('/hm/versand')
    await user.should_see(marker='ki-nutzung')


async def test_meldungsseite_ki_knoepfe(user: User, modell) -> None:
    t = store.meldung_anlegen(_p('mira'), 'Heizung kalt', 'Im Schlafzimmer bleibt die Heizung kalt.', ort='Wohnung')
    await user.open(f'/meldung/{t["id"]}')
    # Zusammenfassung: flüssiger Text, Namen wieder eingesetzt
    modell.antworten = [lambda text: 'Flüssig: Meldung von [Person 1].' if '[Person 1]' in text else 'Flüssig.']
    user.find('✨ Zusammenfassung erstellen').click()
    user.find(marker='ki-zusammenfassung').click()
    await user.should_see('Flüssig: Meldung von Mira Beispiel.')
    # Email an die HV: Text in der gewählten Tonart überarbeiten
    modell.antworten = [lambda text: 'Sehr geehrte Damen und Herren, überarbeitet.']
    user.find('Schließen').click()
    for menue in user.find(kind=ui.menu).elements:  # „+“ öffnet das Menü der nächsten Aktionen (im Browser per Klick)
        menue.open()
    user.find(marker='aktion-hv').click()
    user.find(marker='ki-formulieren').click()
    await user.should_see('Sehr geehrte Damen und Herren, überarbeitet.')
    assert [a['messages'][0]['content'][:40] for a in modell.anfragen][1].startswith('Du überarbeitest')
