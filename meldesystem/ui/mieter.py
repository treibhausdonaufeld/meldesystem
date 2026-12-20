"""Seiten für alle im Haus: eigene Meldungen, neue Meldung, mein Bereich (für Ansprechpersonen von Räumen)."""
from contextlib import contextmanager
from typing import Callable

from fastapi import Request
from fastapi.responses import RedirectResponse
from nicegui import ui

from .. import store
from ..config import settings
from ..domain import DRINGLICHKEIT, KONTAKT, NUR_MELDEN, NUR_MELDEN_TEXT, STATUS, datum, kb
from .abgleich import melden_mit_abgleich
from .layout import abschluss_bestaetigen, dringlichkeit_chip, gw_chip, konfetti, leer, live, pill, seite, stand_chip, titel


def ort_text(t: dict) -> str:
    return t['room'] + (f' Top {t["top"]}' if store.ist_top_ort(t['room']) and t['top'] else '')


def ticket_karte(t: dict, hm: bool = False, auswahl: dict | None = None, anhaenge: dict | None = None,
                 stand_aendern: Callable[[dict, str], None] | None = None) -> None:
    """Karte wie im Prototyp: farbiger Rand nach Dringlichkeit, Marke NEU oder „Wieder geöffnet“, Symbol, „Ort · Name“,
    Pillen für Dringlichkeit und Stand."""
    fertig = t['status'] == 'erledigt'
    wieder = hm and store.wieder_geoeffnet(t)
    neu = hm and not wieder and store.ist_neu(t)
    gewaehlt = auswahl is not None and t['id'] in auswahl['ids']
    n_anh = (anhaenge or {}).get(t['id'], 0)
    klassen = f'ticket d{t["urgency"]}-rand' + (' fertig' if fertig else '') + (' gewaehlt' if gewaehlt else '')
    with ui.element('div').classes(klassen).props('tabindex=0 role=link').on('click', lambda: ui.navigate.to(f'/meldung/{t["id"]}')) \
            .on('keydown.enter', lambda: ui.navigate.to(f'/meldung/{t["id"]}')):
        if neu:
            ui.label('NEU').classes('neu-marke')
        if wieder:
            ui.label('↺ Wieder geöffnet').classes('neu-marke wieder')
        if hm and store.frisch_abgeschlossen(t):
            ui.label('✓ Von MelderIn abgeschlossen').classes('fertig-marke')
        if auswahl is not None:
            def umschalten(e, tid=t['id']):
                (auswahl['ids'].add if e.value else auswahl['ids'].discard)(tid)
                auswahl['neu']()
            ui.checkbox(value=gewaehlt, on_change=umschalten).on('click.stop', lambda: None).props('dense size=lg').classes('no-print')
        ui.label(store.raum_icon(t['room'])).classes('ticket-icon')
        with ui.element('div').classes('ticket-main'):
            ui.label(f'{ort_text(t)} · {store.melder(t)["name"]}').classes('ticket-ort')
            ui.label(t['title']).classes('ticket-titel')
            ui.label(' · '.join(x for x in [t['id'], datum(t['created']), f'📎 {n_anh}' if n_anh else '', f'HV {t["hv_nr"]}' if hm and t['hv_nr'] else '',
                                            '🛡️ GU' if hm and t.get('warranty') else ''] if x)).classes('ticket-meta')
        with ui.element('div').classes('ticket-pills'):
            if not fertig:
                dringlichkeit_chip(t['urgency'])
            if t.get('warranty') and not hm:
                gw_chip()
            if stand_aendern:
                with pill(f'{STATUS[t["status"]]} ▾', f's-{t["status"]} klickbar').on('click.stop', lambda: None).props('title="Stand ändern"'):
                    with ui.menu():
                        for k, v in STATUS.items():
                            if k != t['status']:
                                ui.menu_item(v, on_click=lambda k=k: stand_aendern(t, k))
            else:
                stand_chip(t['status'])


