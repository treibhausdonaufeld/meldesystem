"""Seiten für alle im Haus: eigene Meldungen, neue Meldung, mein Bereich (für Ansprechpersonen von Räumen)."""
from fastapi import Request
from nicegui import ui

from .. import store
from ..config import settings
from ..domain import DRINGLICHKEIT, KONTAKT, datum, kb
from .layout import alter_text, dringlichkeit_chip, gw_chip, leer, live, seite, stand_chip


def ticket_karte(t: dict, hm: bool = False, auswahl: dict | None = None) -> None:
    neu = hm and not t['seen_hm'] and t['status'] != 'erledigt'
    with ui.card().classes('ticket w-full q-pa-sm cursor-pointer').on('click', lambda: ui.navigate.to(f'/meldung/{t["id"]}')):
        with ui.row().classes('w-full items-start no-wrap gap-2'):
            if auswahl is not None:
                ui.checkbox(value=t['id'] in auswahl['ids'], on_change=lambda e: (auswahl['ids'].add(t['id']) if e.value else auswahl['ids'].discard(t['id']),
                                                                                   auswahl['neu']())).on('click.stop', lambda: None).props('dense')
            ui.label(store.raum_icon(t['room'])).classes('text-h6')
            with ui.column().classes('gap-0 col'):
                with ui.row().classes('items-center gap-2'):
                    ui.label(t['title']).classes('text-weight-bold')
                    if neu:
                        ui.label('NEU').classes('neu-punkt')
                ort = t['room'] + (f' · Top {t["top"]}' if store.ist_top_ort(t['room']) and t['top'] else '')
                ui.label(f'{t["id"]} · {ort} · {store.melder(t)["name"]} · {alter_text(t["created"])}').classes('text-xs text-muted')
                if hm and t['hv_nr']:
                    ui.label(f'HV: {t["hv_nr"]}').classes('text-xs text-muted')
            with ui.column().classes('items-end gap-1'):
                stand_chip(t['status'])
                if t['status'] != 'erledigt':
                    dringlichkeit_chip(t['urgency'])
                if t.get('warranty'):
                    gw_chip()


def nachfrage_karte(t: dict, p: dict) -> None:
    with ui.card().classes('hinweis w-full q-pa-md'):
        ui.label(f'Ist das Problem gelöst? {t["title"]}').classes('text-weight-bold')
        ui.label(f'{t["id"]} · gemeldet am {datum(t["created"])}').classes('text-xs')
        notiz = ui.input('Kurze Notiz (freiwillig)').props('dense outlined').classes('w-full')
        with ui.row():
            ui.button('Ja, gelöst', icon='check', on_click=lambda: (store.nachfrage_beantworten(t, p, True, notiz.value), ui.notify('Danke! Die Meldung ist abgeschlossen.'))
                      ).props('unelevated color=positive no-caps')
            ui.button('Nein, noch offen', on_click=lambda: (store.nachfrage_beantworten(t, p, False, notiz.value), ui.notify('Danke, wir fragen in 2 Wochen wieder.'))
                      ).props('outline no-caps')


@ui.page('/')
def meine_meldungen(request: Request):
    with seite(request, 'Meine Meldungen') as p:
        if not p:
            return

        @ui.refreshable
        def inhalt():
            ts = store.meldungen_von(p)
            for t in store.faellige_nachfragen(p):
                nachfrage_karte(t, p)
            offen = [t for t in ts if t['status'] != 'erledigt']
            fertig = [t for t in ts if t['status'] == 'erledigt']
            ui.label('Meine Meldungen').classes('text-h5 titel')
            if p.get('top'):
                ui.label(f'Meldungen von Dir und aus Top {p["top"]}'
                         f'{", und wo Du als zusätzliche Kontaktperson angegeben bist" if any(store.ist_zusatz(t, p["id"]) for t in ts) else ""}.').classes('text-muted text-sm')
            if not ts:
                leer('Du hast noch nichts gemeldet.')
                ui.button('Etwas melden', icon='add', on_click=lambda: ui.navigate.to('/neu')).props('unelevated color=primary no-caps')
            for t in offen:
                ticket_karte(t)
            if fertig:
                with ui.expansion(f'Abgeschlossen ({len(fertig)})').classes('w-full'):
                    for t in fertig:
                        ticket_karte(t)
        inhalt()
        live(inhalt.refresh)


def zusatz_auswahl(melder_id: str, wert: list[str]) -> ui.select:
    """Zusätzliche Kontaktpersonen aus der Kontaktliste: werden informiert, bekommen alle Nachrichten mit, sehen die Meldung."""
    leute = {x['id']: x['name'] + (f' · Top {x["top"]}' if x['top'] else '') for x in store.mitglieder() if x['id'] != melder_id}
    ui.label('Zusätzliche Kontaktperson informieren').classes('text-weight-bold')
    ui.label('Optional; bekommt alle Nachrichten zur Meldung und sieht sie unter „Meine Meldungen“. Mehrere möglich.').classes('text-xs text-muted')
    return ui.select(leute, value=[x for x in wert if x in leute], multiple=True, with_input=True, label='Person aus der Kontaktliste wählen …'
                     ).props('outlined dense use-chips').classes('w-full')


