"""Wünsche Christian (13.12.2026): NEU-Regel, Marke „Wieder geöffnet“, Ansprechpersonen auf dem Laufenden, Verlauf gebündelt,
Bestätigung beim Abschließen, HV nur bei vorheriger Email, „Freundliche Grüße“, Notiz-Pille."""
import sqlite3

from nicegui import app, ui
from nicegui.testing import User

from meldesystem import migrations, store, texts, worker
from meldesystem.domain import jetzt


def _p(pid):
    return store.person(pid)


def _kinder(tid: str, text_anfang: str) -> list[dict]:
    """Unterpunkte (wer dazu informiert wurde) des letzten Haupteintrags, der so beginnt."""
    haupt = store.get_db().wert('SELECT id FROM events WHERE ticket_id=? AND parent_id IS NULL AND text LIKE ? ORDER BY id DESC LIMIT 1',
                                (tid, text_anfang + '%'))
    return store.get_db().q('SELECT * FROM events WHERE parent_id=? ORDER BY id', (haupt,))


def _hv_mails(tid: str) -> list[dict]:
    return store.get_db().q("SELECT d.* FROM documents d JOIN document_tickets x ON x.document_id=d.id WHERE x.ticket_id=? AND d.kind='email' "
                            "AND d.recipient=?", (tid, store.einstellungen()['hvEmail']))


def _waschkueche_mit_raumteam(umgebung) -> None:
    umgebung.x("INSERT INTO groups(name) VALUES('Raumteam Wäsche')")
    umgebung.x("INSERT INTO room_groups(room, group_name, source) VALUES('Waschküche','Raumteam Wäsche','org')")
    umgebung.x("UPDATE rooms SET group_name='Raumteam Wäsche' WHERE name='Waschküche'")
    umgebung.x("INSERT INTO memberships(person_id, group_name, role) VALUES('aylin','Raumteam Wäsche','coordination')")


# ---------- NEU ----------
def test_neu_bis_jemand_uebernimmt(umgebung):
    """NEU bleibt beim Öffnen; es endet mit Melden an die HV, einer Ansprechperson oder „Hausmeister machen das“."""
    jonas = _p('jonas')
    a = store.meldung_anlegen(_p('mira'), 'Tür klemmt', ort='Wohnung')
    b = store.meldung_anlegen(_p('mira'), 'Licht flackert', ort='Wohnung')
    c = store.meldung_anlegen(_p('mira'), 'Rollo hängt', ort='Wohnung')
    d = store.meldung_anlegen(_p('mira'), 'Abfluss langsam', ort='Wohnung')
    assert store.zahl_neu() == 4 and all(store.ist_neu(store.meldung(t['id'])) for t in (a, b, c, d))
    store.als_gesehen(store.meldung(a['id']))  # Öffnen allein nimmt die Marke nicht weg
    assert store.ist_neu(store.meldung(a['id']))
    store.an_hv_senden([a['id']], 'hv@verwaltung.example', 'Meldung', 'Text', [], jonas)
    store.alt_kontakt_setzen(store.meldung(b['id']), 'Hr. Extern', '0664 1', jonas)
    store.massnahme_eintragen(store.meldung(c['id']), jonas, ['jonas'], 'Schiene ölen', None, [], '')
    assert [store.ist_neu(store.meldung(t['id'])) for t in (a, b, c, d)] == [False, False, False, True]
    assert store.zahl_neu() == 1
    # auch „Gemeldet“ von Hand (z. B. nach einem Telefonat) beendet NEU; Abgeschlossenes ist nie NEU
    store.gespraech_eintragen(store.meldung(d['id']), jonas, 'hv', 'Frau Hv', '', 'Telefonisch gemeldet')
    assert not store.ist_neu(store.meldung(d['id'])) and store.zahl_neu() == 0


