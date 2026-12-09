// Abrechnung von Hausarbeit über die Hausbank in Glashaus (Treibhauscoin, 1 THC = 1 €).
// Im Prototyp SIMULIERT: Es wird nichts gebucht, die Buchungen werden nur hier gespeichert und im
// Verlauf vermerkt. In der echten App ersetzt das Backend der Nextcloud-App KASSE.auszahlen():
// Es ruft die Service-Schnittstelle von Glashaus auf (kind "house_payout", Scope house_payout),
// signiert mit dem Schlüssel des Meldesystems. Der Schlüssel liegt nur am Server, nie im Browser.
// Siehe glashaus/docs/INTEGRATION.md.
//
// Der Stundensatz ist noch nicht festgelegt; er wird hier (Hausmeisterei) bestimmt, nicht in Glashaus.
// Was an die Hausverwaltung (SAG) geht, wird nicht abgerechnet: nur „Hausmeister machen das“.
const KASSE = {
  simuliert: true,
  SATZ_STANDARD: 10, // THC pro Stunde, Platzhalter bis zur Entscheidung

  satz() { const s = Number(DB.d.einstellungen.thcProStunde); return s > 0 ? s : this.SATZ_STANDARD; },
  cent(stunden) { return Math.round(stunden * this.satz() * 100); },
  thc(cent) { return (cent / 100).toLocaleString('de-AT', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' THC'; },
  // Stunden als Zahl: „1,5“, „1.5“, „1:30“
  stunden(text) {
    const t = String(text || '').trim().replace(',', '.'), m = t.match(/^(\d+):(\d{1,2})$/);
    const h = m ? Number(m[1]) + Number(m[2]) / 60 : Number(t);
    return Number.isFinite(h) && h > 0 && h <= 24 ? Math.round(h * 4) / 4 : 0;
  },

  // Eine Buchung je Person. Der Idempotenz-Schlüssel verhindert doppelte Auszahlungen,
  // auch wenn die Abrechnung zweimal abgeschickt wird.
  // auftrag: { meldung, massnahme, positionen: [{ person, stunden }], von }
  auszahlen(auftrag) {
    const { meldung: m, massnahme: x } = auftrag;
    const buchungen = auftrag.positionen.filter(p => p.stunden > 0).map(p => ({
      id: 'kb' + DB.jetzt() + '-' + p.person.id,
      schluessel: `meldesystem:${m.id}:${x.id}:${p.person.id}`,
      anfrage: {
        kind: 'house_payout', category: m.gewerk === 'Reinigung' ? 'cleaning' : 'repair',
        reason: `${m.id}: ${x.was || m.titel} (${String(p.stunden).replace('.', ',')} h)`,
        source_ref: `${m.id}/${x.id}`, amount_cents: this.cent(p.stunden),
        recipient: { user_uid: p.person.uid || p.person.id, display_name: p.person.name },
        actor: { user_uid: auftrag.von.uid || auftrag.von.id },
      },
      person: p.person.name, stunden: p.stunden, cent: this.cent(p.stunden), zeit: DB.jetzt(),
    }));
    const schon = new Set((DB.d.kassenbuchungen || []).map(b => b.schluessel));
    const neu = buchungen.filter(b => !schon.has(b.schluessel));
    (DB.d.kassenbuchungen = DB.d.kassenbuchungen || []).push(...neu);
    return new Promise(fertig => setTimeout(() => fertig({ buchungen: neu }), 400));
  },
};
