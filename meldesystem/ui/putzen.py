"""Seiten des Putzsystems: meine Putzdienste, alle offenen Dienste, ein Dienst, Tätigkeiten je Raum, Profil (Vorlieben,
Pause), Material und Lager, Statistik, Minga, Putzmeldungen und Koordination (UG Reinigung)."""
from datetime import date, timedelta

from fastapi import Request
from nicegui import ui

from .. import putz, store
from ..config import settings
from ..domain import datum, kb, mz
from .layout import knopf, konfetti, leer, live, pill, seite, titel

PERIODEN = {'monat': 'Dieser Monat', 'vormonat': 'Letzter Monat', 'quartal': 'Dieses Quartal', 'jahr': 'Dieses Jahr', 'alles': 'Alles'}


def _fehler(e: Exception) -> None:
    ui.notify(str(e), type='negative')


def _datum_feld(label: str, wert: date | None = None) -> ui.input:
    return ui.input(label, value=putz.iso(wert) or '').props('outlined dense type=date stack-label').classes('w-full')


def _tag_aus(feld: ui.input) -> date | None:
    try:
        return date.fromisoformat(feld.value) if feld.value else None
    except ValueError:
        return None


def _personen_optionen() -> dict[str, str]:
    return {p['id']: p['name'] for p in putz.pool()}


# ---------- Bausteine ----------
def wann_text(d: dict) -> str:
    if d['earliest'] == d['due']:
        return putz.tag_text(d['due'])
    return f'{putz.tag_text(d["earliest"], True)} – {putz.tag_text(d["due"], True)}'


def status_pill(d: dict) -> None:
    if d['status'] == 'geplant':
        if d['ueberfaellig']:
            pill('Überfällig', 'd1')
        elif d['faellig']:
            pill('Fällig', 'd2')
        elif not d['person_id']:
            pill('Unverteilt' if not d.get('group_name') else f'Gruppe {d["group_name"]}', 's-neu')
        else:
            pill('Offen', 'd3')
    else:
        pill(putz.STATUS[d['status']], 's-erledigt' if d['status'] == 'erledigt' else 's-neu')


def erledigt_dialog(d: dict, p: dict, nachher=None) -> None:
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('min-width: 320px'):
        ui.label(f'Erledigt: {d["title"]}').classes('karte-titel')
        ui.label(f'{d["room"]} · geschätzt {d["estimate"]} min. Passt die Zeit nicht, bitte korrigieren.').classes('hint')
        minuten = ui.number('Gebraucht (Minuten)', value=d['estimate'], min=1, max=600, step=5).props('outlined dense').classes('w-full')
        notiz = ui.input('Notiz (freiwillig)').props('outlined dense').classes('w-full')

        def ok():
            try:
                putz.erledigen(d['id'], p, int(minuten.value or d['estimate']), notiz.value or '')
            except ValueError as e:
                return _fehler(e)
            dlg.close()
            konfetti()
            ui.notify('Danke fürs Putzen! ✨', type='positive')
            if nachher:
                nachher()
        with ui.row().classes('justify-end w-full'):
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
            ui.button('Erledigt', icon='check', on_click=ok).props('unelevated color=positive no-caps')
    dlg.open()


def ablehnen_dialog(d: dict, p: dict, nachher=None) -> None:
    probleme = putz.material_probleme(d.get('material_ids') or [])
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('min-width: 320px'):
        ui.label(f'Kann ich nicht: {d["title"]}').classes('karte-titel')
        ui.label('Der Dienst geht gleich an jemand anderen.').classes('hint')
        grund = ui.input('Grund (freiwillig)', value='Material fehlt' if probleme else '').props('outlined dense').classes('w-full')

        def ok():
            try:
                neu = putz.ablehnen(d['id'], p, grund.value or '')
            except ValueError as e:
                return _fehler(e)
            dlg.close()
            ui.notify(f'Weitergegeben an {neu["name"]}.' if neu else 'Niemand gefunden – die UG Reinigung kümmert sich.', type='info')
            if nachher:
                nachher()
        with ui.row().classes('justify-end w-full'):
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
            ui.button('Weitergeben', on_click=ok).props('unelevated color=primary no-caps')
    dlg.open()


def dienst_karte(d: dict, p: dict, nachher=None) -> None:
    """Ein Putzdienst als Karte: Raum, Tätigkeit, Zeitfenster, Person; Knöpfe je nach Lage."""
    rand = 'ok-rand' if d['status'] == 'erledigt' else 'd1-rand' if d['ueberfaellig'] else 'd2-rand' if d['faellig'] else 'd3-rand'
    ziel = f'/putzen/dienst/{d["id"]}'
    with ui.element('div').classes(f'ticket {rand}' + (' fertig' if d['status'] != 'geplant' else '')).props('tabindex=0 role=link') \
            .on('click', lambda: ui.navigate.to(ziel)).on('keydown.enter', lambda: ui.navigate.to(ziel)):
        ui.label(store.raum_icon(d['room'])).classes('ticket-icon')
        with ui.element('div').classes('ticket-main'):
            wer = d['done_by_name'] if d['status'] == 'erledigt' else d['person_name'] or (f'Gruppe {d["group_name"]}' if d.get('group_name') else 'noch niemand')
            ui.label(f'{d["room"]} · {wer}').classes('ticket-ort')
            ui.label(d['title']).classes('ticket-titel')
            ui.label(' · '.join(x for x in [wann_text(d), f'ca. {d["dauer"]} min', '🎉 Minga' if d['minga_id'] else '', '🧽 Putzmeldung' if d['ticket_id'] else ''] if x)
                     ).classes('ticket-meta')
        with ui.element('div').classes('ticket-pills items-center').on('click.stop', lambda: None):
            status_pill(d)
            if d['status'] == 'geplant':
                if d['person_id'] == p['id']:
                    ui.button('Erledigt', icon='check', on_click=lambda: erledigt_dialog(putz.dienst(d['id']), p, nachher)).props('unelevated dense no-caps color=positive')
                    if not d['minga_id']:
                        ui.button('Kann ich nicht', on_click=lambda: ablehnen_dialog(putz.dienst(d['id']), p, nachher)).props('flat dense no-caps')
                else:
                    def nehmen():
                        try:
                            putz.uebernehmen(d['id'], p)
                        except ValueError as e:
                            return _fehler(e)
                        ui.notify('Übernommen – danke!', type='positive')
                        if nachher:
                            nachher()
                    ui.button('Übernehmen', on_click=nehmen).props('unelevated dense no-caps color=primary')
                    ui.button('Hab ich gemacht', on_click=lambda: erledigt_dialog(putz.dienst(d['id']), p, nachher)).props('flat dense no-caps')


def dienste_liste(ds: list[dict], p: dict, nachher=None, leer_text: str = 'Keine Dienste.') -> None:
    if not ds:
        leer(leer_text)
        return
    with ui.element('div').classes('tickets'):
        for d in ds:
            dienst_karte(d, p, nachher)


def startseiten_karte(p: dict) -> None:
    """Auf der Startseite: die eigenen anstehenden Putzdienste."""
    if not settings.putz_enabled:
        return
    ds = putz.meine_dienste(p['id'])
    with ui.column().classes('karte gap-2 q-mb-md'):
        with ui.row().classes('items-center w-full'):
            ui.label('🧹 Anstehende Putzdienste').classes('karte-titel col')
            ui.link('Alle offenen Dienste', '/putzen/alle').classes('text-primary')
        if not ds:
            ui.label('Gerade nichts für Dich eingetragen. Danke fürs Mithelfen!').classes('hint')
        dienste_liste(ds, p, ui.navigate.reload, '')


