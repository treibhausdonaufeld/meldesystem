"""Beispieldaten zum Ausprobieren (nur ohne Anmeldung, wenn die Datenbank leer ist). ALLE PERSONEN UND MELDUNGEN SIND ERFUNDEN."""
from datetime import date, datetime, timedelta

from . import org, putz, store
from .db import get_db
from .domain import TAG, jetzt

PERSONEN = [('Mira Beispiel', '7'), ('Jonas Muster', '14'), ('Aylin Probe', '21'), ('Theo Vorlage', '35'), ('Karlsson vom Dach', '51'),
            ('Lena Entwurf', '2'),
            ('Paul Skizze', '4'),
            ('Ida Modell', '11'),
            ('Noah Attrappe', '15'),
            ('Greta Platzhalter', '18'),
            ('Emil Testfall', '1'),
            ('Frieda Vorschau', '6'),
            ('Anton Schablone', '9'),
            ('Marta Kulisse', '12'),
            ('Oskar Fantasie', '17'),
            ('Selma Erfunden', '20'),
            ('Kaan Ausgedacht', '22'),
            ('Zofia Demo', '8'),
            ('Henri Probedruck', '31'),
            ('Nour Fiktiv', '34'),
            ('Valentin Blanko', '19'),
            ('Ruth Exempel', '23'),
            ('Milan Pseudonym', '27'),
            ('Elif Namenlos', '30'),
            ('Jakob Irgendwer', '36'),
            ('Carla Jedermann', '41'),
            ('Bruno Musterfrau', '45'),
            ('Hanna Unbekannt', '49'),
            ('Luis Probelauf', '33'),
            ('Tilda Lückenfüller', '38'),
            ('Ben Beispiel', '7'),
            ('Nora Entwurf', '2'),
            ('Sami Skizze', '4')]

