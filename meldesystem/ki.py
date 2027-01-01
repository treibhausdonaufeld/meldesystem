"""Sprachmodell (KI) für Vorschläge, angebunden über eine OpenAI-kompatible Schnittstelle (Konzept: docs/KI-ANBINDUNG.md).

Grundsätze:
- Die KI macht nur Vorschläge oder Einschätzungen. Gesendet, gespeichert oder angelegt wird nichts, was nicht vorher auch
  ohne KI so passiert wäre; Texte landen bearbeitbar im Textfeld und gehen erst nach Klick hinaus.
- Ohne Einstellung (LLM_BASE_URL, LLM_MODEL), bei Fehler, Zeitüberschreitung oder erreichtem Tageslimit geben alle
  Funktionen None zurück. Dann gilt die Lösung ohne KI (Textbausteine, Wortsuche); niemand muss warten oder etwas tun.
- Namen, Tops, Emails und Telefonnummern werden vor dem Senden durch Platzhalter ersetzt („[Person 1]“, „[Top A]“) und in
  der Antwort wieder eingesetzt. Innerhalb einer Anfrage steht für dasselbe Original immer derselbe Platzhalter.
- Protokolliert wird nur, wann und wofür gefragt wurde, mit Dauer und Tokens (Tabelle ki_log), nie der Text.
"""
import json
import logging
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

import httpx

from .config import settings
from .db import get_db
from .domain import DRINGLICHKEIT, jetzt

log = logging.getLogger('meldesystem.ki')

# Für Tests: httpx.MockTransport statt echter Anfragen
TRANSPORT: httpx.MockTransport | None = None


def aktiv() -> bool:
    return settings.llm_enabled


# ---------- Platzhalter ----------
_EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
_TELEFON = re.compile(r'(?<![\w-])(?:\+|00|0)\d[\d /]{5,}\d(?![\w-])')
_TOP = re.compile(r'\bTop\s*\d+[a-z]?\b', re.I)
# Auch ohne Klammern: das Modell schreibt manchmal „(Top A)“ statt „[Top A]“ (Test am 01.01.2027). Eingesetzt wird nur, was
# wirklich als Platzhalter vergeben wurde.
_PLATZHALTER = re.compile(r'\[?\b(Person|Top|Email|Telefon) ([A-Z0-9]+)\b\]?')
# Klammern, die das Modell um Daten und Nummern setzt („[26.11.2026]“), obwohl nur Platzhalter welche haben
_NUMMER_IN_KLAMMERN = re.compile(r'\[(\d[\d.,:/ -]*\d|\d)\]')
# Wörter aus den Namen der Hausgemeinschaft selbst (Absender „Hausmeisterei Treibhaus Donaufeld“, „… Vorstand“): keine Personen
KEIN_NAME = {'hausmeisterei', 'treibhaus', 'donaufeld', 'vorstand', 'hausverwaltung', 'baugruppe', 'team', 'office'}
REGEL_PLATZHALTER = ('Platzhalter wie [Person 1] oder [Top A] stehen für Namen und Wohnungen: übernimm sie genau so, mit den eckigen '
                     'Klammern. Sonst setzt Du nichts in eckige Klammern; Nummern und Daten schreibst Du unverändert ab.')


