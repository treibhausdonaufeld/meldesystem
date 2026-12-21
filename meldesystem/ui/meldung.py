"""Eine Meldung: Ansicht für die meldende Person (und Mitwohnende, Ansprechpersonen) und für die Hausmeisterei."""
import json
import time
from datetime import datetime, timedelta

from fastapi import Request
from nicegui import app, ui

from .. import ki, store, texts
from ..config import settings
from ..domain import DRINGLICHKEIT, GEWERKE, KONTAKT, NUR_MELDEN, NUR_MELDEN_TEXT, STATUS, UUID_RE, WOCHENTAGE, datum, erfolg_spruch, kb, kontakt_teile, reihe, vorname, zeit
from .fall import info_feld
from .layout import abschluss_bestaetigen, drucken, dringlichkeit_chip, sofort, gw_chip, konfetti, leer, live, pill, seite, stand_chip
from .mieter import dringlichkeit_wahl, kontakt_wahl, ort_auswahl, zusatz_auswahl

ART_TEXT = {'mieter': 'Meldende Person', 'hm': 'Hausmeisterei', 'hv': 'Hausverwaltung', 'system': 'System'}
ART_ICON = {'mieter': 'person', 'hm': 'handyman', 'hv': 'apartment', 'system': 'settings'}
# Farbe und Marke je Absender im Verlauf (store.absender_arten)
VON_TEXT = {'hm': 'Hausmeisterei', 'hv': 'Hausverwaltung', 'gu': 'Baufirma (GU)', 'vorstand': 'Vorstand', 'mieter': 'Meldende Person', 'system': ''}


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


DOK_PILLE = {'email': ('Email ansehen', 'mail_outline'), 'nachricht': ('Nachricht ansehen', 'chat_bubble_outline'), 'push': ('Push ansehen', 'notifications_none')}


def verlauf_anzeigen(t: dict, hm: bool, plus=None) -> None:
    """Zeitleiste wie im Prototyp; oben der Knopf „Nächste Aktion“. Jeder Vorgang steht in einem eigenen Rahmen,
    gefärbt nach Absender: Hausmeisterei, Hausverwaltung, Baufirma (GU), Vorstand, meldende Person.
    Wer auf eine Aktion hin nur automatisch informiert wurde, steht unten im selben Rahmen, Emails und Nachrichten per Pille."""
    def zeigen(e: dict) -> bool:
        return hm or not (e['kind'] == 'system' and e['text'].startswith(('Email von Hand', 'Antwort der Hausverwaltung automatisch')))
    alle = store.verlauf(t['id'])
    ids = {e['id'] for e in alle}
    kinder: dict[int, list[dict]] = {}
    for e in alle:
        if e.get('parent_id') in ids:
            kinder.setdefault(e['parent_id'], []).append(e)
    eintraege = [e for e in reversed(alle) if e.get('parent_id') not in ids and zeigen(e)]
    arten = store.absender_arten(eintraege)
    dok_arten = store.dokument_arten([k['document_id'] for ks in kinder.values() for k in ks])
    if hm and len(set(arten) - {'system'}) > 1:
        with ui.row().classes('von-legende gap-1 q-mb-sm no-print'):
            for art in [a for a in VON_TEXT if a in arten and VON_TEXT[a]]:
                ui.label(VON_TEXT[art]).classes(f'von-marke von-{art}')
    with ui.element('ul').classes('timeline'):
        if plus:
            with ui.element('li').classes('plus-li no-print'):
                plus()
        for e, art in zip(eintraege, arten, strict=True):
            d = datetime.fromtimestamp(e['at'])
            with ui.element('li').classes(f'{e["kind"]} von-{art}'), ui.element('div').classes('vorgang'):
                with ui.element('div').classes('when'):
                    ui.html(f'<span class="tag"><b>{WOCHENTAGE[d.weekday()]}., {d:%d.%m.%Y}</b> {d:%H:%M} Uhr</span>', sanitize=False)
                    if VON_TEXT[art]:
                        ui.label(VON_TEXT[art]).classes(f'von-marke von-{art}')
                    ui.label(e['who']).classes('wer')
                kontakt_text(e['text'], 'text')
                if e['document_id'] and (hm or e['kind'] != 'hv'):
                    ui.button('Email/Nachricht ansehen', icon='mail_outline', color=None, on_click=lambda did=e['document_id']: dokument_dialog(did)) \
                        .props('unelevated rounded no-caps dense').classes('pille q-mt-xs')
                dazu = [k for k in kinder.get(e['id'], []) if zeigen(k)]
                if dazu:
                    with ui.element('div').classes('informiert'):
                        ui.label('Dazu informiert').classes('informiert-titel')
                        for k in dazu:
                            with ui.row().classes('informiert-zeile items-center gap-x-2 gap-y-0'):
                                ui.label(k['text'])
                                if k['document_id'] and (hm or k['kind'] != 'hv'):
                                    text, icon = DOK_PILLE.get(dok_arten.get(k['document_id'], ''), ('Ansehen', 'mail_outline'))
                                    ui.button(text, icon=icon, color=None, on_click=lambda did=k['document_id']: dokument_dialog(did)) \
                                        .props('unelevated rounded no-caps dense').classes('pille')