# ---------- Meine Putzdienste ----------
@ui.page('/putzen')
def meine_putzdienste(request: Request):
    with seite(request, 'Meine Putzdienste') as p:
        if not p:
            return

        @ui.refreshable
        def inhalt():
            titel('Meine Putzdienste', 'Deine anstehenden und erledigten Putzdienste. Alle offenen Dienste im Haus siehst Du unter „Alle offenen Dienste“.')
            x = store.person(p['id'])
            if putz.ausgenommen(x):
                ui.label(f'Du bist vom Putzdienst ausgenommen{": " + x["cleaning_exempt_reason"] if x["cleaning_exempt_reason"] else ""}.').classes('karte warn q-mb-md')
            elif putz.pausiert(x) or (x.get('cleaning_pause_from') and putz.tag(x['cleaning_pause_until']) >= putz.heute()):
                ui.label(f'Pause von {putz.tag_text(x["cleaning_pause_from"])} bis {putz.tag_text(x["cleaning_pause_until"])}.').classes('karte warn q-mb-md')
            for m in putz.mingas(nur_offene=True):
                with ui.row().classes('karte ask items-center gap-3 q-mb-md'):
                    ui.label(f'🎉 Minga „{m["title"]}“ am {putz.tag_text(m["date"])}').classes('col text-weight-bold')
                    dabei = p['id'] in m['dabei']
                    if m['status'] == 'geplant':
                        ui.button('Bin nicht dabei' if dabei else 'Ich bin dabei',
                                  on_click=lambda m=m, dabei=dabei: (putz.minga_dabei(m['id'], p['id'], not dabei), inhalt.refresh())
                                  ).props('no-caps unelevated' + ('' if dabei else ' color=primary'))
                    ui.button('Zur Minga', on_click=lambda m=m: ui.navigate.to(f'/putzen/minga/{m["id"]}')).props('no-caps flat')
            ui.label('Anstehend').classes('feld-label')
            dienste_liste(putz.meine_dienste(p['id']), p, inhalt.refresh, 'Gerade nichts für Dich eingetragen.')
            fertig = [d for d in putz.meine_dienste(p['id'], alle=True) if d['status'] != 'geplant'][:30]
            if fertig:
                with ui.element('details').classes('gruppe q-mt-md'):
                    with ui.element('summary'):
                        ui.label('Erledigt und vergangen')
                        ui.label(str(len(fertig))).classes('count')
                    dienste_liste(fertig, p)
        inhalt()
        live(inhalt.refresh)


@ui.page('/putzen/alle')
def alle_dienste(request: Request):
    with seite(request, 'Alle offenen Putzdienste') as p:
        if not p:
            return
        titel('Alle offenen Putzdienste', 'Dienste sind für alle sichtbar: Du kannst jeden übernehmen oder als erledigt melden.')
        filter_ = {'raum': None, 'art': 'alle'}
        with ui.row().classes('gap-2 items-center q-mb-md'):
            ui.select({None: 'Alle Räume', **{r['name']: r['name'] for r in putz.putz_raeume()}}, value=None, label='Raum',
                      on_change=lambda e: (filter_.update(raum=e.value), inhalt.refresh())).props('outlined dense').style('min-width: 200px')
            ui.select({'alle': 'Alle', 'unverteilt': 'Unverteilt', 'ueberfaellig': 'Überfällig', 'meine': 'Meine'}, value='alle', label='Zeigen',
                      on_change=lambda e: (filter_.update(art=e.value), inhalt.refresh())).props('outlined dense').style('min-width: 160px')

        @ui.refreshable
        def inhalt():
            ds = putz.offene_dienste()
            if filter_['raum']:
                ds = [d for d in ds if d['room'] == filter_['raum']]
            ds = {'alle': ds, 'unverteilt': [d for d in ds if not d['person_id']], 'ueberfaellig': [d for d in ds if d['ueberfaellig']],
                  'meine': [d for d in ds if d['person_id'] == p['id']]}[filter_['art']]
            dienste_liste(ds, p, inhalt.refresh, 'Keine offenen Dienste.')
        inhalt()
        live(inhalt.refresh)


# ---------- Ein Dienst ----------
def material_melden_dialog(m: dict, p: dict, nachher=None) -> None:
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('min-width: 320px'):
        ui.label(f'{m["name"]}: Problem melden').classes('karte-titel')
        problem = ui.select({k: v for k, v in putz.PROBLEME.items()}, value='leer', label='Was ist los?').props('outlined dense').classes('w-full')
        notiz = ui.input('Notiz (freiwillig)').props('outlined dense').classes('w-full')

        def ok():
            putz.material_melden(m['id'], problem.value, p, notiz.value or '')
            dlg.close()
            ui.notify('Danke! Die UG Reinigung weiß Bescheid.', type='positive')
            if nachher:
                nachher()
        with ui.row().classes('justify-end w-full'):
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
            ui.button('Melden', on_click=ok).props('unelevated color=primary no-caps')
    dlg.open()


def material_zeile(mids: list[int], p: dict, nachher=None) -> None:
    lager = putz.einstellungen()['lager_raum']
    ms = [m for m in putz.materialien(False) if m['id'] in set(mids)]
    if not ms:
        ui.label('Kein Material angegeben.').classes('hint')
        return
    with ui.row().classes('gap-2 items-center'):
        for m in ms:
            warn = m['state'] in ('leer', 'kaputt')
            ui.label(('⚠ ' if warn else '') + m['name'] + (f' ({m["state"]})' if warn else '')).classes('chip' + (' on' if warn else '')) \
                .tooltip(f'Lager: {lager}. Klicken, um ein Problem zu melden.').on('click', lambda m=m: material_melden_dialog(m, p, nachher))
    ui.label(f'Alles Putzmaterial liegt in der {lager}. Fehlt etwas oder ist kaputt? Auf das Material klicken.').classes('hint')


