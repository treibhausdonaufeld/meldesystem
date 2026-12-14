# Putzsystem – Plan (Entwurf)

Erweiterung des Meldesystems um ein Putzsystem: Raumgruppen erfassen Putztätigkeiten für ihre Räume, das System
verteilt sie zufällig (mit Vorlieben) auf alle Mitglieder, erinnert per Matrix und führt Statistik.

Stand: abgestimmt und umgesetzt (13.12.2026): `meldesystem/putz.py`, `meldesystem/ui/putzen.py`, Migration
`m0009_putzsystem`, Tests in `tests/test_putzsystem.py`. Entscheidungen stehen am Ende.

Abweichend von den Schritten unten liegt die Fachlogik in `putz.py` (statt `store_putz.py`), die Matrix-Texte direkt
dort (statt in `texts.py`), und alles kam in einem PR.

**Koordination und Verwaltung:** Gruppe **UG Reinigung** (in diesem Dokument „UG Reinigung“ oder „Koordination“).

## Anforderungen (aus der Anfrage)

1. **Tätigkeiten erfassen:** Alle Mitglieder einer Gruppe, die einem Raum zugeordnet ist, können Putztätigkeiten für
   diesen Raum anlegen und bearbeiten. Felder: Titel (kurz), Beschreibung, geschätzte Dauer, Häufigkeit, benötigtes
   Material.
2. **Material:** Auswahl aus einer Liste, neues Material kann direkt beim Erfassen angelegt werden. Mit
   **Lagerbestand**; Mitglieder können **fehlendes oder kaputtes Material melden**.
3. **Häufigkeit:** variables Zeitintervall (z. B. alle 10 Tage), **wöchentlich an einem Wochentag** (z. B. „jeden
   Freitag“, „jeden zweiten Montag“), **monatlich** („einmal im Monat“) oder **„Minga“** = nur bei einer gemeinsamen
   Putzaktion, die eigens aktiviert wird.
4. **Verteilung:** zufällig auf **alle Personen im Haus** (pro Person, nicht pro Haushalt), außer ausgenommenen und
   pausierenden. Vorlieben im Profil (Material, z. B. Staubsauger; Räume; Tätigkeiten) erhöhen die Wahrscheinlichkeit.
   Nur **Gemeinschaftsräume**, keine Wohnungen.
5. **Startseite:** „Anstehende Putzdienste“; Dienste können abgelehnt werden und gehen dann an jemand anderen.
   Planung mindestens **7 Tage im Voraus**.
6. **Erledigt melden:** mit optional korrigierter Dauer (vorausgefüllt mit der Schätzung).
7. **Statistik:** wer wann was geputzt hat; Summe der Dauer je Person, je Raum, je Tätigkeit.
8. **Matrix:** Nachricht, sobald das System dich eingetragen hat; Erinnerung bei überfälligen Diensten.
11. **Transparenz:** Alle sehen alle offenen Dienste und können sie übernehmen; die App zeigt standardmäßig die eigenen.
9. **Ausnahmen:** grundsätzlich helfen alle mit. Jede Person kann sich selbst **pausieren**; eine echte **Ausnahme**
   setzt nur die UG Reinigung.
10. **Putzmeldung:** Über „Neue Meldung“ kann auch Putzbedarf gemeldet werden. Die Meldung geht an die UG Reinigung
    (nicht an die Hausmeisterei); sie macht daraus eine regelmäßige Tätigkeit oder vergibt sie einmalig an eine Gruppe,
    eine bestimmte Person oder eine zufällige Person.

## Was schon da ist und wiederverwendet wird

| Vorhanden | Verwendung im Putzsystem |
| --- | --- |
| `rooms`, `room_groups`, `memberships` (aus `log.treibhausdonaufeld.at`) | Wer darf Tätigkeiten für welchen Raum erfassen |
| `persons` (aktiv, `source='org'`, Vollmitglied) | Pool der Personen, auf die verteilt wird |
| `documents` + `outbox` + `worker.versende()` | Matrix-Nachrichten (Eintragung, Erinnerung) mit Wiederholung bei Fehlern |
| `matrix.Matrix.direktnachricht()` | Direktnachricht an die Person |
| Nachtruhe (`persons.quiet_*`), `outbox.not_before` | Nachrichten nicht in der Nacht zustellen |
| `worker.schleife()` | neue Aufgaben `putz_planen`, `putz_erinnern` |
| nummerierte Migrationen | neue Migration `m0009_putzsystem.py` |
| `ui/layout.seite()` + `_nav()` | neuer Navigationsbereich „Putzen“ |

Neu ist eine Funktion `store.raeume_als_mitglied(pid)`: alle Räume, deren Gruppen (`room_groups`) die Person als
Mitglied hat (beliebige Rolle). Das bestehende `raeume_von()` liefert nur Räume, für die jemand Ansprechperson ist.

**Org-API (`org.py`):** Zusätzlich zum bisherigen Abgleich ruft `org.py` `GET /api/v1/members?authentik_group=Mitglieder`
ab und setzt bei diesen Personen `persons.member_kind='mitglied'`, bei allen anderen `''`
(Gruppenname einstellbar: `PUTZ_MITGLIEDER_GRUPPE`, Standard `Mitglieder`). Nur sie kommen in den Putz-Pool. Liefert die
API den Filter nicht (Antwort gleich der ungefilterten Liste oder Fehler), bleibt der bisherige Stand und es gibt eine
Warnung im Log. Gemeinschaftsräume liefert schon heute `GET /api/v1/rooms` (`kind=community`).

## Datenmodell (Migration `m0009_putzsystem.py`)

