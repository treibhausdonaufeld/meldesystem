"""Seiten der Hausmeisterei: alle Meldungen, an die HV melden, Posteingang, Erinnerungen, Räume und Zuständigkeit, Versand."""
from datetime import datetime

from fastapi import Request
from nicegui import ui

from .. import org, store
from ..config import settings
from ..domain import DRINGLICHKEIT, ERFOLG_SPRUECHE, GEWERKE, GW_ENDE, STATUS_KURZ, datum, tage_text, zeit
from .layout import leer, live, seite
from .meldung import dokument_dialog, hv_dialog
from .mieter import ticket_karte

SORTIERUNG = {'dringend': 'Dringlichkeit', 'neu': 'Neueste zuerst', 'alt': 'Älteste zuerst', 'aktiv': 'Zuletzt geändert'}
GRUPPIERUNG = {'': 'Keine', 'urgency': 'Dringlichkeit', 'status': 'Stand', 'trade': 'Gewerk', 'area': 'Bereich', 'group': 'Zuständige Gruppe'}
GW_GRUPPE = '🛡️ Gewährleistung GU'


def _gw_csv() -> None:
    """Alle offenen Gewährleistungs-Mängel als Tabelle für den Generalunternehmer."""
    ui.download.content(store.csv_export(store.gw_offen()), f'Gewaehrleistung-GU-{datetime.now():%Y-%m-%d}.csv', 'text/csv')


def _sortiert(ts: list[dict], art: str) -> list[dict]:
    schluessel = {'dringend': lambda t: (t['urgency'], -t['created']), 'neu': lambda t: -t['created'], 'alt': lambda t: t['created'],
                  'aktiv': lambda t: -t['updated']}[art]
    return sorted(ts, key=schluessel)


def _gruppe(t: dict, art: str) -> str:
    if art == 'urgency':
        # Gewährleistung GU bekommt beim Gruppieren nach Dringlichkeit eine eigene Gruppe
        return 'Abgeschlossen' if t['status'] == 'erledigt' else GW_GRUPPE if t.get('warranty') else f'{t["urgency"]}. {DRINGLICHKEIT[t["urgency"]]["lang"]}'
    if art == 'status':
        return STATUS_KURZ[t['status']]
    if art == 'trade':
        return t['trade']
    if art == 'area':
        return store.raum(t['room'])['area'] or 'Sonstige Orte'
    if art == 'group':
        return ', '.join(store.raum_gruppen(t['room'])) or 'ohne zuständige Gruppe'
    return ''


def erfolg_banner(p: dict) -> None:
    for t in store.erfolge(p['id']):
        wer = store.person(t['closed_by'])
        with ui.row().classes('erfolg w-full q-pa-sm items-center no-wrap'):
            ui.label('🎉').classes('text-h6')
            with ui.column().classes('gap-0 col'):
                ui.label(f'{ERFOLG_SPRUECHE[hash(t["id"]) % len(ERFOLG_SPRUECHE)]}: {t["title"]}').classes('text-weight-bold')
                ui.label(f'{(wer or {}).get("name", "?")} hat {t["id"]} als gelöst markiert{": " + t["closed_note"] if t["closed_note"] else ""}').classes('text-sm')
            ui.button(icon='close', on_click=lambda tid=t['id']: (store.erfolg_wegklicken(tid, p['id']), banner.refresh())).props('flat round dense')


banner = ui.refreshable(erfolg_banner)