def tickets(ts: list[dict], **kw) -> None:
    anh = store.anhang_zahlen()
    with ui.element('div').classes('tickets'):
        for t in ts:
            ticket_karte(t, anhaenge=anh, **kw)


def nachfrage_karte(t: dict, p: dict) -> None:
    with ui.column().classes('karte ask gap-2 q-mb-md'):
        ui.label(f'Ist das Problem gelöst? {t["title"]}').classes('karte-titel')
        ui.label(f'{t["id"]} · gemeldet am {datum(t["created"])}. Wir fragen alle zwei Wochen nach, bis die Meldung abgeschlossen ist.').classes('hint')
        notiz = ui.input('Kurze Notiz (freiwillig)').props('dense outlined').classes('w-full')

        def abschliessen(_: str = '') -> None:
            store.nachfrage_beantworten(t, p, True, notiz.value or '')
            konfetti()
            ui.notify('Danke! Die Meldung ist abgeschlossen.', type='positive')
        with ui.row():
            ui.button('Ja, gelöst', icon='check', on_click=lambda: abschluss_bestaetigen([t], abschliessen) if store.abschluss_informiert_hv(t) else abschliessen()).props('unelevated color=positive no-caps')
            ui.button('Nein, noch offen', on_click=lambda: (store.nachfrage_beantworten(t, p, False, notiz.value), ui.notify('Danke, wir fragen in 2 Wochen wieder.'))
                      ).props('unelevated no-caps').classes('knopf')


def kontrolle_karte(p: dict, nach, hat_meldungen: bool = True) -> None:
    """„Habe alles kontrolliert“: Jeder Haushalt bestätigt einmal, dass seine Meldungen stimmen und nichts fehlt.
    Es zählt eine Bestätigung pro Top; danach verschwindet die Karte für alle im Haushalt."""
    top = store.haushalt_von(p)
    if not top or store.haushalt_bestaetigt(top):
        return

    def bestaetigen() -> None:
        with ui.dialog() as d, ui.card().classes('bestaetigen-fenster items-center'):
            ui.label('Bist Du sicher?').classes('bf-titel')
            ui.label(f'Damit bestätigst Du für Top {top}, dass alle Meldungen stimmen und nichts fehlt.' if hat_meldungen
                     else f'Damit bestätigst Du für Top {top}, dass bei Euch nichts zu melden ist.').classes('bf-text')

            def ja() -> None:
                store.haushalt_bestaetigen(p)
                d.close()
                konfetti()
                ui.notify(f'Danke! Top {top} ist bestätigt.', type='positive')
                nach()
            with ui.row().classes('gap-3 justify-center q-mt-md'):
                ui.button('Ja', on_click=ja).props('unelevated rounded no-caps color=positive size=lg').classes('pille-ja')
                ui.button('Abbrechen', on_click=d.close).props('unelevated rounded no-caps size=lg').classes('knopf')
        d.open()
    with ui.element('div').classes('kontrolle-karte'):
        ui.label(f'Stimmt alles? Fehlt nichts? Bitte schau die Meldungen von Top {top} durch und bestätige es dann einmal für Euren Haushalt.'
                 if hat_meldungen else f'Ist in Top {top} nichts kaputt oder fehlt eine Meldung? Wenn alles passt, bestätige es bitte einmal für Euren Haushalt.'
                 ).classes('kk-text')
        ui.button('✓ Habe alles kontrolliert', on_click=bestaetigen).props('unelevated rounded no-caps color=positive size=lg').classes('kontrolle-pille')


