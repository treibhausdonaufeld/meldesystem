"""Willkommensseite: Das erste, was man sieht, wenn man das Meldesystem aus Nextcloud öffnet (Wunsch Christian 19.12.2026).
Ohne linke Spalte; zwei große Pillen (Neue Meldung, Meine Meldungen), darunter eine breite Pille zum Chat der Hausmeisterei und
die aktuellen Meldungen zu den Allgemeinflächen, damit niemand dasselbe noch einmal meldet. Die Hausmeisterei öffnet eine Meldung
in ihrer Ansicht, alle anderen sehen sie im Fenster und können der Hausmeisterei dort eine Info schreiben."""
from fastapi import Request
from nicegui import app, ui

from .. import store
from ..config import settings
from .fall import fall_dialog, fall_zeile
from .layout import live, seite

# Symbol der Hausmeisterei (Faust mit Schraubenschlüssel), wie in Nextcloud
SYMBOL = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" fill-rule="evenodd" d="'
          'M7.57 3.25L8.93 3.25L8.94 3.27L8.94 7.51L8.93 7.54L6.71 7.54L6.69 7.51L6.69 4.11L7.53 3.27ZM10.35 3.25L11.71 3.25L11.74 3.27L11.73 7.53'
          'L9.48 7.53L9.48 4.11L10.33 3.26ZM13.15 3.25L14.51 3.25L14.52 3.27L14.52 9.89L14.51 9.90L12.87 9.90L12.86 9.89L12.86 7.55L12.85 7.54'
          'L12.29 7.54L12.27 7.53L12.26 7.51L12.26 4.11L13.11 3.27ZM15.93 3.25L17.29 3.25L17.31 3.27L17.31 9.89L17.29 9.90L15.07 9.90L15.06 9.89'
          'L15.06 4.11L15.89 3.27ZM3.54 3.77L3.57 3.78L4.91 5.12L5.79 5.43L6.15 5.44L6.16 7.05L6.13 7.07L5.79 7.07L4.90 7.39L4.89 7.41L4.72 8.05'
          'L4.69 8.08L2.23 8.74L2.21 8.73L1.11 7.63L1.15 7.60L3.13 7.08L3.19 7.05L2.76 5.43L2.75 5.41L2.73 5.40L0.67 5.96L0.66 5.95L0.66 5.93'
          'L1.00 4.65L1.06 4.45L1.09 4.42ZM21.77 3.77L21.79 3.77L22.89 4.87L22.89 4.89L20.81 5.45L21.24 7.09L21.27 7.10L21.35 7.08L23.33 6.55'
          'L23.34 6.59L22.93 8.07L20.45 8.74L19.09 7.39L18.21 7.07L17.85 7.06L17.84 5.45L17.87 5.44L18.21 5.43L19.10 5.11L19.28 4.45L19.31 4.43Z'
          'M5.19 8.09L5.21 8.08L12.31 8.08L12.32 8.09L12.32 10.53L12.31 10.54L6.17 10.54L6.16 10.57L6.16 11.07L6.17 11.08L12.85 11.08L12.86 11.07'
          'L12.86 10.45L12.87 10.44L17.29 10.44L17.31 10.45L17.31 10.49L17.30 10.51L14.44 13.37L14.44 20.73L14.43 20.76L8.02 20.75L8.01 13.37'
          'L5.20 10.55L5.19 10.53Z"/></svg>')


@ui.page('/')
def willkommen(request: Request):
    with seite(request, 'Willkommen', ohne_nav=True) as p:
        if not p:
            return
        with ui.column().classes('willkommen w-full'):
            with ui.row().classes('wk-kopf no-wrap items-center'):
                ui.html('<h1 class="wk-titel">Herzlich Willkommen auf der Seite der Hausmeisterei</h1>', sanitize=False)
                ui.html(f'<div class="wk-symbol">{SYMBOL}</div>', sanitize=False)
            with ui.element('div').classes('wk-pillen'):
                with ui.link(target='/neu').classes('wk-pille primaer'):
                    ui.label('＋').classes('wk-pille-zeichen')
                    ui.label('Neue Meldung erstellen')
                with ui.link(target='/meine').classes('wk-pille'):
                    ui.label('🗂️').classes('wk-pille-zeichen')
                    ui.label('Meine Meldungen ansehen')
                if store.ist_hm(p):
                    with ui.link(target='/hm').classes('wk-pille hm'):
                        ui.label('🛠️').classes('wk-pille-zeichen')
                        ui.label('Zur Hausmeisterei')
                elif settings.hm_chat_url:  # Chat nur für Mieterinnen und Mieter (Wunsch Christian 20.12.2026)
                    with ui.link(target=settings.hm_chat_url, new_tab=True).classes('wk-pille hm chat'):
                        ui.label('💬').classes('wk-pille-zeichen')
                        ui.label('Für Fragen & Anliegen klicke hier und schreibe uns im Chat')

            # Das Fenster hängt außerhalb der Liste: Neuzeichnen der Liste (z. B. nach dem Senden einer Info) schließt es sonst
            ablage = ui.element('div').classes('hidden')

            def oeffnen(t: dict) -> None:
                if store.ist_hm(p):  # Hausmeisterei: Bearbeitung mit Verlauf und Meldewegen
                    app.storage.user['modus'] = 'hm'
                    ui.navigate.to(f'/meldung/{t["id"]}')
                else:
                    ablage.clear()
                    with ablage:
                        fall_dialog(t, p)

            @ui.refreshable
            def liste():
                ts = store.allgemein_dringend()
                with ui.column().classes('wk-liste w-full gap-2'):
                    ui.label('Aktuelle Meldungen zu unseren Allgemeinflächen').classes('wk-liste-titel')
                    if not ts:
                        ui.label('Zurzeit ist auf den Allgemeinflächen nichts dringend oder bald fällig.').classes('hint')
                        return
                    ui.label('Diese Schäden kennen wir schon und kümmern uns darum. Du musst sie nicht noch einmal melden. '
                             'Ein Klick zeigt Dir mehr.').classes('hint q-mb-xs')
                    for t in ts:
                        fall_zeile(t, lambda _=None, t=t: oeffnen(t))
            liste()
            live(liste.refresh)
