# Meldesystem Treibhaus Donaufeld

Internes Meldesystem für Schäden und Störungen im Haus. Es gibt zwei Betriebsarten derselben Oberfläche:

- **Prototyp zum Ausprobieren** (nur im Browser, erfundene Daten, nichts wird verschickt)
- **Server** (`backend/`, Docker-Image): Anmeldung über authentik, SQLite-Datenbank, Fotos auf der Platte,
  Mitglieder und Gruppen aus `log.treibhausdonaufeld.at`, Meldungen aus dem Matrix-Raum und per Email,
  Emails an die Hausverwaltung mit automatischer Zuordnung der Antworten.

- **Ausprobieren:** https://christianhaake123.github.io/Meldesystem/
- **Konzept und Stand:** [KONZEPT.md](KONZEPT.md)
- **Übergabe für die Nextcloud-Admins:** [docs/Uebergabe-Nextcloud.pdf](docs/Uebergabe-Nextcloud.pdf)

## Was der Prototyp ist

Reines HTML, CSS und JavaScript im Ordner `prototyp/`, ohne Build und ohne Server.

- Alle Personen und Meldungen sind **erfunden** (50 Beispielmeldungen).
- Es wird **nichts verschickt**. Emails und Nachrichten landen nur im Verlauf der Meldung.
- Jeder Browser hat seinen eigenen Stand (localStorage). Was eine Person einträgt, sieht niemand sonst.
- Im Kasten „Nur im Prototyp“ unten links lässt sich die Person wechseln, die Zeit vorspulen und alles zurücksetzen.

## Rückmeldungen geben

Oben rechts sitzt ein kleiner gelber Notizzettel. Damit lässt sich ein Bereich mit dem Stift einkringeln
oder eine Anmerkung schreiben. Unter „Meine Anmerkungen“ erzeugt „Abschicken“ eine Datei mit Bildern und
Texten, die per Email oder Matrix weitergegeben wird.

## Aufbau (für die Einbindung in Nextcloud)

| Datei | Aufgabe | In der echten App |
| --- | --- | --- |
| `prototyp/daten.js` | Datenschicht `DB`: Personen, Meldungen, Verlauf, Erinnerungen. Speichert im Browser. | wird gegen die Nextcloud-Anbindung getauscht (Datenbank, Kontakte, Mail) |
| `prototyp/beispiele.js` | erfundene Beispieldaten | entfällt |
| `prototyp/ki.js` | Textvorschläge für Emails, im Prototyp simuliert | Aufruf der Nextcloud-Schnittstelle für KI-Aufgaben (Task Processing / Assistant) |
| `prototyp/app.js`, `style.css` | Oberfläche und Abläufe, Farben als Variablen im Nextcloud-Standard | Grundlage für die Oberfläche der App |
| `prototyp/feedback.js`, `feedback.css` | Anmerkungs-Werkzeug zum Sammeln von Rückmeldungen | entfällt |

`app.js` spricht ausschließlich über `DB` (und `KI`) mit den Daten. Für die Anbindung müssen deshalb nur
diese beiden Objekte ersetzt werden.

Lokal starten: Ordner `prototyp/` mit einem beliebigen statischen Webserver ausliefern,
zum Beispiel `npx serve prototyp`.

## Server (echter Betrieb)

Der Server (`backend/`, Python/FastAPI) liefert dieselbe Oberfläche aus `prototyp/` aus. Ist er da, schaltet
`/config.js` die Datenschicht `DB` auf den Server um; ohne Server (z. B. GitHub Pages) bleibt alles wie im Prototyp.

```
Browser (prototyp/)  ──  /api/state, /api/sync, /api/tickets  ──  FastAPI  ──  SQLite + /data/files
                                                                    │
           authentik (OIDC) ── Anmeldung                            ├─ log.treibhausdonaufeld.at: Mitglieder, Gruppen (stündlich)
           Matrix-Raum #hausmeisterei ── neue Meldungen, Threads    ├─ Matrix-Bot: Raum lesen, Direktnachrichten
           Postfach der Hausmeisterei ── IMAP rein, SMTP raus       └─ Versand-Warteschlange, Nachfragen, Erinnerungen
```

### Starten

```bash
cp .env.example .env      # ausfüllen, mindestens PUBLIC_URL, SESSION_SECRET, OIDC_*
docker compose up -d      # baut das Image, Daten liegen im Volume meldesystem-daten (/data)
```

Fertige Images baut GitHub Actions bei jedem Push auf `main` als `ghcr.io/treibhausdonaufeld/meldesystem:latest`.
Die App braucht einen Reverse-Proxy mit HTTPS davor und läuft als **ein** Prozess (Hintergrundaufgaben nicht doppelt starten).

