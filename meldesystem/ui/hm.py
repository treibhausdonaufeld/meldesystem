"""Seiten der Hausmeisterei: alle Meldungen, an die HV melden, Posteingang, Erinnerungen, Gewerke bündeln, Räume und Zuständigkeit, Versand."""
import re
from datetime import datetime

from fastapi import Request
from nicegui import ui

from .. import ki, org, store, texts
from ..config import settings
from ..domain import DRINGLICHKEIT, GEWERKE, GW_ENDE, STATUS, datum, erfolg_spruch, jetzt, tage_text, zeit
from .layout import abschluss_bestaetigen, drucken, feuerwerk, initialen, konfetti, leer, live, seite, stand_chip, titel
from .meldung import dokument_dialog, hv_dialog
from .mieter import abschnitt, ort_text, tickets

SORTIERUNG = {'dringend': 'Dringendes zuerst', 'neu': 'Neueste zuerst', 'alt': 'Älteste zuerst', 'hv': 'Wartet am längsten auf die HV',
              'top': 'Nach Top', 'aktiv': 'Zuletzt geändert'}
GRUPPIERUNG = {'': 'Keine', 'area': 'Bereich', 'trade': 'Gewerk', 'gu': 'GU', 'urgency': 'Dringlichkeit', 'status': 'Stand', 'top': 'Top',
               'ansprech': 'Ansprechperson', 'group': 'Zuständige Gruppe'}
# Reihenfolge und Namen nach Wunsch Christian 19.12.2026; „Neu“ in der Farbe der NEU-Marke
KACHELN = {'neu': ('🆕', 'Neu und noch nicht gemeldet'), 'gemeldet': ('🛠️', STATUS['gemeldet']), 'offen': ('🗂️', 'Offen'),
           'erledigt': ('✅', STATUS['erledigt'])}
GW_GRUPPE = '🛡️ Gewährleistung GU'
OHNE_GW = 'Ohne Gewährleistung GU'
# Suchwörter, die alle Gewährleistungs-Mängel finden (nicht als Teilwort, sonst fände „gu“ auch „gut“ oder „Gummi“)
GU_SUCHE = {'gu', 'generalunternehmer', 'generalunternehmen', 'gewährleistung', 'gewaehrleistung', 'gewährleistung gu', 'gewaehrleistung gu'}


def suche(alle: list[dict], q: str) -> list[dict]:
    """Suche über alle Meldungen: Nummer, Titel, Beschreibung, Ort, HV-Nummer, Gewerk, Name, Top; „GU“ u. ä. findet die Gewährleistung GU."""
    q = q.lower().strip()
    if q in GU_SUCHE:
        return [t for t in alle if t.get('warranty')]
    return [t for t in alle if q in ' '.join([t['id'], t['title'], t['description'], t['room'], t['hv_nr'], t['trade'], store.melder(t)['name'],
                                               t['top'], f'top {t["top"]}', 'gewährleistung generalunternehmer' if t.get('warranty') else '']).lower()]


def _gw_csv() -> None:
    """Alle offenen Gewährleistungs-Mängel als Tabelle für den Generalunternehmer."""
    ui.download.content(store.csv_export(store.gw_offen()), f'Gewaehrleistung-GU-{datetime.now():%Y-%m-%d}.csv', 'text/csv')


def _top_schluessel(t: dict) -> tuple:
    top = t['top'] if store.ist_top_ort(t['room']) else ''
    zahl = ''.join(c for c in top if c.isdigit())
    return (not top, int(zahl) if zahl else 0, top)


def _sortiert(ts: list[dict], art: str) -> list[dict]:
    schluessel = {'dringend': lambda t: (t['status'] == 'erledigt', t['urgency'], -t['created']), 'neu': lambda t: -t['created'],
                  'alt': lambda t: t['created'], 'aktiv': lambda t: -t['updated'],
                  'hv': lambda t: (t['status'] != 'gemeldet', t['last_hv_action'] or t['created']),
                  'top': lambda t: (*_top_schluessel(t), t['urgency'])}[art]
    return sorted(ts, key=schluessel)


def _gruppe(t: dict, art: str) -> str:
    if art == 'urgency':
        # Gewährleistung GU bekommt beim Gruppieren nach Dringlichkeit eine eigene Gruppe
        return 'Abgeschlossen' if t['status'] == 'erledigt' else GW_GRUPPE if t.get('warranty') else f'{t["urgency"]}. {DRINGLICHKEIT[t["urgency"]]["lang"]}'
    if art == 'status':
        return STATUS[t['status']]
    if art == 'gu':
        return GW_GRUPPE if t.get('warranty') else OHNE_GW
    if art == 'trade':
        return t['trade']
    if art == 'area':
        return store.raum(t['room'])['area'] or 'Sonstige Orte'
    if art == 'group':
        return ', '.join(store.raum_gruppen(t['room'])) or 'ohne zuständige Gruppe'
    if art == 'top':
        return f'Top {t["top"]}' if store.ist_top_ort(t['room']) and t['top'] else 'Gemeinschaftsflächen'
    if art == 'ansprech':
        return store.ansprech(t).get('name') or 'ohne Ansprechperson'
    return ''


def erfolg_banner(p: dict) -> None:
    ts = store.erfolge(p['id'])
    for t in ts:
        wer = store.person(t['closed_by'])
        # ein Klick öffnet die abgeschlossene Meldung (Wunsch Christian 19.12.2026)
        with ui.element('div').classes('erfolg-banner klickbar').props(f'data-id={t["id"]} role=link tabindex=0 title="Meldung ansehen"').mark(f'erfolg-{t["id"]}') \
                .on('click', lambda tid=t['id']: ui.navigate.to(f'/meldung/{tid}')).on('keydown.enter', lambda tid=t['id']: ui.navigate.to(f'/meldung/{tid}')):
            with ui.column().classes('gap-0'):
                ui.label(t['id']).classes('nr')
                ui.label(ort_text(t)).classes('text-weight-bold text-sm')
            ui.element('span').classes('trenner')
            with ui.column().classes('gap-0 col'):
                ui.label(f'🎉 {erfolg_spruch(t["id"])}').classes('text-weight-bold text-subtitle1')
                ui.label(f'{(wer or {}).get("name", "?")} hat abgeschlossen · {t["title"]}{": " + t["closed_note"] if t["closed_note"] else ""}').classes('text-sm ellipsis-2-lines')
            ui.button(icon='close').on('click.stop', lambda tid=t['id']: (store.erfolg_wegklicken(tid, p['id']), banner.refresh())
                                       ).props('flat round dense color=white size=sm aria-label="Ausblenden"')
    feuerwerk([t['id'] for t in ts])


banner = ui.refreshable(erfolg_banner)


def pillbar(art: str, beschriftung: str, optionen: dict, wert: str, on_change) -> None:
    with ui.element('div').classes(f'pillbar {art} no-print'):
        ui.label(beschriftung).classes('bar-label')
        for k, v in optionen.items():
            ui.label(v).classes('chip' + (' on' if k == wert else '')).props('role=button tabindex=0').on('click', lambda k=k: on_change(k))


