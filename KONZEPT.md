# Meldesystem Treibhaus Donaufeld – Konzept und Stand

Internes Meldesystem für Schäden und Störungen der Baugruppe Treibhaus Donaufeld.
Nextcloud: https://wir.treibhausdonaufeld.at · Chat: Matrix/Element.

## Beteiligte

- **MieterInnen:** melden Probleme (Name, Türnummer, Kontaktweg Telefon/Email/Matrix, Dringlichkeit), sehen und bearbeiten ihre Meldungen, markieren sie als erledigt. Werden regelmäßig gefragt, ob das Problem gelöst ist (alle 2 Wochen, verlängerbar auf max. 4), per Email mit Link, Ja/Nein und Anmerkung; später evtl. Sprachnachricht mit Transkription.
- **Hausmeisterei (bestimmte MieterInnen):** Überblick, Weitermeldung an die HV per anpassbarem Email-Entwurf (mehrere Meldungen auf einmal, klar getrennt, mit Ticketnummer), Nachrichten an MieterIn und HV, Übernahme von HV-Antworten in den Bearbeitungsstand, Erinnerungen mit einstellbarer Frequenz und Pause.
- **Hausverwaltung (HV):** nur per Email; eigene Vorgangsnummern werden mitgespeichert.
- **Nextcloud-Admins (Treibhaus-Mitglieder):** installieren die App und geben Datenzugänge frei.

Alle Interaktionen werden mit Datum und Uhrzeit im Verlauf der Meldung gespeichert.

## Entscheidungen (29.11.2026)

- Echte Nextcloud-App (keine eingebettete Fremdseite). Admins dürfen eigene Apps installieren.
- Umschalter „Meine Meldungen | Hausmeisterei“ oben in der linken Leiste, nur für die Hausmeisterei sichtbar.
- Dringlichkeit in 3 Stufen: 1. dringend · 2. sollte bald erledigt werden · 3. hat Zeit, darf aber nicht vergessen werden.
- Matrix als Kontaktweg schon beim Melden wählbar; der Versand über Matrix kommt später.
- Ticketnummern: Jahr-Monat-laufende Nummer, z. B. `2026-12-052` (Beschluss Hausmeistereitreffen, umgesetzt 10.12.2026). Der Monat ist der Monat der Meldung, die Nummer zählt das ganze Jahr durch und beginnt jedes Jahr mit 001. Ältere Stände (`TH-2026-0001`, `07-2026-001`) werden beim Laden nach Datum neu durchnummeriert, auch in Texten und Emails.
- Erst Prototyp mit erfundenen Daten, dann Anbindung.

## Ergänzt am 29.11.2026 (zweite Runde)

- Nextcloud gesehen: Version 35, Grundfarbe `#45508a`, hell/dunkel folgt dem System, Kopfleiste 44 px, runde Ecken 16 px. Prototyp nutzt dieses Schema.
- Stände: Noch nicht gemeldet · Gemeldet und in Bearbeitung · Abgeschlossen.
- Orte: „Sonstiges“ oben, danach alphabetisch (Liste in `app.js`, `ORT_ICON`).
- Kontaktwege mit Mehrfachauswahl.
- Im Haus wird geduzt: Emails und Nachrichten an MieterInnen mit Vorname („Hallo Mira,“). An die HV weiter per Sie.
- Fotos/Dateien an Meldungen, später nachladbar; im HV-Entwurf einzeln anhakbar plus zusätzlicher Upload.
- Verlauf: jeder Eintrag mit Email/Nachricht hat einen Knopf zur Einzelansicht, von dort zurück zur Meldung.
- Navigation und Zurück immer als Pillen-Knöpfe, keine Textlinks.
- Aussehen: verspielter (Karten, Icons je Ort, Kacheln, Fortschrittsleiste), aber übersichtlich.

## Ergänzt am 29.11.2026 (dritte Runde)

- Meldung zeigt nur den aktuellen Stand (keine Fortschrittsleiste). In Listen stehen Dringlichkeit und Stand in festen Spalten.
- Hausmeisterei-Übersicht mit Suchfeld (Türnummer, Name, Ort, Schaden, Ticketnummer; sucht in allen Ständen).
- Nachrichten an MieterIn und HV sind aufklappbare Pillen. HV-Nachricht: Adresse (Standard, änderbar), Betreff, Text, „Anhänge von … mitsenden“, Fenster zur Einzelauswahl mit Miniaturen.
- Telefon: Die App ruft nicht an und schickt keine SMS. Wählt jemand Telefon, sieht die Hausmeisterei einen Hinweis mit Nummer (reine Info). Nachrichten gehen per Email/Matrix. SMS wäre später über einen kostenpflichtigen Dienst möglich (offen).

## Ergänzt am 29.11.2026 (vierte und fünfte Runde)

- Gespräche mit der HV trägt die Hausmeisterei in der Meldung ein (mit wem, Inhalt, HV-Nummer); landet im Verlauf und setzt die Erinnerungsfrist neu.
- Jede Email an die HV (Sammel-Email oder einzeln aus der Meldung) und jedes eingetragene HV-Gespräch setzt „Noch nicht gemeldet“ auf „Gemeldet und in Bearbeitung“.
- Kontaktweg heißt beim Melden „Telefon (nur notfalls)“, weil die Hausmeisterei ungern telefoniert; der Hinweis für die Hausmeisterei bleibt „… möchte angerufen werden“, Nummer mit Kopier-Knopf.
- Neue Meldung: gewählte Dateien erscheinen sofort als Miniaturen wie in der Meldung, einzeln entfernbar.
- Hausmeisterei kann den Ort einer Meldung ändern (unter Bearbeitungsstand, Änderung steht im Verlauf).

## Ergänzt am 29.11.2026 (sechste Runde)

