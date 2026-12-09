"""Feste Begriffe und kleine Helfer, die überall gebraucht werden."""
import re
import time
from datetime import datetime

TAG = 24 * 3600  # Sekunden

DRINGLICHKEIT = {
    1: {'kurz': 'Dringend', 'lang': 'Dringend', 'bsp': 'z. B. Heizung ausgefallen, kein Warmwasser', 'farbe': 'negative'},
    2: {'kurz': 'Bald', 'lang': 'Sollte bald erledigt werden', 'bsp': 'z. B. flackerndes Licht im Gang', 'farbe': 'warning'},
    3: {'kurz': 'Hat Zeit', 'lang': 'Hat Zeit, darf aber nicht vergessen werden', 'bsp': 'z. B. Schaden am Parkett', 'farbe': 'positive'},
}
STATUS = {'neu': 'Noch nicht gemeldet', 'gemeldet': 'Gemeldet und in Bearbeitung', 'erledigt': 'Abgeschlossen'}
STATUS_KURZ = {'neu': 'Nicht gemeldet', 'gemeldet': 'In Bearbeitung', 'erledigt': 'Abgeschlossen'}
KONTAKT = {'matrix': 'Matrix/Element', 'email': 'Email'}

GEWERKE = ['Elektrik', 'Sanitär', 'Heizung & Lüftung', 'Fenster & Türen', 'Schlosser', 'Aufzug', 'Boden, Wand & Maler', 'Geräte', 'Sonstiges']
GEWERK_WORTE = [
    ('Aufzug', r'aufzug|lift'),
    ('Geräte', r'waschmaschine|trockner|kühlschrank|geschirrspüler|herd|saunaofen|beamer'),
    ('Schlosser', r'schloss|zylinder|schlüssel|geländer|handlauf|briefkasten|schnapper'),
    ('Heizung & Lüftung', r'heiz|thermostat|lüft|warmwasser|dunstabzug|abzug'),
    ('Elektrik', r'strom|steckdose|licht|lampe|leuchte|sicherung|klingel|gegensprech|notlicht|bewegungsmelder|schalter|elektr'),
    ('Sanitär', r'wasser|wc|spül|abfluss|dusch|hahn|armatur|tropf|undicht|silikon|waschbecken|rinne|fallrohr'),
    ('Fenster & Türen', r'fenster|tür|rollo|jalousie|griff'),
    ('Boden, Wand & Maler', r'parkett|fliese|riss|schimmel|wand|decke|fleck|boden|regal'),
]
ERFOLG_SPRUECHE = ['Der Fall ist abgeschlossen', 'Case closed', 'Hat sich erledigt', 'Wieder einer weniger', 'Die Akte ist geschlossen',
                   'Der Kas is bissn', 'Passt, erledigt', 'Mission erfüllt', 'Alles wieder gut', 'Läuft wieder', 'Geschafft',
                   'Haken dran', 'Problem gelöst', 'Erledigt und abgehakt', 'Das wär’s gewesen', 'Wieder heil', 'Gut gemacht, Haus',
                   'Erledigt, danke', 'Tschüss, Schaden', 'Ein Grund zum Feiern']

TICKET_RE = re.compile(r'\b\d{2,3}-\d{4}-\d{3,}\b')
HVNR_RE = re.compile(r'(?:Vorgangs|Ticket|Auftrags|Bearbeitungs)(?:nummer|nr\.?)\s*:?\s*([A-Z]{1,5}[-/ ]?\d{3,}|\d{4,})', re.I)
PRIO_WARTEZEIT = 120  # Sekunden bis zur Nachricht über eine geänderte Dringlichkeit
ERFOLG_TAGE = 3


def jetzt() -> float:
    return time.time()


def gewerk_vorschlag(text: str) -> str:
    t = str(text).lower()
    return next((name for name, muster in GEWERK_WORTE if re.search(muster, t)), 'Sonstiges')


def ticket_nr(top: str, jahr: int, nr: int) -> str:
    t = str(top or '').strip()
    return f'{t.zfill(2) if t.isdigit() else "00"}-{jahr}-{nr:03d}'


def vorname(name: str) -> str:
    return (name or '').split(' ')[0]


def reihe(liste: list[str]) -> str:
    liste = [x for x in liste if x]
    return ', '.join(liste[:-1]) + ' und ' + liste[-1] if len(liste) > 1 else (liste[0] if liste else '')


def datum(t: float | None) -> str:
    return datetime.fromtimestamp(t).strftime('%d.%m.%Y') if t else ''


def zeit(t: float | None) -> str:
    return datetime.fromtimestamp(t).strftime('%d.%m.%Y, %H:%M') if t else ''


WOCHENTAGE = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So']


def tag_kurz(t: float) -> str:
    d = datetime.fromtimestamp(t)
    return f'{WOCHENTAGE[d.weekday()]} {d.strftime("%d.%m.%Y")}'


def mz(n: int, eins: str, viele: str) -> str:
    return f'{n} {eins if n == 1 else viele}'


def tage_text(n: int) -> str:
    return '1 Tag' if n == 1 else f'{n} Tagen' if n % 7 else ('1 Woche' if n == 7 else f'{n // 7} Wochen')


def kb(n: int) -> str:
    return f'{n / 1048576:.1f} MB' if n > 1048576 else f'{max(1, round(n / 1024))} KB'
