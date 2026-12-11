"""Rahmen jeder Seite: Kopf mit Logo, Navigation, Personenwahl (nur ohne Anmeldung) und Aktualisierung."""
import html
from contextlib import contextmanager
from typing import Callable, Iterator

from fastapi import Request
from nicegui import app, ui

from .. import store
from ..auth import aktuelle_person
from ..config import settings
from ..domain import DRINGLICHKEIT, STATUS, STATUS_KURZ, jetzt
from . import theme


class Weiterleitung(Exception):
    pass


def _nav(ziel: str, emoji: str, text: str, pfad: str, zahl: int = 0, alarm: bool = False, neu: int = 0) -> None:
    aktiv = pfad == ziel or (ziel != '/' and pfad.startswith(ziel + '/') and ziel != '/hm')
    with ui.link(target=ziel).classes('nav-item' + (' on' if aktiv else '')):
        ui.label(emoji)
        ui.label(text).classes('nav-text')
        if neu:  # neue Meldungen zuerst, die Gesamtzahl steht auf der Seite
            ui.label(f'{neu} neu').classes('count neu')
        elif zahl:
            ui.label(str(zahl)).classes('count alert' if alarm else 'count')


def _modus(pfad: str, hm: bool) -> str:
    """Hausmeisterei-Ansicht oder „Meine Meldungen“: nach der Seite, bei einer Meldung wie zuletzt."""
    if not hm:
        return 'meine'
    if pfad.startswith('/hm'):
        modus = 'hm'
    elif pfad in ('/', '/neu', '/bereich'):
        modus = 'meine'
    else:
        modus = app.storage.user.get('modus', 'hm')
    app.storage.user['modus'] = modus
    return modus


def initialen(name: str) -> str:
    teile = [x for x in name.split() if x[:1].isalpha()]
    return ''.join(x[0] for x in teile[:2]).upper() or '?'


def _personenwahl(p: dict) -> None:
    leute = {x['id']: f'{x["name"]}{" · Top " + x["top"] if x["top"] else ""}{" · HM" if store.ist_hm(x) else ""}' for x in store.mitglieder()}
    if not leute:
        return

    def wechseln(e):
        app.storage.user['dev_uid'] = e.value
        ui.navigate.reload()

    with ui.column().classes('dev-box gap-1 w-full'):
        ui.html('<b>Nur im Probebetrieb</b>', sanitize=False)
        ui.label('Ohne Anmeldung: Personen sind wählbar' + (', alle Beispieldaten sind erfunden.' if settings.seed_examples else '.'))
        ui.label('Angemeldet als:')
        ui.select(leute, value=p['id'] if p['id'] in leute else None, with_input=True, on_change=wechseln).props('dense outlined options-dense').classes('w-full bg-surface')


