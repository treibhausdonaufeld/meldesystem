"""Seiten für alle im Haus: eigene Meldungen, neue Meldung, mein Bereich (für Ansprechpersonen von Räumen)."""
from typing import Callable

from fastapi import Request
from nicegui import ui

from .. import store
from ..config import settings
from ..domain import DRINGLICHKEIT, KONTAKT, STATUS, datum, kb
from .layout import dringlichkeit_chip, gw_chip, konfetti, leer, live, pill, seite, stand_chip, titel


def ort_text(t: dict) -> str:
    return t['room'] + (f' Top {t["top"]}' if store.ist_top_ort(t['room']) and t['top'] else '')


def ticket_karte(t: dict, hm: bool = False, auswahl: dict | None = None, anhaenge: dict | None = None,
                 stand_aendern: Callable[[dict, str], None] | None = None) -> None:
    """Karte wie im Prototyp: farbiger Rand nach Dringlichkeit, NEU-Marke, Symbol, „Ort · Name“, Pillen für Dringlichkeit und Stand."""
    fertig = t['status'] == 'erledigt'
    neu = hm and not t['seen_hm'] and not fertig
    gewaehlt = auswahl is not None and t['id'] in auswahl['ids']
    n_anh = (anhaenge or {}).get(t['id'], 0)
    klassen = f'ticket d{t["urgency"]}-rand' + (' fertig' if fertig else '') + (' gewaehlt' if gewaehlt else '')
    with ui.element('div').classes(klassen).props('tabindex=0 role=link').on('click', lambda: ui.navigate.to(f'/meldung/{t["id"]}')) \
            .on('keydown.enter', lambda: ui.navigate.to(f'/meldung/{t["id"]}')):
        if neu:
            ui.label('NEU').classes('neu-marke')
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

        def ja():
            store.nachfrage_beantworten(t, p, True, notiz.value)
            konfetti()
            ui.notify('Danke! Die Meldung ist abgeschlossen.', type='positive')
        with ui.row():
            ui.button('Ja, gelöst', icon='check', on_click=ja).props('unelevated color=positive no-caps')
            ui.button('Nein, noch offen', on_click=lambda: (store.nachfrage_beantworten(t, p, False, notiz.value), ui.notify('Danke, wir fragen in 2 Wochen wieder.'))
                      ).props('unelevated no-caps').classes('knopf')


@ui.page('/')
def meine_meldungen(request: Request):
    with seite(request, 'Meine Meldungen') as p:
        if not p:
            return

        @ui.refreshable
        def inhalt():
            ts = store.meldungen_von(p)
            titel('Meine Meldungen', f'Meldungen von Dir und aus Top {p["top"]}'
                  f'{", und wo Du als zusätzliche Kontaktperson angegeben bist" if any(store.ist_zusatz(t, p["id"]) for t in ts) else ""}.'
                  if p.get('top') else 'Alles, was Du gemeldet hast, mit dem aktuellen Stand.')
            from .putzen import startseiten_karte
            startseiten_karte(p)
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


def ort_auswahl() -> dict[str, str]:
    return {r['name']: f'{r["icon"]} {r["name"]}' + (f' · {r["area"]}' if r['kind'] == 'common' else '') for r in store.raeume()}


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
            with ui.element('div').classes('wahlkarte' + (' on' if stand['v'] == n else '')).props('role=radio tabindex=0') \
                    .on('click', lambda n=n: (stand.update(v=n), karten.refresh()) if not gesperrt else None):
                ui.element('span').classes('punkt')
                with ui.column().classes('gap-0'):
                    ui.label(f'{n}. {d["lang"]}').classes('text-weight-bold')
                    ui.label(d['bsp']).classes('hint')
    with ui.column().classes('w-full gap-2'):
        karten()
    return stand


def kontakt_wahl(wert: list[str]) -> dict:
    stand = {'v': list(wert)}

    @ui.refreshable
    def chips():
        for k, v in KONTAKT.items():
            def kippen(k=k):
                stand['v'] = [x for x in stand['v'] if x != k] if k in stand['v'] else [*stand['v'], k]
                chips.refresh()
            ui.label(('✓ ' if k in stand['v'] else '') + v).classes('chip' + (' on' if k in stand['v'] else '')).on('click', kippen)
    with ui.row().classes('gap-2'):
        chips()
    return stand


