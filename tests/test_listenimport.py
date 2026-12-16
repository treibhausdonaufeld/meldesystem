"""Listen-Import des Altbestands: Probelauf, Zuordnung der meldenden Person, Fotos, Zuordnen, Wiederholbarkeit, kein Versand."""
from __future__ import annotations

import csv
from pathlib import Path

from meldesystem import listenimport, store, worker
from meldesystem.domain import TAG, jetzt

SPALTEN = ['nr', 'aktion', 'meldung', 'wieder_oeffnen', 'top', 'ort', 'titel', 'beschreibung', 'datum', 'stand',
           'dringlichkeit', 'gewaehrleistung', 'meldende_person', 'quellen', 'hinweis', 'fotos', 'pruefen']


def _plan(pfad: Path, zeilen: list[dict]) -> Path:
    with pfad.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=SPALTEN, delimiter=';')
        w.writeheader()
        for z in zeilen:
            w.writerow({k: z.get(k, '') for k in SPALTEN})
    return pfad


def _fotos(tmp_path: Path) -> Path:
    ordner = tmp_path / 'fotos'
    (ordner / 'Top 7').mkdir(parents=True)
    (ordner / 'Top 7' / 'Top7_Mangel1.jpg').write_bytes(b'\xff\xd8\xff bild')
    return ordner


ZEILEN = [
    {'nr': '1', 'top': '7', 'ort': 'Wohnung', 'titel': 'Balkontür schließt nicht', 'beschreibung': 'Rechte Balkontür lässt sich nur kippen.',
     'datum': '2026-06-09', 'stand': 'offen', 'dringlichkeit': '2', 'gewaehrleistung': 'ja',
     'quellen': 'Mängelliste Zeile 3, Mangel 1', 'fotos': 'Top7_Mangel1.jpg|Top7_Mangel2.jpg'},
    {'nr': '2', 'ort': 'waschküche', 'titel': 'Wasserhahn tropft', 'stand': 'offen', 'quellen': 'Mängelliste Zeile 9, Mangel 1'},
    {'nr': '3', 'top': '14', 'ort': 'Wohnung', 'titel': 'Cut im Parkett', 'datum': '09.06.2026', 'stand': 'erledigt',
     'quellen': 'Wohnungsübergabeprotokoll S. 3 vom 09.06.2026', 'hinweis': 'Vermutlich erledigt. Bei Bedarf wieder öffnen.'},
    {'nr': '4', 'ort': 'Außenstiege', 'titel': 'Licht leuchtet nur einseitig', 'stand': 'offen'},
    {'nr': '5', 'top': '21', 'ort': 'Wohnung', 'titel': 'Unleserliche Zeile', 'stand': 'erledigt', 'pruefen': 'Abschrift unsicher'},
    {'nr': '6', 'aktion': 'ueberspringen', 'titel': 'Nur ein Hinweis', 'stand': 'erledigt'},
]


def _anzahl(tabelle: str) -> int:
    return store.get_db().wert(f'SELECT COUNT(*) FROM {tabelle}', (), 0)


def _ticket(nr: str, kennung: str = 'altbestand') -> dict:
    return store.meldung(store.kv_get(f'listenimport:{kennung}:{nr}'))


def test_probelauf_schreibt_nichts(umgebung, tmp_path):
    plan = _plan(tmp_path / 'plan.csv', ZEILEN)
    z = listenimport.importieren(plan=plan, fotos=_fotos(tmp_path))
    assert _anzahl('tickets') == 0 and _anzahl("kv WHERE key LIKE 'listenimport:%'") == 0
    assert (z['neu'], z['pruefhinweis'], z['uebersprungen'], z['fehler']) == (4, 1, 1, 0)
    assert (z['fotos'], z['fotos_fehlen']) == (1, 1)
    bericht = Path(z['bericht']).read_text(encoding='utf-8-sig')
    assert 'würde angelegt' in bericht and 'Ben Beispiel (wohnt in Top 7)' in bericht
    assert 'Foto fehlt: Top7_Mangel2.jpg' in bericht and 'Ort „Außenstiege“ steht nicht in der Raumliste' in bericht


def test_import_legt_meldungen_ohne_versand_an(umgebung, tmp_path):
    plan = _plan(tmp_path / 'plan.csv', ZEILEN)
    vorher = jetzt()
    z = listenimport.importieren(plan=plan, fotos=_fotos(tmp_path), apply=True, backup=False)
    assert (z['neu'], z['fehler'], z['mit_nachfrage']) == (4, 0, 1)
    assert _anzahl('outbox') == 0 and _anzahl('documents') == 0

    t1 = _ticket('1')  # Wohnung: meldet, wer im Top wohnt
    assert t1['reporter_id'] == 'ben' and t1['top'] == '7' and t1['room'] == 'Wohnung'
    assert t1['status'] == 'gemeldet' and t1['warranty'] == 1 and t1['source'] == 'liste'
    assert t1['next_check'] >= vorher + 14 * TAG - 5
    assert [a['name'] for a in store.anhaenge(t1['id'])] == ['Top7_Mangel1.jpg']
    text = store.verlauf(t1['id'])[0]['text']
    assert 'Aus dem Altbestand übernommen (Liste Nr. 1).' in text and 'Quellen: Mängelliste Zeile 3, Mangel 1' in text
    assert t1['id'].startswith('2026-06-')

    t2 = _ticket('2')  # Allgemeinfläche ohne Top: läuft auf die Hausmeisterei, ohne Nachfrage
    assert store.person(t2['reporter_id'])['email'] == 'hausmeisterei@treibhaus.example'
    assert t2['room'] == 'Waschküche' and t2['next_check'] is None
    assert 'Datum der ursprünglichen Meldung unbekannt.' in store.verlauf(t2['id'])[0]['text']

    t3 = _ticket('3')
    assert t3['status'] == 'erledigt' and t3['reporter_id'] == 'jonas' and t3['next_check'] is None and t3['closed_at']
    assert _ticket('4')['room'] == 'Außenstiege'
    assert store.kv_get('listenimport:altbestand:5') is None and store.kv_get('listenimport:altbestand:6') is None
    assert worker.nachfragen_senden() == 0