@ui.page('/meine')
def meine_meldungen(request: Request):
    with seite(request, 'Meine Meldungen') as p:
        if not p:
            return

        @ui.refreshable
        def inhalt():
            ts = store.meldungen_von(p)
            # „Habe alles kontrolliert“ steht oben neben der Überschrift (Wunsch Christian 20.12.2026)
            with ui.element('div').classes('meine-kopf'):
                with ui.column().classes('meine-kopf-titel gap-0'):
                    titel('Meine Meldungen', f'Meldungen von Dir und aus Top {p["top"]}'
                          f'{", und wo Du als zusätzliche Kontaktperson angegeben bist" if any(store.ist_zusatz(t, p["id"]) for t in ts) else ""}'
                          f'{", und wo Du als Ansprechperson eingetragen bist" if any(store.ist_ansprech_person(t, p["id"]) for t in ts) else ""}.'
                          if p.get('top') else 'Alles, was Du gemeldet hast, mit dem aktuellen Stand.')
                kontrolle_karte(p, inhalt.refresh, bool(ts))
            for t in store.faellige_nachfragen(p):
                nachfrage_karte(t, p)
            offen = [t for t in ts if t['status'] != 'erledigt']
            fertig = [t for t in ts if t['status'] == 'erledigt']
            if not ts:
                with ui.column().classes('w-full items-center q-py-xl'):
                    ui.label('📭').classes('text-h3')
                    leer('Du hast noch nichts gemeldet.')
                    ui.button('+ Neue Meldung', on_click=lambda: ui.navigate.to('/neu')).props('unelevated color=primary no-caps size=lg')
            tickets(offen)
            if fertig:
                with ui.element('details').classes('gruppe q-mt-md'):
                    with ui.element('summary'):
                        ui.label('Abgeschlossen')
                        ui.label(str(len(fertig))).classes('count')
                    tickets(fertig)
        inhalt()
        live(inhalt.refresh)


def zusatz_auswahl(melder_id: str, wert: list[str]) -> ui.select:
    """Zusätzliche Kontaktpersonen aus der Kontaktliste: werden informiert, bekommen alle Nachrichten mit, sehen die Meldung."""
    leute = {x['id']: x['name'] + (f' · Top {x["top"]}' if x['top'] else '') for x in store.mitglieder() if x['id'] != melder_id}
    ui.label('Zusätzliche Kontaktperson informieren').classes('feld-label')
    ui.label('Optional; bekommt alle Nachrichten zur Meldung und sieht sie unter „Meine Meldungen“. Mehrere möglich.').classes('hint')
    return ui.select(leute, value=[x for x in wert if x in leute], multiple=True, with_input=True, label='Person aus der Kontaktliste wählen …'
                     ).props('outlined dense use-chips').classes('w-full')


def ort_auswahl(aktuell: str | None = None) -> dict[str, str]:
    """Orte zur Auswahl. Steht der Ort einer Meldung nicht (mehr) in der Raumliste (Listen-Import, Raum umbenannt oder gelöscht),
    bleibt er trotzdem wählbar; sonst bricht das Auswahlfeld mit „Invalid value“ ab."""
    wahl = {r['name']: f'{r["icon"]} {r["name"]}' + (f' · {r["area"]}' if r['kind'] == 'common' else '') for r in store.raeume()}
    if aktuell and aktuell not in wahl:
        wahl[aktuell] = f'{store.raum_icon(aktuell)} {aktuell}'
    return wahl


EINSPRECHEN = """
const R = window.SpeechRecognition || window.webkitSpeechRecognition;
const ta = document.querySelector('#%s textarea');
if (!R || !ta) return false;
const r = new R(); r.lang = 'de-AT'; r.interimResults = false;
r.onresult = e => { const s = Array.from(e.results).map(x => x[0].transcript).join(' ');
  ta.value = (ta.value ? ta.value.trimEnd() + ' ' : '') + s; ta.dispatchEvent(new Event('input', {bubbles: true})); };
r.start(); return true;
"""


def einsprechen_knopf(feld: ui.textarea) -> None:
    """Diktieren über die Spracherkennung des Browsers (Web Speech API); der Text landet im Feld und bleibt bearbeitbar."""
    async def los():
        ok = await ui.run_javascript(EINSPRECHEN % feld.html_id)
        ui.notify('Sprich jetzt, der Text erscheint gleich im Feld.' if ok else 'Dein Browser kann leider keine Sprache erkennen.', type='info' if ok else 'warning')
    ui.button('🎤 Einsprechen', on_click=los).props('no-caps unelevated dense').classes('knopf q-px-md')


