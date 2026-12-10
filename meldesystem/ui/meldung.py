"""Eine Meldung: Ansicht für die meldende Person (und Mitwohnende, Ansprechpersonen) und für die Hausmeisterei."""
from datetime import datetime

from fastapi import Request
from nicegui import ui

from .. import store, texts
from ..config import settings
from ..domain import DRINGLICHKEIT, ERFOLG_SPRUECHE, GEWERKE, KONTAKT, STATUS, datum, kb, reihe, vorname, zeit
from .layout import dringlichkeit_chip, gw_chip, leer, live, seite, stand_chip
from .mieter import ort_auswahl, zusatz_auswahl

ART_TEXT = {'mieter': 'Meldende Person', 'hm': 'Hausmeisterei', 'hv': 'Hausverwaltung', 'system': 'System'}
ART_ICON = {'mieter': 'person', 'hm': 'handyman', 'hv': 'apartment', 'system': 'settings'}


def dokument_dialog(did: str) -> None:
    d = store.dokument(did)
    if not d:
        return
    with ui.dialog() as dlg, ui.card().classes('q-pa-md').style('max-width: 760px; width: 100%'):
        ui.label(d['subject'] or ('Email' if d['kind'] == 'email' else 'Nachricht')).classes('text-h6')
        ui.label(f'{"Von" if d["incoming"] else "An"}: {d["sender"] if d["incoming"] else d["recipient"]} · {zeit(d["at"])}').classes('text-xs text-muted')
        if d['delivery_status']:
            ui.label({'offen': 'wird gesendet …', 'gesendet': f'gesendet ({d["delivery_info"]})', 'nur_gespeichert': 'nur gespeichert, nicht versendet',
                      'fehler': f'Fehler beim Senden: {d["delivery_info"]}'}.get(d['delivery_status'], d['delivery_status'])).classes('text-xs text-muted')
        ui.separator()
        ui.html(f'<pre class="mailtext">{_esc(d["body"])}</pre>', sanitize=False).classes('w-full')
        for a in d['anhaenge']:
            ui.link(f'📎 {a["name"]} ({kb(a["size"])})', f'/datei/{a["id"]}', new_tab=True)
        ui.button('Schließen', on_click=dlg.close).props('flat no-caps')
    dlg.open()


def _esc(s: str) -> str:
    import html
    return html.escape(s or '')


def verlauf_anzeigen(t: dict, hm: bool) -> None:
    for e in reversed(store.verlauf(t['id'])):
        if not hm and e['kind'] == 'system' and e['text'].startswith(('Email von Hand', 'Antwort der Hausverwaltung automatisch')):
            continue
        with ui.row().classes(f'verlauf-{e["kind"]} w-full q-pl-sm q-py-xs no-wrap items-start'):
            ui.icon(ART_ICON.get(e['kind'], 'circle'), size='xs').classes('q-mt-xs').style('color: var(--icon)')
            with ui.column().classes('gap-0 col'):
                ui.label(f'{e["who"]} · {zeit(e["at"])}').classes('text-xs text-muted')
                ui.label(e['text']).classes('text-sm').style('white-space: pre-wrap')
                if e['document_id'] and (hm or e['kind'] != 'hv'):
                    ui.link('Email/Nachricht ansehen', '#').classes('text-xs').on('click.prevent', lambda did=e['document_id']: dokument_dialog(did))


def anhaenge_anzeigen(t: dict) -> None:
    an = store.anhaenge(t['id'])
    if not an:
        return
    with ui.row().classes('gap-2'):
        for a in an:
            with ui.link(target=f'/datei/{a["id"]}', new_tab=True).classes('no-underline'):
                if a['mime'].startswith('image/'):
                    ui.element('img').props(f'src=/datei/{a["id"]} alt="{_esc(a["name"])}" loading=lazy').classes('vorschau')
                else:
                    ui.chip(f'{a["name"]} ({kb(a["size"])})', icon='attach_file').props('outline')


