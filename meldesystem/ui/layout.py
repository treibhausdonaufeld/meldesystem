"""Rahmen jeder Seite: Kopf mit Logo, Navigation, Personenwahl (nur ohne Anmeldung) und Aktualisierung."""
import html
import json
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


def _nav(ziel: str, emoji: str, text: str, pfad: str, zahl: int = 0, alarm: bool = False, neu: int = 0, wieder: int = 0,
         einheit: str = '', pille: bool = False) -> None:
    aktiv = pfad == ziel or (ziel != '/' and pfad.startswith(ziel + '/') and ziel != '/hm')
    with ui.link(target=ziel).classes('nav-item' + (' nav-pille' if pille else '') + (' on' if aktiv else '')):
        ui.label(emoji)
        ui.label(text).classes('nav-text')
        if neu or wieder:  # neue und wieder geöffnete Meldungen zuerst (untereinander), die Gesamtzahl steht auf der Seite
            with ui.element('div').classes('counts'):
                if neu:
                    ui.label(f'{neu} neu').classes('count neu')
                if wieder:
                    ui.label(f'↺ {wieder}').classes('count wieder').tooltip(f'{wieder} wieder geöffnet')
        elif zahl:
            ui.label(f'{zahl}{einheit}').classes(('count alert' if alarm else 'count') + (' mit-einheit' if einheit else ''))


def _modus(pfad: str, hm: bool) -> str:
    """Hausmeisterei-Ansicht oder „Meine Meldungen“: nach der Seite, bei einer Meldung wie zuletzt."""
    if not hm:
        return 'meine'
    if pfad == '/':  # Willkommensseite: ändert nichts an der zuletzt gewählten Ansicht
        return app.storage.user.get('modus', 'meine')
    if pfad.startswith('/hm'):
        modus = 'hm'
    elif pfad in ('/meine', '/neu', '/bereich', '/teams'):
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
    """Push bei „dringend“ über Matrix: jede Person der Hausmeisterei schaltet ihn selbst ein; erst dann gibt es die
    Nachtruhe, und erst mit Nachtruhe die Uhrzeiten."""
    stunden = {h: f'{h:02d}:00' for h in range(24)}
    with ui.column().classes('nav-box gap-1 w-full'):
        def push_an(wert: bool):
            store.push_setzen(p['id'], wert)
            hinweis.refresh()

        def speichern(an=None, von=None, bis=None):
            x = store.person(p['id'])
            store.nachtruhe_setzen(p['id'], x['quiet_on'] if an is None else an, x['quiet_from'] if von is None else von, x['quiet_to'] if bis is None else bis)
            hinweis.refresh()
        push = ui.checkbox('Benachrichtige mich bei dringenden Fällen per Pushnachricht', value=bool(p.get('push_on', 1)),
                           on_change=lambda e: push_an(e.value)).props('dense').classes('push-wahl')
        an = ui.checkbox('Nachtruhe', value=bool(p.get('quiet_on')), on_change=lambda e: speichern(an=e.value)).props('dense').classes('q-ml-md')
        an.bind_visibility_from(push, 'value')
        with ui.row().classes('items-center no-wrap gap-1 q-ml-md') as zeiten:
            ui.label('von').classes('text-xs')
            ui.select({h: stunden[h] for h in [18, 19, 20, 21, 22, 23, 0]}, value=p.get('quiet_from', 22),
                      on_change=lambda e: speichern(von=e.value)).props('dense outlined options-dense hide-dropdown-icon').style('width: 72px')
            ui.label('bis').classes('text-xs')
            ui.select({h: stunden[h] for h in range(4, 12)}, value=p.get('quiet_to', 7),
                      on_change=lambda e: speichern(bis=e.value)).props('dense outlined options-dense hide-dropdown-icon').style('width: 72px')
        zeiten.bind_visibility_from(push, 'value', backward=lambda v: bool(v and an.value))
        zeiten.bind_visibility_from(an, 'value', backward=lambda v: bool(v and push.value))

        @ui.refreshable
        def hinweis():
            x = store.person(p['id'])
            if not x.get('push_on', 1):
                text = 'Du bekommst keine Pushnachrichten.'
            elif x['quiet_on']:
                text = f'Nachts kommt der Push erst um {x["quiet_to"]:02d}:00 Uhr.'
            else:
                text = 'Dringende Meldungen kommen immer sofort.'
            ui.label(text).classes('text-xs text-muted')
        hinweis()