- Neue Meldung: Name und Türnummer sind Eingabefelder (Platzhalter „Karlsson vom Dach“ und „51“). Beim Tippen des Namens wird die Türnummer live aus der Kontaktliste ergänzt, sobald der Namensanfang eindeutig ist; sie bleibt überschreibbar. Name und Türnummer werden in der Meldung gespeichert (`m.name`, `m.tuer`), Kontaktdaten kommen weiter vom angemeldeten Konto. Offen für die echte App: Name aus dem Login vorbelegen?
- Ort: Eingabefeld mit aufklappender Vorschlagsliste, freie Eingabe möglich (auch bei der Hausmeisterei). Neu in der Liste: Balkon, Gang Stock 1 bis Gang Stock 9.
- Nach dem Absenden erscheint ein Popup „Meldung angekommen“ mit Ticketnummer.
- Beispielperson „Karlsson vom Dach“, Tür 51, ergänzt (erfunden).

## Altbestand: Mängelliste eingelesen (30.11.2026)

- **`prototyp/altbestand.js` enthält ECHTE Daten** (Namen der erwachsenen Mitglieder je Top, echte Mängel). Nur lokal, nicht weitergeben oder veröffentlichen. Kontaktdaten wurden bewusst nicht übernommen. Die Beispieldaten in `daten.js` bleiben erfunden.
- Quellen in Nextcloud: `04 AG Haus/Übernahme und Mängellisten/Mängelliste Gemeinschaftsräume und Nachmeldungen.xlsx` und `09 Members Only/Mitgliederliste_Wohnungsliste.xlsx` (Blatt Personenliste: Top, Vorname, Nachname, nur Erwachsene).
- Einlesen im Prototyp: Knopf „Mängelliste einlesen (echte Daten)“ im Kasten „Nur im Prototyp“ (`DB.altbestandEinlesen`). Ein Mangel = eine Meldung, 93 Stück: 79 in Tops, 14 in Gemeinschaftsflächen (diese unter „AG Haus (Mängelliste)“).
- Mehrere Mitglieder in einem Top: Meldung ist allen zugeordnet (`m.personId` + `m.mitIds`), alle sehen sie unter „Meine Meldungen“, Vermerk steht in der Meldung und im Verlauf.
- Übernommen: gelb markiert → Dringend (8), durchgestrichen/„Erledigt“/„Gelöst“ → Abgeschlossen (6), alles andere „Sollte bald erledigt werden“ und „Noch nicht gemeldet“.
- Top 9 fehlte in der Wohnungsliste; Name und Kontaktdaten (Telefon, Email) hat Christian am 30.11.2026 nachgereicht. Sie stehen in `altbestand.js` unter `kontakte`, die 2 Meldungen sind zugeordnet. Nachträge in `altbestand.js` übernimmt der Prototyp beim Laden von selbst (`DB.altbestandNachtragen`).
- Top 9 steht in der Mängelliste zweimal (Zeile 35 und 41, WC ohne Wasser). Beide sind zu einer Meldung zusammengelegt (`wie: 35` in `altbestand.js`), der Text der zweiten Zeile steht in der Beschreibung. Damit 92 Meldungen, 78 in Tops.
- Offen: Ob die Mängel schon an die HV/SAG gemeldet wurden, geht aus der Liste nicht hervor.
- An die HV heißt es „Top“ statt „Tür“.

## Textvorschläge mit LLM (im Prototyp simuliert)

- Stand Prototyp: Knopf „✨ Textvorschlag“ über dem Textfeld bei Nachricht an MieterIn, Nachricht an die HV und Sammel-Email. Jeder Klick liefert eine andere Tonlage (sachlich und kurz · freundlich und ausführlich · mit Nachdruck), „↩ Mein Text“ holt den eigenen Text zurück. Die Antwort ist simuliert (`prototyp/ki.js`, Bausteine statt Sprachmodell). Für die echte App wird nur `KI.vorschlag()` ersetzt; der Entwurf bleibt immer bearbeitbar, gesendet wird nur nach Klick.
- Weg in Nextcloud: die App ruft die Nextcloud-Schnittstelle für KI-Aufgaben (Task Processing, „Nextcloud Assistant“) auf. Welches Modell dahinter läuft (lokal am Server oder ein externer Dienst), stellen die Admins ein; die App enthält keine eigenen Zugangsschlüssel.
- Ton: Referenz-Emails werden als Beispiele mitgegeben.
- Datenschutz: Namen, Türnummern und Kontaktdaten vor dem Aufruf durch Platzhalter ersetzen und danach wieder einsetzen; bei externem Dienst EU-Anbieter mit Auftragsverarbeitung. Mit den Admins klären, ob der Assistant schon installiert ist.

## Ausprobieren und Rückmeldungen (01.12.2026)

- Beispielliste auf 50 erfundene Meldungen erweitert (`prototyp/beispiele.js`, 30 erfundene Personen), gemischt nach Ort, Dringlichkeit und Stand, damit die Listen wie im echten Betrieb aussehen.
- Anmerkungs-Werkzeug (`prototyp/feedback.js`, `feedback.css`): kleiner gelber Notizzettel oben rechts, klappt zu „Bereich markieren“ (Stift, Rückgängig, Wiederholen, Alle löschen, Text) und „Anmerkung schreiben“ auf. Beim Speichern entsteht ein Bildschirmfoto mit den roten Markierungen; die Striche werden zusätzlich relativ zur Fenstergröße gespeichert. Ohne Text wird „Bitte den rot markierten Bereich ansehen.“ eingesetzt. Vorbild: „Fehlerstellen einkringeln“ bei Memoryfactory.
- „Meine Anmerkungen“ → „Abschicken“ erzeugt eine HTML-Datei mit Bildern und Texten (am Handy über „Teilen“), die an Christian geht. Es gibt keinen Server; gespeichert wird im Browser. Später denkbar: automatisch in einen Nextcloud-Ordner hochladen.
- Veröffentlichung: Git-Repo im Ordner `TREIBHAUS-MELDESYSTEM`, `altbestand.js` ist über `.gitignore` ausgeschlossen. Öffentliches Repo: https://github.com/ChristianHaake123/Meldesystem (unter Christians Konto, weil es in der Organisation treibhausdonaufeld kein Recht zum Anlegen hat; später übertragbar). Zum Ausprobieren über GitHub Pages (Branch `main`, Wurzel): https://christianhaake123.github.io/Meldesystem/