def kopf(t: dict) -> None:
    m = store.melder(t)
    with ui.row().classes('w-full items-start no-wrap gap-3'):
        ui.label(store.raum_icon(t['room'])).classes('text-h4')
        with ui.column().classes('gap-1 col'):
            ui.label(t['title']).classes('text-h5 titel')
            with ui.row().classes('gap-1 items-center'):
                ui.label(t['id']).classes('text-muted text-sm')
                stand_chip(t['status'])
                if t['status'] != 'erledigt':
                    dringlichkeit_chip(t['urgency'])
                if t.get('warranty'):
                    gw_chip()
    with ui.grid(columns='auto 1fr').classes('gap-x-4 gap-y-1 text-sm q-mt-sm'):
        for k, v in [('Ort', t['room'] + (f', Top {t["top"]}' if store.ist_top_ort(t['room']) and t['top'] else '')),
                     ('Zuständig', store.raum(t['room']).get('group_name') or ''),
                     ('Gemeldet', f'von {m["name"]} am {datum(t["created"])}' + {'matrix': ' (über Matrix)', 'email': ' (per Email)'}.get(t['source'], '')),
                     ('Ansprechperson', store.ansprech_text(t)), ('Erreichbar über', ', '.join(KONTAKT[k] for k in store.kontaktwege(t))),
                     ('Zusätzlich informiert', reihe([z['name'] for z in store.zusatz_personen(t)])),
                     ('Nummer der HV', t['hv_nr'])]:
            if v:
                ui.label(k).classes('text-muted')
                ui.label(v)


@ui.page('/meldung/{tid}')
def meldung_seite(request: Request, tid: str):
    t = store.meldung(tid)
    with seite(request, tid) as p:
        if not p:
            return
        if not t or not store.sichtbar(t, p):
            leer('Diese Meldung gibt es nicht, oder Du darfst sie nicht sehen.')
            return
        hm = store.ist_hm(p)
        if hm:
            store.als_gesehen(t)

        @ui.refreshable
        def inhalt():
            x = store.meldung(tid)
            if hm:
                hm_ansicht(x, p, inhalt.refresh)
            else:
                mieter_ansicht(x, p, inhalt.refresh)
        inhalt()
        live(inhalt.refresh)


# ---------- meldende Person ----------
def mieter_ansicht(t: dict, p: dict, neu) -> None:
    eigen = store.gehoert_zu(t, p['id']) or store.wohnt_mit(t, p)
    with ui.card().classes('w-full q-pa-md'):
        kopf(t)
        if t['description']:
            ui.label(t['description']).classes('q-mt-md').style('white-space: pre-wrap')
        anhaenge_anzeigen(t)
        if t['status'] == 'erledigt' and t['closed_at']:
            ui.label(f'{ERFOLG_SPRUECHE[hash(t["id"]) % len(ERFOLG_SPRUECHE)]}! Abgeschlossen am {datum(t["closed_at"])}.').classes('erfolg q-pa-sm q-mt-md')
    if eigen:
        with ui.row().classes('gap-2'):
            if store.bearbeitbar(t):
                ui.button('Bearbeiten', icon='edit', on_click=lambda: bearbeiten_dialog(t, p)).props('outline no-caps')
            if t['status'] != 'erledigt':
                ui.button('Ist erledigt', icon='check', on_click=lambda: erledigt_dialog(t, p)).props('unelevated color=positive no-caps')
            else:
                ui.button('Wieder öffnen', icon='replay', on_click=lambda: oeffnen_dialog(t, p)).props('outline no-caps')
            ui.button('Fotos hinzufügen', icon='add_a_photo', on_click=lambda: dateien_dialog(t, p, False)).props('outline no-caps')
        with ui.card().classes('w-full q-pa-md'):
            ui.label('Nachricht an die Hausmeisterei').classes('text-weight-bold')
            notiz = ui.textarea(placeholder='Neues, Termine, Rückfragen …').props('outlined autogrow').classes('w-full')
            ui.button('Senden', icon='send', on_click=lambda: (store.notiz_an_hm(t, p, notiz.value), ui.notify('Gesendet.')) if (notiz.value or '').strip() else None
                      ).props('unelevated color=primary no-caps')
    with ui.card().classes('w-full q-pa-md'):
        ui.label('Verlauf').classes('text-weight-bold')
        verlauf_anzeigen(t, False)


