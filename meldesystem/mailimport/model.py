"""Mails lesen, Gesprächsfäden bilden und die Staging-Datenbank füllen.

Alles hier ist unabhängig von der laufenden App: Die Analyse arbeitet auf dem Export und
optional auf einer Kopie der Meldesystem-Datenbank. Geschrieben wird nur die Staging-Datei
im Ausgabeordner, nie die App-Datenbank.
"""
from __future__ import annotations

import email
import email.policy
import hashlib
import html
import json
import re
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from email.utils import getaddresses, parsedate_to_datetime
from pathlib import Path

from ..domain import TAG

# Neue Nummern (2026-12-052), alte Nummern (07-2026-001) und Nummern mit Präfix (TH-2026-0001).
# Der dritte Teil braucht mindestens drei Ziffern, damit ein Datum wie 2026-12-11 nicht matcht.
TICKET_RE = re.compile(
    r'\b(?:(?:[A-Z]{1,4}-)?(?:\d{4}-\d{2}|\d{2,3}-\d{4})-\d{3,}|[A-Z]{1,4}-\d{4}-\d{3,})\b',
    re.I,
)
HV_TICKET_RE = re.compile(r'Ticket[- ]?Id\s*\[?(\d{4,})\]?', re.I)
PREFIX_RE = re.compile(r'^\s*((re|aw|wg|fwd?|tr)\s*:\s*)+', re.I)
NO_REPLY_RE = re.compile(r'^(mailer-daemon|postmaster|no-?reply|noreply|bounces?|notifications?)@', re.I)
BOUNCE_RE = re.compile(r'(undelivered|returned mail|delivery status|delivery failure|abwesenheit|automatische antwort|automatic reply)', re.I)
URGENT_RE = re.compile(r'(dringend|notfall|sofort|akut|kein wasser|keine heizung|stromausfall|überschwemmt|wasserschaden|überflutet)', re.I)
LOW_RE = re.compile(r'(irgendwann|keine eile|hat zeit|nicht dringend|unwichtig)', re.I)

STAGING_SCHEMA = """
CREATE TABLE messages (
    key TEXT PRIMARY KEY,
    message_id TEXT NOT NULL,
    message_id_norm TEXT NOT NULL DEFAULT '',
    thread TEXT NOT NULL DEFAULT '',
    folder TEXT NOT NULL DEFAULT '',
    folder_kind TEXT NOT NULL DEFAULT '',
    at REAL NOT NULL DEFAULT 0,
    date_text TEXT NOT NULL DEFAULT '',
    from_name TEXT NOT NULL DEFAULT '',
    from_addr TEXT NOT NULL DEFAULT '',
    to_addrs TEXT NOT NULL DEFAULT '',
    cc_addrs TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL DEFAULT '',
    norm_subject TEXT NOT NULL DEFAULT '',
    hv_ticket TEXT NOT NULL DEFAULT '',
    in_reply_to TEXT NOT NULL DEFAULT '[]',
    refs TEXT NOT NULL DEFAULT '[]',
    tickets TEXT NOT NULL DEFAULT '[]',
    is_sent INTEGER NOT NULL DEFAULT 0,
    is_auto INTEGER NOT NULL DEFAULT 0,
    is_bounce INTEGER NOT NULL DEFAULT 0,
    hv_in INTEGER NOT NULL DEFAULT 0,
    hv_out INTEGER NOT NULL DEFAULT 0,
    has_hv INTEGER NOT NULL DEFAULT 0,
    member_in INTEGER NOT NULL DEFAULT 0,
    member_out INTEGER NOT NULL DEFAULT 0,
    has_member INTEGER NOT NULL DEFAULT 0,
    body TEXT NOT NULL DEFAULT '',
    body_preview TEXT NOT NULL DEFAULT '',
    attachments TEXT NOT NULL DEFAULT '[]',
    attachment_count INTEGER NOT NULL DEFAULT 0,
    path TEXT NOT NULL DEFAULT '',
    size INTEGER NOT NULL DEFAULT 0,
    sha256 TEXT NOT NULL DEFAULT ''
);
CREATE INDEX messages_thread ON messages(thread, at);

CREATE TABLE threads (
    thread TEXT PRIMARY KEY,
    n INTEGER NOT NULL DEFAULT 0,
    first_at REAL NOT NULL DEFAULT 0,
    last_at REAL NOT NULL DEFAULT 0,
    senders TEXT NOT NULL DEFAULT '',
    participants TEXT NOT NULL DEFAULT '',
    subjects TEXT NOT NULL DEFAULT '',
    tickets TEXT NOT NULL DEFAULT '[]',
    sent_n INTEGER NOT NULL DEFAULT 0,
    inbound_n INTEGER NOT NULL DEFAULT 0,
    hv_n INTEGER NOT NULL DEFAULT 0,
    member_n INTEGER NOT NULL DEFAULT 0,
    auto_n INTEGER NOT NULL DEFAULT 0,
    attach_n INTEGER NOT NULL DEFAULT 0,
    proposal TEXT NOT NULL DEFAULT '',
    ticket_id TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    room TEXT NOT NULL DEFAULT 'Sonstiges',
    top TEXT NOT NULL DEFAULT '',
    urgency INTEGER NOT NULL DEFAULT 2,
    status TEXT NOT NULL DEFAULT 'erledigt',
    trade TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    reporter TEXT NOT NULL DEFAULT '',
    reporter_name TEXT NOT NULL DEFAULT ''
);
"""