def anhaenge_anzeigen(t: dict) -> None:
    an = store.anhaenge(t['id'])
    if not an:
        ui.label('Noch keine Dateien.').classes('hint')
        return
    with ui.row().classes('gap-2'):
        for a in an:
            with ui.link(target=f'/datei/{a["id"]}', new_tab=True).classes('no-underline'):
                if a['mime'].startswith('image/'):
                    ui.element('img').props(f'src=/datei/{a["id"]} alt="{_esc(a["name"])}" loading=lazy').classes('vorschau')
                else:
                    ui.chip(f'{a["name"]} ({kb(a["size"])})', icon='attach_file').props('outline')


def kopieren(wert: str, text: str | None = None) -> ui.label:
    """Wert mit Kopier-Knopf (Telefonnummer, Matrix-ID, Email)."""
    def los():
        ui.clipboard.write(wert)
        ui.notify('Kopiert.' if UUID_RE.search(wert) else f'„{wert}“ kopiert.')
    return ui.label(f'{text or wert} 📋').classes('kopier').on('click', los).tooltip('Kopieren')


def kontakt_text(text: str, klassen: str = '') -> None:
    """Text, in dem Telefonnummern, Email-Adressen und Matrix-Namen per Klick kopiert werden (nicht für Email-Texte)."""
    teile = kontakt_teile(text)
    if not any(kontakt for _, kontakt in teile):
        ui.label(text).classes(klassen)
        return
    with ui.element('div').classes(klassen):
        for stueck, kontakt in teile:
            (kopieren(stueck) if kontakt else ui.label(stueck)).classes('kt-teil')


def kopfkarte(t: dict) -> None:
    with ui.element('div').classes(f'kopfkarte d{t["urgency"]}-rand' if t['status'] != 'erledigt' else 'kopfkarte ok-rand'):
        ui.label(store.raum_icon(t['room'])).classes('ticket-icon gross')
        with ui.column().classes('col gap-1').style('min-width: 240px'):
            ui.html(f'<h1>{_esc(t["title"])}</h1>', sanitize=False)
            with ui.row().classes('items-center gap-2'):
                pill(t['id'], 'nr')
                if t['status'] != 'erledigt':
                    dringlichkeit_chip(t['urgency'])
                if t.get('warranty'):
                    gw_chip()
                ui.html(f'<span class="hint">Gemeldet am <b>{zeit(t["created"])}</b></span>', sanitize=False)
        with ui.column().classes('items-end gap-1'):
            ui.label('Aktueller Stand').classes('hint')
            stand_chip(t['status']).style('font-size: 15.5px; padding: 6px 16px')
            info = store.abschluss_info(t)
            if info:  # wer abgeschlossen hat (Wunsch Christian 19.12.2026)
                wer, wann = info
                ui.html(f'<span class="hint">Abgeschlossen{" von <b>" + _esc(wer) + "</b>" if wer else ""}{" am " + datum(wann) if wann else ""}</span>',
                        sanitize=False).classes('abgeschlossen-von')


def details_karte(t: dict, hm: bool, p: dict, bearbeiten=None) -> None:
    m = store.melder(t)
    with ui.column().classes('karte gap-0'):
        with ui.element('div').classes('beschreibung'):
            with ui.element('div').classes('b-kopf'):
                ui.label('📝 Beschreibung').classes('col')
                if bearbeiten:
                    ui.button('✏️ Bearbeiten', on_click=bearbeiten).props('no-caps unelevated dense').classes('knopf q-px-sm no-print')
            ui.label(t['description'] or t['title'])
        with ui.element('div').classes('meta'):
            def feld(k: str, inhalt) -> None:
                with ui.element('div'):
                    ui.label(k).classes('m-k')
                    inhalt() if callable(inhalt) else ui.label(inhalt)
            feld('Gemeldet von', f'{m["name"]}{" · Top " + t["top"] if t["top"] else ""}'
                 + {'matrix': ' (über Matrix)', 'email': ' (per Email)'}.get(t['source'], ''))
            feld('Ort', t['room'] + (f', Top {t["top"]}' if store.ist_top_ort(t['room']) and t['top'] else ''))
            k = store.ansprech(t)

            def ansprech():
                ui.label(k.get('name') or '–')
                if k.get('phone'):
                    kopieren(k['phone'], f'Tel. {k["phone"]}')
                if hm:
                    ui.button('👤 ' + ('Andere Kontaktperson ändern' if t.get('alt_name') else 'Andere Kontaktperson angeben'),
                              on_click=lambda: ansprech_dialog(t, p)).props('no-caps unelevated dense').classes('knopf q-px-sm q-mt-xs no-print')
            feld('Ansprechperson für HV und Firmen', ansprech)

            def wege():
                if store.nur_melden(t):
                    ui.label(NUR_MELDEN_TEXT)
                    ui.label('Bekommt beim Abschluss automatisch eine kurze Nachricht über Matrix, sonst nichts.').classes('hint')
                    return
                for w in store.kontaktwege(t):
                    if w == 'matrix' and m.get('matrix'):
                        with ui.row().classes('gap-1 items-baseline'):
                            ui.label('Matrix/Element:')
                            kopieren(m['matrix'], 'Matrix-ID kopieren' if UUID_RE.search(m['matrix']) else None)
                    elif w == 'email' and m.get('email'):
                        with ui.row().classes('gap-1 items-baseline'):
                            ui.label('Email:')
                            kopieren(m['email'], 'Email-Adresse kopieren' if UUID_RE.search(m['email']) else None)
                    else:
                        ui.label(KONTAKT[w])
            feld('Kontakt gewünscht per', wege)
            gruppen = store.raum_gruppen(t['room'])
            if gruppen:
                feld('Zuständig', ', '.join(gruppen))
            zusatz = store.zusatz_personen(t)
            if zusatz:
                feld('Zusätzlich informiert', reihe([z['name'] for z in zusatz]))
            if t['hv_nr']:
                feld('Ticketnummer der Hausverwaltung', lambda: kopieren(t['hv_nr']))
        if t['status'] == 'erledigt' and t['closed_at']:
            wer = store.person(t['closed_by']) if t['closed_by'] else None
            ui.label(f'🎉 {erfolg_spruch(t["id"])}! Abgeschlossen{" von " + wer["name"] if wer else ""} am {datum(t["closed_at"])}'
                     f'{": " + t["closed_note"] if t["closed_note"] else ""}').classes('erfolg q-pa-sm q-mt-md')