## Runde nach dem ersten Hausmeister-Feedback (01.12.2026)

- **Top statt Tür** überall. Neue Meldung: Name und Top sind vorbelegt (kommen in der echten App aus dem Login; die Felder gibt es nur im Prototyp), „Wo?“ steht direkt darunter. Beispiel für „Hat Zeit“: Schaden am Parkett.
- **Kontaktwege:** Matrix ist vorausgewählt, Email zweite Möglichkeit, Telefon entfällt beim Melden. Telefonnummern werden nur noch für Ansprechpersonen gegenüber HV und Firmen verwendet.
- **Dringlichkeit durch die Hausmeisterei:** im Bearbeitungsstand änderbar. 2 Minuten nach der Umstellung geht automatisch eine Nachricht an die meldende Person (bis dahin korrigierbar); ab der Umstellung kann sie die Dringlichkeit nicht mehr selbst ändern. Bei abgeschlossenen Meldungen wird keine Dringlichkeit mehr angezeigt.
- **Raumteams** (`RAUMTEAMS` in `daten.js`): PG Jugendraum, RT1 bis RT8, jeweils mit zugeordneten Orten. Jedes Team hat eine Ansprechperson und höchstens eine Vertretung; per Haken ist die Vertretung „gerade zuständig“. Nach außen wird immer genau eine Person genannt. Pflege: Hausmeisterei unter „Raumteams“, die Ansprechperson selbst unter „Mein Bereich“. Bei neuer Meldung im Bereich bekommt sie eine Email; die Meldungen ihres Bereichs stehen unter „Mein Bereich“. Ohne benannte Person steht die Hausmeisterei als Ansprechperson. Annahmen bei der Zuordnung der Orte: Viertelraum und Foodcoop bei RT5, „Lager“ bei RT3.
- **Ansprechperson in jeder Email an die HV** mit Telefonnummer: im Top die meldende Person, auf Allgemeinflächen die Person des Raumteams.
- **Sichtbarkeit im Top:** Meldungen zu Wohnung und Balkon sehen alle, die im selben Top wohnen. Meldungen zu Allgemeinflächen sieht nur, wer gemeldet hat (plus Ansprechperson des Bereichs und Hausmeisterei).
- **Gewerke bündeln:** Jede Meldung hat ein Gewerk (Vorschlag aus dem Text, von der Hausmeisterei änderbar). Seite „Gewerke bündeln“ schreibt der HV eine Email mit allen offenen Meldungen eines Gewerks samt Ansprechpersonen und Telefonnummern, damit die Firma nur einmal kommt.
- **Alle Meldungen:** Gruppieren (Bereich, Gewerk, Dringlichkeit, Stand, Top, Ansprechperson) und Sortieren, Gruppen auf- und zuklappbar; erweiterbar über `GRUPPEN` und `SORTIERT` in `app.js`.
- **Export:** sichtbare Liste als Excel-Tabelle (CSV) und als PDF über den Druckdialog; einzelne Meldung mit Verlauf als PDF. Eine echte .xlsx-Datei und ein PDF-Sammelbericht für die HV wären in der Nextcloud-App der nächste Schritt.
- **Erinnerung an die HV:** Zeitraum per Schieberegler (1 bis 28 Tage), einstellbar erst, nachdem die Hausmeisterei die Meldung an die HV geschickt hat (beim Senden, in der Meldung und unter „Erinnerungen“). Offen: ob auch die Nachfrage bei der meldenden Person erst von der Hausmeisterei angestoßen werden soll (derzeit automatisch alle 2 Wochen).
- **Handy:** „Foto aufnehmen“ öffnet auf Handy und Tablet die Kamera; „Einsprechen“ füllt die Beschreibung per Spracheingabe, wo der Browser das kann. Handy-Ansicht (bis 820 px Breite): Umschalter und Bereiche oben zum Wischen, „+ Neue Meldung“ als schwebender Knopf unten rechts, Kacheln zweispaltig, Listen und Formulare einspaltig, der Demo-Kasten klappt hinter „⚙️ Demo“ auf. Nur in der Handy-Simulation des Browsers geprüft, nicht auf echten Geräten.
- Schriften rund 10 % größer.

## „Alle Meldungen“ überarbeitet (02.12.2026)