def log(msg: str) -> None:
    print(msg, flush=True)


def uniq(values) -> list:
    """Reihenfolge erhalten, Duplikate und leere Werte entfernen."""
    aus = []
    for value in values:
        if value and value not in aus:
            aus.append(value)
    return aus


def norm_subject(subject: str) -> str:
    """Betreff zum Gruppieren: Antwort-Präfixe und Ticketnummern raus, klein, Leerraum normalisieren."""
    text = PREFIX_RE.sub('', str(subject or ''))
    text = TICKET_RE.sub('', text)
    text = re.sub(r'\s*;?\s*Ticket[- ]?Id\s*\[?\d{4,}\]?', '', text, flags=re.I)
    text = re.sub(r'\[\s*\]', '', text)
    text = re.sub(r'\s+', ' ', text).strip().lower()
    return text or '(ohne betreff)'


def clean_subject(subject: str) -> str:
    """Betreff zum Anzeigen: Präfixe und Ticketklammer entfernen, Schreibweise behalten."""
    text = PREFIX_RE.sub('', str(subject or ''))
    text = TICKET_RE.sub('', text)
    text = re.sub(r'\s*;?\s*Ticket[- ]?Id\s*\[?\d{4,}\]?', '', text, flags=re.I)
    text = re.sub(r'\[\s*\]', '', text)
    text = re.sub(r'\s+', ' ', text).strip(' -–—:;')
    return text or '(ohne Betreff)'


def body_text(msg) -> str:
    teil = msg.get_body(preferencelist=('plain', 'html'))
    if teil is None:
        return ''
    try:
        inhalt = teil.get_content()
    except (KeyError, LookupError, UnicodeDecodeError):
        inhalt = (teil.get_payload(decode=True) or b'').decode(teil.get_content_charset() or 'utf-8', 'replace')
    if teil.get_content_type() == 'text/html':
        inhalt = re.sub(r'(?is)<(script|style).*?</\1>', '', inhalt)
        inhalt = re.sub(r'(?i)<br\s*/?>|</p>|</div>|</li>|</tr>', '\n', inhalt)
        inhalt = html.unescape(re.sub(r'<[^>]+>', '', inhalt))
    inhalt = inhalt.replace('\r\n', '\n').replace('\r', '\n')
    return re.sub(r'\n{3,}', '\n\n', inhalt).strip()


