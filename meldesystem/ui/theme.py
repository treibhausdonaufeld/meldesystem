"""Aussehen wie neu.treibhausdonaufeld.at: Farben, Schrift (Kumbh Sans) und Logo, hell und dunkel.

Hell/Dunkel folgt der Systemeinstellung (ui.run(dark=None) -> Quasar setzt body.body--dark). Die Farben stehen als
CSS-Variablen bereit; für den ersten Seitenaufbau gilt zusätzlich prefers-color-scheme."""
from nicegui import ui

HELL = {
    'bg': '#faf8f3', 'surface': '#ffffff', 'surface-2': '#ece6f4', 'tint': '#f0ece2', 'line': '#e2ddd1', 'line-soft': '#ede9e0', 'line-strong': '#c9c0ae',
    'field': '#7a7262', 'ink': '#1e1c19', 'muted': '#5f5a50', 'primary': '#4a2c7a', 'primary-hover': '#3a2262', 'on-primary': '#ffffff',
    'primary-text': '#2f4410', 'link': '#5d7a10', 'icon': '#5d7a10', 'leaf': '#5d7a10', 'band': '#5d7a10', 'band-2': '#4a620c', 'on-band': '#ffffff',
    'footer': '#1e1c19', 'on-footer': '#cfc9bc', 'todo-bg': '#fff0b3', 'todo-ink': '#5e4300', 'err': '#a3261b', 'err-text': '#8a2e1f',
    'err-bg': '#fcedea', 'ok-bg': '#e8efd6', 'on-ok': '#ffffff', 'on-err': '#ffffff', 'on-warn': '#ffffff', 'on-d2': '#2b1a00', 'on-neu': '#ffffff',
    # wie im Prototyp: Dringlichkeit 1/2/3, Stand, NEU-Marke, Ort
    'd1': '#d1453b', 'd1-bg': '#fde4e1', 'd1-tx': '#8f2317', 'd2': '#e09b1a', 'd2-bg': '#fdefd2', 'd2-tx': '#7a4800',
    'd3': '#4a90c2', 'd3-bg': '#e2eef7', 'd3-tx': '#0b4f75', 'ok': '#5d7a10', 'ok-tx': '#2f4410', 'neutral-bg': '#ebe7de', 'neutral-tx': '#4f4a40',
    'neu': '#d6246e', 'ort': '#b4570a', 'vs': '#1f7a74', 'nav-solid': '#efeaf2', 'soft': '#f4f1ea', 'hover': '#efeadf',
    'wall': 'linear-gradient(118deg, #3a2262 0%, #4a2c7a 38%, #4f5a1c 78%, #5d7a10 100%)',
    'erfolg-bg': 'linear-gradient(135deg, #4a620c, #6f8f1a)',
    'shadow': '0 1px 2px rgba(30,28,25,.06), 0 2px 8px rgba(30,28,25,.05)', 'shadow-up': '0 6px 18px rgba(30,28,25,.12)',
}
DUNKEL = {
    'bg': '#151410', 'surface': '#1f1d19', 'surface-2': '#2a2238', 'tint': '#26231e', 'line': '#36322b', 'line-soft': '#2c2924', 'line-strong': '#504a40',
    'field': '#9a9282', 'ink': '#f1eee6', 'muted': '#bdb6a8', 'primary': '#b7a2dc', 'primary-hover': '#cdbfe6', 'on-primary': '#1a1320',
    'primary-text': '#dde7c0', 'link': '#b9d27a', 'icon': '#a9c46a', 'leaf': '#a9c46a', 'band': '#1e2a0e', 'band-2': '#18220a', 'on-band': '#f1eee6',
    'footer': '#0e0d0b', 'on-footer': '#bdb6a8', 'todo-bg': '#4a3c0a', 'todo-ink': '#ffe38a', 'err': '#f07a6a', 'err-text': '#ff9e90',
    'err-bg': '#3a1a15', 'ok-bg': '#26301a', 'on-ok': '#17210a', 'on-err': '#2a0a06', 'on-warn': '#2b1a00', 'on-d2': '#2b1a00', 'on-neu': '#2b0716',
    'd1': '#f07a6a', 'd1-bg': '#3e1c17', 'd1-tx': '#ffb8ad', 'd2': '#f2b544', 'd2-bg': '#3a2c0c', 'd2-tx': '#ffd98a',
    'd3': '#6fb0e0', 'd3-bg': '#13293a', 'd3-tx': '#a9d4f5', 'ok': '#a9c46a', 'ok-tx': '#dde7c0', 'neutral-bg': '#2e2b26', 'neutral-tx': '#d4cec2',
    'neu': '#ff5c9a', 'ort': '#f0a050', 'vs': '#5cc8bf', 'nav-solid': '#1f1a26', 'soft': '#1a1915', 'hover': '#2a2722',
    'wall': 'linear-gradient(118deg, #241933 0%, #33284a 45%, #26350f 100%)',
    'erfolg-bg': 'linear-gradient(135deg, #2f400a, #46600f)',
    'shadow': '0 1px 2px rgba(0,0,0,.35)', 'shadow-up': '0 8px 22px rgba(0,0,0,.45)',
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

/* ---------- Rahmen wie im Prototyp ---------- */
html, body {{ background: var(--wall) fixed; }}
body {{ font-size: 16px; }}
.nicegui-content {{ padding: 0 8px 8px; max-width: none; }}
.q-header.kopf {{ background: var(--wall) fixed !important; border: 0; color: #fff; height: 52px; }}
.kopf .titel-kopf {{ color: #fff; font-weight: 800; font-size: 17px; letter-spacing: .01em; }}
.kopf .avatar {{ width: 34px; height: 34px; border-radius: 50%; background: rgba(255,255,255,.92); color: #3a2262; display: grid; place-items: center;
  font-weight: 800; font-size: 13.5px; }}
.kopf .logo {{ height: 28px; }}
.rahmen {{ display: grid; grid-template-columns: 290px minmax(0, 1fr); background: linear-gradient(90deg, var(--nav-solid) 0 290px, var(--bg) 290px); border-radius: 16px; min-height: calc(100vh - 60px);
  overflow: clip; width: 100%; box-shadow: 0 10px 40px rgba(0,0,0,.18); }}
.nc-nav {{ border-right: 1px solid var(--line); padding: 14px 12px; display: flex; flex-direction: column;
  gap: 4px; position: sticky; top: 52px; align-self: start; height: calc(100vh - 60px); overflow-y: auto; }}
.inhalt {{ padding: 28px 40px 56px; min-width: 0; }}
.inhalt > * {{ max-width: 1160px; }}
@media (max-width: 900px) {{
  .rahmen {{ grid-template-columns: minmax(0, 1fr); background: var(--bg); }}
  .nc-nav {{ position: fixed; left: 0; top: 52px; bottom: 0; height: auto; width: 290px; z-index: 2500; background: var(--surface); transform: translateX(-105%);
    transition: transform .22s ease-out; box-shadow: var(--shadow-up); }}
  .rahmen.nav-offen .nc-nav {{ transform: none; }}
  .inhalt {{ padding: 20px 16px 48px; }}
}}
.modus {{ display: flex; background: var(--surface); border: 1px solid var(--line); border-radius: 100px; padding: 4px; margin-bottom: 10px; }}
.modus a {{ flex: 1; text-align: center; padding: 7px 6px; border-radius: 100px; font-weight: 700; font-size: 13.5px; white-space: nowrap; color: var(--ink); text-decoration: none; }}
.modus a.on {{ background: var(--primary); color: var(--on-primary); }}
.nav-item {{ display: flex; align-items: center; gap: 10px; padding: 9px 14px; border-radius: 100px; color: var(--ink); text-decoration: none; font-size: 16.5px;
  transition: background .15s; }}
.nav-item:hover {{ background: var(--hover); }}
.nav-item.on {{ background: var(--surface); font-weight: 700; box-shadow: var(--shadow); }}
.nav-item .nav-text {{ flex: 1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.count {{ background: var(--neutral-bg); color: var(--neutral-tx); border-radius: 100px; padding: 1px 9px; font-size: 13.5px; font-weight: 700; }}
.count.alert {{ background: var(--d1); color: var(--on-err); }}
.count.wieder {{ background: var(--d2); color: var(--on-d2); }}
.counts {{ display: flex; flex-direction: column; align-items: flex-end; gap: 2px; }}
.count.neu {{ background: var(--neu); color: var(--on-neu); }}
.neu-knopf {{ display: block; text-align: center; background: var(--primary); color: var(--on-primary); border-radius: 100px; padding: 12px; font-weight: 800;
  font-size: 17px; text-decoration: none; margin-bottom: 8px; box-shadow: var(--shadow); transition: transform .12s, filter .15s; }}
.neu-knopf:hover {{ transform: translateY(-1px); filter: brightness(1.08); }}
.nav-box {{ background: var(--surface); border: 1px solid var(--line); border-radius: 16px; padding: 12px 14px; margin-top: 10px; font-size: 14.5px; }}
.dev-box {{ margin-top: auto; padding: 12px 6px 4px; font-size: 14px; color: var(--muted); }}
.dev-box b {{ color: var(--ink); }}

/* ---------- Überschriften, Knöpfe, Pillen ---------- */
h1.seitentitel {{ font-size: 28px; line-height: 1.15; margin: 0 0 4px; font-weight: 800; }}
.sub {{ color: var(--muted); margin: 0 0 20px; font-size: 16.5px; }}
.hint {{ color: var(--muted); font-size: 14px; }}
.q-btn {{ border-radius: 100px; }}
.q-btn.knopf:hover {{ box-shadow: var(--shadow); }}
.q-btn.gross {{ width: 100%; padding: 12px 18px; font-size: 17px; border-radius: 16px; }}
.pill {{ display: inline-flex; align-items: center; border-radius: 100px; padding: 3px 11px; font-size: 13.5px; font-weight: 700; white-space: nowrap; }}
.d1 {{ background: var(--d1-bg); color: var(--d1-tx); }} .d2 {{ background: var(--d2-bg); color: var(--d2-tx); }} .d3 {{ background: var(--d3-bg); color: var(--d3-tx); }}
.s-neu {{ background: var(--neutral-bg); color: var(--neutral-tx); }} .s-gemeldet {{ background: var(--d2-bg); color: var(--d2-tx); }}
.s-erledigt {{ background: var(--ok-bg); color: var(--ok-tx); }}
.pill.gw {{ background: color-mix(in srgb, var(--primary) 16%, var(--surface)); color: var(--primary); }}
.pill.nr {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; background: var(--neutral-bg); color: var(--neutral-tx); }}
.pill.neu-pill {{ background: var(--neu); color: var(--on-neu); }}
.pill.klickbar {{ cursor: pointer; }} .pill.klickbar:hover {{ filter: brightness(.96); }}
.karte, .q-card {{ background: var(--surface); border: 1px solid var(--line); border-radius: 16px; box-shadow: var(--shadow); }}
.karte {{ padding: 18px; width: 100%; }}
.karte h3, .karte-titel {{ margin: 0 0 8px; font-size: 17.5px; font-weight: 800; }}
.karte.ask {{ border-color: var(--primary); background: var(--surface-2); }}
.karte.warn {{ border-color: var(--d2); background: var(--d2-bg); color: var(--d2-tx); }}
.d1-rand {{ --rand: var(--d1); }} .d2-rand {{ --rand: var(--d2); }} .d3-rand {{ --rand: var(--d3); }} .ok-rand {{ --rand: var(--ok); }}

/* ---------- Kacheln, Mappe, Pillenleisten ---------- */
.kacheln {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; margin-bottom: 16px; width: 100%; }}
.kachel {{ position: relative; text-align: left; border: 2px solid var(--line); background: var(--surface); border-radius: 16px; padding: 14px 16px; cursor: pointer;
  display: grid; gap: 2px; box-shadow: var(--shadow); transition: transform .15s, box-shadow .15s, background .2s; }}
.kachel:hover {{ transform: translateY(-2px); box-shadow: var(--shadow-up); }}
.kachel-icon {{ font-size: 21px; }} .kachel-zahl {{ font-size: 28px; font-weight: 800; line-height: 1.1; }} .kachel-text {{ color: var(--muted); }}
.kachel.f-offen, .mappe.f-offen {{ --akzent: var(--primary); }} .kachel.f-neu, .mappe.f-neu {{ --akzent: var(--neu); }}
.kachel.f-neu {{ border-color: color-mix(in srgb, var(--neu) 45%, var(--line)); }} .kachel.f-neu .kachel-zahl {{ color: var(--neu); }}
.kachel.f-gemeldet, .mappe.f-gemeldet {{ --akzent: var(--d2); }} .kachel.f-erledigt, .mappe.f-erledigt {{ --akzent: var(--ok); }}
.mappe.f-suche, .mappe.f-alle {{ --akzent: var(--muted); }}
.kachel.on {{ border-color: var(--akzent); background: color-mix(in srgb, var(--akzent) 14%, var(--surface)); box-shadow: 0 0 0 1px var(--akzent), var(--shadow-up); }}
.kachel.on .kachel-zahl {{ color: var(--akzent); }}
.kachel.on::after {{ content: ''; position: absolute; left: 50%; top: 100%; width: 4px; height: 18px; margin-left: -2px; background: var(--akzent); }}
.mappe {{ border: 2px solid var(--akzent); border-radius: 16px; padding: 4px 16px 16px; background: color-mix(in srgb, var(--akzent) 6%, var(--soft)); width: 100%; }}
.mappe-kopf {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 10px 0 12px; }}
.mappe-titel {{ font-weight: 800; font-size: 19px; color: var(--akzent); }}
.mappe-kopf .count {{ background: var(--akzent); color: var(--bg); }}
.pillbar {{ display: flex; flex-wrap: wrap; align-items: center; gap: 6px; border-radius: 16px; padding: 8px 12px; margin: 0 auto 10px; width: fit-content; max-width: 100%;
  border: 1px solid; }}
.pillbar.gruppieren {{ background: color-mix(in srgb, var(--primary) 8%, var(--surface)); border-color: color-mix(in srgb, var(--primary) 35%, transparent); }}
.pillbar.sortieren {{ background: color-mix(in srgb, var(--leaf) 8%, var(--surface)); border-color: color-mix(in srgb, var(--leaf) 35%, transparent); }}
.pillbar .bar-label {{ font-weight: 800; font-size: 14px; margin-right: 4px; }}
.pillbar.gruppieren .bar-label {{ color: var(--primary); }} .pillbar.sortieren .bar-label {{ color: var(--leaf); }}
.chip {{ border: 1px solid var(--line); background: var(--surface); border-radius: 100px; padding: 4px 13px; cursor: pointer; font-size: 14.5px; user-select: none;
  transition: background .15s, transform .12s; }}
.chip:hover {{ background: var(--hover); }} .chip:active {{ transform: scale(.95); }}
.pillbar.gruppieren .chip.on {{ background: var(--primary); color: var(--on-primary); border-color: transparent; font-weight: 700; }}
.pillbar.sortieren .chip.on, .chip.on {{ background: var(--leaf); color: var(--on-ok); border-color: transparent; font-weight: 700; }}
.gruppe {{ margin-bottom: 10px; width: 100%; }}
.gruppe > summary {{ display: flex; align-items: center; gap: 10px; padding: 8px 4px; cursor: pointer; list-style: none; font-weight: 800; font-size: 17.5px; }}
.gruppe > summary::-webkit-details-marker {{ display: none; }}
.gruppe > summary::before {{ content: '▸'; color: var(--muted); transition: transform .18s; }}
.gruppe[open] > summary::before {{ transform: rotate(90deg); }}
.gruppe > summary .q-btn {{ margin-left: auto; }}

/* ---------- Meldungskarten ---------- */
.tickets {{ display: grid; gap: 14px; padding-top: 6px; width: 100%; }}
.ticket {{ position: relative; display: flex; align-items: center; gap: 16px; background: var(--surface); border: 1px solid var(--line);
  border-left: 6px solid var(--rand, var(--line)); border-radius: 16px; padding: 14px 18px; cursor: pointer; box-shadow: var(--shadow); min-height: 86px;
  transition: transform .15s, box-shadow .15s; }}
.ticket:hover, .ticket:focus-visible {{ transform: translateY(-2px); box-shadow: var(--shadow-up); outline: none; }}
.ticket.fertig {{ opacity: .75; --rand: var(--ok); }}
.ticket.gewaehlt {{ background: color-mix(in srgb, var(--primary) 10%, var(--surface)); box-shadow: 0 0 0 2px var(--primary), var(--shadow); }}
.ticket-icon {{ width: 54px; height: 54px; flex: none; display: grid; place-items: center; font-size: 27px; background: var(--soft); border-radius: 16px; }}
.ticket-icon.gross {{ width: 62px; height: 62px; font-size: 31px; border-radius: 18px; }}
.ticket-main {{ flex: 1; min-width: 0; }}
.ticket-ort {{ font-size: 19px; font-weight: 800; color: var(--ort); line-height: 1.15; margin-bottom: 2px; }}
.ticket-titel {{ font-size: 17px; font-weight: 600; }}
a.ticket-titel {{ color: var(--ink); text-decoration: none; }} a.ticket-titel:hover {{ text-decoration: underline; }}
.ticket-meta {{ font-size: 14px; color: var(--muted); font-family: ui-monospace, SFMono-Regular, Menlo, monospace; letter-spacing: -.01em; }}
.ticket-pills {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap; justify-content: flex-end; flex: none; max-width: 46%; }}
.neu-marke {{ position: absolute; top: -10px; left: -10px; z-index: 2; padding: 3px 10px; border-radius: 9px; background: var(--neu); color: var(--on-neu); font-size: 13px;
  font-weight: 900; letter-spacing: 1px; transform: rotate(-8deg); box-shadow: 0 2px 6px rgba(0,0,0,.2); }}
.neu-marke.wieder {{ background: var(--d2); color: var(--on-d2); letter-spacing: 0; font-weight: 800; }}
/* Notiz an die Hausmeisterei: Textfeld klappt unter der Pille auf */
.klappe {{ display: grid; grid-template-rows: 0fr; opacity: 0; transition: grid-template-rows .35s ease, opacity .3s ease; }}
.klappe.offen {{ grid-template-rows: 1fr; opacity: 1; }}
.klappe > .klappe-innen {{ overflow: hidden; min-height: 0; padding-top: 2px; }}
@media (prefers-reduced-motion: reduce) {{ .klappe {{ transition: none; }} }}
.q-btn.pille-gross {{ border-radius: 100px; padding: 6px 20px; font-weight: 700; font-size: 15px; align-self: flex-start; }}
/* Verlauf: wer auf eine Aktion hin informiert wurde, steht unten im Rahmen der Aktion */
.informiert {{ margin-top: 8px; padding-top: 6px; border-top: 1px dashed var(--line-strong); }}
.informiert-titel {{ font-size: 12px; font-weight: 700; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }}
.informiert-zeile {{ font-size: 13.5px; color: var(--muted); }}
@media (max-width: 640px) {{ .kacheln {{ grid-template-columns: 1fr 1fr; gap: 8px; }} .kachel {{ padding: 10px 12px; }} .kachel-zahl {{ font-size: 22px; }}
  .erfolg-banner .nr {{ font-size: 16px; }} h1.seitentitel {{ font-size: 24px; }} }}
/* Handy: weniger verschachtelte Abstände, kompakte Karten, Pillenleisten wischbar statt mehrzeilig */
@media (max-width: 640px) {{
  .nicegui-content {{ padding: 0 4px 4px; }}
  .rahmen {{ border-radius: 12px; min-height: calc(100vh - 56px); }}
  .inhalt {{ padding: 16px 10px 40px; }}
  .sub {{ font-size: 15px; margin-bottom: 14px; }}
  .kacheln {{ grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 14px; }}
  .kachel {{ padding: 8px 12px; border-radius: 12px; grid-template-columns: auto 1fr; column-gap: 8px; align-items: center; }}
  .kachel-icon {{ font-size: 18px; }} .kachel-zahl {{ font-size: 22px; }}
  .kachel-text {{ grid-column: 1 / -1; font-size: 13.5px; line-height: 1.2; }}
  .kachel.on::after {{ height: 14px; }}
  .mappe {{ padding: 2px 8px 10px; border-radius: 14px; }}
  .mappe-kopf {{ gap: 6px; padding: 8px 2px 10px; }}
  .mappe-titel {{ font-size: 17px; }}
  .mappe-kopf .q-btn {{ font-size: 13px; }}
  .pillbar {{ flex-wrap: nowrap; overflow-x: auto; width: 100%; padding: 6px 8px; border-radius: 12px; margin-bottom: 8px; scrollbar-width: none;
    -webkit-overflow-scrolling: touch; }}
  .pillbar::-webkit-scrollbar {{ display: none; }}
  .pillbar > * {{ flex: none; white-space: nowrap; }}
  .pillbar .chip {{ font-size: 14px; padding: 4px 11px; }}
  .tickets {{ gap: 10px; }}
  .ticket {{ flex-wrap: wrap; align-items: flex-start; gap: 6px 10px; padding: 10px 12px; min-height: 0; border-left-width: 5px; border-radius: 14px; }}
  .ticket .q-checkbox {{ margin: 2px -4px 0 -6px; }}
  .ticket-icon {{ width: 38px; height: 38px; font-size: 20px; border-radius: 11px; }}
  .ticket-ort {{ font-size: 16px; }}
  .ticket-titel {{ font-size: 15.5px; line-height: 1.3; }}
  .ticket-meta {{ font-size: 12.5px; }}
  .ticket-pills {{ flex: 1 1 100%; max-width: 100%; justify-content: flex-start; gap: 6px; }}
  .ticket-pills .pill {{ font-size: 12.5px; padding: 2px 9px; }}
  .neu-marke {{ top: -8px; left: auto; right: -4px; font-size: 11.5px; padding: 2px 8px; transform: rotate(6deg); }}
  .fertig-marke {{ top: -8px; left: auto; right: -4px; font-size: 11px; padding: 2px 8px; transform: rotate(4deg); }}
  .erfolg-banner {{ padding: 8px 10px 8px 12px; gap: 10px; border-radius: 12px; }}
  .erfolg-banner .text-subtitle1 {{ font-size: 15px; line-height: 1.25; }}
  .erfolg-banner .text-sm {{ font-size: 13px; }}
  .gruppe > summary {{ font-size: 16px; }}
}}
.aktionsleiste {{ position: sticky; bottom: 12px; z-index: 20; background: var(--primary); color: var(--on-primary); border-radius: 16px; padding: 8px 12px;
  box-shadow: var(--shadow-up); width: 100%; }}
.fertig-marke {{ position: absolute; top: -10px; left: -10px; z-index: 2; padding: 3px 10px; border-radius: 9px; background: var(--ok); color: var(--on-ok); font-size: 12.5px;
  font-weight: 800; transform: rotate(-4deg); box-shadow: 0 2px 6px rgba(0,0,0,.2); pointer-events: none; }}
.kachel-frisch {{ position: absolute; top: -9px; right: 10px; padding: 2px 9px; border-radius: 9px; background: var(--ok); color: var(--on-ok); font-size: 12px; font-weight: 800; }}
.kt-teil {{ display: inline; }} .pre-wrap {{ white-space: pre-wrap; }}
canvas.feuerwerk {{ position: absolute; inset: -70px -50px -20px; width: calc(100% + 100px); height: calc(100% + 90px); pointer-events: none; z-index: 3; }}
.erfolg-banner {{ background: var(--erfolg-bg); color: #fff; border-radius: 16px; padding: 12px 16px; display: flex; gap: 14px; align-items: center;
  box-shadow: var(--shadow); position: relative; }}
.erfolg-banner .nr {{ font-size: 21px; font-weight: 800; letter-spacing: .02em; }}
.erfolg-banner .trenner {{ border-left: 1px solid rgba(255,255,255,.4); align-self: stretch; }}
.suche .q-field__control {{ border-radius: 100px !important; background: var(--surface); }}

/* ---------- Meldung ---------- */
.kopfkarte {{ display: flex; gap: 16px; align-items: center; background: var(--surface); border: 1px solid var(--line); border-left: 6px solid var(--rand);
  border-radius: 16px; padding: 16px 20px; box-shadow: var(--shadow); width: 100%; flex-wrap: wrap; }}
.kopfkarte h1 {{ margin: 0; font-size: 26px; line-height: 1.2; font-weight: 800; }}
.beschreibung {{ padding: 14px 16px; border-radius: 16px; background: color-mix(in srgb, var(--primary) 9%, var(--soft)); border-left: 5px solid var(--primary);
  white-space: pre-wrap; font-size: 17px; line-height: 1.5; width: 100%; }}
.tipp {{ padding: 12px 16px; border-radius: 16px; background: color-mix(in srgb, var(--primary) 9%, var(--soft)); border-left: 5px solid var(--primary);
  font-size: 16px; line-height: 1.45; width: 100%; }}
.tipp b {{ color: var(--primary); }} .tipp-zeichen {{ font-size: 20px; line-height: 1.2; }}
/* Meldeseite: Abschnitte in eigenen Rahmen; zweispaltig nur, wenn der Inhaltsbereich (nicht das Fenster) mindestens 860 px breit ist */
.melden {{ max-width: 1060px; container-type: inline-size; }}
.melde-raster {{ display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; align-items: start; width: 100%; }}
@container (min-width: 860px) {{ .melde-raster {{ grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr); gap: 18px; }} }}
.abschnitt {{ background: var(--surface); border: 1px solid var(--line); border-radius: 18px; padding: 16px 18px 18px; box-shadow: var(--shadow); width: 100%; }}
.abschnitt-kopf {{ margin-bottom: 2px; }}
.abschnitt-nr {{ width: 34px; height: 34px; border-radius: 50%; display: grid; place-items: center; flex: none;
  background: var(--primary); color: var(--on-primary); font-weight: 800; font-size: 17px; }}
.abschnitt-titel {{ font-weight: 800; font-size: 21px; line-height: 1.25; letter-spacing: -0.01em; }}
/* Schrift auf der Meldeseite größer (Wunsch Christian 15.12.2026), alles außer den Überschriften; ab 16 px zoomt iOS beim Tippen auch nicht mehr */
.abschnitt .feld-label {{ font-size: 17px; margin-top: 4px; }}
.melden .hint {{ font-size: 16px; line-height: 1.45; }}
.melden .q-field__native, .melden .q-field__input, .melden .q-field__label, .melden .q-field__native span {{ font-size: 17px; }}
.melden .q-field--dense .q-field__control, .melden .q-field--dense .q-field__marginal {{ min-height: 46px; height: auto; }}
.melden .q-chip {{ font-size: 15.5px; }}
.melden .wahlkarte .text-weight-bold {{ font-size: 17px; }}
.melden .q-uploader__title {{ font-size: 16px; }}
.melden .tipp {{ font-size: 17px; }}
.melden .knopf {{ font-size: 15.5px; }}
.abschnitt .q-field--outlined .q-field__control {{ border-radius: 12px; background: var(--soft); }}
.abschnitt .top-feld {{ width: 150px; flex: none; }}
.melder-zeile {{ margin-top: 4px; }}
.melder-zeile .avatar {{ width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center; flex: none;
  background: var(--surface-2); color: var(--primary); font-weight: 800; font-size: 12px; }}
.abschnitt .chip {{ padding: 7px 16px; font-size: 16.5px; }}
.wahlkarte.dk {{ border-left: 5px solid var(--rand); }}
.absende-leiste {{ gap: 16px; }}
.absende-knopf {{ padding: 6px 28px; font-weight: 700; }}
@media (max-width: 640px) {{ .absende-leiste {{ flex-direction: column-reverse; align-items: stretch; gap: 8px; }} .absende-knopf {{ width: 100%; }}
  .absende-leiste .hint {{ text-align: center; }} .abschnitt {{ padding: 14px; }} }}
.beschreibung .b-kopf {{ display: flex; align-items: center; font-weight: 700; color: var(--muted); font-size: 14.5px; margin-bottom: 4px; white-space: normal; }}
.meta {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-top: 16px; padding-top: 16px; border-top: 1px dashed var(--line);
  width: 100%; }}
.meta .m-k {{ display: block; font-size: 13.5px; color: var(--muted); margin-bottom: 2px; }}
.kopier {{ border-bottom: 1px dashed var(--line-strong); cursor: copy; }}
/* Lange Email-Adressen und Matrix-IDs brechen um, statt in die Nachbarspalte zu laufen (Wunsch Christian 16.12.2026) */
.meta > div {{ min-width: 0; }}
.meta .kopier, .meta .q-label {{ overflow-wrap: anywhere; }}
.meta .row {{ flex-wrap: wrap; min-width: 0; }}
/* Meldungsseite: dieselben Schriftgrößen wie auf der Meldeseite der Melder (Wunsch Christian 16.12.2026) */
.meldungsseite .hint, .meldungsseite .karte .text-sm {{ font-size: 16px; line-height: 1.45; }}
.meldungsseite .karte-titel {{ font-size: 20px; }}
.meldungsseite .knopf, .meldungsseite .q-btn.knopf {{ font-size: 15.5px; }}
.meldungsseite .meta {{ font-size: 17px; }}
.meldungsseite .meta .m-k {{ font-size: 15px; }}
.meldungsseite .beschreibung .b-kopf {{ font-size: 16px; }}
.meldungsseite .wahlknopf {{ font-size: 16px; }}
.meldungsseite .stand-karte .text-weight-bold {{ font-size: 17px; }}
.meldungsseite .q-field__native, .meldungsseite .q-field__input, .meldungsseite .q-field__label, .meldungsseite .q-field__native span {{ font-size: 17px; }}
.meldungsseite .q-expansion-item {{ font-size: 16px; }}
/* Räume & Zuständigkeit: luftiger, jeder Raum im eigenen Rahmen, Spaltenköpfe in der Bereichszeile (Wunsch Christian 16.12.2026) */
.info-knopf {{ margin-bottom: 4px; }}
.raum-bereich {{ margin: 0 0 30px; container-type: inline-size; }}
.count.mit-einheit {{ padding: 1px 7px; font-size: 12.5px; }}
.raum-kopf, .raum-zeile {{ display: grid; grid-template-columns: minmax(140px, 1.2fr) minmax(130px, 1.1fr) minmax(150px, 1fr) minmax(150px, 1fr) 100px 40px;
  gap: 16px; align-items: center; }}
.raum-kopf {{ padding: 0 20px 10px; color: var(--muted); font-size: 13px; font-weight: 700; text-transform: uppercase; letter-spacing: .05em; }}
.raum-kopf .raum-bereich-name {{ color: var(--ink); font-size: 21px; font-weight: 800; text-transform: none; letter-spacing: 0; }}
.raum-zeile {{ background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 14px 20px; margin-bottom: 10px; font-size: 16px;
  box-shadow: var(--shadow); }}
.raum-zeile:hover {{ border-color: var(--line-strong); }}
.raum-zeile .z-name {{ font-weight: 700; font-size: 16.5px; }}
.raum-zeile .z-breit {{ grid-column: 2 / -1; }}
.raum-zeile .z-k {{ display: none; }}
.raum-zeile .z-team {{ justify-self: start; }}
.raum-zeile .z-bearbeiten {{ color: var(--muted); opacity: .65; justify-self: end; }}
.raum-zeile .z-bearbeiten:hover {{ opacity: 1; color: var(--primary); }}
.person-zeile {{ min-width: 0; }}
.person-zeile .avatar {{ width: 32px; height: 32px; border-radius: 50%; display: grid; place-items: center; flex: none;
  background: var(--surface-2); color: var(--primary); font-weight: 800; font-size: 12.5px; }}
.person-zeile .vertritt {{ color: var(--primary); }}
.raum-dialog {{ width: min(580px, 94vw); max-width: 94vw; padding: 26px 28px; gap: 4px; font-size: 16px; }}
.raum-dialog .dlg-titel {{ font-size: 22px; font-weight: 800; margin-bottom: 4px; }}
.raum-dialog .dlg-label {{ font-size: 15px; font-weight: 700; margin: 16px 0 6px; }}
.raum-dialog .dlg-gruppe {{ font-size: 17px; font-weight: 700; margin: 16px 0 4px; }}
.raum-dialog .dlg-liste {{ margin: 0 0 8px; padding-left: 24px; list-style: decimal; }}
.raum-dialog .dlg-liste li {{ display: list-item; }}
.raum-dialog .raum-chip {{ padding: 4px 12px; border-radius: 999px; border: 1px solid var(--line); background: var(--bg); font-size: 14.5px; }}
.raum-dialog .raum-chip.dieser {{ border-color: var(--primary); color: var(--primary); font-weight: 700; }}
.team-liste {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 12px 16px; margin-top: 8px; }}
/* schmaler Inhalt (Seitenleiste offen, Tablet, Handy): Spaltenköpfe wandern in die Zellen */
@container (max-width: 860px) {{
  .raum-kopf > :not(.raum-bereich-name) {{ display: none; }}
  .raum-zeile {{ grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px 16px; position: relative; align-items: start; }}
  .raum-zeile .z-name {{ grid-column: 1 / -1; padding-right: 40px; }}
  .raum-zeile .z-breit, .raum-zeile .z-team {{ grid-column: 1 / -1; }}
  .raum-zeile .z-bearbeiten {{ position: absolute; top: 8px; right: 10px; }}
  .raum-zeile .z-k {{ display: block; color: var(--muted); font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: .04em; margin-bottom: 2px; }}
}}
@container (max-width: 520px) {{
  .raum-zeile {{ grid-template-columns: minmax(0, 1fr); }}
}}
.drop {{ display: flex; align-items: center; justify-content: center; gap: 6px; border: 2px dashed var(--line-strong); border-radius: 12px; padding: 14px; cursor: pointer;
  font-weight: 700; width: 100%; transition: border-color .15s, background .15s; background: transparent; color: var(--ink); }}