def dateien_karte(t: dict, p: dict, als_hm: bool, darf: bool) -> None:
    with ui.column().classes('karte gap-2'):
        ui.label('Fotos und Dateien').classes('karte-titel')
        anhaenge_anzeigen(t)
        if darf:
            ui.button('📎 Weitere Datei hochladen', on_click=lambda: dateien_dialog(t, p, als_hm)).props('no-caps flat').classes('drop no-print')


def oberleiste(zurueck: str) -> None:
    with ui.row().classes('w-full items-center q-mb-md no-print'):
        ui.button('← Zurück zur Übersicht', on_click=lambda: ui.navigate.to(zurueck)).props('no-caps unelevated dense').classes('knopf q-px-md')
        ui.space()
        ui.button('🖨 PDF / Drucken', on_click=drucken).props('no-caps unelevated dense').classes('knopf q-px-md')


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
        # Hausmeisterei sieht die Bearbeitung, außer sie schaut im Modus „Meine Meldungen“ auf eine eigene Meldung
        als_hm = hm and (app.storage.user.get('modus', 'hm') == 'hm' or not store.gehoert_zu(t, p['id']))

        @ui.refreshable
        def inhalt():
            x = store.meldung(tid)
            with ui.element('div').classes('meldungsseite w-full'):
                oberleiste('/hm' if als_hm else '/meine')
                kopfkarte(x)
                if als_hm:
                    hm_ansicht(x, p)
                else:
                    mieter_ansicht(x, p)
        inhalt()
        live(inhalt.refresh, 1)


# ---------- meldende Person ----------
def mieter_ansicht(t: dict, p: dict) -> None:
    eigen = store.gehoert_zu(t, p['id']) or store.wohnt_mit(t, p)
    with ui.element('div').classes('zweispaltig w-full q-mt-md'):
        with ui.column().classes('gap-4 min-w-0'):
            details_karte(t, False, p, (lambda: bearbeiten_dialog(t, p)) if eigen and store.bearbeitbar(t) else None)
            dateien_karte(t, p, False, eigen)

            def plus():
                with ui.button(icon='add').props('round unelevated color=primary size=lg aria-label="Nächste Aktion"').classes('plus'):
                    with ui.menu():
                        ui.menu_item('💬 Nachricht an die Hausmeisterei', on_click=lambda: notiz_dialog(t, p))
                        ui.menu_item('📎 Fotos oder Dateien hinzufügen', on_click=lambda: dateien_dialog(t, p, False))
                        if t['status'] != 'erledigt':
                            ui.menu_item('✅ Problem ist gelöst', on_click=lambda: erledigt_dialog(t, p))
                ui.label('Nächste Aktion').classes('text-weight-bold text-muted')
            ui.label('Verlauf').classes('text-h6 text-weight-bold q-mt-md')
            verlauf_anzeigen(t, False, plus if eigen else None)
        with ui.column().classes('gap-4 min-w-0'):
            if eigen:
                if t['status'] != 'erledigt':
                    with ui.column().classes('karte ask gap-2'):
                        ui.label('Ist das Problem gelöst?').classes('karte-titel')
                        ui.label('Dann schließ die Meldung ab. Die Hausmeisterei bekommt Bescheid.').classes('hint')
                        ui.button('✅ Ja, ist erledigt', on_click=lambda: erledigt_dialog(t, p)).props('unelevated color=positive no-caps').classes('gross')
                else:
                    with ui.column().classes('karte gap-2'):
                        ui.label('Doch nicht gelöst?').classes('karte-titel')
                        ui.button('Wieder öffnen', icon='replay', on_click=lambda: oeffnen_dialog(t, p)).props('unelevated no-caps').classes('knopf')
                notiz_karte(t, p)
                if store.bearbeitbar(t):
                    with ui.column().classes('karte gap-2'):
                        ui.label('Meldung bearbeiten').classes('karte-titel')
                        ui.label('Solange die Meldung noch nicht weitergegeben ist, kannst Du alles ändern.').classes('hint')
                        ui.button('✏️ Bearbeiten', on_click=lambda: bearbeiten_dialog(t, p)).props('unelevated no-caps').classes('knopf')
                with ui.column().classes('karte gap-1'):
                    ui.label('Nachfragen').classes('karte-titel')
                    ui.label('Solange die Meldung offen ist, fragen wir Dich alle zwei Wochen, ob das Problem gelöst ist.' if t['status'] != 'erledigt'
                             else 'Die Meldung ist abgeschlossen, es kommen keine Nachfragen mehr.').classes('hint')
            else:  # z. B. Meldung an ein eigenes Team: lesen und der Hausmeisterei eine Info schreiben
                with ui.column().classes('karte gap-2'):
                    if store.im_team(t, p['id']):
                        ui.label(f'Du siehst diese Meldung, weil Dein Team für {t["room"]} zuständig ist.').classes('hint')
                    info_feld(t, p)