def attachment_info(msg) -> list[dict]:
    aus = []
    for teil in msg.iter_attachments():
        try:
            inhalt = teil.get_payload(decode=True) or b''
        except Exception:  # noqa: BLE001 - kaputte MIME-Teile sollen den Import nicht aufhalten
            continue
        if not inhalt:
            continue
        aus.append({'name': teil.get_filename() or '', 'mime': teil.get_content_type(), 'size': len(inhalt)})
    return aus


def mail_date(msg, fallback: float | None = None) -> float:
    raw = str(msg.get('Date', '')).strip()
    if raw:
        try:
            zeit = parsedate_to_datetime(raw)
            if zeit.tzinfo is None:
                # -0000 bedeutet UTC ohne Zonenangabe; nicht die lokale Zone raten.
                zeit = zeit.replace(tzinfo=timezone.utc)
            return zeit.timestamp()
        except (TypeError, ValueError, OverflowError):
            pass
    return fallback or 0.0


def _adressen(header_values) -> list[tuple[str, str]]:
    return [(name or '', addr or '') for name, addr in getaddresses([str(x) for x in header_values]) if addr]


def _ist_hv(addr: str, hv_addresses: set[str], hv_domains: set[str]) -> bool:
    addr = (addr or '').lower()
    if not addr:
        return False
    return addr in hv_addresses or any(addr.endswith('@' + domain) for domain in hv_domains)


