"""Rahmen jeder Seite: Kopf mit Logo, Navigation, Personenwahl (nur ohne Anmeldung) und Aktualisierung."""
from contextlib import contextmanager
from typing import Callable, Iterator

from fastapi import Request
from nicegui import app, ui

from .. import store
from ..auth import aktuelle_person
from ..config import settings
from ..domain import DRINGLICHKEIT, STATUS_KURZ, jetzt
from . import theme


class Weiterleitung(Exception):
    pass


def _nav_eintrag(ziel: str, icon: str, text: str, aktiv: str, zahl: int = 0) -> None:
    with ui.item(on_click=lambda: ui.navigate.to(ziel)).classes('aktiv' if aktiv == ziel else '').props('clickable dense'):
        with ui.item_section().props('avatar'):
            ui.icon(icon).style('color: var(--icon)')
        with ui.item_section():
            ui.item_label(text)
        if zahl:
            with ui.item_section().props('side'):
                ui.badge(str(zahl)).props('rounded color=primary')


def _personenwahl(p: dict) -> None:
    leute = {x['id']: f'{x["name"]}{" · Top " + x["top"] if x["top"] else ""}{" · HM" if store.ist_hm(x) else ""}' for x in store.mitglieder()}
    if not leute:
        return

    def wechseln(e):
        app.storage.user['dev_uid'] = e.value
        ui.navigate.reload()

    ui.label('Ausprobieren als').classes('text-xs text-muted q-mt-md q-px-md')
    ui.select(leute, value=p['id'] if p['id'] in leute else None, with_input=True, on_change=wechseln).props('dense outlined options-dense').classes('q-px-md w-full')


def _push_karte(p: dict) -> None:
    """Push bei „dringend“ über Matrix; Nachtruhe stellt jede Person der Hausmeisterei selbst ein."""
    stunden = {h: f'{h:02d}:00' for h in range(24)}
    with ui.expansion('🔔 Push', value=True).classes('w-full q-px-sm text-sm'):
        ui.label('Push bei „dringend“').classes('text-weight-bold')

        def speichern(an=None, von=None, bis=None):
            x = store.person(p['id'])
            store.nachtruhe_setzen(p['id'], x['quiet_on'] if an is None else an, x['quiet_from'] if von is None else von, x['quiet_to'] if bis is None else bis)
            hinweis.refresh()
        an = ui.checkbox('Nachtruhe', value=bool(p.get('quiet_on')), on_change=lambda e: speichern(an=e.value)).props('dense')
        with ui.row().classes('items-center no-wrap gap-1'):
            ui.label('von').classes('text-xs')
            von = ui.select({h: stunden[h] for h in [18, 19, 20, 21, 22, 23, 0]}, value=p.get('quiet_from', 22),
                            on_change=lambda e: speichern(von=e.value)).props('dense outlined options-dense hide-dropdown-icon').style('width: 72px')
            ui.label('bis').classes('text-xs')
            bis = ui.select({h: stunden[h] for h in range(4, 12)}, value=p.get('quiet_to', 7),
                            on_change=lambda e: speichern(bis=e.value)).props('dense outlined options-dense hide-dropdown-icon').style('width: 72px')
        von.bind_enabled_from(an, 'value')
        bis.bind_enabled_from(an, 'value')

        @ui.refreshable
        def hinweis():
            x = store.person(p['id'])
            ui.label(f'Nachts kommt der Push erst um {x["quiet_to"]:02d}:00 Uhr.' if x['quiet_on'] else 'Dringende Meldungen kommen immer sofort.').classes('text-xs text-muted')
        hinweis()


