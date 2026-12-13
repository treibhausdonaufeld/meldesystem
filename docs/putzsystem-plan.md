# Putzsystem – Plan (Entwurf)

Erweiterung des Meldesystems um ein Putzsystem: Raumgruppen erfassen Putztätigkeiten für ihre Räume, das System
verteilt sie zufällig (mit Vorlieben) auf alle Mitglieder, erinnert per Matrix und führt Statistik.

Stand: Entwurf zur Abstimmung, noch kein Code. Offene Fragen stehen am Ende.

## Anforderungen (aus der Anfrage)

1. **Tätigkeiten erfassen:** Alle Mitglieder einer Gruppe, die einem Raum zugeordnet ist, können Putztätigkeiten für
   diesen Raum anlegen und bearbeiten. Felder: Titel (kurz), Beschreibung, geschätzte Dauer, Häufigkeit, benötigtes
   Material.
2. **Material:** Auswahl aus einer Liste, neues Material kann direkt beim Erfassen angelegt werden.
3. **Häufigkeit:** variables Zeitintervall (z. B. alle 7, 14, 30 Tage) oder **„Minga“** = nur bei einer gemeinsamen
   Putzaktion, die eigens aktiviert wird.
4. **Verteilung:** zufällig. Vorlieben im Profil (Material, z. B. Staubsauger; Räume; Tätigkeiten) erhöhen die
   Wahrscheinlichkeit.
5. **Startseite:** „Anstehende Putzdienste“; Dienste können abgelehnt werden und gehen dann an jemand anderen.
   Planung mindestens **7 Tage im Voraus**.
6. **Erledigt melden:** mit optional korrigierter Dauer (vorausgefüllt mit der Schätzung).
7. **Statistik:** wer wann was geputzt hat; Summe der Dauer je Person, je Raum, je Tätigkeit.
8. **Matrix:** Nachricht, sobald das System dich eingetragen hat; Erinnerung bei überfälligen Diensten.
9. **Ausnahmen:** Personen können als „vom Putzdienst ausgenommen“ markiert werden; grundsätzlich helfen alle mit.

## Was schon da ist und wiederverwendet wird

| Vorhanden | Verwendung im Putzsystem |
| --- | --- |
| `rooms`, `room_groups`, `memberships` (aus `log.treibhausdonaufeld.at`) | Wer darf Tätigkeiten für welchen Raum erfassen |
| `persons` (aktiv, `source='org'`) | Pool der Personen, auf die verteilt wird |
| `documents` + `outbox` + `worker.versende()` | Matrix-Nachrichten (Eintragung, Erinnerung) mit Wiederholung bei Fehlern |
| `matrix.Matrix.direktnachricht()` | Direktnachricht an die Person |
| Nachtruhe (`persons.quiet_*`), `outbox.not_before` | Nachrichten nicht in der Nacht zustellen |
| `worker.schleife()` | neue Aufgaben `putz_planen`, `putz_erinnern` |
| nummerierte Migrationen | neue Migration `m0009_putzsystem.py` |
| `ui/layout.seite()` + `_nav()` | neuer Navigationsbereich „Putzen“ |

Neu ist eine Funktion `store.raeume_als_mitglied(pid)`: alle Räume, deren Gruppen (`room_groups`) die Person als
Mitglied hat (beliebige Rolle). Das bestehende `raeume_von()` liefert nur Räume, für die jemand Ansprechperson ist.

## Datenmodell (Migration `m0009_putzsystem.py`)