def bearbeiten_dialog(t: dict, p: dict) -> None:
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('width: 600px; max-width: 100%'):
        ui.label('Meldung bearbeiten').classes('text-h6')
        titel = ui.input('Titel', value=t['title']).props('outlined').classes('w-full')
        text = ui.textarea('Beschreibung', value=t['description']).props('outlined autogrow').classes('w-full')
        ort = ui.select(ort_auswahl(), label='Ort', value=t['room'], with_input=True).props('outlined').classes('w-full')
        dring = ui.radio({n: d['lang'] for n, d in DRINGLICHKEIT.items()}, value=t['urgency']).props('dense')
        if t['prio_locked']:
            dring.disable()
            ui.label('Die Dringlichkeit hat die Hausmeisterei festgelegt.').classes('text-xs text-muted')
        kontakt = ui.select(KONTAKT, value=store.kontaktwege(t), multiple=True, label='Erreichbar über').props('outlined dense use-chips').classes('w-full')
        zusatz = zusatz_auswahl(t['reporter_id'], t.get('zusatz') or [])
        with ui.row():
            ui.button('Speichern', on_click=lambda: (store.mieter_bearbeiten(t, p, titel.value, text.value, ort.value, dring.value, kontakt.value, zusatz.value or []),
                                                     dlg.close())).props('unelevated color=primary no-caps')
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
    dlg.open()


def erledigt_dialog(t: dict, p: dict) -> None:
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('width: 480px; max-width: 100%'):
        ui.label('Ist das Problem gelöst?').classes('text-h6')
        notiz = ui.input('Was ist passiert? (freiwillig)').props('outlined').classes('w-full')
        with ui.row():
            ui.button('Ja, abschließen', on_click=lambda: (store.abschliessen_durch_melder(t, p, notiz.value), dlg.close())).props('unelevated color=positive no-caps')
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
    dlg.open()


def oeffnen_dialog(t: dict, p: dict) -> None:
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('width: 480px; max-width: 100%'):
        ui.label('Meldung wieder öffnen').classes('text-h6')
        notiz = ui.input('Was ist wieder los?').props('outlined').classes('w-full')
        with ui.row():
            ui.button('Wieder öffnen', on_click=lambda: (store.wieder_oeffnen(t, p, notiz.value), dlg.close())).props('unelevated color=primary no-caps')
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
    dlg.open()


def dateien_dialog(t: dict, p: dict, als_hm: bool) -> None:
    dateien: list = []
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('width: 480px; max-width: 100%'):
        ui.label('Dateien hinzufügen').classes('text-h6')

        async def hoch(e):
            dateien.append((await e.file.read(), e.file.name, e.file.content_type or 'application/octet-stream'))
        ui.upload(multiple=True, auto_upload=True, on_upload=hoch, max_file_size=settings.max_upload_mb * 1024 * 1024).props('flat bordered').classes('w-full')

        def fertig():
            if dateien:
                try:
                    store.anhaenge_hinzufuegen(t, dateien, p, als_hm)
                except ValueError as f:
                    ui.notify(str(f), type='negative')
            dlg.close()
        with ui.row():
            ui.button('Hinzufügen', on_click=fertig).props('unelevated color=primary no-caps')
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
    dlg.open()


