"""Fachlogik auf dem Server: Meldungen anlegen, Sichtbarkeit, Abgleich mit der Oberfläche,
eingehende Emails und Matrix-Nachrichten einer Meldung zuordnen.

Die Datenform entspricht genau der des Prototyps (daten.js), damit die Oberfläche unverändert bleibt.
Was hier nachgebaut ist (Raumteams, Ticketnummern, Gewerke), muss mit daten.js übereinstimmen."""
import base64
import binascii
import json
import re
import time
import uuid
from urllib.parse import unquote_to_bytes

from .config import settings
from .db import get_db

TAG = 24 * 60 * 60 * 1000
TICKET_RE = re.compile(r"\b\d{2,3}-\d{4}-\d{3,}\b")
HVNR_RE = re.compile(r"(?:Vorgangs|Ticket|Auftrags|Bearbeitungs)(?:nummer|nr\.?)\s*:?\s*([A-Z]{1,5}[-/ ]?\d{3,}|\d{4,})", re.I)

# ---------- Stammdaten (gleich wie in prototyp/daten.js) ----------
RAUMTEAMS = [
    {"id": "PG", "name": "PG Jugendraum", "orte": ["Jugendraum"]},
    {"id": "RT1", "name": "RT1 Eingänge, Stiegenhaus & Geschosslager", "orte": ["Haustür vorne", "Haustür hinten", "Stiegenhaus", "Gang Stiege", "Geschosslager", *[f"Gang Stock {n}" for n in range(1, 10)]]},
    {"id": "RT2", "name": "RT2 Bewegungsraum, Ruheraum & Sauna", "orte": ["Bewegungsraum", "Ruheraum", "Sauna"]},
    {"id": "RT3", "name": "RT3 Werkstatt, Waschküche & Einlagerungsräume", "orte": ["Werkstatt", "Waschküche", "Einlagerungsraum", "Lager"]},
    {"id": "RT4", "name": "RT4 Fahrräder", "orte": ["Fahrradkeller", "Fahrradkäfig Erdgeschoss"]},
    {"id": "RT5", "name": "RT5 Multifunktionsraum, Quartiersküche, Galerie & Speis", "orte": ["Multifunktionsraum", "Quartiersküche", "Galerie", "Speis", "Viertelraum", "Foodcoop"]},
    {"id": "RT6", "name": "RT6 Freiraum & Urban Gardening", "orte": ["Außenbereich", "Garten"]},
    {"id": "RT7", "name": "RT7 Gästezimmer & Bibliothek", "orte": ["Gästezimmer", "Bibliothek"]},
    {"id": "RT8", "name": "RT8 Kochen & Spielen", "orte": ["Gemeinschaftsküche", "Spielraum"]},
]
TOP_ORTE = ["Wohnung", "Balkon"]
GEWERK_WORTE = [
    ("Aufzug", r"aufzug|lift"),
    ("Geräte", r"waschmaschine|trockner|kühlschrank|geschirrspüler|herd|saunaofen|beamer"),
    ("Schlosser", r"schloss|zylinder|schlüssel|geländer|handlauf|briefkasten|schnapper"),
    ("Heizung & Lüftung", r"heiz|thermostat|lüft|warmwasser|dunstabzug|abzug"),
    ("Elektrik", r"strom|steckdose|licht|lampe|leuchte|sicherung|klingel|gegensprech|notlicht|bewegungsmelder|schalter|elektr"),
    ("Sanitär", r"wasser|wc|spül|abfluss|dusch|hahn|armatur|tropf|undicht|silikon|waschbecken|rinne|fallrohr"),
    ("Fenster & Türen", r"fenster|tür|rollo|jalousie|griff"),
    ("Boden, Wand & Maler", r"parkett|fliese|riss|schimmel|wand|decke|fleck|boden|regal"),
]
DRINGLICHKEIT_LANG = {1: "Dringend", 2: "Sollte bald erledigt werden", 3: "Hat Zeit, darf aber nicht vergessen werden"}
PRIO_WARTEZEIT = 2 * 60 * 1000