```sql
CREATE TABLE materials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,   -- "Staubsauger", "Wischmopp", "Glasreiniger"
    active INTEGER NOT NULL DEFAULT 1,
    created_by TEXT REFERENCES persons(id) ON DELETE SET NULL,
    created REAL NOT NULL
);

CREATE TABLE cleaning_tasks (                   -- Putztätigkeit eines Raums
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room TEXT NOT NULL REFERENCES rooms(name) ON DELETE CASCADE ON UPDATE CASCADE,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    minutes INTEGER NOT NULL,                   -- geschätzte Dauer
    freq TEXT NOT NULL DEFAULT 'interval',      -- interval | minga
    interval_days INTEGER,                      -- nur bei interval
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
    person_id TEXT REFERENCES persons(id) ON DELETE SET NULL,  -- NULL = niemand gefunden (an Koordination)
    due TEXT NOT NULL,                          -- Fälligkeitstag JJJJ-MM-TT
    status TEXT NOT NULL DEFAULT 'geplant',     -- geplant | erledigt | ausgefallen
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

CREATE TABLE cleaning_duty_events (             -- Verlauf je Dienst, nur ergänzen
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    duty_id INTEGER NOT NULL REFERENCES cleaning_duties(id) ON DELETE CASCADE,
    at REAL NOT NULL,
    who TEXT NOT NULL,
    kind TEXT NOT NULL,                         -- eingetragen | abgelehnt | weitergegeben | erinnert | erledigt | umverteilt
    text TEXT NOT NULL DEFAULT ''
);

CREATE TABLE cleaning_prefs (                   -- Vorlieben im Profil
    person_id TEXT NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,                         -- material | room | task
    ref TEXT NOT NULL,                          -- materials.id | rooms.name | cleaning_tasks.id
    PRIMARY KEY (person_id, kind, ref)
);

ALTER TABLE persons ADD COLUMN cleaning_exempt INTEGER NOT NULL DEFAULT 0;
ALTER TABLE persons ADD COLUMN cleaning_exempt_reason TEXT NOT NULL DEFAULT '';
ALTER TABLE persons ADD COLUMN cleaning_exempt_until TEXT;   -- optional befristet (JJJJ-MM-TT)
```

Startmaterialien werden in der Migration angelegt: Staubsauger, Wischmopp, Besen, Putzlappen, Allzweckreiniger,
Glasreiniger, WC-Reiniger, Leiter, Müllsäcke.

## Verteilung (Planer)

Neue Aufgabe `putz_planen()` in `worker.schleife()`, läuft höchstens einmal pro Stunde (Zeitstempel in `kv`).

**Was wird geplant:** Für jede aktive Tätigkeit mit `freq='interval'`:

- nächster Termin = letzter Dienst (erledigt oder geplant) + `interval_days`; gibt es noch keinen, heute + Vorlauf
- Termine werden bis zum **Planungshorizont** (Standard 14 Tage) angelegt, aber **nie näher als der Vorlauf**
  (`PUTZ_VORLAUF_TAGE`, Standard 7): ein Dienst ist frühestens 7 Tage nach der Eintragung fällig
- je Tätigkeit höchstens ein offener Dienst gleichzeitig (kein Stau bei Ausfällen)

**Wer kommt in Frage:** aktive Mitglieder (`persons.source='org'`, `active=1`), nicht ausgenommen (oder Ausnahme
abgelaufen), ohne Ablehnung für genau diesen Dienst.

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
- Faktoren als Konstanten in `domain.py`, damit sie nach den ersten Wochen leicht nachjustiert werden können.
- Zufall über `random.Random`, in Tests mit festem Startwert.

Nach der Eintragung: Matrix-Nachricht an die Person (siehe unten), Verlaufseintrag „eingetragen“.

## Ablehnen und Weitergeben

- Auf der Startseite und auf der Dienstseite: **„Kann ich nicht“** mit optionalem Grund.
- Der Dienst geht sofort per gleicher Gewichtung an jemand anderen (ohne alle, die ihn schon abgelehnt haben).
  Fälligkeit bleibt; die neue Person bekommt eine Matrix-Nachricht mit Hinweis „weitergegeben“.
- Liegt die Fälligkeit dann weniger als 3 Tage entfernt, wird sie auf heute + 3 Tage verschoben (damit niemand einen
  Dienst für morgen aufgedrückt bekommt).
- Findet sich niemand mehr: `person_id = NULL`, Hinweis an die Putz-Koordination (siehe Rollen) und in den
  Matrix-Kanal der Raumgruppe (`groups.matrix_room`).
- Ablehnungen zählen in der Statistik (nur für die Koordination sichtbar), aber ohne Strafe in der Verteilung.

## Erledigt melden

- Knopf **„Erledigt“** am Dienst; Dialog mit Dauer (vorausgefüllt mit der Schätzung, änderbar) und optionaler Notiz.
- Melden darf die eingetragene Person oder jemand, der ihn stattdessen übernommen hat („Ich habe das gemacht“):
  `done_by` hält fest, wer es wirklich war; Statistik zählt `done_by`.