@ui.page('/putzen/dienst/{did}')
def dienst_seite(request: Request, did: int):
    with seite(request, 'Putzdienst') as p:
        if not p:
            return
        if not putz.dienst(did):
            leer('Diesen Putzdienst gibt es nicht.')
            return

        @ui.refreshable
        def inhalt():
            d = putz.dienst(did)
            t = putz.taetigkeit(d['task_id'])
            ui.button('← Meine Putzdienste', on_click=lambda: ui.navigate.to('/putzen')).props('no-caps unelevated dense').classes('knopf q-px-md q-mb-md')
            titel(f'{d["room"]}: {d["title"]}', f'{wann_text(d)} · ca. {d["dauer"]} min · {t["haeufigkeit"]}')
            dienst_karte(d, p, inhalt.refresh)
            probleme = putz.material_probleme(d['material_ids'])
            if probleme and d['status'] == 'geplant':
                ui.label('⚠ ' + ', '.join(f'{m["name"]} ({m["state"]})' for m in probleme) + ' gemeldet – vor dem Losgehen prüfen.').classes('karte warn q-mt-md')
            with ui.column().classes('karte gap-2 q-mt-md'):
                ui.label('Was ist zu tun?').classes('karte-titel')
                if t['description']:
                    ui.label(t['description'])
                if t['instructions']:
                    ui.markdown(t['instructions'])
                if not t['description'] and not t['instructions']:
                    ui.label('Keine Anleitung hinterlegt.').classes('hint')
                if t.get('dateien'):
                    with ui.row().classes('gap-2'):
                        for f in t['dateien']:
                            if f['mime'].startswith('image/'):
                                ui.image(f'/putzdatei/{f["file_id"]}').classes('rounded-borders').style('width: 180px; height: 135px').props('fit=cover')
                            else:
                                ui.link(f'📎 {f["name"]}', f'/putzdatei/{f["file_id"]}', new_tab=True)
                ui.label('Material').classes('feld-label')
                material_zeile(d['material_ids'], p, inhalt.refresh)
            if putz.ist_admin(p) and d['status'] == 'geplant':
                with ui.row().classes('karte items-center gap-2 q-mt-md'):
                    ui.label('UG Reinigung: zuteilen').classes('text-weight-bold')
                    wahl = ui.select({None: '— niemand —', **_personen_optionen()}, value=d['person_id'], with_input=True).props('outlined dense').style('min-width: 240px')

                    def zuteilen():
                        putz.zuteilen(p, did, wahl.value)
                        ui.notify('Zugeteilt.', type='positive')
                        inhalt.refresh()
                    ui.button('Zuteilen', on_click=zuteilen).props('unelevated color=primary no-caps')
            with ui.column().classes('karte gap-2 q-mt-md'):
                ui.label('Kommentare').classes('karte-titel')
                for c in putz.kommentare(did):
                    with ui.column().classes('gap-0'):
                        ui.label(f'{"⚠️ Nicht ordentlich erledigt · " if c["failed"] else ""}{c["person"] or "?"} · {datum(c["at"])}').classes('hint')
                        ui.label(c['text'])
                if putz.darf_kommentieren(p, d):
                    text = ui.textarea('Kommentar').props('outlined autogrow dense').classes('w-full')
                    with ui.row().classes('gap-2'):
                        def senden(fail: bool = False):
                            try:
                                putz.kommentieren(did, p, text.value or '', fail)
                            except (ValueError, PermissionError) as e:
                                return _fehler(e)
                            ui.notify('Gespeichert.', type='positive')
                            inhalt.refresh()
                        ui.button('Kommentieren', on_click=lambda: senden(False)).props('unelevated no-caps').classes('knopf')
                        if d['status'] == 'erledigt':
                            ui.button('Nicht ordentlich erledigt', on_click=lambda: senden(True)).props('unelevated no-caps color=negative') \
                                .tooltip('Selten verwenden: die Zeit zählt dann nicht in der Statistik.')
                else:
                    ui.label('Kommentieren können die UG Reinigung und die Gruppe des Raums.').classes('hint')
            with ui.element('details').classes('gruppe q-mt-md'):
                with ui.element('summary'):
                    ui.label('Verlauf')
                for e in putz.verlauf(did):
                    ui.label(f'{datum(e["at"])} · {e["who"]}: {e["text"] or e["kind"]}').classes('hint')
        inhalt()
        live(inhalt.refresh)


# ---------- Tätigkeiten je Raum ----------
def taetigkeit_dialog(p: dict, raum: str, t: dict | None, nachher) -> None:
    t = t or {}
    raeume = putz.raeume_fuer(p)
    mat = {m['id']: m['name'] for m in putz.materialien()}
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('min-width: min(640px, 95vw)'):
        ui.label('Tätigkeit bearbeiten' if t else 'Neue Putztätigkeit').classes('karte-titel')
        ort = ui.select({r: r for r in raeume}, value=t.get('room') or raum, label='Raum').props('outlined dense').classes('w-full')
        titel_feld = ui.input('Titel (kurz)', value=t.get('title', '')).props('outlined dense maxlength=80').classes('w-full')
        beschr = ui.textarea('Beschreibung (kurz, was zu tun ist)', value=t.get('description', '')).props('outlined autogrow dense').classes('w-full')
        anleitung = ui.textarea('Ausführliche Anleitung (wo ist der Schlüssel, welches Mittel, Reihenfolge …)', value=t.get('instructions', '')
                                ).props('outlined autogrow dense').classes('w-full')
        minuten = ui.number('Geschätzte Dauer (Minuten)', value=t.get('minutes', 30), min=1, max=600, step=5).props('outlined dense').classes('w-full')
        freq = ui.select(putz.HAEUFIGKEIT, value=t.get('freq', 'weekly'), label='Häufigkeit').props('outlined dense').classes('w-full')
        with ui.row().classes('w-full gap-2 no-wrap') as zeile_intervall:
            tage = ui.number('Alle … Tage', value=t.get('interval_days') or 10, min=1, max=365).props('outlined dense').classes('col')
        with ui.row().classes('w-full gap-2 no-wrap') as zeile_woche:
            jede = ui.select({1: 'Jede Woche', 2: 'Jede 2. Woche', 3: 'Jede 3. Woche', 4: 'Jede 4. Woche'}, value=t.get('every_weeks') or 1).props('outlined dense').classes('col')
            wtag = ui.select(dict(enumerate(putz.WOCHENTAGE_LANG)), value=t.get('weekday') or 4, label='Wochentag').props('outlined dense').classes('col')
        with ui.row().classes('w-full gap-2 no-wrap') as zeile_monat:
            regel_alt = t.get('month_rule') or 'any'
            art, _, wert = regel_alt.partition(':')
            monat_art = ui.select({'any': 'Irgendwann im Monat', 'day': 'Am festen Tag', 'first': 'Am ersten …', 'last': 'Am letzten …'}, value=art).props('outlined dense').classes('col')
            monat_tag = ui.number('Tag', value=int(wert) if art == 'day' and wert else 15, min=1, max=28).props('outlined dense').classes('col')
            monat_wtag = ui.select(dict(enumerate(putz.WOCHENTAGE_LANG)), value=int(wert) if art in ('first', 'last') and wert else 4).props('outlined dense').classes('col')
        fenster = ui.select({'woche': putz.FENSTER['woche'], 'tag': putz.FENSTER['tag']}, value=t.get('window') if t.get('window') in ('woche', 'tag') else 'woche',
                            label='Zeitfenster').props('outlined dense').classes('w-full')
        zeile_intervall.bind_visibility_from(freq, 'value', backward=lambda v: v == 'interval')
        zeile_woche.bind_visibility_from(freq, 'value', backward=lambda v: v == 'weekly')
        zeile_monat.bind_visibility_from(freq, 'value', backward=lambda v: v == 'monthly')
        fenster.bind_visibility_from(freq, 'value', backward=lambda v: v in ('weekly', 'interval'))
        monat_tag.bind_visibility_from(monat_art, 'value', backward=lambda v: v == 'day')
        monat_wtag.bind_visibility_from(monat_art, 'value', backward=lambda v: v in ('first', 'last'))
        material = ui.select(mat, value=t.get('material_ids', []), multiple=True, with_input=True, new_value_mode='add-unique',
                             label='Benötigtes Material (neues einfach eintippen)').props('outlined dense use-chips').classes('w-full')

        def speichern():
            regel = monat_art.value if monat_art.value == 'any' else f'{monat_art.value}:{int(monat_tag.value or 15) if monat_art.value == "day" else monat_wtag.value}'
            daten = {'room': ort.value, 'title': titel_feld.value, 'description': beschr.value, 'instructions': anleitung.value, 'minutes': minuten.value,
                     'freq': freq.value, 'interval_days': tage.value, 'weekday': wtag.value, 'every_weeks': jede.value, 'month_rule': regel,
                     'window': fenster.value, 'materials': material.value or []}
            try:
                putz.taetigkeit_speichern(p, daten, t.get('id'))
            except (ValueError, PermissionError) as e:
                return _fehler(e)
            dlg.close()
            ui.notify('Gespeichert – die Tätigkeit ist sofort aktiv.', type='positive')
            nachher()
        with ui.row().classes('justify-end w-full'):
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
            ui.button('Speichern', on_click=speichern).props('unelevated color=primary no-caps')
    dlg.open()


