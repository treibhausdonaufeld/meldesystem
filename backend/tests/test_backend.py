"""Tests für die Fachlogik: Abgleich, Rechte, Email-Zuordnung, Matrix, Organisationsdaten."""
import json
import os
import sys
from email.message import EmailMessage
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("BACKGROUND", "0")


@pytest.fixture()
def umgebung(tmp_path, monkeypatch):
    from app import config, db

    monkeypatch.setattr(config.settings, "data_dir", tmp_path)
    monkeypatch.setattr(config.settings, "hv_addresses", ["hv@verwaltung.example"])
    monkeypatch.setattr(config.settings, "hv_email", "hv@verwaltung.example")
    monkeypatch.setattr(config.settings, "mail_from", "hausmeisterei@treibhaus.example")
    (tmp_path / "files").mkdir()
    d = db.reset_db_for_tests(str(tmp_path / "t.sqlite3"))
    for p in [
        {"id": "mira", "name": "Mira Beispiel", "tuer": "7", "email": "mira@example.org", "matrix": "@mira:treibhaus.example", "hausmeisterei": False},
        {"id": "jonas", "name": "Jonas Muster", "tuer": "14", "email": "jonas@example.org", "matrix": "@jonas:treibhaus.example", "hausmeisterei": True},
        {"id": "aylin", "name": "Aylin Probe", "tuer": "21", "email": "aylin@example.org", "matrix": "", "hausmeisterei": False},
    ]:
        d.put("persons", p)
    return d


def _mira():
    from app import store
    return store.person("mira")


def _jonas():
    from app import store
    return store.person("jonas")


def test_ticketnummer_und_dateien(umgebung):
    from app import store

    m = store.meldung_anlegen(_mira(), {"titel": "Heizung kalt", "beschreibung": "Heizkörper kalt", "ort": "Wohnung", "dringlichkeit": 1},
                              [{"id": "a1", "name": "x.png", "typ": "image/png", "daten": "data:image/png;base64,aGFsbG8="},
                               {"id": "a2", "name": "y.svg", "typ": "image/svg+xml", "daten": "data:image/svg+xml;charset=utf-8,%3Csvg%2F%3E"}])
    assert m["id"].startswith("07-") and m["id"].endswith("-001")
    assert m["gewerk"] == "Heizung & Lüftung"
    assert [a["daten"].startswith("api/files/") for a in m["anhaenge"]] == [True, True]
    assert [r["size"] for r in umgebung.q("SELECT size FROM files ORDER BY size")] == [5, 6]  # "hallo", "<svg/>"
    m2 = store.meldung_anlegen(_mira(), {"titel": "Noch was", "ort": "Balkon"})
    assert m2["id"].endswith("-002")


def test_sichtbarkeit_und_rechte(umgebung):
    from app import store

    m = store.meldung_anlegen(_mira(), {"titel": "Tropft", "beschreibung": "Hahn", "ort": "Wohnung"})
    aylin = store.person("aylin")
    assert not store.sichtbar(m, aylin)
    assert store.zustand_fuer(aylin)["meldungen"] == []
    # Aylin darf fremde Meldungen nicht ändern
    store.abgleich(aylin, {"meldungen": [{"id": m["id"], "felder": {"titel": "gehackt"}, "verlaufNeu": []}]})
    assert umgebung.get("tickets", m["id"])["titel"] == "Tropft"
    # Mira darf ändern, aber nicht Hausmeisterei-Felder; Verlauf wird nur ergänzt
    store.abgleich(_mira(), {"meldungen": [{"id": m["id"], "felder": {"titel": "Tropft stark", "hvNr": "X", "gewerk": "Aufzug"},
                                            "verlaufNeu": [{"zeit": 1, "wer": "Mira", "art": "hm", "text": "Meldung bearbeitet."}]}]})
    neu = umgebung.get("tickets", m["id"])
    assert neu["titel"] == "Tropft stark" and neu["hvNr"] == "" and neu["gewerk"] == "Sanitär"
    assert neu["verlauf"][-1]["art"] == "mieter" and len(neu["verlauf"]) == 2
    # Die Hausmeisterei sieht alles und darf alles ändern
    assert len(store.zustand_fuer(_jonas())["meldungen"]) == 1
    store.abgleich(_jonas(), {"meldungen": [{"id": m["id"], "felder": {"gewerk": "Sanitär", "status": "gemeldet"}, "verlaufNeu": []}]})
    assert umgebung.get("tickets", m["id"])["status"] == "gemeldet"
    # Kontaktdaten anderer sehen MieterInnen nicht
    leute = {p["id"]: p for p in store.zustand_fuer(aylin)["personen"]}
    assert "email" not in leute["mira"] and leute["aylin"]["email"] == "aylin@example.org"