# Felder, die MieterInnen an ihrer eigenen Meldung ändern dürfen (alles andere nur die Hausmeisterei)
MIETER_FELDER = {"titel", "beschreibung", "ort", "dringlichkeit", "kontakt", "status", "naechsteAbfrage", "abfrageTage", "abschluss", "anhaenge", "abfrageGesendetFuer"}
GESCHUETZT = {"id", "verlauf", "erstellt"}


def now_ms() -> int:
    return int(time.time() * 1000)


def gewerk_vorschlag(text: str) -> str:
    t = str(text).lower()
    for name, muster in GEWERK_WORTE:
        if re.search(muster, t):
            return name
    return "Sonstiges"


def ticket_nr(tuer: str, jahr: int, nr: int) -> str:
    t = str(tuer or "").strip()
    return f"{t.zfill(2) if t.isdigit() else '00'}-{jahr}-{nr:03d}"


def naechste_ticket_nr(jahr: int) -> int:
    hoechste = 0
    for r in get_db().q("SELECT id FROM tickets"):
        x = re.search(r"(\d{4})-(\d+)$", r["id"])
        if x and int(x.group(1)) == jahr:
            hoechste = max(hoechste, int(x.group(2)))
    return hoechste + 1


def bump_version() -> None:
    db = get_db()
    db.kv_set("version", int(db.kv_get("version", 0)) + 1)


def neue_id(prefix: str) -> str:
    return prefix + uuid.uuid4().hex[:12]


# ---------- Personen ----------
def personen() -> list[dict]:
    return get_db().all("persons")


def person(pid: str | None) -> dict | None:
    return get_db().get("persons", pid) if pid else None


def person_nach_email(addr: str) -> dict | None:
    a = (addr or "").strip().lower()
    return next((p for p in personen() if a and (p.get("email") or "").lower() == a), None)


def person_nach_matrix(mxid: str) -> dict | None:
    return next((p for p in personen() if mxid and p.get("matrix") == mxid), None)


def person_nach_name(name: str) -> dict | None:
    n = (name or "").strip().lower()
    return next((p for p in personen() if n and p.get("name", "").lower() == n), None)


def vorname(p: dict) -> str:
    return p.get("vornamen") or (p.get("name") or "").split(" ")[0]


def reihe(liste: list[str]) -> str:
    return ", ".join(liste[:-1]) + " und " + liste[-1] if len(liste) > 1 else (liste[0] if liste else "")


def melder(m: dict) -> dict:
    alle = [p for p in (person(i) for i in [m.get("personId"), *(m.get("mitIds") or [])]) if p]
    p = dict(alle[0]) if alle else {"id": m.get("personId") or "", "name": m.get("name") or "Unbekannt", "tuer": m.get("tuer") or ""}
    if len(alle) > 1:
        p["name"] = reihe([x["name"] for x in alle])
        p["vornamen"] = reihe([x["name"].split(" ")[0] for x in alle])
    if m.get("name"):
        p["name"], p["vornamen"] = m["name"], ""
    if m.get("tuer"):
        p["tuer"] = m["tuer"]
    return p


def einstellungen() -> dict:
    e = get_db().kv_get("einstellungen") or {}
    e.setdefault("hvName", settings.hv_name)
    e.setdefault("hvEmail", settings.hv_email)
    e.setdefault("absender", settings.mail_from)
    return e


# ---------- Raumteams ----------
def raumteam(ort: str) -> dict | None:
    return next((t for t in RAUMTEAMS if ort in t["orte"]), None)


def raumteams_stand() -> dict:
    return get_db().kv_get("raumteams") or {}


def team_person(team_id: str) -> dict | None:
    s = raumteams_stand().get(team_id) or {}
    pid = s.get("ersatzId") if s.get("ersatzAktiv") and s.get("ersatzId") else s.get("personId")
    return person(pid) or person(s.get("ersatzId"))


def teams_von(pid: str) -> list[dict]:
    st = raumteams_stand()
    return [t for t in RAUMTEAMS if pid and pid in ((st.get(t["id"]) or {}).get("personId"), (st.get(t["id"]) or {}).get("ersatzId"))]