# ---------- Hausmeisterei ----------
def hm_ansicht(t: dict, p: dict, neu) -> None:
    with ui.row().classes('w-full gap-4 items-start'):
        with ui.column().classes('col-12 col-md gap-3'):
            with ui.card().classes('w-full q-pa-md'):
                kopf(t)
                if t['description']:
                    ui.label(t['description']).classes('q-mt-md').style('white-space: pre-wrap')
                anhaenge_anzeigen(t)
                if t['closed_by']:
                    wer = store.person(t['closed_by'])
                    ui.label(f'Abgeschlossen von {wer["name"] if wer else "?"} am {datum(t["closed_at"])}{": " + t["closed_note"] if t["closed_note"] else ""}').classes('erfolg q-pa-sm q-mt-sm')
            erstmeldung = not store.hv_nachricht_raus(t)
            gleiche = [x for x in store.meldungen("WHERE status<>'erledigt' AND trade=? AND id<>?", (t['trade'], t['id']))]
            with ui.row().classes('gap-2 items-center'):
                if erstmeldung:
                    ui.button('An die Hausverwaltung melden', icon='send', on_click=lambda: hv_dialog([t], p)).props('unelevated color=primary no-caps')
                else:
                    ui.button('Nachricht an die Hausverwaltung', icon='send', on_click=lambda: hv_dialog([t], p)).props('unelevated color=primary no-caps')
                    if gleiche:
                        # Bündeln erst nach der Erstmeldung (Beschluss Hausmeistereitreffen)
                        ui.button(f'Alle {len(gleiche) + 1} für {t["trade"]} bündeln', icon='engineering',
                                  on_click=lambda: hv_dialog([store.meldung(t['id']), *gleiche], p)).props('outline no-caps')
                ui.button(f'Nachricht an {store.melder(t)["vorname"]}', icon='chat', on_click=lambda: melder_dialog(t, p)).props('outline no-caps')
                ui.button('Hausmeister machen das', icon='handyman', on_click=lambda: massnahme_dialog(t, p)).props('outline no-caps')
                with ui.button('An die Reinigung weiterleiten', icon='cleaning_services').props('outline no-caps disable'):
                    ui.tooltip('Kommt später: eigene Meldeliste für die Reinigung')
                ui.button('Gespräch eintragen', icon='call', on_click=lambda: gespraech_dialog(t, p)).props('outline no-caps')
                ui.button('Nachricht an weitere', icon='forward_to_inbox', on_click=lambda: weitere_dialog(t, p)).props('outline no-caps')
                ui.button('Dateien', icon='attach_file', on_click=lambda: dateien_dialog(t, p, True)).props('flat no-caps')
            if erstmeldung:
                ui.label('Erstmeldung an die Hausverwaltung. Bündeln mit anderen Meldungen ist erst nach dem Versand möglich. '
                         'Das Weiterleiten an die Reinigung kommt später.').classes('text-xs text-muted')
            zusammenfassung_karte(t)
            with ui.card().classes('w-full q-pa-md'):
                ui.label('Verlauf').classes('text-weight-bold')
                verlauf_anzeigen(t, True)
        with ui.column().classes('col-12 col-md-4 gap-3'):
            einstellungen_karte(t, p)
            ansprech_karte(t, p)
            massnahmen_karte(t, p)
            followup_karte(t, p)
            gespraeche = store.gespraeche(t['id'])
            if gespraeche:
                with ui.card().classes('w-full q-pa-md'):
                    ui.label('Gesprächsprotokoll').classes('text-weight-bold')
                    for g in gespraeche:
                        ui.label(f'{datum(g["at"])} · {g["by_name"]} mit {g["partner"] or g["partner_kind"]}').classes('text-xs text-muted')
                        ui.label(g['text']).classes('text-sm').style('white-space: pre-wrap')


def einstellungen_karte(t: dict, p: dict) -> None:
    with ui.card().classes('w-full q-pa-md gap-2'):
        ui.label('Bearbeitung').classes('text-weight-bold')
        ui.select(STATUS, label='Stand', value=t['status'], on_change=lambda e: store.stand_setzen(t, e.value, p)).props('outlined dense').classes('w-full')
        ui.select({n: d['lang'] for n, d in DRINGLICHKEIT.items()}, label='Dringlichkeit', value=t['urgency'],
                  on_change=lambda e: store.dringlichkeit_setzen(t, e.value, p)).props('outlined dense').classes('w-full')
        if t['prio_change_at']:
            ui.label(f'{store.melder(t)["vorname"]} wird in 2 Minuten über die neue Dringlichkeit informiert.').classes('text-xs text-muted')
        ui.select(GEWERKE, label='Gewerk', value=t['trade'] if t['trade'] in GEWERKE else 'Sonstiges',
                  on_change=lambda e: store.feld_setzen(t, 'trade', e.value, p)).props('outlined dense').classes('w-full')
        ui.select(ort_auswahl(), label='Ort', value=t['room'], with_input=True,
                  on_change=lambda e: store.feld_setzen(t, 'room', e.value, p)).props('outlined dense').classes('w-full')
        hvnr = ui.input('Nummer der HV', value=t['hv_nr']).props('outlined dense').classes('w-full')
        hvnr.on('blur', lambda: store.feld_setzen(t, 'hv_nr', (hvnr.value or '').strip(), p))
        with ui.row().classes('items-center no-wrap w-full'):
            tage = ui.number('HV-Erinnerung nach Tagen', value=t['hv_reminder_days'], min=1, max=90).props('outlined dense').classes('col')
            tage.on('blur', lambda: store.feld_setzen(t, 'hv_reminder_days', int(tage.value or 7), p, f'Erinnerung an die HV nach {int(tage.value or 7)} Tagen.'))
            ui.switch('Pause', value=bool(t['hv_reminder_paused']), on_change=lambda e: store.hv_erinnerung_pausieren(t, e.value, p))
        ui.switch('🛡️ Gewährleistung GU', value=bool(t.get('warranty')), on_change=lambda e: store.gewaehrleistung_setzen(t, e.value, p))
        ui.label('Fällt unter die Gewährleistung des Generalunternehmers, Reparatur bis Ende Juni 2029. Keine Erinnerungen an die SAG.'
                 if t.get('warranty') else 'Markieren, wenn der Mangel unter die Gewährleistung des Generalunternehmers fällt (Reparatur bis Ende Juni 2029).'
                 ).classes('text-xs text-muted')
        ui.button('Beschreibung ändern', icon='edit', on_click=lambda: beschreibung_dialog(t, p)).props('flat dense no-caps')