```sql
CREATE TABLE materials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,   -- "Staubsauger", "Wischmopp", "Glasreiniger"
    kind TEXT NOT NULL DEFAULT 'verbrauch',     -- verbrauch (Reiniger, Müllsäcke) | geraet (Staubsauger, Leiter)
    unit TEXT NOT NULL DEFAULT 'Stück',         -- Stück | Flasche | Rolle | Packung
    stock INTEGER,                              -- Bestand (NULL = wird nicht gezählt)
    min_stock INTEGER,                          -- darunter: auf die Einkaufsliste
    state TEXT NOT NULL DEFAULT 'ok',           -- ok | knapp | leer | kaputt (aus Meldungen und Bestand)
    active INTEGER NOT NULL DEFAULT 1,
    created_by TEXT REFERENCES persons(id) ON DELETE SET NULL,
    created REAL NOT NULL
);
CREATE TABLE material_stock_events (            -- jede Bestandsänderung, nur ergänzen
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    material_id INTEGER NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    at REAL NOT NULL,
    person_id TEXT REFERENCES persons(id) ON DELETE SET NULL,
    delta INTEGER NOT NULL,                     -- +6 eingekauft, -1 verbraucht, oder Inventur
    kind TEXT NOT NULL,                         -- eingekauft | verbraucht | inventur (nur UG Reinigung)
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE material_reports (                 -- „fehlt / leer / kaputt“ von Mitgliedern
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    material_id INTEGER NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    person_id TEXT REFERENCES persons(id) ON DELETE SET NULL,
    at REAL NOT NULL,
    problem TEXT NOT NULL,                      -- fehlt | leer | kaputt
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'offen',       -- offen | erledigt
    done_by TEXT REFERENCES persons(id) ON DELETE SET NULL,
    done_at REAL
);

CREATE TABLE cleaning_tasks (                   -- Putztätigkeit eines Raums
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room TEXT NOT NULL REFERENCES rooms(name) ON DELETE CASCADE ON UPDATE CASCADE,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',       -- kurz, was zu tun ist
    instructions TEXT NOT NULL DEFAULT '',      -- ausführliche Anleitung (Markdown): Schlüssel, Mittel, Reihenfolge
    minutes INTEGER NOT NULL,                   -- geschätzte Dauer
    freq TEXT NOT NULL DEFAULT 'interval',      -- interval | weekly | monthly | minga | once
    interval_days INTEGER,                      -- interval: alle N Tage
    weekday INTEGER,                            -- weekly: 0 = Montag … 6 = Sonntag
    every_weeks INTEGER NOT NULL DEFAULT 1,     -- weekly: jede / jede 2. / … Woche
    month_rule TEXT,                            -- monthly: 'any' (irgendwann im Monat) | 'day:15' | 'first:4' (erster Freitag) | 'last:4'
    window TEXT NOT NULL DEFAULT 'tag',         -- tag (fester Tag) | woche (Mo–So, fällig Sonntag) | monat
    ticket_id TEXT REFERENCES tickets(id) ON DELETE SET NULL ON UPDATE CASCADE,  -- aus einer Putzmeldung entstanden
    active INTEGER NOT NULL DEFAULT 1,          -- deaktivieren statt löschen (Statistik bleibt)
    created_by TEXT REFERENCES persons(id) ON DELETE SET NULL,
    created REAL NOT NULL,
    updated REAL
);
CREATE TABLE cleaning_task_materials (
    task_id INTEGER NOT NULL REFERENCES cleaning_tasks(id) ON DELETE CASCADE,
    material_id INTEGER NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    PRIMARY KEY (task_id, material_id)
);

CREATE TABLE mingas (                           -- gemeinsame Putzaktion
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,                        -- "Frühjahrsputz"
    date TEXT NOT NULL,                         -- JJJJ-MM-TT
    status TEXT NOT NULL DEFAULT 'geplant',     -- geplant | aktiv | abgeschlossen | abgesagt
    created_by TEXT REFERENCES persons(id) ON DELETE SET NULL,
    created REAL NOT NULL
);
CREATE TABLE minga_rooms (                      -- leer = alle Räume
    minga_id INTEGER NOT NULL REFERENCES mingas(id) ON DELETE CASCADE,
    room TEXT NOT NULL REFERENCES rooms(name) ON DELETE CASCADE,
    PRIMARY KEY (minga_id, room)
);

CREATE TABLE minga_people (                     -- „Ich bin dabei“
    minga_id INTEGER NOT NULL REFERENCES mingas(id) ON DELETE CASCADE,
    person_id TEXT NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    PRIMARY KEY (minga_id, person_id)
);

CREATE TABLE cleaning_duties (                  -- ein konkreter Putzdienst
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES cleaning_tasks(id) ON DELETE CASCADE,
    minga_id INTEGER REFERENCES mingas(id) ON DELETE CASCADE,
    person_id TEXT REFERENCES persons(id) ON DELETE SET NULL,  -- NULL = unverteilt (Minga) oder niemand gefunden
    group_name TEXT REFERENCES groups(name) ON DELETE SET NULL, -- an eine Gruppe vergeben (Putzmeldung): ein Mitglied übernimmt
    ticket_id TEXT REFERENCES tickets(id) ON DELETE SET NULL ON UPDATE CASCADE, -- einmaliger Dienst aus einer Putzmeldung
    due TEXT NOT NULL,                          -- Fälligkeitstag JJJJ-MM-TT (bei 'monthly any': letzter Tag des Monats)
    earliest TEXT,                              -- frühestens ab (Zeitfenster, z. B. Monatsanfang)
    status TEXT NOT NULL DEFAULT 'geplant',     -- geplant | erledigt | beanstandet | verpasst | ausgefallen (Minga abgeschlossen)
    overdue_at TEXT,                            -- ab hier überfällig: due + 50 % des Abstands zum nächsten Termin
    close_at TEXT,                              -- hier als verpasst geschlossen: nächster planmäßiger Termin
    assigned_at REAL,
    notified_at REAL,
    done_at REAL,
    done_by TEXT REFERENCES persons(id) ON DELETE SET NULL,
    minutes INTEGER,                            -- tatsächliche Dauer (sonst Schätzung übernommen)
    note TEXT NOT NULL DEFAULT '',
    reminded_at REAL,
    reminders INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX cleaning_duties_person ON cleaning_duties(person_id, status, due);
CREATE INDEX cleaning_duties_task ON cleaning_duties(task_id, due);

CREATE TABLE cleaning_declines (                -- wer hat abgelehnt (bekommt den Dienst nicht wieder)
    duty_id INTEGER NOT NULL REFERENCES cleaning_duties(id) ON DELETE CASCADE,
    person_id TEXT NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    at REAL NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (duty_id, person_id)
);

CREATE TABLE cleaning_task_files (              -- Fotos und Dateien zur Anleitung einer Tätigkeit
    task_id INTEGER NOT NULL REFERENCES cleaning_tasks(id) ON DELETE CASCADE,
    file_id TEXT NOT NULL REFERENCES files(id),
    name TEXT NOT NULL,
    mime TEXT NOT NULL,
    uploaded_by TEXT REFERENCES persons(id) ON DELETE SET NULL,
    at REAL NOT NULL,
    PRIMARY KEY (task_id, file_id)
);

CREATE TABLE cleaning_duty_comments (           -- Kommentare und Beanstandungen zu einem Dienst
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    duty_id INTEGER NOT NULL REFERENCES cleaning_duties(id) ON DELETE CASCADE,
    person_id TEXT REFERENCES persons(id) ON DELETE SET NULL,
    at REAL NOT NULL,
    text TEXT NOT NULL,
    failed INTEGER NOT NULL DEFAULT 0           -- 1 = „nicht ordentlich erledigt“
);

CREATE TABLE cleaning_blackouts (               -- Sperrzeiten ohne Putzplan (Weihnachten, Sommerpause)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    date_from TEXT NOT NULL,                    -- JJJJ-MM-TT
    date_until TEXT NOT NULL,
    created_by TEXT REFERENCES persons(id) ON DELETE SET NULL,
    created REAL NOT NULL
);

CREATE TABLE cleaning_duty_events (             -- Verlauf je Dienst, nur ergänzen
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    duty_id INTEGER NOT NULL REFERENCES cleaning_duties(id) ON DELETE CASCADE,
    at REAL NOT NULL,
    who TEXT NOT NULL,
    kind TEXT NOT NULL,                         -- eingetragen | abgelehnt | übernommen | erinnert | erledigt | beanstandet | umverteilt
    text TEXT NOT NULL DEFAULT ''
);

CREATE TABLE cleaning_prefs (                   -- Vorlieben im Profil
    person_id TEXT NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,                         -- material | room | task
    ref TEXT NOT NULL,                          -- materials.id | rooms.name | cleaning_tasks.id
    mode TEXT NOT NULL DEFAULT 'gern',          -- gern (bevorzugt) | nicht (kann/will ich nicht: wird nie zugeteilt)
    PRIMARY KEY (person_id, kind, ref)
);

ALTER TABLE persons ADD COLUMN cleaning_exempt INTEGER NOT NULL DEFAULT 0;      -- nur UG Reinigung
ALTER TABLE persons ADD COLUMN cleaning_exempt_reason TEXT NOT NULL DEFAULT '';
ALTER TABLE persons ADD COLUMN cleaning_exempt_until TEXT;   -- optional befristet (JJJJ-MM-TT)
ALTER TABLE persons ADD COLUMN cleaning_exempt_by TEXT;      -- wer aus der UG Reinigung
ALTER TABLE persons ADD COLUMN cleaning_pause_from TEXT;     -- selbst gesetzte Pause (JJJJ-MM-TT)
ALTER TABLE persons ADD COLUMN cleaning_pause_until TEXT;

ALTER TABLE persons ADD COLUMN member_kind TEXT NOT NULL DEFAULT '';  -- 'mitglied' = in authentik-Gruppe „Mitglieder“

ALTER TABLE tickets ADD COLUMN kind TEXT NOT NULL DEFAULT 'schaden';  -- schaden | putz
```

