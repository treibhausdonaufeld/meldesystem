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

from . import store
from .config import settings
from .db import get_db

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


def _anhang_datei(anhang_id: str) -> dict | None:
    db = get_db()
    for m in db.all("tickets"):
        for a in m.get("anhaenge", []):
            if a.get("id") == anhang_id:
                return a
    return next((a for a in db.kv_get("extraAnhaenge") or [] if a.get("id") == anhang_id), None)


def baue_email(dok: dict, ticket_ids: list[str], an: list[str]) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((settings.mail_from_name, settings.mail_from))
    msg["To"] = ", ".join(an)
    betreff = dok.get("betreff") or "Meldesystem Treibhaus Donaufeld"
    fehlend = [t for t in ticket_ids if t not in betreff]
    if fehlend:
        betreff += f" [{', '.join(fehlend)}]"
    msg["Subject"] = betreff
    msg["Message-ID"] = make_msgid(idstring=(ticket_ids[0] if len(ticket_ids) == 1 else "meldesystem"), domain=_domain())
    msg["Date"] = email.utils.formatdate(localtime=True)
    if settings.mail_plus_addressing and len(ticket_ids) == 1:
        msg["Reply-To"] = plus_adresse(ticket_ids[0])
    # Faden: auf die letzte Email zu dieser Meldung antworten, damit Mailprogramme alles zusammen anzeigen
    frueher = []
    for t in ticket_ids:
        frueher += [r["message_id"] for r in get_db().q("SELECT message_id FROM mails WHERE ticket_ids LIKE ? ORDER BY created", (f'%"{t}"%',))]
    frueher = list(dict.fromkeys(frueher))[-10:]
    if frueher:
        msg["In-Reply-To"] = frueher[-1]
        msg["References"] = " ".join(frueher)
    if ticket_ids:
        msg["X-Meldesystem-Tickets"] = ", ".join(ticket_ids)
    msg.set_content(dok.get("text") or "")
    for aid in dok.get("anhaenge") or []:
        a = _anhang_datei(aid)
        if not a or not a.get("datei"):
            continue
        pfad = settings.data_dir / "files" / a["datei"]
        if not pfad.exists():
            continue
        haupt, _, unter = (a.get("typ") or "application/octet-stream").partition("/")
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
    an = an or empfaenger(dok.get("an", ""))
    if not an:
        raise RuntimeError(f"Keine Email-Adresse für „{dok.get('an')}“")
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


def _anhaenge(msg: email.message.EmailMessage, von: str) -> list[dict]:
    aus = []
    for teil in msg.iter_attachments():
        inhalt = teil.get_payload(decode=True) or b""
        if not inhalt or len(inhalt) > settings.max_upload_mb * 1024 * 1024:
            continue
        name = teil.get_filename() or "anhang"
        typ = teil.get_content_type()
        aus.append(store.anhang_neu(store.datei_speichern(inhalt, name, typ), name, typ, len(inhalt), von))
    return aus


def tickets_finden(msg: email.message.EmailMessage, betreff: str, text: str, von_hv: bool) -> tuple[list[str], str]:
    db = get_db()
    vorhanden = lambda ids: [t for t in dict.fromkeys(ids) if db.get("tickets", t)]  # noqa: E731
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
    t = vorhanden(store.TICKET_RE.findall(betreff))
    if t:
        return t, "Ticketnummer im Betreff"
    if von_hv:
        t = vorhanden(store.TICKET_RE.findall(text))
        if t:
            return t, "Ticketnummer im Text"
    return [], ""


