"""Email: Versand über SMTP, Empfang über IMAP.

Jede Email zu einer Meldung trägt die Ticketnummer im Betreff ([07-2026-052]) und eine eigene Message-ID.
Antworten werden in dieser Reihenfolge einer Meldung zugeordnet:
  1. In-Reply-To/References verweisen auf eine Email, die wir zu einer Meldung kennen
  2. Plus-Adresse hausmeisterei+07-2026-052@… (wenn MAIL_PLUS_ADDRESSING an ist)
  3. Ticketnummer im Betreff
  4. Ticketnummer im Text (nur bei der Hausverwaltung)
Was nicht zugeordnet werden kann, landet im Posteingang der Hausmeisterei und wird dort von Hand zugeordnet."""
import email
import email.policy
import html
import imaplib
import logging
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, getaddresses, make_msgid, parseaddr

from . import store, texts
from .config import settings
from .db import get_db
from .domain import TICKET_RE, hv_nummer, jetzt, vorname

log = logging.getLogger("meldesystem.mail")


def _domain() -> str:
    return settings.mail_from.split("@")[-1] or "localhost"


def plus_adresse(ticket_id: str) -> str:
    lokal, _, domain = settings.mail_from.partition("@")
    return f"{lokal}+{ticket_id}@{domain}"


def empfaenger(an: str) -> list[str]:
    """'a@b.at, Mira Beispiel' -> Email-Adressen; Namen werden über die Personenliste aufgelöst."""
    aus = []
    for teil in re.split(r"[,;]\s*", an or ""):
        teil = teil.strip()
        if not teil:
            continue
        addr = parseaddr(teil)[1] if "@" in teil else ""
        if not addr:
            p = store.person_nach_name(teil)
            addr = (p or {}).get("email", "")
        if addr and addr not in aus:
            aus.append(addr)
    return aus


def baue_email(dok: dict, ticket_ids: list[str], an: list[str]) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((settings.mail_from_name, settings.mail_from))
    msg["To"] = ", ".join(an)
    betreff = dok.get("subject") or "Meldesystem Treibhaus Donaufeld"
    fehlend = [t for t in ticket_ids if t not in betreff]
    if fehlend:
        betreff += f" [{', '.join(fehlend)}]"
    msg["Subject"] = betreff
    msg["Message-ID"] = make_msgid(idstring=(ticket_ids[0] if len(ticket_ids) == 1 else "meldesystem"), domain=_domain())
    msg["Date"] = email.utils.formatdate(localtime=True)
    if settings.mail_plus_addressing and len(ticket_ids) == 1:
        msg["Reply-To"] = plus_adresse(ticket_ids[0])
    # Faden: auf die letzte Email zu dieser Meldung antworten, damit Mailprogramme alles zusammen anzeigen
    frueher = store.message_ids_zu_tickets(ticket_ids)[-10:]
    if frueher:
        msg["In-Reply-To"] = frueher[-1]
        msg["References"] = " ".join(frueher)
    if ticket_ids:
        msg["X-Meldesystem-Tickets"] = ", ".join(ticket_ids)
    msg.set_content(dok.get("body") or "")
    for a in dok.get("anhaenge") or []:
        pfad = store.datei_pfad(a["file_id"])
        if not pfad:
            continue
        haupt, _, unter = (a.get("mime") or "application/octet-stream").partition("/")
        msg.add_attachment(pfad.read_bytes(), maintype=haupt, subtype=unter or "octet-stream", filename=a.get("name") or "datei")
    return msg


def senden(msg: EmailMessage) -> None:
    if not settings.smtp_enabled:
        raise RuntimeError("SMTP ist nicht eingerichtet (SMTP_HOST fehlt)")
    ctx = ssl.create_default_context()
    if settings.smtp_security == "ssl":
        s = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=ctx, timeout=30)
    else:
        s = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30)
        if settings.smtp_security == "starttls":
            s.starttls(context=ctx)
    with s:
        if settings.smtp_user:
            s.login(settings.smtp_user, settings.smtp_password)
        s.send_message(msg)


def dokument_senden(dok: dict, ticket_ids: list[str], an: list[str] | None = None) -> str:
    an = an or empfaenger(dok.get("recipient", ""))
    if not an:
        raise RuntimeError(f"Keine Email-Adresse für „{dok.get('recipient')}“")
    msg = baue_email(dok, ticket_ids, an)
    senden(msg)
    store.mail_merken(msg["Message-ID"], "aus", ticket_ids, dok["id"])
    return ", ".join(an)


