"""Beschlüsse des Hausmeistereitreffens (10.12.2026): Nummern, SAG beim Abschluss, Push bei „dringend“ mit Nachtruhe,
Betroffene informieren, alternative und zusätzliche Kontaktpersonen, Gewährleistung GU."""
import sqlite3
from datetime import datetime

from meldesystem import migrations, store, worker
from meldesystem.domain import TICKET_RE


def _p(pid):
    return store.person(pid)


def _dokumente(betreff_anfang: str) -> list[dict]:
    return store.get_db().q('SELECT * FROM documents WHERE subject LIKE ? ORDER BY at', (betreff_anfang + '%',))


def test_migration_nummeriert_um(tmp_path):
    """Ältere Nummern (Top-Jahr-Nummer) werden nach Datum neu vergeben, auch in Texten; alte bleiben als Verweis."""
    pfad = tmp_path / 'alt.sqlite3'
    alle = migrations.verfuegbar()
    from meldesystem.migrations import m0003_hausmeistereitreffen as m3
    con = sqlite3.connect(pfad, isolation_level=None)
    migrations.angewendet(con)
    import importlib
    for n, name in alle:
        if n < 3:
            importlib.import_module(f'meldesystem.migrations.{name}').up(con)
            con.execute('INSERT INTO schema_migrations VALUES(?,?,0)', (n, name))
    con.execute("INSERT INTO persons(id,name,created) VALUES('mira','Mira',0)")
    for tid, seq, at in [('07-2026-002', 2, datetime(2026, 11, 3).timestamp()), ('14-2026-001', 1, datetime(2026, 12, 1).timestamp()),
                         ('07-2025-001', 1, datetime(2025, 5, 5).timestamp())]:
        con.execute('INSERT INTO tickets(id,year,seq,reporter_id,title,room,created,updated) VALUES(?,?,?,?,?,?,?,?)',
                    (tid, int(tid[3:7]), seq, 'mira', f'Titel {tid}', 'Wohnung', at, at))
        con.execute("INSERT INTO events(ticket_id,at,who,kind,text) VALUES(?,?,'x','hm',?)", (tid, at, f'Meldung {tid} an die HV'))
    con.execute("INSERT INTO documents(id,kind,at,sender,recipient,subject,body) VALUES('d1','email',0,'a','b','Zu 07-2026-002 und 14-2026-001','Text 07-2026-002')")
    con.close()
    assert migrations.migrieren(pfad, sichern=False) == [n for n, _ in alle if n >= 3]
    con = sqlite3.connect(pfad)
    ids = [r[0] for r in con.execute('SELECT id FROM tickets ORDER BY created')]
    assert ids == ['2025-05-001', '2026-11-001', '2026-12-002']
    assert con.execute("SELECT subject, body FROM documents WHERE id='d1'").fetchone() == ('Zu 2026-11-001 und 2026-12-002', 'Text 2026-11-001')
    assert con.execute("SELECT text FROM events WHERE ticket_id='2026-11-001'").fetchone()[0] == 'Meldung 2026-11-001 an die HV'
    assert dict(con.execute('SELECT old_id, ticket_id FROM ticket_aliases').fetchall())['14-2026-001'] == '2026-12-002'
    assert m3.neue_nummer(datetime(2026, 12, 10).timestamp(), 52) == '2026-12-052'