# ---------- Sichtbarkeit ----------
def ist_hm(user: dict | None) -> bool:
    return bool(user and user.get("hausmeisterei"))


def gehoert_zu(m: dict, pid: str) -> bool:
    return m.get("personId") == pid or pid in (m.get("mitIds") or [])


def wohnt_mit(m: dict, p: dict) -> bool:
    w = melder(m)
    return m.get("ort") in TOP_ORTE and bool(p.get("tuer")) and p.get("tuer") != "–" and w.get("tuer") == p.get("tuer")


def sichtbar(m: dict, user: dict) -> bool:
    if ist_hm(user):
        return True
    t = raumteam(m.get("ort", ""))
    return gehoert_zu(m, user["id"]) or wohnt_mit(m, user) or bool(t and t in teams_von(user["id"]))


def person_fuer(p: dict, user: dict) -> dict:
    """Kontaktdaten anderer sehen nur die Hausmeisterei, die Person selbst und bei Ansprechpersonen alle."""
    offen = ist_hm(user) or p["id"] == user["id"] or p.get("hausmeisterei") or teams_von(p["id"])
    keys = ("id", "name", "tuer", "hausmeisterei", "matrix", "gruppen") + (("email", "tel") if offen else ())
    return {k: p.get(k, "" if k not in ("hausmeisterei", "gruppen") else (False if k == "hausmeisterei" else [])) for k in keys}


def zustand_fuer(user: dict) -> dict:
    """Alles, was die Oberfläche für diese Person braucht, im Aufbau von DB.d aus daten.js."""
    db = get_db()
    meldungen = [m for m in db.all("tickets") if sichtbar(m, user)]
    dok_ids = {v.get("dok") for m in meldungen for v in m.get("verlauf", []) if v.get("dok")}
    dokumente = [d for d in db.all("documents") if ist_hm(user) or d["id"] in dok_ids or d.get("autor") == user["id"]]
    return {
        "zeitVersatz": 0,
        "dokZaehler": 0,
        "einstellungen": einstellungen(),
        "personen": [person_fuer(p, user) for p in personen()] + ([] if person(user["id"]) else [person_fuer(user, user)]),
        "dokumente": dokumente,
        "meldungen": meldungen,
        "hvPost": db.all("inbox") if ist_hm(user) else [],
        "raumteams": raumteams_stand(),
        "extraAnhaenge": db.kv_get("extraAnhaenge") or [],
        "version": db.kv_get("version", 0),
    }


# ---------- Verlauf, Dokumente, Dateien ----------
def eintrag(m: dict, wer: str, art: str, text: str, dok: str | None = None, zeit: int | None = None) -> None:
    v = {"zeit": zeit or now_ms(), "wer": wer, "art": art, "text": text}
    if dok:
        v["dok"] = dok
    m.setdefault("verlauf", []).append(v)


def neues_dokument(dok: dict, ticket_ids: list[str] | None = None, senden: bool = True) -> str:
    """Speichert eine Email oder Nachricht; mit senden=True wird sie in die Warteschlange gestellt."""
    did = neue_id("d")
    d = {"id": did, "zeit": now_ms(), "anhaenge": [], **dok}
    get_db().put("documents", d)
    if senden:
        einreihen(did, ticket_ids or [])
    return did


def einreihen(doc_id: str, ticket_ids: list[str]) -> None:
    get_db().x("INSERT INTO outbox(doc_id,ticket_ids,status,created) VALUES(?,?,?,?)",
               (doc_id, json.dumps(ticket_ids), "offen", time.time()))


def datei_speichern(inhalt: bytes, name: str, typ: str) -> str:
    fid = uuid.uuid4().hex
    (settings.data_dir / "files" / fid).write_bytes(inhalt)
    get_db().x("INSERT INTO files(id,name,typ,size,created) VALUES(?,?,?,?,?)", (fid, name, typ, len(inhalt), time.time()))
    return fid


def datei_url(fid: str) -> str:
    return f"api/files/{fid}"


