"""Wünsche vom 19.12.2026: Willkommensseite, Abgleich beim Melden, „Habe alles kontrolliert“, Haushalte, Kacheln, Posteingang HV."""
from nicegui import app, ui
from nicegui.testing import User

from meldesystem import mailer, store
from meldesystem.ui import fall


def _p(pid: str) -> dict:
    return store.person(pid)


# ---------- Abgleich: derselbe Schaden schon gemeldet? ----------
def test_abgleich_findet_gleichen_schaden_auf_allgemeinflaeche(umgebung):
    alt = store.meldung_anlegen(_p('aylin'), 'Licht im Fahrradkeller flackert', 'Die Lampe neben der Tür flackert', 'Fahrradkeller', 2)
    treffer = store.aehnliche_meldungen('Flackerndes Licht im Fahrradkeller', '', 'Fahrradkeller', '', _p('mira'))
    assert [t['id'] for t in treffer] == [alt['id']] and treffer[0]['aehnlich'] >= store.AEHNLICH_GRENZE
    # anderer Ort, anderer Schaden, abgeschlossene Meldung: kein Treffer
    assert not store.aehnliche_meldungen('Licht flackert', '', 'Waschküche', '', _p('mira'))
    assert not store.aehnliche_meldungen('Tür im Fahrradkeller klemmt', '', 'Fahrradkeller', '', _p('mira'))
    store.stand_setzen(alt, 'erledigt', _p('jonas'))
    assert not store.aehnliche_meldungen('Flackerndes Licht im Fahrradkeller', '', 'Fahrradkeller', '', _p('mira'))


def test_abgleich_in_der_wohnung_nur_eigener_haushalt(umgebung):
    store.meldung_anlegen(_p('aylin'), 'Wasserhahn in der Küche tropft', ort='Wohnung')
    eigene = store.meldung_anlegen(_p('ben'), 'Wasserhahn in der Küche tropft', ort='Wohnung')
    # Mira wohnt mit Ben in Top 7: findet seine Meldung, nicht die aus Top 21
    treffer = store.aehnliche_meldungen('Küche: Wasserhahn tropft', '', 'Wohnung', '7', _p('mira'))
    assert [t['id'] for t in treffer] == [eigene['id']]
    assert not store.aehnliche_meldungen('Küche: Wasserhahn tropft', '', 'Wohnung', '', _p('mira'))


def test_abgleich_links_und_rechts_sind_verschieden(umgebung):
    store.meldung_anlegen(_p('mira'), 'Fenster im Kinderzimmer links undicht', ort='Wohnung')
    assert not store.aehnliche_meldungen('Fenster im Kinderzimmer rechts undicht', '', 'Wohnung', '7', _p('mira'))
    assert store.aehnliche_meldungen('Kinderzimmer: linkes Fenster undicht', '', 'Wohnung', '7', _p('mira'))


async def test_abgleich_fenster_ja_legt_nichts_an(user: User, umgebung) -> None:
    alt = store.meldung_anlegen(_p('aylin'), 'Licht im Fahrradkeller flackert', 'Die Lampe neben der Tür flackert', 'Fahrradkeller', 1)
    await user.open('/neu')
    ort = next(s for s in user.find(kind=ui.select).elements if s.value == 'Wohnung')
    ort.value = 'Fahrradkeller'
    user.find('Heizung im Schlafzimmer bleibt kalt').type('Flackerndes Licht im Fahrradkeller')
    user.find('Meldung absenden').click()
    await user.should_see('Handelt es sich hierbei um denselben Fall?')
    await user.should_see('Licht im Fahrradkeller flackert')
    # Klick zeigt den Fall mit Name und Beschreibung, „Zurück“ führt zur Liste
    user.find(marker=f'fall-{alt["id"]}').click()
    await user.should_see('gemeldet von Aylin Probe')
    await user.should_see('Die Lampe neben der Tür flackert')
    user.find(marker='pf-zurueck').click()
    await user.should_not_see('gemeldet von Aylin Probe')
    user.find('Ja, nicht nochmal melden.').click()
    await user.should_see('Herzlich Willkommen auf der Seite der Hausmeisterei')  # „Danke …“, dann zur Startseite
    assert [t['id'] for t in store.meldungen()] == [alt['id']]


async def test_abgleich_fenster_nein_legt_an(user: User, umgebung) -> None:
    store.meldung_anlegen(_p('aylin'), 'Licht im Fahrradkeller flackert', ort='Fahrradkeller')
    await user.open('/neu')
    ort = next(s for s in user.find(kind=ui.select).elements if s.value == 'Wohnung')
    ort.value = 'Fahrradkeller'
    user.find('Heizung im Schlafzimmer bleibt kalt').type('Licht flackert im Fahrradkeller')
    user.find('Meldung absenden').click()
    await user.should_see('Nein, Meldung abschicken')
    user.find('Nein, Meldung abschicken').click()
    await user.should_see('🖨 PDF / Drucken')  # Seite der neuen Meldung
    assert len(store.meldungen()) == 2