@ui.page('/hm')
def alle_meldungen(request: Request):
    with seite(request, 'Alle Meldungen', nur_hm=True) as p:
        if not p:
            return
        f = {'suche': '', 'stand': ['neu', 'gemeldet'], 'dring': [], 'sort': 'dringend', 'gruppe': '', 'nur_neu': False}
        auswahl = {'ids': set(), 'neu': lambda: leiste.refresh()}
        ui.label('Alle Meldungen').classes('text-h5 titel')
        banner(p)
        with ui.row().classes('w-full items-center gap-2'):
            ui.input(placeholder='Suchen: Titel, Nummer, Person, Ort …', on_change=lambda e: (f.update(suche=e.value or ''), liste.refresh())
                     ).props('outlined dense clearable debounce=250').classes('col-12 col-sm-4').props('prepend-icon=search')
            ui.select(STATUS_KURZ, value=f['stand'], multiple=True, label='Stand', on_change=lambda e: (f.update(stand=e.value), liste.refresh())
                      ).props('outlined dense options-dense').classes('col-12 col-sm')
            ui.select({n: d['kurz'] for n, d in DRINGLICHKEIT.items()}, value=[], multiple=True, label='Dringlichkeit',
                      on_change=lambda e: (f.update(dring=e.value), liste.refresh())).props('outlined dense options-dense').classes('col-12 col-sm')
            ui.select(SORTIERUNG, value='dringend', label='Sortieren', on_change=lambda e: (f.update(sort=e.value), liste.refresh())).props('outlined dense').classes('col-6 col-sm-2')
            ui.select(GRUPPIERUNG, value='', label='Gruppieren', on_change=lambda e: (f.update(gruppe=e.value), liste.refresh())).props('outlined dense').classes('col-6 col-sm-2')
            ui.switch('nur neue', on_change=lambda e: (f.update(nur_neu=e.value), liste.refresh()))

        @ui.refreshable
        def leiste():
            n = len(auswahl['ids'])
            if not n:
                return
            ts = [store.meldung(i) for i in auswahl['ids'] if store.meldung(i)]
            with ui.row().classes('band q-pa-sm w-full items-center gap-2'):
                ui.label(f'{n} ausgewählt')
                ui.button('An HV melden', icon='send', on_click=lambda: hv_dialog(ts, p)).props('flat color=white no-caps')
                ui.button('Nachricht an alle Meldenden', icon='chat', on_click=lambda: sammel_dialog(ts, p)).props('flat color=white no-caps')
                with ui.button('Gewährleistung GU', icon='shield').props('flat color=white no-caps'):
                    with ui.menu():
                        ui.menu_item('Markieren', on_click=lambda: ui.notify(f'{store.sammel_gewaehrleistung([t["id"] for t in ts], True, p)} markiert.'))
                        ui.menu_item('Markierung entfernen', on_click=lambda: ui.notify(f'{store.sammel_gewaehrleistung([t["id"] for t in ts], False, p)} geändert.'))
                ui.button('CSV', icon='download', on_click=lambda: ui.download.content(store.csv_export(ts), f'meldungen-{datetime.now():%Y-%m-%d}.csv', 'text/csv')
                          ).props('flat color=white no-caps')
                ui.button('Auswahl aufheben', on_click=lambda: (auswahl['ids'].clear(), leiste.refresh(), liste.refresh())).props('flat color=white no-caps')

        leiste()

        @ui.refreshable
        def liste():
            ts = store.meldungen()
            q = f['suche'].lower().strip()
            if q:
                ts = [t for t in ts if q in ' '.join([t['id'], t['title'], t['description'], t['room'], t['hv_nr'], t['trade'], store.melder(t)['name'], t['top']]).lower()]
            if f['stand']:
                ts = [t for t in ts if t['status'] in f['stand']]
            if f['dring']:
                ts = [t for t in ts if t['urgency'] in f['dring']]
            if f['nur_neu']:
                ts = [t for t in ts if not t['seen_hm']]
            ts = _sortiert(ts, f['sort'])
            with ui.row().classes('w-full items-center'):
                ui.label(f'{len(ts)} Meldungen').classes('text-muted text-sm')
                ui.space()
                ui.button('Alle auswählen', on_click=lambda: (auswahl['ids'].update(t['id'] for t in ts), leiste.refresh(), liste.refresh())).props('flat dense no-caps')
                ui.button('CSV', icon='download', on_click=lambda: ui.download.content(store.csv_export(ts), f'meldungen-{datetime.now():%Y-%m-%d}.csv', 'text/csv')
                          ).props('flat dense no-caps')
            if not ts:
                leer('Keine Meldungen für diese Auswahl.')
            gruppen: dict[str, list] = {}
            for t in ts:
                gruppen.setdefault(_gruppe(t, f['gruppe']), []).append(t)
            if f['gruppe'] == 'urgency':
                gruppen = dict(sorted(gruppen.items(), key=lambda kv: (kv[0] == 'Abgeschlossen', kv[0] == GW_GRUPPE, kv[0])))
            for name, liste_ in gruppen.items():
                if name == GW_GRUPPE:
                    with ui.row().classes('items-center q-mt-md gap-2'):
                        ui.label(f'{name} ({len(liste_)})').classes('text-weight-bold')
                        ui.button('Liste für GU', icon='download', on_click=_gw_csv).props('outline dense no-caps').tooltip(
                            'Alle offenen Gewährleistungs-Mängel als Tabelle für den Generalunternehmer')
                elif name:
                    ui.label(f'{name} ({len(liste_)})').classes('text-weight-bold q-mt-md')
                for t in liste_:
                    ticket_karte(t, hm=True, auswahl=auswahl)

        liste()
        live(lambda: (liste.refresh(), banner.refresh()))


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
    """Neue Meldungen nach Gewerk gebündelt an die Hausverwaltung schicken."""
    with seite(request, 'An HV melden', nur_hm=True) as p:
        if not p:
            return
        ui.label('An die Hausverwaltung melden').classes('text-h5 titel')
        ui.label('Noch nicht gemeldete Meldungen, nach Gewerk gebündelt. Eine Email kann mehrere Meldungen enthalten; '
                 'die Antworten der HV werden je Ticketnummer der richtigen Meldung zugeordnet.').classes('text-muted text-sm')

        @ui.refreshable
        def inhalt():
            ts = store.meldungen("WHERE status='neu'")
            if not ts:
                leer('Alles gemeldet. 👍')
            je = {g: [t for t in ts if t['trade'] == g] for g in GEWERKE}
            for g, liste in je.items():
                if not liste:
                    continue
                gewaehlt = {t['id'] for t in liste}
                with ui.card().classes('w-full q-pa-md gap-1'):
                    with ui.row().classes('w-full items-center'):
                        ui.label(f'{g} ({len(liste)})').classes('text-weight-bold')
                        ui.space()
                        ui.button('Gebündelt melden', icon='send', on_click=lambda lst=liste, gw=gewaehlt: hv_dialog([t for t in lst if t['id'] in gw], p) if gw else None
                                  ).props('unelevated color=primary no-caps dense')
                    for t in sorted(liste, key=lambda t: t['urgency']):
                        with ui.row().classes('items-center no-wrap w-full'):
                            ui.checkbox(value=True, on_change=lambda e, tid=t['id'], gw=gewaehlt: gw.add(tid) if e.value else gw.discard(tid)).props('dense')
                            ui.link(f'{store.raum_icon(t["room"])} {t["title"]}', f'/meldung/{t["id"]}').classes('col')
                            ui.label(f'{t["id"]} · {DRINGLICHKEIT[t["urgency"]]["kurz"]}').classes('text-xs text-muted')
        inhalt()
        live(inhalt.refresh)