_DATA_URL = re.compile(r"^data:([^;,]*)((?:;[^;,=]+=[^;,]*)*)(;base64)?,(.*)$", re.S)


def anhaenge_auslagern(anhaenge: list[dict]) -> list[dict]:
    """Die Oberfläche liest Dateien als data:-URL ein. Der Server legt sie auf die Platte und ersetzt sie durch einen Link."""
    aus = []
    for a in anhaenge or []:
        if not isinstance(a, dict):
            continue
        a = dict(a)
        daten = a.get("daten")
        if isinstance(daten, str) and daten.startswith("data:"):
            x = _DATA_URL.match(daten)
            if x:
                try:
                    inhalt = base64.b64decode(x.group(4)) if x.group(3) else unquote_to_bytes(x.group(4))
                except (binascii.Error, ValueError):
                    inhalt = b""
                if len(inhalt) <= settings.max_upload_mb * 1024 * 1024:
                    typ = a.get("typ") or x.group(1) or "application/octet-stream"
                    fid = datei_speichern(inhalt, a.get("name") or "datei", typ)
                    a.update(daten=datei_url(fid), datei=fid, groesse=len(inhalt))
                else:
                    a["daten"] = ""
        aus.append(a)
    return aus


def anhang_neu(fid: str, name: str, typ: str, groesse: int, von: str) -> dict:
    return {"id": neue_id("a"), "name": name, "typ": typ, "groesse": groesse, "daten": datei_url(fid), "datei": fid, "von": von, "zeit": now_ms()}


# ---------- Meldung anlegen ----------
def meldung_anlegen(p: dict, f: dict, anhaenge: list[dict] | None = None, quelle: str | None = None, wer: str | None = None) -> dict:
    """Gleich wie DB.neueMeldung in daten.js, aber die Ticketnummer vergibt der Server (keine Doppelten)."""
    jetzt = now_ms()
    jahr = time.localtime(jetzt / 1000).tm_year
    tuer = str(f.get("tuer") or p.get("tuer") or "").strip()
    with get_db().lock:
        mid = ticket_nr(tuer, jahr, naechste_ticket_nr(jahr))
        try:
            dringlichkeit = int(f.get("dringlichkeit") or 2)
        except (TypeError, ValueError):
            dringlichkeit = 2
        m = {
            "id": mid, "personId": p["id"], "name": str(f.get("name") or "").strip(), "tuer": tuer,
            "titel": str(f.get("titel") or "Ohne Titel").strip()[:200], "beschreibung": str(f.get("beschreibung") or "").strip(),
            "ort": str(f.get("ort") or "Sonstiges").strip(), "dringlichkeit": dringlichkeit if dringlichkeit in (1, 2, 3) else 2,
            "kontakt": [k for k in (f.get("kontakt") or ["matrix"]) if k in ("matrix", "email")] or ["email"],
            "status": "neu", "hvNr": "", "erstellt": jetzt, "abfrageTage": 14, "naechsteAbfrage": jetzt + 14 * TAG,
            "abfrageGesendetFuer": None, "hvErinnerungTage": 7, "hvErinnerungPause": False, "letzteHvAktion": None,
            "anhaenge": anhaenge_auslagern(anhaenge or []), "verlauf": [], "gesehenHm": False, "abschluss": None,
        }
        m["gewerk"] = gewerk_vorschlag(m["titel"] + " " + m["beschreibung"])
        if quelle:
            m["quelle"] = quelle
        n = len(m["anhaenge"])
        weg = {"matrix": " über den Matrix-Raum der Hausmeisterei", "email": " per Email"}.get(quelle or "", "")
        eintrag(m, wer or m["name"] or p["name"], "mieter",
                f"Meldung erstellt{weg}" + (f", {n} {'Datei' if n == 1 else 'Dateien'} angehängt." if n else "."))
        # Allgemeinfläche: die Ansprechperson des Raumteams erfährt per Email davon
        team = raumteam(m["ort"])
        zust = team and team_person(team["id"])
        if zust and zust["id"] != p["id"]:
            dok = neues_dokument({"art": "email", "von": einstellungen()["absender"], "an": zust.get("email") or zust["name"],
                                  "betreff": f"Neue Meldung in Deinem Bereich: {mid}",
                                  "text": f"Hallo {vorname(zust)},\n\nin Deinem Bereich ({team['name']}) wurde ein Schaden gemeldet:\n\n{mid}: {m['titel']}\nOrt: {m['ort']}\nGemeldet von: {m['name'] or p['name']}\n\n{m['beschreibung']}\n\nDu bist als Ansprechperson für die Hausverwaltung und für Firmen eingetragen. Die Meldung findest Du unter „Mein Bereich“:\n{settings.public_url}/#/{mid}\n\nLiebe Grüße\nDeine Hausmeisterei"},
                                 [mid])
            eintrag(m, "Meldesystem", "system", f"{zust['name']} als Ansprechperson ({team['id']}) per Email informiert.", dok)
        get_db().put("tickets", m)
        # Top-Nummer im Profil merken, wenn die Organisationsdaten keine liefern
        if tuer and not p.get("tuer") and get_db().get("persons", p["id"]):
            pp = get_db().get("persons", p["id"])
            pp["tuer"] = tuer
            get_db().put("persons", pp)
        bump_version()
    return m