- **Top-Nummern sind reine Zahlen** (z. B. Top 7), nie mit „1/“ davor. Beispieldaten umgestellt, ältere Browser-Stände werden beim Laden nachgezogen. Erfundene und echte Personen gelten nie als Mitwohnende, auch bei gleicher Top-Nummer.
- **Kachel und Mappe:** Die gewählte Kachel (Offen, Noch nicht gemeldet …) hat eine eigene Farbe; ein Steg verbindet sie mit der Mappe darunter, die in derselben Farbe gerahmt ist und oben Name und Anzahl wiederholt.
- **Gruppieren und Sortieren** in zwei eigenen, unterschiedlich getönten Rahmen (violett, türkis), mittig; weitere Möglichkeiten brechen mittig um. Sortieren ebenfalls als Knöpfe.
- **Karten:** höher; der Ort steht groß und orange neben dem Symbol (bei Wohnungen mit Top), darunter Titel und eine Zeile mit Ticketnummer, Person, Datum. Die HV-Nummer steht nur noch in der Meldung.
- **Auswahl:** runder Punkt links an jeder Karte und an jeder Gruppe (wählt alle der Gruppe an oder ab). Sobald etwas gewählt ist, erscheint links die Aktionsbox: Nachricht an die Meldenden (einzeln je Meldung, mit Platzhaltern {Vorname}, {Ticket}, {Titel}), gemeinsam an die HV melden, Stand, Dringlichkeit und Gewerk für alle ändern, Excel-Tabelle der Auswahl.
- **Stand direkt in der Liste:** Klick auf den Stand öffnet ein kleines Menü mit den drei Ständen.
- **NEU-Marke:** Meldungen, die die Hausmeisterei noch nicht geöffnet hat, tragen eine pinke Marke „NEU“; Gruppen zeigen die Anzahl.
- Suchfeld: Platzhalter wird nicht mehr abgeschnitten.
- Die Aktionsbox steht als eigene Spalte zwischen Navigation und Meldungen (am Handy unten).
- Die Seite „Raumteams“ heißt in der Navigation „Ansprechpartner RT“.
- **Erinnerungen:** jede Karte hat immer drei Zeilen (Meldung · Wartezeit · Knöpfe), sortiert nach Wartezeit ohne Rückmeldung der HV, längste zuerst. Farbton nach Wartezeit: Rot (am längsten) über Orange nach Grün (am kürzesten).

## Meldung in der Hausmeisterei-Ansicht: Kacheln (02.12.2026)

Die rechte Spalte besteht aus einzelnen Kacheln; alles speichert sofort, einen Speichern-Knopf gibt es nicht mehr. Das Ort-Feld ist dort entfallen.

- **Bearbeitungsstand:** oben die Dringlichkeit als drei farbige Knöpfe (die Kachel ist in der Farbe der Dringlichkeit getönt), darunter der Stand der Bearbeitung als drei Knöpfe.
- **Gewerk:** nur die Kategorie.
- **Maßnahmen:** großer Knopf „Hausmeister machen das“. Im Fenster: wer (zuerst „Ich“, dann die anderen Hausmeister, oder jemand anderes), optional wann (Datum und Uhrzeit), optional was, und Nachricht an die meldende Person und, auf Allgemeinflächen, an den Ansprechpartner RT. Eingetragene Maßnahmen stehen in der Kachel und lassen sich als erledigt abhaken. Das Fenster (überarbeitet): Personen als Karten mit Profilbild (im Prototyp Anfangsbuchstaben auf Farbe, in der echten App das Nextcloud-Profilbild), darunter „Jemand anderes aus dem Haus“; Reihenfolge Wer, Was, Bis wann, Nachricht an. „Bis wann?“ sind 14 Tages-Knöpfe plus Uhrzeit-Auswahl, kein Datumsfeld. Wird die Aufgabe jemand anderem übertragen, bekommt die Person eine kurze Matrix-Nachricht (wer übertragen hat, welche Aufgabe, bis wann). Die Nachricht an MelderIn und Ansprechpartner RT hat einen Textvorschlag-Knopf. In der Kachel steht die Person mit Profilbild, Aufgabe und Frist. Dritte Fassung: mehrere Zuständige möglich, jede gewählte Person hat ein Schließen-Kreuz; alle außer der eintragenden Person bekommen die Matrix-Info, darin steht auch, wer sonst noch dabei ist. „Bis wann?“: zwei Reihen mit je sieben Tagen, darunter ein Feld für ein anderes Datum (frei getippt, z. B. „24.12.“) und daneben die Uhrzeit. „Nachricht an“: Personen als Karten mit Kreuz, ein Plus fügt weitere hinzu. Offen: ob eine Maßnahme den Stand der Meldung ändern soll (derzeit nicht).
- **Kommunikation:** Nachricht an MelderIn oder Ansprechpartner RT (oder beide), Nachricht an die HV mit „Mit weiteren Meldungen bündeln“ und „Alle für dieses Gewerk bündeln“, dazu Nummer der HV und Erinnerungs-Regler.
- **Gesprächsprotokoll:** Gespräche mit HV, Firma, MelderIn, Ansprechpartner RT oder Sonstigen; Name, Telefonnummer (bleibt mit Kopier-Knopf stehen) und Zusammenfassung. Ein Gespräch mit der HV setzt wie bisher den Stand auf „Gemeldet und in Bearbeitung“.
- **Verlauf:** oberster Punkt ist ein großes Plus, das die nächste Aktion anbietet (Nachricht, Gespräch, Maßnahme, Datei, abschließen) und direkt dorthin springt. Für MieterInnen gibt es das Plus mit eigenen Aktionen.

