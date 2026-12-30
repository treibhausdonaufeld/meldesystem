"""Abgleich beim Absenden einer neuen Meldung (Wunsch Christian 19.12.2026): Ein Fenster sieht nach, ob derselbe Schaden schon
gemeldet ist. Nur wenn das sehr wahrscheinlich ist, fragt es „Handelt es sich hierbei um denselben Fall?“ und zeigt die Meldungen
darunter (ausklappend, anklickbar, mit Zurück). „Ja, nicht nochmal melden.“ legt nichts an; „Nein, Meldung abschicken“ legt die
Meldung an wie bisher."""
import asyncio
from typing import Callable

from nicegui import ui

from .. import ki, store
from .fall import fall_inhalt, fall_zeile

# Wie lange die Texte mindestens stehen (Sekunden). Die Tests setzen alles auf 0.
WARTEN = {'pruefen': 1.4, 'danke': 1.8, 'blende': 0.25}
TEXT_PRUEFEN = 'Bitte warte einen kurzen Moment. Wir sehen nach, ob das Problem bereits gemeldet wurde …'
TEXT_DANKE = 'Danke für die Info. Wir kümmern uns darum.'


# So viele Kandidaten (die ähnlichsten am selben Ort) bekommt die KI zum Vergleich
KI_KANDIDATEN = 10


async def gleiche_faelle(titel: str, beschreibung: str, ort: str, top: str, p: dict) -> list[dict]:
    """Mit KI: die Wortsuche wählt die ähnlichsten Kandidaten am selben Ort, die KI entscheidet, ob einer derselbe Schaden ist
    (auch bei ganz anderer Formulierung). Ohne KI oder wenn sie nicht antwortet: Wortsuche wie bisher."""
    if ki.aktiv():
        kandidaten = store.abgleich_kandidaten(titel, beschreibung, ort, top, p, KI_KANDIDATEN)
        if not kandidaten:
            return []
        nummern = await ki.ausfuehren_async(ki.gleicher_schaden(titel, beschreibung, ort, kandidaten))
        if nummern is not None:
            nach_nr = {t['id']: t for t in kandidaten}
            return [nach_nr[n] for n in nummern][:3]
    return store.aehnliche_meldungen(titel, beschreibung, ort, top, p)


async def melden_mit_abgleich(p: dict, titel: str, beschreibung: str, ort: str, top: str, anlegen: Callable[[], dict | None]) -> None:
    """anlegen() legt die Meldung an und gibt sie zurück (oder None bei einem Fehler, der schon gemeldet ist)."""
    zustand: dict = {'faelle': [], 'zeige': None}
    with ui.dialog().props('persistent') as d, ui.card().classes('pruef-fenster'):
        with ui.element('div').classes('pf-zeichen') as zeichen:
            ui.element('div').classes('pf-punkte').props('aria-hidden=true')
        text = ui.label(TEXT_PRUEFEN).classes('pf-text')
        hinweis = ui.label('').classes('pf-hinweis hint')
        hinweis.set_visibility(False)
        with ui.element('div').classes('klappe w-full') as klappe, ui.element('div').classes('klappe-innen'):
            @ui.refreshable
            def bereich() -> None:
                if zustand['zeige']:
                    with ui.column().classes('pf-detail w-full gap-2'):
                        ui.button('← Zurück', on_click=lambda: zeigen(None)).props('unelevated rounded no-caps').classes('knopf pf-zurueck').mark('pf-zurueck')
                        fall_inhalt(zustand['zeige'])
                    return
                with ui.column().classes('pf-faelle w-full gap-2'):
                    for t in zustand['faelle']:
                        fall_zeile(t, lambda _=None, t=t: zeigen(t))
            bereich()
        with ui.row().classes('pf-knoepfe w-full justify-center') as knoepfe:
            ja = ui.button('Ja, nicht nochmal melden.').props('unelevated rounded no-caps color=primary size=lg').classes('pf-pille')
            nein = ui.button('Nein, Meldung abschicken').props('outline rounded no-caps color=primary size=lg').classes('pf-pille')
        knoepfe.set_visibility(False)

    def zeigen(t: dict | None) -> None:
        zustand['zeige'] = t
        bereich.refresh()

    async def text_wechseln(neu: str, unter: str = '') -> None:
        text.classes(add='weg')
        hinweis.classes(add='weg')
        await asyncio.sleep(WARTEN['blende'])
        text.set_text(neu)
        hinweis.set_text(unter)
        hinweis.set_visibility(bool(unter))
        text.classes(remove='weg')
        hinweis.classes(remove='weg')

    async def danke(ziel: str) -> None:
        knoepfe.set_visibility(False)
        klappe.classes(remove='offen')
        zeichen.classes(add='fertig')
        await text_wechseln(TEXT_DANKE)
        await asyncio.sleep(WARTEN['danke'])
        d.close()
        ui.navigate.to(ziel)

    async def abschicken() -> None:
        ja.disable()
        nein.disable()
        t = anlegen()
        if not t:
            d.close()
            return
        await danke(f'/meldung/{t["id"]}')

    async def nicht_melden() -> None:
        ja.disable()
        nein.disable()
        await danke('/')

    ja.on_click(nicht_melden)
    nein.on_click(abschicken)
    d.open()
    start = asyncio.get_running_loop().time()
    faelle = await gleiche_faelle(titel, beschreibung, ort, top, p)
    rest = WARTEN['pruefen'] - (asyncio.get_running_loop().time() - start)
    if rest > 0:
        await asyncio.sleep(rest)
    if not faelle:
        t = anlegen()
        if not t:
            d.close()
            return
        await danke(f'/meldung/{t["id"]}')
        return
    zustand['faelle'] = faelle
    bereich.refresh()
    zeichen.classes(add='frage')
    await text_wechseln('Handelt es sich hierbei um denselben Fall?' if len(faelle) == 1 else 'Handelt es sich hierbei um einen dieser Fälle?',
                        'Diese Meldung gibt es schon. Ein Klick zeigt Dir mehr.' if len(faelle) == 1
                        else 'Diese Meldungen gibt es schon. Ein Klick zeigt Dir mehr.')
    klappe.classes(add='offen')
    knoepfe.set_visibility(True)