NOTIZ_INFORMIERT_SEKUNDEN = 4


def notiz_karte(t: dict, p: dict) -> None:
    """Kontakt zur Hausmeisterei: nur die Pille „Notiz senden“. Ein Klick klappt das Textfeld auf, die Pille steht darunter und heißt
    „Absenden“; danach „Hausmeister sind informiert“ und nach ein paar Sekunden wieder „Notiz senden“. Der Zustand hängt am Browser-Tab,
    damit das Neuzeichnen der Seite (alle Sekunde bei Änderungen) weder den Text noch die Bestätigung verliert."""
    z = ui.context.client.__dict__.setdefault('_notiz', {}).setdefault(t['id'], {'offen': False, 'text': '', 'bis': 0.0})
    with ui.column().classes('karte gap-2'):
        ui.label('Kontakt zur Hausmeisterei').classes('karte-titel')
        with ui.element('div').classes('klappe w-full' + (' offen' if z['offen'] else '')) as klappe, ui.element('div').classes('klappe-innen'):
            feld = ui.textarea(placeholder='Neues, Termine, Rückfragen …', value=z['text'], on_change=lambda e: z.update(text=e.value or '')) \
                .props('outlined autogrow').classes('w-full')
        knopf = ui.button(on_click=lambda: klick()).props('unelevated rounded no-caps').classes('pille-gross')

        def zeichnen() -> None:
            if time.time() < z['bis']:
                knopf.set_text('✓ Hausmeister sind informiert')
                knopf.props('color=positive')
            else:
                knopf.set_text('📨 Absenden' if z['offen'] else '📝 Notiz senden')
                knopf.props('color=primary')

        def klick() -> None:
            if time.time() < z['bis']:
                return
            if not z['offen']:
                z['offen'] = True
                klappe.classes(add='offen')
                feld.run_method('focus')
            elif not z['text'].strip():
                ui.notify('Bitte erst etwas schreiben.', type='warning')
                return
            else:
                store.notiz_an_hm(t, p, z['text'])
                z.update(offen=False, text='', bis=time.time() + NOTIZ_INFORMIERT_SEKUNDEN)
                klappe.classes(remove='offen')
                feld.set_value('')
                ui.timer(NOTIZ_INFORMIERT_SEKUNDEN + 0.1, zeichnen, once=True)
            zeichnen()
        zeichnen()
        if time.time() < z['bis']:
            ui.timer(z['bis'] - time.time() + 0.1, zeichnen, once=True)


def notiz_dialog(t: dict, p: dict) -> None:
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('width: 520px; max-width: 100%'):
        ui.label('Nachricht an die Hausmeisterei').classes('text-h6')
        notiz = ui.textarea(placeholder='Neues, Termine, Rückfragen …').props('outlined autogrow').classes('w-full')
        with ui.row():
            ui.button('Senden', on_click=lambda: (store.notiz_an_hm(t, p, notiz.value), dlg.close()) if (notiz.value or '').strip() else None
                      ).props('unelevated color=primary no-caps')
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
    dlg.open()


def bearbeiten_dialog(t: dict, p: dict) -> None:
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('width: 600px; max-width: 100%'):
        ui.label('Meldung bearbeiten').classes('text-h6')
        titel = ui.input('Titel', value=t['title']).props('outlined').classes('w-full')
        text = ui.textarea('Beschreibung', value=t['description']).props('outlined autogrow').classes('w-full')
        ort = ui.select(ort_auswahl(t['room']), label='Ort', value=t['room'], with_input=True).props('outlined').classes('w-full')
        ui.label('Wie dringend ist es?').classes('feld-label')
        dring = dringlichkeit_wahl(t['urgency'], gesperrt=bool(t['prio_locked']))
        if t['prio_locked']:
            ui.label('Die Dringlichkeit hat die Hausmeisterei festgelegt.').classes('hint')
        ui.label('Erreichbar über').classes('feld-label')
        kontakt = kontakt_wahl([NUR_MELDEN] if store.nur_melden(t) else store.kontaktwege(t), ort)
        zusatz = zusatz_auswahl(t['reporter_id'], t.get('zusatz') or [])
        with ui.row():
            ui.button('Speichern', on_click=lambda: (store.mieter_bearbeiten(t, p, titel.value, text.value, ort.value, dring['v'], kontakt['v'] or ['email'],
                                                                          zusatz.value or []), dlg.close())).props('unelevated color=primary no-caps')
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
    dlg.open()


