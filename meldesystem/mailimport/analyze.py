"""Export analysieren, Gesprächsfäden gruppieren und den Prüfplan schreiben.

Es wird nur in den Ausgabeordner geschrieben (CSV, HTML, staging.sqlite3). Die App-Datenbank
wird höchstens lesend geöffnet; das steht in der Übergabe ausdrücklich so.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

from ..config import settings
from . import model


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument('--export', required=True, help='Ordner aus „export“ (mit manifest.jsonl und eml/)')
    parser.add_argument('--out', required=True, help='Zielordner für Plan, Bericht und staging.sqlite3')
    parser.add_argument('--app-db', default='', help='Kopie der Meldesystem-Datenbank (nur lesend)')
    parser.add_argument('--thread-days', type=int, default=90,
                        help='Betreff-Fallback: höchstens so viele Tage zwischen zwei Mails')
    parser.add_argument('--hv-address', action='append', default=[], help='Adresse der Hausverwaltung (mehrfach)')
    parser.add_argument('--hv-domain', action='append', default=[], help='Domain der Hausverwaltung (mehrfach)')
    parser.add_argument('--rooms', default='', help='Zusätzliche Raumnamen, durch Komma getrennt')
    parser.add_argument('--mail-from', default='', help='Eigene Absenderadresse (Standard aus MAIL_FROM)')


def _env_list(name: str) -> list[str]:
    return [x.strip() for x in os.environ.get(name, '').split(',') if x.strip()]


def _manifest(export: Path) -> list[dict]:
    pfad = export / 'manifest.jsonl'
    if pfad.exists():
        eintraege = []
        for zeile in pfad.read_text(encoding='utf-8').splitlines():
            if zeile.strip():
                try:
                    eintraege.append(json.loads(zeile))
                except json.JSONDecodeError:
                    continue
        return eintraege
    # Notfall: ohne Manifest alle .eml-Dateien im eml/-Ordner nehmen.
    aus = []
    for datei in sorted((export / 'eml').rglob('*.eml')):
        relativ = datei.relative_to(export)
        ordner = datei.parent.name
        aus.append({'folder': ordner, 'folder_kind': ordner, 'path': str(relativ),
                    'size': datei.stat().st_size, 'date': 0, 'sha256': '', 'duplicate_of': ''})
    return aus


def _csv_wert(wert):
    if isinstance(wert, (list, tuple, set)):
        return ', '.join(str(x) for x in wert if x)
    if wert is None:
        return ''
    return wert


def _write_csv(pfad: Path, rows: list[dict], felder: list[str]) -> None:
    with pfad.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=felder, delimiter=';', extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow({feld: _csv_wert(row.get(feld)) for feld in felder})


def _datum(at: float | None, mit_zeit: bool = False) -> str:
    if not at:
        return ''
    return datetime.fromtimestamp(at).strftime('%Y-%m-%d %H:%M' if mit_zeit else '%Y-%m-%d')


def _html(text) -> str:
    import html
    return html.escape(str(text or ''))


def _report(threads: list[dict], messages: list[dict], ziel: Path) -> None:
    nach_thread: dict[str, list[dict]] = {}
    for msg in messages:
        nach_thread.setdefault(msg['thread'], []).append(msg)
    reihenfolge = ['new_ticket', 'attach', 'inbox', 'skip']
    beschriftung = {'new_ticket': 'Neue Meldung', 'attach': 'An bestehende Meldung', 'inbox': 'Posteingang', 'skip': 'Überspringen'}
    zaehler = {x: sum(1 for t in threads if t['proposal'] == x) for x in reihenfolge}

    teile = [
        '<!doctype html><html lang="de"><head><meta charset="utf-8">',
        '<title>Postfach-Altbestand: Prüfbericht</title>',
        '<style>',
        'body{font-family:system-ui,sans-serif;max-width:1200px;margin:2rem auto;padding:0 1rem;color:#222}',
        'h1{font-size:1.5rem}h2{margin-top:2rem;border-bottom:1px solid #ddd;padding-bottom:.3rem}',
        'table{border-collapse:collapse;width:100%;font-size:.9rem}',
        'th,td{border-bottom:1px solid #eee;padding:.4rem;text-align:left;vertical-align:top}',
        'th{background:#f6f6f6;position:sticky;top:0}',
        '.badge{display:inline-block;padding:.1rem .45rem;border-radius:999px;font-size:.8rem;background:#eee}',
        '.new_ticket{background:#ffe0e0}.attach{background:#e0f0ff}.inbox{background:#fff3cd}.skip{background:#eee}',
        'details{margin:.4rem 0}summary{cursor:pointer;color:#45508a}',
        'pre{white-space:pre-wrap;background:#fafafa;border:1px solid #eee;padding:.6rem;font-size:.85rem}',
        '.muted{color:#666;font-size:.85rem}.warn{background:#fff3cd;border:1px solid #f0d58a;padding:.8rem;border-radius:8px}',
        '</style></head><body>',
        '<h1>Postfach-Altbestand: Prüfbericht</h1>',
        '<p class="warn">Diese Datei enthält personenbezogene Daten. Nur lokal öffnen, nicht weitergeben und nach der Prüfung löschen.</p>',
        '<p>Je Zeile ein Gesprächsfaden. Die Spalte <b>Aktion</b> im Plan steuert, was beim Import passiert. '
        'Vorschläge sind nur Vorschläge; bitte vor dem Import prüfen.</p>',
        '<p>' + ' · '.join(f'<b>{beschriftung[x]}</b>: {zaehler[x]}' for x in reihenfolge) + '</p>',
    ]

    for art in reihenfolge:
        gruppe = [t for t in threads if t['proposal'] == art]
        if not gruppe:
            continue
        teile.append(f'<h2>{_html(beschriftung[art])} ({len(gruppe)})</h2>')
        teile.append('<table><tr><th>Zeitraum</th><th>Mails</th><th>Titel / Betreff</th><th>MelderIn</th><th>Beteiligte</th>'
                     '<th>Ticket</th><th>Ort / Top</th><th>Hinweis</th></tr>')
        for thread in gruppe:
            msgs = nach_thread.get(thread['thread'], [])
            teile.append(
                '<tr>'
                f'<td>{_html(_datum(thread["first_at"]))}<br>{_html(_datum(thread["last_at"]))}</td>'
                f'<td>{thread["n"]}</td>'
                f'<td><b>{_html(thread["title"])}</b><br><span class="muted">{_html(thread["subjects"])}</span>'
                f'<details><summary>Mails anzeigen</summary>'
                + ''.join(
                    f'<div><b>{_html(_datum(m["at"], True))} · {_html(m["from_addr"])}</b> '
                    f'<span class="muted">→ {_html(m["to_addrs"])}</span><br>{_html(m["subject"])}'
                    f'<pre>{_html(m["body_preview"])}</pre></div>'
                    for m in msgs)
                + '</details></td>'
                f'<td>{_html(thread["reporter_name"] or thread["reporter"])}</td>'
                f'<td>{_html(thread["participants"])}</td>'
                f'<td>{_html(thread["ticket_id"])}</td>'
                f'<td>{_html(thread["room"])}<br>{_html("Top " + thread["top"] if thread["top"] else "")}</td>'
                f'<td>{_html(thread["note"])}</td>'
                '</tr>')
        teile.append('</table>')

    teile.append('</body></html>')
    (ziel / 'report.html').write_text('\n'.join(teile), encoding='utf-8')


def analysiere(*, export: str | Path, out: str | Path, app_db: str | Path | None = None,
               thread_days: int = 90, hv_addresses: set[str] | None = None,
               hv_domains: set[str] | None = None, rooms: list[str] | None = None,
               mail_from: str = 'hausmeisterei@treibhausdonaufeld.at') -> dict:
    export = Path(export)
    ziel = Path(out)
    ziel.mkdir(parents=True, exist_ok=True)
    if not export.is_dir():
        raise FileNotFoundError(f'Exportordner nicht gefunden: {export}')

    app = model.load_app_db(app_db)
    hat_app_db = bool(app_db and Path(app_db).is_file())
    hv_addresses = {x.strip().lower() for x in (hv_addresses or set()) if x.strip()}
    hv_domains = {x.strip().lower().lstrip('@') for x in (hv_domains or set()) if x.strip()}
    raeume = sorted(set([*(rooms or []), *app.get('rooms', [])]))

    messages: list[dict] = []
    fehler: list[dict] = []
    gesehen: set[str] = set()
    for eintrag in _manifest(export):
        if eintrag.get('duplicate_of'):
            continue
        pfad = export / eintrag.get('path', '')
        try:
            raw = pfad.read_bytes()
        except OSError as e:
            fehler.append({'datei': str(pfad), 'fehler': str(e)})
            continue
        sha = hashlib.sha256(raw).hexdigest()
        if sha in gesehen:
            continue
        gesehen.add(sha)
        try:
            msg = model.parse_eml(
                raw,
                folder=eintrag.get('folder') or pfad.parent.name,
                folder_kind=eintrag.get('folder_kind') or '',
                path=str(pfad.relative_to(export)),
                size=int(eintrag.get('size') or len(raw)),
                mail_from=mail_from,
                hv_addresses=hv_addresses,
                hv_domains=hv_domains,
                persons=app['persons'],
                aliases=app['aliases'],
                mail_tickets=app['mail_tickets'],
                fallback_at=float(eintrag.get('date') or 0),
            )
            messages.append(msg)
        except Exception as e:  # noqa: BLE001 - eine kaputte Mail soll den Rest nicht aufhalten
            fehler.append({'datei': str(pfad), 'fehler': f'{type(e).__name__}: {e}'})

    threads = model.build_threads(
        messages,
        thread_days=thread_days,
        app_tickets=app['tickets'] if hat_app_db else None,
        persons=app['persons'],
        rooms=raeume,
        own_domains={mail_from.split('@')[-1]} if '@' in mail_from else set(),
        hv_domains=hv_domains,
        mail_from=mail_from,
        mail_from_name=settings.mail_from_name,
    )

    staging_pfad = ziel / 'staging.sqlite3'
    con = model.init_staging(staging_pfad)
    try:
        for msg in messages:
            model.save_message(con, msg)
        for thread in threads:
            model.save_thread(con, thread)
        con.commit()
    finally:
        con.close()

    # messages.csv: jede Mail mit Faden und Vorschau
    _write_csv(ziel / 'messages.csv', [
        {
            'thread': m['thread'],
            'at': _datum(m['at'], True),
            'folder': m['folder'],
            'direction': 'gesendet' if m['is_sent'] else 'empfangen',
            'from': f'{m["from_name"]} <{m["from_addr"]}>' if m['from_name'] else m['from_addr'],
            'to': m['to_addrs'],
            'cc': m['cc_addrs'],
            'subject': m['subject'],
            'tickets': ', '.join(m['tickets']),
            'hv_ticket': m.get('hv_ticket') or '',
            'auto': 'ja' if m['is_auto'] or m['is_bounce'] else '',
            'hv': 'ja' if m['has_hv'] else '',
            'member': 'ja' if m['has_member'] else '',
            'attachments': '; '.join(f'{a.get("name") or "anhang"} ({a.get("size", 0)})' for a in m['attachments']),
            'preview': m['body_preview'],
            'path': m['path'],
        }
        for m in sorted(messages, key=lambda x: (x['at'], x['key']))
    ], ['thread', 'at', 'folder', 'direction', 'from', 'to', 'cc', 'subject', 'tickets', 'hv_ticket', 'auto', 'hv',
        'member', 'attachments', 'preview', 'path'])

    _write_csv(ziel / 'threads.csv', [
        {
            'thread': t['thread'],
            'mails': t['n'],
            'first': _datum(t['first_at']),
            'last': _datum(t['last_at']),
            'participants': t['participants'],
            'senders': t['senders'],
            'subjects': t['subjects'],
            'tickets': ', '.join(t['tickets']),
            'proposal': t['proposal'],
            'ticket_id': t['ticket_id'],
            'title': t['title'],
            'room': t['room'],
            'top': t['top'],
            'urgency': t['urgency'],
            'reporter': t['reporter'],
            'reporter_name': t['reporter_name'],
        }
        for t in threads
    ], ['thread', 'mails', 'first', 'last', 'participants', 'senders', 'subjects', 'tickets', 'proposal',
        'ticket_id', 'title', 'room', 'top', 'urgency', 'reporter', 'reporter_name'])

    _write_csv(ziel / 'import-plan.csv', [
        {
            'action': t['proposal'],
            'ticket_id': t['ticket_id'],
            'thread': t['thread'],
            'title': t['title'],
            'room': t['room'],
            'top': t['top'],
            'urgency': t['urgency'],
            'status': t['status'],
            'next_check': '',
            'trade': t['trade'],
            'note': t['note'],
            'reporter': t['reporter'],
            'reporter_name': t['reporter_name'],
            'messages': t['n'],
            'first': _datum(t['first_at']),
            'last': _datum(t['last_at']),
            'senders': t['senders'],
            'subject': t['subjects'].split(' | ')[0] if t['subjects'] else '',
        }
        for t in threads
    ], ['action', 'ticket_id', 'thread', 'title', 'room', 'top', 'urgency', 'status', 'next_check', 'trade',
        'note', 'reporter', 'reporter_name', 'messages', 'first', 'last', 'senders', 'subject'])

    _write_csv(ziel / 'attachments.csv', [
        {
            'thread': m['thread'],
            'at': _datum(m['at'], True),
            'from': m['from_addr'],
            'subject': m['subject'],
            'name': a.get('name') or 'anhang',
            'mime': a.get('mime') or '',
            'size': a.get('size') or 0,
            'too_large': 'ja' if int(a.get('size') or 0) > settings.max_upload_mb * 1024 * 1024 else '',
            'mail': m['path'],
        }
        for m in messages for a in m['attachments']
    ], ['thread', 'at', 'from', 'subject', 'name', 'mime', 'size', 'too_large', 'mail'])

    _write_csv(ziel / 'duplicates.csv', [
        {'folder': e.get('folder', ''), 'path': e.get('path', ''), 'duplicate_of': e.get('duplicate_of', ''),
         'message_id': e.get('message_id', '')}
        for e in _manifest(export) if e.get('duplicate_of')
    ], ['folder', 'path', 'duplicate_of', 'message_id'])

    _write_csv(ziel / 'errors.csv', fehler, ['datei', 'fehler'])

    _report(threads, messages, ziel)

    return {
        'messages': len(messages),
        'threads': len(threads),
        'errors': len(fehler),
        'out': str(ziel),
        'staging': str(staging_pfad),
        'proposals': {x: sum(1 for t in threads if t['proposal'] == x) for x in ('new_ticket', 'attach', 'inbox', 'skip')},
    }


def run(args: argparse.Namespace) -> int:
    hv_addresses = set(args.hv_address)
    hv_addresses.update(_env_list('HV_ADDRESSES'))
    if os.environ.get('HV_EMAIL'):
        hv_addresses.add(os.environ['HV_EMAIL'])
    hv_domains = set(args.hv_domain)
    hv_domains.update(_env_list('HV_DOMAINS'))
    rooms = [x.strip() for x in args.rooms.split(',') if x.strip()]
    mail_from = args.mail_from or os.environ.get('MAIL_FROM') or 'hausmeisterei@treibhausdonaufeld.at'

    ergebnis = analysiere(
        export=args.export,
        out=args.out,
        app_db=args.app_db or None,
        thread_days=args.thread_days,
        hv_addresses=hv_addresses,
        hv_domains=hv_domains,
        rooms=rooms,
        mail_from=mail_from,
    )
    print(f'{ergebnis["messages"]} Email(s), {ergebnis["threads"]} Faden/Fäden, {ergebnis["errors"]} Fehler.')
    print('Vorschläge: ' + ' · '.join(f'{k}: {v}' for k, v in ergebnis['proposals'].items()))
    print(f'Ausgabe: {ergebnis["out"]} (Plan: import-plan.csv, Bericht: report.html, Staging: staging.sqlite3)')
    return 0