@ui.page('/hm/posteingang')
def posteingang(request: Request):
    with seite(request, 'Posteingang', nur_hm=True) as p:
        if not p:
            return
        ui.label('Posteingang').classes('text-h5 titel')
        ui.label('Emails, die keiner Meldung automatisch zugeordnet werden konnten, und die automatisch zugeordneten Antworten der Hausverwaltung.'
                 ).classes('text-muted text-sm')
        optionen = {t['id']: f'{t["id"]} · {t["title"]}' for t in store.meldungen()}

        @ui.refreshable
        def inhalt():
            items = store.posteingang()
            offen = [i for i in items if not i['processed']]
            fertig = [i for i in items if i['processed']]
            if not offen:
                leer('Nichts zuzuordnen.')
            for i in offen:
                with ui.card().classes('w-full q-pa-md gap-1'):
                    ui.label(i['subject'] or '(ohne Betreff)').classes('text-weight-bold')
                    ui.label(f'{i["sender"]} · {zeit(i["at"])}{" · Hausverwaltung" if i["from_hv"] else ""}{" · " + i["reason"] if i["reason"] else ""}').classes('text-xs text-muted')
                    ui.label(store.ohne_zitat(i['body'])[:1200]).classes('text-sm').style('white-space: pre-wrap')
                    wahl = ui.select(optionen, label='Meldungen zuordnen', multiple=True, with_input=True).props('outlined dense use-chips').classes('w-full')
                    with ui.row():
                        ui.button('Zuordnen', on_click=lambda iid=i['id'], w=wahl: (store.posteingang_zuordnen(iid, w.value or [], p), ui.notify('Zugeordnet.'))
                                  if w.value else ui.notify('Bitte eine Meldung wählen.', type='warning')).props('unelevated color=primary no-caps dense')
                        if i['document_id']:
                            ui.button('Ganze Email', on_click=lambda did=i['document_id']: dokument_dialog(did)).props('flat no-caps dense')
                        ui.button('Ignorieren', on_click=lambda iid=i['id']: (store.get_db().x('UPDATE inbox SET processed=1 WHERE id=?', (iid,)), store.bump())
                                  ).props('flat no-caps dense')
            if fertig:
                with ui.expansion(f'Erledigt ({len(fertig)})').classes('w-full'):
                    for i in fertig[:100]:
                        with ui.row().classes('w-full items-center no-wrap text-sm'):
                            ui.label('🤖' if i['auto'] else '✋')
                            ui.label(f'{zeit(i["at"])} · {i["sender"]}: {i["subject"]}').classes('col ellipsis')
                            for tid in i['tickets']:
                                ui.link(tid, f'/meldung/{tid}')
        inhalt()
        live(inhalt.refresh)