def erledigt_dialog(t: dict, p: dict) -> None:
    def ja(notiz: str) -> None:
        store.abschliessen_durch_melder(store.meldung(t['id']), p, notiz)
        konfetti()
    abschluss_bestaetigen([store.meldung(t['id']) or t], ja, notiz=True)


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
        ui.upload(multiple=True, auto_upload=True, on_upload=hoch, max_file_size=settings.max_upload_mb * 1024 * 1024).props('flat').classes('drop-up')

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
def hm_ansicht(t: dict, p: dict) -> None:
    erstmeldung = not store.hv_nachricht_raus(t)
    gleiche = store.meldungen("WHERE status<>'erledigt' AND trade=? AND id<>?", (t['trade'], t['id']))

    def buendeln():
        hv_dialog([store.meldung(t['id']), *gleiche], p)
    with ui.element('div').classes('zweispaltig w-full q-mt-md'):
        with ui.column().classes('gap-4 min-w-0'):
            details_karte(t, True, p, lambda: beschreibung_dialog(t, p))
            dateien_karte(t, p, True, True)
            zusammenfassung_karte(t)

            def plus():
                with ui.button(icon='add').props('round unelevated color=primary size=lg aria-label="Nächste Aktion"').classes('plus'):
                    with ui.menu():
                        ui.menu_item('✉️ ' + ('An die Hausverwaltung melden' if erstmeldung else 'Nachricht an die Hausverwaltung'), on_click=lambda: hv_dialog([t], p)).mark('aktion-hv')
                        if not erstmeldung and gleiche:
                            ui.menu_item(f'🧑‍🔧 Alle {len(gleiche) + 1} für {t["trade"]} bündeln', on_click=buendeln)
                        ui.menu_item(f'💬 Nachricht an {store.melder(t)["vorname"]}', on_click=lambda: melder_dialog(t, p))
                        ui.menu_item('🧰 Hausmeister machen das', on_click=lambda: massnahme_dialog(t, p))
                        ui.menu_item('📞 Gespräch eintragen', on_click=lambda: gespraech_dialog(t, p))
                        ui.menu_item('📨 Nachricht an weitere', on_click=lambda: weitere_dialog(t, p))
                        ui.menu_item('📎 Datei hinzufügen', on_click=lambda: dateien_dialog(t, p, True))
                ui.label('Nächste Aktion').classes('text-weight-bold text-muted')
            with ui.row().classes('w-full items-center q-mt-md'):
                ui.label('Verlauf').classes('text-h6 text-weight-bold')
                ui.space()
                ui.button('✨ Zusammenfassung erstellen', on_click=lambda: zusammenfassung_dialog(t, p)).props('no-caps unelevated dense').classes('knopf q-px-md no-print')
            verlauf_anzeigen(t, True, plus)
        with ui.column().classes('gap-4 min-w-0'):
            einstellungen_karte(t, p)
            with ui.column().classes('karte gap-2'):
                ui.label('🧑‍🔧 Gewerk').classes('karte-titel')
                ui.select(GEWERKE, value=t['trade'] if t['trade'] in GEWERKE else 'Sonstiges',
                          on_change=lambda e: store.feld_setzen(t, 'trade', e.value, p)).props('outlined dense').classes('w-full')
                if not erstmeldung and gleiche:
                    # Bündeln erst nach der Erstmeldung (Beschluss Hausmeistereitreffen)
                    ui.button(f'Alle {len(gleiche) + 1} für {t["trade"]} bündeln', icon='engineering', on_click=buendeln
                              ).props('unelevated no-caps dense').classes('knopf q-px-md')
            with ui.column().classes('karte gap-2'):
                ui.label('✉️ Nachrichten').classes('karte-titel')
                if erstmeldung:
                    ui.button('An die Hausverwaltung melden', icon='send', on_click=lambda: hv_dialog([t], p)).props('unelevated color=primary no-caps').classes('gross')
                    ui.label('Erstmeldung an die Hausverwaltung. Bündeln mit anderen Meldungen ist erst nach dem Versand möglich.').classes('hint')
                else:
                    ui.button('Nachricht an die Hausverwaltung', icon='send', on_click=lambda: hv_dialog([t], p)).props('unelevated color=primary no-caps').classes('gross')
                with ui.row().classes('gap-2'):
                    ui.button(f'💬 An {store.melder(t)["vorname"]}', on_click=lambda: melder_dialog(t, p)).props('unelevated no-caps dense').classes('knopf q-px-md')
                    ui.button('📨 An weitere', on_click=lambda: weitere_dialog(t, p)).props('unelevated no-caps dense').classes('knopf q-px-md')
                    ui.button('📞 Gesprächsprotokoll erstellen', on_click=lambda: gespraech_dialog(t, p)).props('unelevated no-caps dense').classes('knopf q-px-md')
            massnahmen_karte(t, p)
            followup_karte(t, p)
            weitere_angaben_karte(t, p)
            gespraeche = store.gespraeche(t['id'])
            if gespraeche:
                with ui.column().classes('karte gap-1'):
                    ui.label('📞 Gesprächsprotokoll').classes('karte-titel')
                    for g in gespraeche:
                        ui.label(f'{datum(g["at"])} · {g["by_name"]} mit {g["partner"] or g["partner_kind"]}').classes('hint')
                        if g['phone']:
                            kopieren(g['phone'], f'Tel. {g["phone"]}').classes('text-sm self-start')
                        kontakt_text(g['text'], 'text-sm pre-wrap')


def wahlknopf(text: str, art: str, an: bool, on_click) -> None:
    ui.label(text).classes(f'wahlknopf {art}' + (' on' if an else '')).props('role=button tabindex=0').on('click', lambda: (on_click(), sofort()))


