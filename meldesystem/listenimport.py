"""Altbestand aus einer geprüften Liste übernehmen (Mängelliste, Übergabe- und Übernahmeprotokolle).

Aufruf::

    python -m meldesystem.listenimport --plan altbestand-plan.csv --fotos ./fotos          # Probelauf
    python -m meldesystem.listenimport --plan altbestand-plan.csv --fotos ./fotos --apply  # schreiben

Wie beim Mail-Import gilt: Ohne ``--apply`` wird nichts geschrieben. Vor dem Schreiben entsteht eine
Sicherung unter ``backups/``. Es wird nichts versendet (keine Email, keine Matrix-Nachricht, kein Push,
kein outbox-Eintrag). Jede Zeile wird genau einmal übernommen: Der Schlüssel
``listenimport:<kennung>:<nr>`` in ``kv`` merkt sich die angelegte oder ergänzte Meldung, ein zweiter
Lauf überspringt sie.

Die Liste ist eine CSV-Datei (Trennzeichen ``;`` oder ``,``, UTF-8) mit diesen Spalten:

``nr``               Nummer der Zeile in der Quellliste (Pflicht, Schlüssel für die Wiederholbarkeit)
``aktion``           ``neu`` (Vorgabe), ``zuordnen`` (an eine bestehende Meldung anhängen) oder ``ueberspringen``
``meldung``          bei ``zuordnen``: Ticketnummer der bestehenden Meldung
``wieder_oeffnen``   bei ``zuordnen``: ``ja`` öffnet eine abgeschlossene Meldung wieder
``top``, ``ort``     Top-Nummer und Ort (Ortsname wie in „Räume & Zuständigkeit“, z. B. „Wohnung“)
``titel``, ``beschreibung``
``datum``            JJJJ-MM-TT oder TT.MM.JJJJ; leer = Datum unbekannt (dann zählt der Tag des Imports)
``stand``            ``gemeldet`` (auch ``offen``), ``neu`` oder ``erledigt`` (auch ``abgeschlossen``)
``dringlichkeit``    1 dringend, 2 bald, 3 hat Zeit
``gewaehrleistung``  ``ja`` markiert die Meldung als Gewährleistung GU
``meldende_person``  optional: Personen-ID, Email oder Name; sonst wer im Top wohnt, sonst die Hausmeisterei
``quellen``, ``hinweis``  kommen als Text in den ersten Verlaufseintrag
``fotos``            Dateinamen, getrennt mit ``|``; gesucht wird im Ordner ``--fotos`` (auch in Unterordnern)
``pruefen``          offener Prüfhinweis: solche Zeilen werden ausgelassen (außer mit ``--mit-pruefhinweis``)

Nachfragen „Ist das Problem gelöst?“: Offene Meldungen von Bewohnerinnen und Bewohnern bekommen die
erste Nachfrage ``--nachfrage-tage`` Tage nach dem Import (Vorgabe 14), mit ``--ohne-nachfrage`` keine.
Meldungen, die auf die Hausmeisterei laufen, und wieder geöffnete Meldungen bekommen nie eine Nachfrage,
damit keine Nachricht an die Hausmeisterei selbst oder an alte externe AbsenderInnen geht.
"""
from __future__ import annotations

import argparse
import csv
import io
import mimetypes
import sqlite3
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import store
from .config import settings
from .db import db_pfad, get_db
from .domain import TAG, jetzt

AKTIONEN = {'': 'neu', 'neu': 'neu', 'new': 'neu', 'new_ticket': 'neu',
            'zuordnen': 'zuordnen', 'attach': 'zuordnen',
            'ueberspringen': 'ueberspringen', 'überspringen': 'ueberspringen', 'skip': 'ueberspringen'}
STAENDE = {'gemeldet': 'gemeldet', 'offen': 'gemeldet', 'neu': 'neu', 'erledigt': 'erledigt', 'abgeschlossen': 'erledigt'}
JA = {'ja', 'j', 'yes', 'y', 'x', '1', 'true', 'wahr'}
WER = 'Altbestand'


@dataclass
class Lauf:
    kennung: str = 'altbestand'
    apply: bool = False
    fotos: dict[str, Path] = field(default_factory=dict)
    mit_pruefhinweis: bool = False
    nachfrage_tage: int | None = 14
    jetzt: float = field(default_factory=jetzt)
    raeume: dict[str, str] = field(default_factory=dict)
    zahlen: dict[str, int] = field(default_factory=lambda: {
        'neu': 0, 'zugeordnet': 0, 'wieder_geoeffnet': 0, 'uebersprungen': 0, 'schon_importiert': 0,
        'pruefhinweis': 0, 'fehler': 0, 'fotos': 0, 'fotos_fehlen': 0, 'mit_nachfrage': 0})


