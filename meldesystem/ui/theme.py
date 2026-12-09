"""Aussehen wie neu.treibhausdonaufeld.at: Farben, Schrift (Kumbh Sans) und Logo, hell und dunkel.

Hell/Dunkel folgt der Systemeinstellung (ui.run(dark=None) -> Quasar setzt body.body--dark). Die Farben stehen als
CSS-Variablen bereit; für den ersten Seitenaufbau gilt zusätzlich prefers-color-scheme."""
from nicegui import ui

HELL = {
    'bg': '#faf8f3', 'surface': '#ffffff', 'surface-2': '#ece6f4', 'tint': '#f0ece2', 'line': '#e2ddd1', 'line-soft': '#ede9e0', 'line-strong': '#c9c0ae',
    'field': '#7a7262', 'ink': '#1e1c19', 'muted': '#5f5a50', 'primary': '#4a2c7a', 'primary-hover': '#3a2262', 'on-primary': '#ffffff',
    'primary-text': '#2f4410', 'link': '#5d7a10', 'icon': '#5d7a10', 'leaf': '#5d7a10', 'band': '#5d7a10', 'band-2': '#4a620c', 'on-band': '#ffffff',
    'footer': '#1e1c19', 'on-footer': '#cfc9bc', 'todo-bg': '#fff0b3', 'todo-ink': '#5e4300', 'err': '#a3261b', 'err-text': '#8a2e1f',
    'err-bg': '#fcedea', 'ok-bg': '#e8efd6',
}
DUNKEL = {
    'bg': '#151410', 'surface': '#1f1d19', 'surface-2': '#2a2238', 'tint': '#26231e', 'line': '#36322b', 'line-soft': '#2c2924', 'line-strong': '#504a40',
    'field': '#9a9282', 'ink': '#f1eee6', 'muted': '#bdb6a8', 'primary': '#b7a2dc', 'primary-hover': '#cdbfe6', 'on-primary': '#1a1320',
    'primary-text': '#dde7c0', 'link': '#b9d27a', 'icon': '#a9c46a', 'leaf': '#a9c46a', 'band': '#1e2a0e', 'band-2': '#18220a', 'on-band': '#f1eee6',
    'footer': '#0e0d0b', 'on-footer': '#bdb6a8', 'todo-bg': '#4a3c0a', 'todo-ink': '#ffe38a', 'err': '#f07a6a', 'err-text': '#ff9e90',
    'err-bg': '#3a1a15', 'ok-bg': '#26301a',
}
# Quasar-Farben je Modus (bg-primary, text-negative, Buttons, Chips …)
Q_HELL = {'primary': '#4a2c7a', 'secondary': '#5d7a10', 'accent': '#5d7a10', 'positive': '#5d7a10', 'negative': '#a3261b', 'warning': '#b26a00',
          'info': '#4a2c7a', 'dark': '#1f1d19', 'dark-page': '#151410'}
Q_DUNKEL = {'primary': '#b7a2dc', 'secondary': '#a9c46a', 'accent': '#b9d27a', 'positive': '#a9c46a', 'negative': '#f07a6a', 'warning': '#ffc95a',
            'info': '#b7a2dc', 'dark': '#1f1d19', 'dark-page': '#151410'}


def _vars(farben: dict, quasar: dict) -> str:
    # !important: NiceGUI setzt die Quasar-Farben als Inline-Style am body
    return ' '.join(f'--{k}:{v};' for k, v in farben.items()) + ' ' + ' '.join(f'--q-{k}:{v} !important;' for k, v in quasar.items())