def einstellungen_karte(t: dict, p: dict) -> None:
    """Bearbeitungsstand wie im Prototyp: Dringlichkeit, Gewährleistung und Stand als große Knöpfe; Karte in der Farbe der Dringlichkeit."""
    with ui.column().classes(f'stand-karte d{t["urgency"]}-rand gap-2'):
        ui.label('📌 Bearbeitungsstand').classes('karte-titel')
        ui.label('Dringlichkeit').classes('text-weight-bold')
        with ui.element('div').classes('wahl'):
            for n, d in DRINGLICHKEIT.items():
                wahlknopf(f'{n}. {d["kurz"]}', f'd{n}', t['urgency'] == n, lambda n=n: store.dringlichkeit_setzen(t, n, p) if n != t['urgency'] else None)
        ui.label(f'{store.melder(t)["vorname"]} wird in 2 Minuten über die neue Dringlichkeit informiert.' if t['prio_change_at'] else
                 f'Nach einer Änderung bekommt {store.melder(t)["vorname"]} 2 Minuten später automatisch eine Nachricht und kann die Dringlichkeit '
                 'nicht mehr selbst ändern.').classes('hint')
        ui.label('Gewährleistung').classes('text-weight-bold q-mt-sm')
        wahlknopf('🛡️ Gewährleistung GU', 'gw', bool(t.get('warranty')), lambda: store.gewaehrleistung_setzen(t, not t.get('warranty'), p))
        ui.label('Fällt unter die Gewährleistung des Generalunternehmers, Reparatur bis Ende Juni 2029. Keine Erinnerungen an die SAG.'
                 if t.get('warranty') else 'Markieren, wenn der Mangel unter die Gewährleistung des Generalunternehmers fällt (Reparatur bis Ende Juni 2029).'
                 ).classes('hint')
        ui.label('Stand der Bearbeitung').classes('text-weight-bold q-mt-sm')

        def stand(k: str):
            def los(_: str = '') -> None:
                if store.stand_setzen(store.meldung(t['id']), k, p) and k == 'erledigt':
                    konfetti()
                sofort()
            if k == t['status']:
                return
            if k == 'erledigt' and store.abschluss_informiert_hv(t):
                abschluss_bestaetigen([t], los)
            else:
                los()
        with ui.element('div').classes('wahl'):
            for k, v in STATUS.items():
                wahlknopf(v, f'st-{k}', t['status'] == k, lambda k=k: stand(k))


def weitere_angaben_karte(t: dict, p: dict) -> None:
    with ui.column().classes('karte gap-2'):
        ui.label('Weitere Angaben').classes('karte-titel')
        ui.select(ort_auswahl(t['room']), label='Ort', value=t['room'], with_input=True,
                  on_change=lambda e: store.feld_setzen(t, 'room', e.value, p)).props('outlined dense').classes('w-full')
        hvnr = ui.input('Ticketnummer der Hausverwaltung', value=t['hv_nr']).props('outlined dense').classes('w-full')
        hvnr.on('blur', lambda: store.feld_setzen(t, 'hv_nr', (hvnr.value or '').strip(), p))
        with ui.row().classes('items-center no-wrap w-full'):
            tage = ui.number('HV-Erinnerung nach Tagen', value=t['hv_reminder_days'], min=1, max=90).props('outlined dense').classes('col')
            tage.on('blur', lambda: store.feld_setzen(t, 'hv_reminder_days', int(tage.value or 7), p, f'Erinnerung an die HV nach {int(tage.value or 7)} Tagen.'))
            ui.switch('Pause', value=bool(t['hv_reminder_paused']), on_change=lambda e: store.hv_erinnerung_pausieren(t, e.value, p))


def ansprech_dialog(t: dict, p: dict) -> None:
    """Alternative Kontaktperson nur für diese Meldung (z. B. wenn die meldende Person verreist ist)."""
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('width: 520px; max-width: 100%'):
        ui.label('Ansprechperson für HV und Firmen').classes('text-h6')
        ui.label(store.ansprech_text(t)).classes('text-sm')
        if t.get('alt_name'):
            ui.checkbox(f'Alternative Kontaktperson {"aktiv" if t["alt_active"] else "deaktiviert"}: {t["alt_name"]}', value=bool(t['alt_active']),
                        on_change=lambda e: store.alt_kontakt_aktiv(t, e.value, p)).props('dense')
        namen = [x['name'] for x in store.mitglieder()]
        name = ui.select(namen, value=t.get('alt_name') or None, label='Name aus dem Haus oder frei eintippen', with_input=True,
                         new_value_mode='add-unique').props('outlined dense').classes('w-full')
        tel = ui.input('Telefon (bei Personen aus dem Haus automatisch)', value=t.get('alt_phone') or '').props('outlined dense').classes('w-full')

        def speichern():
            if not (name.value or '').strip():
                ui.notify('Bitte einen Namen angeben.', type='warning')
                return
            store.alt_kontakt_setzen(t, name.value, tel.value or '', p)
            dlg.close()
        with ui.row():
            ui.button('Speichern', on_click=speichern).props('unelevated color=primary no-caps')
            if t.get('alt_name'):
                ui.button('Entfernen', on_click=lambda: (store.alt_kontakt_entfernen(t, p), dlg.close())).props('flat no-caps')
            ui.button('Abbrechen', on_click=dlg.close).props('flat no-caps')
    dlg.open()


def beschreibung_dialog(t: dict, p: dict) -> None:
    with ui.dialog() as dlg, ui.card().classes('q-pa-md gap-2').style('width: 600px; max-width: 100%'):
        titel = ui.input('Titel', value=t['title']).props('outlined').classes('w-full')
        text = ui.textarea('Beschreibung', value=t['description']).props('outlined autogrow').classes('w-full')
        if t['hv_mail_sent']:
            ui.label('ℹ️ Die Hausverwaltung hat noch die frühere Fassung. Wichtige Änderungen bitte über „Nachricht an die Hausverwaltung“ nachreichen.').classes('hint')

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
    with ui.column().classes('karte gap-1 bg-tint'):
        ui.label('Auf einen Blick').classes('karte-titel')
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