def parse_eml(raw: bytes, *, folder: str, folder_kind: str, path: str, size: int,
              mail_from: str, hv_addresses: set[str] | None = None, hv_domains: set[str] | None = None,
              persons: dict | None = None, aliases: dict | None = None, mail_tickets: dict | None = None,
              fallback_at: float | None = None) -> dict:
    """Eine rohe Email in die Felder zerlegen, die Analyse und Import brauchen."""
    hv_addresses = hv_addresses or set()
    hv_domains = hv_domains or set()
    persons = persons or {}
    aliases = aliases or {}
    mail_tickets = mail_tickets or {}
    mail_from = (mail_from or '').lower()

    sha = hashlib.sha256(raw).hexdigest()
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    text = body_text(msg)
    subject = str(msg.get('Subject', '')).strip()

    von = _adressen(msg.get_all('From', []))
    an = _adressen(msg.get_all('To', []))
    cc = _adressen(msg.get_all('Cc', []))
    from_name, from_addr = von[0] if von else ('', '')
    from_addr = from_addr.lower()
    to_addrs = ', '.join(addr for _name, addr in an)
    cc_addrs = ', '.join(addr for _name, addr in cc)
    recipients = {addr.lower() for _name, addr in [*an, *cc] if addr}

    message_id = str(msg.get('Message-ID', '')).strip()
    if not message_id or message_id == '<>':
        message_id = f'<import-{sha[:24]}@altbestand.invalid>'
    message_id_norm = message_id.lower()

    refs = []
    for header in ('References', 'In-Reply-To'):
        for ref in re.findall(r'<[^>]+>', str(msg.get(header, ''))):
            ref = ref.strip().lower()
            if ref and ref not in refs:
                refs.append(ref)
    in_reply_to = [x.strip().lower() for x in re.findall(r'<[^>]+>', str(msg.get('In-Reply-To', '')))]

    ticket_quellen = [subject, text, str(msg.get('X-Meldesystem-Tickets', ''))]
    aliase_klein = {k.lower(): v for k, v in aliases.items()}
    tickets = []
    for ticket in TICKET_RE.findall('\n'.join(ticket_quellen)):
        ticket = aliases.get(ticket) or aliase_klein.get(ticket.lower()) or ticket
        if ticket not in tickets:
            tickets.append(ticket)
    # Schon bekannte Zuordnungen aus der App (mails/mail_tickets) übernehmen.
    for ticket in mail_tickets.get(message_id_norm, []):
        if ticket not in tickets:
            tickets.append(ticket)
    hv_ticket = next(iter(HV_TICKET_RE.findall('\n'.join(ticket_quellen))), '')

    folder_kind_l = (folder_kind or '').lower()
    gesendet_namen = ('sent', 'gesendet', 'sent items', 'gesendete objekte')
    is_sent = (folder_kind_l in gesendet_namen
               or (not folder_kind_l and (folder or '').lower() in gesendet_namen)
               or (bool(from_addr) and from_addr == mail_from))

    auto_header = str(msg.get('Auto-Submitted', '')).strip().lower()
    is_auto = bool((auto_header and auto_header != 'no')
                   or str(msg.get('Precedence', '')).strip().lower() in ('bulk', 'junk', 'list', 'auto_reply')
                   or msg.get('List-Id') or msg.get('List-Unsubscribe')
                   or msg.get('X-Autoreply') or msg.get('X-Autorespond'))
    is_bounce = bool(NO_REPLY_RE.match(from_addr) or BOUNCE_RE.search(subject))

    hv_in = _ist_hv(from_addr, hv_addresses, hv_domains)
    hv_out = any(_ist_hv(addr, hv_addresses, hv_domains) for addr in recipients)
    member_in = from_addr in persons
    member_out = any(addr in persons for addr in recipients)
    anhaenge = attachment_info(msg)

    # Für den Faden-Fallback: eigene Adresse nicht mitzählen, sonst überlappen alle Fäden.
    people = {addr for addr in ({from_addr} | recipients) if addr and addr != mail_from}

    return {
        'key': sha,
        'sha256': sha,
        'message_id': message_id,
        'message_id_norm': message_id_norm,
        'thread': '',
        'folder': folder,
        'folder_kind': folder_kind,
        'at': mail_date(msg, fallback_at),
        'date_text': str(msg.get('Date', '')).strip(),
        'from_name': from_name,
        'from_addr': from_addr,
        'to_addrs': to_addrs,
        'cc_addrs': cc_addrs,
        'subject': subject,
        'norm_subject': norm_subject(subject),
        'hv_ticket': hv_ticket,
        'in_reply_to': in_reply_to,
        'refs': refs,
        'tickets': tickets,
        'is_sent': int(is_sent),
        'is_auto': int(is_auto),
        'is_bounce': int(is_bounce),
        'hv_in': int(hv_in),
        'hv_out': int(hv_out),
        'has_hv': int(hv_in or hv_out),
        'member_in': int(member_in),
        'member_out': int(member_out),
        'has_member': int(member_in or member_out),
        'body': text,
        'body_preview': re.sub(r'\s+', ' ', text)[:500],
        'attachments': anhaenge,
        'attachment_count': len(anhaenge),
        'path': path,
        'size': size,
        'people': people,
    }


def load_app_db(path: str | Path | None) -> dict:
    """Personen, Tickets, Aliase und bekannte Message-IDs aus einer Kopie der App-Datenbank."""
    leer = {'persons': {}, 'tickets': {}, 'aliases': {}, 'mail_tickets': {}, 'rooms': []}
    if not path:
        return leer
    pfad = Path(path)
    if not pfad.is_file():
        raise FileNotFoundError(f'App-Datenbank nicht gefunden: {pfad}')
    con = sqlite3.connect(str(pfad))
    con.row_factory = sqlite3.Row
    try:
        con.execute('PRAGMA busy_timeout=5000')
        con.execute('PRAGMA query_only=ON')
        try:
            personen = {r['email'].strip().lower(): dict(r) for r in con.execute("SELECT id,name,email,top FROM persons WHERE email<>''")}
        except sqlite3.OperationalError:
            personen = {}
        try:
            tickets = {r['id']: dict(r) for r in con.execute('SELECT id,title,room,top,status FROM tickets')}
        except sqlite3.OperationalError:
            tickets = {}
        try:
            aliase = {r['old_id']: r['ticket_id'] for r in con.execute('SELECT old_id,ticket_id FROM ticket_aliases')}
        except sqlite3.OperationalError:
            aliase = {}
        try:
            mail_tickets: dict[str, list[str]] = defaultdict(list)
            for r in con.execute('SELECT m.message_id, mt.ticket_id FROM mails m JOIN mail_tickets mt ON mt.message_id=m.message_id'):
                mail_tickets[r['message_id'].strip().lower()].append(r['ticket_id'])
            mail_tickets = dict(mail_tickets)
        except sqlite3.OperationalError:
            mail_tickets = {}
        try:
            raeume = [r['name'] for r in con.execute('SELECT name FROM rooms ORDER BY name')]
        except sqlite3.OperationalError:
            raeume = []
        return {'persons': personen, 'tickets': tickets, 'aliases': aliase, 'mail_tickets': mail_tickets, 'rooms': raeume}
    finally:
        con.close()