class Maske:
    """Ersetzt Namen, Tops, Emails und Telefonnummern durch Platzhalter und setzt sie in der Antwort wieder ein."""

    def __init__(self, namen: Iterable[str] = ()) -> None:
        self._original: dict[str, str] = {}
        self._platz: dict[str, str] = {}
        self._zahl: dict[str, int] = {}
        voll = {n.strip() for n in namen if n and len(n.strip()) >= 3 and not {w.casefold() for w in n.split()} <= KEIN_NAME}
        teile = {w for n in voll for w in n.split() if len(w) >= 3 and w[:1].isupper() and w.casefold() not in KEIN_NAME}
        muster = sorted(voll | teile, key=len, reverse=True)
        self._namen = re.compile(r'(?<!\w)(' + '|'.join(map(re.escape, muster)) + r')(?!\w)') if muster else None

    def _ersatz(self, art: str, original: str) -> str:
        schluessel = f'{art}:{original.casefold()}'
        if schluessel not in self._platz:
            n = self._zahl[art] = self._zahl.get(art, 0) + 1
            marke = f'[{art} {chr(64 + n) if art == "Top" and n <= 26 else n}]'
            self._platz[schluessel] = marke
            self._original[marke] = original
        return self._platz[schluessel]

    def __call__(self, text: str | None) -> str:
        if not text:
            return ''
        text = _EMAIL.sub(lambda m: self._ersatz('Email', m.group()), text)
        text = _TELEFON.sub(lambda m: self._ersatz('Telefon', m.group()), text)
        text = _TOP.sub(lambda m: self._ersatz('Top', re.sub(r'\s+', ' ', m.group())), text)
        if self._namen:
            text = self._namen.sub(lambda m: self._ersatz('Person', m.group()), text)
        return text

    def zurueck(self, text: str | None) -> str:
        return _PLATZHALTER.sub(lambda m: self._original.get(f'[{m.group(1)} {m.group(2)}]', m.group()), text or '')


def namen_im_haus() -> list[str]:
    """Alle Namen, die die App kennt: Personen, abweichende Melder*innen und Ansprechpersonen in Meldungen."""
    db = get_db()
    namen = [r['name'] for r in db.q('SELECT name FROM persons')]
    namen += [r['n'] for r in db.q("SELECT reporter_name AS n FROM tickets WHERE COALESCE(reporter_name,'')<>'' "
                                   "UNION SELECT alt_name FROM tickets WHERE COALESCE(alt_name,'')<>''")]
    return namen


def maske() -> Maske:
    return Maske(namen_im_haus())


# ---------- Anfrage ----------
def _protokoll(zweck: str, ok: bool, ms: int, usage: dict | None = None, fehler: str = '') -> None:
    usage = usage or {}
    try:
        get_db().x('INSERT INTO ki_log(at,purpose,ok,ms,tokens_in,tokens_out,error) VALUES(?,?,?,?,?,?,?)',
                   (jetzt(), zweck, int(ok), ms, int(usage.get('prompt_tokens') or 0), int(usage.get('completion_tokens') or 0), fehler[:200]))
    except Exception:  # noqa: BLE001 - das Protokoll darf nie eine Anfrage scheitern lassen
        log.exception('KI-Protokoll nicht geschrieben')


def heute_genutzt() -> int:
    beginn = datetime.combine(date.today(), datetime.min.time()).timestamp()
    return get_db().wert('SELECT COUNT(*) FROM ki_log WHERE at>=?', (beginn,), 0)


def nutzung() -> dict:
    """Zahlen für die Hausmeisterei: Anfragen und Tokens heute und in diesem Monat."""
    jetzt_ = datetime.now()
    heute = datetime.combine(jetzt_.date(), datetime.min.time()).timestamp()
    monat = datetime(jetzt_.year, jetzt_.month, 1).timestamp()
    db = get_db()

    def zahlen(ab: float) -> dict:
        r = db.one('SELECT COUNT(*) AS n, COALESCE(SUM(ok),0) AS ok, COALESCE(SUM(tokens_in),0) AS ein, COALESCE(SUM(tokens_out),0) AS aus '
                   'FROM ki_log WHERE at>=?', (ab,))
        return dict(r) if r else {'n': 0, 'ok': 0, 'ein': 0, 'aus': 0}
    return {'heute': zahlen(heute), 'monat': zahlen(monat), 'limit': settings.llm_max_per_day}


def _daten(system: str, nutzer: str, json_antwort: bool, max_tokens: int) -> dict:
    d: dict[str, Any] = {'model': settings.llm_model, 'temperature': 0.2, 'max_tokens': max_tokens,
                         'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': nutzer}]}
    if json_antwort:
        d['response_format'] = {'type': 'json_object'}
    return d