def fotos_dialog(p: dict, t: dict, nachher) -> None:
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('min-width: 340px'):
        ui.label(f'Fotos und Dateien: {t["title"]}').classes('karte-titel')

        @ui.refreshable
        def liste():
            for f in putz.taetigkeit(t['id'])['dateien']:
                with ui.row().classes('items-center gap-2'):
                    ui.link(f['name'], f'/putzdatei/{f["file_id"]}', new_tab=True)
                    ui.button(icon='delete', on_click=lambda f=f: (putz.taetigkeit_datei_entfernen(p, t['id'], f['file_id']), liste.refresh())).props('flat dense round')
        liste()

        async def hochgeladen(e):
            inhalt = await e.file.read()
            try:
                putz.taetigkeit_datei(p, t['id'], inhalt, e.file.name, e.file.content_type or 'application/octet-stream')
            except (ValueError, PermissionError) as fehler:
                return _fehler(fehler)
            ui.notify(f'{e.file.name} ({kb(len(inhalt))}) gespeichert.', type='positive')
            liste.refresh()
        ui.upload(label='📷 Foto aufnehmen oder Datei wählen', multiple=True, auto_upload=True, on_upload=hochgeladen,
                  max_file_size=settings.max_upload_mb * 1024 * 1024).props('flat accept="image/*,application/pdf"').classes('w-full')
        with ui.row().classes('justify-end w-full'):
            ui.button('Fertig', on_click=lambda: (dlg.close(), nachher())).props('unelevated color=primary no-caps')
    dlg.open()


@ui.page('/putzen/raeume')
def taetigkeiten_seite(request: Request):
    with seite(request, 'Putztätigkeiten') as p:
        if not p:
            return

        @ui.refreshable
        def inhalt():
            raeume = putz.raeume_fuer(p)
            titel('Putztätigkeiten', 'Was in den Gemeinschaftsräumen Deiner Gruppen regelmäßig zu putzen ist. Neue Tätigkeiten sind sofort aktiv.'
                  if not putz.ist_admin(p) else 'Als UG Reinigung pflegst Du die Tätigkeiten aller Gemeinschaftsräume, auch der Räume ohne Gruppe.')
            if not raeume:
                leer('Du bist in keiner Gruppe, die einen Gemeinschaftsraum betreut. Tätigkeiten erfassen die Gruppen der Räume und die UG Reinigung.')
            for raum in raeume:
                ts = putz.taetigkeiten(raum)
                gruppen = store.raum_gruppen(raum)
                with ui.column().classes('karte gap-2 q-mb-md'):
                    with ui.row().classes('items-center w-full'):
                        ui.label(f'{store.raum_icon(raum)} {raum}').classes('karte-titel col')
                        ui.label(', '.join(gruppen) if gruppen else 'ohne Gruppe (UG Reinigung)').classes('hint')
                        knopf('+ Tätigkeit', lambda raum=raum: taetigkeit_dialog(p, raum, None, inhalt.refresh))
                    if not ts:
                        ui.label('Noch keine Tätigkeiten.').classes('hint')
                    for t in ts:
                        with ui.row().classes('items-center w-full gap-2 no-wrap'):
                            with ui.column().classes('col gap-0'):
                                ui.label(t['title']).classes('text-weight-bold')
                                ui.label(' · '.join(x for x in [t['haeufigkeit'], f'ca. {t["minutes"]} min', ', '.join(t['material'])] if x)).classes('hint')
                            ui.button(icon='edit', on_click=lambda t=t: taetigkeit_dialog(p, t['room'], putz.taetigkeit(t['id']), inhalt.refresh)
                                      ).props('flat dense round').tooltip('Bearbeiten')
                            ui.button(icon='photo_camera', on_click=lambda t=t: fotos_dialog(p, t, inhalt.refresh)).props('flat dense round').tooltip('Fotos')
                            ui.button(icon='block', on_click=lambda t=t: (putz.taetigkeit_deaktivieren(p, t['id']), ui.notify('Tätigkeit beendet.'), inhalt.refresh())
                                      ).props('flat dense round').tooltip('Beenden')
        inhalt()


# ---------- Profil ----------
@ui.page('/putzen/profil')
def profil_seite(request: Request):
    with seite(request, 'Putz-Profil') as p:
        if not p:
            return
        titel('Mein Putz-Profil', 'Vorlieben machen eine Tätigkeit wahrscheinlicher, „kann ich nicht“ schließt sie aus. Grundsätzlich helfen alle mit.')
        v = putz.vorlieben(p['id'])
        mat = {str(m['id']): m['name'] for m in putz.materialien()}
        raeume = {r['name']: r['name'] for r in putz.putz_raeume()}
        tasks = {str(t['id']): f'{t["room"]}: {t["title"]}' for t in putz.taetigkeiten()}

        def wahl(art: str, modus: str, optionen: dict, label: str) -> None:
            ui.select(optionen, value=[r for (k, r), m in v.items() if k == art and m == modus and r in optionen], multiple=True, with_input=True, label=label,
                      on_change=lambda e: (putz.vorlieben_setzen(p['id'], art, modus, e.value or []), ui.notify('Gespeichert.'))
                      ).props('outlined dense use-chips').classes('w-full')
        with ui.column().classes('karte gap-2 q-mb-md'):
            ui.label('👍 Mach ich gern').classes('karte-titel')
            wahl('material', 'gern', mat, 'Material (z. B. Staubsauger)')
            wahl('room', 'gern', raeume, 'Räume')
            wahl('task', 'gern', tasks, 'Tätigkeiten')
        with ui.column().classes('karte gap-2 q-mb-md'):
            ui.label('🚫 Kann ich nicht').classes('karte-titel')
            ui.label('Z. B. Leiter, Allergie gegen ein Mittel. Solche Tätigkeiten bekommst Du nie zugeteilt.').classes('hint')
            wahl('material', 'nicht', mat, 'Material')
            wahl('room', 'nicht', raeume, 'Räume')
            wahl('task', 'nicht', tasks, 'Tätigkeiten')
        x = store.person(p['id'])
        with ui.column().classes('karte gap-2 q-mb-md'):
            ui.label('⏸️ Pause').classes('karte-titel')
            ui.label(f'Z. B. Urlaub oder Krankheit, höchstens {settings.putz_pause_max_wochen} Wochen. Eingetragene Dienste in der Pause werden weitergegeben.').classes('hint')
            with ui.row().classes('w-full gap-2 no-wrap'):
                von = _datum_feld('Von', putz.tag(x.get('cleaning_pause_from')))
                bis = _datum_feld('Bis', putz.tag(x.get('cleaning_pause_until')))

            def pause(loeschen: bool = False):
                try:
                    n = putz.pause_setzen(p, None if loeschen else _tag_aus(von), None if loeschen else _tag_aus(bis))
                except ValueError as e:
                    return _fehler(e)
                if loeschen:
                    von.value = bis.value = ''
                ui.notify('Pause beendet.' if loeschen else f'Pause gespeichert{f", {mz(n, "Dienst", "Dienste")} weitergegeben" if n else ""}.', type='positive')
            with ui.row().classes('gap-2'):
                ui.button('Pause speichern', on_click=lambda: pause(False)).props('unelevated color=primary no-caps')
                ui.button('Pause beenden', on_click=lambda: pause(True)).props('unelevated no-caps').classes('knopf')
        with ui.column().classes('karte gap-2 q-mb-md'):
            ui.label('🔔 Erinnerungen').classes('karte-titel')
            ui.switch('Am Tag vor der Fälligkeit erinnern', value=bool(x.get('cleaning_remind_eve')),
                      on_change=lambda e: (putz.vortag_setzen(p, e.value), ui.notify('Gespeichert.', type='positive')))
            ui.label('Bei überfälligen Diensten erinnert das System ohnehin jeden Morgen.').classes('hint')
        if x.get('cleaning_exempt'):
            ui.label(f'Die UG Reinigung hat Dich vom Putzdienst ausgenommen'
                     f'{" bis " + putz.tag_text(x["cleaning_exempt_until"]) if x.get("cleaning_exempt_until") else ""}'
                     f'{": " + x["cleaning_exempt_reason"] if x["cleaning_exempt_reason"] else ""}.').classes('karte warn')