Startmaterialien werden in der Migration angelegt: Staubsauger, Wischmopp, Besen, Putzlappen, Allzweckreiniger,
Glasreiniger, WC-Reiniger, Leiter, Müllsäcke.

## Verteilung (Planer)

Neue Aufgabe `putz_planen()` in `worker.schleife()`, läuft höchstens einmal pro Stunde (Zeitstempel in `kv`).

**Was wird geplant:** Für jede aktive Tätigkeit mit `freq` in `interval`, `weekly`, `monthly`:

- `interval`: nächster Termin = letzter Dienst (erledigt oder geplant) + `interval_days`; gibt es noch keinen,
  heute + Vorlauf
- `weekly`: nächster passender Wochentag (bei `every_weeks > 1` im richtigen Wochenabstand zum letzten Dienst)
- `monthly`: `day:15` = am 15., `first:4`/`last:4` = erster/letzter Freitag; `any` (Voreinstellung) = Zeitfenster
  ganzer Monat (`earliest` = 1., `due` = Monatsletzter), die Person putzt irgendwann im Monat
- **Zeitfenster** (`window`): wöchentliche und 14-tägige Tätigkeiten haben standardmäßig das Fenster „diese Woche“
  (`earliest` = Montag, `due` = Sonntag); „fester Tag“ ist wählbar, wenn es auf den Tag ankommt (z. B. Mülltonnen am
  Freitag). Erledigt werden kann ab `earliest`, überfällig und verpasst rechnen ab `due`.
