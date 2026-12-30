"""Matrix-Bot: liest den Raum der Hausmeisterei und legt daraus Meldungen an; schickt Nachrichten an Personen und Gruppen.

Ist MATRIX_ROOM nicht gesetzt oder ungültig (Alias unbekannt, kein Beitritt möglich), liest der Bot keinen Raum:
Meldungen entstehen dann nur über die Web-App (und Email); Nachrichten an Personen und Gruppenkanäle gehen weiter.

- Neue Nachricht im Raum (nicht in einem Thread)      -> neue Meldung, der Bot antwortet im Thread mit der Ticketnummer
- Antwort im Thread einer Meldung / Antwort auf den Bot -> wird an diese Meldung angehängt
- Nachricht mit einer bekannten Ticketnummer          -> wird an diese Meldung angehängt
- Bild/Datei ohne Text                                -> hängt an der letzten Meldung derselben Person (5 Minuten), sonst neue Meldung
Nachrichten an Personen (art 'nachricht') gehen als Direktnachricht, Nachrichten an Gruppen in deren Matrix-Kanal."""
import json
import logging
import re
import uuid
from urllib.parse import quote

import httpx

from . import ki, store, texts
from .config import settings
from .db import get_db
from .domain import jetzt

log = logging.getLogger("meldesystem.matrix")
BILD_NACHLAUF = 5 * 60  # Sekunden


def _fehlertext(antwort: httpx.Response) -> str:
    """Fehlertext einer Matrix-Antwort für Logs, ohne Zugangsdaten."""
    try:
        daten = antwort.json()
    except ValueError:
        return (antwort.text or "").strip()[:300] or "ohne Fehlertext"
    if isinstance(daten, dict):
        teile = [str(daten[k]) for k in ("errcode", "error") if daten.get(k)]
        if teile:
            return " – ".join(teile)
    return (antwort.text or "").strip()[:300] or "ohne Fehlertext"