@ui.page('/hm/erinnerungen')
def erinnerungen(request: Request):
    with seite(request, 'Erinnerungen', nur_hm=True) as p:
        if not p:
            return
        ui.label('Erinnerungen').classes('text-h5 titel')

        @ui.refreshable
        def inhalt():
            if store.gw_erinnerung_faellig():
                gw = store.gw_offen()
                with ui.card().classes('hinweis w-full q-pa-md gap-1'):
                    ui.label(f'🛡️ Gewährleistung GU endet am {datum(GW_ENDE)}').classes('text-weight-bold')
                    ui.label(f'{len(gw)} {"offene Meldung ist" if len(gw) == 1 else "offene Meldungen sind"} als Gewährleistung markiert. '
                             'Bitte rechtzeitig mit dem Generalunternehmer klären.').classes('text-sm')
                    ui.button('Liste für GU', icon='download', on_click=_gw_csv).props('unelevated color=primary no-caps dense')
            hv = store.faellige_hv_erinnerungen()
            ui.label('Keine Antwort der Hausverwaltung').classes('text-weight-bold q-mt-md')
            if not hv:
                leer('Nichts fällig.')
            else:
                ui.button(f'Nachfrage zu allen {len(hv)} an die HV', icon='send', on_click=lambda: hv_dialog(hv, p, True)).props('unelevated color=primary no-caps')
            for t in hv:
                tage = int((datetime.now().timestamp() - t['last_hv_action']) // 86400)
                with ui.card().classes('w-full q-pa-sm'):
                    with ui.row().classes('w-full items-center no-wrap'):
                        with ui.column().classes('gap-0 col'):
                            ui.link(f'{store.raum_icon(t["room"])} {t["title"]}', f'/meldung/{t["id"]}').classes('text-weight-bold')
                            ui.label(f'{t["id"]}{" · HV " + t["hv_nr"] if t["hv_nr"] else ""} · seit {tage} Tagen nichts gehört').classes('text-xs text-muted')
                        ui.button('Nachfragen', on_click=lambda x=t: hv_dialog([x], p, True)).props('outline no-caps dense')
                        with ui.button(icon='more_vert').props('flat round dense'):
                            with ui.menu():
                                for n in (3, 7, 14):
                                    ui.menu_item(f'In {tage_text(n)} wieder', on_click=lambda x=t, n=n: store.hv_erinnerung_spaeter(x, n, p))
                                ui.menu_item('Pausieren', on_click=lambda x=t: store.hv_erinnerung_pausieren(x, True, p))
            weitere = store.faellige_weitere()
            ui.label('Keine Antwort von weiteren Personen').classes('text-weight-bold q-mt-lg')
            if not weitere:
                leer('Nichts fällig.')
            for f in weitere:
                with ui.card().classes('w-full q-pa-sm'):
                    with ui.row().classes('w-full items-center no-wrap'):
                        with ui.column().classes('gap-0 col'):
                            ui.link(f'{store.raum_icon(f["room"])} {f["title"]}', f'/meldung/{f["ticket_id"]}').classes('text-weight-bold')
                            ui.label(f'{f["recipient"]} · gefragt am {datum(f["at"])}').classes('text-xs text-muted')
                        ui.button('Antwort ist da', on_click=lambda fid=f['id']: store.followup_erledigt(fid, p)).props('flat no-caps dense')
                        ui.button('+7 Tage', on_click=lambda fid=f['id']: store.followup_spaeter(fid, 7)).props('flat no-caps dense')
        inhalt()
        live(inhalt.refresh)


@ui.page('/hm/raeume')
def raeume(request: Request):
    with seite(request, 'Räume & Zuständigkeit', nur_hm=True) as p:
        if not p:
            return
        ui.label('Räume und Zuständigkeit').classes('text-h5 titel')
        stand = store.kv_get('org_stand') or {}
        quelle = 'aus der Organisations-API' if settings.org_api_url else 'ohne Organisations-API (ORG_API_URL fehlt)'
        ui.label(f'Gruppen und Mitglieder {quelle}' + (f', zuletzt abgeglichen {zeit(stand["zeit"])}: {stand["mitglieder"]} Mitglieder, {stand["gruppen"]} Gruppen.' if stand.get('zeit') else '.')
                 ).classes('text-muted text-sm')
        if stand.get('raum_api'):
            ui.label(f'Räume aus der API: {stand.get("gemeinschaftsraeume", 0)} Gemeinschaftsräume, {stand.get("tops", 0)} Tops mit ihren Bewohner*innen.'
                     ).classes('text-muted text-sm')
        ui.label('Zuständig ist: von Hand gesetzt > die Gruppen, die den Raum auf ihrer Seite nennen (API) > ROOM_GROUPS > automatisch, wenn der '
                 'Gruppenname den Raum enthält. Bei mehreren Gruppen ist die erste maßgeblich für Ansprechperson und HV-Emails; informiert werden alle. '
                 'Ansprechperson einer Gruppe ist ihre Koordination, sonst Delegierte, außer sie wird hier von Hand gesetzt.').classes('text-muted text-xs')
        if settings.org_api_url:
            ui.button('Jetzt abgleichen', icon='sync', on_click=lambda: _abgleichen()).props('outline no-caps dense')
        gruppen = {g['name']: g['name'] for g in store.gruppen()}
        leute = {x['id']: x['name'] for x in store.mitglieder()}
        QUELLE = {'manual': 'von Hand', 'org': 'API', 'config': 'ROOM_GROUPS', 'auto': 'automatisch', '': ''}

        @ui.refreshable
        def inhalt():
            bereiche: dict[str, list] = {}
            for r in store.raeume():
                bereiche.setdefault(r['area'] or 'Sonstige Orte', []).append(r)
            for bereich, rs in bereiche.items():
                with ui.card().classes('w-full q-pa-md gap-1'):
                    ui.label(bereich).classes('text-weight-bold')
                    for r in rs:
                        with ui.row().classes('w-full items-center no-wrap gap-2'):
                            ui.label(f'{r["icon"]} {r["label"] or r["name"]}').classes('col-4')
                            if r['kind'] == 'top':
                                ui.label('Wohnung: Ansprechperson ist, wer meldet').classes('text-xs text-muted col')
                                continue
                            ui.select({'': '– keine –', **gruppen}, value=r['group_name'] or '', with_input=True,
                                      on_change=lambda e, n=r['name']: store.raum_gruppe_setzen(n, e.value or None)).props('outlined dense options-dense').classes('col')
                            weitere = store.raum_gruppen(r['name'])[1:]
                            ui.label(QUELLE.get(r['group_source'] or '', '') + (f' · auch {", ".join(weitere)}' if weitere else '')
                                     ).classes('text-xs text-muted').style('width: 140px')
                            ui.label(', '.join(k['name'] for _, k in store.raum_kontakte(r['name'])) or '–').classes('text-sm col-3 ellipsis')
            ui.label('Ansprechpersonen der Gruppen').classes('text-h6 q-mt-lg')
            belegt = sorted({g for r in store.raeume() for g in store.raum_gruppen(r['name'])})
            if not belegt:
                leer('Noch keinem Raum ist eine Gruppe zugeordnet.')
            for g in belegt:
                ks = store.kontakt_stand(g)
                rollen = ', '.join(f'{x["name"]} ({ {"coordination": "Koordination", "delegate": "Delegiert"}.get(x["role"], "Mitglied")})' for x in ks['rollen'])
                with ui.card().classes('w-full q-pa-md gap-1'):
                    ui.label(g).classes('text-weight-bold')
                    ui.label(rollen or 'keine Mitglieder').classes('text-xs text-muted')
                    with ui.row().classes('w-full items-center gap-2'):
                        haupt = ui.select({'': '– aus den Rollen –', **leute}, value=ks['person_id'] or '', label='Ansprechperson', with_input=True).props('outlined dense').classes('col')
                        vertretung = ui.select({'': '– keine –', **leute}, value=ks['deputy_id'] or '', label='Vertretung', with_input=True).props('outlined dense').classes('col')
                        aktiv = ui.switch('Vertretung aktiv', value=ks['deputy_active'])
                        ui.button('Speichern', on_click=lambda g=g, h=haupt, v=vertretung, a=aktiv: (store.kontakt_setzen(g, h.value or None, v.value or None, a.value),
                                                                                                     ui.notify('Gespeichert.'))).props('flat no-caps dense')
            ts = store.tops()
            if ts:
                with ui.expansion(f'Tops und Bewohner*innen ({len(ts)})', icon='home').classes('w-full q-mt-md'):
                    ui.label('Aus der Organisations-API. Wer in einem Top wohnt, sieht die Meldungen aus dieser Wohnung.').classes('text-xs text-muted')
                    with ui.grid(columns='auto auto 1fr').classes('gap-x-4 gap-y-1 text-sm'):
                        for t in ts:
                            ui.label(t['label'] or f'Top {t["name"]}').classes('text-weight-medium')
                            ui.label(org.stockwerk(t['floor'])).classes('text-muted')
                            ui.label(', '.join(t['bewohner']) or '–')
            with ui.expansion('Raum hinzufügen').classes('w-full q-mt-md'):
                with ui.row().classes('items-center gap-2'):
                    name = ui.input('Name').props('outlined dense')
                    icon = ui.input('Symbol', value='📍').props('outlined dense').style('width: 80px')
                    bereich = ui.input('Bereich', value='Sonstige Orte').props('outlined dense')
                    ui.button('Anlegen', on_click=lambda: (store.raum_anlegen(name.value, icon.value, bereich.value), inhalt.refresh()) if (name.value or '').strip() else None
                              ).props('unelevated color=primary no-caps')

        def _abgleichen():
            try:
                r = org.synchronisieren()
                ui.notify(f'Abgeglichen: {r}', type='positive')
            except Exception as fehler:  # noqa: BLE001
                ui.notify(f'Abgleich fehlgeschlagen: {fehler}', type='negative')
            inhalt.refresh()
        inhalt()


@ui.page('/hm/versand')
def versand(request: Request):
    with seite(request, 'Versand', nur_hm=True) as p:
        if not p:
            return
        ui.label('Versand').classes('text-h5 titel')
        wege = [x for x, an in [('Email (SMTP)', settings.smtp_enabled), ('Email-Eingang (IMAP)', settings.imap_enabled), ('Matrix', settings.matrix_enabled)] if an]
        ui.label(f'Eingerichtet: {", ".join(wege) or "nichts – Nachrichten werden nur gespeichert"}.').classes('text-muted text-sm')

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