# ---------- Abgleich mit der Oberfläche ----------
class Verboten(Exception):
    pass


def _versenden_erlaubt(dok: dict, user: dict) -> bool:
    """Eingehende Post (von der HV übernommen) wird nie verschickt; Emails an beliebige Adressen nur von der Hausmeisterei."""
    if dok.get("eingang"):
        return False
    absender = einstellungen()["absender"].lower()
    if str(dok.get("an", "")).strip().lower() == absender:
        return False
    if dok.get("art") == "email" and not ist_hm(user):
        # MieterInnen dürfen nur an Personen aus dem Haus schreiben (z. B. Zusammenfassung weiterleiten)
        return all(person_nach_email(a) or person_nach_name(a) for a in re.split(r"[,;]\s*", dok.get("an", "")) if a.strip())
    return True


def abgleich(user: dict, daten: dict) -> dict:
    """Übernimmt Änderungen aus der Oberfläche. daten = {dokumente, meldungen, raumteams, hvPost, extraAnhaenge, einstellungen}.
    meldungen: [{id, felder: {geänderte Felder}, verlaufNeu: [neue Einträge]}]. Der Verlauf wird nur ergänzt, nie gekürzt."""
    db = get_db()
    hm = ist_hm(user)
    vorher = db.kv_get("version", 0)
    geaenderte: list[dict] = []
    neue_doks: dict[str, dict] = {}
    with db.tx():
        for dok in daten.get("dokumente") or []:
            if not isinstance(dok, dict) or not dok.get("id") or db.get("documents", dok["id"]):
                continue
            dok = {**dok, "autor": user["id"], "anhaenge": [a for a in dok.get("anhaenge") or [] if isinstance(a, str)]}
            db.put("documents", dok)
            neue_doks[dok["id"]] = dok
        versand: dict[str, list[str]] = {did: [] for did in neue_doks}

        for aenderung in daten.get("meldungen") or []:
            m = db.get("tickets", aenderung.get("id", ""))
            if not m or not sichtbar(m, user):
                continue
            eigen = gehoert_zu(m, user["id"]) or wohnt_mit(m, user)
            felder = aenderung.get("felder") or {}
            if not hm:
                if not eigen and set(felder) - {"anhaenge"}:
                    felder = {k: v for k, v in felder.items() if k == "anhaenge"}
                felder = {k: v for k, v in felder.items() if k in MIETER_FELDER}
                if not _bearbeitbar(m):
                    for k in ("titel", "beschreibung", "ort", "kontakt"):
                        felder.pop(k, None)
                if m.get("prioGesperrt"):
                    felder.pop("dringlichkeit", None)
                if "status" in felder and felder["status"] not in ("erledigt", "neu", "gemeldet"):
                    felder.pop("status")
            for k, v in felder.items():
                if k in GESCHUETZT:
                    continue
                if k == "anhaenge":
                    v = anhaenge_auslagern(v if isinstance(v, list) else [])
                    if not hm:  # MieterInnen können Dateien nur ergänzen
                        ids = {a.get("id") for a in v}
                        v = v + [a for a in m.get("anhaenge", []) if a.get("id") not in ids]
                m[k] = v
            for v in aenderung.get("verlaufNeu") or []:
                if not isinstance(v, dict):
                    continue
                v = {k: v[k] for k in ("zeit", "wer", "art", "text", "dok") if k in v}
                if not hm and v.get("art") in ("hm", "hv"):
                    v["art"] = "mieter"
                m.setdefault("verlauf", []).append(v)
                if v.get("dok") in versand:
                    versand[v["dok"]].append(m["id"])
            db.put("tickets", m)
            geaenderte.append(m)

        if hm or daten.get("raumteams") is not None:
            rt = daten.get("raumteams")
            if isinstance(rt, dict):
                stand = raumteams_stand()
                for tid, s in rt.items():
                    alt = stand.get(tid) or {}
                    # Ansprechpersonen dürfen ihren eigenen Bereich pflegen
                    if hm or user["id"] in (alt.get("personId"), alt.get("ersatzId")):
                        stand[tid] = {k: s.get(k) for k in ("personId", "ersatzId", "ersatzAktiv")} | {"manuell": True}
                db.kv_set("raumteams", stand)
        if hm:
            for post in daten.get("hvPost") or []:
                alt = db.get("inbox", post.get("id", ""))
                if alt:
                    alt["verarbeitet"] = bool(post.get("verarbeitet"))
                    if post.get("tickets"):
                        alt["tickets"] = [t for t in post["tickets"] if isinstance(t, str)]
                        if alt.get("messageId"):
                            mail_merken(alt["messageId"], "ein", alt["tickets"], alt.get("dok"))
                    db.put("inbox", alt)
            if isinstance(daten.get("extraAnhaenge"), list):
                db.kv_set("extraAnhaenge", anhaenge_auslagern(daten["extraAnhaenge"]))
            if isinstance(daten.get("einstellungen"), dict):
                db.kv_set("einstellungen", {**einstellungen(), **{k: str(v) for k, v in daten["einstellungen"].items() if k in ("hvName", "hvEmail")}})

        for did, dok in neue_doks.items():
            if _versenden_erlaubt(dok, user):
                einreihen(did, versand[did])
        bump_version()
    aus = {"meldungen": geaenderte, "vorher": vorher, "version": db.kv_get("version", 0)}
    if hm and isinstance(daten.get("extraAnhaenge"), list):
        aus["extraAnhaenge"] = db.kv_get("extraAnhaenge") or []
    return aus