def _kopf() -> dict:
    h = {'Content-Type': 'application/json'}
    if settings.llm_api_key:
        h['Authorization'] = f'Bearer {settings.llm_api_key}'
    return h


def _inhalt(antwort: httpx.Response) -> tuple[str, dict]:
    antwort.raise_for_status()
    d = antwort.json()
    return d['choices'][0]['message']['content'] or '', d.get('usage') or {}


def _fehlertext(f: Exception) -> str:
    """Kurz und ohne Inhalte oder Zugangsdaten."""
    if isinstance(f, httpx.HTTPStatusError):
        return f'HTTP {f.response.status_code}'
    return type(f).__name__


def _darf(zweck: str) -> bool:
    if not aktiv():
        return False
    if heute_genutzt() >= settings.llm_max_per_day:
        log.warning('KI-Tageslimit erreicht (%s Anfragen), %s ohne KI', settings.llm_max_per_day, zweck)
        return False
    return True


def fragen(zweck: str, system: str, nutzer: str, json_antwort: bool = False, max_tokens: int = 700) -> str | None:
    if not _darf(zweck):
        return None
    start = time.monotonic()
    try:
        with httpx.Client(transport=TRANSPORT, timeout=settings.llm_timeout) as c:
            inhalt, usage = _inhalt(c.post(f'{settings.llm_base_url}/chat/completions', json=_daten(system, nutzer, json_antwort, max_tokens), headers=_kopf()))
    except Exception as f:  # noqa: BLE001 - jede Störung heißt: ohne KI weiter
        _protokoll(zweck, False, int((time.monotonic() - start) * 1000), fehler=_fehlertext(f))
        log.warning('KI-Anfrage (%s) fehlgeschlagen: %s', zweck, _fehlertext(f))
        return None
    _protokoll(zweck, True, int((time.monotonic() - start) * 1000), usage)
    return inhalt


async def fragen_async(zweck: str, system: str, nutzer: str, json_antwort: bool = False, max_tokens: int = 700) -> str | None:
    if not _darf(zweck):
        return None
    start = time.monotonic()
    try:
        async with httpx.AsyncClient(transport=TRANSPORT, timeout=settings.llm_timeout) as c:
            inhalt, usage = _inhalt(await c.post(f'{settings.llm_base_url}/chat/completions',
                                                 json=_daten(system, nutzer, json_antwort, max_tokens), headers=_kopf()))
    except Exception as f:  # noqa: BLE001
        _protokoll(zweck, False, int((time.monotonic() - start) * 1000), fehler=_fehlertext(f))
        log.warning('KI-Anfrage (%s) fehlgeschlagen: %s', zweck, _fehlertext(f))
        return None
    _protokoll(zweck, True, int((time.monotonic() - start) * 1000), usage)
    return inhalt


@dataclass
class Aufgabe:
    """Eine Anfrage samt Auswertung. auswerten bekommt die Antwort des Modells und gibt das Ergebnis zurück
    (oder wirft einen Fehler, dann gilt: ohne KI)."""
    zweck: str
    system: str
    nutzer: str
    auswerten: Callable[[str], Any]
    json_antwort: bool = False
    max_tokens: int = 700


def _auswerten(a: Aufgabe, roh: str | None) -> Any:
    if roh is None:
        return None
    try:
        return a.auswerten(roh)
    except Exception as f:  # noqa: BLE001
        log.warning('KI-Antwort (%s) nicht verwertbar: %s', a.zweck, type(f).__name__)
        return None


def ausfuehren(a: Aufgabe) -> Any:
    return _auswerten(a, fragen(a.zweck, a.system, a.nutzer, a.json_antwort, a.max_tokens))


async def ausfuehren_async(a: Aufgabe) -> Any:
    return _auswerten(a, await fragen_async(a.zweck, a.system, a.nutzer, a.json_antwort, a.max_tokens))


