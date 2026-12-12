"""Altbestand aus dem Postfach der Hausmeisterei einlesen.

Der Ablauf ist absichtlich dreiteilig:

1. ``export``  – liest das IMAP-Postfach nur lesend und legt je Email eine ``.eml``-Datei
   plus ``manifest.jsonl`` ab.
2. ``analyze`` – parst die Mails, bildet Gesprächsfäden, ordnet sie grob ein und schreibt
   einen Prüfplan (``import-plan.csv``) sowie einen Bericht (``report.html``).
3. ``apply``   – übernimmt den von der Hausmeisterei geprüften Plan in die Datenbank.
   Dabei wird nichts versendet: kein SMTP, keine Matrix, kein Push, keine outbox.

Die importierten Meldungen sind standardmäßig abgeschlossen (``erledigt``) und haben
``next_check=NULL``, damit der Hintergrund-Worker nicht sofort Nachfragen an alte
AbsenderInnen schickt.
"""
