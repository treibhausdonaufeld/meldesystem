# KI-Anbindung: Sprachmodell direkt per API

Das Meldesystem kann ein Sprachmodell (LLM) direkt über dessen Schnittstelle nutzen, unabhängig von der Nextcloud.
Die KI macht nur Vorschläge oder Einschätzungen. Entschieden und verschickt wird weiter nur per Klick.
**Ohne Einstellung ist die KI aus** und alles läuft wie bisher mit Textbausteinen und Wortsuche.
Dasselbe gilt bei Fehlern, Zeitüberschreitung oder erreichtem Tageslimit.

Gewünschter Anbieter: **Mistral** (Firma in Frankreich, Rechenzentren in der EU über `api.eu.mistral.ai`).
Der Code nutzt die OpenAI-kompatible Schnittstelle `/chat/completions`. Ein Wechsel des Anbieters, z. B. zu einem
eigenen Modell am Server mit Ollama, geht nur über die Einstellungen, ohne Code zu ändern.

Ob die KI eingeschaltet wird, entscheidet das Haus.

## Einschalten

In `.env` (siehe `.env.example`):

| Einstellung | Bedeutung | Beispiel |
|---|---|---|
| `LLM_BASE_URL` | Adresse der Schnittstelle (ohne `/chat/completions`) | `https://api.eu.mistral.ai/v1` |
| `LLM_MODEL` | Modellname | `mistral-small-latest` |
| `LLM_API_KEY` | Schlüssel des Kontos der UG Hausmeisterei (leer bei Ollama) | |
| `LLM_TIMEOUT` | Sekunden bis zum Abbruch; danach gilt die Lösung ohne KI | `6` |
| `LLM_MAX_PER_DAY` | höchstens so viele Anfragen pro Tag | `300` |
| `LLM_MATCH_THRESHOLD` | Abgleich beim Melden: so sicher muss die KI sein (0 bis 1) | `0.8` |

Sind `LLM_BASE_URL` und `LLM_MODEL` gesetzt, erscheinen die KI-Knöpfe. Ein Neustart genügt, eine Migration legt nur die
Tabelle `ki_log` an.

## Was die KI tut, mit welchen Daten

Vor jedem Aufruf werden **Namen, Tops, Emails und Telefonnummern durch Platzhalter ersetzt** („[Person 1]“, „[Top A]“,
„[Email 1]“, „[Telefon 1]“) und in der Antwort wieder eingesetzt. Innerhalb einer Anfrage steht für dasselbe Original immer
derselbe Platzhalter, die KI kann also z. B. „[Top A]“ in einer Email der passenden Meldung aus „[Top A]“ zuordnen.
Als Namen gelten alle Personen der App sowie abweichende Melder*innen und Ansprechpersonen aus Meldungen, nicht aber die
Namen der Hausgemeinschaft selbst („Hausmeisterei Treibhaus Donaufeld“, „… Vorstand“). Schreibt das Modell einen Platzhalter
ohne Klammern („Top A“), wird er trotzdem wieder eingesetzt; Klammern, die es um Daten oder Nummern setzt, fallen weg.

Bei Textvorschlägen (3) gehen **Gruß und Unterschrift nicht mit hinaus**: Die App trennt sie ab und setzt sie unverändert
wieder darunter. Bei der Zusammenfassung (2) bleibt die Zeile „Stand: …“ in der App (das Modell hatte sie sonst als Datum
des Abschlusses gelesen).

| # | Wo | Wann | Was an das Modell geht | Was zurückkommt | Ohne KI / bei Störung |
|---|---|---|---|---|---|
| 1 | **Abgleich beim Melden** (Fenster „Bitte warte einen kurzen Moment …“) | bei jeder neuen Meldung über die Web-App, wenn es am selben Ort offene Meldungen gibt | neue Meldung (Titel, Beschreibung gekürzt, Ort) und bis zu 10 offene Meldungen am selben Ort (Nummer, Titel, Beschreibung gekürzt, Datum). In der Wohnung nur Meldungen aus dem eigenen Top | Nummern mit Sicherheit; nachgefragt wird erst ab `LLM_MATCH_THRESHOLD` | Wortsuche wie bisher |
| 2 | **Zusammenfassung** (Knopf „✨ Mit KI flüssig schreiben“, kurz oder ausführlich) | auf Klick | die Zusammenfassung, die die App aus dem Verlauf zusammensetzt | flüssiger Text im Textfeld, bearbeitbar | Text bleibt; „↩ Ohne KI“ holt die Fassung aus Bausteinen |
| 3 | **Textvorschläge** (Knopf „✨ Mit KI überarbeiten“ bei Email an die HV, Nachricht an die meldende Person, „Hausmeister machen das“) | auf Klick | der Text im Feld (Baustein oder eigener Entwurf) und die gewählte Tonart | überarbeiteter Text im Feld, bearbeitbar; gesendet wird nur per „Senden“ | Text bleibt |
| 4 | **Posteingang HV** (Knopf „✨ KI nach dem passenden Fall fragen“) | auf Klick, nur wenn noch keine Meldung gewählt ist | Betreff und Text der Email (ohne Zitat, gekürzt) und bis zu 40 offene Meldungen (Nummer, Titel, Ort, HV-Nummer) | bis zu 3 Vorschläge zum Anklicken | Auswahl über „Meldung suchen“ |
| 5 | **Meldungen aus dem Matrix-Raum** | bei jeder neuen Meldung im Raum | die Nachricht (gekürzt) und die Liste der Orte | Titel, Ort aus der Liste, Dringlichkeit | erste Zeile als Titel, Ort aus Schlüsselwörtern, Dringlichkeit 2 |