- **Sperrzeiten:** fällt ein Termin (bzw. das ganze Fenster) in eine Sperrzeit der UG Reinigung, wird er ausgelassen;
  der nächste Termin kommt regulär nach der Sperrzeit. Wird eine Sperrzeit nachträglich angelegt, werden schon
  eingetragene Dienste darin abgesagt (Matrix-Info an die Personen).
- Termine werden bis zum **Planungshorizont** (Standard 14 Tage) angelegt, aber **nie näher als der Vorlauf**
  (`PUTZ_VORLAUF_TAGE`, Standard 7): ein Dienst ist frühestens 7 Tage nach der Eintragung fällig
- je Tätigkeit höchstens ein noch nicht fälliger Dienst; der vorige darf noch offen (überfällig) sein, bis er beim
  nächsten Termin als verpasst geschlossen wird – so stauen sich keine Dienste

**Wer kommt in Frage:** alle aktiven **Mitglieder** des Hauses (`persons.source='org'`, `active=1`,
`member_kind='mitglied'`, also authentik-Gruppe „Mitglieder“), unabhängig von der Raumgruppe; neue Mitglieder sofort;
nicht ausgenommen (oder Ausnahme abgelaufen), nicht pausiert am Fälligkeitstag, ohne Ablehnung für genau diesen Dienst,
ohne „nicht“-Eintrag für Tätigkeit, Raum oder benötigtes Material.

Keine Obergrenze pro Person (vielleicht später).

**Gewichtete Zufallsauswahl:**

```
gewicht = fairness × vorliebe
fairness = 1 / (1 + geplante_und_erledigte_minuten_letzte_8_wochen / durchschnitt_aller)
vorliebe = 1 + 1.0 × (Material der Tätigkeit ist bevorzugt)
             + 1.0 × (Raum ist bevorzugt)
             + 2.0 × (Tätigkeit ist bevorzugt)
```

- Fairness sorgt dafür, dass sich die Minuten über die Zeit angleichen; Vorlieben verschieben nur die
  Wahrscheinlichkeit, niemand bekommt *nur* seine Lieblingsarbeit oder wird verschont.
- Pro Person höchstens ein Dienst am selben Tag (sonst nächste Person).
- Neue Mitglieder sind sofort im Pool. Damit sie nicht gleich alles bekommen, zählen für die Wochen vor ihrem Eintritt
  die Durchschnittsminuten (neutraler Start).
- Faktoren als Konstanten in `domain.py`, damit sie nach den ersten Wochen leicht nachjustiert werden können.
- Zufall über `random.Random`, in Tests mit festem Startwert.

Nach der Eintragung: Matrix-Nachricht an die Person (siehe unten), Verlaufseintrag „eingetragen“.

## Ablehnen und Weitergeben

- Auf der Startseite und auf der Dienstseite: **„Kann ich nicht“** mit optionalem Grund.
- Der Dienst geht sofort per gleicher Gewichtung an jemand anderen (ohne alle, die ihn schon abgelehnt haben).
  Fälligkeit bleibt; die neue Person bekommt eine Matrix-Nachricht mit Hinweis „weitergegeben“.
- Liegt die Fälligkeit dann weniger als 3 Tage entfernt (oder ist sie schon vorbei), wird sie **verschoben** auf
  heute + 3 Tage (damit niemand einen Dienst für morgen aufgedrückt bekommt); Überfällig- und Schließtermin rücken mit.
- Findet sich niemand mehr: `person_id = NULL`, Hinweis an die Putz-Koordination (siehe Rollen) und in den
  Matrix-Kanal der Raumgruppe (`groups.matrix_room`).
- Ablehnungen sind vorerst **nicht begrenzt**; sie sind für die UG Reinigung sichtbar, ohne Strafe in der Verteilung.

## Erledigt melden

- Knopf **„Erledigt“** am Dienst; Dialog mit Dauer (vorausgefüllt mit der Schätzung, änderbar) und optionaler Notiz.
- Melden darf **jede Person** („Ich habe das gemacht“), Dienste sind transparent: `done_by` hält fest, wer es
  wirklich war; die Statistik zählt `done_by`. Die eingetragene Person bekommt eine kurze Info.
- Auch **überfällige Dienste** können noch erledigt werden, bis sie geschlossen sind.

## Überfällig und verpasst

```
due ─────────── overdue_at ─────────── close_at (= nächster planmäßiger Termin)
   fällig, alles gut   │ überfällig, Erinnerungen   │ verpasst, geschlossen
                 due + 50 % des Abstands
```

- **Überfällig** ist ein Dienst, wenn 50 % der Zeit bis zum nächsten planmäßigen Termin vergangen sind
  (wöchentlich: 3–4 Tage nach Fälligkeit; monatlich „irgendwann“: Mitte des Folgemonats).
- Bis zum Schließen kann er noch erledigt werden.
- Beim nächsten planmäßigen Termin wird er als **verpasst** gezählt und geschlossen (zählt in der Statistik, ohne
  Strafe in der Verteilung); der neue Dienst ist dann schon eingetragen.
- Tätigkeiten ohne nächsten Termin (einmalig aus Putzmeldung): überfällig nach 50 % der Zeit zwischen Vergabe und
  Fälligkeit nach der Fälligkeit, verpasst nach der doppelten Zeit; dann zurück an die UG Reinigung.
- Der nächste Termin der Tätigkeit rechnet ab dem Erledigt-Tag (nicht ab dem geplanten Tag).