# ---------- Material und Lager ----------
@ui.page('/putzen/material')
def material_seite(request: Request):
    with seite(request, 'Putzmaterial') as p:
        if not p:
            return
        admin = putz.ist_admin(p)

        @ui.refreshable
        def inhalt():
            lager = putz.einstellungen()['lager_raum']
            titel('Putzmaterial', f'Alles liegt im zentralen Lager: {lager}. Fehlt etwas, ist es leer oder kaputt? Bitte melden.')
            if admin:
                liste = putz.einkaufsliste()
                with ui.column().classes('karte ask gap-1 q-mb-md'):
                    ui.label('🛒 Einkaufsliste').classes('karte-titel')
                    if not liste:
                        ui.label('Nichts zu besorgen.').classes('hint')
                    for m in liste:
                        ui.label(f'{m["name"]}' + (f' – Bestand {m["stock"]} {m["unit"]} (mind. {m["min_stock"]})' if m['stock'] is not None and m['min_stock'] is not None else '')
                                 + (f' – gemeldet: {", ".join(putz.PROBLEME[r["problem"]] for r in m["meldungen"])}' if m['meldungen'] else ''))
            with ui.element('div').classes('tickets'):
                for m in putz.materialien():
                    with ui.row().classes('karte items-center gap-2 no-wrap'):
                        with ui.column().classes('col gap-0'):
                            ui.label(m['name'] + ('' if m['state'] == 'ok' else f' · {m["state"]}')).classes('text-weight-bold')
                            teile = ['Gerät' if m['kind'] == 'geraet' else 'Verbrauch']
                            if m['stock'] is not None:
                                teile.append(f'Bestand {m["stock"]} {m["unit"]}' + (f' (mind. {m["min_stock"]})' if m['min_stock'] is not None else ''))
                            for r in m['meldungen']:
                                teile.append(f'{(store.person(r["person_id"]) or {}).get("name", "?")} meldet: {putz.PROBLEME[r["problem"]]}' + (f' („{r["note"]}“)' if r['note'] else ''))
                            ui.label(' · '.join(teile)).classes('hint')
                        ui.button('Problem melden', on_click=lambda m=m: material_melden_dialog(m, p, inhalt.refresh)).props('flat dense no-caps')
                        if admin:
                            ui.button('Bestand', on_click=lambda m=m: bestand_dialog(m)).props('unelevated dense no-caps').classes('knopf')
                            for r in m['meldungen']:
                                ui.button('✓', on_click=lambda r=r: (putz.material_meldung_erledigt(p, r['id']), inhalt.refresh())).props('flat dense').tooltip('Meldung erledigt')
            if admin:
                with ui.row().classes('gap-2 items-center q-mt-md'):
                    neu = ui.input('Neues Material').props('outlined dense')
                    art = ui.select({'verbrauch': 'Verbrauch', 'geraet': 'Gerät'}, value='verbrauch').props('outlined dense')
                    ui.button('Anlegen', on_click=lambda: (putz.material_anlegen(neu.value, p, art.value), inhalt.refresh())).props('unelevated color=primary no-caps')

        def bestand_dialog(m: dict) -> None:
            with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('min-width: 320px'):
                ui.label(f'Bestand: {m["name"]}').classes('karte-titel')
                art = ui.select({'eingekauft': 'Eingekauft (+)', 'verbraucht': 'Verbraucht (−)', 'inventur': 'Inventur (Bestand =)'}, value='eingekauft').props('outlined dense').classes('w-full')
                menge = ui.number('Menge', value=1, min=0).props('outlined dense').classes('w-full')
                mindest = ui.number('Mindestbestand', value=m['min_stock']).props('outlined dense').classes('w-full')
                einheit = ui.input('Einheit', value=m['unit']).props('outlined dense').classes('w-full')

                def ok():
                    putz.bestand_buchen(p, m['id'], art.value, int(menge.value or 0))
                    putz.material_aendern(p, m['id'], min_stock=int(mindest.value) if mindest.value is not None else None, unit=einheit.value or 'Stück')
                    dlg.close()
                    inhalt.refresh()
                for e in putz.bestand_verlauf(m['id'])[:5]:
                    ui.label(f'{datum(e["at"])} {e["kind"]} {e["delta"]:+d} ({e["person"] or "?"})').classes('hint')
                with ui.row().classes('justify-end w-full'):
                    ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
                    ui.button('Speichern', on_click=ok).props('unelevated color=primary no-caps')
            dlg.open()
        inhalt()
        live(inhalt.refresh)


# ---------- Statistik ----------
@ui.page('/putzen/statistik')
def statistik_seite(request: Request):
    with seite(request, 'Putz-Statistik') as p:
        if not p:
            return
        titel('Putz-Statistik', 'Wer hat wann was geputzt. Minga-Zeit zählt mit und ist zusätzlich ausgewiesen; „nicht ordentlich erledigt“ zählt nicht.')
        stand = {'periode': 'monat'}
        ui.select(PERIODEN, value='monat', label='Zeitraum', on_change=lambda e: (stand.update(periode=e.value), inhalt.refresh())).props('outlined dense').style('width: 220px')

        def tabelle(zeilen: list[dict], erste: str, extra: bool = False) -> None:
            spalten = [{'name': 'name', 'label': erste, 'field': 'name', 'align': 'left', 'sortable': True},
                       {'name': 'zeit', 'label': 'Zeit', 'field': 'zeit', 'align': 'right'},
                       {'name': 'anzahl', 'label': 'Dienste', 'field': 'anzahl', 'align': 'right', 'sortable': True},
                       {'name': 'minga', 'label': 'davon Minga', 'field': 'mingazeit', 'align': 'right'}]
            if extra:
                spalten += [{'name': x, 'label': x.capitalize(), 'field': x, 'align': 'right'} for x in ('verpasst', 'abgelehnt', 'beanstandet')]
                spalten.append({'name': 'hinweis', 'label': '', 'field': 'hinweis', 'align': 'left'})
            rows = [{**z, 'zeit': putz.minuten_text(z['minuten']), 'mingazeit': putz.minuten_text(z['minga']) if z['minga'] else ''} for z in zeilen]
            ui.table(columns=spalten, rows=rows, row_key='name').props('flat dense').classes('w-full')

        @ui.refreshable
        def inhalt():
            von, bis = putz.zeitraum(stand['periode'])
            s = putz.statistik(von, bis)
            with ui.element('div').classes('kacheln q-mt-md'):
                for zahl, text in [(putz.minuten_text(s['gesamt']), 'geputzt'), (str(len(s['liste'])), 'Dienste erledigt'), (putz.minuten_text(s['minga']), 'davon Minga')]:
                    with ui.element('div').classes('kachel'):
                        ui.label(zahl).classes('kachel-zahl')
                        ui.label(text).classes('kachel-text')
            for zeilen, erste, extra, ueber in [(s['personen'], 'Person', True, 'Je Person'), (s['raeume'], 'Raum', False, 'Je Raum'), (s['taetigkeiten'], 'Tätigkeit', False, 'Je Tätigkeit')]:
                ui.label(ueber).classes('karte-titel q-mt-md')
                tabelle(zeilen, erste, extra)
            ui.label('Wer hat wann was geputzt').classes('karte-titel q-mt-md')
            ui.table(columns=[{'name': k, 'label': lab, 'field': k, 'align': 'left'} for k, lab in
                              [('datum', 'Datum'), ('person', 'Person'), ('raum', 'Raum'), ('taetigkeit', 'Tätigkeit'), ('dauer', 'Minuten')]],
                     rows=[{'id': d['id'], 'datum': datum(d['done_at']), 'person': d['done_by_name'] or '', 'raum': d['room'], 'taetigkeit': d['title'] + (' (Minga)' if d['minga_id'] else ''),
                            'dauer': d['dauer']} for d in s['liste']], row_key='id', pagination=25).props('flat dense').classes('w-full')
            ui.button('CSV herunterladen', on_click=lambda: ui.download.content(putz.statistik_csv(von, bis).encode('utf-8-sig'), 'putz-statistik.csv')
                      ).props('unelevated no-caps').classes('knopf q-mt-md')
        inhalt()


