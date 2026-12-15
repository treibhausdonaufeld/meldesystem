"""Feste Begriffe und kleine Helfer, die überall gebraucht werden."""
import re
import zlib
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
# Dritter Kontaktweg, nur außerhalb der Wohnung wählbar (Wunsch Christian 15.12.2026): keine Nachfragen und Nachrichten,
# beim Abschluss durch die Hausmeisterei nur eine kurze Nachricht über Matrix. Steht als 'keine' in tickets.contact.
NUR_MELDEN = 'keine'
NUR_MELDEN_TEXT = 'Gar nicht, nur melden'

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

# Ticketnummer Jahr-Monat-Nummer (2026-12-052); ältere Nummern (07-2026-001) werden über ticket_aliases aufgelöst
TICKET_RE = re.compile(r'\b(?:\d{4}-\d{2}|\d{2,3}-\d{4})-\d{3,}\b')
# Ticketnummer der Hausverwaltung in Emails: „Vorgangsnummer: HV-4711“, „Ihre Ticketnummer lautet 4711“, „Ticket-Id [12345]“, „[Ticket#2026…]“
HVNR_RE = re.compile(
    r'(?:(?:Unsere|Ihre)\s+)?'
    r'(?:(?:Vorgang|Ticket|Auftrag|Bearbeitung|Schaden|Referenz)s?[- ]?(?:nummer|nr\.?|no\.?|id)\b\.?|Ticket\s*#)'
    r'(?:\s+(?:lautet|ist)\b)?\s*[:#]?\s*\[?\s*'
    r'((?-i:[A-Z]{1,5})[-/ ]?\d{3,}(?:[-/.]\d+)*|\d{4,}(?:[-/.]\d+)*)', re.I)


def hv_nummer_treffer(text: str) -> re.Match | None:
    """Erste Ticketnummer der Hausverwaltung im Text; unsere eigenen Nummern (2026-12-052), die die HV zitiert, zählen nicht."""
    for m in HVNR_RE.finditer(text or ''):
        if not TICKET_RE.fullmatch(m.group(1)):
            return m
    return None


def hv_nummer(text: str) -> str:
    m = hv_nummer_treffer(text)
    return m.group(1) if m else ''
PRIO_WARTEZEIT = 120  # Sekunden bis zur Nachricht über eine geänderte Dringlichkeit
ERFOLG_TAGE = 3
# Gewährleistung des Generalunternehmers: Reparatur bis 30.06.2029, Erinnerung an die Hausmeisterei ab 31.03.2029
GW_ENDE = datetime(2029, 6, 30).timestamp()
GW_ERINNERN_AB = datetime(2029, 3, 31).timestamp()


def jetzt() -> float:
    return time.time()


def gewerk_vorschlag(text: str) -> str:
    t = str(text).lower()
    return next((name for name, muster in GEWERK_WORTE if re.search(muster, t)), 'Sonstiges')


def ticket_nr(at: float, nr: int) -> str:
    """Jahr-Monat-Nummer: Monat der Meldung, die Nummer zählt das ganze Jahr durch (Beschluss 10.12.2026)."""
    d = datetime.fromtimestamp(at)
    return f'{d.year}-{d.month:02d}-{nr:03d}'


# Benutzer-IDs aus Nextcloud/authentik sind oft UUIDs; die sollen nirgends zu sehen sein
UUID_RE = re.compile(r'\b[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}\b', re.I)


def ohne_uuid(text: str) -> str:
    """Entfernt UUIDs aus einem Text, samt leer gebliebener Klammern und doppelter Leerzeichen."""
    t = UUID_RE.sub('', text or '')
    t = re.sub(r'\(\s*\)|\[\s*\]|<\s*>', '', t)
    return re.sub(r'\s{2,}', ' ', t).strip(' -·,@')


def anzeigename(*kandidaten: str | None, ersatz: str = 'Unbekannt') -> str:
    """Der erste Kandidat, der ohne UUID noch etwas hergibt (Anzeigename, Benutzername, Email, Matrix-ID), sonst ersatz.
    Bei Email und Matrix-ID zählt nur der Teil vor dem Server."""
    for k in kandidaten:
        k = str(k or '').strip()
        if k and ' ' not in k:
            k = k.removeprefix('mx:').removeprefix('@').split('@')[0].split(':')[0]
        if n := ohne_uuid(k):
            return n
    return ersatz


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


def erfolg_spruch(tid: str) -> str:
    """Spruch fürs Erfolgsbanner, fest je Meldung (crc32 statt hash(): der ändert sich bei jedem Neustart)."""
    return ERFOLG_SPRUECHE[zlib.crc32(tid.encode()) % len(ERFOLG_SPRUECHE)]


# Telefonnummern, Email-Adressen und Matrix-Namen in Verlaufstexten und Gesprächsprotokollen (per Klick kopierbar)
KONTAKT_RE = re.compile(r'@[\w.=-]+:[\w-]+(?:\.[\w-]+)*|[\w.+-]+@[\w-]+(?:\.[\w-]+)+|(?<![\w-])(?:\+|0)\d[\d /()-]{5,}\d')


def kontakt_teile(text: str) -> list[tuple[str, bool]]:
    """Zerlegt einen Text in (Stück, ist_kontakt), damit Kontakte einzeln kopierbar angezeigt werden können."""
    text = text or ''
    teile, pos = [], 0
    for m in KONTAKT_RE.finditer(text):
        if m.start() > pos:
            teile.append((text[pos:m.start()], False))
        teile.append((m.group(), True))
        pos = m.end()
    if pos < len(text) or not teile:
        teile.append((text[pos:], False))
    return teile