@ui.page('/neu')
def neue_meldung(request: Request):
    with seite(request, 'Neue Meldung') as p:
        if not p:
            return
        dateien: list[tuple[bytes, str, str]] = []
        ui.button('← Zurück zur Übersicht', on_click=lambda: ui.navigate.to('/')).props('no-caps unelevated dense').classes('knopf q-px-md q-mb-md no-print')
        titel('Neue Meldung', 'Schaden oder Störung an die Hausmeisterei melden – oder Putzbedarf an die UG Reinigung')
        with ui.column().classes('karte gap-2').style('max-width: 720px'):
            art = {'v': 'schaden'}
            if settings.putz_enabled:
                ui.label('Was möchtest Du melden?').classes('feld-label')
                art_wahl = ui.toggle({'schaden': '🔧 Schaden / Störung', 'putz': '🧽 Putzbedarf'}, value='schaden',
                                     on_change=lambda e: art.update(v=e.value)).props('no-caps unelevated toggle-color=primary')
            else:
                art_wahl = None
            with ui.row().classes('w-full gap-3 no-wrap'):
                with ui.column().classes('col gap-1'):
                    ui.label('Name').classes('feld-label')
                    ui.input(value=p['name']).props('outlined dense readonly').classes('w-full')
                with ui.column().classes('col gap-1') as top_spalte:
                    ui.label('Top').classes('feld-label')
                    alle_tops = {t['name']: t['label'] or f'Top {t["name"]}' for t in store.tops()}
                    if alle_tops:  # Tops aus der Organisations-API zur Auswahl, freie Eingabe bleibt möglich
                        top = ui.select(alle_tops, value=p.get('top') if p.get('top') in alle_tops else None, with_input=True,
                                        new_value_mode='add-unique').props('outlined dense').classes('w-full')
                    else:
                        top = ui.input(value=p.get('top') or '').props('outlined dense').classes('w-full')
            ui.label('Name und Top kommen von Deinem Konto.').classes('hint')
            ui.label('Wo?').classes('feld-label')
            ort = ui.select(ort_auswahl(), value='Wohnung', with_input=True).props('outlined dense').classes('w-full')
            gemeinschaft = {r['name']: f'{r["icon"]} {r["name"]} · {r["area"]}' for r in store.raeume() if r['kind'] == 'common'}

            def art_geaendert(e=None):
                putz_art = art['v'] == 'putz'
                ort.set_options(gemeinschaft if putz_art else ort_auswahl(), value=(next(iter(gemeinschaft), None) if putz_art else 'Wohnung'))
                for el in nur_schaden:
                    el.set_visibility(not putz_art)
            if art_wahl is not None:
                art_wahl.on_value_change(art_geaendert)
            top_spalte.bind_visibility_from(ort, 'value', backward=lambda v: store.ist_top_ort(v or ''))
            zust = ui.label('').classes('hint')

            def zustaendig_zeigen():
                gruppen = store.raum_gruppen(ort.value or '')
                kontakte = store.raum_kontakte(ort.value or '')
                zust.set_text(f'Zuständig: {", ".join(gruppen)}' + (f' · Ansprechperson {", ".join(k["name"] for _, k in kontakte)}' if kontakte else '')
                              if gruppen else '')
            ort.on_value_change(zustaendig_zeigen)
            zustaendig_zeigen()
            with ui.row().classes('items-baseline gap-1'):
                ui.label('Was ist das Problem?').classes('feld-label')
                ui.label('(kurzer Titel)').classes('hint')
            titel_feld = ui.input(placeholder='z. B. Heizung im Schlafzimmer bleibt kalt').props('outlined dense maxlength=120').classes('w-full')
            ui.label('Beschreibung').classes('feld-label')
            text = ui.textarea(placeholder='Was genau, seit wann, was hast Du schon versucht?').props('outlined autogrow').classes('w-full')
            with ui.row().classes('w-full justify-end'):
                einsprechen_knopf(text)
            with ui.column().classes('w-full gap-2') as schaden_teil:
                ui.label('Wie dringend ist es?').classes('feld-label')
                dring = dringlichkeit_wahl(2)
                with ui.row().classes('items-baseline gap-1'):
                    ui.label('Wie möchtest Du von der Hausmeisterei kontaktiert werden?').classes('feld-label')
                    ui.label('(mehrere möglich)').classes('hint')
                kontakt = kontakt_wahl(['matrix', 'email'] if p.get('matrix') else ['email'])
                zusatz = zusatz_auswahl(p['id'], [])
            nur_schaden = [schaden_teil]
            ui.label('Fotos oder Dateien').classes('feld-label')
            liste = ui.row().classes('gap-1')

            async def hochgeladen(e):
                inhalt = await e.file.read()
                dateien.append((inhalt, e.file.name, e.file.content_type or 'application/octet-stream'))
                with liste:
                    ui.chip(f'{e.file.name} ({kb(len(inhalt))})', icon='attach_file').props('dense outline')
            ui.upload(label='📷 Foto aufnehmen oder Datei wählen', multiple=True, auto_upload=True, on_upload=hochgeladen,
                      max_file_size=settings.max_upload_mb * 1024 * 1024).props('flat accept="image/*,application/pdf,video/*"').classes('drop-up')

            def absenden():
                if not (titel_feld.value or '').strip():
                    titel_feld.props('error error-message="Bitte kurz beschreiben, was los ist."')
                    return
                if not kontakt['v']:
                    ui.notify('Bitte mindestens einen Kontaktweg wählen.', type='warning')
                    return
                if art['v'] == 'putz' and not ort.value:
                    ui.notify('Bitte einen Gemeinschaftsraum wählen.', type='warning')
                    return
                try:
                    if art['v'] == 'putz':
                        t = store.meldung_anlegen(p, titel_feld.value, text.value, ort.value, 3, kontakt['v'] or ['matrix'], dateien, top='', art='putz')
                        ui.notify(f'Danke! Deine Putzmeldung {t["id"]} ist bei der UG Reinigung.', type='positive')
                        ui.navigate.to(f'/meldung/{t["id"]}')
                        return
                    t = store.meldung_anlegen(p, titel_feld.value, text.value, ort.value or 'Sonstiges', dring['v'], kontakt['v'], dateien,
                                              top=(top.value or '') if store.ist_top_ort(ort.value or '') else '', zusatz=zusatz.value or [])
                except ValueError as fehler:
                    ui.notify(str(fehler), type='negative')
                    return
                ui.notify(f'Danke! Deine Meldung hat die Nummer {t["id"]}.', type='positive')
                ui.navigate.to(f'/meldung/{t["id"]}')
            ui.button('Meldung absenden', on_click=absenden).props('unelevated color=primary no-caps').classes('gross q-mt-md')


@ui.page('/bereich')
def mein_bereich(request: Request):
    with seite(request, 'Mein Bereich') as p:
        if not p:
            return
        gruppen = store.kontakt_gruppen(p['id'])
        if not gruppen:
            titel('Mein Bereich')
            leer('Du bist für keinen Raum als Ansprechperson eingetragen.')
            return
        titel('Mein Bereich', f'Du bist Ansprechperson für {", ".join(gruppen)}. Hausverwaltung und Firmen melden sich bei Dir wegen Terminen.')
        with ui.row().classes('gap-2 q-mb-md'):
            for r in store.raeume_von(p['id']):
                ui.label(f'{store.raum_icon(r)} {r}').classes('chip')

        @ui.refreshable
        def inhalt():
            ts = store.meldungen_im_bereich(p)
            if not ts:
                leer('Zurzeit gibt es keine Meldungen für Deine Räume.')
            tickets(sorted(ts, key=lambda t: (t['status'] == 'erledigt', t['urgency'], -t['created'])))
        inhalt()
        live(inhalt.refresh)