def _email_an_hv(umgebung, ticket_ids, text="Bitte um Erledigung"):
    """Simuliert eine gesendete Email der Hausmeisterei an die HV (ohne SMTP)."""
    from app import mailer, store

    dok_id = store.neues_dokument({"art": "email", "von": "hausmeisterei@treibhaus.example", "an": "hv@verwaltung.example",
                                   "betreff": "Schadensmeldung Treibhaus Donaufeld", "text": text}, ticket_ids, senden=False)
    msg = mailer.baue_email(umgebung.get("documents", dok_id), ticket_ids, ["hv@verwaltung.example"])
    store.mail_merken(msg["Message-ID"], "aus", ticket_ids, dok_id)
    return msg


def _antwort(auf, text, betreff=None, von="Hausverwaltung <hv@verwaltung.example>", **kopf):
    a = EmailMessage()
    a["From"] = von
    a["To"] = "hausmeisterei@treibhaus.example"
    a["Subject"] = betreff if betreff is not None else "AW: " + auf["Subject"]
    a["Message-ID"] = f"<antwort-{abs(hash(text))}@verwaltung.example>"
    if auf is not None and betreff is None:
        a["In-Reply-To"] = auf["Message-ID"]
        a["References"] = auf["Message-ID"]
    for k, v in kopf.items():
        a[k.replace("_", "-")] = v
    a.set_content(text)
    return a.as_bytes()


def test_hv_antwort_landet_im_ticket(umgebung):
    from app import mailer, store

    m1 = store.meldung_anlegen(_mira(), {"titel": "Heizung", "ort": "Wohnung"})
    m2 = store.meldung_anlegen(store.person("aylin"), {"titel": "Wasserhahn", "ort": "Wohnung"})
    gesendet = _email_an_hv(umgebung, [m1["id"], m2["id"]])
    assert m1["id"] in gesendet["Subject"] and m2["id"] in gesendet["Subject"]
    # Gebündelte Antwort ohne Ticketnummern im Betreff: Zuordnung über In-Reply-To, Absätze je Ticket
    text = (f"Sehr geehrte Damen und Herren,\n\nZu {m1['id']}: Techniker kommt Montag. Unsere Vorgangsnummer: HV-4711\n\n"
            f"Zu {m2['id']}: Installateur ist beauftragt.\n\nMfG\n\n> alte Nachricht")
    erg = mailer.verarbeite(_antwort(gesendet, text, betreff="Re: Ihre Meldungen", **{"In_Reply_To": gesendet["Message-ID"]}))
    assert erg["ergebnis"] == "HV-Antwort zugeordnet" and sorted(erg["tickets"]) == sorted([m1["id"], m2["id"]])
    t1 = umgebung.get("tickets", m1["id"])
    assert t1["status"] == "gemeldet" and t1["hvNr"] == "HV-4711"
    hv = [v for v in t1["verlauf"] if v["art"] == "hv"][0]
    assert hv["text"].startswith("Techniker kommt Montag") and hv["dok"]
    t2 = umgebung.get("tickets", m2["id"])
    assert "Installateur" in [v for v in t2["verlauf"] if v["art"] == "hv"][0]["text"]
    assert umgebung.all("inbox")[0]["verarbeitet"] is True
    # Doppelte Zustellung wird erkannt
    assert mailer.verarbeite(_antwort(gesendet, text, betreff="Re: Ihre Meldungen", **{"In_Reply_To": gesendet["Message-ID"]}))["ergebnis"] == "schon bekannt"
    # Die nächste Email an die HV antwortet im selben Faden
    weiter = _email_an_hv(umgebung, [m1["id"]])
    assert gesendet["Message-ID"] in weiter["References"]