def dringlichkeit_wahl(wert: int, gesperrt: bool = False) -> dict:
    """Dringlichkeit als große Auswahlkarten."""
    stand = {'v': wert}

    @ui.refreshable
    def karten():
        for n, d in DRINGLICHKEIT.items():
            with ui.element('div').classes(f'wahlkarte dk d{n}-rand' + (' on' if stand['v'] == n else '')).props('role=radio tabindex=0') \
                    .on('click', lambda n=n: (stand.update(v=n), karten.refresh()) if not gesperrt else None):
                ui.element('span').classes('punkt')
                with ui.column().classes('gap-0'):
                    ui.label(f'{n}. {d["lang"]}').classes('text-weight-bold')
                    ui.label(d['bsp']).classes('hint')
    with ui.column().classes('w-full gap-2'):
        karten()
    return stand


def kontakt_wahl(wert: list[str], ort: ui.select | None = None) -> dict:
    """Kontaktwege als Pillen. Mit ort: außerhalb der Wohnung (nicht Wohnung und Balkon) gibt es zusätzlich „Gar nicht, nur melden“;
    das schließt Matrix und Email aus. Wechselt der Ort zurück in die Wohnung, gilt wieder die Vorgabe."""
    stand = {'v': list(wert)}
    vorgabe = [k for k in wert if k in KONTAKT] or ['email']

    def nur_melden_moeglich() -> bool:
        return ort is not None and not store.ist_top_ort(ort.value or '')

    @ui.refreshable
    def chips():
        if NUR_MELDEN in stand['v'] and not nur_melden_moeglich():
            stand['v'] = list(vorgabe)
        wahl = {**KONTAKT, **({NUR_MELDEN: NUR_MELDEN_TEXT} if nur_melden_moeglich() else {})}
        with ui.row().classes('gap-2'):
            for k, v in wahl.items():
                def kippen(k=k):
                    if k == NUR_MELDEN:
                        stand['v'] = [] if NUR_MELDEN in stand['v'] else [NUR_MELDEN]
                    else:
                        rest = [x for x in stand['v'] if x != NUR_MELDEN]
                        stand['v'] = [x for x in rest if x != k] if k in rest else [*rest, k]
                    chips.refresh()
                ui.label(('✓ ' if k in stand['v'] else '') + v).classes('chip' + (' on' if k in stand['v'] else '')).on('click', kippen)
        if NUR_MELDEN in stand['v']:
            ui.label('Du bekommst nur eine kurze Nachricht über Matrix, wenn die Meldung abgeschlossen ist.').classes('hint')
    with ui.column().classes('gap-1'):
        chips()
    if ort is not None:
        ort.on_value_change(lambda: chips.refresh())
    return stand


@contextmanager
def abschnitt(nr: int, ueberschrift: str, zusatz: str = ''):
    """Ein Abschnitt der Meldeseite in eigenem Rahmen, mit Nummer und Überschrift."""
    with ui.column().classes('abschnitt gap-2'):
        with ui.row().classes('abschnitt-kopf items-center gap-3 no-wrap'):
            ui.label(str(nr)).classes('abschnitt-nr')
            ui.label(ueberschrift).classes('abschnitt-titel')
            if zusatz:
                ui.label(zusatz).classes('hint')
        yield


def initialen(name: str) -> str:
    return ''.join(w[0] for w in name.split()[:2]).upper() or '?'


