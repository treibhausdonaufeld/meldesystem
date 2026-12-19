"""Emails (Zuordnung von HV-Antworten, neue Meldungen), Versand, Matrix und Organisationsdaten."""
import logging
from email.message import EmailMessage

import httpx
import pytest

from meldesystem import config, mailer, store, worker


def _p(pid):
    return store.person(pid)


def _email_an_hv(ticket_ids):
    """Wie „An HV melden“, aber ohne SMTP: Email bauen und Message-ID merken."""
    dok = store.an_hv_senden(ticket_ids, 'hv@verwaltung.example', 'Schadensmeldung Treibhaus Donaufeld', 'Bitte um Erledigung', [], _p('jonas'))
    msg = mailer.baue_email(store.dokument(dok), ticket_ids, ['hv@verwaltung.example'])
    store.mail_merken(msg['Message-ID'], 'aus', ticket_ids, dok)
    return msg


def _antwort(auf, text, betreff=None, von='Hausverwaltung <hv@verwaltung.example>', **kopf):
    a = EmailMessage()
    a['From'] = von
    a['To'] = 'hausmeisterei@treibhaus.example'
    a['Subject'] = betreff if betreff is not None else 'AW: ' + auf['Subject']
    a['Message-ID'] = f'<antwort-{abs(hash(text + str(betreff)))}@verwaltung.example>'
    if auf is not None and betreff is None:
        a['In-Reply-To'] = auf['Message-ID']
        a['References'] = auf['Message-ID']
    for k, v in kopf.items():
        a[k.replace('_', '-')] = v
    a.set_content(text)
    return a.as_bytes()


def test_hv_antwort_gebuendelt(umgebung):
    m1 = store.meldung_anlegen(_p('mira'), 'Heizung', ort='Wohnung')
    m2 = store.meldung_anlegen(_p('aylin'), 'Wasserhahn', ort='Wohnung')
    gesendet = _email_an_hv([m1['id'], m2['id']])
    assert m1['id'] in gesendet['Subject'] and m2['id'] in gesendet['Subject']
    assert store.meldung(m1['id'])['status'] == 'gemeldet'
    text = (f"Sehr geehrte Damen und Herren,\n\nZu {m1['id']}: Techniker kommt Montag. Unsere Vorgangsnummer: HV-4711\n\n"
            f"Zu {m2['id']}: Installateur ist beauftragt.\n\nMfG\n\n> alte Nachricht")
    erg = mailer.verarbeite(_antwort(gesendet, text, betreff='Re: Ihre Meldungen', In_Reply_To=gesendet['Message-ID']))
    assert erg['ergebnis'] == 'HV-Antwort zugeordnet' and sorted(erg['tickets']) == sorted([m1['id'], m2['id']])
    assert store.meldung(m1['id'])['hv_nr'] == 'HV-4711'
    hv1 = [e for e in store.verlauf(m1['id']) if e['kind'] == 'hv'][0]
    assert hv1['text'].startswith('Techniker kommt Montag') and hv1['document_id']
    assert 'Installateur' in [e for e in store.verlauf(m2['id']) if e['kind'] == 'hv'][0]['text']
    assert store.posteingang()[0]['processed'] == 1
    assert mailer.verarbeite(_antwort(gesendet, text, betreff='Re: Ihre Meldungen', In_Reply_To=gesendet['Message-ID']))['ergebnis'] == 'schon bekannt'
    # Die nächste Email zur Meldung antwortet im selben Faden
    weiter = _email_an_hv([m1['id']])
    assert gesendet['Message-ID'] in weiter['References']