def test_hv_antwort_ueber_betreff_und_ohne_zuordnung(umgebung):
    from app import mailer, store

    m = store.meldung_anlegen(_mira(), {"titel": "Tür klemmt", "ort": "Wohnung"})
    erg = mailer.verarbeite(_antwort(None, "Erledigt.", betreff=f"Ihre Meldung [{m['id']}]"))
    assert erg["tickets"] == [m["id"]] and erg["grund"] == "Ticketnummer im Betreff"
    erg = mailer.verarbeite(_antwort(None, "Allgemeine Info zur Heizung", betreff="Info"))
    assert erg["ergebnis"] == "HV-Email im Posteingang"
    offen = [x for x in umgebung.all("inbox") if not x["verarbeitet"]]
    assert len(offen) == 1 and offen[0]["hv"] is True
    # Von Hand zugeordnet: künftige Antworten in diesem Faden landen automatisch dort
    store.abgleich(_jonas(), {"hvPost": [{**offen[0], "verarbeitet": True, "tickets": [m["id"]]}]})
    erg = mailer.verarbeite(_antwort(None, "Nachtrag", betreff="Re: Info", In_Reply_To=offen[0]["messageId"]))
    assert erg["tickets"] == [m["id"]]


def test_neue_meldung_per_email(umgebung):
    from app import mailer

    roh = _antwort(None, "Im Keller ist eine Lampe kaputt.", betreff="Lampe kaputt", von="Mira <mira@example.org>")
    erg = mailer.verarbeite(roh)
    assert erg["ergebnis"] == "neue Meldung"
    m = umgebung.get("tickets", erg["tickets"][0])
    assert m["personId"] == "mira" and m["titel"] == "Lampe kaputt" and m["quelle"] == "email"
    # Bestätigung wartet im Versand
    assert umgebung.q("SELECT COUNT(*) n FROM outbox")[0]["n"] == 1
    # Antwort von Mira mit Ticketnummer im Betreff hängt an der Meldung
    erg2 = mailer.verarbeite(_antwort(None, "Es ist die Lampe beim Aufzug.", betreff=f"Re: Deine Meldung {m['id']}", von="mira@example.org"))
    assert erg2["ergebnis"] == "an Meldung angehängt"
    assert umgebung.get("tickets", m["id"])["verlauf"][-1]["art"] == "mieter"
    # Unbekannte Absender legen keine Meldung an
    assert mailer.verarbeite(_antwort(None, "Werbung", betreff="Angebot", von="spam@example.net"))["ergebnis"] == "unbekannt, im Posteingang"


def test_versand_aus_abgleich(umgebung, monkeypatch):
    from app import config, mailer, store, worker

    gesendet = []
    monkeypatch.setattr(config.settings, "smtp_host", "smtp.example")
    monkeypatch.setattr(mailer, "senden", lambda msg: gesendet.append(msg))
    m = store.meldung_anlegen(_mira(), {"titel": "Heizung", "ort": "Wohnung"})
    dok = {"id": "dneu1", "art": "email", "von": "hausmeisterei@treibhaus.example", "an": "hv@verwaltung.example", "betreff": "Schadensmeldung", "text": "Bitte"}
    store.abgleich(_jonas(), {"dokumente": [dok], "meldungen": [{"id": m["id"], "felder": {"status": "gemeldet"},
                                                                  "verlaufNeu": [{"zeit": 1, "wer": "Jonas", "art": "hm", "text": "Email an die Hausverwaltung gesendet.", "dok": "dneu1"}]}]})
    worker.warteschlange_abarbeiten()
    assert len(gesendet) == 1 and m["id"] in gesendet[0]["Subject"]
    assert umgebung.get("documents", "dneu1")["versand"]["status"] == "gesendet"
    assert store.tickets_zu_message_ids([gesendet[0]["Message-ID"]]) == [m["id"]]
    # MieterInnen können keine Emails an fremde Adressen verschicken
    store.abgleich(_mira(), {"dokumente": [{"id": "dneu2", "art": "email", "an": "irgendwer@example.net", "betreff": "x", "text": "y"}]})
    assert not umgebung.q("SELECT 1 FROM outbox WHERE doc_id='dneu2'")