- **Erinnerung an die HV** (Regler und „pausieren“) erscheint in der Meldung erst, nachdem wirklich eine Nachricht an die HV gesendet wurde; ein geänderter Stand oder ein eingetragenes Gespräch reicht nicht. Dasselbe gilt für die Liste „Erinnerungen“.
- **Meldung:** Die Beschreibung ist als eigener Block abgesetzt und für die Hausmeisterei bearbeitbar (die alte Fassung steht danach im Verlauf). „Gemeldet am“ steht im Kopf neben Ticketnummer und Dringlichkeit. In „Alle Meldungen“ steht der Name der meldenden Person im orangen Teil hinter dem Ort.
- **Nachricht an weitere Person** (Kachel Kommunikation, blaue Pille): freies Adressfeld (Email-Adresse, Matrix-Name oder Name aus dem Haus), Betreff, Text und eine eigene Erinnerung per Regler, falls keine Antwort kommt. Offene Anfragen stehen in der Kachel („Antwort da“ beendet die Erinnerung) und erscheinen fällig unter „Erinnerungen“ neben denen der HV. Die Nachrichten-Pillen sind getönt: MelderIn grün, HV orange, weitere Person blau.
- **Plus-Knöpfe** sehen überall aus wie das Plus im Verlauf (gefüllter Kreis, das Plus aus zwei Balken, exakt mittig). Schließen-Kreuze auf Personenkarten sitzen immer rechts oben.
- **Telefonnummern, Email-Adressen und Matrix-Namen** sind überall anklickbar und werden mit einem Klick kopiert (`kopierbar()` in `app.js`), außer in den Texten von Emails und Nachrichten.
- **Emails an die HV:** Nach einer gebündelten Email erscheint eine Bestätigung (Anzahl, Empfänger, Ticketnummern); wer aus einer Meldung heraus gebündelt hat, landet danach wieder dort. Die Option „Anhänge mitsenden“ erscheint nur, wenn die Meldung Anhänge hat; eigene Dateien lassen sich immer anhängen. Im Feld „An“ lassen sich über ein Plus weitere Empfänger hinzufügen (Adresse eintippen oder Person aus dem Haus wählen), bei der Einzelnachricht und beim Bündeln.
- **Textfelder** haben nie Scrollbalken: Sie wachsen weich animiert mit dem Text (`wachse()` in `app.js`).
- **Verlauf:** Datum (fett, mit Wochentag) und Uhrzeit stehen als eigene Marke vor jedem Eintrag.
- **Zusammenfassung des Verlaufs** (Knopf „✨ Zusammenfassung“ beim Verlauf und im Plus): erzeugt einen Text mit aktuellem Stand, den wichtigsten Einträgen und dem nächsten Schritt, kurz oder ausführlich. Der Text ist frei änderbar, lässt sich kopieren, als Textdatei speichern oder als PDF drucken und an eine oder mehrere Personen weiterleiten: Personen aus dem Haus per Matrix oder Email, weitere Email-Adressen frei eintragbar. Die Weiterleitung steht im Verlauf. Sie erscheint als gestaltetes Blatt im Stil des Fensters „Hausmeister machen das“: Kopf in der Farbe der Dringlichkeit mit Stand, Kacheln für Ort, MelderIn, Ansprechperson und HV-Nummer, kleiner Zeitstrahl, hervorgehobener nächster Schritt. Jeder Text darin ist direkt anklickbar und änderbar, einzelne Einträge lassen sich herausnehmen; Export und Weiterleitung nehmen den Stand des Blatts. Inhaltlich nimmt sie Bezug auf den Text der Emails und Nachrichten (ohne Anrede, Gruß und Ticketblock), auf die Reaktionen darauf (wer nach wie vielen Tagen was geantwortet hat, oder dass noch keine Reaktion da ist) und auf Gesprächsprotokolle. Oben steht eine Quintessenz in wenigen Sätzen: was gemeldet wurde, was die HV weiß und zuletzt gesagt hat, letztes Telefonat, letzte Nachricht der meldenden Person und woran es gerade hängt. Ist ein Telefonat neuer als die letzte Nachricht der HV, gilt es als letzter Stand. Im Prototyp ist die Zusammenfassung aus den Daten zusammengesetzt (`KI.zusDaten` in `ki.js`); in der echten App schreibt sie das Sprachmodell.

## Bearbeiten nach der Meldung an die HV (02.12.2026)

- **MieterInnen** können ihre Meldung nur bearbeiten, solange sie offen und noch nicht an die Hausverwaltung gemeldet ist (`DB.bearbeitbar()`). Die frühere Fassung von Titel, Beschreibung und Ort steht danach im Verlauf. Ist die Meldung an die HV raus, steht statt „Meldung bearbeiten“ ein Hinweis mit Schloss.
- **Notiz an die Hausmeisterei:** grüne Pille in der Karte „Kontakt zur Hausmeisterei“ (vorher ein Nachrichten-Kästchen). Ein Klick klappt animiert ein Textfeld auf, das mitwächst. Die Notiz steht mit ihrem Text direkt im Verlauf. Auch im Plus des Verlaufs.
- **Hausmeisterei** kann die Beschreibung weiter präzisieren. Ist die Meldung schon an die HV gemeldet, weist das Bearbeitungsfeld darauf hin, dass die HV noch die frühere Fassung hat und Wichtiges per „Nachricht an die Hausverwaltung“ nachgereicht wird.
- **Korrekturen an die HV** (falsche Top-Nummer, Problem überraschend gelöst) gehen als neue Email über „Nachricht an die Hausverwaltung“, mit derselben Ticketnummer.
- Getönte Pillen haben jetzt auch aufgeklappt und im Dunkelmodus gut lesbare Schrift.

## Abschluss durch MelderIn: Markierung und Erfolgsbanner (02.12.2026)

- **Markierung:** Schließt die meldende Person ab (selbst oder über die Nachfrage „Ist es gelöst?“), trägt die Karte in der Liste eine grüne Marke „✓ Von MelderIn abgeschlossen“, bis jemand aus der Hausmeisterei die Meldung öffnet. Die Kachel „Abgeschlossen“ zeigt „✓ N neu“.
- **Erfolgsbanner:** In „Alle Meldungen“ erscheinen rechts neben der Suche grüne Banner, mehrere untereinander (am Handy unter der Suche). Links groß die Ticketnummer und der Ort, daneben ein Spruch (20 Stück, fest je Meldung, z. B. „Case closed“, „Wieder einer weniger“, „Der Kas is bissn“), wer abgeschlossen hat und wann, die Ansprechperson (wenn nicht die Hausmeisterei), Titel und Anmerkung beim Abschluss. Beim ersten Erscheinen springen sie auf und es gibt ein kurzes Feuerwerk (nicht bei „Bewegung reduzieren“).
- Ein Klick aufs Banner öffnet den Fall, das Kreuz rechts oben klickt es weg. Jede Person der Hausmeisterei bekommt jedes Banner und muss es selbst wegklicken; nach 3 Tagen verschwindet es von allein (`DB.erfolge()`, `DB.ERFOLG_TAGE`).
- Wird die Meldung wieder geöffnet oder stellt die Hausmeisterei den Stand zurück, verschwinden Marke und Banner. Schließt die Hausmeisterei selbst ab, gibt es kein Banner.
- In den Beispieldaten sind zwei Meldungen frisch abgeschlossen, damit man die Banner sieht (nach „Beispieldaten zurücksetzen“).