## Übernehmen und Zuteilen

- **Kein eigener Tausch:** jede Person kann jeden offenen Dienst einer anderen Person von sich aus **übernehmen**
  („Übernehmen“); die bisher eingetragene Person bekommt eine Info und ist frei.
- Andere Personen **zuteilen** kann nur die UG Reinigung (in `/putzen/koordination`), Mitglieder nicht.

## Kontrolle: Kommentare und Beanstandung

- Zu jedem Dienst können die **UG Reinigung** und die **Mitglieder der Raumgruppe** des Raums kommentieren
  (z. B. „Bitte auch hinter dem Kühlschrank“).
- Sie können einen erledigten Dienst als **„nicht ordentlich erledigt“** markieren (mit Kommentar, Status
  `beanstandet`). Die Person, die ihn erledigt hat, bekommt eine Matrix-Nachricht mit dem Kommentar.
- Kommentare und Beanstandungen sind für alle sichtbar (Transparenz) und stehen im Verlauf des Dienstes.
- Weicht die korrigierte Dauer mehrmals deutlich von der Schätzung ab, zeigt die Tätigkeitsseite den Mittelwert als
  Vorschlag zum Anpassen (keine automatische Änderung).

## Minga (gemeinsame Putzaktion)

- Tätigkeiten mit Häufigkeit „Minga“ werden nie automatisch geplant.
- Die UG Reinigung legt eine Minga an (Titel, Datum, optional Räume) und **aktiviert** sie. Beim Anlegen wählt sie:
  - **„Anlegen und verteilen“:** für alle Minga-Tätigkeiten der gewählten Räume entstehen Dienste, zufällig verteilt
    wie oben (Vorlieben und Fairness), auf die Angemeldeten („Ich bin dabei“), ohne Anmeldungen auf alle
  - **„Nur anlegen“:** die Dienste entstehen unverteilt (`person_id = NULL`)
- **Am Tag selbst leicht änderbar:** eine Minga-Seite (handytauglich) mit allen Diensten; jede Person kann einen
  unverteilten Dienst mit einem Klick nehmen („Mach ich“), tauschen oder abgeben, die UG Reinigung kann frei
  umverteilen. Erledigt wird direkt dort abgehakt.
- Matrix: Ankündigung an alle Beteiligten und in die Gruppen-Kanäle der Räume; beim Verteilen erfährt jede Person ihre
  Minga-Aufgaben.
- Nach der Minga: UG Reinigung schließt sie ab; nicht erledigte Dienste werden „ausgefallen“ (nicht „verpasst“).

## Putzmeldung (über „Neue Meldung“)

- Im Formular `/neu` oben die Wahl **„Schaden / Störung“ | „Putzbedarf“** (nur in der Web-App; Matrix-Bot und Email
  bleiben Schadensmeldungen). Putzbedarf: Raum (nur Gemeinschaftsräume), Titel, Beschreibung, Fotos.
- Gespeichert als normale Meldung mit `tickets.kind='putz'` und eigener Ticketnummer (gleiche Nummernfolge), damit
  Verlauf, Fotos, Nachrichten an die meldende Person und „erledigt“ wie gewohnt funktionieren.
- **Zuständig ist die UG Reinigung**, nicht die Hausmeisterei: Putzmeldungen erscheinen nicht in „Alle Meldungen“ der
  Hausmeisterei, sondern unter `/putzen/meldungen`. Matrix-Hinweis in den Kanal der UG Reinigung.
- Die UG Reinigung entscheidet je Meldung:
  1. **Regelmäßige Tätigkeit anlegen:** Formular vorausgefüllt (Raum, Titel, Beschreibung), mit Häufigkeit und Material
     ergänzen; die Tätigkeit merkt sich die Meldung (`cleaning_tasks.ticket_id`). Optional sofort einen ersten Dienst.
  2. **Einmalig vergeben** (Tätigkeit mit `freq='once'`, ein Dienst mit Fälligkeit und Dauer) an
     - eine **Gruppe**: Nachricht in den Matrix-Kanal der Gruppe, ein Mitglied übernimmt („Mach ich“); übernimmt
       niemand innerhalb von `PUTZ_GRUPPE_TAGE` (Standard 3), geht sie **zurück an die UG Reinigung**
     - eine **bestimmte Person**
     - eine **zufällige Person** (gleiche Gewichtung wie der Planer; hier gilt der 7-Tage-Vorlauf nicht, die UG
       Reinigung wählt die Fälligkeit)
  3. **Ablehnen / erledigt ohne Dienst** mit Notiz (z. B. „schon geputzt“, „kein Putzthema, an Hausmeisterei“ –
     Umwandeln in eine Schadensmeldung per Knopf).
- Wird der einmalige Dienst erledigt, wird die Meldung automatisch erledigt und die meldende Person informiert
  (wie bei den bestehenden Meldungen, mit Konfetti).
- Sichtbarkeit wie bei Schadensmeldungen: meldende Person, Mitbewohner*innen des Tops, UG Reinigung. Daraus
  entstandene Dienste sind wie alle Dienste für alle sichtbar.

## Material und Lager

- **Ein zentrales Lager:** die **Viertelkammer** (ein Raum aus der Raumliste; einstellbar in der App, Startwert
  `PUTZ_LAGER_RAUM=Viertelkammer`). Je Material Einheit, Bestand und Mindestbestand (bei Geräten nur Zustand).
- Den Bestand pflegt **die UG Reinigung** (eingekauft, verbraucht, Inventur); jede Änderung steht in
  `material_stock_events`. Kostenersatz und Belege sind **nicht** Teil dieser App.