# Titel, Beschreibung, Ort, Dringlichkeit, Stand (n neu, g gemeldet, a HV hat geantwortet, e erledigt), Alter in Tagen, Kontaktwege
MELDUNGEN = [
    ('Kein Warmwasser im Bad', 'Seit gestern Abend kommt im Bad nur kaltes Wasser. In der Küche ist es auch nur lauwarm.', 'Wohnung', 1, 'g', 2, ['matrix', 'email']),
    ('Fenster im Schlafzimmer schließt nicht dicht', 'Der Fenstergriff lässt sich nicht ganz zudrehen, es zieht deutlich.', 'Wohnung', 2, 'n', 3, ['email']),
    ('Waschmaschine 2 pumpt nicht ab', 'Die mittlere Waschmaschine bleibt mit Wasser in der Trommel stehen, Fehler E21.', 'Waschküche', 2, 'a', 12, ['matrix']),
    ('Briefkasten lässt sich nicht öffnen', 'Der Schlüssel dreht durch, das Schloss greift nicht mehr.', 'Haustür vorne', 3, 'n', 6, ['email']),
    ('Aufzug bleibt im 3. Stock hängen', 'Der Aufzug hält im 3. Stock, die Tür geht aber erst nach mehreren Versuchen auf.', 'Stiegenhaus', 1, 'a', 4, ['matrix']),
    ('Dunstabzug macht laute Geräusche', 'Der Abzug in der Gemeinschaftsküche rattert auf Stufe 2 und 3.', 'Gemeinschaftsküche', 3, 'g', 16, ['email']),
    ('Balkontür klemmt', 'Die Balkontür lässt sich nur mit viel Kraft öffnen und schleift am Boden.', 'Balkon', 2, 'g', 9, ['email', 'matrix']),
    ('Licht im Fahrradkeller geht nicht an', 'Der Bewegungsmelder reagiert nicht, es bleibt dunkel.', 'Fahrradkeller', 2, 'e', 35, ['email']),
    ('Wasserfleck an der Decke', 'Im Vorraum ist ein gelblicher Fleck an der Decke aufgetaucht, etwa handtellergroß. Er wird langsam größer.', 'Wohnung', 1, 'a', 6, ['matrix', 'email']),
    ('Türschließer Haustür hinten zu stark', 'Die Tür knallt laut zu, Kinder bekommen sie kaum auf.', 'Haustür hinten', 2, 'n', 1, ['matrix']),
    ('Heizkörper im Bad gluckert', 'Der Heizkörper gluckert und wird nur oben warm.', 'Wohnung', 3, 'n', 8, ['email']),
    ('Steckdose in der Werkstatt ohne Strom', 'Die Doppelsteckdose an der Werkbank ist tot, die Sicherung ist drin.', 'Werkstatt', 2, 'g', 20, ['email']),
    ('Abfluss in der Dusche verstopft', 'Das Wasser läuft sehr langsam ab und steht nach dem Duschen knöcheltief.', 'Wohnung', 2, 'e', 28, ['email']),
    ('Gegensprechanlage rauscht', 'Man hört an der Wohnungsstation nur Rauschen, öffnen funktioniert.', 'Wohnung', 3, 'a', 24, ['email']),
    ('Lampe im Gang fällt immer wieder aus', 'Die zweite Lampe vom Stiegenhaus aus geht nach wenigen Minuten wieder aus.', 'Gang Stock 2', 2, 'n', 2, ['matrix']),
    ('Schimmel in der Fensterlaibung', 'In der Ecke beim Schlafzimmerfenster zeigen sich schwarze Punkte, trotz Lüften.', 'Wohnung', 1, 'g', 11, ['email', 'matrix']),
    ('Kühlschrank der Foodcoop kühlt nicht', 'Der große Kühlschrank zeigt 14 Grad, die Ware haben wir umgelagert.', 'Foodcoop', 1, 'e', 18, ['matrix']),
    ('Rollo lässt sich nicht hochziehen', 'Der Gurt vom Außenrollo im Wohnzimmer ist gerissen, das Rollo hängt unten.', 'Wohnung', 2, 'a', 15, ['email']),
    ('Geländer auf der Außenstiege wackelt', 'Der Handlauf im unteren Teil ist locker, zwei Schrauben fehlen.', 'Außenbereich', 1, 'n', 0, ['matrix']),
    ('Trockner heizt nicht', 'Der Trockner läuft durch, die Wäsche bleibt aber nass.', 'Waschküche', 2, 'g', 5, ['email']),
    ('WC-Spülung läuft nach', 'Der Spülkasten füllt sich dauernd nach, man hört es die ganze Nacht.', 'Wohnung', 2, 'e', 44, ['email']),
    ('Beamer im Viertelraum startet nicht', 'Der Beamer blinkt rot und geht nach ein paar Sekunden wieder aus.', 'Viertelraum', 3, 'n', 13, ['email']),
    ('Fliese im Stiegenhaus gesprungen', 'Auf dem Absatz zwischen 1. und 2. Stock ist eine Fliese gesprungen und steht hoch.', 'Stiegenhaus', 2, 'g', 23, ['matrix']),
    ('Wohnungstür schleift am Boden', 'Die Eingangstür schleift seit dem Wetterumschwung und geht schwer zu.', 'Wohnung', 3, 'n', 17, ['email']),
    ('Regal in der Bibliothek hat sich gelöst', 'Das obere Wandregal hängt schief, wir haben es leer geräumt.', 'Bibliothek', 2, 'e', 50, ['email']),
    ('Kein Strom in der Küche', 'Alle Steckdosen an der Arbeitsplatte sind ausgefallen, der FI fliegt sofort wieder.', 'Wohnung', 1, 'a', 1, ['matrix']),
    ('Lüftung im Bad läuft nicht', 'Der Lüfter springt nicht mehr an, der Spiegel bleibt lange beschlagen.', 'Wohnung', 2, 'g', 14, ['email']),
    ('Schloss am Fahrradkäfig hakt', 'Der Zylinder dreht nur mit Rütteln, manchmal gar nicht.', 'Fahrradkäfig Erdgeschoss', 2, 'n', 4, ['matrix']),
    ('Wasserhahn im Bewegungsraum tropft', 'Der Hahn am kleinen Waschbecken tropft durchgehend.', 'Bewegungsraum', 3, 'e', 60, ['email']),
    ('Silikonfuge an der Badewanne offen', 'Die Fuge hat sich an der Längsseite gelöst, Wasser läuft dahinter.', 'Wohnung', 2, 'n', 10, ['email']),
    ('Notlicht im Gang leuchtet nicht', 'Das grüne Fluchtwegschild beim Stiegenhaus ist dunkel.', 'Gang Stock 4', 1, 'g', 7, ['email']),
    ('Herdplatte hinten links ohne Funktion', 'Am Herd in der Quartiersküche bleibt die Platte hinten links kalt.', 'Quartiersküche', 3, 'a', 30, ['email']),
    ('Thermostat lässt sich nicht drehen', 'Der Thermostatkopf im Kinderzimmer sitzt fest auf Stufe 5.', 'Wohnung', 2, 'e', 21, ['email', 'matrix']),
    ('Regenrinne am Balkon tropft', 'Bei Regen läuft Wasser neben dem Fallrohr auf den Balkon darunter.', 'Balkon', 2, 'g', 27, ['email']),
    ('Lagerabteil steht unter Wasser', 'Im Gang vor den Abteilen steht nach dem Regen eine Lacke, zwei Abteile sind betroffen.', 'Lager', 1, 'a', 3, ['matrix', 'email']),
    ('Klingel funktioniert nicht', 'Die Klingel an der Wohnungstür gibt keinen Ton mehr.', 'Wohnung', 3, 'n', 5, ['email']),
    ('Saunatür schließt nicht richtig', 'Die Glastür steht einen Spalt offen, der Magnet hält nicht.', 'Sauna', 3, 'n', 9, ['matrix']),
    ('Parkett wölbt sich beim Fenster', 'Vor dem Wohnzimmerfenster hebt sich das Parkett auf etwa einem halben Meter.', 'Wohnung', 2, 'g', 33, ['email']),
    ('Liege im Ruheraum gebrochen', 'Bei einer Liege ist die Querstrebe gebrochen, wir haben sie beiseite gestellt.', 'Ruheraum', 3, 'e', 25, ['email']),
    ('Heizung im ganzen Stock kalt', 'Seit heute früh sind bei uns und bei den Nachbarn alle Heizkörper kalt.', 'Gang Stock 5', 1, 'a', 0, ['matrix']),
    ('Tür zum Müllraum fällt nicht ins Schloss', 'Die Tür bleibt angelehnt, der Schnapper greift nicht.', 'Sonstiges', 2, 'n', 2, ['email']),
    ('Wasseranschluss im Garten undicht', 'Am Außenwasserhahn spritzt es an der Verschraubung heraus.', 'Außenbereich', 3, 'e', 70, ['email']),
    ('Fenstergriff abgebrochen', 'Der Griff am Küchenfenster ist abgebrochen, das Fenster steht gekippt.', 'Wohnung', 1, 'n', 0, ['matrix']),
    ('Geschirrspüler zeigt Fehler', 'Der Geschirrspüler in der Gemeinschaftsküche bricht mit „Zulauf prüfen“ ab.', 'Gemeinschaftsküche', 2, 'g', 8, ['email']),
    ('Riss in der Wand im Stiegenhaus', 'Zwischen 4. und 5. Stock ist ein feiner Riss in der Wand, etwa ein Meter lang.', 'Stiegenhaus', 3, 'e', 90, ['email']),
]
HV_ANTWORTEN = ['Die Firma ist beauftragt und meldet sich wegen eines Termins.', 'Ein Techniker kommt am Donnerstag zwischen 8 und 12 Uhr.', 'Wir haben das an den Generalunternehmer weitergegeben und warten auf Antwort.', 'Der Kostenvoranschlag liegt vor, die Freigabe erfolgt diese Woche.', 'Das Ersatzteil ist bestellt, die Lieferzeit beträgt etwa zwei Wochen.']
ABSCHLUSS = ['Handwerker war da, funktioniert wieder.', 'Ist repariert, danke!', 'Wurde getauscht, alles in Ordnung.', 'Hat sich erledigt.']