# ---------- Lesen ----------
def plan_lesen(pfad: str | Path) -> list[dict]:
    text = Path(pfad).read_text(encoding='utf-8-sig')
    kopf = text.split('\n', 1)[0]
    trenn = ';' if kopf.count(';') >= kopf.count(',') else ','
    zeilen = []
    # nicht splitlines(): das csv-Modul braucht die Zeilenenden, sonst gehen Zeilenumbrüche innerhalb einer Zelle verloren
    for row in csv.DictReader(io.StringIO(text, newline=''), delimiter=trenn):
        zeile = {(k or '').strip().lower(): (v or '').strip() for k, v in row.items()}
        if any(zeile.values()):
            zeilen.append(zeile)
    if zeilen and 'nr' not in zeilen[0]:
        raise ValueError('Spalte „nr“ fehlt in der Liste')
    return zeilen


def fotos_finden(ordner: str | Path | None) -> dict[str, Path]:
    """Alle Dateien im Fotoordner (auch in Unterordnern), nach kleingeschriebenem Dateinamen."""
    if not ordner:
        return {}
    ordner = Path(ordner)
    if not ordner.is_dir():
        raise FileNotFoundError(f'Fotoordner nicht gefunden: {ordner}')
    return {p.name.lower(): p for p in sorted(ordner.rglob('*')) if p.is_file()}


def _datum(wert: str) -> float | None:
    wert = (wert or '').strip()
    if not wert:
        return None
    for fmt in ('%Y-%m-%d', '%d.%m.%Y', '%Y-%m-%d %H:%M', '%d.%m.%Y %H:%M'):
        try:
            d = datetime.strptime(wert, fmt)
        except ValueError:
            continue
        # ohne Uhrzeit mittags, damit der Tag in jeder Zeitzone stimmt
        return (d.replace(hour=12) if '%H' not in fmt else d).timestamp()
    raise ValueError(f'Datum nicht lesbar: {wert!r} (erwartet JJJJ-MM-TT)')


def _zahl(wert: str, standard: int) -> int:
    try:
        return int(str(wert).strip())
    except (TypeError, ValueError):
        return standard


# ---------- Zuordnung ----------
def _hausmeisterei() -> dict:
    """Die Hausmeisterei als meldende Person, wie beim Mail-Import (Absenderadresse der App)."""
    p = store.person_nach_email(settings.mail_from)
    if p:
        return p
    return store.person_anlegen({'id': 'mail:' + settings.mail_from.lower(), 'name': settings.mail_from_name,
                                 'email': settings.mail_from.lower(), 'source': 'email'})


def melder(row: dict) -> tuple[dict | None, str]:
    """Meldende Person: angegeben, sonst wer im Top wohnt, sonst die Hausmeisterei (None = Hausmeisterei)."""
    wert = row.get('meldende_person', '')
    if wert:
        p = store.person(wert) or store.person_nach_email(wert) or store.person_nach_name(wert)
        if p:
            return p, 'angegeben'
    top = row.get('top', '')
    if top:
        leute = store.top_bewohner(top) or get_db().q(
            "SELECT * FROM persons WHERE top=? AND active=1 AND source IN ('org','login') ORDER BY name COLLATE NOCASE", (top,))
        if leute:
            return leute[0], f'wohnt in Top {top}'
    return None, 'Hausmeisterei (kein Top oder niemand im Top bekannt)'


def _ort(name: str, lauf: Lauf) -> tuple[str, str]:
    name = (name or '').strip() or 'Sonstiges'
    treffer = lauf.raeume.get(name.lower())
    return (treffer, '') if treffer else (name, f'Ort „{name}“ steht nicht in der Raumliste')


def _fotos(row: dict, lauf: Lauf) -> tuple[list[Path], list[str]]:
    gefunden, fehlen = [], []
    for name in [n.strip() for n in row.get('fotos', '').split('|') if n.strip()]:
        p = lauf.fotos.get(Path(name).name.lower())
        (gefunden.append(p) if p else fehlen.append(name))
    return gefunden, fehlen