.drop:hover {{ border-color: var(--primary); background: var(--surface-2); }}
.q-uploader.drop-up {{ width: 100%; border: 2px dashed var(--line-strong); border-radius: 12px; box-shadow: none; background: transparent; }}
/* Plus zum Hinzufügen im Kreis (Wunsch Christian 15.12.2026); Quasar zeigt sonst „add_box“, ein Quadrat. Nur der Knopf mit dem
   Dateifeld, nicht die Knöpfe zum Leeren der Liste. */
.q-uploader.drop-up .q-uploader__header .q-btn:has(.q-uploader__input) {{ border-radius: 50%; }}
.q-uploader.drop-up .q-uploader__header .q-btn:has(.q-uploader__input) .q-icon.material-icons {{ font-size: 0; width: 34px; height: 34px; }}
.q-uploader.drop-up .q-uploader__header .q-btn:has(.q-uploader__input) .q-icon.material-icons::before {{ content: 'add_circle'; font-size: 32px; line-height: 34px; }}
.stand-karte {{ border-radius: 16px; padding: 18px; border: 1px solid var(--rand); background: color-mix(in srgb, var(--rand) 10%, var(--surface)); width: 100%; }}
.wahl {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }}
.wahlknopf {{ border: 2px solid transparent; border-radius: 12px; padding: 9px 8px; cursor: pointer; font-weight: 700; font-size: 14.5px; background: var(--surface);
  color: var(--ink); line-height: 1.2; text-align: center; transition: transform .12s, box-shadow .15s; user-select: none; }}