Lokal ohne Docker und ohne Anmeldung (Probebetrieb mit den Beispieldaten des Prototyps):

```bash
cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload
# http://localhost:8000 – Person unten links wählbar; Tests: python -m pytest
```

### Anmeldung über authentik

In authentik (`auth.treibhausdonaufeld.at`) einen OAuth2/OpenID-Provider mit Anwendung „meldesystem“ anlegen,
Redirect-URI `PUBLIC_URL/auth/callback`, Scopes `openid email profile`. Client-ID und -Secret in `.env`, dazu
`AUTH_ENABLED=true`. Die angemeldete Person wird über den authentik-Namen (`authentik_username` aus der
Organisations-API), den Nextcloud-Benutzernamen oder die Email einem Mitglied zugeordnet. Wer in einer Gruppe aus
`HAUSMEISTEREI_GROUPS` ist (auch über eine übergeordnete Gruppe oder das `groups`-Claim von authentik), bekommt
die Hausmeisterei-Ansicht. Mit `AUTH_ENABLED=false` läuft der Probebetrieb ohne Anmeldung: nie öffentlich betreiben.

### Organisationsstruktur

`GET /api/v1/members` und `/api/v1/groups` von `ORG_API_URL` werden stündlich übernommen (Name, Gruppen mit Rolle,
authentik-Name). Raumteams lassen sich Gruppen zuordnen (`RAUMTEAM_GROUPS`, Rolle `coordination` = Ansprechperson,
`delegate` = Vertretung); was die Hausmeisterei unter „Ansprechpartner RT“ von Hand ändert, hat Vorrang.
Die API liefert keine Top-Nummer, Email oder Matrix-ID: Die Matrix-ID entsteht aus `MATRIX_USER_TEMPLATE`, die Email
kommt bei der Anmeldung aus authentik, die Top-Nummer aus `TOP_GROUP_REGEX` oder bei der ersten Meldung.

### Meldungen per Matrix und Email

- **Matrix:** Ein Bot-Konto liest `MATRIX_ROOM`. Jede neue Nachricht wird eine Meldung (Ort wird aus dem Text erkannt),
  der Bot antwortet im Thread mit der Ticketnummer. Antworten im Thread, Antworten auf den Bot, Nachrichten mit einer
  Ticketnummer und Fotos kurz nach der eigenen Nachricht landen bei der Meldung. Nachrichten der Hausmeisterei an
  Personen gehen als Direktnachricht (oder per Email, je nach gewähltem Kontaktweg).
- **Email:** Der Server liest das Postfach per IMAP (oder per `POST /api/inbound/email`). Emails bekannter Mitglieder
  werden neue Meldungen (mit Eingangsbestätigung); unbekannte landen im Posteingang.

### Hausverwaltung nur per Email, alles bei der Meldung

Jede Email an die HV trägt die Ticketnummer(n) im Betreff (`[07-2026-052]`), eine eigene Message-ID und verweist
auf die bisherigen Emails der Meldung (ein Faden). Optional bekommt jede Email eine eigene Antwortadresse
`hausmeisterei+07-2026-052@…` (`MAIL_PLUS_ADDRESSING=true`). Antworten der HV werden zugeordnet über
In-Reply-To/References, die Plus-Adresse, die Ticketnummer im Betreff oder im Text. Bei gebündelten Emails bekommt
jede Meldung ihren Absatz, die Vorgangsnummer der HV wird übernommen, der Stand springt auf „Gemeldet“.
Was nicht zuzuordnen ist, steht im Posteingang und wird dort mit einem Klick einer Meldung zugeordnet; spätere
Antworten im selben Faden landen dann von selbst dort.

### Dateien im Server

| Datei | Aufgabe |
| --- | --- |
| `backend/app/main.py` | HTTP, Anmeldung (authentik/OIDC), API, Auslieferung der Oberfläche |
| `backend/app/store.py` | Meldungen, Sichtbarkeit und Rechte, Abgleich mit der Oberfläche, Zuordnung von HV-Antworten |
| `backend/app/mailer.py` | SMTP-Versand mit Faden-Kopfzeilen, IMAP-Abruf und Zuordnung eingehender Emails |
| `backend/app/matrix.py` | Matrix-Bot: Raum lesen, Meldungen anlegen, Direktnachrichten |
| `backend/app/org.py` | Mitglieder und Gruppen aus `log.treibhausdonaufeld.at` |
| `backend/app/worker.py` | Versand-Warteschlange, Nachfragen an MieterInnen, Info über geänderte Dringlichkeit |
| `backend/app/db.py`, `config.py` | SQLite-Speicher, Einstellungen aus Umgebungsvariablen (siehe `.env.example`) |