- **Fehlendes Material melden:** überall, wo Material angezeigt wird (Dienst, Tätigkeit, Materialliste), ein Knopf
  **„Fehlt / leer / kaputt“** mit optionaler Notiz. Mehrere Meldungen zum selben Material werden gebündelt.
  Matrix-Hinweis an die UG Reinigung.
- **Einkaufsliste** für die UG Reinigung: alles unter Mindestbestand oder als leer/fehlt gemeldet; „Eingekauft“
  erhöht den Bestand und erledigt die Meldungen.
- Bei einem Dienst, dessen Material als fehlend/kaputt gemeldet ist, steht ein Hinweis („⚠ Staubsauger kaputt
  gemeldet“), damit niemand umsonst losgeht; Ablehnen mit Grund „Material fehlt“ ist dann ein Klick.

## Benachrichtigungen per Matrix

Über die bestehende Warteschlange (`store.dokument_anlegen(...)` mit `empfaenger_id`), neuer Dokument-Typ `putz`:
Matrix bevorzugt, ohne Matrix-ID Email. Nachtruhe wird über `nicht_vor` beachtet.

| Anlass | Text (Beispiel) |
| --- | --- |
| eingetragen | „🧹 Du bist für *Küche: Kühlschrank auswischen* am Do, 24.12. eingetragen (ca. 30 min, Material: Putzlappen, Allzweckreiniger). Erledigt melden oder ablehnen: <Link>“ |
| weitergegeben | wie oben, mit „(weitergegeben, weil die ursprünglich eingetragene Person nicht kann)“ |
| überfällig | „⏰ *Küche: Kühlschrank auswischen* war am 24.12. fällig. Schon erledigt? Dann bitte kurz melden: <Link>“ |
| niemand gefunden | an die UG Reinigung und den Gruppen-Kanal |
| neue Putzmeldung | in den Kanal der UG Reinigung |
| an Gruppe vergeben | in den Kanal der Gruppe: „Wer übernimmt …? <Link>“ |
| Minga verteilt | Direktnachricht mit den eigenen Aufgaben und Ankündigung in den Gruppen-Kanälen |

**Erinnerungen** (`putz_erinnern()` in der Schleife): sobald ein Dienst überfällig ist (`overdue_at`), dann
**täglich in der Früh um 7:00** bis zum Schließen (einmal am Tag; endet die Nachtruhe einer Person später, kommt die
Erinnerung erst dann). Die Uhrzeit stellt die **UG Reinigung in der App** ein (`/putzen/koordination` →
Einstellungen, gespeichert in `kv` als `putz.erinnerung_uhrzeit`); `PUTZ_ERINNERUNG_UHRZEIT` ist nur der Startwert. Danach wird er als verpasst geschlossen (siehe oben).
Optional (eigene Einstellung im Profil): Erinnerung am Vortag.

Die Texte kommen in `texts.py`, wie die bestehenden Nachrichten.

## Rollen und Rechte

| Wer | Darf |
| --- | --- |
| alle Mitglieder | alle Dienste sehen; eigene ablehnen; jeden Dienst übernehmen oder als erledigt melden; Vorlieben im Profil; sich selbst pausieren; Putzbedarf melden; fehlendes Material melden, Verbrauch eintragen; die ganze Statistik sehen; Material anlegen |
| Mitglieder einer Raumgruppe | Tätigkeiten der Gemeinschaftsräume dieser Gruppe anlegen, bearbeiten, deaktivieren (sofort aktiv, ohne Freigabe), mit Anleitung und Fotos; Dienste dieser Räume kommentieren und beanstanden |
| **UG Reinigung** (`PUTZ_GROUPS`, Standard `UG Reinigung`, Untergruppen eingeschlossen wie bei der Hausmeisterei) | alles oben für alle Räume, Räume ohne Gruppe sind standardmäßig ihre; Ausnahmen setzen; Sperrzeiten; Minga anlegen/aktivieren/abschließen; Dienste Personen zuteilen und umverteilen; Dienste kommentieren und beanstanden; Putzmeldungen bearbeiten; Material zusammenführen/ausblenden, Bestand pflegen, Einkaufsliste; unvergebene und überfällige Dienste sehen |

- **Pause** (selbst, höchstens 12 Wochen am Stück): „Ich putze nicht von … bis …“, z. B. Urlaub, Krankheit. Bereits eingetragene Dienste in der Pause
  werden beim Setzen automatisch weitergegeben (wie Ablehnen).
- **Ausnahme** (nur UG Reinigung): mit Grund, optional befristet; wird im Profil der Person angezeigt.
- Prüfung über `store.ist_putz_admin(p)`, gleiche Logik wie `ist_hm()` mit `PUTZ_GROUPS`.

## Oberfläche

Neuer Navigationsbereich **„🧹 Putzen“** in der linken Leiste (für alle):