# ---------- Minga ----------
@ui.page('/putzen/minga/{mid}')
def minga_seite(request: Request, mid: int):
    with seite(request, 'Minga') as p:
        if not p:
            return
        if not putz.minga(mid):
            leer('Diese Minga gibt es nicht.')
            return
        admin = putz.ist_admin(p)

        @ui.refreshable
        def inhalt():
            m = putz.minga(mid)
            titel(f'🎉 Minga „{m["title"]}“', f'{putz.tag_text(m["date"])} · {", ".join(m["raeume"]) or "alle Gemeinschaftsräume"} · {mz(len(m["dabei"]), "Person", "Personen")} dabei')
            with ui.row().classes('gap-2 q-mb-md'):
                if m['status'] == 'geplant':
                    dabei = p['id'] in m['dabei']
                    ui.button('Bin nicht dabei' if dabei else 'Ich bin dabei', on_click=lambda: (putz.minga_dabei(mid, p['id'], not dabei), inhalt.refresh())
                              ).props('unelevated no-caps' + ('' if dabei else ' color=primary'))
                    if admin:
                        ui.button('Aktivieren (Dienste anlegen' + (' und verteilen)' if m['distribute'] else ', unverteilt)'),
                                  on_click=lambda: (putz.minga_aktivieren(p, mid), inhalt.refresh())).props('unelevated no-caps color=primary')
                if admin and m['status'] == 'aktiv':
                    ui.button('Minga abschließen', on_click=lambda: (putz.minga_abschliessen(p, mid), inhalt.refresh())).props('unelevated no-caps').classes('knopf')
                if admin and m['status'] == 'geplant':
                    ui.button('Absagen', on_click=lambda: (putz.minga_abschliessen(p, mid, absagen=True), inhalt.refresh())).props('flat no-caps')
            ui.label({'geplant': 'Geplant – die Aufgaben entstehen beim Aktivieren.', 'aktiv': 'Läuft: Aufgaben nehmen, abgeben, abhaken.',
                      'abgeschlossen': 'Abgeschlossen. Danke an alle!', 'abgesagt': 'Abgesagt.'}[m['status']]).classes('hint q-mb-md')
            ds = putz.dienste('WHERE d.minga_id=?', (mid,), 'ORDER BY t.room, t.title')
            if not ds and m['status'] != 'geplant':
                leer('Keine Minga-Tätigkeiten in diesen Räumen.')
            personen = _personen_optionen() if admin else {}
            for d in ds:
                with ui.row().classes('karte items-center gap-2 no-wrap q-mb-sm'):
                    fertig = d['status'] == 'erledigt'
                    with ui.column().classes('col gap-0'):
                        ui.label(('✅ ' if fertig else '') + f'{d["room"]}: {d["title"]}').classes('text-weight-bold')
                        ui.label(f'ca. {d["estimate"]} min · ' + ((d['done_by_name'] or '') if fertig else (d['person_name'] or 'noch frei'))).classes('hint')
                    if d['status'] == 'geplant':
                        if d['person_id'] != p['id']:
                            ui.button('Mach ich', on_click=lambda d=d: (putz.uebernehmen(d['id'], p), inhalt.refresh())).props('unelevated dense no-caps color=primary')
                        else:
                            ui.button('Abgeben', on_click=lambda d=d: (putz.abgeben(d['id'], p), inhalt.refresh())).props('flat dense no-caps')
                        ui.button('Erledigt', icon='check', on_click=lambda d=d: erledigt_dialog(putz.dienst(d['id']), p, inhalt.refresh)).props('unelevated dense no-caps color=positive')
                        if admin:
                            ui.select({None: '—', **personen}, value=d['person_id'], with_input=True,
                                      on_change=lambda e, d=d: (putz.zuteilen(p, d['id'], e.value), inhalt.refresh())).props('outlined dense').style('min-width: 170px')
        inhalt()
        live(inhalt.refresh)


# ---------- Putzmeldungen (UG Reinigung) ----------
def einmalig_dialog(p: dict, t: dict, nachher) -> None:
    gruppen = {g['name']: g['name'] for g in store.gruppen()}
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('min-width: 360px'):
        ui.label(f'Einmalig vergeben: {t["title"]}').classes('karte-titel')
        ziel = ui.select({'zufall': 'Zufällige Person', 'person': 'Bestimmte Person', 'gruppe': 'Gruppe'}, value='zufall', label='An').props('outlined dense').classes('w-full')
        person = ui.select(_personen_optionen(), with_input=True, label='Person').props('outlined dense').classes('w-full')
        gruppe = ui.select(gruppen, value=next(iter(store.raum_gruppen(t['room'])), None), with_input=True, label='Gruppe').props('outlined dense').classes('w-full')
        person.bind_visibility_from(ziel, 'value', backward=lambda v: v == 'person')
        gruppe.bind_visibility_from(ziel, 'value', backward=lambda v: v == 'gruppe')
        faellig = _datum_feld('Fällig bis', putz.heute() + timedelta(days=7))
        minuten = ui.number('Geschätzte Dauer (Minuten)', value=30, min=1).props('outlined dense').classes('w-full')

        def ok():
            wert = person.value if ziel.value == 'person' else gruppe.value if ziel.value == 'gruppe' else None
            try:
                putz.meldung_einmalig(p, t['id'], ziel.value, wert, _tag_aus(faellig) or putz.heute(), int(minuten.value or 30))
            except (ValueError, PermissionError) as e:
                return _fehler(e)
            dlg.close()
            ui.notify('Vergeben.', type='positive')
            nachher()
        with ui.row().classes('justify-end w-full'):
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
            ui.button('Vergeben', on_click=ok).props('unelevated color=primary no-caps')
    dlg.open()


def regelmaessig_dialog(p: dict, t: dict, nachher) -> None:
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('min-width: 360px'):
        ui.label(f'Als regelmäßige Tätigkeit: {t["title"]}').classes('karte-titel')
        titel_feld = ui.input('Titel', value=t['title']).props('outlined dense').classes('w-full')
        freq = ui.select({k: v for k, v in putz.HAEUFIGKEIT.items()}, value='weekly', label='Häufigkeit').props('outlined dense').classes('w-full')
        tage = ui.number('Alle … Tage', value=14, min=1).props('outlined dense').classes('w-full')
        tage.bind_visibility_from(freq, 'value', backward=lambda v: v == 'interval')
        minuten = ui.number('Geschätzte Dauer (Minuten)', value=30, min=1).props('outlined dense').classes('w-full')
        material = ui.select({m['id']: m['name'] for m in putz.materialien()}, value=[], multiple=True, with_input=True, new_value_mode='add-unique',
                             label='Material').props('outlined dense use-chips').classes('w-full')

        def ok():
            try:
                putz.meldung_zu_taetigkeit(p, t['id'], {'title': titel_feld.value, 'freq': freq.value, 'interval_days': tage.value, 'minutes': minuten.value,
                                                       'materials': material.value or []})
            except (ValueError, PermissionError) as e:
                return _fehler(e)
            dlg.close()
            ui.notify('Tätigkeit angelegt, Meldung abgeschlossen.', type='positive')
            nachher()
        with ui.row().classes('justify-end w-full'):
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
            ui.button('Anlegen', on_click=ok).props('unelevated color=primary no-caps')
    dlg.open()