def _json(text: str) -> dict:
    try:
        d = json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r'\{.*\}', text, re.S)
        if not m:
            raise
        d = json.loads(m.group())
    if not isinstance(d, dict):
        raise ValueError('kein JSON-Objekt')
    return d


def _treffer(d: dict, feld: str, erlaubt: set[str], grenze: float) -> list[str]:
    """[{nr, sicherheit}] -> Nummern ab der Grenze, die sicherste zuerst; unbekannte Nummern fallen weg."""
    liste = d.get(feld)
    if not isinstance(liste, list):
        raise ValueError(f'{feld} fehlt')
    gut = []
    for x in liste:
        if isinstance(x, dict) and str(x.get('nr')) in erlaubt:
            try:
                s = float(x.get('sicherheit', 0))
            except (TypeError, ValueError):
                continue
            if s >= grenze:
                gut.append((s, str(x['nr'])))
    return [nr for _, nr in sorted(gut, key=lambda g: -g[0])]


def _kurz(text: str | None, n: int = 400) -> str:
    text = re.sub(r'\s+', ' ', text or '').strip()
    return text if len(text) <= n else text[:n].rsplit(' ', 1)[0] + ' …'


# ---------- 1. Abgleich beim Melden ----------
SYSTEM_ABGLEICH = """Du hilfst der Hausmeisterei eines Wohnhauses, doppelte Schadensmeldungen zu erkennen.
Du bekommst eine neue Meldung und Kandidaten: offene Meldungen am selben Ort.
Entscheide für jeden Kandidaten, ob er DENSELBEN Schaden beschreibt wie die neue Meldung.
Derselbe Schaden: dasselbe Ding am selben Ort mit demselben Problem, auch wenn ganz anders formuliert
(z. B. „Lift steckt fest“ und „Aufzug hängt im 3. Stock“, „Tür fällt nicht zu“ und „Schloss schnappt nicht ein“).
Verschiedene Schäden: andere Seite, anderes Zimmer, anderes Stockwerk, anderes Gerät oder anderes Problem
(z. B. „linkes Fenster“ und „rechtes Fenster“, „Waschmaschine 1“ und „Waschmaschine 2“, „Licht flackert“ und „Tür klemmt“).
Im Zweifel: nicht derselbe Schaden. Platzhalter in eckigen Klammern sind Namen oder Tops.
Antworte nur mit JSON: {"gleich": [{"nr": "<Nummer>", "sicherheit": <Zahl von 0 bis 1>}]}. Leere Liste, wenn keiner passt."""


def gleicher_schaden(titel: str, beschreibung: str, ort: str, kandidaten: list[dict], m: Maske | None = None) -> Aufgabe:
    """Ergebnis: Nummern der Meldungen, die sehr sicher denselben Schaden meinen ([] = keine)."""
    m = m or maske()
    erlaubt = {t['id'] for t in kandidaten}
    nutzer = json.dumps({
        'neue_meldung': {'titel': m(titel), 'beschreibung': m(_kurz(beschreibung)), 'ort': m(ort)},
        'kandidaten': [{'nr': t['id'], 'titel': m(t['title']), 'beschreibung': m(_kurz(t.get('description'))),
                        'gemeldet': datetime.fromtimestamp(t['created']).strftime('%d.%m.%Y')} for t in kandidaten],
    }, ensure_ascii=False)
    return Aufgabe('abgleich', SYSTEM_ABGLEICH, nutzer,
                   lambda roh: _treffer(_json(roh), 'gleich', erlaubt, settings.llm_match_threshold), json_antwort=True, max_tokens=300)


# ---------- 2. Posteingang HV: zu welcher Meldung gehört die Email? ----------
SYSTEM_EMAIL = """Du hilfst der Hausmeisterei eines Wohnhauses, Emails der Hausverwaltung oder von Firmen der richtigen Schadensmeldung
zuzuordnen. Du bekommst eine Email und eine Liste offener Meldungen. Nenne die Meldungen, zu denen die Email gehört
(meist eine, manchmal mehrere, oft auch keine). Platzhalter in eckigen Klammern sind Namen oder Tops; derselbe Platzhalter
meint in Email und Liste dasselbe.
Antworte nur mit JSON: {"passend": [{"nr": "<Nummer>", "sicherheit": <Zahl von 0 bis 1>}]}. Leere Liste, wenn keine passt."""