def _verlaufstext(row: dict, kopf: str, datum_unbekannt: bool) -> str:
    teile = [kopf]
    if row.get('quellen'):
        teile.append(f'Quellen: {row["quellen"]}')
    if row.get('hinweis'):
        teile.append(row['hinweis'])
    if datum_unbekannt:
        teile.append('Datum der ursprünglichen Meldung unbekannt.')
    return '\n'.join(teile)


def _hat_spalte(tabelle: str, spalte: str) -> bool:
    return any(r['name'] == spalte for r in get_db().q(f'PRAGMA table_info({tabelle})'))


def _anhaengen(tid: str, fotos: list[Path], at: float, lauf: Lauf) -> None:
    for pfad in fotos:
        mime = mimetypes.guess_type(pfad.name)[0] or 'application/octet-stream'
        store.anhang_speichern(tid, pfad.read_bytes(), pfad.name, mime, WER, at=at)
        lauf.zahlen['fotos'] += 1


# ---------- Eine Zeile ----------
def zeile_uebernehmen(row: dict, lauf: Lauf) -> dict:
    nr = row.get('nr', '').strip()
    if not nr:
        raise ValueError('Nummer (nr) fehlt')
    aktion = AKTIONEN.get(row.get('aktion', '').strip().lower())
    if aktion is None:
        raise ValueError(f'Aktion unbekannt: {row.get("aktion")!r}')
    bericht = {'nr': nr, 'aktion': aktion, 'meldung': '', 'ergebnis': '', 'meldende_person': '', 'hinweise': ''}
    hinweise: list[str] = []
    schluessel = f'listenimport:{lauf.kennung}:{nr}'
    schon = store.kv_get(schluessel)
    if schon:
        lauf.zahlen['schon_importiert'] += 1
        return {**bericht, 'meldung': schon, 'ergebnis': 'schon importiert'}
    if aktion == 'ueberspringen':
        lauf.zahlen['uebersprungen'] += 1
        return {**bericht, 'ergebnis': 'übersprungen'}
    if row.get('pruefen') and not lauf.mit_pruefhinweis:
        lauf.zahlen['pruefhinweis'] += 1
        return {**bericht, 'ergebnis': 'ausgelassen: Prüfhinweis offen', 'hinweise': row['pruefen']}

    titel = row.get('titel', '').strip()
    beschreibung = row.get('beschreibung', '').strip()
    at = _datum(row.get('datum', ''))
    datum_unbekannt = at is None
    at = at or lauf.jetzt
    fotos, fehlen = _fotos(row, lauf)
    if not lauf.apply:
        lauf.zahlen['fotos'] += len(fotos)
    if fehlen:
        lauf.zahlen['fotos_fehlen'] += len(fehlen)
        hinweise.append('Foto fehlt: ' + ', '.join(fehlen))

    if aktion == 'zuordnen':
        tid = store.echte_id(row.get('meldung', '').strip())
        t = store.meldung(tid) if tid else None
        if not t:
            raise ValueError(f'Meldung {row.get("meldung")!r} nicht gefunden')
        if t['source'] == 'liste':
            # nur an Meldungen anhängen, die es vorher schon gab, nie an eine aus einem Listen-Import
            raise ValueError(f'Meldung {t["id"]} stammt selbst aus einem Listen-Import')
        oeffnen = row.get('wieder_oeffnen', '').lower() in JA and t['status'] == 'erledigt'
        if lauf.apply:
            kopf = f'Aus dem Altbestand ergänzt (Liste Nr. {nr}): {titel}' + (f'\n{beschreibung}' if beschreibung and beschreibung != titel else '')
            store.eintrag(t['id'], 'Meldesystem', 'system', _verlaufstext(row, kopf, False), at=lauf.jetzt)
            _anhaengen(t['id'], fotos, lauf.jetzt, lauf)
            if oeffnen:
                # wie store.wieder_oeffnen, aber ohne Nachfrage-Termin: die Meldenden sind oft externe Firmen.
                # reopened_at (Marke „Wieder geöffnet“) gibt es erst ab Migration m0010_verlauf_buendeln.
                marke = ', reopened_at=?' if _hat_spalte('tickets', 'reopened_at') else ''
                get_db().x("UPDATE tickets SET status=?, next_check=NULL, closed_by=NULL, closed_at=NULL, closed_note='', "
                           f'closed_seen=1, seen_hm=0{marke} WHERE id=?',
                           ('gemeldet' if t['last_hv_action'] else 'neu', *((lauf.jetzt,) if marke else ()), t['id']))
                store.eintrag(t['id'], 'Meldesystem', 'system', 'Meldung beim Altbestand-Import wieder geöffnet.', at=lauf.jetzt)
            store.kv_set(schluessel, t['id'])
        lauf.zahlen['zugeordnet'] += 1
        lauf.zahlen['wieder_geoeffnet'] += int(oeffnen)
        return {**bericht, 'meldung': t['id'], 'ergebnis': ('zugeordnet' if lauf.apply else 'würde zugeordnet')
                + (', wieder geöffnet' if oeffnen else ''), 'hinweise': '; '.join(hinweise)}

    if not titel:
        raise ValueError('Titel fehlt')
    stand = STAENDE.get(row.get('stand', '').strip().lower())
    if not stand:
        raise ValueError(f'Stand unbekannt: {row.get("stand")!r}')
    ort, ort_hinweis = _ort(row.get('ort', ''), lauf)
    if ort_hinweis:
        hinweise.append(ort_hinweis)
    p, warum = melder(row)
    ist_hm = p is None
    nachfrage = stand != 'erledigt' and not ist_hm and lauf.nachfrage_tage is not None
    bericht['meldende_person'] = f'{p["name"] if p else settings.mail_from_name} ({warum})'
    if lauf.apply:
        person = p or _hausmeisterei()
        kontakt = ['matrix'] if person.get('matrix') else ['email']
        kopf = f'Aus dem Altbestand übernommen (Liste Nr. {nr}).'
        t = store.meldung_importieren(
            person, titel, beschreibung, ort, max(1, min(3, _zahl(row.get('dringlichkeit'), 2))), kontakt,
            at=at, status=stand, top=row.get('top', ''), name=person['name'], quelle='liste',
            next_check=lauf.jetzt + (lauf.nachfrage_tage or 0) * TAG if nachfrage else None,
            aktualisiert_am=at, geschlossen_am=at if stand == 'erledigt' else None,
            notiz=_verlaufstext(row, kopf, datum_unbekannt))
        if stand != 'erledigt' and not nachfrage:
            get_db().x('UPDATE tickets SET next_check=NULL WHERE id=?', (t['id'],))
        if row.get('gewaehrleistung', '').lower() in JA:
            get_db().x('UPDATE tickets SET warranty=1 WHERE id=?', (t['id'],))
        _anhaengen(t['id'], fotos, at, lauf)
        store.kv_set(schluessel, t['id'])
        bericht['meldung'] = t['id']
    lauf.zahlen['neu'] += 1
    lauf.zahlen['mit_nachfrage'] += int(nachfrage)
    return {**bericht, 'ergebnis': 'angelegt' if lauf.apply else 'würde angelegt', 'hinweise': '; '.join(hinweise)}