@ui.page('/putzen/meldungen')
def putzmeldungen_seite(request: Request):
    with seite(request, 'Putzmeldungen') as p:
        if not p:
            return
        if not putz.ist_admin(p):
            ui.label('Diese Seite ist nur für die UG Reinigung.').classes('fehler q-pa-md')
            return

        @ui.refreshable
        def inhalt():
            titel('Putzmeldungen', 'Gemeldeter Putzbedarf: als regelmäßige Tätigkeit übernehmen oder einmalig vergeben.')
            ts = putz.putzmeldungen()
            if not ts:
                leer('Keine offenen Putzmeldungen.')
            for t in ts:
                laufend = putz.dienste("WHERE d.ticket_id=? AND d.status='geplant'", (t['id'],))
                with ui.column().classes('karte gap-1 q-mb-md'):
                    with ui.row().classes('items-center w-full'):
                        ui.link(f'{t["id"]} · {t["title"]}', f'/meldung/{t["id"]}').classes('karte-titel col')
                        ui.label(f'{store.raum_icon(t["room"])} {t["room"]} · {store.melder(t)["name"]} · {datum(t["created"])}').classes('hint')
                    if t['description']:
                        ui.label(t['description'])
                    if laufend:
                        d = laufend[0]
                        ui.label(f'Vergeben an {d["person_name"] or ("Gruppe " + d["group_name"] if d.get("group_name") else "niemand")}, fällig {putz.tag_text(d["due"])}.').classes('hint')
                    with ui.row().classes('gap-2'):
                        ui.button('Regelmäßige Tätigkeit', on_click=lambda t=t: regelmaessig_dialog(p, t, inhalt.refresh)).props('unelevated no-caps color=primary')
                        if not laufend:
                            ui.button('Einmalig vergeben', on_click=lambda t=t: einmalig_dialog(p, t, inhalt.refresh)).props('unelevated no-caps').classes('knopf')
                        ui.button('Abschließen ohne Dienst', on_click=lambda t=t: (putz.meldung_ablehnen(p, t['id'], ''), inhalt.refresh())).props('flat no-caps')
                        ui.button('Ist ein Schaden → Hausmeisterei', on_click=lambda t=t: (putz.meldung_zu_schaden(p, t['id']), inhalt.refresh())).props('flat no-caps')
        inhalt()
        live(inhalt.refresh)


# ---------- Koordination (UG Reinigung) ----------
def automatik_dialog(p: dict, nachher) -> None:
    """Automatik einschalten nur nach Rückfrage: ab dann werden Dienste angelegt, verteilt und per Matrix angekündigt."""
    n = sum(1 for v in putz.vorschau() if v['im_horizont'])
    with ui.dialog() as dlg, ui.card().classes('gap-2').style('max-width: 520px'):
        ui.label('Automatische Planung einschalten?').classes('karte-titel')
        ui.label(f'Ab dann legt das System die regelmäßigen Putzdienste selbst an, verteilt sie zufällig und benachrichtigt '
                 f'die Personen per Matrix. Beim ersten Lauf {"wird" if n == 1 else "werden"} {mz(n, "Dienst", "Dienste")} angelegt.')
        with ui.row().classes('w-full justify-end gap-2'):
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')

            def ein():
                putz.einstellungen_setzen(p, automatik=True)
                dlg.close()
                ui.notify(f'Automatische Planung ist eingeschaltet. {mz(putz.planen(), "Dienst", "Dienste")} angelegt.', type='positive')
                nachher()
            ui.button('Einschalten', on_click=ein).props('unelevated color=primary no-caps')
    dlg.open()


def planung_karte(p: dict, nachher) -> None:
    """Automatik an/aus und Vorschau: was der Planer anlegen würde (zum Start ist die Automatik aus)."""
    an = putz.automatik()
    e = putz.einstellungen()
    with ui.column().classes('karte gap-2 q-mb-md'):
        with ui.row().classes('w-full items-center gap-2'):
            ui.label('🗓️ Automatische Planung').classes('karte-titel col')
            pill('eingeschaltet' if an else 'ausgeschaltet', 's-erledigt' if an else 's-gemeldet')
        if an:
            ui.label(f'Das System legt die regelmäßigen Dienste bis {e["horizont"]} Tage im Voraus an (mindestens {e["vorlauf"]} Tage Vorlauf), '
                     'verteilt sie und benachrichtigt die Personen.').classes('hint')

            def aus():
                putz.einstellungen_setzen(p, automatik=False)
                ui.notify('Automatische Planung ist ausgeschaltet. Bereits eingetragene Dienste bleiben.', type='info')
                nachher()
            with ui.row().classes('gap-2'):
                ui.button('Jetzt planen', on_click=lambda: (ui.notify(f'{mz(putz.planen(), "neuer Dienst", "neue Dienste")} angelegt.'), nachher())) \
                    .props('flat no-caps')
                ui.button('Automatik ausschalten', on_click=aus).props('unelevated no-caps').classes('knopf')
        else:
            ui.label('Noch werden keine Dienste automatisch angelegt oder verteilt. Die Vorschau zeigt, was beim Einschalten passieren würde. '
                     'Putzmeldungen und Minga funktionieren auch ohne Automatik.').classes('hint')
            ui.button('Automatik einschalten …', on_click=lambda: automatik_dialog(p, nachher)).props('unelevated color=primary no-caps')
        vs = putz.vorschau()
        if not vs:
            ui.label('Noch keine regelmäßigen Tätigkeiten erfasst (unter „Putztätigkeiten“).').classes('hint')
            return
        ui.label('Vorschau' + (' (nächster Lauf)' if an else ' – so würde der erste Lauf aussehen')).classes('feld-label q-mt-sm')
        def kurz(d) -> str:
            return putz.tag_text(d, kurz=True)
        zeilen = []
        for v in vs:
            t = v['task']
            if v['offen']:
                termin, stand = kurz(v['offen']['due']), 'schon eingetragen'
            elif not v['termin']:
                termin, stand = '–', 'kein Termin'
            else:
                termin = f'{kurz(v["frueh"])} – {kurz(v["faellig"])}' if v['frueh'] != v['faellig'] else kurz(v['faellig'])
                stand = 'wird angelegt' if v['im_horizont'] else 'später'
            zeilen.append({'id': t['id'], 'taetigkeit': f'{t["room"]}: {t["title"]}', 'haeufigkeit': putz.haeufigkeit_text(t),
                           'termin': termin, 'danach': ', '.join(kurz(x) for x in v['folgende']),
                           'dauer': putz.minuten_text(t['minutes']), 'personen': v['kandidaten'], 'stand': stand})
        ui.table(columns=[{'name': 'taetigkeit', 'label': 'Tätigkeit', 'field': 'taetigkeit', 'align': 'left', 'sortable': True},
                          {'name': 'haeufigkeit', 'label': 'Häufigkeit', 'field': 'haeufigkeit', 'align': 'left'},
                          {'name': 'termin', 'label': 'Erster Termin', 'field': 'termin', 'align': 'left'},
                          {'name': 'danach', 'label': 'Weitere Termine', 'field': 'danach', 'align': 'left'},
                          {'name': 'dauer', 'label': 'Dauer', 'field': 'dauer', 'align': 'right', 'style': 'white-space: nowrap'},
                          {'name': 'personen', 'label': 'In Frage', 'field': 'personen', 'align': 'right'},
                          {'name': 'stand', 'label': 'Stand', 'field': 'stand', 'align': 'left'}],
                 rows=zeilen, row_key='id', pagination=25).props('flat dense wrap-cells').classes('w-full')
        n = sum(1 for v in vs if v['im_horizont'] and not v['offen'])
        ui.label(f'{mz(n, "Dienst", "Dienste")} {"würden" if not an and n != 1 else "würde" if not an else "werden"} jetzt angelegt. '
                 '„In Frage“: Personen im Pool ohne Ausnahme, Pause oder „kann ich nicht“.').classes('hint')