def test_zweiter_lauf_legt_nichts_doppelt_an(umgebung, tmp_path):
    plan = _plan(tmp_path / 'plan.csv', ZEILEN)
    listenimport.importieren(plan=plan, apply=True, backup=False)
    n = _anzahl('tickets')
    z = listenimport.importieren(plan=plan, apply=True, backup=False)
    assert _anzahl('tickets') == n and z['schon_importiert'] == 4 and z['neu'] == 0


def test_pruefhinweis_nur_auf_wunsch_und_ohne_nachfrage(umgebung, tmp_path):
    plan = _plan(tmp_path / 'plan.csv', ZEILEN[:1] + ZEILEN[4:5])
    z = listenimport.importieren(plan=plan, apply=True, backup=False, mit_pruefhinweis=True, nachfrage_tage=None)
    assert z['neu'] == 2 and z['pruefhinweis'] == 0 and z['mit_nachfrage'] == 0
    assert _ticket('1')['next_check'] is None and _ticket('5')['reporter_id'] == 'aylin'


def test_zuordnen_und_wieder_oeffnen(umgebung, tmp_path):
    alt = store.meldung_importieren(store.person('mira'), 'Heizung fällt aus', 'Mail der Baufirma', 'Sonstiges', 2, ['email'])
    assert alt['status'] == 'erledigt'
    plan = _plan(tmp_path / 'plan.csv', [
        {'nr': '178', 'aktion': 'zuordnen', 'meldung': alt['id'], 'wieder_oeffnen': 'ja', 'titel': 'Heizung und Kühlung',
         'beschreibung': 'Thermostate, Stellantriebe und Durchfluss', 'quellen': 'Heizungs-Notiz'},
        {'nr': '179', 'aktion': 'zuordnen', 'meldung': '2026-01-999', 'titel': 'gibt es nicht'},
        {'nr': '180', 'aktion': 'irgendwas', 'titel': 'x'},
    ])
    z = listenimport.importieren(plan=plan, apply=True, backup=False)
    assert (z['zugeordnet'], z['wieder_geoeffnet'], z['fehler']) == (1, 1, 2)
    t = store.meldung(alt['id'])
    assert t['status'] == 'neu' and t['next_check'] is None and t['closed_at'] is None
    if 'reopened_at' in t:  # ab Migration m0010_verlauf_buendeln: Marke „Wieder geöffnet“
        assert t['reopened_at']
    texte = [e['text'] for e in store.verlauf(t['id'])]
    assert any(x.startswith('Aus dem Altbestand ergänzt (Liste Nr. 178): Heizung und Kühlung') for x in texte)
    assert 'Meldung beim Altbestand-Import wieder geöffnet.' in texte
    assert _anzahl('outbox') == 0


def test_zuordnen_nie_an_meldungen_aus_dem_listenimport(umgebung, tmp_path):
    listenimport.importieren(plan=_plan(tmp_path / 'a.csv', ZEILEN[:1]), apply=True, backup=False)
    neu = _ticket('1')['id']
    # Zuordnung steht in der Liste hinter einer neuen Meldung, wird aber vorher abgearbeitet
    plan = _plan(tmp_path / 'b.csv', [{'nr': '7', 'titel': 'Neu', 'stand': 'offen'},
                                       {'nr': '8', 'aktion': 'zuordnen', 'meldung': neu, 'titel': 'Ergänzung'}])
    z = listenimport.importieren(plan=plan, apply=True, backup=False)
    assert (z['neu'], z['zugeordnet'], z['fehler']) == (1, 0, 1)
    assert 'stammt selbst aus einem Listen-Import' in Path(z['bericht']).read_text(encoding='utf-8-sig')
    assert Path(z['bericht']).read_text(encoding='utf-8-sig').splitlines()[1].startswith('8;')


def test_zeilenumbrueche_in_zellen_bleiben(umgebung, tmp_path):
    """Mehrzeilige Beschreibungen (z. B. aus der Heizungs-Datei) dürfen beim Einlesen nicht zusammenkleben."""
    plan = _plan(tmp_path / 'plan.csv', [{'nr': '1', 'ort': 'Waschküche', 'titel': 'Heizung kalt', 'stand': 'offen',
                                          'beschreibung': 'Heizung im Bad kalt\n\nDer Heizkörper bleibt seit Montag kalt.'}])
    zeilen = listenimport.plan_lesen(plan)
    assert zeilen[0]['beschreibung'] == 'Heizung im Bad kalt\n\nDer Heizkörper bleibt seit Montag kalt.'
    listenimport.importieren(plan=plan, apply=True, backup=False)
    assert 'Bad kalt\n\nDer Heizkörper' in _ticket('1')['description']