CSS = f"""
@font-face {{ font-family: 'Kumbh Sans Variable'; font-style: normal; font-display: swap; font-weight: 100 900;
  src: url('/static/kumbh-sans-latin-wght.woff2') format('woff2-variations'), url('/static/kumbh-sans-latin-wght.woff2') format('woff2'); }}
:root {{ {_vars(HELL, Q_HELL)} color-scheme: light dark; }}
body {{ {_vars(HELL, Q_HELL)} }}
@media (prefers-color-scheme: dark) {{ :root, body {{ {_vars(DUNKEL, Q_DUNKEL)} }} }}
body.body--light {{ {_vars(HELL, Q_HELL)} }}
body.body--dark {{ {_vars(DUNKEL, Q_DUNKEL)} }}
html, body {{ background: var(--bg); color: var(--ink); }}
body, .q-field, .q-btn, .q-item, .q-chip, .q-tab, .q-notification {{ font-family: 'Kumbh Sans Variable', 'Kumbh Sans', system-ui, sans-serif; }}
body {{ font-size: 15px; -webkit-font-smoothing: antialiased; }}
h1, h2, h3, .titel {{ font-weight: 700; letter-spacing: -0.01em; color: var(--ink); }}
a, .link {{ color: var(--link); }}
.nicegui-content {{ padding: 16px; max-width: 1200px; margin: 0 auto; }}
.text-muted {{ color: var(--muted) !important; }}
.bg-surface {{ background: var(--surface) !important; }}
.bg-tint {{ background: var(--tint) !important; }}
.q-header.kopf {{ background: var(--surface) !important; color: var(--ink); border-bottom: 1px solid var(--line); }}
.q-drawer {{ background: var(--surface) !important; border-right: 1px solid var(--line); }}
.q-card, .karte {{ background: var(--surface); color: var(--ink); border: 1px solid var(--line); border-radius: 8px; box-shadow: none; }}
.q-card.ticket:hover {{ border-color: var(--line-strong); }}
.q-dialog .q-card {{ border-radius: 8px; }}
.q-btn {{ border-radius: 6px; text-transform: none; font-weight: 600; letter-spacing: 0; }}
.q-btn.rund, .q-chip {{ border-radius: 999px; }}
.q-field--outlined .q-field__control {{ border-radius: 6px; }}
.q-field--outlined .q-field__control:before {{ border-color: var(--field); }}
.q-drawer .q-item__section--avatar {{ min-width: 36px; }}
.q-item.aktiv {{ background: var(--surface-2); color: var(--primary); border-radius: 6px; font-weight: 600; }}
.band {{ background: var(--band); color: var(--on-band); border-radius: 8px; }}
.hinweis {{ background: var(--todo-bg); color: var(--todo-ink); border-radius: 8px; }}
.fehler {{ background: var(--err-bg); color: var(--err-text); border-radius: 8px; }}
.erfolg {{ background: var(--ok-bg); color: var(--primary-text); border-radius: 8px; border: 1px solid var(--line); }}
.verlauf-hv {{ border-left: 3px solid var(--leaf); }}
.verlauf-hm {{ border-left: 3px solid var(--primary); }}
.verlauf-mieter {{ border-left: 3px solid var(--line-strong); }}
.verlauf-system {{ border-left: 3px dashed var(--line); }}
.neu-punkt {{ background: var(--primary); color: var(--on-primary); border-radius: 999px; padding: 0 8px; font-size: 12px; font-weight: 700; }}
.logo-hell {{ display: block; }} .logo-dunkel {{ display: none; }}
@media (prefers-color-scheme: dark) {{ .logo-hell {{ display: none; }} .logo-dunkel {{ display: block; }} }}
body.body--light .logo-hell {{ display: block; }} body.body--light .logo-dunkel {{ display: none; }}
body.body--dark .logo-hell {{ display: none; }} body.body--dark .logo-dunkel {{ display: block; }}
.logo {{ height: 34px; width: auto; }}
.footer {{ background: var(--footer); color: var(--on-footer); }}
pre.mailtext {{ white-space: pre-wrap; font-family: inherit; margin: 0; }}
.vorschau {{ width: 96px; height: 96px; object-fit: cover; border-radius: 6px; border: 1px solid var(--line); }}
"""


def anwenden() -> None:
    """Je Seite aufrufen: Farben, Schrift und Logo; Hell/Dunkel nach Systemeinstellung."""
    ui.add_css(CSS, shared=True)
    ui.add_head_html('<meta name="theme-color" content="#faf8f3" media="(prefers-color-scheme: light)">'
                     '<meta name="theme-color" content="#151410" media="(prefers-color-scheme: dark)">'
                     '<link rel="apple-touch-icon" href="/static/apple-touch-icon.png">', shared=True)


def logo() -> None:
    with ui.link(target='/').classes('flex items-center no-underline'):
        ui.element('img').props('src=/static/logo-hell.png alt="Treibhaus Donaufeld"').classes('logo logo-hell')
        ui.element('img').props('src=/static/logo-dunkel.png alt="Treibhaus Donaufeld"').classes('logo logo-dunkel')