def ort_auswahl() -> dict[str, str]:
    return {r['name']: f'{r["icon"]} {r["name"]}' + (f' · {r["area"]}' if r['kind'] == 'common' else '') for r in store.raeume()}


@ui.page('/neu')
def neue_meldung(request: Request):
    with seite(request, 'Neue Meldung') as p:
        if not p:
            return
        dateien: list[tuple[bytes, str, str]] = []
        ui.label('Was ist kaputt?').classes('text-h5 titel')
        with ui.card().classes('w-full q-pa-md gap-3'):
            titel = ui.input('Kurz: Was ist los?', placeholder='z. B. Licht im Fahrradkeller geht nicht').props('outlined maxlength=120 counter').classes('w-full')
            text = ui.textarea('Beschreibung', placeholder='Seit wann? Wo genau? Was hast Du schon probiert?').props('outlined autogrow').classes('w-full')
            with ui.row().classes('w-full gap-3'):
                ort = ui.select(ort_auswahl(), label='Wo?', value='Wohnung', with_input=True).props('outlined').classes('col-12 col-sm')
                alle_tops = {t['name']: t['label'] or f'Top {t["name"]}' for t in store.tops()}
                if alle_tops:  # Tops aus der Organisations-API zur Auswahl, freie Eingabe bleibt möglich
                    top = ui.select(alle_tops, label='Top', value=p.get('top') if p.get('top') in alle_tops else None, with_input=True,
                                    new_value_mode='add-unique').props('outlined').classes('col-12 col-sm-3')
                else:
                    top = ui.input('Top', value=p.get('top') or '').props('outlined').classes('col-12 col-sm-3')
                top.bind_visibility_from(ort, 'value', backward=lambda v: store.ist_top_ort(v or ''))
            zust = ui.label('').classes('text-xs text-muted')

            def zustaendig_zeigen():
                gruppen = store.raum_gruppen(ort.value or '')
                kontakte = store.raum_kontakte(ort.value or '')
                zust.set_text(f'Zuständig: {", ".join(gruppen)}' + (f' · Ansprechperson {", ".join(k["name"] for _, k in kontakte)}' if kontakte else '')
                              if gruppen else '')
            ort.on_value_change(zustaendig_zeigen)
            zustaendig_zeigen()
            ui.label('Wie dringend?').classes('text-weight-bold')
            dring = ui.radio({n: f'{d["lang"]} ({d["bsp"]})' for n, d in DRINGLICHKEIT.items()}, value=2).props('dense')
            ui.label('Wie sollen wir Dich erreichen?').classes('text-weight-bold')
            kontakt = ui.select(KONTAKT, value=['matrix', 'email'] if p.get('matrix') else ['email'], multiple=True).props('outlined dense use-chips')
            zusatz = zusatz_auswahl(p['id'], [])
            liste = ui.row().classes('gap-1')

            async def hochgeladen(e):
                inhalt = await e.file.read()
                dateien.append((inhalt, e.file.name, e.file.content_type or 'application/octet-stream'))
                with liste:
                    ui.chip(f'{e.file.name} ({kb(len(inhalt))})', icon='attach_file').props('dense outline')
            ui.upload(label='Fotos oder Dateien', multiple=True, auto_upload=True, on_upload=hochgeladen,
                      max_file_size=settings.max_upload_mb * 1024 * 1024).props('flat bordered accept="image/*,application/pdf,video/*"').classes('w-full')

            def absenden():
                if not (titel.value or '').strip():
                    titel.props('error error-message="Bitte kurz beschreiben, was los ist."')
                    return
                try:
                    t = store.meldung_anlegen(p, titel.value, text.value, ort.value or 'Sonstiges', dring.value, kontakt.value, dateien,
                                              top=(top.value or '') if store.ist_top_ort(ort.value or '') else '', zusatz=zusatz.value or [])
                except ValueError as fehler:
                    ui.notify(str(fehler), type='negative')
                    return
                ui.notify(f'Danke! Deine Meldung hat die Nummer {t["id"]}.', type='positive')
                ui.navigate.to(f'/meldung/{t["id"]}')
            ui.button('Meldung absenden', icon='send', on_click=absenden).props('unelevated color=primary no-caps size=lg')


@ui.page('/bereich')
def mein_bereich(request: Request):
    with seite(request, 'Mein Bereich') as p:
        if not p:
            return
        gruppen = store.kontakt_gruppen(p['id'])
        ui.label('Mein Bereich').classes('text-h5 titel')
        if not gruppen:
            leer('Du bist für keinen Raum als Ansprechperson eingetragen.')
            return
        ui.label(f'Du bist Ansprechperson für {", ".join(gruppen)}. Hausverwaltung und Firmen melden sich bei Dir wegen Terminen.').classes('text-muted')
        raeume = store.raeume_von(p['id'])
        with ui.row().classes('gap-1'):
            for r in raeume:
                ui.chip(f'{store.raum_icon(r)} {r}').props('outline')

        @ui.refreshable
        def inhalt():
            ts = store.meldungen_im_bereich(p)
            if not ts:
                leer('Zurzeit gibt es keine Meldungen für Deine Räume.')
            for t in sorted(ts, key=lambda t: (t['status'] == 'erledigt', t['urgency'], -t['created'])):
                ticket_karte(t)
        inhalt()
        live(inhalt.refresh)