class FakeMatrix:
    def __init__(self):
        self.gesendet = []

    def __call__(self):
        from app import matrix

        b = matrix.Matrix(client=object())
        b.ich, b.raum = "@bot:treibhaus.example", "!raum:treibhaus.example"
        b.senden = lambda raum, text, bezug=None: (self.gesendet.append((raum, text, bezug)) or f"$bot{len(self.gesendet)}")
        b.medien = lambda mxc: b"BILD"
        b.anzeigename = lambda mxid: "Fremde Person"
        return b


def test_matrix_meldung_und_thread(umgebung):
    fake = FakeMatrix()
    bot = fake()
    erg = bot.ereignis({"type": "m.room.message", "event_id": "$1", "sender": "@mira:treibhaus.example", "origin_server_ts": 1_000,
                        "content": {"msgtype": "m.text", "body": "Waschmaschine in der Waschküche ist kaputt\nSie pumpt nicht ab."}})
    assert erg["neu"]
    m = umgebung.get("tickets", erg["ticket"])
    assert m["ort"] == "Waschküche" and m["titel"] == "Waschmaschine in der Waschküche ist kaputt" and m["quelle"] == "matrix"
    assert fake.gesendet and erg["ticket"] in fake.gesendet[0][1] and fake.gesendet[0][2]["rel_type"] == "m.thread"
    # Foto kurz danach ohne Text hängt an derselben Meldung
    erg2 = bot.ereignis({"type": "m.room.message", "event_id": "$2", "sender": "@mira:treibhaus.example", "origin_server_ts": 30_000,
                         "content": {"msgtype": "m.image", "body": "foto.jpg", "url": "mxc://x/y", "info": {"mimetype": "image/jpeg"}}})
    assert erg2 == {"ticket": erg["ticket"], "neu": False}
    assert len(umgebung.get("tickets", erg["ticket"])["anhaenge"]) == 1
    # Antwort im Thread
    erg3 = bot.ereignis({"type": "m.room.message", "event_id": "$3", "sender": "@jonas:treibhaus.example", "origin_server_ts": 40_000,
                         "content": {"msgtype": "m.text", "body": "Schaue ich mir an", "m.relates_to": {"rel_type": "m.thread", "event_id": "$1"}}})
    assert erg3["ticket"] == erg["ticket"]
    assert umgebung.get("tickets", erg["ticket"])["verlauf"][-1]["art"] == "hm"
    # Unbekannte Person wird angelegt; gleiche Nachricht zweimal wird ignoriert
    erg4 = bot.ereignis({"type": "m.room.message", "event_id": "$4", "sender": "@neu:treibhaus.example", "content": {"msgtype": "m.text", "body": "Licht im Stiegenhaus"}})
    assert umgebung.get("tickets", erg4["ticket"])["personId"] == "mx:@neu:treibhaus.example"
    assert bot.ereignis({"type": "m.room.message", "event_id": "$4", "sender": "@neu:treibhaus.example", "content": {"msgtype": "m.text", "body": "x"}}) is None