# Putztätigkeiten: (Raum, Titel, Minuten, Häufigkeit, Felder, Material, Anleitung)
PUTZ_TAETIGKEITEN = [
    ('Waschküche', 'Boden wischen und Flusensiebe leeren', 30, 'weekly', {'weekday': 4}, ['Wischmopp', 'Allzweckreiniger'],
     'Flusensiebe aller Trockner leeren, Boden kehren, dann feucht wischen. Mopp danach aufhängen.'),
    ('Gemeinschaftsküche', 'Kühlschrank auswischen', 45, 'monthly', {'month_rule': 'any'}, ['Allzweckreiniger', 'Mikrofasertücher'],
     'Abgelaufenes entsorgen (Zettel mit Datum hinlegen), Fächer herausnehmen und auswischen.'),
    ('Gemeinschaftsküche', 'Herd und Arbeitsflächen', 20, 'interval', {'interval_days': 3}, ['Spülmittel', 'Schwämme'], ''),
    ('Stiegenhaus', 'Stiegenhaus kehren', 40, 'weekly', {'weekday': 0, 'every_weeks': 2}, ['Besen'], 'Von oben nach unten, auch die Absätze.'),
    ('Werkstatt', 'Werkbänke und Boden', 30, 'weekly', {'weekday': 5}, ['Besen', 'Staubsauger'], 'Späne absaugen, Werkzeug zurück an die Wand.'),
    ('Bibliothek', 'Staub wischen', 25, 'monthly', {'month_rule': 'first:4'}, ['Mikrofasertücher'], ''),
    ('Sauna', 'Bänke schrubben', 40, 'weekly', {'weekday': 6}, ['Bürste', 'Essigreiniger'], 'Nur bei ausgeschalteter, kalter Sauna.'),
    ('Gästezimmer', 'Gästezimmer herrichten', 35, 'interval', {'interval_days': 14}, ['Staubsauger', 'Mikrofasertücher'], 'Bettwäsche in die Waschküche.'),
    ('Garten', 'Fenster putzen (Minga)', 60, 'minga', {}, ['Fensterabzieher', 'Glasreiniger'], ''),
]

