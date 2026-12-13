# Putzsystem – Plan (Entwurf)

Erweiterung des Meldesystems um ein Putzsystem: Raumgruppen erfassen Putztätigkeiten für ihre Räume, das System
verteilt sie zufällig (mit Vorlieben) auf alle Mitglieder, erinnert per Matrix und führt Statistik.

Stand: Entwurf zur Abstimmung, noch kein Code. Entscheidungen und offene Fragen stehen am Ende.

**Koordination und Verwaltung:** Gruppe **UG Reinigung** (in diesem Dokument „UG Reinigung“ oder „Koordination“).

## Anforderungen (aus der Anfrage)

1. **Tätigkeiten erfassen:** Alle Mitglieder einer Gruppe, die einem Raum zugeordnet ist, können Putztätigkeiten für
   diesen Raum anlegen und bearbeiten. Felder: Titel (kurz), Beschreibung, geschätzte Dauer, Häufigkeit, benötigtes
   Material.
2. **Material:** Auswahl aus einer Liste, neues Material kann direkt beim Erfassen angelegt werden.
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
9. **Ausnahmen:** grundsätzlich helfen alle mit. Jede Person kann sich selbst **pausieren**; eine echte **Ausnahme**
   setzt nur die UG Reinigung.
10. **Putzmeldung:** Über „Neue Meldung“ kann auch Putzbedarf gemeldet werden. Die Meldung geht an die UG Reinigung
    (nicht an die Hausmeisterei); sie macht daraus eine regelmäßige Tätigkeit oder vergibt sie einmalig an eine Gruppe,
    eine bestimmte Person oder eine zufällige Person.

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
    freq TEXT NOT NULL DEFAULT 'interval',      -- interval | weekly | monthly | minga | once
    interval_days INTEGER,                      -- interval: alle N Tage
    weekday INTEGER,                            -- weekly: 0 = Montag … 6 = Sonntag
    every_weeks INTEGER NOT NULL DEFAULT 1,     -- weekly: jede / jede 2. / … Woche
    month_rule TEXT,                            -- monthly: 'any' (irgendwann im Monat) | 'day:15' | 'first:4' (erster Freitag) | 'last:4'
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

ALTER TABLE persons ADD COLUMN cleaning_exempt INTEGER NOT NULL DEFAULT 0;      -- nur UG Reinigung
ALTER TABLE persons ADD COLUMN cleaning_exempt_reason TEXT NOT NULL DEFAULT '';
ALTER TABLE persons ADD COLUMN cleaning_exempt_until TEXT;   -- optional befristet (JJJJ-MM-TT)
ALTER TABLE persons ADD COLUMN cleaning_exempt_by TEXT;      -- wer aus der UG Reinigung
ALTER TABLE persons ADD COLUMN cleaning_pause_from TEXT;     -- selbst gesetzte Pause (JJJJ-MM-TT)
ALTER TABLE persons ADD COLUMN cleaning_pause_until TEXT;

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
- `monthly`: `day:15` = am 15., `first:4`/`last:4` = erster/letzter Freitag; `any` = Zeitfenster ganzer Monat
  (`earliest` = 1., `due` = Monatsletzter), die Person putzt irgendwann im Monat
- Termine werden bis zum **Planungshorizont** (Standard 14 Tage) angelegt, aber **nie näher als der Vorlauf**
  (`PUTZ_VORLAUF_TAGE`, Standard 7): ein Dienst ist frühestens 7 Tage nach der Eintragung fällig
- je Tätigkeit höchstens ein offener Dienst gleichzeitig (kein Stau bei Ausfällen)

**Wer kommt in Frage:** alle aktiven Mitglieder des Hauses (`persons.source='org'`, `active=1`), unabhängig von der
Raumgruppe; nicht ausgenommen (oder Ausnahme abgelaufen), nicht pausiert am Fälligkeitstag, ohne Ablehnung für genau
diesen Dienst.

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
- Ablehnungen sind vorerst **nicht begrenzt**; sie sind für die UG Reinigung sichtbar, ohne Strafe in der Verteilung.

## Erledigt melden

- Knopf **„Erledigt“** am Dienst; Dialog mit Dauer (vorausgefüllt mit der Schätzung, änderbar) und optionaler Notiz.
- Melden darf die eingetragene Person oder jemand, der ihn stattdessen übernommen hat („Ich habe das gemacht“):
  `done_by` hält fest, wer es wirklich war; Statistik zählt `done_by`.