@ui.page('/hm')
def alle_meldungen(request: Request):
    with seite(request, 'Alle Meldungen', nur_hm=True) as p:
        if not p:
            return
        f = {'suche': '', 'kachel': 'offen', 'sort': 'dringend', 'gruppe': ''}
        auswahl = {'ids': set(), 'neu': lambda: (leiste.refresh(), liste.refresh())}
        @ui.refreshable
        def kopf():
            alle = store.meldungen()
            offen = sum(t['status'] != 'erledigt' for t in alle)
            titel('Alle Meldungen', f'Überblick der Hausmeisterei: {len(alle)} Meldungen, davon {offen} offen und {len(alle) - offen} abgeschlossen')
        kopf()
        ui.input(placeholder='🔍 Suchen nach Top, Name, Ort, Nummer, Schaden oder „GU“ …', on_change=lambda e: (f.update(suche=e.value or ''), liste.refresh())
                 ).props('outlined clearable debounce=250').classes('suche w-full q-mb-md')
        # neu abgeschlossene Meldungen gleich groß, zu dritt nebeneinander (Wunsch Christian 20.12.2026)
        with ui.element('div').classes('erfolge w-full'):
            banner(p)

        def stand_aendern(t: dict, neu: str) -> None:
            def los(_: str = '') -> None:
                if store.stand_setzen(store.meldung(t['id']), neu, p):
                    ui.notify(f'{t["id"]}: {STATUS[neu]}.')
                    if neu == 'erledigt':
                        konfetti()
                liste.refresh()
            if neu == 'erledigt' and store.abschluss_informiert_hv(t):
                abschluss_bestaetigen([t], los)
            else:
                los()

        @ui.refreshable
        def leiste():
            n = len(auswahl['ids'])
            if not n:
                return
            ids = sorted(auswahl['ids'])
            ts = [x for x in map(store.meldung, ids) if x]

            def fertig(text: str):
                ui.notify(text)
                auswahl['ids'].clear()
                auswahl['neu']()

            def sammel_stand(k: str) -> None:
                los = lambda _='': fertig(f'{store.sammel_stand(ids, k, p)} geändert.')  # noqa: E731
                if k == 'erledigt' and any(store.abschluss_informiert_hv(t) for t in ts if t['status'] != 'erledigt'):
                    abschluss_bestaetigen([t for t in ts if t['status'] != 'erledigt'], los)
                else:
                    los()
            with ui.row().classes('aktionsleiste items-center gap-1'):
                ui.label(f'{n} ausgewählt').classes('text-weight-bold q-mr-sm')
                ui.button('An HV melden', icon='send', on_click=lambda: hv_dialog(ts, p)).props('flat no-caps dense')
                ui.button('Nachricht an alle Meldenden', icon='chat', on_click=lambda: sammel_dialog(ts, p)).props('flat no-caps dense')
                with ui.button('Stand', icon='flag').props('flat no-caps dense'):
                    with ui.menu():
                        for k, v in STATUS.items():
                            ui.menu_item(v, on_click=lambda k=k: sammel_stand(k))
                with ui.button('Dringlichkeit', icon='priority_high').props('flat no-caps dense'):
                    with ui.menu():
                        for k, d in DRINGLICHKEIT.items():
                            ui.menu_item(f'{k}. {d["lang"]}', on_click=lambda k=k: fertig(f'{store.sammel_dringlichkeit(ids, k, p)} geändert.'))
                with ui.button('Gewerk', icon='engineering').props('flat no-caps dense'):
                    with ui.menu():
                        for g in GEWERKE:
                            ui.menu_item(g, on_click=lambda g=g: fertig(f'{store.sammel_gewerk(ids, g, p)} geändert.'))
                with ui.button('Gewährleistung GU', icon='shield').props('flat no-caps dense'):
                    with ui.menu():
                        ui.menu_item('Markieren', on_click=lambda: fertig(f'{store.sammel_gewaehrleistung(ids, True, p)} markiert.'))
                        ui.menu_item('Markierung entfernen', on_click=lambda: fertig(f'{store.sammel_gewaehrleistung(ids, False, p)} geändert.'))
                ui.button('Excel', icon='download', on_click=lambda: ui.download.content(store.csv_export(ts), f'meldungen-{datetime.now():%Y-%m-%d}.csv', 'text/csv')
                          ).props('flat no-caps dense')
                ui.space()
                ui.button('Auswahl aufheben', icon='close', on_click=lambda: (auswahl['ids'].clear(), auswahl['neu']())).props('flat no-caps dense')

        @ui.refreshable
        def liste():
            alle = store.meldungen()
            zahl = {'offen': sum(t['status'] != 'erledigt' for t in alle), **{k: sum(t['status'] == k for t in alle) for k in STATUS}}
            frisch = sum(store.frisch_abgeschlossen(t) for t in alle)  # von MelderInnen abgeschlossen, noch nicht angesehen
            q = f['suche'].lower().strip()
            with ui.element('div').classes('kacheln'):
                for k, (icon, text) in KACHELN.items():
                    an = f['kachel'] == k and not q
                    with ui.element('div').classes(f'kachel f-{k}' + (' on' if an else '')).props('role=button tabindex=0') \
                            .on('click', lambda k=k: (f.update(kachel=k), liste.refresh())):
                        if k == 'erledigt' and frisch:
                            ui.label(f'✓ {frisch} neu').classes('kachel-frisch')
                        ui.label(icon).classes('kachel-icon')
                        ui.label(str(zahl[k])).classes('kachel-zahl')
                        ui.label(text).classes('kachel-text')
            if q:  # Suche geht über alle Meldungen, egal welche Kachel
                ts = suche(alle, q)
                art, kopf = 'suche', f'🔍 Suche „{f["suche"].strip()}“'
            else:
                ts = [t for t in alle if (t['status'] != 'erledigt' if f['kachel'] == 'offen' else t['status'] == f['kachel'])]
                art, kopf = f['kachel'], ' '.join(KACHELN[f['kachel']])
            ts = _sortiert(ts, f['sort'])
            with ui.element('div').classes(f'mappe f-{art}'):
                with ui.element('div').classes('mappe-kopf'):
                    ui.label(kopf).classes('mappe-titel')
                    ui.label(str(len(ts))).classes('count')
                    ui.space()
                    ui.button('Alle auswählen', on_click=lambda: (auswahl['ids'].update(t['id'] for t in ts), auswahl['neu']())
                              ).props('no-caps unelevated dense').classes('knopf q-px-md no-print')
                    ui.button('⬇ Excel-Tabelle', on_click=lambda: ui.download.content(store.csv_export(ts), f'meldungen-{datetime.now():%Y-%m-%d}.csv', 'text/csv')
                              ).props('no-caps unelevated dense').classes('knopf q-px-md no-print')
                    ui.button('🖨 PDF / Drucken', on_click=drucken).props('no-caps unelevated dense').classes('knopf q-px-md no-print')
                pillbar('gruppieren', 'Gruppieren', GRUPPIERUNG, f['gruppe'], lambda k: (f.update(gruppe=k), liste.refresh()))
                pillbar('sortieren', 'Sortieren', SORTIERUNG, f['sort'], lambda k: (f.update(sort=k), liste.refresh()))
                if not ts:
                    leer('Keine Meldungen für diese Auswahl.')
                gruppen: dict[str, list] = {}
                for t in ts:
                    gruppen.setdefault(_gruppe(t, f['gruppe']), []).append(t)
                if f['gruppe'] == 'urgency':
                    gruppen = dict(sorted(gruppen.items(), key=lambda kv: (kv[0] == 'Abgeschlossen', kv[0] == GW_GRUPPE, kv[0])))
                elif f['gruppe'] == 'gu':
                    gruppen = dict(sorted(gruppen.items(), key=lambda kv: kv[0] != GW_GRUPPE))
                elif f['gruppe']:
                    gruppen = dict(sorted(gruppen.items(), key=lambda kv: (-len(kv[1]), kv[0])))
                for name, liste_ in gruppen.items():
                    if not name:
                        tickets(liste_, hm=True, auswahl=auswahl, stand_aendern=stand_aendern)
                        continue
                    with ui.element('details').classes('gruppe').props('open'):
                        with ui.element('summary'):
                            ui.label(name)
                            ui.label(str(len(liste_))).classes('count')
                            if name == GW_GRUPPE:
                                ui.button('Liste für GU', icon='download', on_click=_gw_csv).props('unelevated no-caps dense').classes('knopf q-px-md').tooltip(
                                    'Alle offenen Gewährleistungs-Mängel als Tabelle für den Generalunternehmer')
                        tickets(liste_, hm=True, auswahl=auswahl, stand_aendern=stand_aendern)

        liste()
        leiste()
        live(lambda: (kopf.refresh(), liste.refresh(), banner.refresh()))


def sammel_dialog(ts: list[dict], p: dict) -> None:
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('width: 620px; max-width: 100%'):
        ui.label(f'Nachricht an {len(ts)} meldende Personen').classes('text-h6')
        ui.label('Platzhalter: {Vorname}, {Ticket}, {Titel}').classes('text-xs text-muted')
        text = ui.textarea(value='Hallo {Vorname},\n\nzu Deiner Meldung {Ticket} („{Titel}“): \n\nLiebe Grüße\nDeine Hausmeisterei').props('outlined autogrow').classes('w-full')

        def senden():
            n = store.sammel_nachricht([t['id'] for t in ts], text.value, p)
            ui.notify(f'{n} Nachrichten gesendet.', type='positive')
            dlg.close()
        with ui.row():
            ui.button('Senden', icon='send', on_click=senden).props('unelevated color=primary no-caps')
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
    dlg.open()


