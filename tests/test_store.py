"""Fachlogik: Ticketnummern, Dateien, Sichtbarkeit, Räume und Zuständigkeit, Nachfragen."""
import re

from meldesystem import store, worker


def _p(pid):
    return store.person(pid)


def test_ticketnummer_und_dateien(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Heizung kalt', 'Heizkörper kalt', 'Wohnung', 1, ['email'], [(b'hallo', 'x.png', 'image/png'), (b'<svg/>', 'y.svg', 'image/svg+xml')])
    from datetime import datetime, timezone
    assert re.fullmatch(r'\d{4}-\d{2}-001', t['id']) and t['id'].startswith(datetime.now().strftime('%Y-%m-'))
    assert t['trade'] == 'Heizung & Lüftung' and t['contact'] == 'email'
    assert sorted(a['size'] for a in store.anhaenge(t['id'])) == [5, 6]
    # Dateien liegen in Unterordnern nach Anlagedatum: files/JJJJ/MM/TT/<id>
    heute = datetime.now(timezone.utc).strftime('%Y/%m/%d')
    for a in store.anhaenge(t['id']):
        pfad = store.datei_pfad(a['file_id'])
        assert pfad == store.dateien_ordner() / heute / a['file_id'] and pfad.is_file()
    assert not [x for x in store.dateien_ordner().iterdir() if x.is_file()]
    t2 = store.meldung_anlegen(_p('mira'), 'Noch was', ort='Balkon')
    assert t2['id'].endswith('-002')
    # Jahr-Monat-Nummer: Monat der Meldung, die Nummer zählt das ganze Jahr durch
    alt = datetime(2025, 1, 15).timestamp()
    assert store.meldung_anlegen(_p('mira'), 'Allgemein', ort='Werkstatt', at=alt)['id'] == '2025-01-001'
    assert store.meldung_anlegen(_p('mira'), 'Später', ort='Werkstatt', at=datetime(2025, 3, 2).timestamp())['id'] == '2025-03-002'


def test_sichtbarkeit(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Tropft', 'Hahn', 'Wohnung')
    assert store.sichtbar(t, _p('mira')) and store.sichtbar(t, _p('jonas'))
    assert store.sichtbar(t, _p('ben'))  # wohnt im selben Top
    assert not store.sichtbar(t, _p('aylin'))
    assert [x['id'] for x in store.meldungen_von(_p('ben'))] == [t['id']]
    # Allgemeinfläche: Mitwohnende sehen sie nicht automatisch
    w = store.meldung_anlegen(_p('mira'), 'Licht', ort='Waschküche')
    assert not store.sichtbar(w, _p('ben'))
    assert store.ist_hm(_p('jonas')) and not store.ist_hm(_p('mira'))
    # Bearbeiten nur, solange nicht an die HV gemeldet
    assert store.mieter_bearbeiten(t, _p('ben'), 'Tropft stark', 'Hahn', 'Wohnung', 2, ['email'])
    assert store.meldung(t['id'])['title'] == 'Tropft stark'
    assert not store.mieter_bearbeiten(store.meldung(t['id']), _p('aylin'), 'x', '', 'Wohnung', 2, [])


def test_raum_zustaendigkeit_und_ansprechperson(umgebung):
    from meldesystem import org

    org.uebernehmen(
        [{'username': 'mira', 'displayname': 'Mira Beispiel', 'top': '7', 'groups': [{'name': 'Raumteam Waschküche', 'role': 'coordination'}]},
         {'username': 'aylin', 'displayname': 'Aylin Probe', 'top': '21', 'groups': [{'name': 'Raumteam Waschküche', 'role': 'delegate'}]},
         {'username': 'jonas', 'displayname': 'Jonas Muster', 'top': '14', 'groups': [{'name': 'Hausmeisterei', 'role': 'member'}]}],
        [{'name': 'Raumteam Waschküche', 'parent_group': None, 'members': []}, {'name': 'Hausmeisterei', 'parent_group': None, 'members': []}])
    r = store.raum('Waschküche')
    assert r['group_name'] == 'Raumteam Waschküche' and r['group_source'] == 'auto'
    t = store.meldung_anlegen(_p('ben'), 'Trockner heizt nicht', ort='Waschküche')
    assert store.ansprech(t)['id'] == 'mira'
    assert store.sichtbar(t, _p('mira')) and store.meldungen_im_bereich(_p('mira'))[0]['id'] == t['id']
    # Die Ansprechperson wird über die neue Meldung informiert
    assert umgebung.one("SELECT 1 FROM documents WHERE recipient_id='mira' AND subject LIKE 'Neue Meldung in Deinem Bereich%'")
    # Vertretung aktiv
    store.kontakt_setzen('Raumteam Waschküche', 'mira', 'aylin', True)
    assert store.ansprech(t)['id'] == 'aylin'
    # Von Hand gesetzte Zuständigkeit bleibt beim nächsten Abgleich
    umgebung.x("INSERT INTO groups(name) VALUES('AG Keller')")
    store.raum_gruppe_setzen('Waschküche', 'AG Keller')
    org.raeume_zuordnen()
    assert store.raum('Waschküche')['group_source'] == 'manual'


def test_nachfrage_und_prio(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Riss', ort='Wohnung')
    umgebung.x('UPDATE tickets SET next_check=1 WHERE id=?', (t['id'],))
    store.dringlichkeit_setzen(store.meldung(t['id']), 1, _p('jonas'))
    umgebung.x('UPDATE tickets SET prio_change_at=1 WHERE id=?', (t['id'],))
    assert worker.nachfragen_senden() == 1 and worker.nachfragen_senden() == 0
    assert worker.prio_nachrichten_senden() == 1
    texte = [r['body'] for r in umgebung.q('SELECT body FROM documents')]
    assert any('Ist das Problem inzwischen gelöst' in x for x in texte) and any('Dringlichkeit Deiner Meldung' in x for x in texte)
    # Antwort „gelöst“ schließt ab und zeigt der Hausmeisterei ein Erfolgsbanner
    store.nachfrage_beantworten(store.meldung(t['id']), _p('mira'), True, 'passt')
    assert store.meldung(t['id'])['status'] == 'erledigt'
    assert [x['id'] for x in store.erfolge('jonas')] == [t['id']]
    store.erfolg_wegklicken(t['id'], 'jonas')
    assert store.erfolge('jonas') == []


def test_massnahme_gespraech_und_csv(umgebung):
    t = store.meldung_anlegen(_p('mira'), 'Lampe', ort='Wohnung')
    store.massnahme_eintragen(t, _p('jonas'), ['jonas'], 'Tausche Leuchtmittel', None, ['mira'], 'Hallo {Vorname}, ich mach das.')
    assert store.massnahmen(t['id'])[0]['what'] == 'Tausche Leuchtmittel'
    assert umgebung.one("SELECT body FROM documents WHERE recipient_id='mira'")['body'] == 'Hallo Mira, ich mach das.'
    store.gespraech_eintragen(store.meldung(t['id']), _p('jonas'), 'hv', 'Fr. Huber', '01 234', 'Techniker kommt Montag', 'HV-77')
    x = store.meldung(t['id'])
    assert x['status'] == 'gemeldet' and x['hv_nr'] == 'HV-77'
    assert 'Lampe' in store.csv_export([x])


def test_alte_dateien_ohne_unterordner(umgebung):
    """Dateien aus der Zeit vor den Datumsordnern werden weiter gefunden; die Migration verschiebt sie."""
    from meldesystem.migrations import m0007_dateien_nach_datum

    umgebung.x("INSERT INTO files(id,name,mime,size,created) VALUES('abc123','alt.jpg','image/jpeg',3,?)", (1735732800.0,))  # 2025-01-01 12:00 UTC
    alt = store.dateien_ordner() / 'abc123'
    alt.write_bytes(b'alt')
    assert store.datei_pfad('abc123') == alt
    assert store.datei_pfad('../t') is None and store.datei_pfad('gibtsnicht') is None
    m0007_dateien_nach_datum.up(umgebung.conn)
    assert not alt.exists()
    assert store.datei_pfad('abc123') == store.dateien_ordner() / '2025/01/01/abc123'
    m0007_dateien_nach_datum.up(umgebung.conn)  # nochmal: nichts zu tun
    assert store.datei_pfad('abc123').read_bytes() == b'alt'


def test_absender_arten_im_verlauf(umgebung, monkeypatch):
    """Farbe im Verlauf nach Absender: HV über Adresse/Domain, GU über Domain oder Namen, Vorstand, Hausmeisterei."""
    from meldesystem import config
    monkeypatch.setattr(config.settings, 'hv_domains', ['verwaltung.example'])
    monkeypatch.setattr(config.settings, 'gu_domains', ['bau.example'])
    monkeypatch.setattr(config.settings, 'gu_namen', ['arge', 'sedlak'])
    t = store.meldung_anlegen(_p('mira'), 'Heizung kalt', 'Heizkörper kalt', 'Wohnung')
    for von, wer in [('Frau Lagler <lagler@verwaltung.example>', 'Hausverwaltung'), ('bauleitung@bau.example', 'Bauleitung'),
                     ('Filip <filip@firma.example>', 'ARGE Schanze C'), ('Vorstand <vorstand@treibhaus.example>', 'Treibhaus Donaufeld Vorstand'),
                     ('Treibhaus Hausmeisterei <hausmeisterei@treibhaus.example>', 'Hausmeisterei Treibhaus Donaufeld'), ('x@irgendwo.example', 'Jemand'), ('Technische Hausverwaltung <technik@anders.example>', 'Technische Hausverwaltung')]:
        did = store.dokument_anlegen('email', von, 'hausmeisterei@treibhaus.example', 'Betreff', 'Text', [t['id']], senden=False, eingang=True)
        store.eintrag(t['id'], wer, 'system', 'Email (Altbestand)', did)
    store.eintrag(t['id'], 'Jonas Muster (Hausmeisterei)', 'hm', 'Nachricht gesendet.')
    store.eintrag(t['id'], 'Meldesystem', 'system', 'Notiz ohne Email.')
    arten = store.absender_arten(store.verlauf(t['id']))
    assert arten[-9:] == ['hv', 'gu', 'gu', 'vorstand', 'hm', 'system', 'hv', 'hm', 'system']
    assert arten[0] == 'mieter'