def _haushalte_box(pfad: str) -> None:
    """Wie viele Haushalte „Habe alles kontrolliert“ noch nicht bestätigt haben; ein Klick öffnet die Liste mit Erinnerung."""
    offen, alle = store.haushalte_stand()
    if not alle:
        return
    with ui.link(target='/hm/haushalte').classes('haushalt-box' + (' fertig' if not offen else '') + (' on' if pfad == '/hm/haushalte' else '')):
        if offen:
            ui.label(str(offen)).classes('hb-zahl')
            ui.label(f'{"Haushalt hat" if offen == 1 else "Haushalte haben"} noch nicht bestätigt, dass alles stimmt').classes('hb-text')
        else:
            ui.label('✓').classes('hb-zahl')
            ui.label(f'Alle {alle} Haushalte haben bestätigt, dass alles stimmt').classes('hb-text')


@contextmanager
def seite(request: Request, titel: str, nur_hm: bool = False, ohne_nav: bool = False) -> Iterator[dict]:
    """with seite(request, 'Titel') as p: ... – Kopf, Navigation und Prüfung der Rechte. ohne_nav: ohne linke Spalte (Willkommensseite)."""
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
        if not ohne_nav:
            ui.button(icon='menu', on_click=lambda: ui.run_javascript("document.querySelector('.rahmen').classList.toggle('nav-offen')")
                      ).props('flat round dense color=white').classes('lt-md').props('aria-label="Menü"')
        theme.logo(kopf=True)
        ui.label('Meldesystem').classes('titel-kopf gt-xs')
        ui.space()
        if settings.auth_enabled:
            ui.button(icon='logout', on_click=lambda: ui.navigate.to('/auth/logout')).props('flat round dense color=white aria-label="Abmelden"').tooltip('Abmelden')
        ui.label(initialen(p['name'])).classes('avatar').tooltip(p['name'] + (f' · Top {p["top"]}' if p.get('top') else ''))
    with ui.element('div').classes('rahmen' + (' ohne-nav' if ohne_nav else '')):
        with ui.element('aside').classes('nc-nav' + (' hidden' if ohne_nav else '')):
            if hm:
                with ui.element('div').classes('modus'):
                    ui.link('Meine Meldungen', '/meine').classes('on' if modus == 'meine' else '')
                    ui.link('Hausmeisterei', '/hm').classes('on' if modus == 'hm' else '')
            if modus == 'hm':
                db = store.get_db()
                _nav('/hm', '🗂️', 'Alle Meldungen', pfad, db.wert("SELECT COUNT(*) FROM tickets WHERE status<>'erledigt'", (), 0),
                     neu=store.zahl_neu(), wieder=store.zahl_wieder_geoeffnet(), einheit=' offen')  # „Alle Meldungen 109“ las sich wie alle
                _nav('/hm/hv', '✉️', 'An HV melden', pfad, db.wert("SELECT COUNT(*) FROM tickets WHERE status='neu'", (), 0), alarm=True)
                _nav('/hm/posteingang', '📬', 'Posteingang HV', pfad, db.wert('SELECT COUNT(*) FROM inbox WHERE processed=0', (), 0), alarm=True)
                _nav('/hm/erinnerungen', '⏰', 'Erinnerungen', pfad,
                     len(store.faellige_hv_erinnerungen()) + len(store.faellige_weitere()) + int(store.gw_erinnerung_faellig()), alarm=True)
                _nav('/hm/gewerke', '🧑‍🔧', 'Gewerke bündeln', pfad)
                _nav('/hm/raeume', '🏘️', 'Räume & Zuständigkeit', pfad)
                _nav('/hm/versand', '📤', 'Versand', pfad)
                _haushalte_box(pfad)
                _push_karte(p)
            elif not ohne_nav:
                ui.link('+ Neue Meldung', '/neu').classes('neu-knopf')
                eigene = [t for t in store.meldungen_von(p) if t['status'] != 'erledigt']
                _nav('/meine', '🗂️', 'Meine Meldungen', pfad, len(eigene) or len(store.faellige_nachfragen(p)), alarm=bool(store.faellige_nachfragen(p)),
                     pille=True)
                if store.teams_mit_raeumen(p['id']):  # ersetzt „Mein Bereich“ (Wunsch Christian 20.12.2026)
                    team_offen = {t['id'] for _, _, ts in store.meldungen_an_teams(p) for t in ts if t['status'] != 'erledigt'}
                    _nav('/teams', '👥', 'Meldungen an meine Teams', pfad, len(team_offen), pille=True)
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