## Server statt Nextcloud-App (03.12.2026)

- Statt einer Nextcloud-App gibt es einen eigenen Server (`backend/`, Python/FastAPI, SQLite, Fotos auf der Platte) als Docker-Image. Die Oberfläche bleibt die des Prototyps; `daten.js` spricht mit dem Server, wenn `/config.js` ihn ankündigt.
- **Anmeldung** über authentik (`auth.treibhausdonaufeld.at`, OpenID Connect), abschaltbar mit `AUTH_ENABLED=false` (Probebetrieb mit Personenwechsel).
- **Personen und Gruppen** kommen aus der externen API von `log.treibhausdonaufeld.at` (Mitglieder, Gruppen, Rollen). Hausmeisterei = Gruppe(n) aus `HAUSMEISTEREI_GROUPS`; Raumteams aus Gruppen (coordination = Ansprechperson, delegate = Vertretung).
- **Eingang** von Meldungen: Matrix-Raum `#hausmeisterei:treibhausdonaufeld.at` (Bot legt an und antwortet im Thread mit der Ticketnummer) und Email an das Postfach der Hausmeisterei.
- **Hausverwaltung** nur per Email. Ticketnummer im Betreff, ein Email-Faden je Meldung; Antworten werden automatisch zugeordnet, sonst im Posteingang von Hand.
- Nachfragen an MieterInnen und die Info über geänderte Dringlichkeit verschickt jetzt der Server, nicht mehr der Browser.
- Hochgeladene Dateien werden vom Server ausgeliefert, nie als Webseite ausgeführt (eigene Sicherheitsregeln für SVG und Co.).

## Neu mit NiceGUI (09.12.2026)

- Die ganze App ist neu in Python mit **NiceGUI** geschrieben (Oberfläche und Server in einem Prozess); der Browser-Prototyp (`prototyp/`) ist entfallen, seine Abläufe und Texte sind übernommen.
- **SQLite** bleibt, jetzt mit eigenen Tabellen (Personen, Gruppen, Mitgliedschaften, Räume, Meldungen, Verlauf, Emails, Anhänge …) und **Migrationen** (`meldesystem/migrations/`): beim Start automatisch, vorher Sicherung nach `/data/backups`, Rollback bei Fehlern.
- **Organisations-API (neue Spezifikation):** Mitglieder bringen jetzt ihre **Top-Nummer** mit (`top`). Damit sehen Mitwohnende die Meldungen ihrer Wohnung.
- **Räume und Zuständigkeit (10.12.2026: mit `GET /api/v1/rooms`):** Gemeinschaftsräume mit Stockwerk und den Gruppen, die den Raum auf ihrer Seite nennen (alle zuständig, die erste maßgeblich für die Ansprechperson); Tops mit Bewohner*innen, die damit ihre Top-Nummer bekommen. Von Hand unter „Räume & Zuständigkeit“ Gesetztes hat Vorrang, danach API, `ROOM_GROUPS`, automatisch über den Gruppennamen (Migration `m0004`). Ansprechperson = Koordination der Gruppe, sonst Delegierte, oder von Hand gesetzt (mit Vertretung). Sie wird über neue Meldungen informiert und sieht sie unter „Mein Bereich“.
- **Aussehen** wie neu.treibhausdonaufeld.at: Farben, Schrift Kumbh Sans, Logo; hell und dunkel nach Systemeinstellung.

- **Beschlüsse des Hausmeistereitreffens in NiceGUI (10.12.2026):** alle Punkte unter „Umgesetzt (10.12.2026)“ sind auch in der NiceGUI-App umgesetzt. Migration `m0003` nummeriert bestehende Meldungen auf Jahr-Monat-Nummer um (auch in Texten, Betreffzeilen und Verlauf); alte Nummern bleiben als Verweis, damit Antworten der HV weiter zugeordnet werden. Push über Matrix je Person (`kind='push'`, in der Nachtruhe mit `not_before`). Wie im Prototyp ohne Beispieldaten: die App startet leer, Beispiele nur mit `SEED_EXAMPLES=true`.

## Design und Abläufe wie im Prototyp (10.12.2026)

Der Prototyp (GitHub Pages, Stand aus diesem Repository) diente als Vorlage für Aussehen und Anwendungsfälle; Farben, Schrift
und Logo bleiben die von Treibhaus Donaufeld. Abgeglichen und in der NiceGUI-App umgesetzt:

