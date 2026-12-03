"""Matrix-Bot: liest den Raum der Hausmeisterei und legt daraus Meldungen an; schickt Nachrichten an Personen.

- Neue Nachricht im Raum (nicht in einem Thread)      -> neue Meldung, der Bot antwortet im Thread mit der Ticketnummer
- Antwort im Thread einer Meldung / Antwort auf den Bot -> wird an diese Meldung angehängt
- Nachricht mit einer bekannten Ticketnummer          -> wird an diese Meldung angehängt
- Bild/Datei ohne Text                                -> hängt an der letzten Meldung derselben Person (5 Minuten), sonst neue Meldung
Nachrichten an Personen (art 'nachricht') gehen als Direktnachricht."""
import json
import logging
import re
import uuid
from urllib.parse import quote

import httpx

from . import store
from .config import settings
from .db import get_db

log = logging.getLogger("meldesystem.matrix")
BILD_NACHLAUF_MS = 5 * 60 * 1000


class Matrix:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self.http = client or httpx.Client(base_url=settings.matrix_homeserver, timeout=60,
                                           headers={"Authorization": f"Bearer {settings.matrix_token}"})
        self.ich = ""
        self.raum = ""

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

    def start(self) -> None:
        self.ich = self._get("/_matrix/client/v3/account/whoami")["user_id"]
        raum = settings.matrix_room
        if raum.startswith("#"):
            raum = self._get(f"/_matrix/client/v3/directory/room/{quote(raum)}")["room_id"]
        self._post(f"/_matrix/client/v3/join/{quote(raum)}", {})
        self.raum = raum
        log.info("Matrix: %s liest %s (%s)", self.ich, settings.matrix_room, raum)

    def senden(self, raum: str, text: str, bezug: dict | None = None) -> str:
        inhalt: dict = {"msgtype": "m.text", "body": text}
        if bezug:
            inhalt["m.relates_to"] = bezug
        return self._put(f"/_matrix/client/v3/rooms/{quote(raum)}/send/m.room.message/{uuid.uuid4().hex}", inhalt)["event_id"]

    def dm_raum(self, mxid: str) -> str:
        db = get_db()
        r = db.q("SELECT room_id FROM matrix_dm WHERE user_id=?", (mxid,))
        if r:
            return r[0]["room_id"]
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
        db = get_db()
        filt = json.dumps({"room": {"rooms": [self.raum], "timeline": {"limit": 50}, "state": {"lazy_load_members": True}},
                           "presence": {"types": []}, "account_data": {"types": []}})
        since = db.kv_get("matrix_since")
        if not since:  # beim ersten Start nur den Stand merken, alte Nachrichten nicht als Meldungen anlegen
            since = self._get("/_matrix/client/v3/sync", params={"filter": filt, "timeout": 0})["next_batch"]
            db.kv_set("matrix_since", since)
        while not stop.is_set():
            try:
                antwort = self._get("/_matrix/client/v3/sync", params={"filter": filt, "since": since, "timeout": 30000})
                for ev in antwort.get("rooms", {}).get("join", {}).get(self.raum, {}).get("timeline", {}).get("events", []):
                    try:
                        self.ereignis(ev)
                    except Exception:
                        log.exception("Matrix-Nachricht %s nicht verarbeitet", ev.get("event_id"))
                since = antwort["next_batch"]
                db.kv_set("matrix_since", since)
            except Exception:
                log.exception("Matrix-Sync fehlgeschlagen")
                stop.wait(15)

    def _person(self, mxid: str) -> dict:
        p = store.person_nach_matrix(mxid)
        if p:
            return p
        p = {"id": "mx:" + mxid, "name": self.anzeigename(mxid), "tuer": "", "email": "", "tel": "", "matrix": mxid,
             "hausmeisterei": False, "quelle": "matrix"}
        get_db().put("persons", p)
        return p

    def _ticket_zu_ereignis(self, event_id: str) -> str | None:
        r = get_db().q("SELECT ticket_id FROM matrix_events WHERE event_id=?", (event_id,))
        return r[0]["ticket_id"] if r else None

    def ereignis(self, ev: dict) -> dict | None:
        """Eine Nachricht aus dem Raum verarbeiten. Gibt zurück, was passiert ist (für Tests)."""
        if ev.get("type") != "m.room.message" or ev.get("sender") == self.ich:
            return None
        db = get_db()
        eid = ev["event_id"]
        if db.q("SELECT 1 FROM matrix_events WHERE event_id=?", (eid,)):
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
        zeit = ev.get("origin_server_ts") or store.now_ms()

        anh = []
        if typ in ("m.image", "m.file", "m.video", "m.audio") and inhalt.get("url"):
            info = inhalt.get("info") or {}
            name = inhalt.get("filename") or text or "datei"
            daten = self.medien(inhalt["url"])
            anh = [store.anhang_neu(store.datei_speichern(daten, name, info.get("mimetype") or "application/octet-stream"), name,
                                    info.get("mimetype") or "application/octet-stream", len(daten), p["name"])]
            text = inhalt.get("filename") and inhalt.get("body") != inhalt.get("filename") and inhalt.get("body") or ""
        text = re.sub(r"^> .*\n?", "", text, flags=re.M).strip()  # Zitat bei Antworten entfernen

        tid = (wurzel and self._ticket_zu_ereignis(wurzel)) or (antwort_auf and self._ticket_zu_ereignis(antwort_auf))
        if not tid and text:
            bekannte = [t for t in store.TICKET_RE.findall(text) if db.get("tickets", t)]
            tid = bekannte[0] if bekannte else None
        if not tid and anh and not text:
            letzte = db.kv_get("matrix_letzte", {}).get(ev["sender"])
            if letzte and zeit - letzte["zeit"] < BILD_NACHLAUF_MS:
                tid = letzte["ticket"]

        with db.tx():
            if tid and db.get("tickets", tid):
                m = db.get("tickets", tid)
                art = "mieter" if store.gehoert_zu(m, p["id"]) or store.wohnt_mit(m, p) else ("hm" if p.get("hausmeisterei") else "system")
                n = len(anh)
                store.nachricht_anhaengen(tid, p["name"] + (" (Hausmeisterei)" if art == "hm" else ""), art,
                                          ("Im Matrix-Raum: " + text if text else "") + (f"{chr(10) if text else ''}{n} Datei{'en' if n > 1 else ''} über Matrix angehängt." if n else ""),
                                          None, anh, zeit)
                ergebnis = {"ticket": tid, "neu": False}
            else:
                zeilen = [z for z in text.splitlines() if z.strip()]
                titel = (zeilen[0] if zeilen else "Foto aus dem Matrix-Raum")[:80]
                ort = _ort_erkennen(text)
                top = re.search(r"\bTop\s*(\d{1,3})\b", text, re.I)
                m = store.meldung_anlegen(p, {"titel": titel, "beschreibung": text or titel, "ort": ort, "kontakt": ["matrix"],
                                              "tuer": top.group(1) if top else ""}, anh, quelle="matrix", wer=p["name"])
                tid = m["id"]
                ergebnis = {"ticket": tid, "neu": True}
                db.kv_set("matrix_letzte", {**db.kv_get("matrix_letzte", {}), ev["sender"]: {"zeit": zeit, "ticket": tid}})
            db.x("INSERT OR REPLACE INTO matrix_events(event_id,ticket_id) VALUES(?,?)", (eid, tid))
            store.bump_version()
        if ergebnis["neu"] and settings.matrix_reply:
            try:
                antwort = self.senden(self.raum, f"📋 Danke! Ist als Meldung {tid} angelegt. Ergänzungen bitte hier im Thread.\n{settings.public_url}/#/{tid}",
                                      {"rel_type": "m.thread", "event_id": eid, "is_falling_back": True, "m.in_reply_to": {"event_id": eid}})
                db.x("INSERT OR REPLACE INTO matrix_events(event_id,ticket_id) VALUES(?,?)", (antwort, tid))
            except httpx.HTTPError:
                log.exception("Bestätigung im Raum nicht gesendet")
        return ergebnis


def _ort_erkennen(text: str) -> str:
    t = text.lower()
    orte = sorted({o for team in store.RAUMTEAMS for o in team["orte"]}, key=len, reverse=True)
    for o in orte:
        if o.lower() in t:
            return o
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
        try:
            _bot = Matrix()
            _bot.start()
            _bot.sync_schleife(stop)
        except Exception:
            log.exception("Matrix-Bot gestoppt, neuer Versuch in 60 s")
            stop.wait(60)