def ansprech_karte(t: dict, p: dict) -> None:
    """Ansprechperson für HV und Firmen, mit alternativer Kontaktperson nur für diese Meldung."""
    with ui.card().classes('w-full q-pa-md gap-2'):
        ui.label('Ansprechperson für HV und Firmen').classes('text-weight-bold')
        ui.label(store.ansprech_text(t)).classes('text-sm')
        if t.get('alt_name'):
            ui.checkbox(f'Alternative Kontaktperson {"aktiv" if t["alt_active"] else "deaktiviert"}: {t["alt_name"]}', value=bool(t['alt_active']),
                        on_change=lambda e: store.alt_kontakt_aktiv(t, e.value, p)).props('dense')
        with ui.expansion('Andere Kontaktperson ändern' if t.get('alt_name') else 'Andere Kontaktperson angeben', icon='person').classes('w-full text-sm'):
            namen = [x['name'] for x in store.mitglieder()]
            name = ui.select(namen, value=t.get('alt_name') or None, label='Name aus dem Haus oder frei eintippen', with_input=True,
                             new_value_mode='add-unique').props('outlined dense').classes('w-full')
            tel = ui.input('Telefon (bei Personen aus dem Haus automatisch)', value=t.get('alt_phone') or '').props('outlined dense').classes('w-full')
            with ui.row():
                ui.button('Speichern', on_click=lambda: store.alt_kontakt_setzen(t, name.value, tel.value or '', p) if (name.value or '').strip()
                          else ui.notify('Bitte einen Namen angeben.', type='warning')).props('unelevated color=primary no-caps dense')
                if t.get('alt_name'):
                    ui.button('Entfernen', on_click=lambda: store.alt_kontakt_entfernen(t, p)).props('flat no-caps dense')


def beschreibung_dialog(t: dict, p: dict) -> None:
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('width: 600px; max-width: 100%'):
        titel = ui.input('Titel', value=t['title']).props('outlined').classes('w-full')
        text = ui.textarea('Beschreibung', value=t['description']).props('outlined autogrow').classes('w-full')

        def speichern():
            store.feld_setzen(t, 'title', titel.value.strip(), p)
            store.beschreibung_aendern(store.meldung(t['id']), text.value, p)
            dlg.close()
        with ui.row():
            ui.button('Speichern', on_click=speichern).props('unelevated color=primary no-caps')
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
    dlg.open()


def zusammenfassung_karte(t: dict) -> None:
    z = texts.zusammenfassung(t)
    with ui.card().classes('w-full q-pa-md bg-tint'):
        ui.label('Auf einen Blick').classes('text-weight-bold')
        for s in z['quintessenz']:
            ui.label(s).classes('text-sm')
        ui.label(f'Nächster Schritt: {z["naechst"]}').classes('text-sm text-weight-bold q-mt-xs')
        if z['faeden']:
            with ui.expansion(f'Fäden ({len(z["faeden"])})').classes('w-full text-sm'):
                for f in z['faeden']:
                    ui.label(f'{f["tag"]} {f["titel"]}').classes('text-weight-medium')
                    ui.label(f['inhalt']).classes('text-muted')
                    if f.get('reaktion'):
                        ui.label(f'↳ {f["reaktion"]["titel"]}: {f["reaktion"]["inhalt"]}')
                    if f.get('wartet'):
                        ui.label(f'↳ {f["wartet"]}').classes('text-muted')