# Gruppen wie aus log.treibhausdonaufeld.at: (Name, Obergruppe, {Vorname: Rolle})
# erfundene Gemeinschaftsräume mit Stockwerk, wie sie die Organisations-API liefern würde
RAEUME = [('Haustür vorne', 0), ('Stiegenhaus', 0), ('Gang Stock 2', 2), ('Gang Stock 3', 3), ('Fahrradkeller', -1), ('Werkstatt', -1), ('Waschküche', -1),
          ('Einlagerungsraum', -1), ('Sauna', -1), ('Gemeinschaftsküche', 0), ('Multifunktionsraum', 0), ('Foodcoop', 0), ('Bibliothek', 1),
          ('Gästezimmer', 1), ('Spielraum', 0), ('Garten', 0), ('Außenbereich', 0), ('Aufzug', 0),
          ('Bewegungsraum', 0), ('Fahrradkäfig Erdgeschoss', 0), ('Gang Stock 4', 4), ('Gang Stock 5', 5), ('Haustür hinten', 0), ('Lager', -1),
          ('Quartiersküche', 0), ('Ruheraum', -1), ('Viertelraum', 0), ('Viertelkammer', -1)]

GRUPPEN = [
    ('Arbeitsgruppen', None, {}),
    ('Hausmeisterei', 'Arbeitsgruppen', {'Jonas': 'coordination', 'Theo': 'member'}),
    ('Raumteam Werkstatt', 'Arbeitsgruppen', {'Ida': 'coordination', 'Kaan': 'delegate', 'Emil': 'member'}),
    ('Raumteam Waschküche', 'Arbeitsgruppen', {'Greta': 'coordination', 'Selma': 'member'}),
    ('AG Garten', 'Arbeitsgruppen', {'Frieda': 'delegate', 'Paul': 'member'}),
    ('Foodcoop', None, {'Zofia': 'coordination', 'Henri': 'member'}),
    ('Raumteam Sauna', 'Arbeitsgruppen', {'Marta': 'member'}),
    ('UG Reinigung', 'Arbeitsgruppen', {'Aylin': 'coordination', 'Lena': 'member'}),
    ('Plenum', None, {}),
]