def email_zuordnen(betreff: str, text: str, kandidaten: list[dict], m: Maske | None = None) -> Aufgabe:
    """Ergebnis: Nummern passender Meldungen, die wahrscheinlichste zuerst (nur Vorschläge zum Anklicken)."""
    from . import store
    m = m or maske()
    erlaubt = {t['id'] for t in kandidaten}
    ort = lambda t: t['room'] + (f' Top {t["top"]}' if store.ist_top_ort(t['room']) and t.get('top') else '')  # noqa: E731
    nutzer = json.dumps({
        'email': {'betreff': m(betreff), 'text': m(_kurz(store.ohne_zitat(text), 1500))},
        'meldungen': [{'nr': t['id'], 'titel': m(t['title']), 'ort': m(ort(t)), 'hv_nummer': t.get('hv_nr') or ''} for t in kandidaten],
    }, ensure_ascii=False)
    return Aufgabe('posteingang', SYSTEM_EMAIL, nutzer, lambda roh: _treffer(_json(roh), 'passend', erlaubt, 0.5)[:3],
                   json_antwort=True, max_tokens=300)


# ---------- 3. Zusammenfassung zum Weitergeben ----------
def _text_antwort(m: Maske, roh: str) -> str | None:
    """Platzhalter wieder einsetzen, Klammern um Daten und Nummern entfernen."""
    return _NUMMER_IN_KLAMMERN.sub(r'\1', m.zurueck(roh)).strip() or None


# Die Zeile „Stand: <heute>“ am Ende der Zusammenfassung hat das Modell als Datum des Abschlusses gelesen (Test am 01.01.2027):
# sie geht nicht mit hinaus und wird danach wieder angehängt.
_STAND_ZEILE = re.compile(r'\n\s*(Stand: [^\n]*)\s*$')


def zusammenfassung(entwurf: str, lang: bool = False, m: Maske | None = None) -> Aufgabe:
    """Ergebnis: flüssiger Text aus der Zusammenfassung, die die App aus dem Verlauf zusammensetzt."""
    m = m or maske()
    stand = _STAND_ZEILE.search(entwurf)
    kern = entwurf[:stand.start()] if stand else entwurf
    system = ('Du schreibst für die ehrenamtliche Hausmeisterei eines Wohnhauses. Aus dem folgenden Stand einer Schadensmeldung '
              'machst Du eine gut lesbare Zusammenfassung auf Deutsch zum Weitergeben, '
              + ('ausführlich, mit allen Schritten in zeitlicher Reihenfolge. ' if lang else 'kurz, in höchstens sechs Sätzen. ')
              + 'Erfinde nichts dazu und lass nichts Wichtiges weg. ' + REGEL_PLATZHALTER
              + ' Kein Gruß, keine Anrede, keine Überschrift in Markdown. Gib nur den Text aus.')

    def auswerten(roh: str) -> str | None:
        text = _text_antwort(m, roh)
        return f'{text}\n\n{stand.group(1)}' if text and stand else text
    return Aufgabe('zusammenfassung', system, m(kern), auswerten, max_tokens=900 if lang else 450)


# ---------- 4. Textvorschläge (Emails an die HV, Nachrichten an Melder*innen) ----------
# Gruß und Unterschrift bleiben, wie die App sie gesetzt hat: das Modell hat die Zeile „Hausmeisterei Treibhaus Donaufeld“
# darunter weggelassen (Test am 01.01.2027).
_GRUSS = re.compile(r'^(?:Mit (?:den )?(?:besten |freundlichen |lieben )?Grüßen|Vielen Dank[^\n]*Grüße|'
                    r'(?:Liebe|Freundliche|Beste|Viele|Herzliche|Schöne|Sonnige) Grüße|LG\b)', re.M)