def massnahmen_karte(t: dict, p: dict) -> None:
    ms = store.massnahmen(t['id'])
    if not ms:
        return
    with ui.card().classes('w-full q-pa-md gap-1'):
        ui.label('Hausmeister machen das').classes('text-weight-bold')
        for m in ms:
            wer = reihe([(store.person(i) or {}).get('name', '') for i in m['assignees'].split(',') if i])
            ui.checkbox(f'{wer or m["by_name"]}: {m["what"] or "kümmert sich"}{", bis " + zeit(m["due"]) if m["due"] else ""}', value=bool(m['done_at']),
                        on_change=lambda e, mid=m['id']: store.massnahme_erledigt(mid, p, e.value)).props('dense')


def followup_karte(t: dict, p: dict) -> None:
    fs = [f for f in store.followups(t['id']) if not f['done_at']]
    if not fs:
        return
    with ui.card().classes('w-full q-pa-md gap-1'):
        ui.label('Warten auf Antwort').classes('text-weight-bold')
        for f in fs:
            with ui.row().classes('items-center no-wrap w-full'):
                ui.label(f'{f["recipient"]} (seit {datum(f["at"])})').classes('col text-sm')
                ui.button('Antwort ist da', on_click=lambda fid=f['id']: store.followup_erledigt(fid, p)).props('flat dense no-caps')


def ton_editor(erzeugen, toene: list[str]) -> ui.textarea:
    """Textfeld mit Vorschlägen in mehreren Tonarten; der Text bleibt frei bearbeitbar."""
    with ui.row().classes('items-center gap-1'):
        ui.label('Vorschlag:').classes('text-xs text-muted')
        tg = ui.toggle({i: x for i, x in enumerate(toene)}, value=0).props('dense no-caps size=sm')
    text = ui.textarea(value=erzeugen(0)).props('outlined autogrow').classes('w-full')
    tg.on_value_change(lambda e: text.set_value(erzeugen(e.value)))
    return text


def hv_dialog(ts: list[dict], p: dict, nachfassen: bool | None = None) -> None:
    """Email an die Hausverwaltung: eine oder mehrere Meldungen, mit Anhängen."""
    e = store.einstellungen()
    if nachfassen is None:
        nachfassen = all(t['hv_mail_sent'] for t in ts)
    with ui.dialog().props('maximized-on-mobile') as dlg, ui.card().classes('q-pa-md gap-2').style('width: 820px; max-width: 100%'):
        ui.label(f'{"Nachfrage" if nachfassen else "Meldung"} an die Hausverwaltung').classes('text-h6')
        an = ui.input('An', value=e['hvEmail']).props('outlined dense').classes('w-full')
        if not e['hvEmail']:
            ui.label('HV_EMAIL ist nicht gesetzt: bitte die Adresse der Hausverwaltung eintragen.').classes('hinweis q-pa-xs text-xs')
        betreff = ui.input('Betreff', value=texts.hv_betreff(ts, nachfassen)).props('outlined dense').classes('w-full')
        if len(ts) == 1 and nachfassen:
            text = ton_editor(lambda v: texts.hv_einzel(ts[0], p['name'], v), texts.TOENE)
        else:
            text = ton_editor(lambda v: texts.hv_sammel(ts, p['name'], v, nachfassen), texts.TOENE)
        alle = [a for t in ts for a in store.anhaenge(t['id'])]
        auswahl = {a['id'] for a in alle if not nachfassen}
        if alle:
            ui.label('Anhänge').classes('text-weight-bold text-sm')
            for a in alle:
                ui.checkbox(f'{a["name"]} ({kb(a["size"])}, {a["ticket_id"]})', value=a['id'] in auswahl,
                            on_change=lambda ev, aid=a['id']: auswahl.add(aid) if ev.value else auswahl.discard(aid)).props('dense')
        tage = ui.number('Erinnern, wenn keine Antwort kommt, nach Tagen', value=7, min=1, max=60).props('outlined dense').classes('w-full').style('max-width: 360px')

        def senden():
            if not (an.value or '').strip():
                ui.notify('Bitte eine Email-Adresse eintragen.', type='warning')
                return
            erst = [t['id'] for t in ts if not store.hv_nachricht_raus(store.meldung(t['id']) or t)]
            store.an_hv_senden([t['id'] for t in ts], an.value.strip(), betreff.value, text.value, sorted(auswahl), p,
                               'Nachfrage' if nachfassen else 'Meldung', int(tage.value or 7))
            ui.notify(f'Email an die Hausverwaltung {"wird gesendet" if settings.smtp_enabled else "gespeichert (SMTP ist nicht eingerichtet)"}.', type='positive')
            dlg.close()
            if erst and not nachfassen:
                info_dialog(erst, p, f'{"Gebündelte Email" if len(ts) > 1 else "Erstmeldung"} an die Hausverwaltung gesendet.')
        with ui.row():
            ui.button('Senden', icon='send', on_click=senden).props('unelevated color=primary no-caps')
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
    dlg.open()