# ---------- Empfang ----------
def _text(msg: email.message.EmailMessage) -> str:
    teil = msg.get_body(preferencelist=("plain", "html"))
    if teil is None:
        return ""
    inhalt = teil.get_content()
    if teil.get_content_type() == "text/html":
        inhalt = re.sub(r"(?is)<(script|style).*?</\1>", "", inhalt)
        inhalt = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", inhalt)
        inhalt = html.unescape(re.sub(r"<[^>]+>", "", inhalt))
    return re.sub(r"\n{3,}", "\n\n", inhalt.replace("\r\n", "\n")).strip()


def _anhaenge(msg: email.message.EmailMessage) -> list[tuple[bytes, str, str]]:
    aus = []
    for teil in msg.iter_attachments():
        inhalt = teil.get_payload(decode=True) or b""
        if not inhalt or len(inhalt) > settings.max_upload_mb * 1024 * 1024:
            continue
        aus.append((inhalt, teil.get_filename() or "anhang", teil.get_content_type()))
    return aus


def tickets_finden(msg: email.message.EmailMessage, betreff: str, text: str, von_hv: bool) -> tuple[list[str], str]:
    def vorhanden(ids):
        return [t for t in dict.fromkeys(store.echte_id(i) for i in ids) if t]

    ids = re.findall(r"<[^>]+>", " ".join(str(msg.get(h, "")) for h in ("In-Reply-To", "References")))
    t = vorhanden(store.tickets_zu_message_ids(ids))
    if t:
        return t, "Antwort auf unsere Email"
    lokal = re.escape(settings.mail_from.split("@")[0])
    for h in ("To", "Cc", "Delivered-To", "X-Original-To"):
        for _, addr in getaddresses([str(x) for x in msg.get_all(h, [])]):
            x = re.match(rf"^{lokal}\+(.+)@", addr or "", re.I)
            if x and vorhanden([x.group(1)]):
                return vorhanden([x.group(1)]), "Plus-Adresse"
    t = vorhanden(TICKET_RE.findall(betreff))
    if t:
        return t, "Ticketnummer im Betreff"
    if von_hv:
        t = vorhanden(TICKET_RE.findall(text))
        if t:
            return t, "Ticketnummer im Text"
        # Nur die eigene Ticketnummer der HV genannt: Meldung, bei der sie schon eingetragen ist
        t = store.meldungen_mit_hv_nr(hv_nummer(f"{betreff}\n{store.ohne_zitat(text)}"))
        if t:
            return t, "Ticketnummer der HV"
    return [], ""


def _inbox(dok_id: str, von: str, betreff: str, zeit: float, text: str, message_id: str, hv: bool, tickets: list[str], grund: str) -> None:
    db = get_db()
    iid = "m" + dok_id
    db.x("INSERT INTO inbox(id,document_id,sender,subject,at,body,message_id,from_hv,processed,auto,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
         (iid, dok_id, von, betreff, zeit, text, message_id, int(hv), int(bool(tickets)), int(bool(tickets)), grund))
    for t in tickets:
        db.x("INSERT OR IGNORE INTO inbox_tickets(inbox_id,ticket_id) VALUES(?,?)", (iid, t))