def zusammenfassung_dialog(t: dict, p: dict) -> None:
    """Zusammenfassung als bearbeitbares Blatt: kopieren, als Textdatei, drucken oder an Personen weiterleiten."""
    leute = [x['name'] for x in store.mitglieder()]
    with ui.dialog().props('maximized-on-mobile') as dlg, ui.card().classes('q-pa-md gap-2').style('width: 760px; max-width: 100%'):
        ui.label('✨ Zusammenfassung').classes('text-h6')
        ui.label('Aus dem Verlauf erstellt. Du kannst alles ändern, bevor Du sie weitergibst.').classes('hint')
        if ki.aktiv():
            with ui.row().classes('items-center gap-2'):
                laenge = ui.toggle({False: 'kurz', True: 'ausführlich'}, value=False).props('dense no-caps size=sm')

                async def mit_ki() -> None:
                    knopf.props('loading')
                    neu = await ki.ausfuehren_async(ki.zusammenfassung(texts.zusammenfassung_text(t), bool(laenge.value)))
                    knopf.props(remove='loading')
                    if neu:
                        text.set_value(neu)
                    else:
                        ui.notify('Die KI ist gerade nicht erreichbar. Der Text bleibt, wie er ist.', type='warning')
                knopf = ui.button('✨ Mit KI flüssig schreiben', on_click=mit_ki).props('flat dense no-caps color=primary').mark('ki-zusammenfassung') \
                    .tooltip('Macht aus der Zusammenfassung einen gut lesbaren Text. Namen und Tops gehen nur als Platzhalter hinaus.')
                ui.button('↩ Ohne KI', on_click=lambda: text.set_value(texts.zusammenfassung_text(t))).props('flat dense no-caps')
        text = ui.textarea(value=texts.zusammenfassung_text(t)).props('outlined autogrow').classes('w-full').style('font-size: 15px')

        def drucken_blatt():
            ui.run_javascript(f'const w = window.open(""); w.document.title = {json.dumps("Zusammenfassung " + t["id"])};'
                              'const pre = w.document.createElement("pre"); pre.style.cssText = "white-space:pre-wrap;font:15px system-ui;margin:24px";'
                              f'pre.textContent = {json.dumps(text.value)}; w.document.body.appendChild(pre); w.print();')
        with ui.row().classes('gap-2'):
            ui.button('📋 Kopieren', on_click=lambda: (ui.clipboard.write(text.value), ui.notify('Kopiert.'))).props('no-caps unelevated dense').classes('knopf q-px-md')
            ui.button('⬇ Als Textdatei', on_click=lambda: ui.download.content(text.value, f'Zusammenfassung-{t["id"]}.txt', 'text/plain')
                      ).props('no-caps unelevated dense').classes('knopf q-px-md')
            ui.button('🖨 Drucken', on_click=drucken_blatt).props('no-caps unelevated dense').classes('knopf q-px-md')
        ui.separator()
        ui.label('Weiterleiten').classes('text-weight-bold')
        an = ui.select(leute, label='An Personen aus dem Haus (Matrix oder Email) oder Email-Adressen', multiple=True, with_input=True,
                       new_value_mode='add-unique').props('outlined dense use-chips').classes('w-full')
        betreff = ui.input('Betreff', value=f'Zusammenfassung {t["id"]}: {t["title"]}').props('outlined dense').classes('w-full')

        def senden():
            if not an.value:
                ui.notify('Bitte mindestens eine Person oder Adresse angeben.', type='warning')
                return
            n = store.zusammenfassung_weiterleiten(t, list(an.value), betreff.value, text.value, p)
            ui.notify(f'An {n} {"Person" if n == 1 else "Empfänger*innen"} gesendet.' if n else 'Niemand gefunden.', type='positive' if n else 'warning')
            if n:
                dlg.close()
        with ui.row():
            ui.button('Senden', icon='send', on_click=senden).props('unelevated color=primary no-caps')
            ui.button('Schließen', on_click=dlg.close).props('flat no-caps')
    dlg.open()


def massnahmen_karte(t: dict, p: dict) -> None:
    ms = store.massnahmen(t['id'])
    with ui.column().classes('karte gap-2'):
        ui.label('🧰 Maßnahmen').classes('karte-titel')
        ui.button('🧰 Hausmeister machen das', on_click=lambda: massnahme_dialog(t, p)).props('unelevated color=primary no-caps').classes('gross')
        with ui.button('🧹 An die Reinigung weiterleiten').props('unelevated no-caps disable').classes('knopf'):
            ui.tooltip('Kommt später: eigene Meldeliste für die Reinigung')
        for m in ms:
            wer = reihe([(store.person(i) or {}).get('name', '') for i in m['assignees'].split(',') if i])
            ui.checkbox(f'{wer or m["by_name"]}: {m["what"] or "kümmert sich"}{", bis " + zeit(m["due"]) if m["due"] else ""}', value=bool(m['done_at']),
                        on_change=lambda e, mid=m['id']: store.massnahme_erledigt(mid, p, e.value)).props('dense')


def followup_karte(t: dict, p: dict) -> None:
    fs = [f for f in store.followups(t['id']) if not f['done_at']]
    if not fs:
        return
    with ui.column().classes('karte gap-1'):
        ui.label('⏳ Warten auf Antwort').classes('karte-titel')
        for f in fs:
            with ui.row().classes('items-center no-wrap w-full'):
                ui.label(f'{f["recipient"]} (seit {datum(f["at"])})').classes('col text-sm')
                ui.button('Antwort ist da', on_click=lambda fid=f['id']: store.followup_erledigt(fid, p)).props('flat dense no-caps')