def info_dialog(ids: list[str], p: dict, kopf: str) -> None:
    """Nach der Erstmeldung an die HV: Vorschlag, die Betroffenen zu informieren. Nichts geht automatisch raus."""
    liste = store.info_empfaenger(ids)
    if not liste:
        return
    gewaehlt = set(range(len(liste)))
    with ui.context.client.content, ui.dialog().props('persistent') as dlg, ui.card().classes('q-pa-md gap-2').style('width: 680px; max-width: 100%'):
        ui.label('Betroffene informieren?').classes('text-h6')
        ui.label(f'{kopf} Vorschlag: die Betroffenen informieren. Abwählen, wer nichts bekommen soll, Text anpassen und senden, '
                 'oder „Nicht senden“.').classes('text-sm')
        for i, x in enumerate(liste):
            ui.checkbox(f'{x["person"]["name"]} · {x["rolle"]} · {x["ticket"]["id"]}{" · Telefonnummer geht an die HV" if x["tel"] else ""}', value=True,
                        on_change=lambda e, i=i: gewaehlt.add(i) if e.value else gewaehlt.discard(i)).props('dense')
        ui.label('Platzhalter: {Vorname}, {Ticket}, {Titel}, {Telefonsatz} (nur bei der Person, deren Nummer an die HV geht)').classes('text-xs text-muted')
        text = ui.textarea(value=texts.info_nach_hv(p['name'])).props('outlined autogrow').classes('w-full')

        def senden():
            n = store.betroffene_informieren([liste[i] for i in sorted(gewaehlt)], text.value, p)
            ui.notify(f'{n} {"Nachricht" if n == 1 else "Nachrichten"} gesendet.' if n else 'Keine Nachricht gesendet.', type='positive' if n else 'info')
            dlg.close()
        with ui.row():
            ui.button('Senden', icon='send', on_click=senden).props('unelevated color=primary no-caps')
            ui.button('Nicht senden', on_click=lambda: (ui.notify('Keine Nachricht gesendet.'), dlg.close())).props('flat no-caps')
    dlg.open()


def melder_dialog(t: dict, p: dict) -> None:
    m = store.melder(t)
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('width: 680px; max-width: 100%'):
        ui.label(f'Nachricht an {m["name"]}').classes('text-h6')
        zusatz = store.zusatz_personen(t)
        ui.label(f'Geht über {" und ".join(KONTAKT[k] for k in store.kontaktwege(t))}, wie bei der Meldung gewählt.'
                 + (f' Geht auch an {reihe([z["name"] for z in zusatz])} (zusätzliche Kontaktperson).' if zusatz else '')).classes('text-xs text-muted')
        betreff = ui.input('Betreff', value=f'Deine Meldung {t["id"]}: {t["title"]}').props('outlined dense').classes('w-full')
        text = ton_editor(lambda v: texts.mieter(t, p['name'], v), texts.TOENE[:2] + ['knapp mit Ausblick'])

        def senden():
            store.an_melder_senden(t, betreff.value, text.value, p)
            dlg.close()
        with ui.row():
            ui.button('Senden', icon='send', on_click=senden).props('unelevated color=primary no-caps')
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
    dlg.open()