- Der nächste Termin der Tätigkeit rechnet ab dem Erledigt-Tag (nicht ab dem geplanten Tag).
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
- Nach der Minga: UG Reinigung schließt sie ab; nicht erledigte Dienste werden „ausgefallen“.

## Putzmeldung (über „Neue Meldung“)

- Im Formular `/neu` oben die Wahl **„Schaden / Störung“ | „Putzbedarf“** (Matrix-Bot und Email bleiben vorerst
  Schadensmeldungen, siehe offene Fragen). Putzbedarf: Raum (nur Gemeinschaftsräume), Titel, Beschreibung, Fotos.
- Gespeichert als normale Meldung mit `tickets.kind='putz'` und eigener Ticketnummer (gleiche Nummernfolge), damit
  Verlauf, Fotos, Nachrichten an die meldende Person und „erledigt“ wie gewohnt funktionieren.
- **Zuständig ist die UG Reinigung**, nicht die Hausmeisterei: Putzmeldungen erscheinen nicht in „Alle Meldungen“ der
  Hausmeisterei, sondern unter `/putzen/meldungen`. Matrix-Hinweis in den Kanal der UG Reinigung.
- Die UG Reinigung entscheidet je Meldung:
  1. **Regelmäßige Tätigkeit anlegen:** Formular vorausgefüllt (Raum, Titel, Beschreibung), mit Häufigkeit und Material
     ergänzen; die Tätigkeit merkt sich die Meldung (`cleaning_tasks.ticket_id`). Optional sofort einen ersten Dienst.
  2. **Einmalig vergeben** (Tätigkeit mit `freq='once'`, ein Dienst mit Fälligkeit und Dauer) an
     - eine **Gruppe**: Nachricht in den Matrix-Kanal der Gruppe, ein Mitglied übernimmt („Mach ich“)
     - eine **bestimmte Person**
     - eine **zufällige Person** (gleiche Gewichtung wie der Planer; hier gilt der 7-Tage-Vorlauf nicht, die UG
       Reinigung wählt die Fälligkeit)
  3. **Ablehnen / erledigt ohne Dienst** mit Notiz (z. B. „schon geputzt“, „kein Putzthema, an Hausmeisterei“ –
     Umwandeln in eine Schadensmeldung per Knopf).
- Wird der einmalige Dienst erledigt, wird die Meldung automatisch erledigt und die meldende Person informiert
  (wie bei den bestehenden Meldungen, mit Konfetti).
- Sichtbarkeit wie bei Schadensmeldungen: meldende Person, Mitbewohner*innen des Tops, UG Reinigung.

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

**Erinnerungen** (`putz_erinnern()` in der Schleife): 1 Tag nach Fälligkeit, dann alle 3 Tage, höchstens 3-mal
(`PUTZ_ERINNERUNG_TAGE`, `PUTZ_ERINNERUNG_MAX`). Danach erscheint der Dienst bei der Koordination unter „Überfällig“.
Optional (eigene Einstellung im Profil): Erinnerung am Vortag.

Die Texte kommen in `texts.py`, wie die bestehenden Nachrichten.

## Rollen und Rechte

| Wer | Darf |
| --- | --- |
| alle Mitglieder | eigene Dienste sehen, ablehnen, erledigt melden, fremde Dienste übernehmen; Vorlieben im Profil; sich selbst pausieren; Putzbedarf melden; Statistik sehen; Material anlegen |
| Mitglieder einer Raumgruppe | Tätigkeiten der Gemeinschaftsräume dieser Gruppe anlegen, bearbeiten, deaktivieren |
| **UG Reinigung** (`PUTZ_GROUPS`, Standard `UG Reinigung`, Untergruppen eingeschlossen wie bei der Hausmeisterei) | alles oben für alle Räume; Ausnahmen setzen; Minga anlegen/aktivieren/abschließen; Dienste umverteilen; Putzmeldungen bearbeiten; Material zusammenführen/ausblenden; unvergebene und überfällige Dienste sehen |

- **Pause** (selbst): „Ich putze nicht von … bis …“, z. B. Urlaub, Krankheit. Bereits eingetragene Dienste in der Pause
  werden beim Setzen automatisch weitergegeben (wie Ablehnen).
