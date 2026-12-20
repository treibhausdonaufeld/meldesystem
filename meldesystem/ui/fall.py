"""Eine Meldung nur zum Lesen, im Fenster: für Meldungen auf Allgemeinflächen, die alle im Haus sehen dürfen
(Willkommensseite und Abgleich beim Melden). Ohne Knöpfe zum Ändern; die eigene Bearbeitung bleibt auf /meldung."""
from nicegui import ui

from .. import store
from ..domain import datum, kb
from .layout import dringlichkeit_chip, stand_chip


def ort_text(t: dict) -> str:
    return t['room'] + (f' Top {t["top"]}' if store.ist_top_ort(t['room']) and t['top'] else '')


def fotos(t: dict) -> None:
    an = store.anhaenge(t['id'])
    if not an:
        return
    with ui.row().classes('gap-2'):
        for a in an:
            with ui.link(target=f'/datei/{a["id"]}', new_tab=True).classes('no-underline'):
                if a['mime'].startswith('image/'):
                    ui.element('img').props(f'src=/datei/{a["id"]} loading=lazy').classes('vorschau')
                else:
                    ui.chip(f'{a["name"]} ({kb(a["size"])})', icon='attach_file').props('outline')


def fall_inhalt(t: dict) -> None:
    """Titel, Ort, Name, Stand, Beschreibung und Fotos einer Meldung."""
    with ui.column().classes('fall gap-2 w-full'):
        with ui.row().classes('items-center gap-3 no-wrap'):
            ui.label(store.raum_icon(t['room'])).classes('ticket-icon')
            with ui.column().classes('gap-0 min-w-0'):
                ui.label(t['title']).classes('fall-titel')
                ui.label(f'{ort_text(t)} · gemeldet von {store.melder(t)["name"]} am {datum(t["created"])}').classes('hint')
        with ui.row().classes('items-center gap-2'):
            if t['status'] != 'erledigt':
                dringlichkeit_chip(t['urgency'])
            stand_chip(t['status'])
            ui.label(t['id']).classes('hint')
        if t['description'] and t['description'].strip() != t['title'].strip():
            ui.label(t['description']).classes('fall-text')
        fotos(t)


def fall_dialog(t: dict) -> None:
    with ui.dialog() as d, ui.card().classes('fall-dialog'):
        fall_inhalt(t)
        with ui.row().classes('w-full justify-end q-mt-md'):
            ui.button('Schließen', on_click=d.close).props('unelevated rounded no-caps').classes('knopf q-px-lg')
    d.open()


def fall_zeile(t: dict, on_click) -> None:
    """Kompakte, anklickbare Zeile: Symbol, Titel, Ort und Stand."""
    with ui.element('div').classes(f'fall-zeile d{t["urgency"]}-rand').props('tabindex=0 role=button').mark(f'fall-{t["id"]}').on('click', on_click) \
            .on('keydown.enter', on_click):
        ui.label(store.raum_icon(t['room'])).classes('ticket-icon')
        with ui.element('div').classes('ticket-main'):
            ui.label(t['title']).classes('ticket-titel')
            ui.label(f'{ort_text(t)} · {datum(t["created"])}').classes('ticket-meta')
        with ui.element('div').classes('ticket-pills'):
            dringlichkeit_chip(t['urgency'])
            stand_chip(t['status'])