@ui.page('/hm/hv')
def an_hv(request: Request):
    """Neue Meldungen anhaken und gebündelt an die Hausverwaltung schicken."""
    with seite(request, 'An HV melden', nur_hm=True) as p:
        if not p:
            return
        titel('An die Hausverwaltung melden', 'Meldungen anhaken. Die App schreibt daraus eine gemeinsame Email, klar getrennt und mit Ticketnummern; '
              'die Antworten der HV werden je Ticketnummer der richtigen Meldung zugeordnet.')
        auswahl = {'ids': set(), 'neu': lambda: (inhalt.refresh(), knopf.refresh())}

        @ui.refreshable
        def knopf():
            n = len(auswahl['ids'])
            with ui.row().classes('aktionsleiste items-center gap-2' if n else 'hidden'):
                ui.label(f'{n} ausgewählt').classes('text-weight-bold')
                ui.button('✉️ Email-Entwurf erstellen', on_click=lambda: hv_dialog([x for x in map(store.meldung, sorted(auswahl['ids'])) if x], p)
                          ).props('flat no-caps')
                ui.space()
                ui.button('Auswahl aufheben', on_click=lambda: (auswahl['ids'].clear(), auswahl['neu']())).props('flat no-caps dense')

        @ui.refreshable
        def inhalt():
            ts = store.meldungen("WHERE status='neu'")
            auswahl['ids'] &= {t['id'] for t in ts}
            if not ts:
                leer('Alles gemeldet. 👍')
            for g in GEWERKE:
                liste = sorted([t for t in ts if t['trade'] == g], key=lambda t: (t['urgency'], t['created']))
                if not liste:
                    continue
                with ui.element('details').classes('gruppe').props('open'):
                    with ui.element('summary'):
                        ui.label(f'{g} ({len(liste)})')
                        ui.button('Alle anhaken', on_click=lambda lst=liste: (auswahl['ids'].update(t['id'] for t in lst), auswahl['neu']())
                                  ).props('unelevated no-caps dense').classes('knopf q-px-md')
                        ui.button('Gebündelt melden', icon='send', on_click=lambda lst=liste: hv_dialog(lst, p)).props('unelevated color=primary no-caps dense')
                    tickets(liste, hm=True, auswahl=auswahl)
        inhalt()
        knopf()
        live(inhalt.refresh)


@ui.page('/hm/gewerke')
def gewerke(request: Request):
    """Kommt ohnehin eine Firma ins Haus, kann sie gleich mehrere Meldungen erledigen."""
    with seite(request, 'Gewerke bündeln', nur_hm=True) as p:
        if not p:
            return
        titel('Gewerke bündeln', 'Kommt ohnehin eine Firma ins Haus, kann sie gleich mehrere Meldungen erledigen. Wähle das Gewerk: Die App schreibt der '
              'Hausverwaltung eine Email mit allen passenden Meldungen, Ansprechpersonen und Telefonnummern.')

        @ui.refreshable
        def inhalt():
            offen = store.meldungen("WHERE status<>'erledigt'")
            if not offen:
                leer('Keine offenen Meldungen.')
            for g in GEWERKE:
                liste = sorted([t for t in offen if (t['trade'] or 'Sonstiges') == g], key=lambda t: (t['urgency'], -t['created']))
                if not liste:
                    continue
                with ui.element('details').classes('gruppe'):
                    with ui.element('summary'):
                        ui.label(g)
                        ui.label(str(len(liste))).classes('count')
                        ui.button('✉️ Email an die HV vorbereiten', on_click=lambda lst=liste, g=g: hv_dialog(lst, p, gewerk=g)
                                  ).props('unelevated color=primary no-caps dense')
                    tickets(liste, hm=True)
            ui.label('Das Gewerk schlägt die App aus dem Text der Meldung vor. In der Meldung lässt es sich ändern.').classes('hint q-mt-md')
        inhalt()
        live(inhalt.refresh)


@ui.page('/hm/posteingang')
def posteingang(request: Request):
    with seite(request, 'Posteingang', nur_hm=True) as p:
        if not p:
            return
        gewaehlt: dict[int, list[str]] = {}  # Auswahl je Email; übersteht das Neuzeichnen der Seite
        ki_treffer: dict[int, list[str]] = {}  # Vorschläge der KI je Email (nur auf Knopfdruck gefragt)
        ablage = ui.element('div').classes('hidden')  # Auswahlfenster außerhalb der Liste, sonst schließt es beim Neuzeichnen

        @ui.refreshable
        def inhalt():
            alle = {t['id']: t for t in store.meldungen()}
            items = store.posteingang()
            offen = [i for i in items if not i['processed']]
            fertig = [i for i in items if i['processed']]
            with ui.column().classes('melden posteingang w-full gap-0'):
                titel('Posteingang HV', 'Emails, die die App keiner Meldung zuordnen konnte')
                with ui.row().classes('tipp no-wrap items-start gap-3 q-mb-lg'):
                    ui.label('☝️').classes('tipp-zeichen')
                    ui.html('<b>Bitte ordne jede Email dem passenden Fall zu.</b> Hier landen Emails ohne erkennbare Ticketnummer, '
                            'z. B. Antworten der Hausverwaltung. Erst dann steht die Antwort im Verlauf der Meldung und alle sehen den Stand. '
                            'Gehört eine Email zu keinem Fall, klicke auf „Ignorieren“.', sanitize=False)
                if not offen:
                    with ui.column().classes('w-full items-center q-py-lg'):
                        ui.label('📭').classes('text-h3')
                        leer('Alles zugeordnet. Nichts zu tun.')
                elif len(offen) > 1:
                    ui.label(f'{len(offen)} Emails warten auf Zuordnung').classes('pe-zahl')
                for nr, i in enumerate(offen, 1):
                    email_karte(i, nr, len(offen), alle, gewaehlt, ablage, inhalt.refresh, p, ki_treffer)
                if fertig:
                    with ui.element('details').classes('gruppe q-mt-md'):
                        with ui.element('summary'):
                            ui.label('Schon zugeordnet')
                            ui.label(str(len(fertig))).classes('count')
                        ui.label('🤖 von der App zugeordnet · ✋ von Hand').classes('hint q-mb-xs')
                        for i in fertig[:100]:
                            with ui.row().classes('w-full items-center no-wrap text-sm'):
                                ui.label('🤖' if i['auto'] else '✋')
                                ui.label(f'{zeit(i["at"])} · {i["sender"]}: {i["subject"]}').classes('col ellipsis')
                                for tid in i['tickets']:
                                    ui.link(tid, f'/meldung/{tid}')
        inhalt()
        live(inhalt.refresh)


def _fall_zeile(t: dict) -> None:
    """Inhalt einer Meldungszeile im Posteingang: Symbol, Titel, Nummer · Ort · Name · Datum · HV-Nummer."""
    ui.label(store.raum_icon(t['room'])).classes('pe-v-icon')
    with ui.column().classes('gap-0 col min-w-0'):
        ui.label(t['title']).classes('pe-v-titel ellipsis')
        ui.label(' · '.join(x for x in [t['id'], ort_text(t), store.melder(t)['name'], datum(t['created']),
                                        f'HV-Nr. {t["hv_nr"]}' if t.get('hv_nr') else ''] if x)).classes('hint ellipsis')


