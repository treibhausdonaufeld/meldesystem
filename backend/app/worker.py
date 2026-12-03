"""Hintergrundaufgaben: Versand aus der Warteschlange, Nachfragen an MieterInnen, Nachricht über geänderte Dringlichkeit."""
import json
import logging
import time

from . import mailer, matrix, store
from .config import settings
from .db import get_db

log = logging.getLogger("meldesystem.worker")
MAX_VERSUCHE = 5


def _empfaenger_person(dok: dict) -> dict | None:
    if dok.get("anId") and store.person(dok["anId"]):
        return store.person(dok["anId"])
    an = str(dok.get("an", "")).strip()
    if an.startswith("@"):
        return store.person_nach_matrix(an) or {"id": "", "name": an, "matrix": an, "email": ""}
    if "@" in an and "," not in an:
        return store.person_nach_email(an)
    return store.person_nach_name(an)


def _wege(dok: dict, p: dict | None, ticket_ids: list[str]) -> list[str]:
    """Kontaktweg: bei der meldenden Person wie in der Meldung gewählt, sonst Matrix vor Email."""
    if dok.get("art") == "email":
        return ["email"]
    if p:
        for tid in ticket_ids:
            m = get_db().get("tickets", tid)
            if m and store.gehoert_zu(m, p.get("id", "")):
                wege = [k for k in m.get("kontakt", []) if k in ("matrix", "email")]
                if wege:
                    return wege
    return ["matrix", "email"]


def versende(eintrag: dict) -> tuple[str, str]:
    db = get_db()
    dok = db.get("documents", eintrag["doc_id"])
    if not dok:
        return "fehler", "Dokument fehlt"
    tickets = json.loads(eintrag["ticket_ids"] or "[]")
    if dok.get("art") == "email":
        an = mailer.empfaenger(dok.get("an", ""))
        if not settings.smtp_enabled:
            return "nur_gespeichert", "SMTP nicht eingerichtet"
        return "gesendet", "Email an " + mailer.dokument_senden(dok, tickets, an)
    p = _empfaenger_person(dok)
    erledigt, fehler = [], []
    for weg in _wege(dok, p, tickets):
        try:
            if weg == "matrix" and settings.matrix_enabled and p and p.get("matrix"):
                b = matrix.bot() or matrix.Matrix()
                b.direktnachricht(p["matrix"], (f"{dok['betreff']}\n\n" if dok.get("betreff") else "") + dok.get("text", ""))
                erledigt.append("Matrix")
            elif weg == "email" and settings.smtp_enabled and p and p.get("email"):
                mailer.dokument_senden(dok, tickets, [p["email"]])
                erledigt.append("Email")
        except Exception as e:  # noqa: BLE001
            fehler.append(f"{weg}: {e}")
        if erledigt and dok.get("art") == "nachricht" and not p:
            break
    if erledigt:
        return "gesendet", " und ".join(erledigt)
    if not (settings.smtp_enabled or settings.matrix_enabled):
        return "nur_gespeichert", "weder Matrix noch Email eingerichtet"
    return "fehler", "; ".join(fehler) or f"Kein Kontaktweg für „{dok.get('an')}“"


def warteschlange_abarbeiten() -> int:
    db = get_db()
    n = 0
    for r in db.q("SELECT * FROM outbox WHERE status IN ('offen','fehler') AND tries < ? ORDER BY id LIMIT 50", (MAX_VERSUCHE,)):
        try:
            status, info = versende(dict(r))
        except Exception as e:  # noqa: BLE001
            status, info = "fehler", str(e)
            log.exception("Versand %s fehlgeschlagen", r["doc_id"])
        db.x("UPDATE outbox SET status=?, error=?, tries=tries+1, sent=? WHERE id=?",
             (status, info, time.time() if status == "gesendet" else None, r["id"]))
        dok = db.get("documents", r["doc_id"])
        if dok:
            dok["versand"] = {"status": status, "info": info, "zeit": store.now_ms()}
            db.put("documents", dok)
        n += 1
    if n:
        store.bump_version()
    return n


# ---------- Zeitgesteuert (früher im Browser, jetzt auf dem Server) ----------
def nachfragen_senden() -> int:
    """Alle 2 Wochen (einstellbar) fragt das System die meldende Person, ob das Problem gelöst ist."""
    db = get_db()
    n = 0
    jetzt = store.now_ms()
    with db.tx():
        for m in db.all("tickets"):
            if m.get("status") == "erledigt" or not m.get("naechsteAbfrage") or m["naechsteAbfrage"] > jetzt or m.get("abfrageGesendetFuer") == m["naechsteAbfrage"]:
                continue
            p = store.melder(m)
            link = f"{settings.public_url}/#/{m['id']}"
            erstellt = time.strftime("%d.%m.%Y", time.localtime(m["erstellt"] / 1000))
            dok = store.neues_dokument({"art": "nachricht", "von": "Hausmeisterei", "an": p.get("name", ""), "anId": p.get("id"),
                                        "betreff": f"Ist das Problem gelöst? {m['id']}: {m['titel']}",
                                        "text": f"Hallo {store.vorname(p)},\n\nam {erstellt} hast Du uns gemeldet: „{m['titel']}“ (Ticket {m['id']}).\n\nIst das Problem inzwischen gelöst? Sag es uns hier mit einem Klick:\n{link}\n\nLiebe Grüße\nDeine Hausmeisterei"},
                                       [m["id"]])
            store.eintrag(m, "Meldesystem", "system", f"Nachfrage an {store.vorname(p)} gesendet.", dok)
            m["abfrageGesendetFuer"] = m["naechsteAbfrage"]
            db.put("tickets", m)
            n += 1
        if n:
            store.bump_version()
    return n


def prio_nachrichten_senden() -> int:
    """2 Minuten nach einer Änderung der Dringlichkeit durch die Hausmeisterei wird die meldende Person informiert."""
    db = get_db()
    n = 0
    with db.tx():
        for m in db.all("tickets"):
            w = m.get("prioWechsel")
            if not w or store.now_ms() - w.get("zeit", 0) < store.PRIO_WARTEZEIT:
                continue
            p = store.melder(m)
            alt, neu = store.DRINGLICHKEIT_LANG.get(w.get("alt"), "?"), store.DRINGLICHKEIT_LANG.get(m.get("dringlichkeit"), "?")
            dok = store.neues_dokument({"art": "nachricht", "von": "Hausmeisterei", "an": p.get("name", ""), "anId": p.get("id"), "betreff": f"Dringlichkeit geändert: {m['id']}",
                                        "text": f"Hallo {store.vorname(p)},\n\ndie Hausmeisterei hat die Dringlichkeit Deiner Meldung {m['id']} („{m['titel']}“) geändert: von „{alt}“ auf „{neu}“.\n\nWenn Du das anders siehst, schreib uns bitte über die Meldung.\n\nLiebe Grüße\nDeine Hausmeisterei"},
                                       [m["id"]])
            store.eintrag(m, "Meldesystem", "system", f"{store.vorname(p)} über die geänderte Dringlichkeit informiert.", dok)
            m["prioWechsel"] = None
            db.put("tickets", m)
            n += 1
        if n:
            store.bump_version()
    return n


def schleife(stop) -> None:
    while not stop.is_set():
        for aufgabe in (prio_nachrichten_senden, nachfragen_senden, warteschlange_abarbeiten):
            try:
                aufgabe()
            except Exception:
                log.exception("%s fehlgeschlagen", aufgabe.__name__)
        stop.wait(settings.scheduler_seconds)