def verarbeite(roh: bytes) -> dict:
    """Eine eingehende Email einordnen. Gibt zurück, was damit passiert ist (für Log und Tests)."""
    msg = email.message_from_bytes(roh, policy=email.policy.default)
    message_id = str(msg.get("Message-ID", "")).strip() or make_msgid(domain="eingang.invalid")
    db = get_db()
    if db.q("SELECT 1 FROM mails WHERE message_id=?", (message_id,)):
        return {"ergebnis": "schon bekannt"}
    name, von = parseaddr(str(msg.get("From", "")))
    von = von.lower()
    if von == settings.mail_from.lower():
        return {"ergebnis": "eigene Email"}
    betreff = str(msg.get("Subject", "")).strip()
    text = _text(msg)
    hv = store.ist_hv_adresse(von)
    absender = store.person_nach_email(von)
    zeit = store.now_ms()
    try:
        zeit = int(email.utils.parsedate_to_datetime(str(msg["Date"])).timestamp() * 1000) if msg["Date"] else zeit
    except (TypeError, ValueError):
        pass
    with db.tx():
        tickets, grund = tickets_finden(msg, betreff, text, hv)
        anh = _anhaenge(msg, name or von)
        dok_id = store.neues_dokument({"art": "email", "zeit": zeit, "von": formataddr((name, von)) if name else von, "an": settings.mail_from,
                                       "betreff": betreff, "text": text, "anhaenge": [a["id"] for a in anh], "eingang": True, "messageId": message_id},
                                      senden=False)
        ergebnis: dict = {"tickets": tickets, "grund": grund, "dok": dok_id}
        if anh and tickets:
            m = db.get("tickets", tickets[0])
            m["anhaenge"] = m.get("anhaenge", []) + anh
            db.put("tickets", m)
        if hv:
            zugeordnet = store.hv_antwort_zuordnen(tickets, dok_id, text, zeit) if tickets else []
            db.put("inbox", {"id": "m" + dok_id, "von": von, "betreff": betreff, "zeit": zeit, "text": text, "messageId": message_id, "dok": dok_id,
                             "verarbeitet": bool(zugeordnet), "tickets": zugeordnet, "auto": bool(zugeordnet), "grund": grund, "hv": True})
            ergebnis["ergebnis"] = "HV-Antwort zugeordnet" if zugeordnet else "HV-Email im Posteingang"
        elif tickets:
            for t in tickets:
                m = db.get("tickets", t)
                art = "mieter" if absender and (store.gehoert_zu(m, absender["id"]) or store.wohnt_mit(m, absender)) else "system"
                store.nachricht_anhaengen(t, (absender or {}).get("name") or name or von, art, f"Email: {betreff}\n{store.ohne_zitat(text)}", dok_id, zeit=zeit)
            ergebnis["ergebnis"] = "an Meldung angehängt"
        elif absender or not settings.mail_inbound_known_only:
            p = absender or _externe_person(von, name)
            titel = re.sub(r"^(AW|WG|RE|FW|Fwd)\s*:\s*", "", betreff, flags=re.I) or "Meldung per Email"
            m = store.meldung_anlegen(p, {"titel": titel, "beschreibung": text, "ort": "Sonstiges", "kontakt": ["email"]},
                                      anh, quelle="email", wer=p["name"])
            m["verlauf"][0]["dok"] = dok_id
            db.put("tickets", m)
            tickets = [m["id"]]
            ergebnis.update(tickets=tickets, ergebnis="neue Meldung")
            bestaetigung = store.neues_dokument({"art": "email", "von": settings.mail_from, "an": von, "betreff": f"Deine Meldung {m['id']}: {m['titel']}",
                                                 "text": f"Hallo {store.vorname(p)},\n\ndanke für Deine Meldung. Sie ist bei der Hausmeisterei angekommen und hat die Nummer {m['id']}.\nDu kannst einfach auf diese Email antworten, um etwas zu ergänzen.\n\nDen Stand siehst Du hier: {settings.public_url}/#/{m['id']}\n\nLiebe Grüße\nDeine Hausmeisterei"},
                                                [m["id"]])
            store.eintrag(m, "Meldesystem", "system", "Eingangsbestätigung per Email gesendet.", bestaetigung)
            db.put("tickets", m)
        else:
            db.put("inbox", {"id": "m" + dok_id, "von": von, "betreff": betreff, "zeit": zeit, "text": text, "messageId": message_id, "dok": dok_id,
                             "verarbeitet": False, "tickets": [], "grund": "unbekannte Absenderin", "hv": False})
            ergebnis["ergebnis"] = "unbekannt, im Posteingang"
        store.mail_merken(message_id, "ein", tickets, dok_id)
        store.bump_version()
    log.info("Email von %s (%s): %s %s", von, betreff, ergebnis.get("ergebnis"), ", ".join(tickets))
    return ergebnis


def _externe_person(addr: str, name: str) -> dict:
    p = {"id": "mail:" + addr, "name": name or addr, "tuer": "", "email": addr, "tel": "", "matrix": "", "hausmeisterei": False, "quelle": "email"}
    get_db().put("persons", p)
    return p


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