def ton_editor(erzeugen, toene: list[str]) -> ui.textarea:
    """Textfeld mit Vorschlägen in mehreren Tonarten; der Text bleibt frei bearbeitbar. Mit KI zusätzlich „✨ Mit KI überarbeiten“:
    der aktuelle Text (Baustein oder eigener Entwurf) wird in der gewählten Tonart umformuliert und bleibt bearbeitbar."""
    with ui.row().classes('items-center gap-1'):
        ui.label('Vorschlag:').classes('text-xs text-muted')
        tg = ui.toggle({i: x for i, x in enumerate(toene)}, value=0).props('dense no-caps size=sm')
        if ki.aktiv():
            async def ueberarbeiten() -> None:
                knopf.props('loading')
                neu = await ki.ausfuehren_async(ki.formulieren(text.value or '', toene[tg.value or 0]))
                knopf.props(remove='loading')
                if neu:
                    text.set_value(neu)
                else:
                    ui.notify('Die KI ist gerade nicht erreichbar. Der Text bleibt, wie er ist.', type='warning')
            knopf = ui.button('✨ Mit KI überarbeiten', on_click=ueberarbeiten).props('flat dense no-caps size=sm color=primary').mark('ki-formulieren') \
                .tooltip('Formuliert den Text im Feld in der gewählten Tonart neu. Namen und Tops gehen nur als Platzhalter hinaus.')
    text = ui.textarea(value=erzeugen(0)).props('outlined autogrow').classes('w-full')
    tg.on_value_change(lambda e: text.set_value(erzeugen(e.value)))
    return text


def hv_dialog(ts: list[dict], p: dict, nachfassen: bool | None = None, gewerk: str | None = None) -> None:
    """Email an die Hausverwaltung: eine oder mehrere Meldungen, mit Anhängen und zusätzlich hochgeladenen Dateien.
    Mit gewerk: Vorlage „bitte N Meldungen bei einem Termin erledigen“, ein Block je Meldung."""
    e = store.einstellungen()
    if nachfassen is None:
        nachfassen = all(t['hv_mail_sent'] for t in ts)
    with ui.dialog().props('maximized-on-mobile') as dlg, ui.card().classes('q-pa-md gap-2').style('width: 820px; max-width: 100%'):
        ui.label(f'{"Nachfrage" if nachfassen else "Meldung"} an die Hausverwaltung').classes('text-h6')
        an = ui.input('An', value=e['hvEmail']).props('outlined dense').classes('w-full')
        if not e['hvEmail']:
            ui.label('HV_EMAIL ist nicht gesetzt: bitte die Adresse der Hausverwaltung eintragen.').classes('hinweis q-pa-xs text-xs')
        betreff = ui.input('Betreff', value=texts.gewerk_betreff(gewerk, len(ts)) if gewerk else texts.hv_betreff(ts, nachfassen)
                           ).props('outlined dense').classes('w-full')
        if gewerk:
            text = ui.textarea(value=texts.gewerk_mail(gewerk, ts, p['name'])).props('outlined autogrow').classes('w-full')
        elif len(ts) == 1 and nachfassen:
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
        extra = ui.column().classes('gap-0')

        async def dazu(ev):
            try:
                a = store.anhang_speichern(None, await ev.file.read(), ev.file.name, ev.file.content_type or 'application/octet-stream', p['name'])
            except ValueError as f:
                ui.notify(str(f), type='negative')
                return
            auswahl.add(a['id'])
            with extra:
                ui.checkbox(f'{a["name"]} ({kb(a["size"])}, zusätzlich)', value=True,
                            on_change=lambda e2, aid=a['id']: auswahl.add(aid) if e2.value else auswahl.discard(aid)).props('dense')
        ui.upload(label='📎 Weitere Datei hochladen', multiple=True, auto_upload=True, on_upload=dazu,
                  max_file_size=settings.max_upload_mb * 1024 * 1024).props('flat').classes('drop-up')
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
        mit = [(z, rolle) for z, rolle in store.mitinformierte(t) if z['id'] != p['id']]
        ui.label(('„Gar nicht, nur melden“ gewählt; die Nachricht geht trotzdem über Matrix.' if store.nur_melden(t) else
                  f'Geht über {" und ".join(KONTAKT[k] for k in store.kontaktwege(t))}, wie bei der Meldung gewählt.')
                 + (f' Geht auch an {reihe([f"{z['name']} ({rolle})" for z, rolle in mit])}.' if mit else '')).classes('text-xs text-muted')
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
        with ui.row().classes('gap-2'):
            for name, wann in schnellwahl():
                ui.label(name).classes('chip').on('click', lambda w=wann: bis.set_value(w.strftime('%Y-%m-%dT%H:%M')))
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


def schnellwahl(jetzt: datetime | None = None) -> list[tuple[str, datetime]]:
    """Schnellwahl für „Bis wann?“: heute Abend, morgen, Samstag, in einer Woche."""
    j = (jetzt or datetime.now()).replace(second=0, microsecond=0)
    heute = j.replace(hour=18, minute=0)
    morgen = (j + timedelta(days=1)).replace(hour=10, minute=0)
    samstag = (j + timedelta(days=(5 - j.weekday()) % 7 or 7)).replace(hour=10, minute=0)
    woche = (j + timedelta(days=7)).replace(hour=18, minute=0)
    return [x for x in [('Heute 18:00', heute if heute > j else None), ('Morgen 10:00', morgen), ('Samstag 10:00', samstag), ('In 1 Woche', woche)] if x[1]]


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
        nr = ui.input('Ticketnummer der Hausverwaltung (falls genannt)').props('outlined dense').classes('w-full')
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