- **Rahmen:** Verlauf oben, Navigation mit Umschalter „Meine Meldungen | Hausmeisterei“, Zähler (rot, wenn etwas zu tun ist), „+ Neue Meldung“, Push-Karte, Kasten „Nur im Probebetrieb“. Auf dem Handy klappt die Navigation über das Menü auf.
- **Alle Meldungen:** Suche (über alle Meldungen) neben den Erfolgsbannern; vier Kacheln (Offen, Noch nicht gemeldet, Gemeldet und in Bearbeitung, Abgeschlossen) als Filter mit Mappe darunter; Gruppieren (Keine, Bereich, Gewerk, Dringlichkeit, Stand, Top, Ansprechperson, Zuständige Gruppe) und Sortieren (Dringendes zuerst, Neueste, Älteste, Wartet am längsten auf die HV, Nach Top, Zuletzt geändert); Excel-Tabelle (CSV) und PDF/Drucken.
- **Karten:** Rand in der Farbe der Dringlichkeit, „NEU“-Marke, Symbol des Orts, „Ort · Name“, Nummer, Datum, 📎 Anzahl, 🛡️ GU; Stand per Klick auf die Pille änderbar.
- **Mehrere Meldungen auf einmal:** an die HV melden, Nachricht an alle Meldenden, Stand, Dringlichkeit, Gewerk, Gewährleistung, Excel.
- **Gewerke bündeln** (neue Seite): je Gewerk alle offenen Meldungen; „Email an die HV vorbereiten“ mit der Vorlage „bitte N Meldungen bei einem Termin erledigen“, ein Block je Meldung mit Ansprechperson und Telefon.
- **Meldung:** Kopfkarte mit Stand; Beschreibung mit „Bearbeiten“; Angaben mit Kopier-Knöpfen (Telefon, Matrix, Email, Nummer der HV); Fotos und Dateien; Verlauf als Zeitleiste mit „+ Nächste Aktion“; „✨ Zusammenfassung erstellen“ als bearbeitbares Blatt zum Kopieren, Speichern, Drucken oder Weiterleiten (Personen aus dem Haus per Matrix/Email oder Email-Adressen, ohne Erinnerung). Rechts Bearbeitungsstand in der Farbe der Dringlichkeit, Gewerk, Nachrichten, Maßnahmen.
- **Maßnahmen:** Schnellwahl fürs Datum (Heute 18:00, Morgen 10:00, Samstag 10:00, In 1 Woche).
- **Email an die HV:** zusätzlich Dateien hochladen, die nicht zu einer Meldung gehören (z. B. ein Plan).
- **Posteingang:** erkannte Ticketnummern sind vorausgewählt („In N Meldungen übernehmen“).
- **Erinnerungen:** wer am längsten wartet, steht oben; Farbe von rot bis grün.
- **Neue Meldung:** Name und Top vom Konto, „Wo?“, Titel, Beschreibung mit „🎤 Einsprechen“ (Spracherkennung des Browsers), Dringlichkeit als große Auswahl, Kontaktweg als Schalter, zusätzliche Kontaktperson, Fotos.
- **Meine Meldungen:** Nachfrage-Karten „Ist das Problem gelöst?“, Abgeschlossenes eingeklappt; in der Meldung „Ist das Problem gelöst?“, „Kontakt zur Hausmeisterei“ und „Meldung bearbeiten“. Konfetti beim Abschließen.
- **Nicht übernommen:** das Rückmelde-Werkzeug des Prototyps (dafür gibt es Issues) und das Einlesen des Altbestands (echte Daten, gehören nicht ins Repository).

## Putzsystem (13.12.2026)

Erweiterung zum Putzsystem: Raumgruppen erfassen Putztätigkeiten, das System verteilt sie zufällig mit Vorlieben und
Fairness, mindestens 7 Tage im Voraus, mit Matrix-Benachrichtigung, Erinnerungen, Minga (gemeinsame Putzaktion) und
Statistik. Details: [docs/putzsystem-plan.md](docs/putzsystem-plan.md).

Umgesetzt in `meldesystem/putz.py` (Fachlogik) und `meldesystem/ui/putzen.py` (Seiten unter `/putzen`). Putzmeldungen
sind Meldungen mit `kind='putz'`: sie erscheinen nie bei der Hausmeisterei, sondern unter `/putzen/meldungen` bei der
UG Reinigung. Planen, Schließen verpasster Dienste, Rückfall an die UG Reinigung und Erinnerungen laufen in der
Worker-Schleife (`putz.hintergrund()`).

## Offen

- Türnummern-Liste liegt in Nextcloud unter „09 Members Only“, Personen unter Kontakte.
- Gemeinsames Postfach der Hausmeisterei: Adresse und Ansprechperson der HV folgen.
- Referenz-Emails für den Ton der Entwürfe folgen.
- Altbestand an Meldungen (bisher per Email) folgt; bis dahin erfundene Beispiele.
- Server: Wie greift der Server auf `log.treibhausdonaufeld.at` zu? Die API ist hinter dem Single Sign-on; ein Token (`ORG_API_TOKEN`) oder eine Freigabe für den Server ist nötig.
- Es gibt keine fest eingebauten Räume mehr (Migration `m0005`): nur die aus der API und die von Hand angelegten. Nach dem ersten Abgleich prüfen, ob Orte fehlen, die die API nicht kennt (Gänge, Stiegenhaus, Außenbereich, Aufzug), und diese von Hand anlegen.
- Server: Kann der Mailserver Plus-Adressen (`hausmeisterei+TICKET@…`)? Dann `MAIL_PLUS_ADDRESSING=true`.
- Server: Bot-Konto für Matrix anlegen und in den Raum einladen; authentik-Anwendung anlegen; Adresse der HV (`HV_EMAIL`, `HV_DOMAINS`).

## Ergebnisse des Hausmeistereitreffens (eingetragen 10.12.2026)

Antworten auf die Fragen unten: SAG beim Abschluss informieren **ja**; Verbindung zu den Emails des Vorstands **noch zu klären**. Neu beschlossen bzw. gewünscht:

- **Push bei „dringend“:** Stuft die meldende Person eine Meldung als dringend ein, bekommen die Hausmeister eine Push-Benachrichtigung über Matrix.
- **Nachricht nach der Meldung an die HV:** Direkt nach der Meldung an die HV schlägt das System eine Nachricht an die betroffenen Personen (MelderIn, Ansprechperson) vor. Ein Hausmeister bearbeitet und schickt sie ab oder lehnt sie ab; nichts geht automatisch raus.
- **Telefonnummer:** In dieser Nachricht (nach Meldung an HV oder Gewerk) steht: „Wir melden Deine Telefonnummer zwecks Kontaktaufnahme an die Hausverwaltung weiter.“
- **Alternative Kontaktperson:** Die Hausmeisterei kann eine andere Kontaktperson angeben und wieder deaktivieren.
- **Zusätzliche Kontaktperson beim Melden:** Im Formular „Neue Meldung“ gibt es „Zusätzliche Kontaktperson informieren“: eine Person aus der Kontaktliste wählen, mit Plus weitere.
- **Ticketnummer:** Jahr/Monat/fortlaufende Nummer (ersetzt Top-Jahr-Nummer).
- **Bündeln erst nach der Erstmeldung:** Solange die Erstmeldung an die HV nicht verschickt ist, ist die Bündelung nicht sichtbar; erst nach dem Versand möglich.
- **Gewährleistung:** Neues Haus, viele Mängel fallen unter die Gewährleistung des Generalunternehmers und müssen erst bis Juni 2029 repariert werden. Die Hausmeister markieren solche Meldungen, im Meldebereich und in der Kachel Bearbeitungsstand.
- **Reinigung:** In der Kachel Maßnahmen ein zweiter Knopf „Weiterleiten an die Reiniger“, vorerst gesperrt. Die Reiniger bekommen später eine eigene Meldeliste (noch zu entwickeln).