class Matrix:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self.http = client or httpx.Client(base_url=settings.matrix_homeserver, timeout=60,
                                           headers={"Authorization": f"Bearer {settings.matrix_token}"})
        self.ich = ""
        self.raum = ""
        self.beigetreten: dict[str, str] = {}  # Alias -> Raum-ID der Räume, in denen der Bot sicher Mitglied ist

    # ---------- Grundlagen ----------
    def _get(self, pfad: str, **kw) -> dict:
        r = self.http.get(pfad, **kw)
        r.raise_for_status()
        return r.json()

    def _post(self, pfad: str, daten: dict) -> dict:
        r = self.http.post(pfad, json=daten)
        r.raise_for_status()
        return r.json()

    def _put(self, pfad: str, daten: dict) -> dict:
        r = self.http.put(pfad, json=daten)
        r.raise_for_status()
        return r.json()

    def _ist_mitglied(self, raum: str) -> bool:
        try:
            beigetreten = self._get("/_matrix/client/v3/joined_rooms").get("joined_rooms", [])
        except httpx.HTTPError as e:
            log.warning("Matrix: Beitrittsstatus nicht abrufbar: %s", e)
            return False
        return raum in beigetreten

    def beitreten(self, alias: str, stufe: int = logging.WARNING) -> str:
        """Löst einen Raum-Alias (#name:server) auf und tritt bei, falls nötig. Gibt die Raum-ID zurück.
        Wirft httpx.HTTPStatusError, wenn der Alias unbekannt ist oder der Beitritt nicht klappt."""
        if alias in self.beigetreten:
            return self.beigetreten[alias]
        raum = alias
        if raum.startswith("#"):
            try:
                raum = self._get(f"/_matrix/client/v3/directory/room/{quote(raum)}")["room_id"]
            except httpx.HTTPStatusError as e:
                log.log(stufe, "Matrix: Raum-Alias %s konnte nicht aufgelöst werden: HTTP %s (%s)",
                            alias, e.response.status_code, _fehlertext(e.response))
                raise
        if self._ist_mitglied(raum):
            log.info("Matrix: %s ist bereits Mitglied in %s (%s)", self.ich or "Bot", alias, raum)
        else:
            try:
                self._post(f"/_matrix/client/v3/join/{quote(raum)}", {})
            except httpx.HTTPStatusError as e:
                hinweis = " – das Bot-Konto muss in den Raum eingeladen werden" if e.response.status_code == 403 else ""
                log.log(stufe, "Matrix: %s kann dem Raum %s (Raum-ID %s) nicht beitreten: HTTP %s (%s)%s",
                            self.ich or "Bot", alias, raum, e.response.status_code, _fehlertext(e.response), hinweis)
                raise
            log.info("Matrix: %s ist %s (%s) beigetreten", self.ich or "Bot", alias, raum)
        self.beigetreten[alias] = raum
        return raum

    def start(self) -> bool:
        """Anmelden und dem Raum der Hausmeisterei beitreten. False, wenn MATRIX_ROOM fehlt oder ungültig ist:
        dann werden keine Meldungen aus Matrix angelegt, der Versand von Nachrichten geht trotzdem."""
        self.ich = self._get("/_matrix/client/v3/account/whoami")["user_id"]
        alias = settings.matrix_room.strip()
        if not alias:
            log.info("Matrix: MATRIX_ROOM ist nicht gesetzt – Meldungen kommen nur über die Web-App, "
                     "der Bot verschickt nur Nachrichten")
            return False
        if not alias.startswith(("#", "!")) or ":" not in alias:
            log.info("Matrix: MATRIX_ROOM %r ist ungültig (erwartet #name:server oder !id:server) – Meldungen kommen "
                     "nur über die Web-App, der Bot verschickt nur Nachrichten", alias)
            return False
        try:
            self.raum = self.beitreten(alias, logging.INFO)
        except httpx.HTTPStatusError as e:
            if e.response.status_code >= 500:
                raise  # Server gerade nicht erreichbar: später neu versuchen
            log.info("Matrix: Raum %s (MATRIX_ROOM) ist nicht nutzbar – Meldungen kommen nur über die Web-App, "
                     "der Bot verschickt nur Nachrichten", alias)
            return False
        log.info("Matrix: %s liest %s (%s)", self.ich, alias, self.raum)
        return True

    def kanal_nachricht(self, alias: str, text: str) -> str:
        """Nachricht in einen Gruppenkanal (Alias oder Raum-ID); tritt dem Kanal bei Bedarf bei."""
        return self.senden(self.beitreten(alias), text)

    def senden(self, raum: str, text: str, bezug: dict | None = None) -> str:
        inhalt: dict = {"msgtype": "m.text", "body": text}
        if re.search(r"\[[^\]\n]+\]\(https?://", text):  # Markdown-Links klickbar zeigen
            inhalt |= {"format": "org.matrix.custom.html", "formatted_body": texts.markdown_html(text)}
        if bezug:
            inhalt["m.relates_to"] = bezug
        return self._put(f"/_matrix/client/v3/rooms/{quote(raum)}/send/m.room.message/{uuid.uuid4().hex}", inhalt)["event_id"]

    def dm_raum(self, mxid: str) -> str:
        db = get_db()
        r = db.one("SELECT room_id FROM matrix_dm WHERE user_id=?", (mxid,))
        if r:
            return r["room_id"]
        raum = self._post("/_matrix/client/v3/createRoom", {"preset": "trusted_private_chat", "is_direct": True, "invite": [mxid],
                                                              "name": "Hausmeisterei Treibhaus Donaufeld"})["room_id"]
        db.x("INSERT OR REPLACE INTO matrix_dm(user_id,room_id) VALUES(?,?)", (mxid, raum))
        return raum

    def direktnachricht(self, mxid: str, text: str) -> None:
        self.senden(self.dm_raum(mxid), text)

    def anzeigename(self, mxid: str) -> str:
        try:
            return self._get(f"/_matrix/client/v3/profile/{quote(mxid)}/displayname").get("displayname") or mxid
        except httpx.HTTPError:
            return mxid

    def medien(self, mxc: str) -> bytes:
        server, _, mid = mxc.removeprefix("mxc://").partition("/")
        for pfad in (f"/_matrix/client/v1/media/download/{server}/{mid}", f"/_matrix/media/v3/download/{server}/{mid}"):
            r = self.http.get(pfad, follow_redirects=True)
            if r.status_code == 200:
                return r.content
        raise RuntimeError(f"Datei {mxc} nicht ladbar")

    # ---------- Raum lesen ----------
    def sync_schleife(self, stop) -> None:
        filt = json.dumps({"room": {"rooms": [self.raum], "timeline": {"limit": 50}, "state": {"lazy_load_members": True}},
                           "presence": {"types": []}, "account_data": {"types": []}})
        since = store.kv_get("matrix_since")
        if not since:  # beim ersten Start nur den Stand merken, alte Nachrichten nicht als Meldungen anlegen
            since = self._get("/_matrix/client/v3/sync", params={"filter": filt, "timeout": 0})["next_batch"]
            store.kv_set("matrix_since", since)
        while not stop.is_set():
            try:
                antwort = self._get("/_matrix/client/v3/sync", params={"filter": filt, "since": since, "timeout": 30000})
                for ev in antwort.get("rooms", {}).get("join", {}).get(self.raum, {}).get("timeline", {}).get("events", []):
                    try:
                        self.ereignis(ev)
                    except Exception:
                        log.exception("Matrix-Nachricht %s nicht verarbeitet", ev.get("event_id"))
                since = antwort["next_batch"]
                store.kv_set("matrix_since", since)
            except Exception:
                log.exception("Matrix-Sync fehlgeschlagen")
                stop.wait(15)

    def _person(self, mxid: str) -> dict:
        return store.person_nach_matrix(mxid) or store.person(f"mx:{mxid}") or \
            store.person_anlegen({"id": f"mx:{mxid}", "name": self.anzeigename(mxid), "matrix": mxid, "source": "matrix"})

    def _ticket_zu_ereignis(self, event_id: str) -> str | None:
        return get_db().wert("SELECT ticket_id FROM matrix_events WHERE event_id=?", (event_id,))

    def ereignis(self, ev: dict) -> dict | None:
        """Eine Nachricht aus dem Raum verarbeiten. Gibt zurück, was passiert ist (für Tests)."""
        if ev.get("type") != "m.room.message" or ev.get("sender") == self.ich:
            return None
        db = get_db()
        eid = ev["event_id"]
        if db.one("SELECT 1 FROM matrix_events WHERE event_id=?", (eid,)):
            return None
        inhalt = ev.get("content") or {}
        if (inhalt.get("m.relates_to") or {}).get("rel_type") == "m.replace":
            return None  # Bearbeitungen ignorieren
        typ = inhalt.get("msgtype", "m.text")
        text = (inhalt.get("body") or "").strip()
        bezug = inhalt.get("m.relates_to") or {}
        wurzel = bezug.get("event_id") if bezug.get("rel_type") == "m.thread" else None
        antwort_auf = (bezug.get("m.in_reply_to") or {}).get("event_id")
        p = self._person(ev["sender"])
        zeit = ev["origin_server_ts"] / 1000 if ev.get("origin_server_ts") else jetzt()

        anh = []
        if typ in ("m.image", "m.file", "m.video", "m.audio") and inhalt.get("url"):
            info = inhalt.get("info") or {}
            name = inhalt.get("filename") or text or "datei"
            daten = self.medien(inhalt["url"])
            anh = [(daten, name, info.get("mimetype") or "application/octet-stream")]
            text = inhalt.get("filename") and inhalt.get("body") != inhalt.get("filename") and inhalt.get("body") or ""
        text = re.sub(r"^> .*\n?", "", text, flags=re.M).strip()  # Zitat bei Antworten entfernen

        tid = (wurzel and self._ticket_zu_ereignis(wurzel)) or (antwort_auf and self._ticket_zu_ereignis(antwort_auf))
        if not tid and text:
            bekannte = store.ids_im_text(text)
            tid = bekannte[0] if bekannte else None
        if not tid and anh and not text:
            letzte = (store.kv_get("matrix_letzte") or {}).get(ev["sender"])
            if letzte and zeit - letzte["zeit"] < BILD_NACHLAUF:
                tid = letzte["ticket"]

        # Neue Meldung aus freiem Text: die KI schlägt Titel, Ort und Dringlichkeit vor (vor der Transaktion, damit die
        # Datenbank während der Anfrage nicht gesperrt ist). Ohne KI: erste Zeile, Ort aus Schlüsselwörtern, Dringlichkeit 2.
        vorschlag = ki.ausfuehren(ki.meldung_erkennen(text, ki_orte())) if text and not (tid and store.meldung(tid)) and ki.aktiv() else None

        with db.tx():
            m = store.meldung(tid) if tid else None
            if m:
                art = "mieter" if store.gehoert_zu(m, p["id"]) or store.wohnt_mit(m, p) else ("hm" if store.ist_hm(p) else "system")
                n = len(anh)
                store.nachricht_anhaengen(tid, p["name"] + (" (Hausmeisterei)" if art == "hm" else ""), art,
                                          ("Im Matrix-Raum: " + text if text else "") + (f"{chr(10) if text else ''}{n} Datei{'en' if n > 1 else ''} über Matrix angehängt." if n else ""),
                                          None, anh, zeit)
                ergebnis = {"ticket": tid, "neu": False}
            else:
                zeilen = [z for z in text.splitlines() if z.strip()]
                titel = (zeilen[0] if zeilen else "Foto aus dem Matrix-Raum")[:80]
                ort = _ort_erkennen(text)
                stufe = 2
                if vorschlag:
                    titel, ort, stufe = vorschlag["titel"], vorschlag["ort"], vorschlag["dringlichkeit"]
                top = re.search(r"\bTop\s*(\d{1,3})\b", text, re.I)
                m = store.meldung_anlegen(p, titel, text or titel, ort, stufe, ["matrix"], anh, quelle="matrix", top=top.group(1) if top else None, at=zeit)
                tid = m["id"]
                ergebnis = {"ticket": tid, "neu": True}
                store.kv_set("matrix_letzte", {**(store.kv_get("matrix_letzte") or {}), ev["sender"]: {"zeit": zeit, "ticket": tid}})
            db.x("INSERT OR REPLACE INTO matrix_events(event_id,ticket_id) VALUES(?,?)", (eid, tid))
            store.bump()
        if ergebnis["neu"] and settings.matrix_reply:
            try:
                antwort = self.senden(self.raum, "📋 " + texts.bestaetigung_matrix(store.meldung(tid)),
                                      {"rel_type": "m.thread", "event_id": eid, "is_falling_back": True, "m.in_reply_to": {"event_id": eid}})
                db.x("INSERT OR REPLACE INTO matrix_events(event_id,ticket_id) VALUES(?,?)", (antwort, tid))
            except httpx.HTTPError:
                log.exception("Bestätigung im Raum nicht gesendet")
        return ergebnis