- **Ausnahme** (nur UG Reinigung): mit Grund, optional befristet; wird im Profil der Person angezeigt.
- Prüfung über `store.ist_putz_admin(p)`, gleiche Logik wie `ist_hm()` mit `PUTZ_GROUPS`.

## Oberfläche

Neuer Navigationsbereich **„🧹 Putzen“** in der linken Leiste (für alle):

| Seite | Inhalt |
| --- | --- |
| `/` (Startseite) | Karte **„Anstehende Putzdienste“** oben: nächste Dienste mit Raum, Tätigkeit, Fälligkeit, Dauer, Material; Knöpfe „Erledigt“ und „Kann ich nicht“. Überfällige rot markiert. |
| `/putzen` | Meine Putzdienste: anstehend, überfällig, erledigt (letzte 3 Monate); offene Minga mit „Ich bin dabei“ |
| `/putzen/raeume` | Meine Gemeinschaftsräume (über Gruppenmitgliedschaft) mit ihren Tätigkeiten; Formular zum Anlegen/Bearbeiten (Titel, Beschreibung, Dauer in Minuten, Häufigkeit: „alle __ Tage“ / „jeden __ (Wochentag), jede __ Woche“ / „einmal im Monat (irgendwann / am __. / am ersten/letzten __)“ / „Minga“, Material als Mehrfachauswahl mit „+ neues Material“) |
| `/putzen/profil` | Vorlieben: Material, Räume, Tätigkeiten (Mehrfachauswahl); Pause von/bis; Erinnerung am Vortag; Anzeige einer Ausnahme |
| `/neu` | zusätzlich Wahl „Putzbedarf“ (siehe Putzmeldung) |
| `/putzen/minga/<id>` | Minga-Tag: alle Dienste, nehmen, tauschen, abhaken (handytauglich) |
| `/putzen/statistik` | siehe unten |
| `/putzen/meldungen` | nur UG Reinigung: Putzmeldungen mit den drei Entscheidungen |
| `/putzen/koordination` | nur UG Reinigung: Ausnahmen, Pausen-Übersicht, Minga, unvergebene/überfällige Dienste, Umverteilen, Material |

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
| `PUTZ_GROUPS` | `UG Reinigung` | Gruppe(n) der Koordination und Verwaltung |
| `PUTZ_PAUSE_MAX_WOCHEN` | `12` | längste selbst gesetzte Pause (offene Frage) |

## Umsetzung in Schritten (je ein PR)

1. **Datenmodell und Tätigkeiten:** Migration `m0009_putzsystem`, `store_putz.py` (Fachlogik getrennt von `store.py`,
   das schon groß ist), Seite `/putzen/raeume` mit Material-Auswahl, Tests für Rechte und Migration.
2. **Profil, Pause und Ausnahmen:** `/putzen/profil`, Ausnahmen in `/putzen/koordination`, `ist_putz_admin()`.
3. **Planer und Startseite:** `putz_planen()` mit allen Häufigkeiten, gewichtete Verteilung, Ablehnen/Weitergeben,
   Erledigt-Dialog, Karte auf `/`, `/putzen`. Tests mit festem Zufall und gestellter Uhr (Vorlauf, Wochentag,
   Monatsregeln, Fairness, Ablehnungen, Pause).
4. **Matrix:** Eintragungs-Nachricht, Erinnerungen, Hinweise an UG Reinigung/Gruppen-Kanal; Texte in `texts.py`.
5. **Putzmeldung:** Wahl in `/neu`, `/putzen/meldungen`, Umwandeln in Tätigkeit oder einmaligen Dienst.
6. **Minga:** anlegen (verteilt oder unverteilt), anmelden, Minga-Tag-Seite, abschließen.
7. **Statistik:** Seite, Summen, CSV-Export.
8. **Doku:** README-Tabelle, KONZEPT.md, Beispieldaten in `beispiele.py` (für `SEED_EXAMPLES=true`).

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

## Offene Fragen

**Termine und Häufigkeit**

1. **„Einmal im Monat“:** irgendwann im Monat (Zeitfenster, fällig am Monatsletzten), an einem festen Tag (am 15.)
   oder an einem bestimmten Wochentag (erster Freitag)? Vorschlag: alle drei anbieten, Voreinstellung „irgendwann“.