def abschluss_bestaetigen(ts: list[dict], ja: Callable[[str], None], notiz: bool = False) -> None:
    """Bestätigungsfenster beim Abschließen (Wunsch Christian 13.12.2026), mit Pillen „Bestätigen“ und „Später“.
    Steht dabei, ob die Hausverwaltung automatisch informiert wird. „Später“ schließt nur das Fenster, die Meldung bleibt offen.
    ja bekommt die freiwillige Notiz (nur mit notiz=True abgefragt)."""
    hv = sum(store.abschluss_informiert_hv(t) for t in ts)
    mehrere = len(ts) > 1
    with ui.context.client.content, ui.dialog() as dlg, ui.card().classes('q-pa-lg gap-3').style('width: 480px; max-width: 100%'):
        ui.label(f'{len(ts)} Meldungen sind erledigt? Wunderbar!' if mehrere else 'Das Problem ist erledigt? Wunderbar!').classes('text-h6')
        if hv:
            ui.label(f'Mit Klick auf Bestätigen wird bei {hv} davon auch die Hausverwaltung informiert.' if mehrere
                     else 'Mit Klick auf Bestätigen wird auch die Hausverwaltung informiert.')
        else:
            ui.label('Mit Klick auf Bestätigen {} abgeschlossen.'.format('werden sie' if mehrere else 'wird die Meldung'))
        feld = ui.input('Was ist passiert? (freiwillig)').props('outlined').classes('w-full') if notiz else None

        def bestaetigen() -> None:
            dlg.close()
            ja((feld.value or '') if feld else '')
        with ui.row().classes('gap-2 q-mt-sm'):
            ui.button('Bestätigen', icon='check', on_click=bestaetigen).props('unelevated rounded no-caps color=positive').classes('pille-gross')
            ui.button('Später', on_click=dlg.close).props('outline rounded no-caps').classes('pille-gross')
    dlg.open()