# ---------- Willkommensseite ----------
async def test_willkommensseite(user: User, umgebung) -> None:
    sauna = store.meldung_anlegen(_p('aylin'), 'Sauna heizt nicht', ort='Sauna', dringlichkeit=1)
    store.meldung_anlegen(_p('aylin'), 'Dachterrasse: Fliese locker', ort='Dachterrasse', dringlichkeit=3)
    store.meldung_anlegen(_p('aylin'), 'Fenster undicht', ort='Wohnung', dringlichkeit=1)
    await user.open('/')
    await user.should_see('Herzlich Willkommen auf der Seite der Hausmeisterei')
    await user.should_see('Neue Meldung erstellen')
    await user.should_see('Meine Meldungen ansehen')
    await user.should_see('Zur Hausmeisterei')  # Jonas ist in der Hausmeisterei: kein Chat-Link
    await user.should_not_see('Für Fragen & Anliegen')
    await user.should_see('Aktuelle Meldungen zu unseren Allgemeinflächen')
    await user.should_see('Sauna heizt nicht')
    await user.should_not_see('Fliese locker')  # hat Zeit
    await user.should_not_see('Fenster undicht')  # Wohnung, nicht Allgemeinfläche
    await user.should_not_see('Alle Meldungen')  # keine linke Spalte
    # Hausmeisterei (Jonas) öffnet die Meldung in ihrer Ansicht, auch wenn sie zuletzt „Meine Meldungen“ angesehen hat
    app.storage.user['modus'] = 'meine'
    user.find(marker=f'fall-{sauna["id"]}').click()
    await user.should_see('An die Hausverwaltung melden')
    app.storage.user['dev_uid'] = 'mira'
    await user.open('/')
    await user.should_see('Sauna heizt nicht')
    await user.should_see('Für Fragen & Anliegen klicke hier und schreibe uns im Chat')  # Mieterin: Chat statt Hausmeisterei
    await user.should_not_see('Zur Hausmeisterei')
    user.find(marker=f'fall-{sauna["id"]}').click()
    await user.should_see('gemeldet von Aylin Probe')
    await user.should_see('Weißt Du etwas dazu?')
    user.find(marker='info-feld').type('Jetzt ist auch das Licht aus')
    user.find(marker='info-senden').click()
    await user.should_see('Hausmeister sind informiert')
    eintraege = [e['text'] for e in store.verlauf(sauna['id'])]
    assert 'Info an die Hausmeisterei (Top 7):\nJetzt ist auch das Licht aus' in eintraege
    assert not store.meldung(sauna['id'])['seen_hm']


def test_info_an_hm_nur_allgemein(umgebung):
    w = store.meldung_anlegen(_p('aylin'), 'Fenster undicht', ort='Wohnung')
    assert not store.info_an_hm(w, _p('mira'), 'Hallo')  # fremde Wohnung: nein
    assert not store.info_an_hm(store.meldung_anlegen(_p('aylin'), 'Sauna kalt', ort='Sauna'), _p('mira'), '  ')  # leer: nein


async def test_ohne_chat_link_keine_pille(user: User, umgebung, monkeypatch) -> None:
    from meldesystem.config import settings
    monkeypatch.setattr(settings, 'hm_chat_url', '')
    await user.open('/')
    app.storage.user['dev_uid'] = 'mira'
    await user.open('/')
    await user.should_see('Neue Meldung erstellen')
    await user.should_not_see('Für Fragen & Anliegen')


def test_fotos_von_allgemeinflaechen_fuer_alle(umgebung):
    t = store.meldung_anlegen(_p('aylin'), 'Sauna heizt nicht', ort='Sauna')
    w = store.meldung_anlegen(_p('aylin'), 'Fenster undicht', ort='Wohnung')
    assert store.allgemein(t) and not store.allgemein(w)
    assert not store.sichtbar(t, _p('mira'))  # die Seite /meldung bleibt gesperrt, nur Lesen im Fenster
    assert fall.ort_text(w) == 'Wohnung Top 21'