def gruss_abtrennen(text: str) -> tuple[str, str]:
    """(Text ohne Gruß, Gruß mit Unterschrift). Als Gruß zählt nur ein Grußwort in den letzten Zeilen."""
    treffer = list(_GRUSS.finditer(text))
    if not treffer or text[treffer[-1].start():].strip().count('\n') > 4:
        return text, ''
    i = treffer[-1].start()
    return text[:i].rstrip(), text[i:].strip()


def formulieren(entwurf: str, ton: str, m: Maske | None = None) -> Aufgabe:
    """Ergebnis: der Entwurf, besser formuliert in der gewählten Tonart. Gruß und Unterschrift bleiben unverändert."""
    m = m or maske()
    rumpf, gruss = gruss_abtrennen(entwurf)
    system = ('Du überarbeitest Nachrichten der ehrenamtlichen Hausmeisterei eines Wohnhauses (an die Hausverwaltung oder an '
              f'Bewohner*innen). Tonart: {ton}. Formuliere den Text in dieser Tonart neu, auch wenn er schon ungefähr passt. '
              'Behalte die Anrede und alle Fakten, Nummern, Daten und Links genau bei. ' + REGEL_PLATZHALTER
              + ' Geschweifte Klammern wie {Vorname} bleiben ebenfalls stehen. Erfinde nichts dazu, versprich nichts Neues. '
              'Schreibe auf Deutsch, in derselben Anrede (Du oder Sie) wie der Entwurf. '
              + ('Schreib keinen Gruß und keine Unterschrift, die setzt die App selbst darunter. ' if gruss else '')
              + 'Gib nur den fertigen Text aus.')

    def auswerten(roh: str) -> str | None:
        text = _text_antwort(m, roh)
        if not text or not gruss:
            return text
        return f'{gruss_abtrennen(text)[0] or text}\n\n{gruss}'  # falls das Modell doch grüßt: seinen Gruß weglassen
    return Aufgabe('formulieren', system, m(rumpf), auswerten, max_tokens=900)


# ---------- 5. Meldung aus dem Matrix-Raum: Titel, Ort, Dringlichkeit ----------
def meldung_erkennen(text: str, orte: list[str], m: Maske | None = None) -> Aufgabe:
    """Ergebnis: {'titel', 'ort', 'dringlichkeit'} für eine Meldung aus freiem Text; der Ort ist immer einer aus orte."""
    m = m or maske()
    stufen = '; '.join(f'{n} = {d["lang"]} ({d["bsp"]})' for n, d in DRINGLICHKEIT.items())
    system = ('Du legst für die Hausmeisterei eines Wohnhauses aus einer Chat-Nachricht eine Schadensmeldung an. '
              'Gib einen kurzen, sachlichen Titel (höchstens 70 Zeichen, auf Deutsch), den Ort (genau einer aus der Liste; '
              '„Wohnung“ für Schäden in einer Wohnung, „Sonstiges“, wenn nichts passt) und die Dringlichkeit '
              f'({stufen}). Im Zweifel 2. Platzhalter in eckigen Klammern sind Namen oder Tops.\n'
              f'Orte: {", ".join(orte)}\n'
              'Antworte nur mit JSON: {"titel": "...", "ort": "...", "dringlichkeit": 1|2|3}')

    def auswerten(roh: str) -> dict:
        d = _json(roh)
        titel = m.zurueck(str(d.get('titel') or '')).strip()[:80]
        ort = str(d.get('ort') or '')
        stufe = int(d.get('dringlichkeit') or 2)
        if not titel or ort not in orte or stufe not in DRINGLICHKEIT:
            raise ValueError('Antwort unvollständig')
        return {'titel': titel, 'ort': ort, 'dringlichkeit': stufe}
    return Aufgabe('matrix', system, m(_kurz(text, 1500)), auswerten, json_antwort=True, max_tokens=150)