# Feuerwerk wie im Prototyp: Raketen steigen auf und zerplatzen in Funken mit Schweif (etwa 2,5 s).
# Je Banner nur einmal pro Browser-Tab (sessionStorage), weil die Seite bei Änderungen neu zeichnet.
FEUERWERK = """((ids) => { if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
let schon = []; try { schon = JSON.parse(sessionStorage.getItem('gefeiert') || '[]'); } catch (e) {}
const funken = (b) => { const cv = document.createElement('canvas'); cv.className = 'feuerwerk'; b.appendChild(cv);
  const r = cv.getBoundingClientRect(), k = window.devicePixelRatio || 1; if (!r.width) { cv.remove(); return; }
  cv.width = r.width * k; cv.height = r.height * k; const c = cv.getContext('2d'); c.scale(k, k); c.lineCap = 'round';
  const farben = ['#ffd166', '#ff6b6b', '#4dd4ff', '#ffffff', '#ff9ff3', '#8affc1', '#ffb347', '#c3a6ff'], teile = [], raketen = [], STEIG = 320, B = r.width, H = r.height;
  const rakete = (x, y, start) => { raketen.push({ x, y, start }); const n = 54 + (Math.random() * 16 | 0), f1 = farben[Math.random() * farben.length | 0], f2 = farben[Math.random() * farben.length | 0];
    for (let i = 0; i < n; i++) { const w = i / n * Math.PI * 2 + Math.random() * .25, v = 2.2 + Math.random() * 2.2;
      teile.push({ x, y, vx: Math.cos(w) * v, vy: Math.sin(w) * v, start: start + STEIG, leben: 1100 + Math.random() * 700, farbe: i % 3 ? f1 : f2, r: 1.6 + Math.random() * 1.6, funkeln: Math.random() < .35 }); } };
  [[.2, .3, 0], [.62, .22, 300], [.86, .42, 620], [.4, .5, 940], [.74, .18, 1250]].forEach(([x, y, s]) => rakete(B * x, H * y, s));
  const ort = (p, a) => { const s = a / 16, weg = 30 * (1 - Math.exp(-s / 30)); return [p.x + p.vx * weg, p.y + p.vy * weg + .0045 * s * s]; };
  const t0 = performance.now();
  const bild = (t) => { const dt = t - t0; let lebt = false; c.clearRect(0, 0, B, H);
    for (const q of raketen) { const a = dt - q.start; if (a < 0) { lebt = true; continue; } if (a > STEIG) continue; lebt = true;
      const f = a / STEIG, y = H + 10 - (H + 10 - q.y) * (1 - Math.pow(1 - f, 2)), y0 = Math.min(H + 10, y + 26), g = c.createLinearGradient(q.x, y0, q.x, y);
      g.addColorStop(0, 'rgba(255,220,150,0)'); g.addColorStop(1, 'rgba(255,240,200,.95)'); c.strokeStyle = g; c.lineWidth = 2.2;
      c.beginPath(); c.moveTo(q.x, y0); c.lineTo(q.x, y); c.stroke(); c.fillStyle = '#fff'; c.beginPath(); c.arc(q.x, y, 2.4, 0, 7); c.fill(); }
    for (const p of teile) { const a = dt - p.start; if (a > p.leben) continue; lebt = true; if (a < 0) continue;
      const f = 1 - a / p.leben, [x, y] = ort(p, a), [x0, y0] = ort(p, Math.max(0, a - 70)), hell = p.funkeln && f < .6 ? (Math.sin(a / 35) > 0 ? 1 : .25) : 1;
      c.globalAlpha = Math.max(0, f) * hell; c.strokeStyle = p.farbe; c.lineWidth = p.r * (.6 + f * .8); c.beginPath(); c.moveTo(x0, y0); c.lineTo(x, y); c.stroke();
      if (a < 260) { c.globalAlpha = (1 - a / 260) * .5; c.fillStyle = p.farbe; c.beginPath(); c.arc(p.x, p.y, 18 * (1 - a / 260) + 4, 0, 7); c.fill(); } }
    c.globalAlpha = 1; if (lebt) requestAnimationFrame(bild); else cv.remove(); };
  requestAnimationFrame(bild); };
setTimeout(() => { let n = 0;
  for (const id of ids) { if (schon.includes(id)) continue; const b = document.querySelector('.erfolg-banner[data-id="' + id + '"]'); if (!b) continue;
    schon.push(id); setTimeout(() => funken(b), n++ * 260); }
  try { sessionStorage.setItem('gefeiert', JSON.stringify(schon)); } catch (e) {} }, 300); })(__IDS__)"""


def feuerwerk(ids: list[str]) -> None:
    """Feuerwerk über Erfolgsbannern, die in diesem Browser-Tab noch nicht gefeiert wurden."""
    if ids:
        ui.run_javascript(FEUERWERK.replace('__IDS__', json.dumps(ids)))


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
