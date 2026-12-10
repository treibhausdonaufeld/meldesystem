# Meldesystem Treibhaus Donaufeld

> **Diese Fassung enthält keine Beispieldaten.** Die App startet leer mit einer Platzhalter-Person. Zum Ausprobieren mit erfundenen Beispielen: https://christianhaake123.github.io/Meldesystem/

Internes Meldesystem für Schäden und Störungen im Haus. Ziel ist eine Nextcloud-App für
`wir.treibhausdonaufeld.at`. Derzeit gibt es einen **Prototyp zum Ausprobieren**, noch ohne Anbindung.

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

Zwei Fassungen: Hier (und auf GitHub Pages) liegt der Prototyp **mit** erfundenen Beispieldaten (`prototyp/beispiele.js`). Im Repo der Organisation (github.com/treibhausdonaufeld/meldesystem) liegt dieselbe App **ohne** Beispieldaten; sie wird mit `node fabs-export.js` dorthin übertragen.

Lokal starten: Ordner `prototyp/` mit einem beliebigen statischen Webserver ausliefern,
zum Beispiel `npx serve prototyp`.