def verarbeite(roh: bytes) -> dict:
    """Eine eingehende Email einordnen. Gibt zurück, was damit passiert ist (für Log und Tests)."""
    msg = email.message_from_bytes(roh, policy=email.policy.default)
    message_id = str(msg.get("Message-ID", "")).strip() or make_msgid(domain="eingang.invalid")
    db = get_db()
    if db.one("SELECT 1 FROM mails WHERE message_id=?", (message_id,)):
        return {"ergebnis": "schon bekannt"}
    name, von = parseaddr(str(msg.get("From", "")))
    von = von.lower()
    if von == settings.mail_from.lower():
        return {"ergebnis": "eigene Email"}
    betreff = str(msg.get("Subject", "")).strip()
    text = _text(msg)
    hv = store.ist_hv_adresse(von)
    absender = store.person_nach_email(von)
    zeit = jetzt()
    try:
        zeit = email.utils.parsedate_to_datetime(str(msg["Date"])).timestamp() if msg["Date"] else zeit
    except (TypeError, ValueError):
        pass
    dateien = _anhaenge(msg)
    with db.tx():
        tickets, grund = tickets_finden(msg, betreff, text, hv)
        dok_id = store.dokument_anlegen("email", formataddr((name, von)) if name else von, settings.mail_from, betreff, text, tickets,
                                        senden=False, eingang=True, message_id=message_id, at=zeit)
        ergebnis: dict = {"tickets": tickets, "grund": grund, "dok": dok_id}
        if dateien and tickets:
            aids = [store.anhang_speichern(tickets[0], *d, name or von)["id"] for d in dateien]
            for aid in aids:
                db.x("INSERT OR IGNORE INTO document_attachments(document_id,attachment_id) VALUES(?,?)", (dok_id, aid))
        if hv:
            zugeordnet = store.hv_antwort_zuordnen(tickets, dok_id, text, zeit, betreff=betreff) if tickets else []
            _inbox(dok_id, von, betreff, zeit, text, message_id, True, zugeordnet, grund)
            ergebnis["ergebnis"] = "HV-Antwort zugeordnet" if zugeordnet else "HV-Email im Posteingang"
        elif tickets:
            for t in tickets:
                m = store.meldung(t)
                art = "mieter" if absender and (store.gehoert_zu(m, absender["id"]) or store.wohnt_mit(m, absender)) else "system"
                store.nachricht_anhaengen(t, (absender or {}).get("name") or name or von, art, f"Email: {betreff}\n{store.ohne_zitat(text)}", dok_id, at=zeit)
            ergebnis["ergebnis"] = "an Meldung angehängt"
        elif absender or not settings.mail_inbound_known_only:
            p = absender or _externe_person(von, name)
            titel = re.sub(r"^((AW|WG|RE|FW|Fwd)\s*:\s*)+", "", betreff, flags=re.I) or "Meldung per Email"
            m = store.meldung_anlegen(p, titel, text, "Sonstiges", 2, ["email"], dateien, quelle="email", at=zeit)
            db.x("UPDATE events SET document_id=? WHERE ticket_id=? AND document_id IS NULL AND parent_id IS NULL", (dok_id, m["id"]))
            db.x("INSERT OR IGNORE INTO document_tickets(document_id,ticket_id) VALUES(?,?)", (dok_id, m["id"]))
            tickets = [m["id"]]
            ergebnis.update(tickets=tickets, ergebnis="neue Meldung")
            b = store.dokument_anlegen("email", settings.mail_from, von, f"Deine Meldung {m['id']}: {m['title']}", texts.bestaetigung_email(m, vorname(p["name"])),
                                       [m["id"]], empfaenger_id=p["id"])
            store.eintrag(m["id"], "Meldesystem", "system", "Eingangsbestätigung per Email gesendet.", b, zu=store.letzter_eintrag(m["id"], "Meldung erstellt"))
        else:
            _inbox(dok_id, von, betreff, zeit, text, message_id, False, [], "unbekannte Absenderin")
            ergebnis["ergebnis"] = "unbekannt, im Posteingang"
        store.mail_merken(message_id, "ein", tickets, dok_id)
        store.bump()
    log.info("Email von %s (%s): %s %s", von, betreff, ergebnis.get("ergebnis"), ", ".join(tickets))
    return ergebnis


def _externe_person(addr: str, name: str) -> dict:
    return store.person(f"mail:{addr}") or store.person_anlegen({"id": f"mail:{addr}", "name": name or addr, "email": addr, "source": "email"})


def imap_abrufen() -> int:
    """Holt ungelesene Emails, ordnet sie zu und markiert sie als gelesen (oder verschiebt sie)."""
    n = 0
    with imaplib.IMAP4_SSL(settings.imap_host, settings.imap_port, ssl_context=ssl.create_default_context()) as imap:
        imap.login(settings.imap_user, settings.imap_password)
        imap.select(settings.imap_folder)
        _, daten = imap.uid("search", None, "UNSEEN")
        for uid in (daten[0] or b"").split():
            _, teile = imap.uid("fetch", uid, "(BODY.PEEK[])")
            roh = next((t[1] for t in teile if isinstance(t, tuple)), None)
            if roh is None:
                continue
            try:
                verarbeite(roh)
            except Exception:  # eine kaputte Email soll den Abruf nicht aufhalten
                log.exception("Email %s konnte nicht verarbeitet werden", uid)
                continue
            imap.uid("store", uid, "+FLAGS", "(\\Seen)")
            if settings.imap_done_folder:
                imap.uid("copy", uid, settings.imap_done_folder)
                imap.uid("store", uid, "+FLAGS", "(\\Deleted)")
            n += 1
        if settings.imap_done_folder:
            imap.expunge()
    return n


def imap_schleife(stop) -> None:
    while not stop.is_set():
        try:
            imap_abrufen()
        except Exception:
            log.exception("IMAP-Abruf fehlgeschlagen")
        stop.wait(settings.imap_poll_seconds)