- Der nächste Termin der Tätigkeit rechnet ab dem Erledigt-Tag (nicht ab dem geplanten Tag).
- Weicht die korrigierte Dauer mehrmals deutlich von der Schätzung ab, zeigt die Tätigkeitsseite den Mittelwert als
  Vorschlag zum Anpassen (keine automatische Änderung).

## Minga (gemeinsame Putzaktion)

- Tätigkeiten mit Häufigkeit „Minga“ werden nie automatisch geplant.
- Die Putz-Koordination legt eine Minga an (Titel, Datum, optional Räume) und **aktiviert** sie.
- Beim Aktivieren entstehen Dienste für alle Minga-Tätigkeiten der gewählten Räume, verteilt wie oben, aber nur auf
  die, die sich für die Minga angemeldet haben („Ich bin dabei“); ohne Anmeldungen auf alle.
- Matrix: Ankündigung an alle Beteiligten und in die Gruppen-Kanäle der Räume; am Tag selbst sieht jede Person auf
  der Startseite ihre Minga-Aufgaben.
- Nach der Minga: Koordination schließt sie ab; nicht erledigte Dienste werden „ausgefallen“.

## Benachrichtigungen per Matrix

Über die bestehende Warteschlange (`store.dokument_anlegen(...)` mit `empfaenger_id`), neuer Dokument-Typ `putz`:
Matrix bevorzugt, ohne Matrix-ID Email. Nachtruhe wird über `nicht_vor` beachtet.

| Anlass | Text (Beispiel) |
| --- | --- |
| eingetragen | „🧹 Du bist für *Küche: Kühlschrank auswischen* am Do, 24.12. eingetragen (ca. 30 min, Material: Putzlappen, Allzweckreiniger). Erledigt melden oder ablehnen: <Link>“ |
| weitergegeben | wie oben, mit „(weitergegeben, weil die ursprünglich eingetragene Person nicht kann)“ |
| überfällig | „⏰ *Küche: Kühlschrank auswischen* war am 24.12. fällig. Schon erledigt? Dann bitte kurz melden: <Link>“ |
| niemand gefunden | an die Koordination und den Gruppen-Kanal |

**Erinnerungen** (`putz_erinnern()` in der Schleife): 1 Tag nach Fälligkeit, dann alle 3 Tage, höchstens 3-mal
(`PUTZ_ERINNERUNG_TAGE`, `PUTZ_ERINNERUNG_MAX`). Danach erscheint der Dienst bei der Koordination unter „Überfällig“.
Optional (eigene Einstellung im Profil): Erinnerung am Vortag.

Die Texte kommen in `texts.py`, wie die bestehenden Nachrichten.

## Rollen und Rechte

| Wer | Darf |
| --- | --- |
| alle Mitglieder | eigene Dienste sehen, ablehnen, erledigt melden, fremde Dienste übernehmen; Vorlieben im Profil; Statistik sehen; Material anlegen |
| Mitglieder einer Raumgruppe | Tätigkeiten dieses Raums anlegen, bearbeiten, deaktivieren |
| Putz-Koordination (`PUTZ_GROUPS`, Standard: Hausmeisterei) | Ausnahmen setzen, Minga anlegen/aktivieren, Dienste von Hand umverteilen, Material zusammenführen/ausblenden, unvergebene und überfällige Dienste sehen |

Ausnahme setzen: durch die Koordination (mit Grund, optional befristet). Selbst ausnehmen nur als „Pause bis …“
(z. B. Urlaub, max. 8 Wochen) – das ist eine offene Frage.

## Oberfläche

Neuer Navigationsbereich **„🧹 Putzen“** in der linken Leiste (für alle):

| Seite | Inhalt |
| --- | --- |
| `/` (Startseite) | Karte **„Anstehende Putzdienste“** oben: nächste Dienste mit Raum, Tätigkeit, Fälligkeit, Dauer, Material; Knöpfe „Erledigt“ und „Kann ich nicht“. Überfällige rot markiert. |
| `/putzen` | Meine Putzdienste: anstehend, überfällig, erledigt (letzte 3 Monate); offene Minga mit „Ich bin dabei“ |
| `/putzen/raeume` | Meine Räume (über Gruppenmitgliedschaft) mit ihren Tätigkeiten; Formular zum Anlegen/Bearbeiten (Titel, Beschreibung, Dauer in Minuten, Häufigkeit: „alle __ Tage/Wochen“ oder „Minga“, Material als Mehrfachauswahl mit „+ neues Material“) |
| `/putzen/profil` | Vorlieben: Material, Räume, Tätigkeiten (Mehrfachauswahl); Pause/Urlaub; Erinnerung am Vortag |
| `/putzen/statistik` | siehe unten |
| `/putzen/koordination` | nur Koordination: Ausnahmen, Minga, unvergebene/überfällige Dienste, Umverteilen, Material |