def _guess_room(text: str, rooms: list[str]) -> str:
    text_l = (text or '').lower()
    for room in sorted({r for r in rooms if r}, key=len, reverse=True):
        if re.search(r'(?<!\w)' + re.escape(room.lower()) + r'(?!\w)', text_l):
            return room
    return 'Sonstiges'


def _guess_top(text: str, first: dict, persons: dict) -> str:
    treffer = re.search(r'\bTop\s*(\d{1,3})\b', text or '', re.I)
    if treffer:
        return treffer.group(1)
    person = persons.get((first.get('from_addr') or '').lower()) if persons else None
    return str(person.get('top') or '') if person else ''


def _guess_urgency(text: str) -> int:
    if URGENT_RE.search(text or ''):
        return 1
    if LOW_RE.search(text or ''):
        return 3
    return 2


def _domain(addr: str) -> str:
    addr = (addr or '').lower()
    return addr.rsplit('@', 1)[-1] if '@' in addr else ''


class _UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def add(self, x: str) -> None:
        self.parent.setdefault(x, x)

    def find(self, x: str) -> str:
        self.add(x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def build_threads(messages: list[dict], *, thread_days: int = 90, app_tickets: dict | None = None,
                  persons: dict | None = None, rooms: list[str] | None = None,
                  own_domains: set[str] | None = None, hv_domains: set[str] | None = None,
                  mail_from: str = '', mail_from_name: str = '') -> list[dict]:
    """Fäden bilden und je Faden einen Vorschlag für den Prüfplan erzeugen."""
    pruefe_tickets = app_tickets is not None
    app_tickets = app_tickets or {}
    persons = persons or {}
    rooms = rooms or []
    own_domains = {x.lower().lstrip('@') for x in (own_domains or set()) if x}
    hv_domains = {x.lower().lstrip('@') for x in (hv_domains or set()) if x}
    mail_from = (mail_from or '').lower()
    uf = _UnionFind()
    mid_zu_key: dict[str, str] = {}
    hv_index: dict[str, str] = {}
    subject_index: dict[str, list[tuple[str, float, set[str], int]]] = defaultdict(list)
    grenze = max(1, int(thread_days)) * TAG

    for msg in sorted(messages, key=lambda m: (m['at'], m['key'])):
        key = msg['key']
        uf.add(key)
        eltern = [mid_zu_key[ref] for ref in msg['refs'] if ref in mid_zu_key]
        if eltern:
            for anderer in eltern[1:]:
                uf.union(eltern[0], anderer)
            uf.union(eltern[0], key)
        else:
            kandidat = None
            for anderer, at, people, kandidat_gesendet in reversed(subject_index.get(msg['norm_subject'], [])):
                if msg['at'] and at and msg['at'] - at > grenze:
                    continue
                if (msg['people'] and people and not (msg['people'] & people)
                        and not (msg['is_sent'] or kandidat_gesendet)):
                    continue
                kandidat = anderer
                break
            if kandidat:
                uf.union(kandidat, key)
        if msg.get('hv_ticket'):
            if msg['hv_ticket'] in hv_index:
                uf.union(hv_index[msg['hv_ticket']], key)
            else:
                hv_index[msg['hv_ticket']] = key
        mid_zu_key[msg['message_id_norm']] = key
        eintraege = subject_index[msg['norm_subject']]
        eintraege.append((key, msg['at'], msg['people'], int(msg['is_sent'])))
        if len(eintraege) > 200:
            del eintraege[:-200]

    gruppen: dict[str, list[dict]] = defaultdict(list)
    for msg in messages:
        gruppen[uf.find(msg['key'])].append(msg)

    threads = []
    for gruppe in gruppen.values():
        gruppe.sort(key=lambda m: (m['at'], m['key']))
        erster = gruppe[0]
        thread = 't' + hashlib.sha1(erster['key'].encode()).hexdigest()[:16]
        for msg in gruppe:
            msg['thread'] = thread

        inbound = [m for m in gruppe if not m['is_sent']]
        kandidaten = [m for m in inbound if not m['is_auto']] or inbound
        first = next((m for m in kandidaten if m['body'].strip()), kandidaten[0] if kandidaten else gruppe[0])
        tickets = uniq(t for m in gruppe for t in m['tickets'])
        vorhanden = [t for t in tickets if t in app_tickets] if pruefe_tickets else tickets
        auto_n = sum(m['is_auto'] or m['is_bounce'] for m in gruppe)
        sent_n = sum(m['is_sent'] for m in gruppe)
        hv_n = sum(m['hv_in'] for m in gruppe)
        member_n = sum(m['member_in'] for m in gruppe)
        attach_n = sum(m['attachment_count'] for m in gruppe)
        externer = any(
            not m['is_sent'] and not m['hv_in'] and _domain(m['from_addr']) not in own_domains
            for m in gruppe
        )

        if auto_n == len(gruppe):
            proposal = 'skip'
            note = 'automatisch/Newsletter'
        elif tickets and vorhanden:
            proposal = 'attach'
            note = 'Ticket vorhanden'
        elif tickets and pruefe_tickets and not vorhanden:
            proposal = 'new_ticket'
            note = 'alte Nummer nicht im System'
        elif not inbound:
            proposal = 'inbox'
            note = 'nur gesendet'
        elif member_n:
            proposal = 'new_ticket'
            note = 'Meldung aus Faden'
        elif hv_n:
            proposal = 'new_ticket'
            note = 'HV-Korrespondenz'
        elif sent_n:
            proposal = 'new_ticket'
            note = 'von uns bearbeitet'
        elif attach_n:
            proposal = 'new_ticket'
            note = 'Anhänge/Mängelliste'
        elif externer:
            proposal = 'new_ticket'
            note = 'externer Absender'
        else:
            proposal = 'inbox'
            note = 'intern, bitte prüfen'

        mitglied = next((m for m in inbound if m['member_in']), None)
        if mitglied:
            reporter, reporter_name = mitglied['from_addr'], mitglied['from_name']
        elif hv_n:
            reporter, reporter_name = mail_from, mail_from_name
        else:
            extern = next((m for m in inbound
                           if not m['hv_in'] and _domain(m['from_addr']) not in own_domains), None)
            if extern:
                reporter, reporter_name = extern['from_addr'], extern['from_name']
            else:
                reporter, reporter_name = mail_from, mail_from_name

        text_all = '\n'.join(f'{m["subject"]}\n{m["body"]}' for m in gruppe)
        titel = clean_subject(first.get('subject') or '')
        if titel == '(ohne Betreff)':
            titel = (first.get('body_preview') or 'Meldung aus dem Postfach')[:100]
        threads.append({
            'thread': thread,
            'n': len(gruppe),
            'first_at': erster['at'],
            'last_at': gruppe[-1]['at'],
            'senders': ' | '.join(uniq((f'{m["from_name"]} <{m["from_addr"]}>' if m['from_name'] else m['from_addr']) for m in gruppe)),
            'participants': ', '.join(sorted({p for m in gruppe for p in m['people']})),
            'subjects': ' | '.join(uniq(clean_subject(m['subject']) for m in gruppe)[:3]),
            'tickets': tickets,
            'sent_n': sent_n,
            'inbound_n': len(inbound),
            'hv_n': hv_n,
            'member_n': member_n,
            'auto_n': auto_n,
            'attach_n': attach_n,
            'proposal': proposal,
            'ticket_id': ','.join(vorhanden) if proposal == 'attach' else '',
            'title': titel,
            'room': _guess_room(text_all, rooms),
            'top': _guess_top(text_all, first, persons),
            'urgency': _guess_urgency(text_all),
            'status': 'erledigt',
            'trade': '',
            'note': note,
            'reporter': reporter,
            'reporter_name': reporter_name,
        })
    threads.sort(key=lambda t: (t['first_at'], t['thread']))
    return threads


def init_staging(path: str | Path) -> sqlite3.Connection:
    pfad = Path(path)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    if pfad.exists():
        pfad.unlink()
    con = sqlite3.connect(str(pfad))
    con.executescript(STAGING_SCHEMA)
    return con


MESSAGE_FELDER = [
    'key', 'message_id', 'message_id_norm', 'thread', 'folder', 'folder_kind', 'at', 'date_text', 'from_name', 'from_addr',
    'to_addrs', 'cc_addrs', 'subject', 'norm_subject', 'hv_ticket', 'in_reply_to', 'refs', 'tickets', 'is_sent',
    'is_auto', 'is_bounce', 'hv_in', 'hv_out', 'has_hv', 'member_in', 'member_out', 'has_member',
    'body', 'body_preview', 'attachments', 'attachment_count', 'path', 'size', 'sha256',
]


def save_message(con: sqlite3.Connection, msg: dict) -> None:
    daten = dict(msg)
    daten['attachments'] = json.dumps(msg.get('attachments') or [], ensure_ascii=False)
    daten['attachment_count'] = len(msg.get('attachments') or [])
    daten['in_reply_to'] = json.dumps(msg.get('in_reply_to') or [], ensure_ascii=False)
    daten['refs'] = json.dumps(msg.get('refs') or [], ensure_ascii=False)
    daten['tickets'] = json.dumps(msg.get('tickets') or [], ensure_ascii=False)
    con.execute(
        f'INSERT OR REPLACE INTO messages({",".join(MESSAGE_FELDER)}) VALUES({",".join("?" * len(MESSAGE_FELDER))})',
        [daten.get(feld, '') for feld in MESSAGE_FELDER],
    )


THREAD_FELDER = [
    'thread', 'n', 'first_at', 'last_at', 'senders', 'participants', 'subjects', 'tickets', 'sent_n',
    'inbound_n', 'hv_n', 'member_n', 'auto_n', 'attach_n', 'proposal', 'ticket_id', 'title', 'room',
    'top', 'urgency', 'status', 'trade', 'note', 'reporter', 'reporter_name',
]


def save_thread(con: sqlite3.Connection, thread: dict) -> None:
    daten = dict(thread)
    daten['tickets'] = json.dumps(thread.get('tickets') or [], ensure_ascii=False)
    con.execute(
        f'INSERT OR REPLACE INTO threads({",".join(THREAD_FELDER)}) VALUES({",".join("?" * len(THREAD_FELDER))})',
        [daten.get(feld, '') for feld in THREAD_FELDER],
    )


def read_messages(con: sqlite3.Connection, thread: str) -> list[dict]:
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute('SELECT * FROM messages WHERE thread=? ORDER BY at, key', (thread,))]
    for row in rows:
        for feld in ('tickets', 'attachments', 'in_reply_to', 'refs'):
            try:
                row[feld] = json.loads(row.get(feld) or '[]')
            except json.JSONDecodeError:
                row[feld] = []
    return rows


def fmt_date(at: float | None) -> str:
    return datetime.fromtimestamp(at).strftime('%Y-%m-%d') if at else ''