Bewusst **ohne KI** bleibt „Auf einen Blick“ auf jeder Meldungsseite: Diese Übersicht muss verlässlich und sofort da sein.
Fotos und Dateien gehen nie an das Modell.

## Protokoll und Kosten

- Jede Anfrage steht in der Tabelle `ki_log`: Zeit, Zweck, ob sie geklappt hat, Dauer, Tokens und bei Fehlern nur die Art
  (z. B. „HTTP 500“, „ReadTimeout“). **Der gesendete Text wird nicht gespeichert.**
- Unter **Hausmeisterei → Versand** steht, wie viele Anfragen es heute und in diesem Monat gab und wie viele Tokens.
- `LLM_MAX_PER_DAY` begrenzt die Anfragen pro Tag (Schutz vor Schleifen und unerwarteten Kosten).

### Abrechnung über ein eigenes Konto der UG Hausmeisterei

- Die UG Hausmeisterei legt **ein eigenes Konto** beim Anbieter an. Der API-Schlüssel gehört zu diesem Konto und wird nur im
  Meldesystem verwendet.
- Damit sind die Kosten **sauber getrennt**: Die Rechnung oder das vorausbezahlte Guthaben betrifft nur das Meldesystem.
  Nichts muss mit anderen KI-Nutzungen im Haus aufgeteilt werden (über den Nextcloud Assistant liefen alle Aufrufe gemischt
  über das Konto der Nextcloud).
- Beim Anbieter lassen sich **Guthaben im Voraus und ein Monatslimit** einstellen; die Nutzung ist dort pro Tag und Monat
  einsehbar.
- Größenordnung: Eine Anfrage ist ein kurzer Text. Mit einem kleinen Modell kostet sie einen Bruchteil eines Cents; bei der
  Menge an Meldungen im Haus geht es um wenige Euro im Monat. Die aktuellen Preise bitte beim Anbieter nachsehen.

## Datenschutz

- Für den Abgleich (1) und die Ortserkennung (5) braucht das Modell keine Personendaten; Namen und Tops gehen ohnehin nur als
  Platzhalter hinaus.
- Platzhalter erwischen nur, was die App kennt. Ein Name, den niemand in der App hat, oder eine ungewöhnlich geschriebene
  Telefonnummer kann im Text bleiben. Deshalb: Anbieter in der EU, Training mit den Daten beim Anbieter abschalten
  (bei Mistral möglich; Auftragsverarbeitungsvertrag und „Zero Data Retention“ beim Anbieter klären).
- Alternative ohne Datenweitergabe: ein Modell am eigenen Server (z. B. Ollama), dann `LLM_BASE_URL=http://…:11434/v1`.
  Braucht deutlich mehr Rechenleistung.

## Technik

- `meldesystem/ki.py`: `Maske` (Platzhalter), `fragen` / `fragen_async` (eine Anfrage, Protokoll, Tageslimit, Zeitlimit),
  `Aufgabe` mit `ausfuehren` / `ausfuehren_async`, die fünf Aufgaben `gleicher_schaden`, `zusammenfassung`, `formulieren`,
  `email_zuordnen`, `meldung_erkennen`.
- Abgleich: `ui/abgleich.py` `gleiche_faelle` (Kandidaten aus `store.abgleich_kandidaten`, die Wortsuche sortiert vor).
- Antworten im JSON-Modus (`response_format: {"type": "json_object"}`); Nummern, die nicht in der Kandidatenliste stehen, und
  Orte, die es nicht gibt, werden verworfen.
- Tests: `tests/test_ki.py` mit nachgebauten Antworten (`httpx.MockTransport`), ohne echten Dienst und ohne Kosten.

## Vorgeschlagene Schritte

1. Die UG Hausmeisterei bespricht es, das Haus entscheidet.
2. Konto der UG Hausmeisterei bei Mistral mit Monatslimit, Training abschalten, Schlüssel an Fabs.
3. Einschalten, ein paar Wochen beobachten: Wie oft fragt der Abgleich nach, wie oft sagen die Leute „Ja, nicht nochmal
   melden“, was kostet es?
