# Meldesystem Treibhaus Donaufeld

Internes Meldesystem für Schäden und Störungen im Haus: Mitglieder melden über die Web-App, den Matrix-Raum
`#hausmeisterei` oder per Email; die Hausmeisterei bündelt, meldet an die Hausverwaltung (nur per Email) und hat
den ganzen Verlauf jeder Meldung an einem Ort, samt der automatisch zugeordneten Antworten der HV.

- **Konzept und Stand:** [KONZEPT.md](KONZEPT.md)
- **Übergabe für die Nextcloud-Admins (älterer Stand):** [docs/Uebergabe-Nextcloud.pdf](docs/Uebergabe-Nextcloud.pdf)

## Aufbau

Eine Python-App mit [NiceGUI](https://nicegui.io) (Oberfläche und Server in einem Prozess), SQLite als Datenbank,
Fotos und Dateien auf der Platte.

```
Browser ── NiceGUI (Seiten, Websocket) ──┬── SQLite /data/meldesystem.sqlite3 (+ Migrationen, Sicherungen in /data/backups)
                                         ├── Dateien /data/files/JJJJ/MM/TT/<id>
authentik (OIDC) ── Anmeldung            ├── log.treibhausdonaufeld.at: Mitglieder mit Top, Gruppen, Rollen (stündlich)
Matrix-Raum #hausmeisterei ── Bot        ├── Matrix-Bot: Raum lesen, Thread-Antworten, Direktnachrichten
Postfach der Hausmeisterei               └── IMAP rein, SMTP raus, Versand-Warteschlange, Nachfragen, Erinnerungen
```

| Datei | Aufgabe |
| --- | --- |
| `meldesystem/__main__.py`, `main.py` | Start (`python -m meldesystem`) |
| `meldesystem/main.py` | Dateien, Email-Eingang per HTTP, Gesundheitsprüfung, Hintergrundaufgaben |
| `meldesystem/ui/` | Oberfläche: `theme.py` (Farben, Schrift, Logo, hell/dunkel), `layout.py`, `mieter.py`, `meldung.py`, `hm.py` |
| `meldesystem/store.py` | Fachlogik: Personen, Räume und Zuständigkeit, Meldungen, Sichtbarkeit, Verlauf, HV-Emails, Zuordnung der Antworten |
| `meldesystem/texts.py` | Textvorschläge (drei Tonarten) für Emails und Nachrichten, Zusammenfassung des Verlaufs |
| `meldesystem/mailer.py` | SMTP-Versand mit Faden-Kopfzeilen, IMAP-Abruf und Zuordnung eingehender Emails |
| `meldesystem/matrix.py` | Matrix-Bot |
| `meldesystem/org.py` | Mitglieder, Gruppen und Raum-Zuständigkeit aus `log.treibhausdonaufeld.at` |
| `meldesystem/worker.py` | Versand, Nachfragen an MieterInnen, Info über geänderte Dringlichkeit |
| `meldesystem/db.py`, `migrations/` | SQLite-Zugriff und Migrationen |
| `meldesystem/sentry.py` | Fehlerberichte an Sentry (nur mit `SENTRY_DSN`) |
| `meldesystem/config.py` | Einstellungen aus Umgebungsvariablen (siehe `.env.example`) |
| `pyproject.toml`, `uv.lock` | Abhängigkeiten und Werkzeuge (Python 3.15, verwaltet mit [uv](https://docs.astral.sh/uv/)) |
| `renovate.json`, `.github/workflows/renovate.yml` | automatische Abhängigkeits-Updates per Renovate |

## Starten

```bash
cp .env.example .env      # ausfüllen, mindestens PUBLIC_URL, SESSION_SECRET, OIDC_*
docker compose up -d      # baut das Image, Daten liegen im Volume meldesystem-daten (/data), Port 8080
```

Nur zum Ausprobieren mit Docker, ohne Anmeldung und mit erfundenen Beispielen (nur auf dem eigenen Rechner):

```bash
docker run --rm -p 127.0.0.1:8080:8080 -e AUTH_ENABLED=false -e SEED_EXAMPLES=true ghcr.io/treibhausdonaufeld/meldesystem:latest
```

Fertige Images baut GitHub Actions bei jedem Push auf `main` als `ghcr.io/treibhausdonaufeld/meldesystem:latest`.
Die App braucht einen Reverse-Proxy mit HTTPS (und Websockets) davor und läuft als **ein** Prozess.

Die Anmeldung über authentik ist **standardmäßig eingeschaltet**; ohne `OIDC_CLIENT_ID` und `OIDC_CLIENT_SECRET` startet
die App dann nicht. Zum Ausprobieren gibt es den Probebetrieb ohne Anmeldung (Person links wählbar), der ausdrücklich mit
`AUTH_ENABLED=false` eingeschaltet wird. Die App startet **ohne Beispieldaten**, mit einer Platzhalter-Person der
Hausmeisterei; erfundene Beispiele gibt es zusätzlich mit `SEED_EXAMPLES=true`. Den Probebetrieb nie öffentlich erreichbar
betreiben: Jede Person kann sich dort als jede andere ausgeben.

### Lese-API für das Dashboard

`GET /api/v1/me/issues?relation=mine&status=open&limit=8` liefert die offenen Meldungen der Person, der das
Bearer-Token gehört (`Authorization: Bearer …`). Das Token stellt authentik per Token-Exchange vom Dashboard auf das
Meldesystem aus; geprüft werden Signatur (JWKS), Aussteller (`API_ISSUER`, Voreinstellung `OIDC_ISSUER`), Zielgruppe
(`API_AUDIENCE`, Voreinstellung `OIDC_CLIENT_ID`) und Ablauf. Die Person wird wie bei der Anmeldung über den
Benutzernamen zugeordnet, aber **nie angelegt**: unbekannte oder inaktive Personen bekommen `403`.

- `relation=mine` (Voreinstellung): wie „Meine Meldungen“ (selbst gemeldet, gleicher Top, zusätzliche Kontakt- oder
  Ansprechperson); `reported`: nur selbst (mit-)gemeldet; `responsible`: Meldungen in den Räumen der eigenen Gruppen.
- `status=open`: alles außer `erledigt`; `limit` 1–50; sortiert nach letzter Änderung, dann Ticketnummer.
- Die Antwort enthält nur Nummer, Titel, Stand, Dringlichkeit, Ort/Top, Zeitpunkte und Link — keine Beschreibung,
  Kontaktdaten, Notizen, Anhänge oder Maßnahmen. `API_ENABLED=false` schaltet die API ab.

```bash
uv sync                        # Python 3.15 und alle Abhängigkeiten (inkl. Entwicklungs-Werkzeuge)
uv sync -U                     # alle Pakete auf die neueste erlaubte Version aktualisieren
AUTH_ENABLED=false SEED_EXAMPLES=true uv run python -m meldesystem   # Probebetrieb mit Beispielen: http://localhost:8080
uv run pytest                  # Tests
uv run ruff check meldesystem tests main.py
```

Abhängigkeiten werden in `pyproject.toml` gepflegt (`uv add …`, `uv add --dev …`); `uv.lock` gehört ins Repository.
Nach Änderungen an den Abhängigkeiten `uv sync` ausführen, zum Aktualisieren aller Pakete `uv sync -U`; danach die
aktualisierte `uv.lock` committen. Docker und CI installieren weiterhin reproduzierbar mit `--locked` aus dieser Datei.

## Updates und Migrationen

Der Aufbau der Datenbank steht in nummerierten Migrationen (`meldesystem/migrations/m0001_initial.py`, `m0002_raeume.py`, …).
Beim Start werden fehlende Migrationen der Reihe nach angewendet, jede in einer eigenen Transaktion. Vorher wird die
Datenbank nach `/data/backups/` gesichert (die letzten `BACKUP_KEEP`); schlägt eine Migration fehl, wird sie zurückgerollt
und die App startet nicht. Update = neues Image ziehen und neu starten.

```bash
docker compose exec meldesystem python -m meldesystem.migrations status    # Stand anzeigen
docker compose exec meldesystem python -m meldesystem.migrations upgrade   # ohne Neustart anwenden
```

Neue Migration: Datei `meldesystem/migrations/m0003_kurzname.py` mit einer Funktion `up(conn)` anlegen. Migrationen werden
nie nachträglich geändert, nur ergänzt.

## Fehlerberichte an Sentry

Mit `SENTRY_DSN` in `.env` sendet die App Fehler aus HTTP-Anfragen und aus den Hintergrundaufgaben (Email, Matrix,
Organisation, Versand) an [Sentry](https://sentry.io). Auch `ERROR`-Logeinträge werden zu Sentry-Ereignissen, damit
abgefangene Fehler in den Hintergrund-Threads nicht verloren gehen. Ohne `SENTRY_DSN` ist Sentry vollständig aus.

Optional: `SENTRY_ENVIRONMENT` (Standard `production`), `SENTRY_RELEASE` (z. B. Git-Commit) und
`SENTRY_TRACES_SAMPLE_RATE` für Performance-Tracing (`0` = aus, `1` = alle Anfragen). Standardmäßig werden keine
Benutzerdaten, HTTP-Anfrageinhalte oder lokalen Variablen an Sentry gesendet.

## Automatische Abhängigkeits-Updates (Renovate)

Renovate läuft täglich über `.github/workflows/renovate.yml` und pflegt `uv.lock` (Lockfile-Pflege mit
`uv lock --upgrade`) sowie GitHub Actions und Docker-Images. Alle anstehenden Updates landen gesammelt in **einem**
Pull Request (Branch `renovate/alle-abhaengigkeiten`); darin wird auch `uv.lock` mit `uv lock --upgrade` aufgefrischt.
Neue Versionen kommen beim nächsten Lauf in denselben PR.

Renovate-PRs sind zunächst **Entwürfe**. Der Workflow `Tests und Docker-Image` prüft Tests und Image-Build; erst wenn
beides grün ist, wird der PR automatisch als bereit markiert. Schlägt ein späterer Lauf fehl, wird er wieder zum
Entwurf. Den Entwurfsstatus ändert der Workflow mit `RENOVATE_TOKEN`, weil `GITHUB_TOKEN` das nicht darf.
Automatisches Mergen ist ausgeschaltet.

Voraussetzung ist das Repository-Secret `RENOVATE_TOKEN`: ein klassischer Personal Access Token mit den Scopes
`repo` und `workflow`. Der Workflow lässt sich zusätzlich manuell über „Actions → Renovate → Run workflow“ starten.

## Aussehen

Farben, Schrift (Kumbh Sans) und Logo wie auf [neu.treibhausdonaufeld.at](https://neu.treibhausdonaufeld.at/).
Hell und dunkel wechseln automatisch mit der Systemeinstellung.

Aufbau und Bedienung folgen dem Prototyp (`christianhaake123.github.io/Meldesystem/prototyp/`): Verlauf als Kopfleiste,
abgerundeter Rahmen mit Navigation links (Umschalter „Meine Meldungen | Hausmeisterei“, Zähler, Push-Einstellung),
Kacheln für den Stand als Filter, Leisten zum Gruppieren und Sortieren, Karten mit farbigem Rand nach Dringlichkeit und
„NEU“-Marke, Stand direkt in der Liste änderbar. Die Meldung hat zwei Spalten: Beschreibung, Angaben mit Kopier-Knöpfen,
Dateien und Verlauf mit „Nächste Aktion“ links; Bearbeitungsstand (Dringlichkeit, Gewährleistung, Stand als große Knöpfe),
Gewerk, Nachrichten und Maßnahmen rechts. Drucken bzw. PDF über den Browser (eigene Druckansicht).

## Anmeldung über authentik

In authentik (`auth.treibhausdonaufeld.at`) einen OAuth2/OpenID-Provider mit Anwendung „meldesystem“ anlegen,
Redirect-URI `PUBLIC_URL/auth/callback`, Scopes `openid email profile`. Client-ID und -Secret in `.env`
(`AUTH_ENABLED=true` ist die Voreinstellung). Die angemeldete Person wird nur über den Benutzernamen einem Mitglied
zugeordnet: authentik-Name (`authentik_username` aus der Organisations-API) oder Nextcloud-Benutzername. Die Email wird
bewusst nicht zum Zuordnen benutzt, weil sie in authentik nicht bestätigt sein muss; wer über keinen der beiden Namen
gefunden wird, bekommt eine eigene Person ohne Rechte. Wer in einer Gruppe aus
`HAUSMEISTEREI_GROUPS` ist (auch über eine übergeordnete Gruppe oder das `groups`-Claim von authentik), bekommt
die Hausmeisterei-Ansicht. Mit `AUTH_ENABLED=false` läuft der Probebetrieb ohne Anmeldung: nie öffentlich betreiben.

## Organisationsstruktur, Räume und Zuständigkeit

Von `ORG_API_URL` werden stündlich `GET /api/v1/members`, `/api/v1/groups` und `/api/v1/rooms` übernommen: Name, authentik-Name,
**Top-Nummer** (`top`), Gruppen mit Obergruppe und Rolle (`coordination`, `delegate`, `member`). Wer nicht mehr
geliefert wird, bleibt für alte Meldungen erhalten, verliert aber alle Rechte.

**Räume (`GET /api/v1/rooms`):**

- **Gemeinschaftsräume** (`kind=community`) werden mit Stockwerk, Anzeigename und einem passenden Symbol angelegt, gruppiert
  nach Stockwerk. Es gibt **keine fest eingebauten Räume**: Gemeinschaftsräume kommen nur aus der API oder werden unter
  „Räume & Zuständigkeit“ von Hand angelegt. Von Hand angelegte Räume bleiben immer; Räume, die die API nicht mehr
  liefert, werden ausgeblendet (alte Meldungen behalten ihren Ort). Fest bleiben nur die Orte zum Melden: Wohnung, Balkon
  und Sonstiges.
- **Zuständige Gruppen** sind die Gruppen, die den Raum auf ihrer Seite nennen, oft mehrere. Alle sind zuständig (sehen die
  Meldungen unter „Mein Bereich“, ihre Ansprechpersonen werden informiert); die erste ist maßgeblich für die Ansprechperson
  in Emails an die HV.
- **Tops** (`kind=private`) mit ihren Bewohner*innen: Wer dort wohnt, bekommt die Top-Nummer und sieht die Meldungen aus
  der Wohnung. Beim Melden sind die Tops zur Auswahl; unter „Räume & Zuständigkeit“ steht die Liste der Tops mit Bewohner*innen.

Die zuständige Gruppe je Raum ergibt sich, mit absteigendem Vorrang, aus

1. der Hausmeisterei unter „Räume & Zuständigkeit“ (von Hand, wird nie überschrieben; zurücksetzen auf „keine“ gibt sie wieder an die API),
2. `GET /api/v1/rooms` (alle genannten Gruppen),
3. `ROOM_GROUPS` in `.env`, z. B. `{"Werkstatt": "Raumteam Werkstatt"}`,
4. automatisch: eine Gruppe, deren Name den Raum enthält („Raumteam Waschküche“ → Waschküche).

**Ansprechperson** eines Raums ist die Koordination der zuständigen Gruppe, sonst eine Delegierte Person; die Hausmeisterei
kann sie und eine Vertretung von Hand setzen. Sie wird über neue Meldungen in ihren Räumen informiert, sieht sie unter
„Mein Bereich“ und steht in Emails an die HV als Kontakt für Termine. In Wohnung und Balkon ist es die meldende Person;
Mitwohnende im selben Top sehen die Meldungen ihrer Wohnung.

**Matrix-Kanal einer Gruppe:** Bei einer neuen Meldung in einem Gemeinschaftsraum schickt der Bot zusätzlich eine Nachricht in
den Matrix-Kanal der maßgeblichen (ersten) zuständigen Gruppe, z. B. Bewegungsraum → Raumteam Bewegung →
`#rt-bewegung:treibhausdonaufeld.at`. Der Kanal kommt aus `GET /api/v1/groups` (Feld `matrix_room`); fehlt er, wird er aus
dem Gruppennamen gebildet (`MATRIX_GROUP_ROOM_TEMPLATE`, Voreinstellung `#{name}:treibhausdonaufeld.at`, Name klein, Leer-
und Sonderzeichen werden zu „-“: „Raumteam Bewegung“ → `#raumteam-bewegung:…`). Der Bot tritt dem Kanal beim ersten Senden
bei; ist der Kanal nicht öffentlich, muss das Bot-Konto eingeladen werden.

Die Matrix-ID entsteht aus `MATRIX_USER_TEMPLATE`, die Email kommt bei der Anmeldung aus authentik (oder `EMAIL_TEMPLATE`).

## Beschlüsse des Hausmeistereitreffens

- **Push bei „dringend“:** jede Person der Hausmeisterei bekommt eine Matrix-Nachricht (beim Melden und beim Hochstufen
  durch die meldende Person); Nachtruhe stellt jede Person links unter „Push“ ein, der Push kommt dann am Ende der Nachtruhe.
- **Betroffene informieren?** Nach der Erstmeldung an die HV (einzeln, gebündelt, je Gewerk) schlägt die App eine Nachricht an
  MelderIn, Mitwohnende, Ansprechperson und zusätzliche Kontaktpersonen vor, mit dem Satz zur Telefonnummer. Nichts geht automatisch raus.
- **Alternative Kontaktperson** je Meldung (Hausmeisterei) und **zusätzliche Kontaktpersonen** beim Melden.
- **Bündeln erst nach der Erstmeldung**, **Gewährleistung GU** (Markierung, eigene Gruppe, „Liste für GU“, keine Erinnerungen an
  die SAG, Erinnerung ab 31.03.2029) und ein gesperrter Knopf **„An die Reinigung weiterleiten“** (kommt später).

## Meldungen per Matrix und Email

- **Matrix:** Ein Bot-Konto liest `MATRIX_ROOM`. Jede neue Nachricht wird eine Meldung (Ort und Top werden aus dem Text erkannt),
  der Bot antwortet im Thread mit der Ticketnummer. Antworten im Thread, Antworten auf den Bot, Nachrichten mit einer
  Ticketnummer und Fotos kurz nach der eigenen Nachricht landen bei der Meldung. Nachrichten an Personen gehen als
  Direktnachricht (oder per Email, je nach gewähltem Kontaktweg). Ist `MATRIX_ROOM` leer oder ungültig (Alias unbekannt,
  kein Beitritt möglich), steht nur ein Hinweis im Log: Meldungen entstehen dann nur über die Web-App (und Email),
  Nachrichten an Personen und Gruppenkanäle verschickt der Bot weiterhin.
- **Email:** Das Postfach wird per IMAP gelesen (oder per `POST /api/inbound/email` mit `X-Inbound-Token`). Emails bekannter
  Mitglieder werden neue Meldungen (mit Eingangsbestätigung); unbekannte landen im Posteingang.

## Altbestand aus dem Postfach einlesen

Ältere Emails aus `hausmeisterei@treibhausdonaufeld.at` lassen sich als Meldungen mit vollem Verlauf übernehmen. Der
Ablauf ist dreiteilig und schreibt erst nach einer Prüfung durch die Hausmeisterei in die Datenbank:

```bash
# 1. Nur lesend exportieren (INBOX + Sent), nichts wird als gelesen markiert
uv run python -m meldesystem.mailimport export --folders INBOX,Sent --out ~/thd-mail-import/export

# 2. Fäden bilden und den Prüfplan schreiben (app-db = Kopie der produktiven SQLite)
uv run python -m meldesystem.mailimport analyze \
  --export ~/thd-mail-import/export \
  --app-db ~/thd-mail-import/app.sqlite3 \
  --hv-address admin@treibhausdonaufeld.at \
  --out ~/thd-mail-import/plan

# 3. Erst proben, dann schreiben; ohne --apply wird nichts geändert
mkdir -p ~/thd-mail-import/rehearsal-data
cp ~/thd-mail-import/app.sqlite3 ~/thd-mail-import/rehearsal-data/meldesystem.sqlite3
DATA_DIR=~/thd-mail-import/rehearsal-data \
  uv run python -m meldesystem.mailimport apply \
  --export ~/thd-mail-import/export \
  --plan ~/thd-mail-import/plan/import-plan.csv \
  --apply
```

Auf dem Server laufen Export und Plan unter `/mnt/thd-data/melde/import` (im Container `/data/import`). Dort die App
kurz stoppen und den Import als einmaligen Container starten:

```bash
docker compose stop meldesystem
docker compose run --rm --no-deps meldesystem \
  python -m meldesystem.mailimport apply \
  --export /data/import/export \
  --plan /data/import/plan/import-plan.csv \
  --apply
docker compose start meldesystem
```

`import-plan.csv` ist die Prüfliste: je Faden eine Zeile mit `action` (`skip`, `inbox`, `attach`, `new_ticket`), `ticket_id`
bei `attach`, sowie Titel, Ort, Top, Dringlichkeit und Stand. `report.html` zeigt dieselben Fäden mit Vorschauen.
Zum Import müssen `import-plan.csv` und die daneben liegende `staging.sqlite3` gemeinsam vorliegen; der Exportordner
bleibt für die Anhänge nötig. Der Import versendet nichts, legt keine `outbox`-Einträge an und setzt importierte
Meldungen standardmäßig auf `erledigt` mit `next_check=NULL`, damit keine Nachfragen an alte AbsenderInnen gehen.
Offene Importe (`status` in der Prüfliste ändern) bekommen `next_check` in der Zukunft und eine pausierte
HV-Erinnerung; beides lässt sich in der Meldung wieder anpassen. Ein erneuter Lauf ist idempotent; vor dem Schreiben
entsteht eine Sicherung unter `/data/backups/`.

`export` liest `IMAP_HOST`, `IMAP_PORT`, `IMAP_USER` und `IMAP_PASSWORD` aus der Umgebung und fragt sonst nach dem
Passwort. Die produktiven Werte stehen in `iac/services/melde/env-vars`; das Passwort nicht in die Shell-History schreiben.

Wichtig: Export und Plan enthalten personenbezogene Daten. Nur lokal bzw. unter `/mnt/thd-data/melde/import` mit
engen Rechten halten und nach der Prüfung löschen. Die drei Unterbefehle haben `--help`.

## Altbestand aus Listen einlesen (Mängelliste, Protokolle)

Mängel, die nur in Listen stehen (Mängelliste der AG Haus, Wohnungsübergabe- und Übernahmeprotokolle), kommen über
`meldesystem.listenimport` herein. Eingabe ist eine geprüfte CSV-Datei, je Mangel eine Zeile; die Spalten beschreibt
der Kopf von `meldesystem/listenimport.py`. Fotos liegen in einem Ordner daneben (Unterordner werden durchsucht).

```bash
# Probelauf: zeigt je Zeile, was passieren würde (meldende Person, Ort, Fotos), schreibt nichts
uv run python -m meldesystem.listenimport --plan ~/thd-listen-import/altbestand-plan.csv --fotos ~/thd-listen-import/fotos

# Schreiben (vorher entsteht eine Sicherung unter backups/)
uv run python -m meldesystem.listenimport --plan ~/thd-listen-import/altbestand-plan.csv --fotos ~/thd-listen-import/fotos --apply
```

Auf dem Server wie beim Mail-Import als einmaligen Container mit gestoppter App, Plan und Fotos unter
`/mnt/thd-data/melde/import` (im Container `/data/import`):

```bash
docker compose stop meldesystem
docker compose run --rm --no-deps meldesystem \
  python -m meldesystem.listenimport --plan /data/import/altbestand-plan.csv --fotos /data/import/fotos --apply
docker compose start meldesystem
```

Was der Import macht:

- **Nichts wird versendet**: keine Bestätigung, keine Matrix-Nachricht, kein Push, kein outbox-Eintrag.
- **Meldende Person**: angegeben (`meldende_person`), sonst wer im Top wohnt (`top_residents`), sonst die Hausmeisterei.
  Wohnungs-Meldungen sehen damit alle im Top unter „Meine Meldungen“, wie bei jeder anderen Meldung aus der Wohnung.
- **Nachfragen**: offene Meldungen von Bewohner*innen bekommen die erste Nachfrage „Ist das Problem gelöst?“ erst
  `--nachfrage-tage` Tage nach dem Import (Vorgabe 14), mit `--ohne-nachfrage` gar keine. Meldungen der Hausmeisterei
  und wieder geöffnete Meldungen bekommen keine Nachfrage. Der Probelauf sagt, wie viele Nachfragen ab wann anstehen.
- **Offene Meldungen** stehen auf „Gemeldet“ mit pausierter HV-Erinnerung; abgeschlossene auf „Erledigt“.
- **Zuordnen** (`aktion=zuordnen`, `meldung=<Ticketnummer>`): hängt Text und Fotos als Verlaufseintrag an eine bestehende
  Meldung, mit `wieder_oeffnen=ja` wird sie wieder geöffnet.
- **Prüfhinweise**: Zeilen mit ausgefüllter Spalte `pruefen` bleiben draußen, bis der Hinweis geklärt und gelöscht ist.
- **Wiederholbar**: Jede Zeile wird je `--kennung` (Vorgabe `altbestand`) nur einmal übernommen; ein zweiter Lauf
  überspringt Bekanntes. Der Bericht `<plan>-bericht.csv` listet je Zeile das Ergebnis.

Auch diese Liste enthält personenbezogene Daten: nicht ins Repo, nur auf dem Server mit engen Rechten, danach löschen.

## Hausverwaltung nur per Email, alles bei der Meldung

Jede Email an die HV trägt die Ticketnummer(n) im Betreff (`[2026-12-052]`), eine eigene Message-ID und verweist
auf die bisherigen Emails der Meldung (ein Faden). Optional bekommt jede Email eine eigene Antwortadresse
`hausmeisterei+2026-12-052@…` (`MAIL_PLUS_ADDRESSING=true`). Antworten der HV werden zugeordnet über
In-Reply-To/References, die Plus-Adresse, die Ticketnummer im Betreff oder im Text. Bei gebündelten Emails bekommt
jede Meldung ihren Absatz, die Vorgangsnummer der HV wird übernommen, der Stand springt auf „Gemeldet“.
Ticketnummern sind Jahr-Monat-Nummer (`2026-12-052`: Monat der Meldung, die Nummer zählt das Jahr durch). Ältere
Nummern (`07-2026-001`) wurden beim Update neu vergeben; Antworten, die noch die alte Nummer tragen, werden trotzdem
zugeordnet. Kennt die HV eine Meldung, bekommt sie beim Abschluss automatisch eine kurze Email „Erledigt: …“.
Was nicht zuzuordnen ist, steht im Posteingang und wird dort einer Meldung zugeordnet; spätere Antworten im selben
Faden landen dann von selbst dort.

## Lizenz

Der Quellcode steht unter der [GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0). Wer eine veränderte
Fassung als Web-Dienst für andere betreibt, muss deren Quellcode den Nutzenden zur Verfügung stellen.

Ausgenommen sind Name und Logos des Treibhaus Donaufeld (`meldesystem/static/logo-*.png`, `apple-touch-icon.png`,
`favicon.svg`): Sie fallen nicht unter die AGPL und dürfen für eigene Installationen nicht verwendet werden; bitte durch
eigene ersetzen. Die Schrift Kumbh Sans (`meldesystem/static/kumbh-sans-latin-wght.woff2`) steht unter der
SIL Open Font License 1.1 ([OFL-KumbhSans.txt](meldesystem/static/OFL-KumbhSans.txt)).