@ui.page('/neu')
def neue_meldung(request: Request):
    with seite(request, 'Neue Meldung') as p:
        if not p:
            return
        dateien: list[tuple[bytes, str, str]] = []
        with ui.column().classes('melden w-full gap-0'):
            ui.button('← Zurück zur Startseite', on_click=lambda: ui.navigate.to('/')).props('no-caps unelevated dense').classes('knopf q-px-md q-mb-md no-print')
            titel('Neue Meldung', 'Schaden oder Störung an die Hausmeisterei melden')
            with ui.row().classes('tipp no-wrap items-start gap-3 q-mb-lg'):
                ui.label('☝️').classes('tipp-zeichen')
                ui.html('<b>Bitte pro Schaden oder Mangel eine eigene Meldung erstellen</b> – das erleichtert uns die Zuordnung '
                        'und sorgt bestenfalls für eine schnellere Bearbeitung.', sanitize=False)
            with ui.element('div').classes('melde-raster'):
                with ui.column().classes('gap-4 min-w-0'):
                    with abschnitt(1, 'Wo ist es?'):
                        with ui.row().classes('w-full gap-3 no-wrap items-start'):
                            ort = ui.select(ort_auswahl(), label='Ort', value='Wohnung', with_input=True).props('outlined dense').classes('col')
                            with ui.element('div').classes('top-feld') as top_spalte:
                                alle_tops = {t['name']: t['label'] or f'Top {t["name"]}' for t in store.tops()}
                                if alle_tops:  # Tops aus der Organisations-API zur Auswahl, freie Eingabe bleibt möglich
                                    top = ui.select(alle_tops, label='Top', value=p.get('top') if p.get('top') in alle_tops else None, with_input=True,
                                                    new_value_mode='add-unique').props('outlined dense').classes('w-full')
                                else:
                                    top = ui.input(label='Top', value=p.get('top') or '').props('outlined dense').classes('w-full')
                        top_spalte.bind_visibility_from(ort, 'value', backward=lambda v: store.ist_top_ort(v or ''))
                        zust = ui.label('').classes('hint')

                        def zustaendig_zeigen():
                            gruppen = store.raum_gruppen(ort.value or '')
                            kontakte = store.raum_kontakte(ort.value or '')
                            zust.set_text(f'Zuständig: {", ".join(gruppen)}' + (f' · Ansprechperson {", ".join(k["name"] for _, k in kontakte)}' if kontakte else '')
                                          if gruppen else '')
                        ort.on_value_change(zustaendig_zeigen)
                        zustaendig_zeigen()
                        with ui.row().classes('melder-zeile items-center gap-2 no-wrap'):
                            ui.label(initialen(p['name'])).classes('avatar')
                            ui.label(f'Du meldest als {p["name"]}. Name und Top kommen von Deinem Konto.').classes('hint')
                    with abschnitt(2, 'Was ist das Problem?'):
                        ui.label('Kurzer Titel').classes('feld-label')
                        titel_feld = ui.input(placeholder='z. B. Heizung im Schlafzimmer bleibt kalt').props('outlined dense maxlength=120').classes('w-full')
                        ui.label('Beschreibung').classes('feld-label')
                        text = ui.textarea(placeholder='Was genau, seit wann, was hast Du schon versucht?').props('outlined autogrow').classes('w-full')
                        with ui.row().classes('w-full justify-end'):
                            einsprechen_knopf(text)
                        ui.label('Fotos oder Dateien').classes('feld-label')
                        liste = ui.row().classes('gap-1')

                        async def hochgeladen(e):
                            inhalt = await e.file.read()
                            dateien.append((inhalt, e.file.name, e.file.content_type or 'application/octet-stream'))
                            with liste:
                                ui.chip(f'{e.file.name} ({kb(len(inhalt))})', icon='attach_file').props('dense outline')
                        ui.upload(label='📷 Foto aufnehmen oder Datei wählen', multiple=True, auto_upload=True, on_upload=hochgeladen,
                                  max_file_size=settings.max_upload_mb * 1024 * 1024).props('flat accept="image/*,application/pdf,video/*"').classes('drop-up')
                with ui.column().classes('gap-4 min-w-0'):
                    with abschnitt(3, 'Wie dringend ist es?'):
                        dring = dringlichkeit_wahl(2)
                    with abschnitt(4, 'Wie möchtest Du kontaktiert werden?'):
                        ui.label('Mehrere Wege möglich.').classes('hint')
                        kontakt = kontakt_wahl(['matrix', 'email'] if p.get('matrix') else ['email'], ort)
                        zusatz = zusatz_auswahl(p['id'], [])

            async def absenden():
                if not (titel_feld.value or '').strip():
                    titel_feld.props('error error-message="Bitte kurz beschreiben, was los ist."')
                    return
                if not kontakt['v']:
                    ui.notify('Bitte mindestens einen Kontaktweg wählen.', type='warning')
                    return
                wo = ort.value or 'Sonstiges'
                welches_top = str(top.value or '') if store.ist_top_ort(wo) else ''

                def anlegen() -> dict | None:
                    try:
                        t = store.meldung_anlegen(p, titel_feld.value, text.value, wo, dring['v'], kontakt['v'], dateien,
                                                  top=welches_top, zusatz=zusatz.value or [])
                    except ValueError as fehler:
                        ui.notify(str(fehler), type='negative')
                        return None
                    ui.notify(f'Deine Meldung hat die Nummer {t["id"]}.', type='positive')
                    return t
                # vorher nachsehen, ob derselbe Schaden schon gemeldet ist (Fenster mit Rückfrage)
                await melden_mit_abgleich(p, titel_feld.value, text.value or '', wo, welches_top, anlegen)
            with ui.row().classes('absende-leiste w-full items-center justify-end q-mt-lg'):
                ui.label('Die Hausmeisterei sieht Deine Meldung sofort.').classes('hint')
                ui.button('Meldung absenden', icon='send', on_click=absenden).props('unelevated rounded color=primary no-caps size=lg').classes('absende-knopf')