def test_hv_antwort_betreff_und_von_hand(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Tür klemmt', ort='Wohnung')
    erg = mailer.verarbeite(_antwort(None, 'Erledigt.', betreff=f'Ihre Meldung [{t["id"]}]'))
    assert erg['tickets'] == [t['id']] and erg['grund'] == 'Ticketnummer im Betreff'
    erg = mailer.verarbeite(_antwort(None, 'Allgemeine Info zur Heizung', betreff='Info'))
    assert erg['ergebnis'] == 'HV-Email im Posteingang'
    offen = [i for i in store.posteingang() if not i['processed']]
    assert len(offen) == 1 and offen[0]['from_hv']
    # Von Hand zugeordnet: weitere Antworten in diesem Faden landen automatisch dort
    assert store.posteingang_zuordnen(offen[0]['id'], [t['id']], _p('jonas')) == [t['id']]
    erg = mailer.verarbeite(_antwort(None, 'Nachtrag', betreff='Re: Info', In_Reply_To=offen[0]['message_id']))
    assert erg['tickets'] == [t['id']]


def test_neue_meldung_per_email(umgebung):
    erg = mailer.verarbeite(_antwort(None, 'Im Keller ist eine Lampe kaputt.', betreff='Lampe kaputt', von='Mira <mira@example.org>'))
    assert erg['ergebnis'] == 'neue Meldung'
    t = store.meldung(erg['tickets'][0])
    assert t['reporter_id'] == 'mira' and t['title'] == 'Lampe kaputt' and t['source'] == 'email'
    assert umgebung.wert('SELECT COUNT(*) FROM outbox') == 1  # Eingangsbestätigung
    erg2 = mailer.verarbeite(_antwort(None, 'Es ist die Lampe beim Aufzug.', betreff=f'Re: Deine Meldung {t["id"]}', von='mira@example.org'))
    assert erg2['ergebnis'] == 'an Meldung angehängt' and store.verlauf(t['id'])[-1]['kind'] == 'mieter'
    assert mailer.verarbeite(_antwort(None, 'Werbung', betreff='Angebot', von='spam@example.net'))['ergebnis'] == 'unbekannt, im Posteingang'


def test_versand(umgebung, monkeypatch):
    gesendet = []
    monkeypatch.setattr(config.settings, 'smtp_host', 'smtp.example')
    monkeypatch.setattr(mailer, 'senden', lambda msg: gesendet.append(msg))
    t = store.meldung_anlegen(_p('mira'), 'Heizung', ort='Wohnung', dateien=[(b'BILD', 'foto.jpg', 'image/jpeg')])
    aid = store.anhaenge(t['id'])[0]['id']
    dok = store.an_hv_senden([t['id']], 'hv@verwaltung.example', 'Schadensmeldung', 'Bitte', [aid], _p('jonas'))
    worker.warteschlange_abarbeiten()
    assert len(gesendet) == 1 and t['id'] in gesendet[0]['Subject']
    assert [a.get_filename() for a in gesendet[0].iter_attachments()] == ['foto.jpg']
    assert store.dokument(dok)['delivery_status'] == 'gesendet'
    assert store.tickets_zu_message_ids([gesendet[0]['Message-ID']]) == [t['id']]


class FakeMatrix:
    def __init__(self):
        self.gesendet = []

    def __call__(self):
        from meldesystem import matrix

        b = matrix.Matrix(client=object())
        b.ich, b.raum = '@bot:treibhaus.example', '!raum:treibhaus.example'
        b.senden = lambda raum, text, bezug=None: (self.gesendet.append((raum, text, bezug)) or f'$bot{len(self.gesendet)}')
        b.medien = lambda mxc: b'BILD'
        b.anzeigename = lambda mxid: 'Fremde Person'
        return b


def test_matrix(umgebung):
    fake = FakeMatrix()
    bot = fake()
    erg = bot.ereignis({'type': 'm.room.message', 'event_id': '$1', 'sender': '@mira:treibhaus.example', 'origin_server_ts': 1_000_000,
                        'content': {'msgtype': 'm.text', 'body': 'Waschmaschine in der Waschküche ist kaputt\nSie pumpt nicht ab.'}})
    assert erg['neu']
    t = store.meldung(erg['ticket'])
    assert t['room'] == 'Waschküche' and t['title'] == 'Waschmaschine in der Waschküche ist kaputt' and t['source'] == 'matrix'
    assert erg['ticket'] in fake.gesendet[0][1] and fake.gesendet[0][2]['rel_type'] == 'm.thread'
    erg2 = bot.ereignis({'type': 'm.room.message', 'event_id': '$2', 'sender': '@mira:treibhaus.example', 'origin_server_ts': 1_030_000,
                         'content': {'msgtype': 'm.image', 'body': 'foto.jpg', 'url': 'mxc://x/y', 'info': {'mimetype': 'image/jpeg'}}})
    assert erg2 == {'ticket': erg['ticket'], 'neu': False} and len(store.anhaenge(erg['ticket'])) == 1
    erg3 = bot.ereignis({'type': 'm.room.message', 'event_id': '$3', 'sender': '@jonas:treibhaus.example', 'origin_server_ts': 1_040_000,
                         'content': {'msgtype': 'm.text', 'body': 'Schaue ich mir an', 'm.relates_to': {'rel_type': 'm.thread', 'event_id': '$1'}}})
    assert erg3['ticket'] == erg['ticket'] and store.verlauf(erg['ticket'])[-1]['kind'] == 'hm'
    erg4 = bot.ereignis({'type': 'm.room.message', 'event_id': '$4', 'sender': '@neu:treibhaus.example', 'content': {'msgtype': 'm.text', 'body': 'Licht im Stiegenhaus'}})
    assert store.meldung(erg4['ticket'])['reporter_id'] == 'mx:@neu:treibhaus.example'
    assert bot.ereignis({'type': 'm.room.message', 'event_id': '$4', 'sender': '@neu:treibhaus.example', 'content': {'msgtype': 'm.text', 'body': 'x'}}) is None


def test_matrix_start_loggt_raum_bei_fehlendem_beitritt(monkeypatch, caplog):
    from meldesystem import matrix

    monkeypatch.setattr(config.settings, 'matrix_room', '#ug-hausmeisterei:treibhaus.example')
    raum_id = '!fjN6olQhn1W9hrUu2sTL9Tx2fWcMpqihWeEu23Uc5Uo'

    def antwort(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith('/account/whoami'):
            return httpx.Response(200, json={'user_id': '@bot:treibhaus.example'})
        if request.url.path.endswith('/joined_rooms'):
            return httpx.Response(200, json={'joined_rooms': []})
        if '/directory/room/' in request.url.path:
            return httpx.Response(200, json={'room_id': raum_id})
        if '/join/' in request.url.path:
            return httpx.Response(403, json={'errcode': 'M_FORBIDDEN', 'error': 'You are not invited to this room.'})
        raise AssertionError(f'unerwartete Anfrage: {request.url}')

    with httpx.Client(transport=httpx.MockTransport(antwort), base_url='https://matrix.example') as client:
        bot = matrix.Matrix(client=client)
        with caplog.at_level(logging.INFO, logger='meldesystem.matrix'):
            assert bot.start() is False  # kein Lesen aus Matrix, nur eine Info

    assert bot.raum == ''
    assert all(r.levelno == logging.INFO for r in caplog.records)
    assert 'nur über die Web-App' in caplog.text
    assert '#ug-hausmeisterei:treibhaus.example' in caplog.text
    assert raum_id in caplog.text
    assert 'M_FORBIDDEN' in caplog.text
    assert 'eingeladen' in caplog.text


@pytest.mark.parametrize('raum', ['', 'hausmeisterei', '#unbekannt:treibhaus.example'])
def test_matrix_start_ohne_gueltigen_raum_liest_nicht(monkeypatch, caplog, raum):
    from meldesystem import matrix

    monkeypatch.setattr(config.settings, 'matrix_room', raum)

    def antwort(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith('/account/whoami'):
            return httpx.Response(200, json={'user_id': '@bot:treibhaus.example'})
        if '/directory/room/' in request.url.path:
            return httpx.Response(404, json={'errcode': 'M_NOT_FOUND', 'error': 'Room alias not found'})
        raise AssertionError(f'unerwartete Anfrage: {request.url}')

    with httpx.Client(transport=httpx.MockTransport(antwort), base_url='https://matrix.example') as client:
        bot = matrix.Matrix(client=client)
        with caplog.at_level(logging.INFO, logger='meldesystem.matrix'):
            assert bot.start() is False
    assert 'nur über die Web-App' in caplog.text and all(r.levelno == logging.INFO for r in caplog.records)


def test_matrix_starte_ohne_raum_bleibt_fuer_versand(monkeypatch):
    """Ohne nutzbaren Raum läuft keine Sync-Schleife und kein neuer Versuch; der Bot bleibt für den Versand."""
    import threading

    from meldesystem import matrix

    class Bot:
        raum = ''

        def start(self):
            return False

        def sync_schleife(self, stop):
            raise AssertionError('darf ohne Raum nicht lesen')

    monkeypatch.setattr(matrix, 'Matrix', Bot)
    stop = threading.Event()
    t = threading.Thread(target=matrix.starte, args=(stop,))
    t.start()
    for _ in range(100):
        if matrix.bot():
            break
        threading.Event().wait(0.01)
    assert isinstance(matrix.bot(), Bot)
    stop.set()
    t.join(2)
    assert not t.is_alive()
    monkeypatch.setattr(matrix, '_bot', None)


def test_gruppen_matrix_raum(umgebung, monkeypatch):
    monkeypatch.setattr(config.settings, 'matrix_group_room_template', '#{name}:treibhaus.example')
    umgebung.x("INSERT INTO groups(name, matrix_room) VALUES('Raumteam Bewegung', '#rt-bewegung:treibhaus.example')")
    umgebung.x("INSERT INTO groups(name) VALUES('AG Küche & Garten')")
    assert store.gruppen_matrix_raum('Raumteam Bewegung') == '#rt-bewegung:treibhaus.example'
    assert store.gruppen_matrix_raum('AG Küche & Garten') == '#ag-kueche-garten:treibhaus.example'
    assert store.gruppen_matrix_raum(None) == ''
    monkeypatch.setattr(config.settings, 'matrix_group_room_template', '')
    assert store.gruppen_matrix_raum('AG Küche & Garten') == ''


def test_neue_meldung_an_gruppenkanal(umgebung, monkeypatch):
    from meldesystem import matrix

    monkeypatch.setattr(config.settings, 'matrix_homeserver', 'https://matrix.example')
    monkeypatch.setattr(config.settings, 'matrix_token', 'x')
    monkeypatch.setattr(config.settings, 'matrix_group_room_template', '#{name}:treibhaus.example')
    umgebung.x("INSERT INTO rooms(name,icon,kind,area,sort,floor,label,source) VALUES('Bewegungsraum','🤸','common','Keller',300,-1,'Bewegungsraum','org')")
    umgebung.x("INSERT INTO groups(name, matrix_room) VALUES('Raumteam Bewegung', '#rt-bewegung:treibhaus.example'), ('Yoga-AG', '#yoga:treibhaus.example')")
    umgebung.x("INSERT INTO room_groups(room, group_name, source) VALUES('Bewegungsraum','Raumteam Bewegung','org'), ('Bewegungsraum','Yoga-AG','org')")
    umgebung.x("UPDATE rooms SET group_name='Raumteam Bewegung', group_source='org' WHERE name='Bewegungsraum'")

    t = store.meldung_anlegen(_p('mira'), 'Matte kaputt', 'Die Yogamatte ist gerissen', 'Bewegungsraum')
    docs = umgebung.q("SELECT * FROM documents WHERE recipient LIKE '#%'")
    assert [d['recipient'] for d in docs] == ['#rt-bewegung:treibhaus.example']  # nur die erste Gruppe
    assert t['id'] in docs[0]['body'] and 'Matte kaputt' in docs[0]['body']
    assert any('Matrix-Kanal von Raumteam Bewegung' in e['text'] for e in store.verlauf(t['id']))

    gesendet = []

    class Bot:
        def kanal_nachricht(self, alias, text):
            gesendet.append((alias, text))

    monkeypatch.setattr(matrix, '_bot', Bot())
    worker.warteschlange_abarbeiten()
    assert gesendet and gesendet[0][0] == '#rt-bewegung:treibhaus.example'
    assert store.dokument(docs[0]['id'])['delivery_status'] == 'gesendet'

    # Wohnung: kein Gruppenkanal
    store.meldung_anlegen(_p('mira'), 'Wasserhahn tropft', '', 'Wohnung')
    assert umgebung.wert("SELECT COUNT(*) FROM documents WHERE recipient LIKE '#%'") == 1


def test_matrix_kanal_nachricht_tritt_bei():
    from meldesystem import matrix

    anfragen = []

    def antwort(request: httpx.Request) -> httpx.Response:
        anfragen.append(request.url.path)
        if '/directory/room/' in request.url.path:
            return httpx.Response(200, json={'room_id': '!rt:treibhaus.example'})
        if request.url.path.endswith('/joined_rooms'):
            return httpx.Response(200, json={'joined_rooms': []})
        if '/join/' in request.url.path:
            return httpx.Response(200, json={'room_id': '!rt:treibhaus.example'})
        if '/send/m.room.message/' in request.url.path:
            return httpx.Response(200, json={'event_id': '$e'})
        raise AssertionError(f'unerwartete Anfrage: {request.url}')

    with httpx.Client(transport=httpx.MockTransport(antwort), base_url='https://matrix.example') as client:
        bot = matrix.Matrix(client=client)
        assert bot.kanal_nachricht('#rt-bewegung:treibhaus.example', 'Hallo') == '$e'
        assert bot.kanal_nachricht('#rt-bewegung:treibhaus.example', 'Nochmal') == '$e'
    assert sum('/join/' in a for a in anfragen) == 1 and sum('/directory/room/' in a for a in anfragen) == 1


def test_matrix_start_tritt_bereits_beigetretenem_raum_nicht_erneut_bei(monkeypatch, caplog):
    from meldesystem import matrix

    monkeypatch.setattr(config.settings, 'matrix_room', '#ug-hausmeisterei:treibhaus.example')
    raum_id = '!fjN6olQhn1W9hrUu2sTL9Tx2fWcMpqihWeEu23Uc5Uo'

    def antwort(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith('/account/whoami'):
            return httpx.Response(200, json={'user_id': '@bot:treibhaus.example'})
        if request.url.path.endswith('/joined_rooms'):
            return httpx.Response(200, json={'joined_rooms': [raum_id]})
        if '/directory/room/' in request.url.path:
            return httpx.Response(200, json={'room_id': raum_id})
        if '/join/' in request.url.path:
            raise AssertionError('Der Bot darf einem Raum, in dem er bereits Mitglied ist, nicht erneut beitreten')
        raise AssertionError(f'unerwartete Anfrage: {request.url}')

    with httpx.Client(transport=httpx.MockTransport(antwort), base_url='https://matrix.example') as client:
        bot = matrix.Matrix(client=client)
        with caplog.at_level(logging.INFO, logger='meldesystem.matrix'):
            bot.start()

    assert bot.raum == raum_id
    assert 'ist bereits Mitglied' in caplog.text


def test_organisation_mit_top_und_raeumen(umgebung, monkeypatch):
    from meldesystem import org

    monkeypatch.setattr(config.settings, 'room_groups', {'Werkstatt': 'Werkzeug-AG'})
    mitglieder = [
        {'username': 'mira', 'authentik_username': 'mira.b', 'displayname': 'Mira Beispiel', 'top': '33', 'groups': [{'name': 'Raumteam Sauna', 'role': 'member'}]},
        {'username': 'kim', 'authentik_username': 'kim', 'displayname': 'Kim Neu', 'top': '5', 'groups': [{'name': 'HM Werkzeug', 'parent_group': 'Hausmeisterei', 'role': 'member'}]},
        {'username': 'lu', 'displayname': 'Lu', 'top': '', 'groups': [{'name': 'Werkzeug-AG', 'role': 'coordination'}]},
    ]
    gruppen = [{'name': 'Hausmeisterei', 'parent_group': None, 'members': []}, {'name': 'HM Werkzeug', 'parent_group': 'Hausmeisterei', 'members': []},
               {'name': 'Werkzeug-AG', 'parent_group': None, 'members': []}, {'name': 'Raumteam Sauna', 'parent_group': None, 'members': [], 'matrix_room': '#rt-sauna:treibhaus.example'}]
    # GET /api/v1/rooms laut Spezifikation: Gemeinschaftsräume mit Gruppen und Koordination, Tops mit Bewohner*innen
    api_raeume = [
        {'name': 'Sauna', 'label': 'Sauna', 'floor': -1, 'kind': 'community', 'residents': [],
         'groups': [{'name': 'Raumteam Sauna', 'parent_group': None, 'coordination': []},
                    {'name': 'Werkzeug-AG', 'parent_group': None, 'coordination': [{'username': 'lu', 'displayname': 'Lu'}]}]},
        {'name': 'Viertelsaal', 'label': 'Viertelsaal', 'floor': 0, 'kind': 'community', 'residents': [],
         'groups': [{'name': 'AG Viertel', 'parent_group': None, 'coordination': []}]},
        {'name': 'Werkstatt', 'label': 'Werkstatt', 'floor': -1, 'kind': 'community', 'residents': [], 'groups': []},
        {'name': '33', 'label': 'Top 33', 'floor': 3, 'kind': 'private', 'groups': [],
         'residents': [{'username': 'mira', 'displayname': 'Mira Beispiel'}, {'username': 'kim', 'displayname': 'Kim Neu'}]},
    ]
    stand = org.uebernehmen(mitglieder, gruppen, api_raeume)
    assert stand['gemeinschaftsraeume'] == 3 and stand['tops'] == 1
    assert store.ist_hm(_p('kim'))  # über die Obergruppe
    assert _p('mira')['top'] == '33' and _p('mira')['authentik'] == 'mira.b' and _p('mira')['email'] == 'mira@example.org'
    assert _p('kim')['top'] == '33'  # Bewohner*in laut Raumverzeichnis
    assert _p('lu')['matrix'] == '@lu:treibhausdonaufeld.at'
    assert not _p('jonas')['active'] and not store.ist_hm(_p('jonas'))  # nicht mehr in der Organisation
    # Werkstatt: API nennt keine Gruppe, also ROOM_GROUPS
    assert (store.raum('Werkstatt')['group_name'], store.raum('Werkstatt')['group_source']) == ('Werkzeug-AG', 'config')
    # Sauna: zwei Gruppen aus der API, die erste ist maßgeblich; beide Ansprechpersonen sind zuständig
    assert (store.raum('Sauna')['group_name'], store.raum('Sauna')['group_source']) == ('Raumteam Sauna', 'org')
    assert store.raum_gruppen('Sauna') == ['Raumteam Sauna', 'Werkzeug-AG']
    assert 'Sauna' in store.raeume_von('lu')
    assert [k['id'] for _, k in store.raum_kontakte('Sauna')] == ['lu']
    # Matrix-Kanal der Gruppe aus der API, sonst aus dem Gruppennamen
    assert store.gruppen_matrix_raum('Raumteam Sauna') == '#rt-sauna:treibhaus.example'
    assert store.gruppen_matrix_raum('Werkzeug-AG') == '#werkzeug-ag:treibhausdonaufeld.at'
    # neuer Raum aus der API, mit Stockwerk und Symbol; Gruppe ohne Mitglieder wird trotzdem angelegt
    v = store.raum('Viertelsaal')
    assert (v['area'], v['floor'], v['source'], v['group_name'], v['icon']) == ('Erdgeschoss', 0, 'org', 'AG Viertel', '🎪')
    # mitgelieferte Gemeinschaftsräume, die die API nicht kennt, sind ausgeblendet; Wohnung, Balkon, Sonstiges bleiben
    namen = {r['name'] for r in store.raeume()}
    assert 'Bibliothek' not in namen and {'Wohnung', 'Balkon', 'Sonstiges', 'Viertelsaal', 'Sauna'} <= namen
    assert [(t['name'], t['label'], t['bewohner']) for t in store.tops()] == [('33', 'Top 33', ['Kim Neu', 'Mira Beispiel'])]
    # Meldung in der Sauna: beide Gruppen sind zuständig, Lu wird informiert
    t = store.meldung_anlegen(_p('mira'), 'Ofen kalt', ort='Sauna')
    assert store.zustaendig(t, 'lu') and any('Lu als Ansprechperson (Werkzeug-AG)' in e['text'] for e in store.verlauf(t['id']))
    # von Hand gesetzt hat Vorrang und bleibt beim nächsten Abgleich
    store.raum_gruppe_setzen('Sauna', 'AG Viertel')
    org.uebernehmen(mitglieder, gruppen, api_raeume)
    assert store.raum_gruppen('Sauna') == ['AG Viertel'] and store.raum('Sauna')['group_source'] == 'manual'
    store.raum_gruppe_setzen('Sauna', None)  # zurück zur API
    assert store.raum_gruppen('Sauna') == ['Raumteam Sauna', 'Werkzeug-AG']
    # Räume nur aus der API: was sie nicht mehr liefert, wird ausgeblendet; von Hand angelegte bleiben immer
    assert not store.raum('Fahrradkeller')['active']  # aus der API, dort nicht mehr dabei
    org.uebernehmen(mitglieder, gruppen, [r for r in api_raeume if r['name'] not in ('Viertelsaal', 'Werkstatt')])
    namen = {r['name'] for r in store.raeume()}
    assert 'Viertelsaal' not in namen and 'Werkstatt' in namen and store.raum('Werkstatt')['source'] == 'manual'
    assert store.raum('Viertelsaal')['name'] == 'Viertelsaal'  # bleibt für alte Meldungen auflösbar
    assert store.raum_kontakt('Werkstatt')['id'] == 'lu'


def test_matrix_nachricht_verlinkt_meldung(umgebung, monkeypatch):
    from meldesystem import matrix, texts

    monkeypatch.setattr(config.settings, 'matrix_homeserver', 'https://matrix.example')
    monkeypatch.setattr(config.settings, 'matrix_token', 'x')
    umgebung.x("UPDATE persons SET matrix='@mira:treibhaus.example' WHERE id='mira'")
    t = store.meldung_anlegen(_p('mira'), 'Leistung nur auf 75%', ort='Wohnung', kontakt=['matrix'])
    umgebung.x("UPDATE outbox SET status='gesendet'")
    store.an_melder_senden(t, f'Deine Meldung {t["id"]}: {t["title"]}', texts.mieter(t, 'Mathias', 0), _p('jonas'))
    gesendet = []

    class Bot:
        def direktnachricht(self, mxid, text):
            gesendet.append((mxid, text))

    monkeypatch.setattr(matrix, '_bot', Bot())
    worker.warteschlange_abarbeiten()
    url = texts.link(t['id'])
    assert gesendet and gesendet[0][0] == '@mira:treibhaus.example'
    text = gesendet[0][1]
    assert text.startswith(f'Deine [Meldung {t["id"]}: Leistung nur auf 75%]({url})\n\n')
    assert f'Deine [Meldung {t["id"]} („Leistung nur auf 75%“)]({url}) ist bei uns angekommen.' in text
    # Email bleibt ohne Markdown
    assert '](' not in store.dokument(umgebung.wert("SELECT id FROM documents WHERE kind='nachricht' ORDER BY at DESC LIMIT 1"))['body']


def test_verlinken_und_html():
    from meldesystem import texts

    t = {'id': '2026-12-004', 'title': 'Licht <aus>'}
    url = texts.link(t['id'])
    assert texts.verlinken(f'Zu Meldung {t["id"]}, nicht 2026-12-0045. {url}', [t]) == f'Zu Meldung {t["id"]}, nicht 2026-12-0045. {url}'  # schon verlinkt
    v = texts.verlinken('Meldung 2026-12-004 „Licht <aus>“ und 2026-12-0045', [t])
    assert v == f'[Meldung 2026-12-004 „Licht <aus>“]({url}) und 2026-12-0045'
    assert texts.markdown_html(v + '\nx') == f'<a href="{url}">Meldung 2026-12-004 „Licht &lt;aus&gt;“</a> und 2026-12-0045<br>x'


def test_matrix_senden_mit_formatted_body():
    from meldesystem import matrix

    inhalte = []

    def antwort(request: httpx.Request) -> httpx.Response:
        import json
        inhalte.append(json.loads(request.content))
        return httpx.Response(200, json={'event_id': '$e'})

    with httpx.Client(transport=httpx.MockTransport(antwort), base_url='https://matrix.example') as client:
        bot = matrix.Matrix(client=client)
        bot.senden('!r:x', 'Deine [Meldung 1](https://melde.example/meldung/1)\nHallo')
        bot.senden('!r:x', 'Ohne Link')
    assert inhalte[0]['format'] == 'org.matrix.custom.html'
    assert inhalte[0]['formatted_body'] == 'Deine <a href="https://melde.example/meldung/1">Meldung 1</a><br>Hallo'
    assert 'formatted_body' not in inhalte[1]