def _bearbeitbar(m: dict) -> bool:
    return m.get("status") != "erledigt" and not hv_nachricht_raus(m)


def hv_nachricht_raus(m: dict) -> bool:
    return any(v.get("art") == "hm" and re.search(r"an die Hausverwaltung (gemeldet|gesendet)", v.get("text", "")) for v in m.get("verlauf", []))


# ---------- Eingehende Post einer Meldung zuordnen ----------
def mail_merken(message_id: str, richtung: str, ticket_ids: list[str], doc_id: str | None) -> None:
    if not message_id:
        return
    alt = get_db().q("SELECT ticket_ids FROM mails WHERE message_id=?", (message_id,))
    ids = sorted(set(ticket_ids) | set(json.loads(alt[0]["ticket_ids"]) if alt else set()))
    get_db().x("INSERT INTO mails(message_id,direction,ticket_ids,doc_id,created) VALUES(?,?,?,?,?) "
               "ON CONFLICT(message_id) DO UPDATE SET ticket_ids=excluded.ticket_ids",
               (message_id, richtung, json.dumps(ids), doc_id, time.time()))


def tickets_zu_message_ids(ids: list[str]) -> list[str]:
    gefunden: list[str] = []
    for mid in ids:
        for r in get_db().q("SELECT ticket_ids FROM mails WHERE message_id=?", (mid.strip(),)):
            gefunden += [t for t in json.loads(r["ticket_ids"]) if t not in gefunden]
    return gefunden


