"""Geprüften Importplan in die Meldesystem-Datenbank übernehmen.

Wichtig: Hier wird nichts versendet. Es entstehen keine outbox-Einträge, keine Matrix-
Nachrichten und keine Push-Nachrichten. Historische Meldungen sind standardmäßig
abgeschlossen und haben keinen Nachfrage-Termin.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import mimetypes
import re
import sqlite3
import time
import traceback
from datetime import datetime
from email import message_from_bytes, policy
from email.utils import formataddr, parseaddr
from pathlib import Path

from .. import store
from ..config import settings
from ..db import db_pfad, get_db
from ..domain import HVNR_RE, STATUS, jetzt
from . import model

AKTIONEN = {
    '': 'skip',
    'skip': 'skip',
    'ignorieren': 'skip',
    'inbox': 'inbox',
    'posteingang': 'inbox',
    'attach': 'attach',
    'zuordnen': 'attach',
    'anhang': 'attach',
    'new_ticket': 'new_ticket',
    'neu': 'new_ticket',
    'meldung': 'new_ticket',
}


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument('--export', required=True, help='Exportordner mit eml/ und manifest.jsonl')
    parser.add_argument('--plan', required=True, help='Geprüfte import-plan.csv')
    parser.add_argument('--staging', default='', help='Standard: staging.sqlite3 neben dem Plan')
    parser.add_argument('--apply', action='store_true', help='Wirklich schreiben (ohne: nur prüfen)')
    parser.add_argument('--limit', type=int, default=0, help='Höchstens so viele Fäden verarbeiten (Test)')
    parser.add_argument('--only', default='', help='Nur diese Aktionen, z. B. new_ticket,attach')
    parser.add_argument('--no-backup', action='store_true', help='Keine Sicherung vor dem Schreiben')
    parser.add_argument('--report', default='', help='Ziel der import-report.csv')
    parser.add_argument('--debug', action='store_true', help='Vollständigen Traceback bei Fehlern zeigen')


def _aktion(value: str) -> str:
    wert = (value or '').strip().lower()
    return AKTIONEN.get(wert, wert)


def _plan_lesen(pfad: Path) -> list[dict]:
    text = pfad.read_text(encoding='utf-8-sig')
    erste = next((z for z in text.splitlines() if z.strip()), '')
    trenner = ';' if erste.count(';') >= erste.count(',') else ','
    rows = []
    for row in csv.DictReader(io.StringIO(text), delimiter=trenner):
        daten = {(k or '').strip().lower(): (v.strip() if isinstance(v, str) else '') for k, v in row.items()}
        if not daten.get('thread'):
            continue
        daten['_action'] = _aktion(daten.get('action', ''))
        rows.append(daten)
    return rows


def _staging(pfad: Path) -> sqlite3.Connection:
    con = sqlite3.connect(str(pfad))
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA query_only=ON')
    return con


def _backup(pfad: Path) -> Path:
    ordner = pfad.parent / 'backups'
    ordner.mkdir(parents=True, exist_ok=True)
    ziel = ordner / f'{pfad.stem}-mailimport-{time.strftime("%Y%m%d-%H%M%S")}.sqlite3'
    quelle = sqlite3.connect(str(pfad))
    try:
        with sqlite3.connect(str(ziel)) as kopie:
            quelle.backup(kopie)
    finally:
        quelle.close()
    return ziel


def _int(wert, standard: int) -> int:
    try:
        return int(str(wert).strip())
    except (TypeError, ValueError):
        return standard


def _datum(wert: str) -> float | None:
    wert = (wert or '').strip()
    if not wert:
        return None
    for fmt in ('%Y-%m-%d', '%d.%m.%Y', '%Y-%m-%d %H:%M', '%d.%m.%Y %H:%M'):
        try:
            return datetime.strptime(wert, fmt).timestamp()
        except ValueError:
            pass
    raise ValueError(f'Datum nicht lesbar: {wert!r} (erwartet JJJJ-MM-TT)')


def _tickets(wert: str) -> list[str]:
    aus = []
    for teil in re.split(r'[,;]\s*', wert or ''):
        teil = teil.strip()
        if not teil:
            continue
        tid = store.echte_id(teil)
        if not tid:
            tid = get_db().wert('SELECT ticket_id FROM ticket_aliases WHERE lower(old_id)=lower(?)', (teil,))
        if not tid:
            tid = get_db().wert('SELECT id FROM tickets WHERE lower(id)=lower(?)', (teil,))
        if tid and tid not in aus:
            aus.append(tid)
    return aus


def _person(addr: str, name: str) -> dict:
    addr = (addr or '').strip().lower()
    person = store.person_nach_email(addr) if addr else None
    if person:
        return person
    pid = 'mail:' + (addr or 'unbekannt')
    return store.person_anlegen({
        'id': pid,
        'name': name or addr or 'Unbekannt',
        'email': addr,
        'source': 'email',
    })


def _erste(msgs: list[dict]) -> dict:
    inbound = [m for m in msgs if not m['is_sent']]
    kandidaten = [m for m in inbound if not m.get('is_auto')] or inbound
    return next((m for m in kandidaten if (m.get('body') or '').strip()), kandidaten[0] if kandidaten else msgs[0])


def _beschreibung(msg: dict) -> str:
    text = store.ohne_zitat(msg.get('body') or '') or (msg.get('body_preview') or '')
    return (text or '(Kein Textinhalt)')[:8000]


def _ticket_anlegen(row: dict, msgs: list[dict], stats: dict) -> str:
    erster = _erste(msgs)
    melder_msg = next((m for m in msgs if not m['is_sent']), erster)
    reporter_wert = (row.get('reporter') or '').strip()
    if reporter_wert:
        addr = parseaddr(reporter_wert)[1] or reporter_wert
        person = _person(addr, row.get('reporter_name') or '')
        reporter_name = (row.get('reporter_name') or person['name']).strip() or person['name']
    elif melder_msg['is_sent']:
        person = _person(settings.mail_from, settings.mail_from_name)
        reporter_name = settings.mail_from_name
    else:
        person = _person(melder_msg['from_addr'], melder_msg['from_name'])
        reporter_name = melder_msg['from_name'] or person['name']

    status = (row.get('status') or 'erledigt').strip().lower()
    if status not in STATUS:
        status = 'erledigt'
    notiz = (f'Aus dem Postfach-Altbestand importiert: {len(msgs)} Email(s), '
             f'{model.fmt_date(msgs[0]["at"])} bis {model.fmt_date(msgs[-1]["at"])}.')
    if row.get('note'):
        notiz += ' ' + row['note']
    try:
        next_check = _datum(row.get('next_check', ''))
    except ValueError:
        next_check = None

    hv_zeiten = [m['at'] for m in msgs if m['hv_in'] or (m['is_sent'] and m['hv_out'])]
    ticket = store.meldung_importieren(
        person,
        row.get('title') or erster.get('subject') or 'Meldung aus dem Postfach',
        _beschreibung(erster),
        row.get('room') or 'Sonstiges',
        max(1, min(3, _int(row.get('urgency'), 2))),
        ['email'],
        at=msgs[0]['at'],
        aktualisiert_am=msgs[-1]['at'],
        status=status,
        top=row.get('top') or person.get('top') or '',
        name=reporter_name,
        trade=row.get('trade') or '',
        quelle='email',
        hv_mail_sent=any(m['is_sent'] and m['hv_out'] for m in msgs),
        last_hv_action=max(hv_zeiten) if hv_zeiten else None,
        next_check=next_check,
        geschlossen_am=msgs[-1]['at'] if status == 'erledigt' else None,
        notiz=notiz,
    )
    stats['tickets'] += 1
    return ticket['id']


def _dokument(msg: dict, ticket_ids: list[str]) -> str:
    if msg['is_sent']:
        sender = formataddr((settings.mail_from_name, settings.mail_from))
        recipient = msg.get('to_addrs') or ''
    else:
        sender = formataddr((msg.get('from_name'), msg.get('from_addr'))) if msg.get('from_name') else (msg.get('from_addr') or '')
        recipient = msg.get('to_addrs') or settings.mail_from
    return store.dokument_anlegen(
        'email', sender, recipient, msg.get('subject') or '', msg.get('body') or '', ticket_ids,
        eingang=not msg['is_sent'], message_id=msg['message_id'], at=msg['at'], senden=False,
    )


def _wer(msg: dict) -> str:
    if msg['is_sent']:
        return settings.mail_from_name
    return msg.get('from_name') or msg.get('from_addr') or 'Unbekannt'


def _art(msg: dict) -> str:
    if msg['is_sent']:
        return 'hm'
    if msg['hv_in']:
        return 'hv'
    return 'mieter' if msg['has_member'] else 'system'


def _ereignis_text(msg: dict) -> str:
    kurz = store.ohne_zitat(msg.get('body') or '') or (msg.get('body_preview') or '')
    if msg['is_sent']:
        text = f'Email an {msg.get("to_addrs") or "Empfänger"} (Altbestand): {msg.get("subject") or ""}\n{kurz}'
    elif msg['hv_in']:
        text = f'Antwort der Hausverwaltung (Altbestand): {msg.get("subject") or ""}\n{kurz}'
    else:
        text = f'Email (Altbestand): {msg.get("subject") or ""}\n{kurz}'
    return text[:6000]


def _hv_aktualisieren(tid: str, msg: dict) -> None:
    ticket = store.meldung(tid)
    if not ticket:
        return
    felder: dict = {}
    if msg['hv_in']:
        nummer = HVNR_RE.search(store.ohne_zitat(msg.get('body') or ''))
        hv_nr = msg.get('hv_ticket') or (nummer.group(1) if nummer else '')
        if hv_nr and not ticket['hv_nr']:
            felder['hv_nr'] = hv_nr
        felder['last_hv_action'] = max(ticket.get('last_hv_action') or 0, msg['at'])
        felder['hv_mail_sent'] = 1
        if ticket['status'] == 'neu':
            felder['status'] = 'gemeldet'
    elif msg['is_sent'] and msg['hv_out']:
        felder['last_hv_action'] = max(ticket.get('last_hv_action') or 0, msg['at'])
        felder['hv_mail_sent'] = 1
    if felder:
        get_db().x(f'UPDATE tickets SET {",".join(f"{k}=?" for k in felder)} WHERE id=?',
                   [*felder.values(), tid])


def _anhaenge_scannen(msg: dict, export: Path, gesehen: set[str], stats: dict) -> list[tuple[bytes, str, str]]:
    pfad = export / (msg.get('path') or '')
    if not pfad.is_file():
        stats['errors'] += 1
        stats['note'] = (stats.get('note') or '') + f' Maildatei fehlt: {pfad}'
        return []
    try:
        raw = pfad.read_bytes()
        nachricht = message_from_bytes(raw, policy=policy.default)
    except Exception as e:  # noqa: BLE001
        stats['errors'] += 1
        stats['note'] = (stats.get('note') or '') + f' Anhänge nicht lesbar: {type(e).__name__}: {e}'
        return []
    grenze = settings.max_upload_mb * 1024 * 1024
    aus = []
    for teil in nachricht.iter_attachments():
        inhalt = teil.get_payload(decode=True) or b''
        if not inhalt:
            continue
        if len(inhalt) > grenze:
            stats['attachments_skipped'] += 1
            continue
        digest = hashlib.sha256(inhalt).hexdigest()
        if digest in gesehen:
            continue
        gesehen.add(digest)
        name = teil.get_filename() or f'anhang-{len(gesehen)}'
        if '.' not in name:
            name += mimetypes.guess_extension(teil.get_content_type()) or ''
        aus.append((inhalt, name, teil.get_content_type()))
    return aus


def _anhaenge_speichern(anhaenge: list[tuple[bytes, str, str]], doc: str, ticket_ids: list[str | None],
                        msg: dict, wer: str, stats: dict) -> None:
    db = get_db()
    for inhalt, name, mime in anhaenge:
        for tid in ticket_ids or [None]:
            anhang = store.anhang_speichern(tid, inhalt, name, mime, wer, at=msg['at'])
            db.x('INSERT OR IGNORE INTO document_attachments(document_id,attachment_id) VALUES(?,?)', (doc, anhang['id']))
        stats['attachments'] += 1


def _inbox(msg: dict, export: Path, stats: dict) -> None:
    doc = store.dokument_anlegen(
        'email',
        formataddr((msg.get('from_name'), msg.get('from_addr'))) if msg.get('from_name') else (msg.get('from_addr') or ''),
        msg.get('to_addrs') or settings.mail_from,
        msg.get('subject') or '',
        msg.get('body') or '',
        [],
        eingang=not msg['is_sent'],
        message_id=msg['message_id'],
        at=msg['at'],
        senden=False,
    )
    get_db().x(
        'INSERT INTO inbox(id,document_id,sender,subject,at,body,message_id,from_hv,processed,auto,reason) '
        'VALUES(?,?,?,?,?,?,?,?,?,?,?)',
        ('m' + doc, doc, _wer(msg), msg.get('subject') or '', msg['at'], msg.get('body') or '',
         msg['message_id'], int(bool(msg['hv_in'] and not msg['is_sent'])), 0, 0, 'Altbestand-Import'),
    )
    anhaenge = _anhaenge_scannen(msg, export, set(), stats)
    _anhaenge_speichern(anhaenge, doc, [None], msg, _wer(msg), stats)
    store.mail_merken(msg['message_id'], 'aus' if msg['is_sent'] else 'ein', [], doc)
    stats['documents'] += 1
    stats['inbox'] += 1


def _mail_zu_tickets(msg: dict, ticket_ids: list[str], export: Path, stats: dict, gesehen: set[str]) -> None:
    doc = _dokument(msg, ticket_ids)
    for tid in ticket_ids:
        store.eintrag(tid, _wer(msg), _art(msg), _ereignis_text(msg), doc, at=msg['at'], updated=msg['at'])
        _hv_aktualisieren(tid, msg)
    anhaenge = _anhaenge_scannen(msg, export, gesehen, stats)
    _anhaenge_speichern(anhaenge, doc, ticket_ids, msg, _wer(msg), stats)
    store.mail_merken(msg['message_id'], 'aus' if msg['is_sent'] else 'ein', ticket_ids, doc)
    stats['documents'] += 1


def _bekannt(msg: dict):
    return get_db().one('SELECT message_id, direction, document_id FROM mails WHERE lower(message_id)=?',
                         (msg.get('message_id_norm') or (msg.get('message_id') or '').lower(),))


def _tickets_zu_mid(msg: dict) -> list[str]:
    """Ticketzuordnungen aus der App, unabhängig von der Schreibweise der Message-ID."""
    mid = msg.get('message_id_norm') or (msg.get('message_id') or '').lower()
    return [r['ticket_id'] for r in get_db().q(
        'SELECT DISTINCT mt.ticket_id FROM mails m JOIN mail_tickets mt ON mt.message_id=m.message_id '
        'WHERE lower(m.message_id)=?', (mid,))]


def _ledger_tickets(ledger) -> list[str]:
    if not isinstance(ledger, dict):
        return []
    wert = ledger.get('ticket')
    if isinstance(wert, str):
        return [wert] if wert else []
    if isinstance(wert, list):
        return [x for x in wert if isinstance(x, str) and x]
    return []


def _verarbeite(row: dict, con: sqlite3.Connection, export: Path, apply: bool, stats: dict) -> dict:
    thread = row['thread']
    action = row['_action']
    msgs = model.read_messages(con, thread)
    lokal = {'tickets': 0, 'documents': 0, 'attachments': 0, 'attachments_skipped': 0,
             'inbox': 0, 'errors': 0, 'note': ''}
    ergebnis = {
        'thread': thread,
        'action': action or 'skip',
        'ticket': '',
        'messages': len(msgs),
        'new_messages': 0,
        'known_messages': 0,
        'documents': 0,
        'attachments': 0,
        'attachments_skipped': 0,
        'inbox': 0,
        'status': 'ok',
        'note': row.get('note', ''),
    }
    if not msgs:
        ergebnis.update(status='error', note='keine Mails im Staging')
        lokal['errors'] += 1
        return _zusammenfuehren(ergebnis, lokal, stats)
    if action not in ('skip', 'inbox', 'attach', 'new_ticket'):
        ergebnis.update(status='error', note=f'unbekannte Aktion: {action!r}')
        lokal['errors'] += 1
        return _zusammenfuehren(ergebnis, lokal, stats)
    if action == 'skip':
        ergebnis.update(status='skip', note=ergebnis['note'] or 'übersprungen')
        return _zusammenfuehren(ergebnis, lokal, stats)

    if action == 'inbox':
        for msg in msgs:
            if _bekannt(msg):
                ergebnis['known_messages'] += 1
                continue
            if apply:
                _inbox(msg, export, lokal)
            else:
                gesehen: set[str] = set()
                lokal['attachments'] += len(_anhaenge_scannen(msg, export, gesehen, lokal))
                lokal['documents'] += 1
                lokal['inbox'] += 1
            ergebnis['new_messages'] += 1
        ergebnis['inbox'] = ergebnis['new_messages']
        return _zusammenfuehren(ergebnis, lokal, stats)

    ziel_ids = _ledger_tickets(store.kv_get(f'mailimport:{thread}') or {})
    if ziel_ids and not all(store.meldung(t) for t in ziel_ids):
        ziel_ids = []

    # Auch bei „new_ticket“ eine eingetragene Ticketnummer respektieren: lieber anhängen
    # als eine zweite Meldung zum selben Vorgang anlegen.
    if not ziel_ids and row.get('ticket_id'):
        ziel_ids = _tickets(row['ticket_id'])

    if not ziel_ids and action == 'attach':
        ziel_ids = _tickets(row.get('ticket_id', ''))
        if not ziel_ids:
            ergebnis.update(status='error', note='attach ohne gültige ticket_id')
            lokal['errors'] += 1
            return _zusammenfuehren(ergebnis, lokal, stats)

    if not ziel_ids and action == 'new_ticket':
        vorhanden = sorted({t for msg in msgs for t in _tickets_zu_mid(msg)})
        if vorhanden:
            ziel_ids = [vorhanden[0]]
            ergebnis['note'] = (ergebnis['note'] + ' vorhandenes Ticket übernommen').strip()
        elif apply:
            ziel_ids = [_ticket_anlegen(row, msgs, lokal)]
        else:
            ziel_ids = ['(neu)']
            lokal['tickets'] += 1

    ergebnis['ticket'] = ', '.join(ziel_ids)
    if not ziel_ids:
        ergebnis.update(status='error', note='kein Ticket ermittelt')
        lokal['errors'] += 1
        return _zusammenfuehren(ergebnis, lokal, stats)

    gesehen: set[str] = set()
    for msg in msgs:
        bekannt = _bekannt(msg)
        if bekannt:
            ergebnis['known_messages'] += 1
            # Schon als Posteingang importiert und jetzt doch einem Ticket zugeordnet:
            # vorhandenes Dokument weiterverwenden, nichts doppelt anlegen.
            if apply and action in ('attach', 'new_ticket') and not _tickets_zu_mid(msg) and bekannt.get('document_id'):
                for tid in ziel_ids:
                    if tid == '(neu)':
                        continue
                    get_db().x('INSERT OR IGNORE INTO document_tickets(document_id,ticket_id) VALUES(?,?)',
                               (bekannt['document_id'], tid))
                    store.eintrag(tid, _wer(msg), _art(msg), _ereignis_text(msg), bekannt['document_id'],
                                  at=msg['at'], updated=msg['at'])
                    _hv_aktualisieren(tid, msg)
                get_db().x('UPDATE inbox SET processed=1 WHERE lower(message_id)=?',
                           (msg.get('message_id_norm') or msg['message_id'].lower(),))
                store.mail_merken(bekannt.get('message_id') or msg['message_id'], 'aus' if msg['is_sent'] else 'ein',
                                  ziel_ids, bekannt['document_id'])
            continue

        if apply:
            _mail_zu_tickets(msg, ziel_ids, export, lokal, gesehen)
        else:
            lokal['attachments'] += len(_anhaenge_scannen(msg, export, gesehen, lokal))
            lokal['documents'] += 1
        ergebnis['new_messages'] += 1

    if apply and action == 'new_ticket':
        store.kv_set(f'mailimport:{thread}', {
            'ticket': [t for t in ziel_ids if t != '(neu)'],
            'at': jetzt(),
            'plan': row.get('_hash', ''),
            'n': len(msgs),
        })
    return _zusammenfuehren(ergebnis, lokal, stats)


def _zusammenfuehren(ergebnis: dict, lokal: dict, stats: dict) -> dict:
    for feld in ('tickets', 'documents', 'attachments', 'attachments_skipped', 'inbox', 'errors'):
        stats[feld] = stats.get(feld, 0) + lokal.get(feld, 0)
    ergebnis['documents'] = lokal.get('documents', 0)
    ergebnis['attachments'] = lokal.get('attachments', 0)
    ergebnis['attachments_skipped'] = lokal.get('attachments_skipped', 0)
    ergebnis['inbox'] = lokal.get('inbox', 0) if ergebnis.get('inbox', 0) == 0 else ergebnis.get('inbox', 0)
    if lokal.get('note'):
        ergebnis['note'] = (ergebnis.get('note') or '') + lokal['note']
    if lokal.get('errors') and ergebnis.get('status') == 'ok':
        ergebnis['status'] = 'error'
    return ergebnis


def _bericht_schreiben(pfad: Path, zeilen: list[dict]) -> None:
    felder = ['thread', 'action', 'ticket', 'messages', 'new_messages', 'known_messages', 'documents',
              'attachments', 'attachments_skipped', 'inbox', 'status', 'note']
    with pfad.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=felder, delimiter=';', extrasaction='ignore')
        writer.writeheader()
        writer.writerows(zeilen)


def apply_plan(*, export: str | Path, plan: str | Path, staging: str | Path | None = None,
               apply: bool = False, limit: int = 0, only: set[str] | None = None,
               backup: bool = True, report: str | Path | None = None, debug: bool = False) -> dict:
    export = Path(export)
    plan = Path(plan)
    staging_pfad = Path(staging) if staging else plan.parent / 'staging.sqlite3'
    report_pfad = Path(report) if report else plan.parent / 'import-report.csv'
    if not plan.is_file():
        raise FileNotFoundError(f'Plan nicht gefunden: {plan}')
    if not staging_pfad.is_file():
        raise FileNotFoundError(f'Staging-Datenbank nicht gefunden: {staging_pfad}')
    if not export.is_dir():
        raise FileNotFoundError(f'Exportordner nicht gefunden: {export}')

    rows = _plan_lesen(plan)
    nur = {x.strip().lower() for x in (only or set()) if x.strip()}
    con = _staging(staging_pfad)
    get_db()
    if apply and backup and db_pfad().exists():
        sicherung = _backup(db_pfad())
        print(f'Sicherung: {sicherung}')

    stats = {'tickets': 0, 'documents': 0, 'attachments': 0, 'attachments_skipped': 0,
             'inbox': 0, 'known_messages': 0, 'errors': 0, 'threads': 0}
    bericht: list[dict] = []
    verarbeitet = 0
    try:
        for row in rows:
            aktion = row['_action'] or 'skip'
            if nur and aktion not in nur:
                continue
            if limit and verarbeitet >= limit:
                break
            verarbeitet += 1
            row['_hash'] = hashlib.sha256(
                json.dumps({k: v for k, v in row.items() if not k.startswith('_')},
                           sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest()[:16]
            try:
                if apply:
                    with get_db().tx():
                        ergebnis = _verarbeite(row, con, export, apply, stats)
                else:
                    ergebnis = _verarbeite(row, con, export, apply, stats)
            except Exception as e:  # noqa: BLE001 - ein Faden soll den Rest nicht aufhalten
                if debug:
                    traceback.print_exc()
                ergebnis = {
                    'thread': row.get('thread', ''), 'action': aktion, 'ticket': '',
                    'messages': 0, 'new_messages': 0, 'known_messages': 0, 'documents': 0,
                    'attachments': 0, 'attachments_skipped': 0, 'inbox': 0,
                    'status': 'error', 'note': f'{type(e).__name__}: {e}',
                }
                stats['errors'] += 1
            stats['threads'] += 1
            stats['known_messages'] += ergebnis.get('known_messages', 0)
            bericht.append(ergebnis)
            print(f'{ergebnis["thread"]}  {ergebnis["action"]:11s}  {ergebnis["new_messages"]:4d} neu  '
                  f'{ergebnis["known_messages"]:4d} bekannt  {ergebnis["ticket"] or "-"}  {ergebnis["status"]}')
    finally:
        con.close()

    if apply and (stats['tickets'] or stats['documents'] or stats['inbox']):
        store.bump()
    _bericht_schreiben(report_pfad, bericht)
    stats.update(rows=len(bericht), report=str(report_pfad))
    return stats


def run(args: argparse.Namespace) -> int:
    nur = {x.strip().lower() for x in args.only.split(',') if x.strip()}
    ergebnis = apply_plan(
        export=args.export,
        plan=args.plan,
        staging=args.staging or None,
        apply=args.apply,
        limit=args.limit,
        only=nur,
        backup=not args.no_backup,
        report=args.report or None,
        debug=args.debug,
    )
    print()
    print(('Geschrieben' if args.apply else 'Probelauf (nichts geschrieben)') + ':')
    print(f'  Fäden: {ergebnis["threads"]}, neue Tickets: {ergebnis["tickets"]}, Dokumente: {ergebnis["documents"]}, '
          f'Anhänge: {ergebnis["attachments"]} (übersprungen: {ergebnis["attachments_skipped"]}), '
          f'Posteingang: {ergebnis["inbox"]}, bekannte Mails: {ergebnis["known_messages"]}, Fehler: {ergebnis["errors"]}')
    print(f'  Bericht: {ergebnis["report"]}')
    return 1 if ergebnis['errors'] else 0