def test_organisation(umgebung, monkeypatch):
    from app import config, org, store

    monkeypatch.setattr(config.settings, "hausmeisterei_groups", ["Hausmeisterei"])
    monkeypatch.setattr(config.settings, "raumteam_groups", {"RT3": "Raumteam Werkstatt"})
    monkeypatch.setattr(config.settings, "top_group_regex", r"^Top (\d+)$")
    mitglieder = [
        {"username": "mira", "authentik_username": "mira.b", "displayname": "Mira Beispiel", "groups": [{"name": "Top 7", "role": "member"}]},
        {"username": "kim", "authentik_username": "kim", "displayname": "Kim Neu", "groups": [{"name": "HM Werkzeug", "parent_group": "Hausmeisterei", "role": "member"}]},
        {"username": "lu", "displayname": "Lu", "groups": [{"name": "Raumteam Werkstatt", "role": "coordination"}]},
    ]
    gruppen = [{"name": "Hausmeisterei", "parent_group": None, "members": []},
               {"name": "HM Werkzeug", "parent_group": "Hausmeisterei", "members": [{"username": "kim", "displayname": "Kim", "role": "member"}]},
               {"name": "Raumteam Werkstatt", "members": [{"username": "lu", "displayname": "Lu", "role": "coordination"},
                                                          {"username": "mira", "displayname": "Mira", "role": "delegate"}]}]
    org.uebernehmen(mitglieder, gruppen)
    assert store.person("kim")["hausmeisterei"] is True  # über die übergeordnete Gruppe
    assert store.person("mira")["tuer"] == "7" and store.person("mira")["authentik"] == "mira.b"
    assert store.person("mira")["email"] == "mira@example.org"  # bleibt erhalten
    assert store.person("lu")["matrix"] == "@lu:treibhausdonaufeld.at"
    assert store.raumteams_stand()["RT3"] == {"personId": "lu", "ersatzId": "mira", "ersatzAktiv": False}
    assert store.person("jonas")["hausmeisterei"] is True  # war nicht aus der Org, bleibt unberührt


def test_api_dev_und_anmeldung(umgebung):
    from fastapi.testclient import TestClient

    from app import main

    c = TestClient(main.app)
    assert c.get("/api/health").json()["ok"]
    c.post("/api/dev/person", json={"id": "mira"})
    assert c.get("/api/me").json()["id"] == "mira"
    r = c.post("/api/tickets", json={"f": {"titel": "Test", "ort": "Wohnung", "kontakt": ["email"]}, "anhaenge": []})
    tid = r.json()["meldung"]["id"]
    st = c.get("/api/state").json()
    assert [m["id"] for m in st["meldungen"]] == [tid] and st["hvPost"] == []
    assert "window.MELDESYSTEM" in c.get("/config.js").text
    assert c.get("/altbestand.js").text == ""
    # Anmeldung: Zuordnung über authentik-Namen
    umgebung.put("persons", {**umgebung.get("persons", "aylin"), "authentik": "aylin.p", "email": ""})
    p = main.person_zur_anmeldung({"preferred_username": "aylin.p", "email": "Aylin@Example.org", "groups": []})
    assert p["id"] == "aylin" and p["email"] == "aylin@example.org" and not p["hausmeisterei"]
    p = main.person_zur_anmeldung({"preferred_username": "neu", "name": "Neu Person", "email": "neu@example.org", "groups": ["Hausmeisterei"]})
    assert p["hausmeisterei"] and umgebung.get("persons", "neu")


def test_nachfrage_und_prio(umgebung):
    from app import store, worker

    m = store.meldung_anlegen(_mira(), {"titel": "Riss", "ort": "Wohnung"})
    m["naechsteAbfrage"] = 1
    m["prioWechsel"] = {"zeit": 1, "alt": 2}
    m["dringlichkeit"] = 1
    umgebung.put("tickets", m)
    assert worker.nachfragen_senden() == 1 and worker.nachfragen_senden() == 0
    assert worker.prio_nachrichten_senden() == 1
    texte = [json.loads(r["data"])["text"] for r in umgebung.q("SELECT data FROM documents")]
    assert any("Ist das Problem inzwischen gelöst" in t for t in texte) and any("Dringlichkeit Deiner Meldung" in t for t in texte)