def abschnitte_je_ticket(text: str, ticket_ids: list[str]) -> dict[str, dict]:
    """Wie analysiere() in app.js: je Ticketnummer den passenden Absatz und eine HV-Vorgangsnummer."""
    treffer: dict[str, dict] = {}
    for absatz in re.split(r"\n\s*\n", text):
        for tid in dict.fromkeys(TICKET_RE.findall(absatz)):
            if tid in ticket_ids and tid not in treffer:
                hv = HVNR_RE.search(absatz)
                info = re.sub(r"\s*(?:Unsere\s+)?(?:Vorgangs|Ticket|Auftrags|Bearbeitungs)(?:nummer|nr\.?)\s*:?\s*\S+", "", absatz, count=1, flags=re.I)
                info = re.sub(r"^Zu\s+\d{2,3}-\d{4}-\d{3,}\s*(\([^)]*\))?\s*:?\s*", "", info.strip(), flags=re.I).strip()
                treffer[tid] = {"info": info, "hvNr": hv.group(1) if hv else ""}
    return treffer


def ohne_zitat(text: str) -> str:
    """Schneidet zitierte frühere Nachrichten ab (> …, „Am … schrieb“, Original-Nachricht)."""
    aus = []
    for zeile in text.splitlines():
        if re.match(r"^\s*(-{2,}\s*(Original|Ursprüngliche)|Am .+ schrieb|On .+ wrote|Von:\s|From:\s)", zeile, re.I):
            break
        if zeile.startswith(">"):
            continue
        aus.append(zeile)
    return "\n".join(aus).strip()


def ist_hv_adresse(addr: str) -> bool:
    a = (addr or "").lower()
    e = einstellungen().get("hvEmail", "").lower()
    return bool(a) and (a in settings.hv_addresses or (e and a == e) or any(a.endswith("@" + d) for d in settings.hv_domains))


def hv_antwort_zuordnen(ticket_ids: list[str], dok_id: str, text: str, zeit: int) -> list[str]:
    """Hängt eine Antwort der HV an die Meldungen: Verlauf, HV-Nummer, Stand und Erinnerungsfrist."""
    db = get_db()
    abschnitte = abschnitte_je_ticket(text, ticket_ids)
    kurz = ohne_zitat(text)
    zugeordnet = []
    for tid in ticket_ids:
        m = db.get("tickets", tid)
        if not m:
            continue
        t = abschnitte.get(tid) or {"info": kurz, "hvNr": (HVNR_RE.search(kurz).group(1) if HVNR_RE.search(kurz) else "")}
        if t["hvNr"]:
            m["hvNr"] = t["hvNr"]
        if m.get("status") == "neu":
            m["status"] = "gemeldet"
        m["letzteHvAktion"] = now_ms()
        eintrag(m, "Hausverwaltung", "hv", (t["info"] or "Antwort der Hausverwaltung (siehe Email).") + (f"\nVorgangsnummer der HV: {t['hvNr']}" if t["hvNr"] else ""), dok_id, zeit)
        eintrag(m, "Meldesystem", "system", "Antwort der Hausverwaltung automatisch zugeordnet.")
        db.put("tickets", m)
        zugeordnet.append(tid)
    return zugeordnet


def nachricht_anhaengen(tid: str, wer: str, art: str, text: str, dok_id: str | None, anhaenge: list[dict] | None = None, zeit: int | None = None) -> bool:
    db = get_db()
    m = db.get("tickets", tid)
    if not m:
        return False
    if anhaenge:
        m["anhaenge"] = m.get("anhaenge", []) + anhaenge
    eintrag(m, wer, art, text, dok_id, zeit)
    if art == "mieter":
        m["gesehenHm"] = False  # wieder als neu markieren, damit die Hausmeisterei es sieht
    db.put("tickets", m)
    return True