def test_alte_nummer_in_antwort(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Tür', ort='Wohnung')
    umgebung.x('INSERT INTO ticket_aliases VALUES(?,?)', ('07-2026-009', t['id']))
    assert TICKET_RE.findall('Zu 07-2026-009 und 2026-12-001') == ['07-2026-009', '2026-12-001']
    assert store.ids_im_text('Bezug: 07-2026-009') == [t['id']]


def test_sag_beim_abschluss(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Licht kaputt', ort='Wohnung')
    store.abschliessen_durch_melder(t, _p('mira'))
    assert not _dokumente('Erledigt:')  # HV kannte die Meldung nicht
    t = store.meldung_anlegen(_p('mira'), 'Fenster klemmt', ort='Wohnung')
    store.an_hv_senden([t['id']], 'hv@verwaltung.example', 'Meldung', 'Text', [], _p('jonas'))
    store.feld_setzen(store.meldung(t['id']), 'hv_nr', 'HV-1', _p('jonas'))
    store.stand_setzen(store.meldung(t['id']), 'erledigt', _p('jonas'))
    d = _dokumente('Erledigt:')[-1]
    assert d['subject'] == f'Erledigt: {t["id"]} (Ihre Nummer: HV-1): Fenster klemmt' and d['recipient'] == 'hv@verwaltung.example'
    assert 'ist erledigt und wurde bei uns abgeschlossen' in d['body']
    assert any(e['text'] == 'Abschluss automatisch an die Hausverwaltung gemeldet.' for e in store.verlauf(t['id']))


def test_push_bei_dringend_mit_nachtruhe(umgebung, monkeypatch):
    store.person_anlegen({'id': 'lea', 'name': 'Lea Test', 'matrix': '@lea:x'})
    umgebung.x("INSERT INTO memberships(person_id, group_name, role) VALUES('lea','Hausmeisterei','member')")
    store.nachtruhe_setzen('lea', True, 22, 7)
    nacht = datetime(2026, 12, 10, 23, 30).timestamp()
    monkeypatch.setattr(store, 'jetzt', lambda: nacht)
    t = store.meldung_anlegen(_p('mira'), 'Wasserrohrbruch', 'Es spritzt', 'Wohnung', 1)
    pushes = store.get_db().q("SELECT d.recipient_id, o.not_before FROM documents d JOIN outbox o ON o.document_id=d.id WHERE d.kind='push'")
    assert {r['recipient_id']: r['not_before'] for r in pushes} == {'jonas': None, 'lea': datetime(2026, 12, 11, 7).timestamp()}
    log = [e['text'] for e in store.verlauf(t['id']) if e['text'].startswith('Dringend')][0]
    assert log == 'Dringend: Push über Matrix an die Hausmeisterei, Jonas sofort, Lea um 07:00 Uhr (Nachtruhe).'
    assert '🚨 Dringende Meldung' in store.dokument(store.get_db().wert("SELECT id FROM documents WHERE kind='push'"))['body']
    # später hochgestuft durch die meldende Person: wieder ein Push
    w = store.meldung_anlegen(_p('mira'), 'Tropft', ort='Wohnung', dringlichkeit=3)
    store.mieter_bearbeiten(w, _p('mira'), 'Tropft', '', 'Wohnung', 1, ['email'])
    assert any(e['text'].startswith('Dringend: Push') for e in store.verlauf(w['id']))
    # in der Nachtruhe noch nicht versendet
    monkeypatch.setattr(worker, 'jetzt', lambda: nacht)
    worker.warteschlange_abarbeiten()
    assert store.get_db().wert("SELECT status FROM outbox o JOIN documents d ON d.id=o.document_id WHERE d.kind='push' AND d.recipient_id='lea'") == 'offen'



def test_push_nur_fuer_wer_ihn_eingeschaltet_hat(umgebung):
    store.person_anlegen({'id': 'lea', 'name': 'Lea Test', 'matrix': '@lea:x'})
    umgebung.x("INSERT INTO memberships(person_id, group_name, role) VALUES('lea','Hausmeisterei','member')")
    assert store.person('lea')['push_on'] == 1  # Voreinstellung: an
    store.push_setzen('lea', False)
    store.meldung_anlegen(_p('mira'), 'Wasserrohrbruch', 'Es spritzt', 'Wohnung', 1)
    assert [r['recipient_id'] for r in store.get_db().q("SELECT recipient_id FROM documents WHERE kind='push'")] == ['jonas']
    store.push_setzen('jonas', False)
    t = store.meldung_anlegen(_p('mira'), 'Noch ein Rohr', 'Es spritzt wieder', 'Wohnung', 1)
    assert store.get_db().wert("SELECT COUNT(*) FROM documents WHERE kind='push'") == 1
    assert any(e['text'].startswith('Dringend: kein Push') for e in store.verlauf(t['id']))


def test_zusaetzliche_kontaktperson(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Klingel', ort='Wohnung', zusatz=['aylin'])
    assert t['zusatz'] == ['aylin']
    assert store.sichtbar(t, _p('aylin')) and [x['id'] for x in store.meldungen_von(_p('aylin'))] == [t['id']]
    assert _dokumente(f'Neue Meldung {t["id"]}')[0]['recipient_id'] == 'aylin'
    n = store.an_melder_senden(t, 'Hallo', 'Hallo Mira,\n\nTechniker kommt.', _p('jonas'))
    assert n == 2
    an_aylin = store.get_db().one("SELECT * FROM documents WHERE recipient_id='aylin' AND subject='Hallo'")
    assert an_aylin['body'].startswith('Hallo Aylin,')


def test_alternative_kontaktperson(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Heizung', ort='Wohnung')
    store.alt_kontakt_setzen(t, 'Aylin Probe', '', _p('jonas'))
    t = store.meldung(t['id'])
    assert store.ansprech(t)['rolle'] == 'alternative Kontaktperson' and store.ansprech(t)['id'] == 'aylin'
    store.alt_kontakt_setzen(t, 'Hr. Extern', '0664 1', _p('jonas'))
    assert store.ansprech_text(store.meldung(t['id'])) == 'Hr. Extern (alternative Kontaktperson), Tel. 0664 1'
    store.alt_kontakt_aktiv(store.meldung(t['id']), False, _p('jonas'))
    assert store.ansprech(store.meldung(t['id']))['id'] == 'mira'
    store.alt_kontakt_entfernen(store.meldung(t['id']), _p('jonas'))
    assert not store.meldung(t['id'])['alt_name']


def test_betroffene_informieren(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Rollo', ort='Wohnung', zusatz=['aylin'])
    liste = store.info_empfaenger([t['id']])
    assert [(x['person']['id'], x['rolle'], x['tel']) for x in liste] == [('mira', 'hat gemeldet', True), ('aylin', 'zusätzliche Kontaktperson', False)]
    n = store.betroffene_informieren(liste, 'Hallo {Vorname}, {Ticket} ({Titel}) ist weitergegeben.{Telefonsatz}', _p('jonas'))
    assert n == 2
    mira = store.get_db().one("SELECT body FROM documents WHERE recipient_id='mira' AND subject LIKE '%weitergegeben'")['body']
    assert mira.endswith(store.TELEFONSATZ) and t['id'] in mira
    aylin = store.get_db().one("SELECT body FROM documents WHERE recipient_id='aylin' AND subject LIKE '%weitergegeben'")['body']
    assert store.TELEFONSATZ not in aylin


def test_gewaehrleistung(umgebung, monkeypatch):
    t = store.meldung_anlegen(_p('mira'), 'Riss in der Wand', ort='Wohnung')
    store.an_hv_senden([t['id']], 'hv@verwaltung.example', 'Meldung', 'Text', [], _p('jonas'), erinnerung_tage=1)
    umgebung.x('UPDATE tickets SET last_hv_action=0 WHERE id=?', (t['id'],))
    assert [x['id'] for x in store.faellige_hv_erinnerungen()] == [t['id']]
    assert store.sammel_gewaehrleistung([t['id']], True, _p('jonas')) == 1
    assert not store.faellige_hv_erinnerungen()  # keine Erinnerungen an die SAG
    assert [x['id'] for x in store.gw_offen()] == [t['id']]
    assert ';Gewährleistung GU;' in store.csv_export(store.gw_offen()).splitlines()[0] and ';ja;' in store.csv_export(store.gw_offen())
    assert not store.gw_erinnerung_faellig()
    monkeypatch.setattr(store, 'jetzt', lambda: datetime(2029, 4, 1).timestamp())
    assert store.gw_erinnerung_faellig()
