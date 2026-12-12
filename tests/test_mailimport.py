"""Altbestand-Import: Fäden, Prüfplan, Import ohne Versand, Idempotenz."""
from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formatdate, parsedate_to_datetime
from pathlib import Path

from meldesystem import store, worker
from meldesystem.mailimport import analyze, apply, model


def _p(pid):
    return store.person(pid)


def _mail(*, subject: str, body: str, sender: str, recipient: str, at: float, mid: str,
          refs: list[str] | None = None, attachment: tuple[bytes, str, str] | None = None,
          auto: bool = False) -> EmailMessage:
    msg = EmailMessage()
    msg['From'] = sender
    msg['To'] = recipient
    msg['Subject'] = subject
    msg['Date'] = formatdate(at, localtime=False)
    msg['Message-ID'] = mid
    if refs:
        msg['References'] = ' '.join(refs)
        msg['In-Reply-To'] = refs[-1]
    if auto:
        msg['Auto-Submitted'] = 'auto-generated'
    msg.set_content(body)
    if attachment:
        inhalt, name, mime = attachment
        haupt, _, unter = mime.partition('/')
        msg.add_attachment(inhalt, maintype=haupt, subtype=unter or 'octet-stream', filename=name)
    return msg


def _export(base: Path, mails: list[tuple[EmailMessage, str]]) -> Path:
    export = base / 'export'
    (export / 'eml').mkdir(parents=True)
    zeilen = []
    for i, (msg, folder) in enumerate(mails):
        raw = msg.as_bytes()
        relativ = Path('eml') / folder / f'{i:06d}.eml'
        (export / relativ).parent.mkdir(parents=True, exist_ok=True)
        (export / relativ).write_bytes(raw)
        zeit = parsedate_to_datetime(str(msg['Date'])).timestamp()
        zeilen.append(json.dumps({
            'folder': folder,
            'folder_kind': 'Sent' if folder == 'Sent' else '',
            'uid': i + 1,
            'internaldate': '',
            'date': zeit,
            'flags': [],
            'size': len(raw),
            'sha256': hashlib.sha256(raw).hexdigest(),
            'message_id': str(msg['Message-ID']).strip().lower(),
            'path': str(relativ),
            'duplicate_of': '',
        }, ensure_ascii=False))
    (export / 'manifest.jsonl').write_text('\n'.join(zeilen) + '\n', encoding='utf-8')
    return export


def _analysiere(export: Path, out: Path, app_db: str) -> dict:
    return analyze.analysiere(
        export=export,
        out=out,
        app_db=app_db,
        hv_addresses={'hv@verwaltung.example'},
        mail_from='hausmeisterei@treibhaus.example',
        rooms=['Waschküche'],
    )


def _plan_schreiben(out: Path, thread: str, **felder) -> Path:
    zeile = {
        'action': 'new_ticket',
        'ticket_id': '',
        'thread': thread,
        'title': 'Wasserhahn tropft',
        'room': 'Waschküche',
        'top': '7',
        'urgency': '1',
        'status': 'erledigt',
        'next_check': '',
        'trade': 'Sanitär',
        'note': '',
    }
    zeile.update(felder)
    pfad = out / 'plan.csv'
    with pfad.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(zeile), delimiter=';')
        writer.writeheader()
        writer.writerow(zeile)
    return pfad


def _faden(tmp_path: Path):
    at1 = datetime(2026, 1, 10, 9, 0, tzinfo=timezone.utc).timestamp()
    at2 = datetime(2026, 1, 11, 9, 0, tzinfo=timezone.utc).timestamp()
    at3 = datetime(2026, 1, 12, 9, 0, tzinfo=timezone.utc).timestamp()
    m1 = _mail(subject='Wasserhahn in der Waschküche tropft', body='Der Hahn in der Waschküche tropft seit gestern.',
               sender='Mira Beispiel <mira@example.org>', recipient='hausmeisterei@treibhaus.example', at=at1,
               mid='<m1@example.org>', attachment=(b'BILD', 'foto.jpg', 'image/jpeg'))
    m2 = _mail(subject='Wasserhahn in der Waschküche tropft', body='Wir haben das an die Hausverwaltung gemeldet.',
               sender='hausmeisterei@treibhaus.example', recipient='hv@verwaltung.example', at=at2,
               mid='<m2@treibhaus.example>', refs=['<m1@example.org>'])
    m3 = _mail(subject='AW: Wasserhahn in der Waschküche tropft',
               body='Techniker kommt am Montag. Unsere Vorgangsnummer: HV-1234',
               sender='Hausverwaltung <hv@verwaltung.example>', recipient='hausmeisterei@treibhaus.example',
               at=at3, mid='<m3@verwaltung.example>', refs=['<m1@example.org>'])
    export = _export(tmp_path, [(m1, 'INBOX'), (m2, 'Sent'), (m3, 'INBOX')])
    return export, (at1, at2, at3)