# ---------- „Habe alles kontrolliert“ ----------
async def test_habe_alles_kontrolliert(user: User, umgebung) -> None:
    store.meldung_anlegen(_p('ben'), 'Rollo klemmt', ort='Wohnung')
    assert store.haushalte_stand() == (3, 3)  # Top 7, 14, 21
    await user.open('/')
    app.storage.user['dev_uid'] = 'mira'
    await user.open('/meine')
    await user.should_see('Rollo klemmt')
    user.find('✓ Habe alles kontrolliert').click()
    await user.should_see('Bist Du sicher?')
    user.find(kind=ui.button, content='Ja').click()
    await user.should_not_see('✓ Habe alles kontrolliert')
    k = store.haushalt_kontrolle('7')
    assert k['confirmed_by'] == 'mira' and k['confirmed_at']
    assert store.haushalte_stand() == (2, 3)
    # Ben wohnt im selben Top: für ihn ist es auch erledigt
    app.storage.user['dev_uid'] = 'ben'
    await user.open('/meine')
    await user.should_see('Rollo klemmt')
    await user.should_not_see('Habe alles kontrolliert')


async def test_haushalte_seite_und_erinnerung(user: User, umgebung) -> None:
    store.haushalt_bestaetigen(_p('aylin'))
    await user.open('/hm')
    await user.should_see('Haushalte haben noch nicht bestätigt')
    await user.open('/hm/haushalte')
    await user.should_see('1 von 3 Haushalten haben bestätigt')
    await user.should_see('Ben Beispiel, Mira Beispiel')
    user.find('Alle 2 erinnern').click()
    await user.should_see('Erinnerung senden')
    user.find('Erinnerung senden').click()
    await user.should_see('3 Erinnerungen in den Versand gelegt')
    doks = store.get_db().q("SELECT * FROM documents WHERE kind='nachricht' ORDER BY recipient")
    assert sorted(d['recipient_id'] for d in doks) == ['ben', 'jonas', 'mira']
    mira = next(d for d in doks if d['recipient_id'] == 'mira')
    assert mira['body'].startswith('Hallo Mira,') and 'Top 7' in mira['body'] and '/meine' in mira['body']
    assert store.haushalt_kontrolle('7')['reminded_at'] and not store.haushalt_kontrolle('7')['confirmed_at']
    assert store.get_db().wert("SELECT COUNT(*) FROM outbox WHERE status='offen'") == 3


# ---------- Hausmeisterei: Kacheln, Kopfleiste, Posteingang ----------
async def test_kacheln_und_abgeschlossen_von(user: User, umgebung) -> None:
    t = store.meldung_anlegen(_p('mira'), 'Klingel kaputt', ort='Wohnung')
    h = store.meldung_anlegen(_p('aylin'), 'Briefkasten klemmt', ort='Wohnung')
    await user.open('/hm')
    await user.should_see('Neu und noch nicht gemeldet')
    await user.should_see('Gemeldet und in Bearbeitung')
    # von der meldenden Person abgeschlossen: grünes Banner, ein Klick öffnet die Meldung
    store.abschliessen_durch_melder(store.meldung(t['id']), _p('mira'))
    await user.open('/hm')
    await user.should_see('Mira Beispiel hat abgeschlossen · Klingel kaputt')
    user.find(marker=f'erfolg-{t["id"]}').click()
    await user.should_see('Abgeschlossen von')
    await user.should_see('Mira Beispiel')
    # von der Hausmeisterei abgeschlossen: Name aus dem Verlauf
    store.stand_setzen(store.meldung(h['id']), 'erledigt', _p('jonas'))
    assert store.abschluss_info(store.meldung(h['id']))[0] == 'Jonas Muster (Hausmeisterei)'
    assert store.abschluss_info(store.meldung(t['id']))[0] == 'Mira Beispiel'


async def test_posteingang_schlaegt_fall_vor(user: User, umgebung) -> None:
    from email.message import EmailMessage

    t = store.meldung_anlegen(_p('mira'), 'Briefkastenschloss klemmt', ort='Wohnung')
    a = EmailMessage()
    a['From'] = 'Hausverwaltung <hv@verwaltung.example>'
    a['To'] = 'hausmeisterei@treibhaus.example'
    a['Subject'] = 'Briefkasten Top 7'
    a['Message-ID'] = '<vorschlag-1@verwaltung.example>'
    a.set_content('Sehr geehrte Damen und Herren, der Schlosser kommt am Montag wegen des Briefkastenschlosses, das klemmt.')
    assert mailer.verarbeite(a.as_bytes())['ergebnis'] == 'HV-Email im Posteingang'
    await user.open('/hm/posteingang')
    await user.should_see('Bitte ordne jede Email dem passenden Fall zu.')
    await user.should_see('Zu welchem Fall gehört sie?')
    await user.should_see('Passt vielleicht:')
    user.find(marker=f'vorschlag-{t["id"]}').click()
    user.find('In Meldung übernehmen').click()
    await user.should_see('Alles zugeordnet')
    assert store.posteingang()[0]['tickets'] == [t['id']]