| Seite | Inhalt |
| --- | --- |
| `/` (Startseite) | Karte **„Anstehende Putzdienste“** oben, nur die eigenen: nächste Dienste mit Raum, Tätigkeit, Fälligkeit, Dauer, Material; Knöpfe „Erledigt“ und „Kann ich nicht“. Überfällige rot markiert. Link „Alle offenen Dienste“. |
| `/putzen/alle` | **Alle offenen Dienste** im Haus (Filter Raum, Tätigkeit, Person, unverteilt/überfällig), mit „Übernehmen“ und „Hab ich gemacht“ |
| `/putzen/dienst/<id>` | ein Dienst: Tätigkeit mit Anleitung und Fotos, Material (mit Lagerort Viertelkammer und Zustand), Verlauf, Kommentare, Beanstandung |
| `/putzen/material` | Materialliste mit Ort, Bestand, Zustand; „Fehlt / leer / kaputt“ melden; für die UG Reinigung Bestand pflegen und Einkaufsliste |
| `/putzen` | Meine Putzdienste: anstehend, überfällig, erledigt (letzte 3 Monate); offene Minga mit „Ich bin dabei“ |
| `/putzen/raeume` | Meine Gemeinschaftsräume (über Gruppenmitgliedschaft; für die UG Reinigung alle, auch die ohne Gruppe) mit ihren Tätigkeiten; Formular zum Anlegen/Bearbeiten (Titel, Beschreibung, ausführliche Anleitung, Fotos, Dauer in Minuten, Häufigkeit: „alle __ Tage“ / „jeden __ (Wochentag), jede __ Woche“ / „einmal im Monat (irgendwann / am __. / am ersten/letzten __)“ / „Minga“, Material als Mehrfachauswahl mit „+ neues Material“) |
| `/putzen/profil` | Vorlieben „gern“ und „kann ich nicht“ für Material, Räume, Tätigkeiten (Mehrfachauswahl); Pause von/bis; Erinnerung am Vortag; Anzeige einer Ausnahme |
| `/neu` | zusätzlich Wahl „Putzbedarf“ (siehe Putzmeldung) |
| `/putzen/minga/<id>` | Minga-Tag: alle Dienste, nehmen, tauschen, abhaken (handytauglich) |
| `/putzen/statistik` | siehe unten |
| `/putzen/meldungen` | nur UG Reinigung: Putzmeldungen mit den drei Entscheidungen |
| `/putzen/koordination` | nur UG Reinigung: Ausnahmen, Pausen-Übersicht, Sperrzeiten, Minga, unvergebene/überfällige Dienste, Zuteilen/Umverteilen, Material und Lager; **Einstellungen** (Uhrzeit der Erinnerung, Lagerraum, später weitere Werte wie Vorlauf und Horizont) |

## Statistik (`/putzen/statistik`)

- Zeitraum wählbar (Monat, Quartal, Jahr, frei), Filter nach Raum/Person/Tätigkeit.
- **Wer hat wann was geputzt:** Liste aller erledigten Dienste (Datum, Person, Raum, Tätigkeit, Dauer).
- **Summen:** Gesamtdauer je Person, je Raum, je Tätigkeit (Tabelle + Balken), dazu Anzahl Dienste.
- **Für alle sichtbar**, mit Namen.
- **Minga** zählt voll in die Zeit, wird aber zusätzlich getrennt ausgewiesen (Spalte/Filter „davon Minga“).
- Zusätzlich: verpasste, beanstandete und abgelehnte Dienste je Person, Ausgenommene und Pausierende gekennzeichnet, damit die
  Summen fair lesbar sind.
- CSV-Export (wie bei den Gewerken).
- Abfragen direkt in SQL über `cleaning_duties` mit `status='erledigt'` (beanstandete zählen nicht),
  Dauer = `COALESCE(minutes, task.minutes)`.

## Einstellungen (`config.py`, `.env.example`)

| Variable | Standard | Bedeutung |
| --- | --- | --- |
| `PUTZ_ENABLED` | `true` | Putzsystem ein/aus |
| `PUTZ_AUTOMATIK` | `false` | Startwert: Dienste automatisch anlegen und verteilen. Zum Start aus; die UG Reinigung sieht in der Koordination eine Vorschau und schaltet die Automatik dort ein |
| `PUTZ_VORLAUF_TAGE` | `7` | Mindestabstand zwischen Eintragung und Fälligkeit |
| `PUTZ_HORIZONT_TAGE` | `14` | wie weit im Voraus geplant wird |
| `PUTZ_ERINNERUNG_UHRZEIT` | `7` | Startwert für die Stunde der täglichen Erinnerung (danach in der App durch die UG Reinigung änderbar) |
| `PUTZ_UEBERFAELLIG_ANTEIL` | `0.5` | überfällig nach diesem Anteil der Zeit bis zum nächsten Termin |
| `PUTZ_GRUPPE_TAGE` | `3` | an eine Gruppe vergeben: so lange, bis es zurück an die UG Reinigung geht |
| `PUTZ_GROUPS` | `UG Reinigung` | Gruppe(n) der Koordination und Verwaltung |
| `PUTZ_PAUSE_MAX_WOCHEN` | `12` | längste selbst gesetzte Pause |
| `PUTZ_MITGLIEDER_GRUPPE` | `Mitglieder` | authentik-Gruppe der Personen im Putz-Pool (Filter der Org-API) |
| `PUTZ_LAGER_RAUM` | `Viertelkammer` | Startwert für den Lagerraum (danach in der App änderbar) |

## Umsetzung in Schritten (je ein PR)

1. **Datenmodell und Tätigkeiten:** Migration `m0009_putzsystem`, Mitglieder-Filter in `org.py`, Anleitung und Fotos, `store_putz.py` (Fachlogik getrennt von `store.py`,
   das schon groß ist), Seite `/putzen/raeume` mit Material-Auswahl, Tests für Rechte und Migration.
2. **Profil, Pause, Ausnahmen und Sperrzeiten:** `/putzen/profil` (gern / kann ich nicht), Ausnahmen in `/putzen/koordination`, `ist_putz_admin()`.
3. **Planer und Startseite:** `putz_planen()` mit allen Häufigkeiten, gewichtete Verteilung, Ablehnen/Weitergeben,
   Zeitfenster, Sperrzeiten, Überfällig/verpasst, Übernehmen, Kommentare/Beanstandung, Erledigt-Dialog, Karte auf `/`, `/putzen`, `/putzen/alle`. Tests mit festem Zufall und gestellter Uhr (Vorlauf, Wochentag,
   Monatsregeln, Fairness, Ablehnungen, Pause).