def test_analyse_gruppiert_faden_und_schlaegt_meldung_vor(umgebung, tmp_path):
    export, _zeiten = _faden(tmp_path)
    ergebnis = _analysiere(export, tmp_path / 'plan', umgebung.path)
    assert ergebnis['messages'] == 3
    assert ergebnis['threads'] == 1
    assert ergebnis['proposals']['new_ticket'] == 1

    with (tmp_path / 'plan' / 'import-plan.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f, delimiter=';'))
    assert len(rows) == 1
    assert rows[0]['action'] == 'new_ticket'
    assert rows[0]['room'] == 'Waschküche'
    assert rows[0]['top'] == '7'
    assert 'Wasserhahn' in rows[0]['title']
    assert (tmp_path / 'plan' / 'report.html').is_file()
    assert (tmp_path / 'plan' / 'staging.sqlite3').is_file()


def test_import_legt_abgeschlossene_meldung_ohne_versand_an(umgebung, tmp_path):
    export, (at1, _at2, at3) = _faden(tmp_path)
    plan_dir = tmp_path / 'plan'
    _analysiere(export, plan_dir, umgebung.path)
    with (plan_dir / 'import-plan.csv').open(encoding='utf-8-sig', newline='') as f:
        thread = next(csv.DictReader(f, delimiter=';'))['thread']
    plan = _plan_schreiben(plan_dir, thread)

    ergebnis = apply.apply_plan(export=export, plan=plan, staging=plan_dir / 'staging.sqlite3',
                                apply=True, backup=False)
    assert ergebnis['tickets'] == 1 and ergebnis['documents'] == 3 and ergebnis['inbox'] == 0

    ts = umgebung.q('SELECT * FROM tickets')
    assert len(ts) == 1
    t = ts[0]
    assert t['reporter_id'] == 'mira'
    assert t['status'] == 'erledigt'
    assert t['next_check'] is None
    assert t['created'] == at1
    assert t['updated'] == at3
    assert t['closed_at'] == at3 and t['closed_by'] is None
    assert t['seen_hm'] == 1 and t['hv_reminder_paused'] == 1
    assert t['source'] == 'email'
    assert t['hv_mail_sent'] == 1
    assert t['last_hv_action'] == at3
    assert t['hv_nr'] == 'HV-1234'

    # Nichts darf in die Versand-Warteschlange gelangen.
    assert umgebung.wert('SELECT COUNT(*) FROM outbox') == 0
    assert worker.nachfragen_senden() == 0

    assert umgebung.wert('SELECT COUNT(*) FROM documents') == 3
    assert umgebung.wert('SELECT COUNT(*) FROM mails') == 3
    arten = [r['kind'] for r in umgebung.q('SELECT kind FROM events WHERE ticket_id=? ORDER BY at, id', (t['id'],))]
    assert arten == ['system', 'mieter', 'hm', 'hv']

    anhaenge = store.anhaenge(t['id'])
    assert len(anhaenge) == 1 and anhaenge[0]['name'] == 'foto.jpg'
    assert store.datei_pfad(anhaenge[0]['file_id']).read_bytes() == b'BILD'
    assert umgebung.wert('SELECT COUNT(*) FROM document_attachments') == 1

    # Zweiter Lauf: alles bekannt, nichts wird doppelt angelegt.
    zweiter = apply.apply_plan(export=export, plan=plan, staging=plan_dir / 'staging.sqlite3',
                               apply=True, backup=False)
    assert zweiter['tickets'] == 0 and zweiter['documents'] == 0
    assert umgebung.wert('SELECT COUNT(*) FROM tickets') == 1
    assert umgebung.wert('SELECT COUNT(*) FROM documents') == 3
    assert umgebung.wert('SELECT COUNT(*) FROM events') == 4


def test_attach_an_bestehende_meldung_und_hv_nummer(umgebung, tmp_path):
    t = store.meldung_anlegen(_p('mira'), 'Heizung kalt', ort='Wohnung')
    at = datetime(2026, 2, 3, 8, 0, tzinfo=timezone.utc).timestamp()
    mail = _mail(subject=f'[ {t["id"]} ] Heizung kalt', body='Bitte prüfen. Vorgangsnummer: HV-777',
                 sender='Hausverwaltung <hv@verwaltung.example>', recipient='hausmeisterei@treibhaus.example',
                 at=at, mid='<hv-antwort@verwaltung.example>')
    export = _export(tmp_path, [(mail, 'INBOX')])
    plan_dir = tmp_path / 'plan'
    _analysiere(export, plan_dir, umgebung.path)
    with (plan_dir / 'import-plan.csv').open(encoding='utf-8-sig', newline='') as f:
        row = next(csv.DictReader(f, delimiter=';'))
    assert row['action'] == 'attach'
    assert row['ticket_id'] == t['id']
    plan = _plan_schreiben(plan_dir, row['thread'], action='attach', ticket_id=t['id'])

    ergebnis = apply.apply_plan(export=export, plan=plan, staging=plan_dir / 'staging.sqlite3',
                                apply=True, backup=False)
    assert ergebnis['tickets'] == 0 and ergebnis['documents'] == 1
    assert umgebung.wert('SELECT COUNT(*) FROM tickets') == 1
    neu = store.meldung(t['id'])
    assert neu['status'] == 'gemeldet'
    assert neu['hv_nr'] == 'HV-777'
    assert neu['last_hv_action'] == at
    assert umgebung.wert('SELECT COUNT(*) FROM outbox') == 0


def test_inbox_und_skip(umgebung, tmp_path):
    at = datetime(2026, 3, 4, 8, 0, tzinfo=timezone.utc).timestamp()
    unbekannt = _mail(subject='Angebot Fensterreinigung', body='Wir bieten...', sender='Gewerbefläche <gewerbe@treibhaus.example>',
                      recipient='hausmeisterei@treibhaus.example', at=at, mid='<angebot@example.net>')
    auto = _mail(subject='Newsletter', body='...', sender='news@example.net',
                 recipient='hausmeisterei@treibhaus.example', at=at + 60, mid='<news@example.net>', auto=True)
    export = _export(tmp_path, [(unbekannt, 'INBOX'), (auto, 'INBOX')])
    plan_dir = tmp_path / 'plan'
    _analysiere(export, plan_dir, umgebung.path)
    with (plan_dir / 'import-plan.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f, delimiter=';'))
    assert sorted(r['action'] for r in rows) == ['inbox', 'skip']
    inbox_thread = next(r['thread'] for r in rows if r['action'] == 'inbox')
    skip_thread = next(r['thread'] for r in rows if r['action'] == 'skip')
    plan = plan_dir / 'plan.csv'
    with plan.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['action', 'ticket_id', 'thread', 'title', 'room', 'top',
                                               'urgency', 'status', 'next_check', 'trade', 'note'], delimiter=';')
        writer.writeheader()
        writer.writerow({'action': 'inbox', 'thread': inbox_thread})
        writer.writerow({'action': 'skip', 'thread': skip_thread})

    ergebnis = apply.apply_plan(export=export, plan=plan, staging=plan_dir / 'staging.sqlite3',
                                apply=True, backup=False)
    assert ergebnis['inbox'] == 1 and ergebnis['tickets'] == 0
    assert umgebung.wert('SELECT COUNT(*) FROM tickets') == 0
    assert umgebung.wert('SELECT COUNT(*) FROM inbox') == 1
    post = store.posteingang()[0]
    assert post['processed'] == 0 and post['from_hv'] == 0 and post['reason'] == 'Altbestand-Import'
    assert umgebung.wert('SELECT COUNT(*) FROM documents') == 1
    assert umgebung.wert('SELECT COUNT(*) FROM outbox') == 0


def test_offener_import_bekommt_keine_sofortige_nachfrage(umgebung, tmp_path):
    export, _zeiten = _faden(tmp_path)
    plan_dir = tmp_path / 'plan'
    _analysiere(export, plan_dir, umgebung.path)
    with (plan_dir / 'import-plan.csv').open(encoding='utf-8-sig', newline='') as f:
        thread = next(csv.DictReader(f, delimiter=';'))['thread']
    plan = _plan_schreiben(plan_dir, thread, status='neu', next_check='')

    apply.apply_plan(export=export, plan=plan, staging=plan_dir / 'staging.sqlite3',
                     apply=True, backup=False)
    t = umgebung.q('SELECT * FROM tickets')[0]
    # Historische HV-Post setzt den Stand auf „gemeldet“; entscheidend ist, dass keine
    # sofortige Nachfrage ausgelöst wird.
    assert t['status'] in ('neu', 'gemeldet')
    assert t['next_check'] is not None and t['next_check'] > t['created']
    assert t['closed_at'] is None
    assert worker.nachfragen_senden() == 0


def test_probelauf_schreibt_keine_daten(umgebung, tmp_path):
    export, _zeiten = _faden(tmp_path)
    plan_dir = tmp_path / 'plan'
    _analysiere(export, plan_dir, umgebung.path)
    with (plan_dir / 'import-plan.csv').open(encoding='utf-8-sig', newline='') as f:
        thread = next(csv.DictReader(f, delimiter=';'))['thread']
    plan = _plan_schreiben(plan_dir, thread)

    ergebnis = apply.apply_plan(export=export, plan=plan, staging=plan_dir / 'staging.sqlite3',
                                apply=False, backup=False)
    assert ergebnis['tickets'] == 1 and ergebnis['documents'] == 3
    assert umgebung.wert('SELECT COUNT(*) FROM tickets') == 0
    assert umgebung.wert('SELECT COUNT(*) FROM documents') == 0
    assert umgebung.wert('SELECT COUNT(*) FROM outbox') == 0


def test_norm_subject_und_datum():
    assert model.norm_subject('AW: [2026-12-042] Heizung kalt') == 'heizung kalt'
    assert model.clean_subject('Re: WG: [TH-2026-0001]  Tür klemmt ') == 'Tür klemmt'
    assert model.norm_subject('') == '(ohne betreff)'