# ---------- Ganze Liste ----------
def _sicherung(pfad: Path) -> Path:
    ordner = pfad.parent / 'backups'
    ordner.mkdir(parents=True, exist_ok=True)
    ziel = ordner / f'{pfad.stem}-listenimport-{time.strftime("%Y%m%d-%H%M%S")}.sqlite3'
    quelle = sqlite3.connect(str(pfad))
    try:
        with sqlite3.connect(str(ziel)) as kopie:
            quelle.backup(kopie)
    finally:
        quelle.close()
    return ziel


def importieren(*, plan: str | Path, fotos: str | Path | None = None, apply: bool = False, kennung: str = 'altbestand',
                mit_pruefhinweis: bool = False, nachfrage_tage: int | None = 14, backup: bool = True,
                report: str | Path | None = None, debug: bool = False) -> dict:
    zeilen = plan_lesen(plan)
    # Zuordnungen zuerst, solange nur die schon vorhandenen Meldungen da sind
    zeilen.sort(key=lambda r: AKTIONEN.get(r.get('aktion', '').strip().lower()) != 'zuordnen')
    get_db()
    lauf = Lauf(kennung=kennung, apply=apply, fotos=fotos_finden(fotos), mit_pruefhinweis=mit_pruefhinweis,
                nachfrage_tage=nachfrage_tage, raeume={r['name'].lower(): r['name'] for r in store.raeume(False)})
    if apply and backup and db_pfad().exists():
        print(f'Sicherung: {_sicherung(db_pfad())}')
    bericht = []
    for row in zeilen:
        try:
            if apply:
                with get_db().tx():
                    ergebnis = zeile_uebernehmen(row, lauf)
            else:
                ergebnis = zeile_uebernehmen(row, lauf)
        except Exception as e:  # noqa: BLE001 - eine fehlerhafte Zeile soll den Rest nicht aufhalten
            if debug:
                traceback.print_exc()
            lauf.zahlen['fehler'] += 1
            ergebnis = {'nr': row.get('nr', ''), 'aktion': row.get('aktion', ''), 'meldung': '', 'ergebnis': 'Fehler',
                        'meldende_person': '', 'hinweise': f'{type(e).__name__}: {e}'}
        bericht.append(ergebnis)
        print(f'{ergebnis["nr"]:>5}  {ergebnis["aktion"]:13s}  {ergebnis["meldung"] or "-":12s}  {ergebnis["ergebnis"]}'
              + (f'  ({ergebnis["hinweise"]})' if ergebnis['hinweise'] else ''))
    if apply and (lauf.zahlen['neu'] or lauf.zahlen['zugeordnet']):
        store.bump()
    pfad = Path(report) if report else Path(plan).with_name(Path(plan).stem + '-bericht.csv')
    with pfad.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['nr', 'aktion', 'meldung', 'ergebnis', 'meldende_person', 'hinweise'], delimiter=';')
        w.writeheader()
        w.writerows(bericht)
    return {**lauf.zahlen, 'zeilen': len(bericht), 'bericht': str(pfad),
            'nachfrage_ab': datetime.fromtimestamp(lauf.jetzt + (nachfrage_tage or 0) * TAG).strftime('%d.%m.%Y')}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog='python -m meldesystem.listenimport',
                                 description='Altbestand aus einer geprüften Liste übernehmen, ohne etwas zu versenden.')
    ap.add_argument('--plan', required=True, help='CSV-Datei mit den Meldungen (Spalten siehe Modulbeschreibung)')
    ap.add_argument('--fotos', default='', help='Ordner mit den Fotos (Unterordner werden durchsucht)')
    ap.add_argument('--apply', action='store_true', help='wirklich schreiben (sonst nur Probelauf)')
    ap.add_argument('--kennung', default='altbestand', help='Name dieses Imports; gleiche Kennung = gleiche Zeilen nur einmal')
    ap.add_argument('--mit-pruefhinweis', action='store_true', help='auch Zeilen mit offenem Prüfhinweis übernehmen')
    ap.add_argument('--nachfrage-tage', type=int, default=14, help='erste Nachfrage an Bewohner*innen nach so vielen Tagen')
    ap.add_argument('--ohne-nachfrage', action='store_true', help='keine Nachfragen für die importierten offenen Meldungen')
    ap.add_argument('--report', default='', help='Bericht als CSV (Vorgabe: <plan>-bericht.csv)')
    ap.add_argument('--no-backup', action='store_true', help='keine Sicherung vor dem Schreiben')
    ap.add_argument('--debug', action='store_true', help='Fehler mit Traceback ausgeben')
    args = ap.parse_args(argv)
    z = importieren(plan=args.plan, fotos=args.fotos or None, apply=args.apply, kennung=args.kennung,
                    mit_pruefhinweis=args.mit_pruefhinweis, nachfrage_tage=None if args.ohne_nachfrage else args.nachfrage_tage,
                    backup=not args.no_backup, report=args.report or None, debug=args.debug)
    print()
    print('Geschrieben:' if args.apply else 'Probelauf (nichts geschrieben):')
    print(f'  Zeilen: {z["zeilen"]}, neu: {z["neu"]}, zugeordnet: {z["zugeordnet"]} (wieder geöffnet: {z["wieder_geoeffnet"]}), '
          f'übersprungen: {z["uebersprungen"]}, mit Prüfhinweis ausgelassen: {z["pruefhinweis"]}, schon importiert: {z["schon_importiert"]}, '
          f'Fehler: {z["fehler"]}')
    print(f'  Fotos: {z["fotos"]} {"angehängt" if args.apply else "gefunden"}, {z["fotos_fehlen"]} nicht gefunden')
    if z['mit_nachfrage']:
        print(f'  {z["mit_nachfrage"]} offene Meldungen bekommen ab {z["nachfrage_ab"]} die Nachfrage „Ist das Problem gelöst?“')
    print(f'  Bericht: {z["bericht"]}')
    return 1 if z['fehler'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