4. **Matrix:** Eintragungs-Nachricht, Erinnerungen, Hinweise an UG Reinigung/Gruppen-Kanal; Texte in `texts.py`.
5. **Putzmeldung:** Wahl in `/neu`, `/putzen/meldungen`, Umwandeln in Tätigkeit oder einmaligen Dienst.
6. **Material und Lager:** Bestand, Fehlt-Meldungen, Einkaufsliste, Hinweis am Dienst.
7. **Minga:** anlegen (verteilt oder unverteilt), anmelden, Minga-Tag-Seite, abschließen.
8. **Statistik:** Seite, Summen, CSV-Export.
9. **Doku:** README-Tabelle, KONZEPT.md, Beispieldaten in `beispiele.py` (für `SEED_EXAMPLES=true`).

## Start (14.12.2026)

Zum Start ist die **automatische Planung aus**: es werden keine regelmäßigen Dienste angelegt oder verteilt. Die UG Reinigung
sieht unter „Koordination Putzen“ eine **Vorschau** (je Tätigkeit erster Termin mit Fenster, die nächsten Termine, Dauer,
wie viele Personen in Frage kommen) und schaltet die Automatik dort nach einer Rückfrage ein (und bei Bedarf wieder aus;
eingetragene Dienste bleiben). Putzmeldungen, einmalige Dienste und Minga funktionieren auch ohne Automatik.

## Entscheidungen (13.12.2026)

1. Verteilt wird auf **alle Personen im Haus**, außer ausgenommenen (und pausierenden).
2. **Pause** setzt jede Person selbst; eine echte **Ausnahme** nur ein Admin der UG Reinigung.
3. Koordination und Verwaltung: Gruppe **UG Reinigung**.
4. Ablehnungen sind vorerst **nicht begrenzt**.
5. Verteilt wird **pro Person**.
6. Minga: Aufgaben werden ebenfalls zufällig verteilt und sind am Tag selbst leicht änderbar; beim Anlegen entscheidet
   die erstellende Person, ob verteilt wird oder alles unverteilt bleibt.
7. Nur **Gemeinschaftsräume**.
8. Häufigkeit zusätzlich **wöchentlich an einem Wochentag** („jeden Freitag“) und **monatlich** („einmal im Monat“).
9. **Putzmeldung** über „Neue Meldung“, zuständig UG Reinigung: regelmäßige Tätigkeit anlegen oder einmalig an Gruppe,
   bestimmte Person oder zufällige Person vergeben.
10. Ablehnung kurz vor dem Termin: der Termin wird **verschoben**; überfällige Dienste können **später noch erledigt**
    werden.
11. Verteilt wird auf **Vollmitglieder** (die Org-API wird dafür erweitert).
12. **Keine Obergrenze** pro Person (vielleicht später).
13. Profil bekommt neben „gern“ auch **„kann ich nicht“**: solche Tätigkeiten werden nie zugeteilt.
14. **Überfällig** nach 50 % der Zeit bis zum nächsten Termin; beim nächsten Termin **verpasst und geschlossen**.
15. **Transparenz:** alle sehen alle offenen Dienste, können sie übernehmen und als erledigt melden; die App zeigt
    standardmäßig die eigenen.
16. Putzmeldungen **nur über die Web-App**.
17. An eine Gruppe vergeben und niemand übernimmt: **zurück an die UG Reinigung**.
18. **Statistik für alle**, mit Namen.
19. Neue Tätigkeiten sind **sofort aktiv**, ohne Freigabe.
20. Gemeinschaftsräume ohne Gruppe: standardmäßig **UG Reinigung**.
21. **Lagerbestand** für Putzmaterial; Mitglieder können **fehlendes Material melden**.
22. Überfällige Dienste: Erinnerung **täglich um 7:00** bis zum Schließen; die Uhrzeit stellt die UG Reinigung in der
    App ein.
23. „Einmal im Monat“: irgendwann im Monat (Voreinstellung), fester Tag oder bestimmter Wochentag.
24. Wöchentliche und 14-tägige Dienste haben standardmäßig ein **Zeitfenster** „diese Woche bis Sonntag“.
25. Die UG Reinigung legt **Sperrzeiten** ohne Putzplan fest.
26. Neue Mitglieder sind **sofort** im Pool.
27. **Kein Tausch:** jede Person kann Dienste anderer von sich aus übernehmen; andere zuteilen kann nur die UG Reinigung.
28. **Pause** höchstens 12 Wochen.
29. UG Reinigung und die Raumgruppe können Dienste **kommentieren** und als **„nicht ordentlich erledigt“** markieren.
30. **Minga** zählt voll in die Zeit, wird aber getrennt ausgewiesen.
31. Tätigkeiten haben **ausführliche Anleitung und Fotos**.
32. Den **Bestand** pflegt die UG Reinigung; Kostenersatz ist nicht Teil der App.
33. **Ein zentrales Lager:** die Viertelkammer (ein Raum der Raumliste).
34. Putz-Pool = Mitglieder aus `GET /api/v1/members?authentik_group=Mitglieder`.
35. **„Nicht ordentlich erledigt“** ist für seltene Fälle gedacht; die Zeit eines beanstandeten Dienstes zählt
    **nicht** in der Statistik.
36. Der Filter `GET /api/v1/members?authentik_group=Mitglieder` funktioniert (getestet am 13.12.2026); er steht nur
    noch nicht in der OpenAPI-Beschreibung.

## Offene Fragen

Keine. Kleinere Punkte werden in den einzelnen Umsetzungs-PRs geklärt.
