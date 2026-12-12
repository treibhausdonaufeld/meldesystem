"""Nur lesender IMAP-Export: je Email eine .eml-Datei plus manifest.jsonl.

Es werden keine Flags geändert: Das Postfach wird mit EXAMINE geöffnet und die Bodies mit
BODY.PEEK[] geholt. Damit kann der Export parallel zum laufenden IMAP-Abruf der App laufen.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import imaplib
import json
import os
import re
import socket
import ssl
import sys
from datetime import datetime
from email import message_from_bytes, policy
from email.utils import parsedate_to_datetime
from pathlib import Path

SPECIAL = {
    '\\sent': 'Sent',
    '\\drafts': 'Drafts',
    '\\junk': 'Junk',
    '\\trash': 'Trash',
    '\\archive': 'Archive',
    '\\all': 'All',
}
LIST_RE = re.compile(r'^\((?P<flags>[^)]*)\)\s+(?P<delim>"(?:[^"\\]|\\.)*"|NIL)\s+(?P<name>.+)$')


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument('--host', default=os.environ.get('IMAP_HOST'))
    parser.add_argument('--port', type=int, default=int(os.environ.get('IMAP_PORT', '993')))
    parser.add_argument('--user', default=os.environ.get('IMAP_USER'))
    parser.add_argument('--password', default=os.environ.get('IMAP_PASSWORD'),
                        help='Besser IMAP_PASSWORD oder die Rückfrage nutzen; Argumente stehen in ps.')
    parser.add_argument('--folders', default='INBOX,Sent',
                        help='Ordnernamen oder besondere Ordnertypen (INBOX,Sent,Archive,...); * = alle')
    parser.add_argument('--out', default='mail-export')
    parser.add_argument('--batch-size', type=int, default=50)
    parser.add_argument('--limit', type=int, default=0, help='Höchstens so viele Mails je Ordner (Test)')
    parser.add_argument('--list-folders', action='store_true', help='Nur die Ordner anzeigen')
    parser.add_argument('--timeout', type=int, default=120)


def _log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _unquote(value: str) -> str:
    value = value.strip()
    if value.startswith('"') and value.endswith('"'):
        return value[1:-1].replace('\\"', '"').replace('\\\\', '\\')
    return value


def _quote_mailbox(name: str) -> str:
    return '"' + name.replace('\\', '\\\\').replace('"', '\\"') + '"'


def _parse_list_item(item):
    if isinstance(item, tuple):
        meta = item[0].decode('utf-8', 'replace')
        name = item[1].decode('utf-8', 'replace')
        match = LIST_RE.match(meta)
        if not match:
            return None
        return match.group('flags').split(), _unquote(match.group('delim')), name
    text = item.decode('utf-8', 'replace')
    match = LIST_RE.match(text)
    if not match:
        return None
    return match.group('flags').split(), _unquote(match.group('delim')), _unquote(match.group('name'))


def _kind_of(flags: list[str]) -> str | None:
    for flag in flags:
        kind = SPECIAL.get(flag.lower())
        if kind:
            return kind
    return None


def _folder_slug(name: str) -> str:
    slug = re.sub(r'[^A-Za-z0-9._-]+', '_', name).strip('_')
    return slug or 'folder'


def _parse_date(value: str | None) -> float:
    if not value:
        raise ValueError('kein Datum')
    try:
        return parsedate_to_datetime(value).timestamp()
    except (TypeError, ValueError):
        return datetime.strptime(value, '%d-%b-%Y %H:%M:%S %z').timestamp()


def _meta(meta_text: str, pattern: str) -> str | None:
    match = re.search(pattern, meta_text)
    return match.group(1) if match else None


def exportiere(*, host: str, port: int, user: str, password: str, folders: str, out: str | Path,
               batch_size: int = 50, limit: int = 0, list_folders: bool = False,
               timeout: int = 120) -> int:
    socket.setdefaulttimeout(timeout)
    context = ssl.create_default_context()
    imap = imaplib.IMAP4_SSL(host, port, ssl_context=context)
    try:
        imap.login(user, password)
        status, data = imap.list('""', '*')
        if status != 'OK':
            raise RuntimeError(f'LIST fehlgeschlagen: {data!r}')
        ordner = [parsed for item in data if item and (parsed := _parse_list_item(item))]

        if list_folders:
            for flags, _delim, name in ordner:
                print(f'{_kind_of(flags) or "-":10s}\t{name}')
            return 0

        wanted = {x.strip().lower() for x in folders.split(',') if x.strip()}
        ausgewaehlt = []
        for flags, _delim, name in ordner:
            kind = _kind_of(flags)
            if ('*' in wanted or name.lower() in wanted
                    or (kind and kind.lower() in wanted)
                    or (name.upper() == 'INBOX' and 'inbox' in wanted)):
                ausgewaehlt.append((name, kind))
        if not ausgewaehlt:
            _log(f'Kein Ordner passt zu {folders!r}. Vorhanden: '
                 + ', '.join(f'{kind or "-"}:{name}' for _flags, kind, name in ordner))
            return 2

        ziel = Path(out).expanduser()
        (ziel / 'eml').mkdir(parents=True, exist_ok=True)
        manifest_pfad = ziel / 'manifest.jsonl'
        bekannt: dict[str, str] = {}
        if manifest_pfad.exists():
            for zeile in manifest_pfad.read_text(encoding='utf-8').splitlines():
                if not zeile.strip():
                    continue
                try:
                    eintrag = json.loads(zeile)
                except json.JSONDecodeError:
                    continue
                if eintrag.get('sha256') and (ziel / eintrag.get('path', '')).is_file():
                    bekannt[eintrag['sha256']] = eintrag.get('path', '')

        gesamt = geschrieben = doppelt = 0
        with manifest_pfad.open('a', encoding='utf-8') as manifest:
            for name, kind in ausgewaehlt:
                status, data = imap.select(_quote_mailbox(name), readonly=True)
                if status != 'OK':
                    raise RuntimeError(f'EXAMINE {name!r} fehlgeschlagen: {data!r}')
                status, data = imap.uid('SEARCH', None, 'ALL')
                if status != 'OK':
                    raise RuntimeError(f'SEARCH {name!r} fehlgeschlagen: {data!r}')
                uids = (data[0] or b'').split()
                if limit:
                    uids = uids[:limit]
                _log(f'{kind or "-"}: {name}: {len(uids)} Email(s)')

                for start in range(0, len(uids), batch_size):
                    batch = uids[start:start + batch_size]
                    status, data = imap.uid('FETCH', b','.join(batch),
                                            '(UID BODY.PEEK[] INTERNALDATE FLAGS RFC822.SIZE)')
                    if status != 'OK':
                        raise RuntimeError(f'FETCH {name!r} fehlgeschlagen: {data!r}')
                    for item in data:
                        if not isinstance(item, tuple):
                            continue
                        meta_text = item[0].decode('utf-8', 'replace')
                        raw = item[1]
                        uid = _meta(meta_text, r'UID (\d+)') or '0'
                        internal = _meta(meta_text, r'INTERNALDATE "([^"]+)"')
                        flags = (_meta(meta_text, r'FLAGS \(([^)]*)\)') or '').split()
                        size = int(_meta(meta_text, r'RFC822\.SIZE (\d+)') or len(raw))
                        digest = hashlib.sha256(raw).hexdigest()
                        gesamt += 1
                        if digest in bekannt:
                            doppelt += 1
                            continue

                        msg = message_from_bytes(raw, policy=policy.default)
                        message_id = str(msg.get('Message-ID', '')).strip().lower()
                        try:
                            at = _parse_date(internal)
                        except (TypeError, ValueError):
                            try:
                                at = _parse_date(str(msg.get('Date', '')))
                            except (TypeError, ValueError):
                                at = 0.0

                        relativ = Path('eml') / _folder_slug(name) / f'{int(uid):06d}.eml'
                        pfad = ziel / relativ
                        pfad.parent.mkdir(parents=True, exist_ok=True)
                        pfad.write_bytes(raw)
                        bekannt[digest] = str(relativ)
                        manifest.write(json.dumps({
                            'folder': name,
                            'folder_kind': kind or '',
                            'uid': int(uid),
                            'internaldate': internal or '',
                            'date': at,
                            'flags': flags,
                            'size': size,
                            'sha256': digest,
                            'message_id': message_id,
                            'path': str(relativ),
                            'duplicate_of': '',
                        }, ensure_ascii=False) + '\n')
                        manifest.flush()
                        geschrieben += 1

                _log(f'  {geschrieben} geschrieben, {doppelt} doppelt bisher')

        _log(f'Fertig: {gesamt} gelesen, {geschrieben} geschrieben, {doppelt} doppelt. Ziel: {ziel}')
        return 0
    finally:
        try:
            imap.logout()
        except Exception:  # noqa: BLE001
            pass


def run(args: argparse.Namespace) -> int:
    if not args.host or not args.user:
        print('error: --host und --user fehlen (oder IMAP_HOST / IMAP_USER setzen)', file=sys.stderr)
        return 2
    password = args.password or getpass.getpass(f'IMAP-Passwort für {args.user}: ')
    return exportiere(
        host=args.host,
        port=args.port,
        user=args.user,
        password=password,
        folders=args.folders,
        out=args.out,
        batch_size=args.batch_size,
        limit=args.limit,
        list_folders=args.list_folders,
        timeout=args.timeout,
    )