@ui.page('/teams')
def meine_teams(request: Request):
    """Meldungen an meine Teams (Wunsch Christian 20.12.2026, ersetzt „Mein Bereich“): je Team die offenen Meldungen aus seinen
    Räumen, darunter zum Aufklappen die abgeschlossenen. Ansprechpersonen sehen bei ihrem Team einen Hinweis."""
    with seite(request, 'Meldungen an meine Teams') as p:
        if not p:
            return

        @ui.refreshable
        def inhalt():
            teams = store.meldungen_an_teams(p)
            titel('Meldungen an meine Teams', 'Meldungen aus den Räumen, für die Deine Teams zuständig sind.')
            if not teams:
                leer('Du bist in keinem Team, dem ein Raum zugeordnet ist.')
                return
            ansprech = set(store.kontakt_gruppen(p['id']))
            sortiert = lambda ts: sorted(ts, key=lambda t: (t['urgency'], -t['created']))  # noqa: E731
            for gruppe, raeume, ts in teams:
                offen = [t for t in ts if t['status'] != 'erledigt']
                fertig = sorted([t for t in ts if t['status'] == 'erledigt'], key=lambda t: -(t.get('closed_at') or t['updated'] or 0))
                with ui.element('section').classes('team w-full').mark(f'team-{gruppe}'):
                    with ui.row().classes('team-kopf items-center gap-2'):
                        ui.label(gruppe).classes('team-name')
                        if offen:
                            ui.label(str(len(offen))).classes('count')
                    with ui.row().classes('gap-2'):
                        for r in raeume:
                            ui.label(f'{store.raum_icon(r)} {r}').classes('chip')
                    if gruppe in ansprech:
                        ui.label('Du bist Ansprechperson: Hausverwaltung und Firmen melden sich bei Dir wegen Terminen.').classes('hint')
                    if offen:
                        tickets(sortiert(offen))
                    else:
                        ui.label('Keine offenen Meldungen.').classes('hint team-leer')
                    if fertig:
                        with ui.element('details').classes('gruppe'):
                            with ui.element('summary'):
                                ui.label('Abgeschlossen')
                                ui.label(str(len(fertig))).classes('count')
                            tickets(fertig)
        inhalt()
        live(inhalt.refresh)


@ui.page('/bereich')
def mein_bereich():
    """Alte Adresse von „Mein Bereich“ (Links in Nachrichten)."""
    return RedirectResponse('/teams')