2. **Fälligkeit als Tag oder Zeitfenster?** Soll auch ein wöchentlicher oder 14-tägiger Dienst ein Fenster haben
   (z. B. „diese Woche bis Sonntag“) statt eines festen Tags? Das ist flexibler und führt zu weniger Ablehnungen.
3. **Feiertage / Sommerpause:** Soll die UG Reinigung Zeiträume sperren können, in denen nichts geplant wird
   (z. B. Weihnachten)?
4. **Ablehnung kurz vor dem Termin:** Wenn ein Dienst 2 Tage vorher abgelehnt wird, Termin verschieben (Vorschlag:
   heute + 3 Tage) oder bleibt er und die nächste Person muss kurzfristig ran?

**Verteilung und Fairness**

5. **Wer zählt als „im Haus“?** Alle aktiven Mitglieder aus `log.treibhausdonaufeld.at` – auch Kinder/Jugendliche,
   falls sie dort Konten haben? Gibt es ein Mindestalter oder ein Feld dafür?
6. **Neue Mitglieder:** sofort im Pool, und mit welchem „Konto“ an Minuten starten (Durchschnitt, damit sie nicht
   gleich alles bekommen)?
7. **Obergrenze:** Soll es eine Höchstzahl an Diensten oder Minuten pro Person und Woche/Monat geben?
8. **Tauschen:** Neben „Kann ich nicht“ auch direkt mit einer bestimmten Person tauschen (die zustimmen muss)?
9. **Gewicht der Vorlieben:** Ist „bevorzugt“ genug, oder braucht es auch „mag ich nicht / kann ich nicht“
   (z. B. Leiter, Allergie gegen Reiniger), die eine Tätigkeit ganz ausschließen?
10. **Länge der Pause:** Höchstdauer (Vorschlag 12 Wochen), und sieht die UG Reinigung, wer gerade pausiert?

**Überfällig und Verantwortung**

11. **Nach der letzten Erinnerung:** Dienst bleibt offen, wird als „ausgefallen“ gezählt, oder automatisch neu
    vergeben?
12. **Erledigt durch andere:** Darf jede Person einen fremden Dienst als erledigt melden („hab ich gemacht“), oder nur
    die eingetragene Person und die UG Reinigung?
13. **Kontrolle:** Soll jemand (Raumgruppe oder UG Reinigung) erledigte Dienste bestätigen oder bemängeln können?

**Putzmeldung**

14. **Matrix und Email:** Sollen Putzmeldungen auch über den Matrix-Raum oder per Email möglich sein (z. B. mit
    „#putzen“ in der Nachricht), oder vorerst nur über die Web-App?
15. **An Gruppe vergeben:** Wer aus der Gruppe macht es, wenn sich niemand meldet? Nach X Tagen zufällig aus der
    Gruppe, oder zurück an die UG Reinigung?
16. **Sichtbarkeit:** Sollen Putzmeldungen für alle sichtbar sein (damit nicht dasselbe fünfmal gemeldet wird) oder
    wie Schadensmeldungen nur für die meldende Person und die Zuständigen?

**Material**

17. **Bestand:** Nur eine Liste „was braucht man“, oder auch „Material fehlt / ist leer“ melden (z. B. an die UG
    Reinigung) und wo es steht (Putzkammer)?

**Statistik und Datenschutz**

18. **Wer sieht was?** Sollen alle sehen, wer wie viel geputzt hat (mit Namen), oder sehen Mitglieder nur ihre eigenen
    Zahlen plus Summen je Raum/Tätigkeit, und nur die UG Reinigung alles?
19. **Minga in der Statistik:** Zählt die Zeit bei der Minga gleich wie reguläre Dienste?

**Tätigkeiten**

20. **Freigabe:** Sind neue Tätigkeiten sofort aktiv, oder gibt die UG Reinigung sie frei (damit nicht zu viel Arbeit
    entsteht)?
21. **Räume ohne Gruppe:** Gemeinschaftsräume ohne zuständige Gruppe (z. B. Stiegenhaus, Müllraum) – pflegt die die
    UG Reinigung?
22. **Anleitung / Fotos:** Sollen Tätigkeiten Fotos oder eine Anleitung („wo ist der Schlüssel“, „welches Mittel“)
    bekommen?