def _uid(name: str) -> str:
    return name.split(' ')[0].lower()


def laden() -> bool:
    """Legt die Beispiele an, solange es noch keine Meldungen gibt."""
    db = get_db()
    if db.one('SELECT 1 FROM tickets LIMIT 1'):
        return False
    mitglieder = []
    for name, top in PERSONEN:
        vor = name.split(' ')[0]
        mitglieder.append({'username': _uid(name), 'authentik_username': _uid(name), 'displayname': name, 'top': top,
                           'groups': [{'name': g, 'parent_group': o, 'role': r[vor]} for g, o, r in GRUPPEN if vor in r]})
    gruppen = [{'name': g, 'parent_group': o, 'members': []} for g, o, _ in GRUPPEN]
    tops: dict[str, list[dict]] = {}
    for name, top in PERSONEN:
        if top and top != '–':
            tops.setdefault(str(top), []).append({'username': _uid(name), 'displayname': name})
    # wie GET /api/v1/rooms?kind=private: Tops mit Bewohner*innen (Gemeinschaftsräume bleiben die mitgelieferten)
    api = [{'name': t, 'label': f'Top {t}', 'floor': int(t) // 10 if t.isdigit() else None, 'kind': 'private', 'residents': leute, 'groups': []}
           for t, leute in tops.items()]
    # Gemeinschaftsräume wie aus GET /api/v1/rooms (es gibt keine fest eingebauten Räume)
    gruppennamen = [g for g, _, _ in GRUPPEN]
    for name, floor in RAEUME:
        g = org.auto_gruppe(name, gruppennamen)
        api.append({'name': name, 'label': name, 'floor': floor, 'kind': 'community', 'residents': [],
                    'groups': [{'name': g, 'parent_group': None, 'coordination': []}] if g else []})
    org.uebernehmen(mitglieder, gruppen, api)
    with db.tx():
        for i, (name, _top) in enumerate(PERSONEN):
            store.person_aendern(_uid(name), email=f'{_uid(name)}@example.org', phone=f'0660 000 00 {i + 1:02d}', matrix=f'@{_uid(name)}:example.org', source='example')
        jonas = store.person('jonas')
        reihe = [p for p in PERSONEN if p[0] not in ('Jonas Muster', 'Theo Vorlage')]
        # nach Datum anlegen, damit die Ticketnummern (Jahr-Monat-Nummer) der Reihe nach vergeben werden
        for i, (titel, text, ort, dring, stand, alter, kontakt) in sorted(enumerate(MELDUNGEN), key=lambda x: -x[1][5]):
            p = store.person(_uid(reihe[i % len(reihe)][0]))
            at = jetzt() - alter * TAG - (2 + i % 9) * 3600
            t = store.meldung_anlegen(p, titel, text, ort, dring, list(kontakt), quelle='web', at=at)
            naechste = at + ((jetzt() - at) // (14 * TAG) + 1) * 14 * TAG
            db.x("UPDATE tickets SET source='example', seen_hm=?, next_check=? WHERE id=?", (int(i % 4 != 0), naechste, t['id']))
            if stand != 'n':
                gemeldet = at + min(TAG, (jetzt() - at) / 3)
                dok = store.dokument_anlegen('email', 'hausmeisterei@example.org', 'hausverwaltung@example.org', f'{titel} [{t["id"]}]', text, [t['id']], senden=False, at=gemeldet)
                db.x("UPDATE tickets SET status='gemeldet', hv_mail_sent=1, last_hv_action=? WHERE id=?", (gemeldet, t['id']))
                store.eintrag(t['id'], store.hm_name(jonas), 'hm', 'Meldung per Email an die Hausverwaltung gesendet.', dok, gemeldet)
                if stand in ('a', 'e'):
                    antwort = gemeldet + (jetzt() - gemeldet) / 3
                    nr = f'HV-{48400 + i * 7}'
                    db.x('UPDATE tickets SET hv_nr=?, last_hv_action=? WHERE id=?', (nr, antwort, t['id']))
                    store.eintrag(t['id'], 'Hausverwaltung', 'hv', f'{HV_ANTWORTEN[i % 5]}\nVorgangsnummer der HV: {nr}', None, antwort)
            if i % 8 == 3 and stand != 'e':  # einige Mängel fallen unter die Gewährleistung des Generalunternehmers
                db.x('UPDATE tickets SET warranty=1 WHERE id=?', (t['id'],))
            if stand == 'e':
                zu = jetzt() - (5 + i % 20) * 3600 if alter <= 21 else jetzt() - (jetzt() - at) / 4
                db.x("UPDATE tickets SET status='erledigt', next_check=NULL, closed_by=?, closed_at=?, closed_note=? WHERE id=?", (p['id'], zu, ABSCHLUSS[i % 4], t['id']))
                store.eintrag(t['id'], p['name'], 'mieter', f'Als abgeschlossen markiert: {ABSCHLUSS[i % 4]}', None, zu)
        _putz_beispiele()
        if not store.einstellungen()['hvEmail']:
            store.kv_set('einstellungen', {'hvEmail': 'hausverwaltung@example.org'})
        db.x("UPDATE outbox SET status='nur_gespeichert'")  # Beispiele verschicken nichts
        db.x("UPDATE documents SET delivery_status='nur_gespeichert' WHERE delivery_status='offen'")
        store.bump()
    return True


def _putz_beispiele() -> None:
    """Putzsystem: Vollmitglieder, Tätigkeiten, erledigte Dienste der letzten Wochen (für die Statistik) und – mit
    eingeschalteter Automatik – der Plan."""
    db = get_db()
    db.x("UPDATE persons SET member_kind='mitglied'")
    db.x("UPDATE persons SET cleaning_exempt=1, cleaning_exempt_reason='Beispiel: gesundheitliche Gründe', cleaning_exempt_by='aylin' WHERE id='karlsson'")
    aylin = store.person('aylin')
    tasks = []
    for raum, titel, minuten, freq, felder, material, anleitung in PUTZ_TAETIGKEITEN:
        if not store.raum(raum):
            continue
        tid = putz.taetigkeit_speichern(aylin, {'room': raum, 'title': titel, 'minutes': minuten, 'freq': freq, 'materials': material,
                                                'instructions': anleitung, **felder})
        tasks.append(putz.taetigkeit(tid))
    putz.vorlieben_setzen('greta', 'room', 'gern', ['Waschküche'])
    putz.vorlieben_setzen('theo', 'task', 'nicht', [t['id'] for t in tasks if t['room'] == 'Stiegenhaus'])
    # erledigte Dienste der letzten 8 Wochen
    leute = [p['id'] for p in putz.pool()]
    heute = date.fromtimestamp(jetzt())
    for i in range(40):
        t = tasks[i % len(tasks)]
        if t['freq'] == 'minga':
            continue
        tag = heute - timedelta(days=3 + (i * 37) % 56)
        did = putz.dienst_anlegen(t, tag, frueh=tag - timedelta(days=3), faellig=tag, ueber=tag + timedelta(days=3), schluss=tag + timedelta(days=7))
        wer = leute[(i * 7) % len(leute)]
        status = 'verpasst' if i % 13 == 5 else 'erledigt'
        fertig = datetime(tag.year, tag.month, tag.day, 10 + i % 8).timestamp()
        db.x('UPDATE cleaning_duties SET person_id=?, assigned_at=?, status=?, done_at=?, done_by=?, minutes=? WHERE id=?',
             (wer, fertig - 9 * TAG, status, fertig if status == 'erledigt' else None, wer if status == 'erledigt' else None,
              (t['minutes'] + (i % 5 - 2) * 5) if status == 'erledigt' else None, did))
    putz.material_melden(putz.materialien()[0]['id'], 'leer', store.person('selma'), 'Flasche in der Waschküche ist leer.')
    putz.planen()  # nur mit PUTZ_AUTOMATIK=true; sonst zeigt die Koordination die Vorschau
