"""Hintergrundaufgaben: Versand aus der Warteschlange, Nachfragen an MieterInnen, Nachricht über geänderte Dringlichkeit."""
import logging

from . import mailer, matrix, store, texts
from .config import settings
from .db import get_db
from .domain import DRINGLICHKEIT, PRIO_WARTEZEIT, jetzt

log = logging.getLogger('meldesystem.worker')
MAX_VERSUCHE = 5


def _empfaenger_person(dok: dict) -> dict | None:
    if dok.get('recipient_id') and store.person(dok['recipient_id']):
        return store.person(dok['recipient_id'])
    an = str(dok.get('recipient', '')).strip()
    if an.startswith('@'):
        return store.person_nach_matrix(an) or {'id': '', 'name': an, 'matrix': an, 'email': ''}
    if '@' in an and ',' not in an:
        return store.person_nach_email(an) or {'id': '', 'name': an, 'matrix': '', 'email': an}
    return store.person_nach_name(an)


def _wege(dok: dict, p: dict | None) -> list[str]:
    """Kontaktweg: bei der meldenden Person wie in der Meldung gewählt, sonst Matrix vor Email."""
    if dok['kind'] == 'email':
        return ['email']
    if dok['kind'] == 'push':
        return ['matrix']
    if p:
        for tid in dok['tickets']:
            t = store.meldung(tid)
            if t and store.gehoert_zu(t, p.get('id', '')):
                if store.nur_melden(t):  # fest über Matrix, ohne Matrix-Konto per Email
                    return ['matrix'] if p.get('matrix') else ['email']
                return store.kontaktwege(t)
    return ['matrix', 'email']


def versende(dok: dict) -> tuple[str, str]:
    if dok['kind'] == 'email':
        if not settings.smtp_enabled:
            return 'nur_gespeichert', 'SMTP nicht eingerichtet'
        return 'gesendet', 'Email an ' + mailer.dokument_senden(dok, dok['tickets'])
    an = str(dok.get('recipient', '')).strip()
    if an.startswith(('#', '!')):  # Matrix-Kanal einer Gruppe
        if not settings.matrix_enabled:
            return 'nur_gespeichert', 'Matrix nicht eingerichtet'
        b = matrix.bot() or matrix.Matrix()
        b.kanal_nachricht(an, dok['body'])
        return 'gesendet', f'Matrix-Kanal {an}'
    p = _empfaenger_person(dok)
    erledigt, fehler = [], []
    for weg in _wege(dok, p):
        try:
            if weg == 'matrix' and settings.matrix_enabled and p and p.get('matrix'):
                b = matrix.bot() or matrix.Matrix()
                ts = [t for t in map(store.meldung, dok['tickets']) if t]
                b.direktnachricht(p['matrix'], texts.verlinken((f'{dok["subject"]}\n\n' if dok['subject'] else '') + dok['body'], ts))
                erledigt.append('Matrix')
            elif weg == 'email' and settings.smtp_enabled and p and p.get('email'):
                mailer.dokument_senden(dok, dok['tickets'], [p['email']])
                erledigt.append('Email')
        except Exception as e:  # noqa: BLE001
            fehler.append(f'{weg}: {e}')
    if erledigt:
        return 'gesendet', ' und '.join(erledigt)
    if not (settings.smtp_enabled or settings.matrix_enabled):
        return 'nur_gespeichert', 'weder Matrix noch Email eingerichtet'
    return 'fehler', '; '.join(fehler) or f'Kein Kontaktweg für „{dok["recipient"]}“'


def warteschlange_abarbeiten() -> int:
    db = get_db()
    n = 0
    # not_before: Push bei „dringend“ in der Nachtruhe erst an deren Ende
    for r in db.q("SELECT * FROM outbox WHERE status IN ('offen','fehler') AND tries < ? AND (not_before IS NULL OR not_before <= ?) ORDER BY id LIMIT 50",
                  (MAX_VERSUCHE, jetzt())):
        dok = store.dokument(r['document_id'])
        try:
            status, info = versende(dok) if dok else ('fehler', 'Dokument fehlt')
        except Exception as e:  # noqa: BLE001
            status, info = 'fehler', str(e)
            log.exception('Versand %s fehlgeschlagen', r['document_id'])
        with db.tx():
            db.x('UPDATE outbox SET status=?, error=?, tries=tries+1, sent=? WHERE id=?', (status, info, jetzt() if status == 'gesendet' else None, r['id']))
            db.x('UPDATE documents SET delivery_status=?, delivery_info=? WHERE id=?', (status, info, r['document_id']))
        n += 1
    if n:
        store.bump()
    return n


def nachfragen_senden() -> int:
    """Alle 2 Wochen (einstellbar) fragt das System die meldende Person, ob das Problem gelöst ist."""
    db = get_db()
    n = 0
    with db.tx():
        for t in store.meldungen("WHERE status<>'erledigt' AND next_check IS NOT NULL AND next_check<=? AND (check_sent_for IS NULL OR check_sent_for<>next_check) "
                                     "AND COALESCE(contact,'')<>'keine'", (jetzt(),)):
            p = store.melder(t)
            dok = store.dokument_anlegen('nachricht', 'Hausmeisterei', p['name'], f'Ist das Problem gelöst? {t["id"]}: {t["title"]}', texts.nachfrage(t, p['vorname']),
                                         [t['id']], empfaenger_id=t['reporter_id'])
            store.eintrag(t['id'], 'Meldesystem', 'system', f'Nachfrage an {p["vorname"]} gesendet: Ist das Problem gelöst?', dok)
            db.x('UPDATE tickets SET check_sent_for=next_check WHERE id=?', (t['id'],))
            n += 1
        if n:
            store.bump()
    return n


def prio_nachrichten_senden() -> int:
    """2 Minuten nach einer Änderung der Dringlichkeit durch die Hausmeisterei wird die meldende Person informiert."""
    db = get_db()
    n = 0
    with db.tx():
        for t in store.meldungen('WHERE prio_change_at IS NOT NULL AND prio_change_at<=?', (jetzt() - PRIO_WARTEZEIT,)):
            if store.nur_melden(t):  # „Gar nicht, nur melden“: keine Nachricht
                db.x('UPDATE tickets SET prio_change_at=NULL, prio_change_from=NULL WHERE id=?', (t['id'],))
                continue
            p = store.melder(t)
            alt, neu = DRINGLICHKEIT.get(t['prio_change_from'], {}).get('lang', '?'), DRINGLICHKEIT[t['urgency']]['lang']
            dok = store.dokument_anlegen('nachricht', 'Hausmeisterei', p['name'], f'Dringlichkeit geändert: {t["id"]}', texts.prio_geaendert(t, p['vorname'], alt, neu),
                                         [t['id']], empfaenger_id=t['reporter_id'])
            store.eintrag(t['id'], 'Meldesystem', 'system', f'{p["vorname"]} über die geänderte Dringlichkeit informiert.', dok,
                          zu=store.letzter_eintrag(t['id'], 'Dringlichkeit geändert'))
            db.x('UPDATE tickets SET prio_change_at=NULL, prio_change_from=NULL WHERE id=?', (t['id'],))
            n += 1
        if n:
            store.bump()
    return n


def schleife(stop) -> None:
    while not stop.is_set():
        for aufgabe in (prio_nachrichten_senden, nachfragen_senden, warteschlange_abarbeiten):
            try:
                aufgabe()
            except Exception:
                log.exception('%s fehlgeschlagen', aufgabe.__name__)
        stop.wait(settings.scheduler_seconds)