def email_karte(i: dict, nr: int, von: int, alle: dict[str, dict], gewaehlt: dict[int, list[str]], ablage: ui.element, neu, p: dict,
                ki_treffer: dict[int, list[str]] | None = None) -> None:
    """Eine Email zum Zuordnen, aufgebaut wie die Seite „Neue Meldung“: links die Email, rechts die Frage nach dem Fall.
    Die Meldung wird in einem eigenen Fenster gesucht, geordnet nach Stand und Bereich (Wunsch Christian 21.12.2026)."""
    erkannt = [x for x in store.ids_im_text(f'{i["subject"]}\n{i["body"]}') if x in alle]
    vorschlaege = [t for t in store.aehnliche_zu_text(i['subject'], i['body'], ausser=erkannt) if t['id'] in alle]
    wahl = gewaehlt.setdefault(i['id'], list(erkannt))
    wahl[:] = [x for x in wahl if x in alle]

    def setzen(neue: list[str]) -> None:
        wahl[:] = list(dict.fromkeys(neue))
        neu()

    with ui.column().classes('pe-email w-full gap-2 q-mb-lg'):
        if von > 1:
            ui.label(f'Email {nr} von {von}').classes('pe-nr')
        with ui.element('div').classes('melde-raster'):
            with abschnitt(1, 'Diese Email ist gekommen'):
                ui.label(i['subject'] or '(ohne Betreff)').classes('pe-betreff')
                ui.label(' · '.join(x for x in [i['sender'], zeit(i['at']), 'Hausverwaltung' if i['from_hv'] else '', i['reason']] if x)).classes('hint')
                ui.label(store.ohne_zitat(i['body'])[:1200] or '(kein Text)').classes('pe-text')
                if i['document_id']:
                    ui.button('✉️ Ganze Email ansehen', on_click=lambda did=i['document_id']: dokument_dialog(did)).props('no-caps unelevated dense').classes('knopf q-px-md')
            with abschnitt(2, 'Zu welchem Fall gehört sie?'):
                if wahl:
                    ui.label('Ausgewählt:').classes('feld-label')
                    for tid in wahl:
                        with ui.element('div').classes('pe-vorschlag pe-gewaehlt').mark(f'gewaehlt-{tid}'):
                            _fall_zeile(alle[tid])
                            ui.button(icon='close', on_click=lambda tid=tid: setzen([x for x in wahl if x != tid])) \
                                .props('flat round dense').tooltip('Wieder herausnehmen').mark(f'weg-{tid}')
                    if erkannt and set(erkannt) <= set(wahl):
                        ui.label(f'💡 In der Email steht die Nummer {", ".join(erkannt)}. Sie ist schon ausgewählt.').classes('hint')
                ui.button('🔎 Weitere Meldung suchen' if wahl else '🔎 Meldung suchen und auswählen',
                          on_click=lambda: fall_auswahl_dialog(i, alle, wahl, vorschlaege, ablage, setzen)) \
                    .props('outline rounded no-caps color=primary').classes('pe-suchen w-full').mark('pe-suchen')
                # Vorschläge nur, solange nichts ausgewählt ist; sonst klänge „Passt vielleicht“ wie ein Zweifel an der Wahl.
                # Für eine zweite Meldung stehen sie im Suchfenster weiter oben.
                if not wahl and vorschlaege:
                    ui.label('Passt vielleicht:').classes('feld-label')
                    for t in vorschlaege:
                        def dazu(_=None, tid=t['id']) -> None:
                            setzen([*wahl, tid])
                        with ui.element('div').classes('pe-vorschlag').props('role=button tabindex=0').mark(f'vorschlag-{t["id"]}') \
                                .on('click', dazu).on('keydown.enter', dazu):
                            _fall_zeile(t)
                            ui.label('＋').classes('pe-v-plus')
                elif not wahl and not vorschlaege:
                    ui.label('Die App hat keinen passenden Fall gefunden. Bitte über „Meldung suchen“ auswählen.').classes('hint')
                if ki.aktiv() and not wahl and ki_treffer is not None:
                    _ki_vorschlaege(i, alle, ki_treffer, setzen, neu)

                def uebernehmen(iid=i['id']) -> None:
                    if not wahl:
                        ui.notify('Bitte zuerst eine Meldung wählen.', type='warning')
                        return
                    store.posteingang_zuordnen(iid, list(wahl), p)
                    ui.notify(f'Zugeordnet: {", ".join(wahl)}.', type='positive')
                    neu()

                def ignorieren(iid=i['id']) -> None:
                    store.get_db().x('UPDATE inbox SET processed=1 WHERE id=?', (iid,))
                    store.bump()
                    ui.notify('Ignoriert.')
                    neu()
                with ui.row().classes('pe-knoepfe w-full items-center gap-3 q-mt-sm'):
                    ui.button('In Meldung übernehmen' if len(wahl) <= 1 else f'In {len(wahl)} Meldungen übernehmen', on_click=uebernehmen) \
                        .props('unelevated rounded no-caps color=primary size=lg').classes('pe-pille')
                    ui.button('Ignorieren', on_click=ignorieren).props('outline rounded no-caps color=primary').tooltip('Die Email gehört zu keinem Fall')


def _ki_vorschlaege(i: dict, alle: dict[str, dict], ki_treffer: dict[int, list[str]], setzen, neu) -> None:
    """Auf Knopfdruck fragt die KI, zu welcher offenen Meldung die Email gehört (Namen und Tops nur als Platzhalter).
    Ihre Vorschläge stehen danach zum Anklicken da, ausgewählt wird nichts von selbst."""
    treffer = ki_treffer.get(i['id'])
    if treffer is None:
        async def fragen() -> None:
            knopf.props('loading')
            kandidaten = store.aehnliche_zu_text(i['subject'], i['body'], grenze=0, hoechstens=40)
            nummern = await ki.ausfuehren_async(ki.email_zuordnen(i['subject'], i['body'], kandidaten)) if kandidaten else []
            knopf.props(remove='loading')
            if nummern is None:
                ui.notify('Die KI ist gerade nicht erreichbar. Bitte über „Meldung suchen“ auswählen.', type='warning')
                return
            ki_treffer[i['id']] = nummern
            neu()
        knopf = ui.button('✨ KI nach dem passenden Fall fragen', on_click=fragen).props('flat no-caps color=primary').mark('ki-posteingang')
        return
    treffer = [x for x in treffer if x in alle]
    if not treffer:
        ui.label('✨ Die KI hat keinen passenden Fall gefunden.').classes('hint')
        return
    ui.label('✨ Die KI schlägt vor:').classes('feld-label')
    for tid in treffer:
        def dazu(_=None, tid=tid) -> None:
            setzen([tid])
        with ui.element('div').classes('pe-vorschlag').props('role=button tabindex=0').mark(f'ki-vorschlag-{tid}') \
                .on('click', dazu).on('keydown.enter', dazu):
            _fall_zeile(alle[tid])
            ui.label('＋').classes('pe-v-plus')


AUSWAHL_STAENDE = {'offen': 'Offen', 'gemeldet': 'Bei der HV gemeldet', 'neu': 'Noch nicht gemeldet', 'erledigt': 'Abgeschlossen', 'alle': 'Alle'}


def _passt_stand(t: dict, stand: str) -> bool:
    return stand == 'alle' or (t['status'] != 'erledigt' if stand == 'offen' else t['status'] == stand)