def ki_orte() -> list[str]:
    """Orte, aus denen die KI wählt: alle aktiven Räume außer den Tops, dazu Wohnung, Balkon und Sonstiges."""
    return list(dict.fromkeys([r["name"] for r in store.raeume() if r["kind"] != "top"] + ["Wohnung", "Balkon", "Sonstiges"]))


def _ort_erkennen(text: str) -> str:
    t = text.lower()
    for r in sorted(store.raeume(), key=lambda r: len(r["name"]), reverse=True):
        if r["kind"] != "top" and r["name"] != "Sonstiges" and re.search(rf"(?<!\w){re.escape(r['name'].lower())}", t):
            return r["name"]
    if re.search(r"\bbalkon", t):
        return "Balkon"
    if re.search(r"\b(wohnung|top\s*\d+|bei mir|in meiner)\b", t):
        return "Wohnung"
    return "Sonstiges"


_bot: Matrix | None = None


def bot() -> Matrix | None:
    return _bot


def starte(stop) -> None:
    global _bot
    while not stop.is_set():
        bot = None
        try:
            bot = Matrix()
            _bot = bot
            if bot.start():
                bot.sync_schleife(stop)
            else:
                stop.wait()  # kein Raum zum Lesen: der Bot bleibt nur für den Versand
        except Exception:
            log.exception("Matrix-Bot gestoppt (Raum %s / Raum-ID %s), neuer Versuch in 60 s",
                          settings.matrix_room, getattr(bot, 'raum', '') or 'noch nicht aufgelöst')
            stop.wait(60)