## Statistik (`/putzen/statistik`)

- Zeitraum wählbar (Monat, Quartal, Jahr, frei), Filter nach Raum/Person/Tätigkeit.
- **Wer hat wann was geputzt:** Liste aller erledigten Dienste (Datum, Person, Raum, Tätigkeit, Dauer).
- **Summen:** Gesamtdauer je Person, je Raum, je Tätigkeit (Tabelle + Balken), dazu Anzahl Dienste.
- Ausgenommene Personen werden gekennzeichnet, damit die Summen fair lesbar sind.
- CSV-Export (wie bei den Gewerken).
- Abfragen direkt in SQL über `cleaning_duties` mit `status='erledigt'`, Dauer = `COALESCE(minutes, task.minutes)`.

## Einstellungen (`config.py`, `.env.example`)

| Variable | Standard | Bedeutung |
| --- | --- | --- |
| `PUTZ_ENABLED` | `true` | Putzsystem ein/aus |
| `PUTZ_VORLAUF_TAGE` | `7` | Mindestabstand zwischen Eintragung und Fälligkeit |
| `PUTZ_HORIZONT_TAGE` | `14` | wie weit im Voraus geplant wird |
| `PUTZ_ERINNERUNG_TAGE` | `3` | Abstand der Erinnerungen bei Überfälligkeit |
| `PUTZ_ERINNERUNG_MAX` | `3` | höchstens so viele Erinnerungen |
| `PUTZ_GROUPS` | `` | Gruppen der Putz-Koordination (leer = Hausmeisterei) |

## Umsetzung in Schritten (je ein PR)

1. **Datenmodell und Tätigkeiten:** Migration `m0009_putzsystem`, `store_putz.py` (Fachlogik getrennt von `store.py`,
   das schon groß ist), Seite `/putzen/raeume` mit Material-Auswahl, Tests für Rechte und Migration.
2. **Profil und Ausnahmen:** `/putzen/profil`, Ausnahmen in `/putzen/koordination`.
3. **Planer und Startseite:** `putz_planen()`, gewichtete Verteilung, Ablehnen/Weitergeben, Erledigt-Dialog,
   Karte auf `/`, `/putzen`. Tests mit festem Zufall und gestellter Uhr (Vorlauf, Fairness, Ablehnungen).
4. **Matrix:** Eintragungs-Nachricht, Erinnerungen, Hinweise an Koordination/Gruppen-Kanal; Texte in `texts.py`.
5. **Minga:** anlegen, anmelden, aktivieren, abschließen.
6. **Statistik:** Seite, Summen, CSV-Export.
7. **Doku:** README-Tabelle, KONZEPT.md, Beispieldaten in `beispiele.py` (für `SEED_EXAMPLES=true`).

## Offene Fragen

1. **Wer wird verteilt?** Vorschlag: alle aktiven Mitglieder des Hauses, egal ob in der Raumgruppe. Alternative:
   zuerst die Raumgruppe, erst bei Bedarf alle.
2. **Ausnahme selbst setzen?** Vorschlag: nur befristete Pause selbst, dauerhafte Ausnahme nur durch die Koordination.
3. **Wer ist die Putz-Koordination?** Hausmeisterei oder eine eigene Gruppe (z. B. „AG Putzen“)?
4. **Ablehnen begrenzen?** Vorschlag: keine Grenze, aber sichtbar für die Koordination.
5. **Kinder / Haushalte:** Wird pro Person oder pro Top (Haushalt) verteilt? Vorschlag: pro Person.
6. **Minga-Verteilung:** Aufgaben vorab verteilen oder vor Ort selbst nehmen lassen (Liste zum Abhaken)?
7. **Wohnungen (Tops) ausschließen:** Tätigkeiten nur für Gemeinschaftsräume (`kind='common'`)? Vorschlag: ja.