@contextmanager
def seite(request: Request, titel: str, nur_hm: bool = False) -> Iterator[dict]:
    """with seite(request, 'Titel') as p: ... – Kopf, Navigation und Prüfung der Rechte."""
    p = aktuelle_person(request)
    if not p:
        ui.navigate.to(f'/auth/login?weiter={request.url.path}')
        yield None
        return
    hm = store.ist_hm(p)
    pfad = request.url.path
    ui.page_title(f'{titel} · Meldesystem Treibhaus Donaufeld')
    with ui.header().classes('kopf items-center q-px-md q-py-sm gap-3'):
        ui.button(icon='menu', on_click=lambda: drawer.toggle()).props('flat round dense').style('color: var(--ink)')
        theme.logo()
        ui.label('Meldesystem').classes('text-subtitle1 text-weight-bold gt-xs').style('color: var(--ink)')
        ui.space()
        ui.button('Melden', icon='add', on_click=lambda: ui.navigate.to('/neu')).props('unelevated color=primary rounded no-caps').classes('rund')
    with ui.left_drawer(value=True).props('width=260 breakpoint=900 bordered') as drawer:
        with ui.column().classes('w-full gap-0 q-pt-sm'):
            with ui.row().classes('q-px-md q-pb-sm items-center no-wrap'):
                ui.icon('account_circle', size='md').style('color: var(--icon)')
                with ui.column().classes('gap-0'):
                    ui.label(p['name']).classes('text-weight-bold')
                    ui.label(' · '.join(x for x in [f'Top {p["top"]}' if p.get('top') else '', 'Hausmeisterei' if hm else ''] if x)).classes('text-xs text-muted')
            with ui.list().classes('w-full q-px-sm'):
                _nav_eintrag('/', 'inbox', 'Meine Meldungen', pfad, len(store.faellige_nachfragen(p)))
                _nav_eintrag('/neu', 'add_circle_outline', 'Neue Meldung', pfad)
                if store.kontakt_gruppen(p['id']):
                    _nav_eintrag('/bereich', 'meeting_room', 'Mein Bereich', pfad)
                if hm:
                    ui.separator().classes('q-my-sm')
                    ui.item_label('Hausmeisterei').props('header').classes('text-xs text-muted q-py-xs')
                    _nav_eintrag('/hm', 'dashboard', 'Alle Meldungen', pfad, store.get_db().wert("SELECT COUNT(*) FROM tickets WHERE seen_hm=0 AND status<>'erledigt'", (), 0))
                    _nav_eintrag('/hm/hv', 'send', 'An HV melden', pfad, store.get_db().wert("SELECT COUNT(*) FROM tickets WHERE status='neu'", (), 0))
                    _nav_eintrag('/hm/posteingang', 'mark_email_unread', 'Posteingang', pfad, store.get_db().wert('SELECT COUNT(*) FROM inbox WHERE processed=0', (), 0))
                    _nav_eintrag('/hm/erinnerungen', 'notifications', 'Erinnerungen', pfad,
                                 len(store.faellige_hv_erinnerungen()) + len(store.faellige_weitere()) + int(store.gw_erinnerung_faellig()))
                    _nav_eintrag('/hm/raeume', 'apartment', 'Räume & Zuständigkeit', pfad)
                    _nav_eintrag('/hm/versand', 'outbox', 'Versand', pfad)
            if hm:
                _push_karte(p)
            if settings.dev_mode:
                _personenwahl(p)
            ui.space()
            if settings.auth_enabled:
                ui.button('Abmelden', icon='logout', on_click=lambda: ui.navigate.to('/auth/logout')).props('flat no-caps').classes('q-ma-md')
    if nur_hm and not hm:
        ui.label('Diese Seite ist nur für die Hausmeisterei.').classes('fehler q-pa-md')
        yield None
        return
    if settings.dev_mode:
        ui.label('Probebetrieb ohne Anmeldung: Personen sind wählbar' + (', alle Beispieldaten sind erfunden.' if settings.seed_examples else '.')).classes('hinweis q-px-md q-py-xs text-sm w-full')
    yield p


def live(neu_zeichnen: Callable[[], None], sekunden: float = 3) -> None:
    """Zeichnet einen Bereich neu, sobald sich im System etwas geändert hat (andere Personen, Emails, Matrix)."""
    stand = {'v': store.version()}

    def pruefen():
        v = store.version()
        if v != stand['v']:
            stand['v'] = v
            neu_zeichnen()
    ui.timer(sekunden, pruefen)


# ---------- kleine Bausteine ----------
def dringlichkeit_chip(n: int) -> None:
    d = DRINGLICHKEIT.get(n, DRINGLICHKEIT[2])
    ui.chip(d['kurz'], icon={1: 'priority_high', 2: 'schedule', 3: 'hourglass_empty'}[n]).props(f'dense outline color={d["farbe"]}')


def stand_chip(status: str) -> None:
    farbe = {'neu': 'warning', 'gemeldet': 'primary', 'erledigt': 'positive'}[status]
    ui.chip(STATUS_KURZ[status]).props(f'dense color={farbe} text-color=white' if status != 'gemeldet' else 'dense color=primary text-color=white')


def gw_chip() -> None:
    ui.chip('🛡️ Gewährleistung GU').props('dense color=purple-7 text-color=white')


def leer(text: str) -> None:
    ui.label(text).classes('text-muted q-pa-lg text-center w-full')


def alter_text(t: float) -> str:
    d = int((jetzt() - t) // 86400)
    return 'heute' if d == 0 else 'gestern' if d == 1 else f'vor {d} Tagen'