def test_wieder_geoeffnet_bis_zur_naechsten_aktion(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Heizung kalt', ort='Wohnung')
    store.abschliessen_durch_melder(store.meldung(t['id']), _p('mira'))
    store.wieder_oeffnen(store.meldung(t['id']), _p('mira'), 'Wieder kalt')
    x = store.meldung(t['id'])
    assert store.wieder_geoeffnet(x) and not store.ist_neu(x) and store.zahl_wieder_geoeffnet() == 1
    store.als_gesehen(x)  # Öffnen reicht nicht
    store.notiz_an_hm(store.meldung(t['id']), _p('mira'), 'Noch immer kalt')  # Nachrichten der MelderIn auch nicht
    assert store.wieder_geoeffnet(store.meldung(t['id']))
    store.an_melder_senden(store.meldung(t['id']), 'Heizung', 'Hallo Mira,\n\nwir schauen morgen.', _p('jonas'))
    assert not store.wieder_geoeffnet(store.meldung(t['id'])) and store.zahl_wieder_geoeffnet() == 0


# ---------- Ansprechpersonen ----------
def test_ansprechperson_wird_informiert_und_sieht_die_meldung(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Wasserhahn tropft', ort='Wohnung')
    assert not store.sichtbar(t, _p('aylin'))
    store.alt_kontakt_setzen(t, 'Aylin Probe', '', _p('jonas'))
    t = store.meldung(t['id'])
    info = store.get_db().one("SELECT * FROM documents WHERE recipient_id='aylin' AND subject LIKE 'Du bist Ansprechperson%'")
    assert info and t['id'] in info['body'] and 'Meine Meldungen' in info['body']
    assert [k['document_id'] for k in _kinder(t['id'], 'Alternative Kontaktperson')] == [info['id']]
    assert store.sichtbar(t, _p('aylin')) and [x['id'] for x in store.meldungen_von(_p('aylin'))] == [t['id']]
    # Nachrichten der Hausmeisterei an die meldende Person bekommt sie als Kopie, mit eigener Anrede
    assert store.an_melder_senden(t, 'Techniker', 'Hallo Mira,\n\nder Techniker kommt Montag.', _p('jonas')) == 2
    kopie = store.get_db().one("SELECT * FROM documents WHERE recipient_id='aylin' AND subject='Techniker'")
    assert kopie['body'].startswith('Hallo Aylin,')
    assert [k['text'] for k in _kinder(t['id'], 'Nachricht an Mira')] == ['Kopie an Aylin Probe (Ansprechperson).']
    # nochmal speichern (z. B. andere Telefonnummer) schickt keine zweite Info; Personen von außerhalb bekommen keine Nachricht
    store.alt_kontakt_setzen(t, 'Aylin Probe', '0660 2', _p('jonas'))
    store.alt_kontakt_setzen(store.meldung(t['id']), 'Hr. Extern', '0664 1', _p('jonas'))
    assert store.get_db().wert("SELECT COUNT(*) FROM documents WHERE subject LIKE 'Du bist Ansprechperson%'") == 1
    assert not store.sichtbar(store.meldung(t['id']), _p('aylin'))


def test_ansprechperson_der_gruppe_bekommt_kopie(umgebung):
    _waschkueche_mit_raumteam(umgebung)
    t = store.meldung_anlegen(_p('mira'), 'Trockner piept', ort='Waschküche')
    assert [k['text'] for k in _kinder(t['id'], 'Meldung erstellt')] == ['Aylin Probe als Ansprechperson (Raumteam Wäsche) informiert.']
    store.an_melder_senden(t, 'Trockner', 'Hallo Mira,\n\nwir sehen ihn uns an.', _p('jonas'))
    assert store.get_db().one("SELECT * FROM documents WHERE recipient_id='aylin' AND subject='Trockner'")['body'].startswith('Hallo Aylin,')
    assert [k['text'] for k in _kinder(t['id'], 'Nachricht an Mira')] == ['Kopie an Aylin Probe (Ansprechperson Raumteam Wäsche).']


# ---------- Verlauf ----------
def test_automatische_benachrichtigungen_stehen_unter_der_aktion(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Klingel', ort='Wohnung', zusatz=['aylin'])
    kinder = _kinder(t['id'], 'Meldung erstellt')
    assert [k['text'] for k in kinder] == ['Aylin Probe als zusätzliche Kontaktperson informiert.'] and kinder[0]['document_id']
    store.massnahme_eintragen(store.meldung(t['id']), _p('jonas'), ['jonas', 'ben'], 'Klingel tauschen', None, ['mira'], 'Hallo {Vorname}, wir tauschen sie.')
    assert [k['text'] for k in _kinder(t['id'], '🧰')] == ['Mira Beispiel benachrichtigt.', 'Ben Beispiel über die übertragene Aufgabe informiert.']
    # die Info an die meldende Person 2 Minuten nach geänderter Dringlichkeit hängt an der Änderung
    store.dringlichkeit_setzen(store.meldung(t['id']), 1, _p('jonas'))
    store.get_db().x('UPDATE tickets SET prio_change_at=? WHERE id=?', (jetzt() - 600, t['id']))
    assert worker.prio_nachrichten_senden() == 1
    assert [k['text'] for k in _kinder(t['id'], 'Dringlichkeit geändert')] == ['Mira über die geänderte Dringlichkeit informiert.']


def test_migration_ordnet_bestehende_benachrichtigungen_zu(tmp_path, monkeypatch):
    pfad = tmp_path / 'alt.sqlite3'
    bis_acht = [(n, name) for n, name in migrations.verfuegbar() if n <= 8]
    monkeypatch.setattr(migrations, 'verfuegbar', lambda: bis_acht)
    migrations.migrieren(pfad, sichern=False)
    con = sqlite3.connect(pfad)
    jetzt_ = 1_800_000_000.0
    con.execute("INSERT INTO persons(id,name,created) VALUES('mira','Mira Beispiel',?)", (jetzt_,))
    for seq, tid in enumerate(('2026-12-001', '2026-12-002'), 1):
        con.execute("INSERT INTO tickets(id,year,seq,reporter_id,title,status,created,updated) VALUES(?,2026,?,'mira','x','neu',?,?)",
                    (tid, seq, jetzt_, jetzt_))
    ereignisse = [
        ('2026-12-001', 0, 'mieter', 'Meldung erstellt.'),
        ('2026-12-001', 0.01, 'system', 'Aylin Probe als Ansprechperson (Raumteam) informiert.'),
        ('2026-12-001', 50, 'hm', 'Dringlichkeit geändert: normal → dringend.'),
        ('2026-12-001', 170, 'system', 'Mira über die geänderte Dringlichkeit informiert.'),
        ('2026-12-001', 400, 'system', 'Nachfrage an Mira gesendet: Ist das Problem gelöst?'),
        ('2026-12-002', 0, 'mieter', 'Meldung erstellt.'),
        ('2026-12-002', 100, 'mieter', 'Als abgeschlossen markiert.'),
        ('2026-12-002', 100.01, 'system', 'Abschluss automatisch an die Hausverwaltung gemeldet.'),
        ('2026-12-002', 200, 'mieter', 'Meldung wieder geöffnet.\nTropft wieder'),
    ]
    for tid, dt, art, text in ereignisse:
        con.execute('INSERT INTO events(ticket_id,at,who,kind,text) VALUES(?,?,?,?,?)', (tid, jetzt_ + dt, 'x', art, text))
    con.commit()
    con.close()
    monkeypatch.undo()
    assert migrations.migrieren(pfad, sichern=False) == [n for n, _ in migrations.verfuegbar() if n > 8]
    con = sqlite3.connect(pfad)
    paare = {text: eltern for text, eltern in con.execute('SELECT e.text, p.text FROM events e LEFT JOIN events p ON p.id=e.parent_id')}
    assert paare['Aylin Probe als Ansprechperson (Raumteam) informiert.'] == 'Meldung erstellt.'
    assert paare['Mira über die geänderte Dringlichkeit informiert.'] == 'Dringlichkeit geändert: normal → dringend.'
    assert paare['Abschluss automatisch an die Hausverwaltung gemeldet.'] == 'Als abgeschlossen markiert.'
    assert paare['Nachfrage an Mira gesendet: Ist das Problem gelöst?'] is None  # keine Folge einer Aktion
    assert con.execute("SELECT id FROM tickets WHERE reopened_at IS NOT NULL").fetchall() == [('2026-12-002',)]


# ---------- Abschluss und HV ----------
def test_abschluss_ohne_email_an_die_hv_schreibt_der_hv_nicht(umgebung):
    jonas = _p('jonas')
    telefon = store.meldung_anlegen(_p('mira'), 'Fenster undicht', ort='Wohnung')
    store.gespraech_eintragen(telefon, jonas, 'hv', 'Frau Hv', '', 'Telefonisch gemeldet')  # „Gemeldet“, aber keine Email
    assert not store.abschluss_informiert_hv(store.meldung(telefon['id']))
    store.stand_setzen(store.meldung(telefon['id']), 'erledigt', jonas)
    selbst = store.meldung_anlegen(_p('mira'), 'Steckdose locker', ort='Wohnung')
    store.abschliessen_durch_melder(selbst, _p('mira'))
    assert _hv_mails(telefon['id']) == [] and _hv_mails(selbst['id']) == []


def test_abschluss_nach_email_an_die_hv(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Lift steht', ort='Wohnung')
    store.an_hv_senden([t['id']], 'hv@verwaltung.example', 'Meldung', 'Text', [], _p('jonas'))
    assert store.abschluss_informiert_hv(store.meldung(t['id']))
    store.abschliessen_durch_melder(store.meldung(t['id']), _p('mira'))
    mails = [m for m in _hv_mails(t['id']) if m['subject'].startswith('Erledigt')]
    assert len(mails) == 1 and mails[0]['body'].endswith('Freundliche Grüße\nHausmeisterei Treibhaus Donaufeld')
    assert [k['text'] for k in _kinder(t['id'], 'Als abgeschlossen markiert')] == ['Abschluss automatisch an die Hausverwaltung gemeldet.']


def test_freundliche_gruesse(umgebung):
    assert texts.gruss_hv('Jonas Muster', 0).startswith('Freundliche Grüße\n')
    assert texts.gruss_hv('Jonas Muster', 2).startswith('Freundliche Grüße\n')


# ---------- Oberfläche ----------
async def test_marken_in_der_liste(user: User, umgebung) -> None:
    neu = store.meldung_anlegen(_p('mira'), 'Neue Sache', ort='Wohnung')
    alt = store.meldung_anlegen(_p('mira'), 'Alte Sache', ort='Wohnung')
    store.abschliessen_durch_melder(alt, _p('mira'))
    store.wieder_oeffnen(store.meldung(alt['id']), _p('mira'), 'Doch nicht')
    await user.open('/hm')
    await user.should_see('1 neu')
    await user.should_see('↺ Wieder geöffnet')
    await user.should_see('NEU')
    store.massnahme_eintragen(store.meldung(neu['id']), _p('jonas'), ['jonas'], 'Ansehen', None, [], '')
    await user.open('/hm')
    await user.should_not_see('NEU')


async def test_notiz_pille(user: User, umgebung) -> None:
    t = store.meldung_anlegen(_p('aylin'), 'Briefkasten klemmt', ort='Wohnung')
    await user.open('/')
    app.storage.user['dev_uid'] = 'aylin'
    await user.open(f'/meldung/{t["id"]}')
    await user.should_see('📝 Notiz senden')
    user.find('📝 Notiz senden').click()
    await user.should_see('📨 Absenden')
    user.find(kind=ui.textarea).type('Schlüssel liegt beim Nachbarn')
    user.find('📨 Absenden').click()
    await user.should_see('✓ Hausmeister sind informiert')
    assert any(e['text'] == 'Notiz an die Hausmeisterei:\nSchlüssel liegt beim Nachbarn' for e in store.verlauf(t['id']))


async def test_bestaetigung_beim_abschliessen(user: User, umgebung) -> None:
    t = store.meldung_anlegen(_p('aylin'), 'Licht im Bad', ort='Wohnung')
    store.an_hv_senden([t['id']], 'hv@verwaltung.example', 'Meldung', 'Text', [], _p('jonas'))
    await user.open('/')
    app.storage.user['dev_uid'] = 'aylin'
    await user.open(f'/meldung/{t["id"]}')
    user.find('✅ Ja, ist erledigt').click()
    await user.should_see('Das Problem ist erledigt? Wunderbar!')
    await user.should_see('Mit Klick auf Bestätigen wird auch die Hausverwaltung informiert.')
    user.find(kind=ui.button, content='Später').click()
    assert store.meldung(t['id'])['status'] != 'erledigt'
    user.find('✅ Ja, ist erledigt').click()
    user.find(kind=ui.button, content='Bestätigen').click()
    assert store.meldung(t['id'])['status'] == 'erledigt'