@ui.page('/putzen/koordination')
def koordination_seite(request: Request):
    with seite(request, 'Koordination Putzen') as p:
        if not p:
            return
        if not putz.ist_admin(p):
            ui.label('Diese Seite ist nur für die UG Reinigung.').classes('fehler q-pa-md')
            return

        @ui.refreshable
        def inhalt():
            titel('Koordination Putzen', 'UG Reinigung: unverteilte und überfällige Dienste, Minga, Ausnahmen, Sperrzeiten, Einstellungen.')
            planung_karte(p, inhalt.refresh)
            offen = putz.offene_dienste()
            problem = [d for d in offen if not d['person_id'] or d['ueberfaellig']]
            with ui.column().classes('karte gap-2 q-mb-md'):
                ui.label(f'⚠️ Unverteilt oder überfällig ({len(problem)})').classes('karte-titel')
                dienste_liste(problem, p, inhalt.refresh, 'Alles verteilt, nichts überfällig.')
                ui.label('Zuteilen: Dienst öffnen und unten „Zuteilen“ wählen.').classes('hint')
            with ui.column().classes('karte gap-2 q-mb-md'):
                ui.label('🎉 Minga').classes('karte-titel')
                for m in putz.mingas()[:8]:
                    ui.link(f'{putz.tag_text(m["date"])} · {m["title"]} ({m["status"]})', f'/putzen/minga/{m["id"]}')
                with ui.row().classes('w-full gap-2 items-end'):
                    mt = ui.input('Titel', value='Frühjahrsputz').props('outlined dense').classes('col')
                    md = _datum_feld('Datum', putz.heute())
                    md.classes(remove='w-full').classes('col')
                mr = ui.select({r['name']: r['name'] for r in putz.putz_raeume()}, value=[], multiple=True, label='Räume (leer = alle)').props('outlined dense use-chips').classes('w-full')
                mv = ui.checkbox('Aufgaben beim Aktivieren zufällig verteilen (sonst unverteilt)', value=True)

                def minga_neu():
                    try:
                        mid = putz.minga_anlegen(p, mt.value, _tag_aus(md) or putz.heute(), mr.value or [], mv.value)
                    except ValueError as e:
                        return _fehler(e)
                    ui.navigate.to(f'/putzen/minga/{mid}')
                ui.button('Minga anlegen', on_click=minga_neu).props('unelevated color=primary no-caps')
            with ui.column().classes('karte gap-2 q-mb-md'):
                ui.label('🙅 Ausnahmen und Pausen').classes('karte-titel')
                for x in putz.ausgenommene():
                    with ui.row().classes('items-center gap-2'):
                        ui.label(f'{x["name"]}: ausgenommen{" bis " + putz.tag_text(x["cleaning_exempt_until"]) if x["cleaning_exempt_until"] else ""}'
                                 f'{" – " + x["cleaning_exempt_reason"] if x["cleaning_exempt_reason"] else ""}')
                        ui.button('Aufheben', on_click=lambda x=x: (putz.ausnahme_setzen(p, x['id'], False), inhalt.refresh())).props('flat dense no-caps')
                for x in putz.pausierende():
                    ui.label(f'{x["name"]}: Pause {putz.tag_text(x["cleaning_pause_from"])} – {putz.tag_text(x["cleaning_pause_until"])}').classes('hint')
                with ui.row().classes('w-full gap-2 items-end'):
                    ap = ui.select(_personen_optionen(), with_input=True, label='Person').props('outlined dense').classes('col')
                    ag = ui.input('Grund').props('outlined dense').classes('col')
                    ab = _datum_feld('Bis (optional)')
                    ab.classes(remove='w-full').classes('col')
                ui.button('Ausnehmen', on_click=lambda: (putz.ausnahme_setzen(p, ap.value, True, ag.value or '', _tag_aus(ab)), inhalt.refresh()) if ap.value else None
                          ).props('unelevated color=primary no-caps')
            with ui.column().classes('karte gap-2 q-mb-md'):
                ui.label('🚧 Sperrzeiten (kein Putzplan)').classes('karte-titel')
                for s in putz.sperrzeiten(nur_kommende=True):
                    with ui.row().classes('items-center gap-2'):
                        ui.label(f'{s["title"]}: {putz.tag_text(s["date_from"])} – {putz.tag_text(s["date_until"])}')
                        ui.button(icon='delete', on_click=lambda s=s: (putz.sperrzeit_loeschen(p, s['id']), inhalt.refresh())).props('flat dense round')
                with ui.row().classes('w-full gap-2 items-end'):
                    st = ui.input('Titel', value='Weihnachten').props('outlined dense').classes('col')
                    sv = _datum_feld('Von')
                    sb = _datum_feld('Bis')
                    sv.classes(remove='w-full').classes('col')
                    sb.classes(remove='w-full').classes('col')

                def sperre():
                    if not (_tag_aus(sv) and _tag_aus(sb)):
                        return ui.notify('Bitte Von und Bis angeben.', type='warning')
                    try:
                        putz.sperrzeit_anlegen(p, st.value, _tag_aus(sv), _tag_aus(sb))
                    except ValueError as e:
                        return _fehler(e)
                    inhalt.refresh()
                ui.button('Sperrzeit anlegen', on_click=sperre).props('unelevated color=primary no-caps')
            e = putz.einstellungen()
            with ui.column().classes('karte gap-2 q-mb-md'):
                ui.label('⚙️ Einstellungen').classes('karte-titel')
                with ui.row().classes('w-full gap-2'):
                    uhr = ui.select({h: f'{h:02d}:00' for h in range(24)}, value=e['erinnerung_uhrzeit'], label='Tägliche Erinnerung (überfällig) um').props('outlined dense').classes('col')
                    lager = ui.select({r['name']: r['name'] for r in store.raeume()} | {e['lager_raum']: e['lager_raum']}, value=e['lager_raum'], label='Lager').props('outlined dense').classes('col')
                with ui.row().classes('w-full gap-2'):
                    vorlauf = ui.number('Vorlauf (Tage)', value=e['vorlauf'], min=0).props('outlined dense').classes('col')
                    horizont = ui.number('Horizont (Tage)', value=e['horizont'], min=1).props('outlined dense').classes('col')
                    gtage = ui.number('Gruppe: zurück nach (Tagen)', value=e['gruppe_tage'], min=1).props('outlined dense').classes('col')

                def speichern():
                    putz.einstellungen_setzen(p, erinnerung_uhrzeit=uhr.value, lager_raum=lager.value, vorlauf=int(vorlauf.value or 0),
                                              horizont=int(horizont.value or 14), gruppe_tage=int(gtage.value or 3))
                    ui.notify('Gespeichert.', type='positive')
                ui.button('Einstellungen speichern', on_click=speichern).props('unelevated color=primary no-caps')
        inhalt()


def nav_text(p: dict) -> list[tuple[str, str, str, int, bool]]:
    """Einträge für die Navigation: (Ziel, Symbol, Text, Zahl, Alarm)."""
    if not settings.putz_enabled:
        return []
    meine = putz.meine_dienste(p['id'])
    eintraege = [('/putzen', '🧹', 'Meine Putzdienste', len(meine), any(d['ueberfaellig'] for d in meine)),
                 ('/putzen/alle', '📋', 'Alle offenen Dienste', 0, False),
                 ('/putzen/raeume', '🧽', 'Putztätigkeiten', 0, False),
                 ('/putzen/material', '🧴', 'Putzmaterial', 0, False),
                 ('/putzen/statistik', '📊', 'Putz-Statistik', 0, False),
                 ('/putzen/profil', '⚙️', 'Putz-Profil', 0, False)]
    if putz.ist_admin(p):
        eintraege += [('/putzen/meldungen', '📮', 'Putzmeldungen', len(putz.putzmeldungen()), True),
                      ('/putzen/koordination', '🗂️', 'Koordination Putzen', len(putz.unverteilte_dienste()), True)]
    return eintraege