### Umgesetzt (10.12.2026)

- **SAG beim Abschluss:** ganz automatisch, kurz und förmlich (`DB.hvAbschlussMelden()`). Gilt, wenn die HV die Meldung schon kennt, egal ob MelderIn oder Hausmeisterei abschließt. Betreff „Erledigt: Nummer (Ihre Nummer): Titel“, steht im Verlauf.
- **Push bei „dringend“:** jede Person der Hausmeisterei bekommt eine eigene Matrix-Nachricht (`DB.pushDringend()`), beim Melden und wenn die meldende Person später auf dringend hochstuft. Nachtruhe stellt jeder Hausmeister in der linken Spalte selbst ein (Karte „Push“, von/bis); in dieser Zeit kommt der Push erst am Ende der Nachtruhe. Voreinstellung: keine Nachtruhe.
- **Nachricht nach der Meldung an die HV:** Nach der Erstmeldung (einzeln aus der Meldung, gemeinsam unter „An HV melden“) und nach dem Bündeln für ein Gewerk öffnet sich „Betroffene informieren?“: MelderIn, Mitwohnende, Ansprechperson und zusätzliche Kontaktpersonen zum An- und Abwählen, ein Text mit Platzhaltern, „Senden“ oder „Nicht senden“. Bei der Person, deren Nummer an die HV geht, steht der Satz „Wir melden Deine Telefonnummer zwecks Kontaktaufnahme an die Hausverwaltung weiter.“ Nicht beim Nachfragen. Kein Haken zur Einwilligung beim Melden (Beschluss).
- **Alternative Kontaktperson:** nur für diese Meldung, in der Hausmeisterei-Ansicht unter „Ansprechperson für HV und Firmen“: Person aus dem Haus oder frei mit Telefon, per Haken deaktivierbar, entfernbar. Sie ersetzt dann überall die Ansprechperson (auch in den Emails an die HV).
- **Zusätzliche Kontaktperson beim Melden:** Auswahl aus der Kontaktliste, „＋ weitere“; wird beim Melden informiert, bekommt alle Nachrichten an die meldende Person mit und sieht die Meldung unter „Meine Meldungen“ (`zusatzIds`, `DB.istZusatz()`).
- **Bündeln erst nach der Erstmeldung:** In der Pille „Nachricht an die Hausverwaltung“ fehlen die Bündel-Knöpfe, bis die Erstmeldung raus ist; vorher heißt sie „An die Hausverwaltung melden“ und enthält den Text einer Erstmeldung.
- **Gewährleistung GU:** nur ein Markieren zur Übersicht (`gewaehrleistung`). Markieren in der Kachel Bearbeitungsstand und für mehrere in der Aktionsbox unter „Alle Meldungen“. Lila Marke in Liste und Kopf, beim Gruppieren nach Dringlichkeit eigene Gruppe „Gewährleistung GU“ mit „Liste für GU“ (Excel), Spalte in jedem Export, keine Erinnerungen an die SAG, ab 31.03.2029 Erinnerung an die Hausmeisterei (Frist 30.06.2029). Sechs Beispielmeldungen sind markiert.
- **Reinigung:** zweiter Knopf „An die Reinigung weiterleiten“ in der Kachel Maßnahmen, gesperrt mit Hinweis „kommt später“.

## Fragen fürs Hausmeistereitreffen

- Automatisch die SAG informieren, wenn ein Fall abgeschlossen ist? Derzeit geht beim Abschließen nichts automatisch raus; die SAG erfährt es nur über „Nachricht an die Hausverwaltung“. (notiert 02.12.2026) → **Ja** (Treffen).
- Brauchen wir eine Verbindung der Emails vom Vorstand an die HV (z. B. Heizungsproblematik)? Falls ja, wie könnte sie aussehen? (notiert 02.12.2026) → **noch zu klären** (Treffen). Denkbare Wege als Gesprächsgrundlage:
  - **Nur sichtbar machen:** Der Vorstand setzt das Postfach der Hausmeisterei in CC. Die Hausmeisterei trägt Wichtiges von Hand in die passende Meldung ein.
  - **In den Verlauf übernehmen:** Emails, die eine Ticketnummer im Betreff tragen (oder an das Meldesystem weitergeleitet werden), landen automatisch im Verlauf der Meldung, so wie die Antworten der HV.
  - **Eigener Vorgang für Hausthemen:** Ein übergeordneter Vorgang „Heizung“ beim Vorstand, mit dem alle Einzelmeldungen dazu verknüpft sind. Die Hausmeisterei sieht den Stand des Vorstands, die MieterInnen bekommen eine gemeinsame Info.
  - **Getrennt lassen:** Vorstandsthemen bleiben außerhalb; in betroffenen Meldungen steht nur ein Hinweis „wird vom Vorstand mit der HV geklärt“.
- Fehlt Euch sonst noch etwas? (notiert 02.12.2026) → siehe „Ergebnisse des Hausmeistereitreffens“.