def fall_auswahl_dialog(i: dict, alle: dict[str, dict], wahl: list[str], vorschlaege: list[dict], ablage: ui.element, setzen) -> None:
    """Eigenes Fenster zum Finden der Meldung: Suche über alles, Filter nach Stand und Bereich, Liste nach Bereichen geordnet.
    Mehrere Meldungen lassen sich ankreuzen; übernommen wird erst mit „Auswahl übernehmen“."""
    sel = list(wahl)
    z = {'stand': 'offen', 'bereich': '', 'text': ''}
    heu = {tid: store.suchtext(t) for tid, t in alle.items()}
    reihenfolge = store.bereiche_reihenfolge()
    bereich_von = {tid: store.raum(t['room'])['area'] or 'Sonstige Orte' for tid, t in alle.items()}
    vorschlag_ids = [t['id'] for t in vorschlaege]

    def treffer(stand: str | None = None, bereich: str | None = None) -> list[dict]:
        stand = z['stand'] if stand is None else stand
        bereich = z['bereich'] if bereich is None else bereich
        return [t for tid, t in alle.items() if _passt_stand(t, stand) and (not bereich or bereich_von[tid] == bereich)
                and store.passt_zur_suche(heu[tid], z['text'])]

    ablage.clear()
    with ablage, ui.dialog() as d, ui.card().classes('fa-dialog'):
        with ui.row().classes('w-full items-start no-wrap gap-2'):
            with ui.column().classes('gap-0 col min-w-0'):
                ui.label('Zu welchem Fall gehört die Email?').classes('dlg-titel')
                ui.label(f'✉️ {i["subject"] or "(ohne Betreff)"}').classes('hint ellipsis')
            ui.button(icon='close', on_click=d.close).props('flat round dense').tooltip('Schließen')

        def suchen(e) -> None:
            z['text'] = e.value or ''
            koerper.refresh()
        ui.input(placeholder='Suchen: Nummer, Titel, Ort, Top, Name oder HV-Nummer', on_change=suchen) \
            .props('outlined dense clearable autofocus').classes('w-full fa-suche').mark('fa-suche')

        def waehlen(schluessel: str, wert: str) -> None:
            z[schluessel] = wert
            koerper.refresh()

        zeilen: dict[str, tuple[ui.element, ui.label]] = {}

        def kippen(tid: str) -> None:
            """Nur die Zeile umschalten, nicht die Liste neu zeichnen: so bleibt die Liste an ihrer Stelle stehen."""
            if tid in sel:
                sel.remove(tid)
            else:
                sel.append(tid)
            an = tid in sel
            if tid in zeilen:
                el, haken = zeilen[tid]
                (el.classes(add='an') if an else el.classes(remove='an')).props(f'aria-checked={"true" if an else "false"}')
                haken.set_text('✓' if an else '')
            anzahl.set_text(stand_text())

        def zeile(t: dict) -> None:
            an = t['id'] in sel
            with ui.element('div').classes(f'fa-zeile d{t["urgency"]}-rand' + (' an' if an else '')) \
                    .props(f'role=checkbox tabindex=0 aria-checked={"true" if an else "false"}').mark(f'fa-{t["id"]}') \
                    .on('click', lambda tid=t['id']: kippen(tid)).on('keydown.enter', lambda tid=t['id']: kippen(tid)) as el:
                haken = ui.label('✓' if an else '').classes('fa-haken')
                _fall_zeile(t)
                stand_chip(t['status'], lang=False)
            zeilen[t['id']] = (el, haken)

        @ui.refreshable
        def koerper() -> None:
            zeilen.clear()
            with ui.element('div').classes('fa-filter'):
                ui.label('Stand').classes('fa-filter-name')
                with ui.row().classes('gap-2 items-center'):
                    for k, v in AUSWAHL_STAENDE.items():
                        n = len(treffer(stand=k))
                        ui.label(f'{v} {n}').classes('chip' + (' on' if k == z['stand'] else '') + ('' if n else ' fa-leer')) \
                            .props('role=button tabindex=0').mark(f'stand-{k}').on('click', lambda k=k: waehlen('stand', k))
                ui.label('Bereich').classes('fa-filter-name')
                with ui.row().classes('gap-2 items-center'):
                    ui.label(f'Alle Bereiche {len(treffer(bereich=""))}').classes('chip' + (' on' if not z['bereich'] else '')) \
                        .props('role=button tabindex=0').on('click', lambda: waehlen('bereich', ''))
                    for b in reihenfolge:
                        n = len(treffer(bereich=b))
                        if n or b == z['bereich']:
                            ui.label(f'{b} {n}').classes('chip' + (' on' if b == z['bereich'] else '')) \
                                .props('role=button tabindex=0').mark(f'bereich-{b}').on('click', lambda b=b: waehlen('bereich', b))
            liste = treffer()
            with ui.column().classes('fa-liste w-full gap-0'):
                if not liste:
                    andere = len(treffer(stand='alle', bereich=''))
                    leer('Keine Meldung passt.' + (f' Mit „Alle“ und „Alle Bereiche“ wären es {andere}.' if andere else ''))
                    return
                oben = [alle[x] for x in vorschlag_ids if alle[x] in liste and not z['text']]
                if oben:
                    with ui.element('div').classes('fa-gruppe'):
                        ui.label('💡 Vorschläge der App').classes('fa-gruppe-titel')
                        for t in oben:
                            zeile(t)
                gruppen: dict[str, list[dict]] = {}
                for t in liste:
                    if t not in oben:
                        gruppen.setdefault(bereich_von[t['id']], []).append(t)
                for b in sorted(gruppen, key=lambda b: reihenfolge.index(b) if b in reihenfolge else len(reihenfolge)):
                    ts = gruppen[b]
                    if b == 'Wohnungen':
                        ts.sort(key=lambda t: (_top_zahl(t.get('top')), t['urgency'], -t['created']))
                    else:
                        ts.sort(key=lambda t: (t['urgency'], -t['created']))
                    with ui.element('div').classes('fa-gruppe'):
                        with ui.row().classes('items-center gap-2'):
                            ui.label(b).classes('fa-gruppe-titel')
                            ui.label(str(len(ts))).classes('count')
                        for t in ts[:200]:
                            zeile(t)
                        if len(ts) > 200:
                            ui.label(f'… und {len(ts) - 200} weitere. Bitte die Suche genauer machen.').classes('hint')

        koerper()

        def fertig() -> None:
            d.close()
            setzen(sel)

        def stand_text() -> str:
            return f'{len(sel)} ausgewählt: {", ".join(sel)}' if sel else 'Noch nichts ausgewählt. Klicke eine Meldung an.'
        with ui.row().classes('fa-fuss w-full items-center gap-3'):
            anzahl = ui.label(stand_text()).classes('col hint ellipsis')
            ui.button('Abbrechen', on_click=d.close).props('flat no-caps color=primary')
            ui.button('Auswahl übernehmen', on_click=fertig).props('unelevated rounded no-caps color=primary').mark('fa-ok')
    d.open()


def _top_zahl(top: str | None) -> tuple[int, str]:
    """Tops nach Zahl sortieren (Top 7 vor Top 14), Tops ohne Zahl ans Ende."""
    m = re.match(r'\D*(\d+)', top or '')
    return (int(m.group(1)) if m else 10**6, top or '')


def _warte_farbe(tage: int) -> str:
    """Rot, wer am längsten wartet, bis grün."""
    return 'd1-rand' if tage >= 21 else 'd2-rand' if tage >= 10 else 'ok-rand'