.wahlknopf:hover {{ transform: translateY(-1px); box-shadow: var(--shadow); }}
.wahlknopf.d1 {{ background: var(--d1-bg); color: var(--d1-tx); }} .wahlknopf.d1.on {{ background: var(--d1); color: #fff; box-shadow: 0 0 0 2px var(--surface), 0 0 0 4px var(--d1); }}
.wahlknopf.d2 {{ background: var(--d2-bg); color: var(--d2-tx); }} .wahlknopf.d2.on {{ background: var(--d2); color: #2b1a00; box-shadow: 0 0 0 2px var(--surface), 0 0 0 4px var(--d2); }}
.wahlknopf.d3 {{ background: var(--d3-bg); color: var(--d3-tx); }} .wahlknopf.d3.on {{ background: var(--d3); color: #fff; box-shadow: 0 0 0 2px var(--surface), 0 0 0 4px var(--d3); }}
.wahlknopf.st-neu.on {{ background: var(--neutral-tx); color: var(--bg); box-shadow: 0 0 0 2px var(--surface), 0 0 0 4px var(--neutral-tx); }}
.wahlknopf.st-gemeldet.on {{ background: var(--d2); color: #2b1a00; box-shadow: 0 0 0 2px var(--surface), 0 0 0 4px var(--d2); }}
.wahlknopf.st-erledigt.on {{ background: var(--ok); color: #fff; box-shadow: 0 0 0 2px var(--surface), 0 0 0 4px var(--ok); }}
.wahlknopf.gw.on {{ background: var(--primary); color: var(--on-primary); }}
.wahlknopf.gw {{ border-color: var(--primary); color: var(--primary); }}
.wahlknopf.aus {{ opacity: .5; cursor: not-allowed; }}
.timeline {{ list-style: none; margin: 0 0 0 8px; padding: 0; border-left: 2px solid var(--line); width: 100%; }}
.timeline li {{ position: relative; padding: 0 0 18px 22px; }}
.timeline li::before {{ content: ""; position: absolute; left: -8px; top: 4px; width: 14px; height: 14px; border-radius: 50%; background: var(--primary);
  border: 3px solid var(--bg); }}
.timeline li.hv::before {{ background: var(--d2); }} .timeline li.system::before {{ background: var(--muted); }} .timeline li.mieter::before {{ background: var(--ok); }}
.timeline li.plus-li {{ padding-bottom: 22px; display: flex; align-items: center; gap: 12px; }}
.timeline li.plus-li::before {{ display: none; }}
.timeline .plus {{ margin-left: -45px; box-shadow: 0 0 0 5px var(--bg); }}
.timeline .when {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 4px; font-size: 14.5px; }}
.timeline .when .tag {{ background: var(--neutral-bg); border-radius: 8px; padding: 1px 8px; }}
.timeline .wer {{ color: var(--muted); }}
.timeline .text {{ white-space: pre-wrap; }}
/* Jeder Vorgang im eigenen Rahmen, Farbe nach Absender */
.timeline li > .vorgang {{ border: 1px solid var(--line); border-left: 5px solid var(--line-strong); border-radius: 10px; padding: 8px 12px 10px; background: var(--surface); }}
.timeline li:not(.plus-li)::before {{ top: 14px; }}
.timeline li.von-hm > .vorgang {{ border-left-color: var(--primary); background: color-mix(in srgb, var(--primary) 6%, var(--surface)); }}
.timeline li.von-hv > .vorgang {{ border-left-color: var(--d2); background: color-mix(in srgb, var(--d2) 11%, var(--surface)); }}
.timeline li.von-gu > .vorgang {{ border-left-color: var(--d3); background: color-mix(in srgb, var(--d3) 10%, var(--surface)); }}
.timeline li.von-vorstand > .vorgang {{ border-left-color: var(--vs); background: color-mix(in srgb, var(--vs) 9%, var(--surface)); }}
.timeline li.von-mieter > .vorgang {{ border-left-color: var(--ok); background: color-mix(in srgb, var(--ok) 8%, var(--surface)); }}
.timeline li.von-system > .vorgang {{ border-style: dashed; border-left-style: solid; background: transparent; }}
.timeline li.von-hm::before {{ background: var(--primary); }} .timeline li.von-hv::before {{ background: var(--d2); }}
.timeline li.von-gu::before {{ background: var(--d3); }} .timeline li.von-vorstand::before {{ background: var(--vs); }} .timeline li.von-mieter::before {{ background: var(--ok); }}
.timeline .q-btn.pille {{ background: var(--surface) !important; color: var(--ink) !important; border: 1px solid var(--line-strong); font-size: 13px; font-weight: 600; padding: 1px 12px 1px 8px; min-height: 26px; }}
.timeline .q-btn.pille .q-icon {{ font-size: 17px; margin-right: 6px; color: var(--link); }}
.timeline .q-btn.pille:hover {{ border-color: var(--ink); }}
.push-wahl .q-checkbox__label {{ font-weight: 600; line-height: 1.3; }}
.von-marke {{ font-size: 12px; font-weight: 700; border-radius: 8px; padding: 1px 8px; white-space: nowrap; }}
.von-marke.von-hm {{ background: color-mix(in srgb, var(--primary) 15%, var(--surface)); color: var(--primary); }}
.von-marke.von-hv {{ background: var(--d2-bg); color: var(--d2-tx); }}
.von-marke.von-gu {{ background: var(--d3-bg); color: var(--d3-tx); }}
.von-marke.von-vorstand {{ background: color-mix(in srgb, var(--vs) 15%, var(--surface)); color: var(--vs); }}
.von-marke.von-mieter {{ background: var(--ok-bg); color: var(--ok-tx); }}
.wahlkarte {{ display: flex; gap: 12px; align-items: flex-start; border: 1px solid var(--line); border-radius: 12px; padding: 10px 14px; cursor: pointer;
  background: var(--surface); transition: background .15s; width: 100%; }}
.wahlkarte:hover {{ background: var(--hover); }}
.wahlkarte.on {{ border-color: var(--primary); background: var(--surface-2); box-shadow: 0 0 0 1px var(--primary); }}
.wahlkarte .punkt {{ width: 18px; height: 18px; border-radius: 50%; border: 2px solid var(--line-strong); margin-top: 3px; flex: none; }}
.wahlkarte.on .punkt {{ border: 5px solid var(--primary); }}
.feld-label {{ font-weight: 700; margin-top: 6px; }}
.konfetti {{ position: fixed; top: -40px; z-index: 9999; pointer-events: none; animation: fallen 2.8s ease-in forwards; }}
@keyframes fallen {{ to {{ transform: translateY(110vh) rotate(540deg); opacity: .3; }} }}
@media (prefers-reduced-motion: reduce) {{ .konfetti {{ display: none; }} .ticket, .kachel, .chip {{ transition: none; }} }}

.zweispaltig {{ display: grid; grid-template-columns: minmax(0, 1fr) minmax(300px, 420px); gap: 20px; align-items: start; }}
@media (max-width: 1100px) {{ .zweispaltig {{ grid-template-columns: minmax(0, 1fr); }} }}
.min-w-0 {{ min-width: 0; }}

/* ---------- Wünsche Christian 19.12.2026: Willkommensseite, Abgleich, Kontrolle, Haushalte, Posteingang ---------- */
.rahmen.ohne-nav {{ grid-template-columns: minmax(0, 1fr); background: var(--bg); }}
.nav-item.nav-pille {{ border: 2px solid var(--primary); font-weight: 700; margin: 2px 0; }}
.nav-item.nav-pille.on {{ background: var(--primary); color: var(--on-primary); box-shadow: var(--shadow); }}
.nav-item.nav-pille.on .count {{ background: var(--on-primary); color: var(--primary); }}
.nav-item.nav-pille .nav-text {{ white-space: normal; line-height: 1.2; }}  /* lange Pillen (Meldungen an meine Teams) umbrechen statt kürzen */
.haushalt-box {{ display: flex; align-items: center; gap: 12px; margin-top: 12px; padding: 12px 14px; border-radius: 16px; text-decoration: none;
  background: color-mix(in srgb, var(--d2) 16%, var(--surface)); border: 2px solid var(--d2); color: var(--ink); transition: transform .12s, box-shadow .15s; }}
.haushalt-box:hover {{ transform: translateY(-1px); box-shadow: var(--shadow-up); }}
.haushalt-box.on {{ box-shadow: 0 0 0 2px var(--d2), var(--shadow-up); }}
.haushalt-box.fertig {{ background: var(--ok-bg); border-color: var(--ok); }}
.haushalt-box .hb-zahl {{ font-size: 30px; font-weight: 800; line-height: 1; color: var(--d2-tx); min-width: 34px; text-align: center; }}
.haushalt-box.fertig .hb-zahl {{ color: var(--ok-tx); }}
.haushalt-box .hb-text {{ font-size: 14.5px; font-weight: 700; line-height: 1.3; }}

.willkommen {{ max-width: 1100px; margin: 0 auto; padding-top: 18px; gap: 0; container-type: inline-size; }}
/* Überschrift groß und in einer Zeile: Schriftgröße wächst mit der Breite des Inhalts (Wunsch Christian 19.12.2026) */
.wk-kopf {{ gap: 2.5cqi; margin-bottom: clamp(22px, 4cqi, 40px); width: 100%; justify-content: space-between; }}
.wk-titel {{ margin: 0; font-weight: 800; font-size: clamp(22px, 3.45cqi, 46px); line-height: 1.12; letter-spacing: -0.02em; color: var(--ink); white-space: nowrap; }}
.wk-symbol {{ flex: none; width: clamp(60px, 10cqi, 108px); height: clamp(60px, 10cqi, 108px); border-radius: 50%; display: grid; place-items: center;
  background: var(--wall); color: #fff; box-shadow: var(--shadow-up); }}
@container (max-width: 680px) {{ .wk-titel {{ white-space: normal; font-size: 26px; }} .wk-kopf {{ gap: 14px; }} }}
.wk-symbol svg {{ width: 62%; height: 62%; }}
.wk-pillen {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; width: 100%; margin-bottom: 40px; }}
@container (max-width: 600px) {{ .wk-pillen {{ grid-template-columns: 1fr; }} }}
.wk-pille {{ display: flex; align-items: center; justify-content: center; gap: 12px; min-height: 76px; padding: 14px 28px; border-radius: 100px;
  text-decoration: none; font-size: clamp(18px, 2vw, 22px); font-weight: 800; color: var(--primary); background: var(--surface);
  border: 2px solid var(--primary); box-shadow: var(--shadow); transition: transform .14s, box-shadow .18s, filter .15s; }}
.wk-pille:hover {{ transform: translateY(-2px); box-shadow: var(--shadow-up); }}
.wk-pille.primaer {{ background: var(--primary); color: var(--on-primary); border-color: var(--primary); }}
.wk-pille.primaer:hover {{ filter: brightness(1.08); }}
.wk-pille.hm {{ grid-column: 1 / -1; min-height: 58px; font-size: 18px; border-style: dashed; }}
.wk-pille-zeichen {{ font-size: 1.15em; line-height: 1; }}
.wk-liste {{ background: var(--surface); border: 1px solid var(--line); border-radius: 18px; padding: 18px 20px 20px; box-shadow: var(--shadow); }}
.wk-liste-titel {{ font-size: 21px; font-weight: 800; letter-spacing: -0.01em; }}
.wk-liste .hint {{ font-size: 15.5px; }}
@media (max-width: 640px) {{ .wk-kopf {{ flex-direction: row; }} .wk-pille {{ min-height: 64px; }} .wk-liste {{ padding: 14px; }} }}

.fall-zeile {{ display: flex; align-items: center; gap: 12px; width: 100%; padding: 10px 14px; border-radius: 14px; background: var(--surface);
  border: 1px solid var(--line); border-left: 5px solid var(--rand); cursor: pointer; transition: transform .12s, box-shadow .15s, border-color .15s; }}
.fall-zeile:hover, .fall-zeile:focus-visible {{ transform: translateY(-1px); box-shadow: var(--shadow-up); border-color: var(--line-strong); outline: none; }}
.fall-titel {{ font-size: 19px; font-weight: 800; line-height: 1.25; }}
.fall-text {{ white-space: pre-wrap; font-size: 16px; line-height: 1.5; padding: 12px 14px; border-radius: 14px; width: 100%;
  background: color-mix(in srgb, var(--primary) 9%, var(--soft)); border-left: 5px solid var(--primary); }}
.q-dialog .q-card.fall-dialog {{ width: 620px; max-width: 100%; padding: 22px; border-radius: 20px; }}
@media (max-width: 640px) {{ .fall-zeile {{ flex-wrap: wrap; row-gap: 6px; padding: 10px 12px; }} .fall-zeile .ticket-icon {{ width: 38px; height: 38px; font-size: 20px; border-radius: 11px; }}
  .fall-zeile .ticket-pills, .pruef-fenster .fall-zeile .ticket-pills {{ max-width: none; width: 100%; justify-content: flex-start; padding-left: 0; }}
  .q-dialog .q-card.fall-dialog {{ padding: 16px; }} }}

.q-dialog .q-card.pruef-fenster {{ width: 600px; max-width: calc(100vw - 24px); padding: 30px 28px 26px; border-radius: 24px; align-items: center; gap: 0;
  box-shadow: 0 24px 60px rgba(0,0,0,.28); }}
.pf-zeichen {{ width: 58px; height: 58px; border-radius: 50%; display: grid; place-items: center; margin-bottom: 14px; background: var(--surface-2);
  transition: background .35s, transform .35s; }}
.pf-punkte {{ width: 26px; height: 26px; border-radius: 50%; border: 3px solid color-mix(in srgb, var(--primary) 25%, transparent);
  border-top-color: var(--primary); animation: pf-dreh .9s linear infinite; }}
@keyframes pf-dreh {{ to {{ transform: rotate(360deg); }} }}
.pf-zeichen.frage {{ background: color-mix(in srgb, var(--d2) 22%, var(--surface)); }}
.pf-zeichen.frage .pf-punkte {{ animation: none; border: 0; width: auto; height: auto; }}
.pf-zeichen.frage .pf-punkte::before {{ content: '?'; font-size: 30px; font-weight: 800; color: var(--d2-tx); }}
.pf-zeichen.fertig {{ background: var(--ok-bg); transform: scale(1.06); }}
.pf-zeichen.fertig .pf-punkte {{ animation: none; border: 0; width: auto; height: auto; }}
.pf-zeichen.fertig .pf-punkte::before {{ content: '✓'; font-size: 30px; font-weight: 800; color: var(--ok-tx); }}
.pf-text {{ text-align: center; font-size: 21px; font-weight: 700; line-height: 1.35; max-width: 480px; transition: opacity .25s ease, transform .25s ease; }}
.pf-hinweis {{ text-align: center; margin-top: 6px; font-size: 15.5px; transition: opacity .25s ease, transform .25s ease; }}
.pf-text.weg, .pf-hinweis.weg {{ opacity: 0; transform: translateY(-6px); }}
.pruef-fenster .klappe {{ margin-top: 16px; transition: grid-template-rows .5s cubic-bezier(.2,.8,.2,1), opacity .4s ease; }}
.pruef-fenster .klappe.offen .klappe-innen {{ padding: 4px 6px 10px; }}
/* im Fenster: Pillen unter den Titel, damit der Titel Platz hat */
.pruef-fenster .fall-zeile {{ flex-wrap: wrap; row-gap: 6px; }}
.pruef-fenster .fall-zeile .ticket-pills {{ max-width: none; width: 100%; justify-content: flex-start; padding-left: 66px; }}
.pf-faelle .fall-zeile, .pf-detail .fall {{ animation: pf-rein .4s ease both; }}
.pf-faelle .fall-zeile:nth-child(2) {{ animation-delay: .07s; }} .pf-faelle .fall-zeile:nth-child(3) {{ animation-delay: .14s; }}
@keyframes pf-rein {{ from {{ opacity: 0; transform: translateY(8px); }} to {{ opacity: 1; transform: none; }} }}
.q-btn.pf-zurueck {{ align-self: flex-start; font-size: 16px; padding: 4px 18px; border: 2px solid var(--primary) !important; }}
.pf-knoepfe {{ gap: 12px; margin-top: 18px; }}
.q-btn.pf-pille {{ font-weight: 800; padding: 6px 24px; }}
@media (max-width: 640px) {{ .pf-knoepfe {{ flex-direction: column; }} .q-btn.pf-pille {{ width: 100%; }} .q-dialog .q-card.pruef-fenster {{ padding: 24px 16px 18px; }} }}
@media (prefers-reduced-motion: reduce) {{ .pf-punkte {{ animation-duration: 2.5s; }} .pf-text, .pf-hinweis, .pf-zeichen {{ transition: none; }}
  .pf-faelle .fall-zeile, .pf-detail .fall {{ animation: none; }} }}

.kontrolle-karte {{ display: flex; align-items: center; gap: 16px; flex-wrap: wrap; margin-top: 18px; padding: 16px 18px; border-radius: 18px; width: 100%;
  background: var(--ok-bg); border: 2px dashed var(--ok); }}
.kk-text {{ flex: 1 1 320px; font-size: 16.5px; line-height: 1.45; font-weight: 600; }}
.q-btn.kontrolle-pille {{ font-weight: 800; font-size: 18px; padding: 8px 30px; }}
.q-dialog .q-card.bestaetigen-fenster {{ width: 440px; max-width: 100%; padding: 28px; border-radius: 22px; text-align: center; }}
.bf-titel {{ font-size: 26px; font-weight: 800; }}
.bf-text {{ font-size: 16.5px; margin-top: 8px; line-height: 1.45; }}
.q-btn.pille-ja {{ font-weight: 800; padding: 6px 34px; }}

.erfolg-banner.klickbar {{ cursor: pointer; transition: transform .12s, box-shadow .15s, filter .15s; }}
.erfolg-banner.klickbar:hover, .erfolg-banner.klickbar:focus-visible {{ transform: translateY(-1px); box-shadow: var(--shadow-up); filter: brightness(1.06); outline: none; }}
.abgeschlossen-von {{ text-align: right; }}

.posteingang .melde-raster {{ align-items: stretch; }}
.pe-zahl {{ font-size: 18px; font-weight: 800; margin-bottom: 12px; }}
.pe-nr {{ font-weight: 800; color: var(--muted); font-size: 14.5px; text-transform: uppercase; letter-spacing: .04em; }}
.pe-betreff {{ font-size: 18.5px; font-weight: 800; line-height: 1.3; }}
.pe-text {{ white-space: pre-wrap; font-size: 15.5px; line-height: 1.5; padding: 12px 14px; border-radius: 14px; background: var(--soft);
  border: 1px solid var(--line); max-height: 320px; overflow-y: auto; width: 100%; }}
.pe-vorschlag {{ display: flex; align-items: center; gap: 10px; width: 100%; padding: 8px 12px; border-radius: 14px; border: 1px solid var(--line);
  background: var(--surface); cursor: pointer; transition: border-color .15s, background .15s; }}
.pe-vorschlag:hover, .pe-vorschlag:focus-visible {{ border-color: var(--primary); background: color-mix(in srgb, var(--primary) 7%, var(--surface)); outline: none; }}
.pe-v-icon {{ font-size: 20px; }} .pe-v-titel {{ font-weight: 700; }} .pe-v-plus {{ font-size: 20px; font-weight: 800; color: var(--primary); }}
.q-btn.pe-pille {{ font-weight: 800; padding: 6px 26px; }}
.pe-gewaehlt {{ cursor: default; border-color: var(--primary); background: color-mix(in srgb, var(--primary) 9%, var(--surface)); }}
.q-btn.pe-suchen {{ font-weight: 700; font-size: 15.5px; padding: 8px 18px; margin: 4px 0 2px; }}
.pe-vorschlag .ellipsis, .fa-zeile .ellipsis {{ max-width: 100%; }}

/* Posteingang: eigenes Fenster zum Auswählen der Meldung (Wunsch Christian 21.12.2026) */
.fa-dialog {{ width: min(820px, 96vw); max-width: 96vw; height: min(86vh, 900px); padding: 20px 22px 14px; gap: 10px; display: flex; flex-direction: column; flex-wrap: nowrap; }}
.fa-dialog .dlg-titel {{ font-size: 22px; font-weight: 800; }}
.fa-filter {{ display: grid; grid-template-columns: auto 1fr; gap: 8px 12px; align-items: center; width: 100%; }}
.fa-filter-name {{ font-size: 13px; font-weight: 800; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }}
.fa-filter .chip {{ font-size: 14px; padding: 3px 12px; }}
.fa-filter .chip.fa-leer {{ opacity: .45; }}
.fa-liste {{ flex: 1 1 auto; min-height: 0; overflow-y: auto; padding-right: 4px; margin-top: 4px; border-top: 1px solid var(--line); }}
.fa-gruppe {{ display: flex; flex-direction: column; gap: 6px; padding: 12px 0 4px; width: 100%; }}
.fa-gruppe-titel {{ font-size: 16.5px; font-weight: 800; }}
.fa-zeile {{ display: flex; align-items: center; gap: 10px; width: 100%; padding: 8px 12px 8px 10px; border-radius: 14px; border: 1px solid var(--line);
  border-left: 5px solid var(--rand, var(--line)); background: var(--surface); cursor: pointer; transition: border-color .15s, background .15s; }}
.fa-zeile:hover, .fa-zeile:focus-visible {{ background: color-mix(in srgb, var(--primary) 7%, var(--surface)); outline: none; }}
.fa-zeile.an {{ border-color: var(--primary); border-left-color: var(--rand, var(--primary)); background: color-mix(in srgb, var(--primary) 14%, var(--surface)); }}
.fa-haken {{ flex: none; width: 24px; height: 24px; border-radius: 7px; border: 2px solid var(--line); display: grid; place-items: center;
  font-weight: 900; font-size: 15px; color: var(--on-primary); }}
.fa-zeile.an .fa-haken {{ background: var(--primary); border-color: var(--primary); }}
.fa-fuss {{ border-top: 1px solid var(--line); padding-top: 10px; }}
@media (max-width: 640px) {{
  .q-dialog .q-card.fa-dialog {{ width: 100vw; height: 92vh; padding: 14px 12px 10px; gap: 8px; }}
  .fa-dialog .dlg-titel {{ font-size: 18.5px; }}
  .fa-filter {{ grid-template-columns: 1fr; gap: 4px; }}
  .fa-filter > .row {{ flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; padding-bottom: 2px; }}
  .fa-filter .chip {{ white-space: nowrap; flex: none; }}
  .fa-zeile {{ padding: 8px 10px 8px 8px; gap: 8px; }}
  .fa-zeile > .pill, .fa-zeile .pe-v-icon {{ display: none; }}
  .fa-fuss {{ flex-wrap: wrap; }} .fa-fuss > .hint {{ flex-basis: 100%; }}
}}

.hh-stand {{ display: flex; align-items: center; gap: 18px; flex-wrap: wrap; padding: 16px 18px; border-radius: 18px; background: var(--surface);
  border: 1px solid var(--line); box-shadow: var(--shadow); margin: 8px 0 20px; width: 100%; }}
.hh-stand-titel {{ font-size: 19px; font-weight: 800; }}
.hh-balken {{ height: 12px; border-radius: 100px; background: var(--neutral-bg); overflow: hidden; width: 100%; max-width: 520px; }}
.hh-balken > div {{ height: 100%; border-radius: 100px; background: var(--ok); transition: width .5s ease; }}
.hh-ueberschrift {{ font-size: 19px; font-weight: 800; margin-bottom: 8px; }}
.hh-zeile {{ display: flex; align-items: center; gap: 14px; width: 100%; padding: 10px 14px; border-radius: 14px; background: var(--surface);
  border: 1px solid var(--line); border-left: 5px solid var(--d2); }}
.hh-top {{ font-weight: 800; font-size: 17px; min-width: 76px; }}
.hh-namen {{ font-weight: 600; }}

/* ---------- Wünsche Christian 20.12.2026 ---------- */
/* Meine Meldungen: „Habe alles kontrolliert“ oben neben der Überschrift */
.meine-kopf {{ display: flex; align-items: flex-start; gap: 18px 24px; flex-wrap: wrap; width: 100%; }}
.meine-kopf-titel {{ flex: 1 1 200px; min-width: 0; }}
.meine-kopf .kontrolle-karte {{ flex: 0 1 360px; width: auto; margin-top: 4px; flex-direction: column; align-items: stretch; gap: 12px; padding: 14px 16px; }}
.meine-kopf .kk-text {{ flex: none; font-size: 15.5px; }}
.meine-kopf .q-btn.kontrolle-pille {{ width: 100%; }}
@media (max-width: 640px) {{ .meine-kopf .kontrolle-karte {{ flex-basis: 100%; }} }}
/* Hausmeisterei: neu abgeschlossene Meldungen gleich groß, zu dritt nebeneinander */
.erfolge {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px; container-type: inline-size; }}
.erfolge:empty {{ display: none; }}
.erfolge .erfolg-banner {{ flex-direction: column; align-items: stretch; gap: 8px; padding: 12px 40px 14px 16px; min-width: 0; }}
.erfolge .erfolg-banner .trenner {{ border-left: 0; border-top: 1px solid rgba(255,255,255,.4); }}
.erfolge .erfolg-banner > .q-btn {{ position: absolute; top: 8px; right: 8px; }}
@media (max-width: 1000px) {{ .erfolge {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
@media (max-width: 640px) {{ .erfolge {{ grid-template-columns: minmax(0, 1fr); }} }}
/* Willkommensseite: breite Pille zum Chat der Hausmeisterei; Info an die Hausmeisterei im Fenster einer Meldung */
.wk-pille.chat {{ text-align: center; }}
/* Meldungen an meine Teams: je Team ein Abschnitt mit offenen Meldungen, darunter die abgeschlossenen zum Aufklappen */
.team {{ display: flex; flex-direction: column; gap: 10px; padding: 18px 20px; margin-top: 14px; border-radius: 18px; background: var(--surface);
  border: 1px solid var(--line); box-shadow: var(--shadow); }}
.team-name {{ font-size: 21px; font-weight: 800; letter-spacing: -0.01em; }}
.team .gruppe {{ margin: 0; }}
.team-leer {{ padding: 4px 0; }}
@media (max-width: 640px) {{ .team {{ padding: 14px 12px; }} .team-name {{ font-size: 18px; }} }}
.fall-info {{ margin-top: 16px; padding-top: 14px; border-top: 1px solid var(--line); }}
.fall-info-titel {{ font-size: 17px; font-weight: 800; }}
.q-btn.fall-info-pille {{ align-self: flex-start; font-weight: 700; padding: 6px 22px; }}
@media (max-width: 640px) {{ .q-btn.fall-info-pille {{ align-self: stretch; }} }}

/* Quasars !important-Farben liegen in einer Kaskaden-Ebene; nur aus der Ebene „overrides“ lassen sie sich überschreiben */
@layer overrides {{
  /* zuerst: farbige Knöpfe und der Kopf des Datei-Uploads: Quasar setzt weiße Schrift, im dunklen Modus sind die Farben aber hell.
     Steht vorn, damit eigene Knopf-Stile weiter unten (.knopf, .drop …) Vorrang behalten */
  .bg-primary.text-white {{ color: var(--on-primary) !important; }}
  .bg-positive.text-white {{ color: var(--on-ok) !important; }}
  .bg-negative.text-white {{ color: var(--on-err) !important; }}
  .bg-warning.text-white {{ color: var(--on-warn) !important; }}
  .q-uploader__header {{ background: var(--primary) !important; color: var(--on-primary) !important; }}
  .q-uploader__header .q-btn {{ color: inherit !important; }}
  .q-btn.knopf {{ background: var(--surface) !important; color: var(--ink) !important; border: 1px solid var(--line); font-weight: 600; }}
  .q-btn.knopf.on {{ background: var(--primary) !important; color: var(--on-primary) !important; border-color: transparent; }}
  .q-btn.drop {{ background: transparent !important; color: var(--ink) !important; }}
  .aktionsleiste .q-btn {{ color: var(--on-primary) !important; }}
}}

/* ---------- Drucken / PDF ---------- */
@media print {{
  html, body {{ background: #fff !important; color: #000; }}
  .q-header, .nc-nav, .no-print, .aktionsleiste, .pillbar, .kacheln, .q-btn, .neu-marke, .q-uploader, .drop {{ display: none !important; }}
  .q-page-container {{ padding: 0 !important; }}
  .rahmen {{ display: block; box-shadow: none; border-radius: 0; }}
  .inhalt {{ padding: 0; }}
  .mappe {{ border: 0; padding: 0; background: none; }}
  .ticket, .karte, .kopfkarte {{ box-shadow: none; break-inside: avoid; }}
  .zweispaltig {{ display: block !important; }}
}}
"""


def anwenden() -> None:
    """Je Seite aufrufen: Farben, Schrift und Logo; Hell/Dunkel nach Systemeinstellung."""
    ui.add_css(CSS, shared=True)
    ui.add_head_html('<meta name="theme-color" content="#faf8f3" media="(prefers-color-scheme: light)">'
                     '<meta name="theme-color" content="#151410" media="(prefers-color-scheme: dark)">'
                     '<link rel="apple-touch-icon" href="/static/apple-touch-icon.png">', shared=True)


def logo(kopf: bool = False) -> None:
    with ui.link(target='/').classes('flex items-center no-underline'):
        if kopf:  # auf dem dunklen Verlauf immer das helle Logo
            ui.element('img').props('src=/static/logo-dunkel.png alt="Treibhaus Donaufeld"').classes('logo')
            return
        ui.element('img').props('src=/static/logo-hell.png alt="Treibhaus Donaufeld"').classes('logo logo-hell')
        ui.element('img').props('src=/static/logo-dunkel.png alt="Treibhaus Donaufeld"').classes('logo logo-dunkel')