def _push_karte(p: dict) -> None:
    """Push bei „dringend“ über Matrix; Nachtruhe stellt jede Person der Hausmeisterei selbst ein."""
    stunden = {h: f'{h:02d}:00' for h in range(24)}
    with ui.column().classes('nav-box gap-1 w-full'):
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
    modus = _modus(pfad, hm)
    ui.page_title(f'{titel} · Meldesystem Treibhaus Donaufeld')
    with ui.header().classes('kopf items-center q-px-md gap-3 no-print'):
        ui.button(icon='menu', on_click=lambda: ui.run_javascript("document.querySelector('.rahmen').classList.toggle('nav-offen')")
                  ).props('flat round dense color=white').classes('lt-md').props('aria-label="Menü"')
        theme.logo(kopf=True)
        ui.label('Meldesystem').classes('titel-kopf gt-xs')
        ui.space()
        if settings.auth_enabled:
            ui.button(icon='logout', on_click=lambda: ui.navigate.to('/auth/logout')).props('flat round dense color=white aria-label="Abmelden"').tooltip('Abmelden')
        ui.label(initialen(p['name'])).classes('avatar').tooltip(p['name'] + (f' · Top {p["top"]}' if p.get('top') else ''))
    with ui.element('div').classes('rahmen'):
        with ui.element('aside').classes('nc-nav'):
            if hm:
                with ui.element('div').classes('modus'):
                    ui.link('Meine Meldungen', '/').classes('on' if modus == 'meine' else '')
                    ui.link('Hausmeisterei', '/hm').classes('on' if modus == 'hm' else '')
            if modus == 'hm':
                db = store.get_db()
                _nav('/hm', '🗂️', 'Alle Meldungen', pfad, db.wert("SELECT COUNT(*) FROM tickets WHERE status<>'erledigt'", (), 0),
                     neu=db.wert("SELECT COUNT(*) FROM tickets WHERE seen_hm=0 AND status<>'erledigt'", (), 0))
                _nav('/hm/hv', '✉️', 'An HV melden', pfad, db.wert("SELECT COUNT(*) FROM tickets WHERE status='neu'", (), 0), alarm=True)
                _nav('/hm/posteingang', '📬', 'Posteingang HV', pfad, db.wert('SELECT COUNT(*) FROM inbox WHERE processed=0', (), 0), alarm=True)
                _nav('/hm/erinnerungen', '⏰', 'Erinnerungen', pfad,
                     len(store.faellige_hv_erinnerungen()) + len(store.faellige_weitere()) + int(store.gw_erinnerung_faellig()), alarm=True)
                _nav('/hm/gewerke', '🧑‍🔧', 'Gewerke bündeln', pfad)
                _nav('/hm/raeume', '🏘️', 'Räume & Zuständigkeit', pfad)
                _nav('/hm/versand', '📤', 'Versand', pfad)
                _push_karte(p)
            else:
                ui.link('+ Neue Meldung', '/neu').classes('neu-knopf')
                eigene = [t for t in store.meldungen_von(p) if t['status'] != 'erledigt']
                _nav('/', '🗂️', 'Meine Meldungen', pfad, len(eigene) or len(store.faellige_nachfragen(p)), alarm=bool(store.faellige_nachfragen(p)))
                if store.kontakt_gruppen(p['id']):
                    _nav('/bereich', '🏠', 'Mein Bereich', pfad)
            if settings.dev_mode:
                _personenwahl(p)
        with ui.element('main').classes('inhalt').on('click', js_handler="() => document.querySelector('.rahmen').classList.remove('nav-offen')"):
            if nur_hm and not hm:
                ui.label('Diese Seite ist nur für die Hausmeisterei.').classes('fehler q-pa-md')
                yield None
                return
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
    ui.context.client.__dict__.setdefault('_live', []).append(pruefen)


def sofort() -> None:
    """Nach einer Aktion gleich neu zeichnen, statt auf die nächste Abfrage zu warten."""
    for pruefen in ui.context.client.__dict__.get('_live', []):
        pruefen()


# ---------- kleine Bausteine ----------
KONFETTI = """(() => { if (matchMedia('(prefers-reduced-motion: reduce)').matches) return; const f = ['🎉','✨','🎊','⭐','💚','💜'];
for (let i = 0; i < 44; i++) { const s = document.createElement('span'); s.textContent = f[i % f.length]; s.className = 'konfetti';
s.style.left = Math.random() * 100 + 'vw'; s.style.animationDelay = Math.random() * .7 + 's'; s.style.fontSize = (16 + Math.random() * 18) + 'px';
document.body.appendChild(s); setTimeout(() => s.remove(), 3600); } })()"""


def konfetti() -> None:
    ui.run_javascript(KONFETTI)


def drucken() -> None:
    ui.run_javascript('window.print()')


def pill(text: str, art: str = '') -> ui.label:
    return ui.label(text).classes(f'pill {art}')


def dringlichkeit_chip(n: int, lang: bool = False) -> ui.label:
    d = DRINGLICHKEIT.get(n, DRINGLICHKEIT[2])
    return pill(f'{n}. {d["kurz"]}' if lang else d['kurz'], f'd{n}')


def stand_chip(status: str, lang: bool = True) -> ui.label:
    return pill((STATUS if lang else STATUS_KURZ)[status], f's-{status}')


def gw_chip() -> ui.label:
    return pill('🛡️ Gewährleistung GU', 'gw')


def titel(text: str, sub: str = '') -> None:
    ui.html(f'<h1 class="seitentitel">{html.escape(text)}</h1>', sanitize=False)
    if sub:
        ui.label(sub).classes('sub')


def knopf(text: str, on_click=None, icon: str | None = None, primaer: bool = False) -> ui.button:
    """Pillenknopf wie im Prototyp."""
    b = ui.button(text, icon=icon, on_click=on_click).props('no-caps unelevated' + (' color=primary' if primaer else '')).classes('' if primaer else 'knopf')
    return b


def leer(text: str) -> None:
    ui.label(text).classes('text-muted q-pa-lg text-center w-full')


def alter_text(t: float) -> str:
    d = int((jetzt() - t) // 86400)
    return 'heute' if d == 0 else 'gestern' if d == 1 else f'vor {d} Tagen'