@ui.page('/hm/erinnerungen')
def erinnerungen(request: Request):
    with seite(request, 'Erinnerungen', nur_hm=True) as p:
        if not p:
            return
        titel('Erinnerungen', 'Wer am längsten wartet, steht oben.')

        @ui.refreshable
        def inhalt():
            if store.gw_erinnerung_faellig():
                gw = store.gw_offen()
                with ui.column().classes('karte warn gap-1 q-mb-md'):
                    ui.label(f'🛡️ Gewährleistung GU endet am {datum(GW_ENDE)}').classes('karte-titel')
                    ui.label(f'{len(gw)} {"offene Meldung ist" if len(gw) == 1 else "offene Meldungen sind"} als Gewährleistung markiert. '
                             'Bitte rechtzeitig mit dem Generalunternehmer klären.').classes('text-sm')
                    ui.button('Liste für GU', icon='download', on_click=_gw_csv).props('unelevated color=primary no-caps dense')
            hv = sorted(store.faellige_hv_erinnerungen(), key=lambda t: t['last_hv_action'] or t['created'])
            with ui.row().classes('w-full items-center q-mt-md'):
                ui.label('Keine Antwort der Hausverwaltung').classes('text-h6 text-weight-bold')
                ui.space()
                if hv:
                    ui.button(f'Nachfrage zu allen {len(hv)} an die HV', icon='send', on_click=lambda: hv_dialog(hv, p, True)).props('unelevated color=primary no-caps')
            if not hv:
                leer('Nichts fällig.')
            with ui.element('div').classes('tickets'):
                for t in hv:
                    tage = int((jetzt() - (t['last_hv_action'] or t['created'])) // 86400)
                    with ui.element('div').classes(f'ticket {_warte_farbe(tage)}'):
                        ui.label(store.raum_icon(t['room'])).classes('ticket-icon')
                        with ui.element('div').classes('ticket-main'):
                            ui.label(f'{ort_text(t)} · {store.melder(t)["name"]}').classes('ticket-ort')
                            ui.link(t['title'], f'/meldung/{t["id"]}').classes('ticket-titel')
                            ui.label(f'{t["id"]}{" · HV " + t["hv_nr"] if t["hv_nr"] else ""}').classes('ticket-meta')
                        with ui.element('div').classes('ticket-pills'):
                            ui.label(f'seit {tage} Tagen nichts gehört').classes('pill ' + _warte_farbe(tage).replace('-rand', '').replace('ok', 's-erledigt'))
                            ui.button('Nachfragen', on_click=lambda x=t: hv_dialog([x], p, True)).props('unelevated no-caps dense').classes('knopf q-px-md')
                            with ui.button(icon='more_vert').props('flat round dense'):
                                with ui.menu():
                                    for n in (3, 7, 14):
                                        ui.menu_item(f'In {tage_text(n)} wieder', on_click=lambda x=t, n=n: store.hv_erinnerung_spaeter(x, n, p))
                                    ui.menu_item('Pausieren', on_click=lambda x=t: store.hv_erinnerung_pausieren(x, True, p))
            weitere = sorted(store.faellige_weitere(), key=lambda f: f['at'])
            ui.label('Keine Antwort von weiteren Personen').classes('text-h6 text-weight-bold q-mt-lg')
            if not weitere:
                leer('Nichts fällig.')
            with ui.element('div').classes('tickets'):
                for f in weitere:
                    tage = int((jetzt() - f['at']) // 86400)
                    with ui.element('div').classes(f'ticket {_warte_farbe(tage)}'):
                        ui.label(store.raum_icon(f['room'])).classes('ticket-icon')
                        with ui.element('div').classes('ticket-main'):
                            ui.label(f['recipient']).classes('ticket-ort')
                            ui.link(f['title'], f'/meldung/{f["ticket_id"]}').classes('ticket-titel')
                            ui.label(f'{f["ticket_id"]} · gefragt am {datum(f["at"])}').classes('ticket-meta')
                        with ui.element('div').classes('ticket-pills'):
                            ui.button('Antwort ist da', on_click=lambda fid=f['id']: store.followup_erledigt(fid, p)).props('unelevated no-caps dense').classes('knopf q-px-md')
                            ui.button('+7 Tage', on_click=lambda fid=f['id']: store.followup_spaeter(fid, 7)).props('flat no-caps dense')
        inhalt()
        live(inhalt.refresh)


ROLLE = {'coordination': 'Koordination', 'delegate': 'Delegiert'}
RAUM_QUELLE = {'manual': 'von Hand', 'org': 'aus der API', 'config': 'ROOM_GROUPS', 'auto': 'automatisch', '': ''}


def _hauptperson(ks: dict) -> dict | None:
    """Ansprechperson einer Gruppe, ohne Rücksicht auf die Vertretung: von Hand gesetzt, sonst Koordination, sonst Delegierte."""
    if ks['person_id']:
        return store.person(ks['person_id'])
    for rolle in ('coordination', 'delegate'):
        x = next((x for x in ks['rollen'] if x['role'] == rolle), None)
        if x:
            return store.person(x['person_id'])
    return None


def _person(name: str, zusatz: str = '', klasse: str = '') -> None:
    with ui.row().classes('person-zeile items-center no-wrap gap-2'):
        ui.label(initialen(name)).classes('avatar')
        with ui.column().classes('gap-0'):
            ui.label(name)
            if zusatz:
                ui.label(zusatz).classes(f'text-xs {klasse or "text-muted"}')


def _info_dialog(host: ui.element, neu) -> None:
    stand = store.kv_get('org_stand') or {}
    quelle = 'aus der Organisations-API' if settings.org_api_url else 'ohne Organisations-API (ORG_API_URL fehlt)'
    host.clear()
    with host, ui.dialog() as d, ui.card().classes('raum-dialog'):
        ui.label('Wie die Zuständigkeit entsteht').classes('dlg-titel')
        ui.label(f'Gruppen und Mitglieder {quelle}' + (f', zuletzt abgeglichen {zeit(stand["zeit"])}: {stand["mitglieder"]} Mitglieder, '
                                                       f'{stand["gruppen"]} Gruppen.' if stand.get('zeit') else '.'))
        if stand.get('raum_api'):
            ui.label(f'Räume aus der API: {stand.get("gemeinschaftsraeume", 0)} Gemeinschaftsräume, {stand.get("tops", 0)} Tops mit ihren Bewohner*innen.')
        ui.label('Zuständig ist, in dieser Reihenfolge').classes('dlg-label')
        with ui.element('ol').classes('dlg-liste'):
            for x in ('von Hand gesetzt (✏️ Bearbeiten),', 'die Gruppen, die den Raum auf ihrer Seite nennen (API),', 'ROOM_GROUPS,',
                      'automatisch, wenn der Gruppenname den Raum enthält.'):
                with ui.element('li'):
                    ui.label(x)
        ui.label('Bei mehreren Gruppen ist die erste maßgeblich für Ansprechperson und HV-Emails; informiert werden alle.')
        ui.label('Ansprechperson einer Gruppe ist ihre Koordination, sonst Delegierte, außer sie wird von Hand gesetzt. '
                 'Ist die Vertretung aktiv, bekommt sie die Nachrichten statt der Ansprechperson.').classes('q-mt-sm')
        with ui.row().classes('w-full justify-end q-mt-md gap-2'):
            if settings.org_api_url:
                ui.button('Jetzt abgleichen', icon='sync', on_click=lambda: (d.close(), _abgleichen(), neu())).props('outline no-caps')
            ui.button('Schließen', on_click=d.close).props('unelevated color=primary no-caps')
    d.open()


def _abgleichen() -> None:
    try:
        r = org.synchronisieren()
        ui.notify(f'Abgeglichen: {r}', type='positive')
    except Exception as fehler:  # noqa: BLE001
        ui.notify(f'Abgleich fehlgeschlagen: {fehler}', type='negative')


def _team_dialog(r: dict, host: ui.element) -> None:
    host.clear()
    with host, ui.dialog() as d, ui.card().classes('raum-dialog'):
        ui.label(f'{r["icon"]} {r["label"] or r["name"]}: Team').classes('dlg-titel')
        gs = store.raum_gruppen(r['name'])
        if not gs:
            ui.label('Für diesen Raum ist keine Gruppe zuständig.').classes('text-muted')
        for g in gs:
            ks = store.kontakt_stand(g)
            ui.label(f'👥 {g} ({len(ks["rollen"])})').classes('dlg-gruppe')
            if not ks['rollen']:
                ui.label('Keine Mitglieder eingetragen.').classes('text-muted')
            with ui.element('div').classes('team-liste'):
                for x in ks['rollen']:
                    p = store.person(x['person_id']) or {}
                    _person(x['name'], ' · '.join(v for v in [ROLLE.get(x['role'], ''), f'Top {p["top"]}' if p.get('top') else ''] if v))
        with ui.row().classes('w-full justify-end q-mt-md'):
            ui.button('Schließen', on_click=d.close).props('unelevated color=primary no-caps')
    d.open()


def _bearbeiten_dialog(r: dict, host: ui.element, neu) -> None:
    """Gruppe des Raums, Ansprechperson und Vertretung der Gruppe; zeigt alle Räume, für die das mitgilt."""
    gruppen = {g['name']: g['name'] for g in store.gruppen()}
    leute = {x['id']: x['name'] for x in store.mitglieder()}
    w: dict = {'gruppe': r['group_name'] or ''}
    felder: dict = {}
    host.clear()  # Fenster liegen außerhalb der Liste: ein Neuaufbau der Liste schließt sie nicht
    with host, ui.dialog() as d, ui.card().classes('raum-dialog'):
        ui.label(f'{r["icon"]} {r["label"] or r["name"]}').classes('dlg-titel')
        ui.label(r['area'] or 'Sonstige Orte').classes('text-muted')
        ui.label('Zuständige Gruppe').classes('dlg-label')
        ui.select({'': '– keine (automatisch zuordnen) –', **gruppen}, value=w['gruppe'], with_input=True,
                  on_change=lambda e: (w.update(gruppe=e.value or ''), kontakt.refresh())).props('outlined dense options-dense').classes('w-full')

        @ui.refreshable
        def kontakt():
            felder.clear()
            g = w['gruppe']
            if not g:
                ui.label('Ohne Gruppe gibt es keine Ansprechperson. Beim nächsten Abgleich ordnet die API den Raum wieder zu.').classes('text-muted q-mt-md')
                return
            ks = store.kontakt_stand(g)
            # Mitglieder der Gruppe zuerst, dann alle anderen aus dem Haus
            mitglieder = {x['person_id']: f'{x["name"]} ({ROLLE.get(x["role"], "Mitglied")})' for x in ks['rollen']}
            auswahl = {**mitglieder, **{k: v for k, v in leute.items() if k not in mitglieder}}
            aus_rollen = _hauptperson({**ks, 'person_id': None})
            ui.label('Ansprechperson').classes('dlg-label')
            felder['haupt'] = ui.select({'': f'– aus den Rollen{": " + aus_rollen["name"] if aus_rollen else ""} –', **auswahl}, value=ks['person_id'] or '',
                                        with_input=True).props('outlined dense options-dense').classes('w-full')
            ui.label('Vertretung').classes('dlg-label')
            felder['vertretung'] = ui.select({'': '– keine –', **auswahl}, value=ks['deputy_id'] or '', with_input=True
                                             ).props('outlined dense options-dense').classes('w-full')
            felder['aktiv'] = ui.switch('Vertretung aktiv: Sie bekommt die Nachrichten statt der Ansprechperson', value=ks['deputy_active']).classes('q-mt-sm')
            andere = [x for x in store.raeume() if x['name'] != r['name'] and g in store.raum_gruppen(x['name'])]
            ui.label(f'Räume der Gruppe {g}').classes('dlg-label')
            with ui.row().classes('gap-2'):
                ui.label(f'{r["icon"]} {r["label"] or r["name"]}').classes('raum-chip dieser')
                for x in andere:
                    ui.label(f'{x["icon"]} {x["label"] or x["name"]}').classes('raum-chip')
            ui.label('Ansprechperson und Vertretung gelten für die ganze Gruppe, also für alle diese Räume.').classes('text-xs text-muted q-mt-xs')
        kontakt()

        def speichern():
            g = w['gruppe']
            if felder and felder['haupt'].value and felder['haupt'].value == felder['vertretung'].value:
                ui.notify('Ansprechperson und Vertretung sind dieselbe Person.', type='warning')
                return
            if g != (r['group_name'] or ''):
                store.raum_gruppe_setzen(r['name'], g or None)
            if g and felder:
                store.kontakt_setzen(g, felder['haupt'].value or None, felder['vertretung'].value or None, felder['aktiv'].value)
            d.close()
            ui.notify('Gespeichert.', type='positive')
            neu()
        with ui.row().classes('w-full justify-end q-mt-lg gap-2'):
            ui.button('Abbrechen', on_click=d.close).props('flat no-caps')
            ui.button('Speichern', on_click=speichern).props('unelevated color=primary no-caps')
    d.open()


def _raum_zeile(r: dict, host: ui.element, neu) -> None:
    with ui.element('div').classes('raum-zeile'):
        ui.label(f'{r["icon"]} {r["label"] or r["name"]}').classes('z-name')
        if r['kind'] == 'top':
            ui.label('Wohnung: Ansprechperson ist, wer meldet').classes('text-muted z-breit')
            return
        gs = store.raum_gruppen(r['name'])
        ks = store.kontakt_stand(gs[0]) if gs else None
        with ui.element('div'):
            ui.label('Zuständige Gruppe').classes('z-k')
            ui.label(gs[0] if gs else '– keine –').classes('' if gs else 'text-muted')
            info = ' · '.join(v for v in [RAUM_QUELLE.get(r['group_source'] or '', ''), f'auch {", ".join(gs[1:])}' if gs[1:] else ''] if v)
            if info:
                ui.label(info).classes('text-xs text-muted')
        haupt = _hauptperson(ks) if ks else None
        vertretung = store.person(ks['deputy_id']) if ks and ks['deputy_id'] else None
        vertritt = bool(vertretung and ks['deputy_active'])
        with ui.element('div'):
            ui.label('Ansprechperson').classes('z-k')
            if haupt:
                _person(haupt['name'], 'wird gerade vertreten' if vertritt else ('von Hand' if ks['person_id'] else 'aus den Rollen'))
            else:
                ui.label('–').classes('text-muted')
        with ui.element('div'):
            ui.label('Vertretung').classes('z-k')
            if vertretung:
                _person(vertretung['name'], 'vertritt gerade' if vertritt else '', 'text-weight-bold vertritt' if vertritt else '')
            else:
                ui.label('–').classes('text-muted')
        team = {x['person_id'] for g in gs for x in store.kontakt_stand(g)['rollen']}
        b = ui.button(f'Team ({len(team)})', icon='groups', on_click=lambda: _team_dialog(r, host)).props('flat no-caps dense').classes('z-team')
        if not gs:
            b.disable()
        ui.button(icon='edit', on_click=lambda: _bearbeiten_dialog(r, host, neu)).props('flat round dense').classes('z-bearbeiten').tooltip('Bearbeiten')


@ui.page('/hm/raeume')
def raeume(request: Request):
    with seite(request, 'Räume & Zuständigkeit', nur_hm=True) as p:
        if not p:
            return
        with ui.row().classes('items-center no-wrap gap-2'):
            titel('Räume und Zuständigkeit')
            ui.button(icon='info_outline', on_click=lambda: _info_dialog(host, inhalt.refresh)).props('flat round color=primary').classes('info-knopf').tooltip('Wie die Zuständigkeit entsteht')
        host = ui.element('div')
        ui.label('Wer für welchen Gemeinschaftsraum zuständig ist. Ansprechperson oder aktive Vertretung bekommen die Meldungen zu ihren Räumen.').classes('sub')

        @ui.refreshable
        def inhalt():
            bereiche: dict[str, list] = {}
            for r in store.raeume():
                bereiche.setdefault(r['area'] or 'Sonstige Orte', []).append(r)
            if not bereiche:
                leer('Noch keine Räume: Sie kommen aus der Organisations-API oder werden unten von Hand angelegt.')
            for bereich, rs in bereiche.items():
                with ui.element('section').classes('raum-bereich'):
                    with ui.element('div').classes('raum-kopf'):
                        ui.label(bereich).classes('raum-bereich-name')
                        for k in ('Zuständige Gruppe', 'Ansprechperson', 'Vertretung', 'Team', ''):
                            ui.label(k)
                    for r in rs:
                        _raum_zeile(r, host, inhalt.refresh)
            ts = store.tops()
            if ts:
                with ui.expansion(f'Tops und Bewohner*innen ({len(ts)})', icon='home').classes('w-full q-mt-md'):
                    ui.label('Aus der Organisations-API. Wer in einem Top wohnt, sieht die Meldungen aus dieser Wohnung.').classes('text-xs text-muted')
                    with ui.grid(columns='auto auto 1fr').classes('gap-x-4 gap-y-1 text-sm'):
                        for t in ts:
                            ui.label(t['label'] or f'Top {t["name"]}').classes('text-weight-medium')
                            ui.label(org.stockwerk(t['floor'])).classes('text-muted')
                            ui.label(', '.join(t['bewohner']) or '–')
            with ui.expansion('Raum hinzufügen', icon='add').classes('w-full q-mt-md'):
                with ui.row().classes('items-center gap-2'):
                    name = ui.input('Name').props('outlined dense')
                    icon = ui.input('Symbol', value='📍').props('outlined dense').style('width: 80px')
                    bereich = ui.input('Bereich', value='Sonstige Orte').props('outlined dense')
                    ui.button('Anlegen', on_click=lambda: (store.raum_anlegen(name.value, icon.value, bereich.value), inhalt.refresh()) if (name.value or '').strip() else None
                              ).props('unelevated color=primary no-caps')
        inhalt()


@ui.page('/hm/versand')
def versand(request: Request):
    with seite(request, 'Versand', nur_hm=True) as p:
        if not p:
            return
        titel('Versand')
        wege = [x for x, an in [('Email (SMTP)', settings.smtp_enabled), ('Email-Eingang (IMAP)', settings.imap_enabled), ('Matrix', settings.matrix_enabled)] if an]
        ui.label(f'Eingerichtet: {", ".join(wege) or "nichts – Nachrichten werden nur gespeichert"}.').classes('text-muted text-sm')
        if ki.aktiv():
            n = ki.nutzung()
            tokens = f'{n["monat"]["ein"] + n["monat"]["aus"]:,}'.replace(',', '.')
            ui.label(f'✨ KI ({settings.llm_model}): heute {n["heute"]["n"]} von höchstens {n["limit"]} Anfragen, '
                     f'diesen Monat {n["monat"]["n"]} ({n["monat"]["n"] - n["monat"]["ok"]} ohne Antwort), {tokens} Tokens. '
                     'Die Kosten stehen im Konto beim Anbieter.'
                     ).classes('text-muted text-sm').mark('ki-nutzung')

        @ui.refreshable
        def inhalt():
            rows = store.get_db().q('SELECT o.*, d.subject, d.recipient, d.kind FROM outbox o JOIN documents d ON d.id=o.document_id ORDER BY o.id DESC LIMIT 200')
            if not rows:
                leer('Noch nichts versendet.')
            for r in rows:
                with ui.row().classes('w-full items-center no-wrap text-sm q-py-xs').style('border-bottom: 1px solid var(--line-soft)'):
                    ui.icon({'gesendet': 'check_circle', 'fehler': 'error', 'offen': 'schedule', 'nur_gespeichert': 'save'}.get(r['status'], 'help')
                            ).style('color: var(--icon)' if r['status'] != 'fehler' else 'color: var(--err)')
                    with ui.column().classes('gap-0 col'):
                        ui.link(f'{"✉️" if r["kind"] == "email" else "🔔" if r["kind"] == "push" else "💬"} {r["subject"]}', '#').on('click.prevent', lambda did=r['document_id']: dokument_dialog(did))
                        ui.label(f'an {r["recipient"]} · {zeit(r["created"])} · {r["status"]}{": " + r["error"] if r["error"] else ""}'
                                 f'{" · nicht vor " + zeit(r["not_before"]) if r["not_before"] and r["status"] == "offen" else ""}').classes('text-xs text-muted')
                    if r['status'] == 'fehler':
                        ui.button('Nochmal', on_click=lambda oid=r['id']: (store.get_db().x("UPDATE outbox SET status='offen', tries=0 WHERE id=?", (oid,)), store.bump())
                                  ).props('flat dense no-caps')
        inhalt()
        live(inhalt.refresh)


# ---------- „Habe alles kontrolliert“: welche Haushalte noch nicht bestätigt haben ----------
def _erreichbar(b: dict) -> str:
    return ' und '.join(x for x in ['Matrix' if b.get('matrix') else '', 'Email' if b.get('email') else ''] if x)


def erinnern_dialog(hs: list[dict], p: dict) -> None:
    """Erinnerung an alle Bewohner*innen der gewählten Haushalte, über Matrix und Email (Text bearbeitbar)."""
    leute = [b for h in hs for b in h['bewohner']]
    ohne = [f'{b["name"]} (Top {h["top"]})' for h in hs for b in h['bewohner'] if not _erreichbar(b)]
    leer_ = [h['label'] for h in hs if not h['bewohner']]
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('width: 640px; max-width: 100%'):
        ui.label(f'{len(hs)} {"Haushalt" if len(hs) == 1 else "Haushalte"} erinnern').classes('text-h6')
        ui.label(f'Geht an {len(leute)} {"Person" if len(leute) == 1 else "Personen"}, über Matrix und Email (je nachdem, was eingetragen ist).').classes('hint')
        if ohne:
            ui.label(f'⚠️ Ohne Matrix und Email, bekommen nichts: {", ".join(ohne)}').classes('hint text-negative')
        if leer_:
            ui.label(f'⚠️ Niemand eingetragen: {", ".join(leer_)}').classes('hint text-negative')
        ui.label('Platzhalter: {Vorname}, {Top}').classes('text-xs text-muted')
        betreff = ui.input('Betreff', value=texts.HAUSHALT_BETREFF).props('outlined dense').classes('w-full')
        text = ui.textarea('Text', value=texts.haushalt_erinnerung()).props('outlined autogrow').classes('w-full')

        def senden() -> None:
            n = store.haushalte_erinnern([h['top'] for h in hs], betreff.value or texts.HAUSHALT_BETREFF, text.value, p)
            ui.notify(f'{n} {"Erinnerung" if n == 1 else "Erinnerungen"} in den Versand gelegt.', type='positive')
            dlg.close()
        with ui.row().classes('q-mt-sm'):
            ui.button('Erinnerung senden', icon='send', on_click=senden).props('unelevated rounded color=primary no-caps').set_enabled(bool(leute))
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
    dlg.open()


@ui.page('/hm/haushalte')
def haushalte_seite(request: Request):
    with seite(request, 'Haushalte', nur_hm=True) as p:
        if not p:
            return

        @ui.refreshable
        def inhalt():
            hs = store.haushalte()
            offen = [h for h in hs if not h['bestaetigt']]
            fertig = [h for h in hs if h['bestaetigt']]
            titel('Haushalte', 'Jeder Haushalt bestätigt einmal unter „Meine Meldungen“ mit „Habe alles kontrolliert“, dass seine Meldungen stimmen '
                  'und nichts fehlt. Eine Person pro Top genügt.')
            if not hs:
                leer('Noch keine Haushalte bekannt. Sie kommen aus der Organisations-API (Tops) oder aus den Konten.')
                return
            with ui.element('div').classes('hh-stand'):
                with ui.column().classes('gap-1 col'):
                    ui.label(f'{len(fertig)} von {len(hs)} Haushalten haben bestätigt').classes('hh-stand-titel')
                    with ui.element('div').classes('hh-balken'):
                        ui.element('div').style(f'width: {round(100 * len(fertig) / len(hs))}%')
                if offen:
                    ui.button(f'Alle {len(offen)} erinnern', icon='notifications', on_click=lambda: erinnern_dialog(offen, p)
                              ).props('unelevated rounded no-caps color=primary size=lg')
            if offen:
                ui.label(f'Noch nicht bestätigt ({len(offen)})').classes('hh-ueberschrift')
                with ui.column().classes('w-full gap-2'):
                    for h in offen:
                        with ui.element('div').classes('hh-zeile'):
                            ui.label(h['label']).classes('hh-top')
                            with ui.column().classes('gap-0 col min-w-0'):
                                if h['bewohner']:
                                    ui.label(', '.join(f'{b["name"]}' + ('' if _erreichbar(b) else ' ⚠️') for b in h['bewohner'])).classes('hh-namen')
                                else:
                                    ui.label('Niemand eingetragen').classes('hh-namen text-muted')
                                ui.label(' · '.join(x for x in [f'{h["meldungen"]} {"Meldung" if h["meldungen"] == 1 else "Meldungen"}',
                                                                f'zuletzt erinnert am {datum(h["reminded_at"])}' if h['reminded_at'] else 'noch nicht erinnert'] if x)
                                         ).classes('hint')
                            ui.button('Erinnern', icon='notifications', on_click=lambda h=h: erinnern_dialog([h], p)
                                      ).props('outline rounded no-caps color=primary dense').classes('q-px-md')
            else:
                with ui.column().classes('w-full items-center q-py-lg'):
                    ui.label('🎉').classes('text-h3')
                    leer('Alle Haushalte haben bestätigt.')
            if fertig:
                with ui.element('details').classes('gruppe q-mt-md'):
                    with ui.element('summary'):
                        ui.label('Bestätigt')
                        ui.label(str(len(fertig))).classes('count')
                    for h in fertig:
                        wer = store.person(h['confirmed_by']) if h['confirmed_by'] else None
                        with ui.row().classes('w-full items-center no-wrap text-sm q-py-xs'):
                            ui.label('✅')
                            ui.label(h['label']).classes('text-weight-bold')
                            ui.label(f'{"von " + wer["name"] + " " if wer else ""}am {datum(h["confirmed_at"])}').classes('col ellipsis')
        inhalt()
        live(inhalt.refresh)