def massnahme_dialog(t: dict, p: dict) -> None:
    hm = {x['id']: x['name'] for x in store.hausmeisterei()}
    leute = {x['id']: x['name'] for x in store.mitglieder()}
    m = store.melder(t)
    k = store.ansprech(t)
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('width: 680px; max-width: 100%'):
        ui.label('Hausmeister machen das').classes('text-h6')
        wer = ui.select({**hm, **leute}, label='Wer?', value=[p['id']] if p['id'] in leute else [], multiple=True, with_input=True).props('outlined dense use-chips').classes('w-full')
        was = ui.input('Was ist geplant?').props('outlined dense').classes('w-full')
        bis = ui.input('Bis wann?').props('outlined dense type=datetime-local').classes('w-full')
        ziele = {t['reporter_id']: f'{m["name"]} (hat gemeldet)'}
        if k.get('id') and k['id'] not in ziele:
            ziele[k['id']] = f'{k["name"]} ({k.get("rolle")})'
        benachrichtigen = ui.select(ziele, label='Bescheid geben', value=list(ziele)[:1], multiple=True).props('outlined dense use-chips').classes('w-full')

        def wer_text(v):
            ids = wer.value or [p['id']]
            andere = [vorname(leute.get(i) or hm.get(i, '')) for i in ids if i != p['id']]
            if p['id'] in ids:
                satz = f'{reihe(["Ich", *andere])} kümmern uns' if andere else 'Ich kümmere mich'
            else:
                satz = f'{reihe(andere)} {"kümmert sich" if len(andere) == 1 else "kümmern sich"}'
            return texts.massnahme(t, p['name'], satz, _bis(bis.value), was.value, v)
        text = ton_editor(wer_text, texts.TOENE_MASSNAHME)

        def speichern():
            store.massnahme_eintragen(t, p, wer.value or [p['id']], was.value or '', _bis_ts(bis.value), benachrichtigen.value or [], text.value)
            dlg.close()
        with ui.row():
            ui.button('Eintragen', on_click=speichern).props('unelevated color=primary no-caps')
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
    dlg.open()


def _bis_ts(v: str | None) -> float | None:
    try:
        return datetime.fromisoformat(v).timestamp() if v else None
    except ValueError:
        return None


def _bis(v: str | None) -> str:
    ts = _bis_ts(v)
    return datetime.fromtimestamp(ts).strftime('%d.%m. um %H:%M') if ts else ''


def gespraech_dialog(t: dict, p: dict) -> None:
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('width: 560px; max-width: 100%'):
        ui.label('Gespräch eintragen').classes('text-h6')
        art = ui.select({'hv': 'Hausverwaltung', 'firma': 'Firma', 'melder': store.melder(t)['name'], 'rt': 'Ansprechperson', 'sonstige': 'Sonstige'},
                        label='Mit wem?', value='hv').props('outlined dense').classes('w-full')
        partner = ui.input('Name').props('outlined dense').classes('w-full')
        tel = ui.input('Telefon').props('outlined dense').classes('w-full')
        text = ui.textarea('Was wurde besprochen?').props('outlined autogrow').classes('w-full')
        nr = ui.input('Nummer der HV (falls genannt)').props('outlined dense').classes('w-full')
        nr.bind_visibility_from(art, 'value', value='hv')

        def speichern():
            if not (text.value or '').strip():
                return
            store.gespraech_eintragen(t, p, art.value, partner.value or '', tel.value or '', text.value, nr.value or '')
            dlg.close()
        with ui.row():
            ui.button('Eintragen', on_click=speichern).props('unelevated color=primary no-caps')
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
    dlg.open()


def weitere_dialog(t: dict, p: dict) -> None:
    leute = [x['name'] for x in store.mitglieder()]
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('width: 620px; max-width: 100%'):
        ui.label('Nachricht an weitere Personen').classes('text-h6')
        ui.label('Name aus dem Haus (geht per Matrix oder Email) oder eine Email-Adresse, z. B. einer Firma.').classes('text-xs text-muted')
        an = ui.select(leute, label='An', with_input=True, new_value_mode='add-unique').props('outlined dense').classes('w-full')
        betreff = ui.input('Betreff', value=f'{t["title"]} [{t["id"]}]').props('outlined dense').classes('w-full')
        text = ui.textarea(value=f'Hallo,\n\nzur Meldung {t["id"]} („{t["title"]}“, {texts.ort(t)}):\n\n\n\nLiebe Grüße\n{vorname(p["name"])} (Hausmeisterei)').props('outlined autogrow').classes('w-full')
        with ui.row().classes('items-center'):
            erinnern = ui.switch('Erinnern, wenn keine Antwort kommt', value=True)
            tage = ui.number('nach Tagen', value=7, min=1, max=60).props('outlined dense').style('width: 120px')

        def senden():
            if not an.value:
                ui.notify('Bitte eine Person oder Adresse angeben.', type='warning')
                return
            store.nachricht_an_weitere(t, an.value, betreff.value, text.value, p, erinnern.value, int(tage.value or 7))
            dlg.close()
        with ui.row():
            ui.button('Senden', icon='send', on_click=senden).props('unelevated color=primary no-caps')
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
    dlg.open()

