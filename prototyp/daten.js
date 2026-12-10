// Datenschicht des Prototyps.
// Alles läuft über das Objekt DB. Später wird nur diese Datei gegen die echte
// Nextcloud-Anbindung getauscht; app.js bleibt gleich.
// Beispieldaten (erfundene Personen, Meldungen und Emails) stehen nur in beispiele.js.

const TAG = 24 * 60 * 60 * 1000;
const SCHLUESSEL = 'treibhaus-meldesystem-v2';


// Raumteams: jedes betreut bestimmte Allgemeinflächen und benennt eine Ansprechperson (plus Vertretung).
// Wer das ist, steht in d.raumteams und wird in der App gepflegt. Die Zuordnung der Orte ist ein Vorschlag.
const RAUMTEAMS = [
  { id: 'PG', name: 'PG Jugendraum', orte: ['Jugendraum'] },
  { id: 'RT1', name: 'RT1 Eingänge, Stiegenhaus & Geschosslager', orte: ['Haustür vorne', 'Haustür hinten', 'Stiegenhaus', 'Gang Stiege', 'Geschosslager', ...[1, 2, 3, 4, 5, 6, 7, 8, 9].map(n => 'Gang Stock ' + n)] },
  { id: 'RT2', name: 'RT2 Bewegungsraum, Ruheraum & Sauna', orte: ['Bewegungsraum', 'Ruheraum', 'Sauna'] },
  { id: 'RT3', name: 'RT3 Werkstatt, Waschküche & Einlagerungsräume', orte: ['Werkstatt', 'Waschküche', 'Einlagerungsraum', 'Lager'] },
  { id: 'RT4', name: 'RT4 Fahrräder', orte: ['Fahrradkeller', 'Fahrradkäfig Erdgeschoss'] },
  { id: 'RT5', name: 'RT5 Multifunktionsraum, Quartiersküche, Galerie & Speis', orte: ['Multifunktionsraum', 'Quartiersküche', 'Galerie', 'Speis', 'Viertelraum', 'Foodcoop'] },
  { id: 'RT6', name: 'RT6 Freiraum & Urban Gardening', orte: ['Außenbereich', 'Garten'] },
  { id: 'RT7', name: 'RT7 Gästezimmer & Bibliothek', orte: ['Gästezimmer', 'Bibliothek'] },
  { id: 'RT8', name: 'RT8 Kochen & Spielen', orte: ['Gemeinschaftsküche', 'Spielraum'] },
];
// Orte, die zu einem Top gehören: Diese Meldungen sehen auch die Mitwohnenden
const TOP_ORTE = ['Wohnung', 'Balkon'];

// Gewerke: damit sich Meldungen bündeln lassen, wenn eine Firma ohnehin ins Haus kommt
const GEWERKE = ['Elektrik', 'Sanitär', 'Heizung & Lüftung', 'Fenster & Türen', 'Schlosser', 'Aufzug', 'Boden, Wand & Maler', 'Geräte', 'Sonstiges'];
const GEWERK_WORTE = [
  ['Aufzug', /aufzug|lift/],
  ['Geräte', /waschmaschine|trockner|kühlschrank|geschirrspüler|herd|saunaofen|beamer/],
  ['Schlosser', /schloss|zylinder|schlüssel|geländer|handlauf|briefkasten|schnapper/],
  ['Heizung & Lüftung', /heiz|thermostat|lüft|warmwasser|dunstabzug|abzug/],
  ['Elektrik', /strom|steckdose|licht|lampe|leuchte|sicherung|klingel|gegensprech|notlicht|bewegungsmelder|schalter|elektr/],
  ['Sanitär', /wasser|wc|spül|abfluss|dusch|hahn|armatur|tropf|undicht|silikon|waschbecken|rinne|fallrohr/],
  ['Fenster & Türen', /fenster|tür|rollo|jalousie|griff/],
  ['Boden, Wand & Maler', /parkett|fliese|riss|schimmel|wand|decke|fleck|boden|regal/],
];
function gewerkVorschlag(text) {
  const t = String(text).toLowerCase(), treffer = GEWERK_WORTE.find(([, muster]) => muster.test(t));
  return treffer ? treffer[0] : 'Sonstiges';
}


// Ticketnummer: Jahr-Monat-laufende Nummer, z. B. 2026-12-052. Der Monat ist der Monat der Meldung,
// die Nummer zählt das ganze Jahr durch und beginnt jedes Jahr wieder mit 001.
const TICKET_MUSTER = /\b\d{4}-\d{2}-\d{3,}\b/g;
function ticketNr(zeit, nr) { const d = new Date(zeit); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(nr).padStart(3, '0')}`; }
function naechsteTicketNr(meldungen, jahr) { return 1 + Math.max(0, ...meldungen.map(m => { const x = /^(\d{4})-\d{2}-(\d+)$/.exec(m.id); return x && Number(x[1]) === jahr ? Number(x[2]) : 0; })); }
// Alle Meldungen nach Datum neu durchnummerieren, auch in Texten und Emails: für die Beispieldaten
// und für ältere Stände mit früheren Formaten (TH-2026-0001, 07-2026-001).
const ALLE_NUMMERN = /TH-\d{4}-\d{4,}|\b\d{2,3}-\d{4}-\d{3,}\b|\b\d{4}-\d{2}-\d{3,}\b/g;
function nummeriereTickets(d) {
  const um = {}, zaehler = {};
  [...d.meldungen].sort((a, b) => a.erstellt - b.erstellt).forEach(m => { const j = new Date(m.erstellt).getFullYear(); zaehler[j] = (zaehler[j] || 0) + 1; um[m.id] = ticketNr(m.erstellt, zaehler[j]); });
  return JSON.parse(JSON.stringify(d).replace(ALLE_NUMMERN, x => um[x] || x));
}
// Gewährleistung des Generalunternehmers (GU): Mängel werden nur markiert, die Reparatur hat bis Ende Juni 2029 Zeit.
// Ab Ende März 2029 erinnert das System an die noch offenen.
const GW_ENDE = new Date(2029, 5, 30).getTime(), GW_ERINNERN_AB = new Date(2029, 2, 31).getTime();

function startDaten() {
  const d = {
    zeitVersatz: 0,
    dokZaehler: 10,
    einstellungen: { hvName: 'Hausverwaltung (Platzhalter)', hvEmail: 'hausverwaltung@example.org', absender: 'hausmeisterei@example.org' },
    personen: [], dokumente: [], meldungen: [], hvPost: [],
  };
  // Erfundene Beispieldaten aus beispiele.js, nur im Prototyp zum Ausprobieren. In der Fassung ohne Beispiele fehlt die Datei.
  if (typeof beispielStart === 'function') beispielStart(d);
  if (typeof mehrBeispiele === 'function') mehrBeispiele(d);
  if (!d.personen.length) d.personen.push({ ...ANGEMELDET });
  return nummeriereTickets(d);
}
// Ohne Beispiele: Platzhalter für die angemeldete Person. In der Nextcloud-App kommt sie aus dem Nextcloud-Konto.
const ANGEMELDET = { id: 'ich', name: 'Angemeldete Person', tuer: '', email: '', tel: '', matrix: '', hausmeisterei: true };

const DB = {
  d: null,
  laden() {
    try { this.d = JSON.parse(localStorage.getItem(SCHLUESSEL)); } catch (e) { this.d = null; }
    if (!this.d) { this.d = startDaten(); this.speichern(); }
    if (typeof KARLSSON !== 'undefined' && !this.person('p5')) { this.d.personen.push({ ...KARLSSON }); this.speichern(); }
    if (!this.d.personen.length) { this.d.personen.push({ ...ANGEMELDET }); this.speichern(); }
    if (typeof mehrBeispiele === 'function' && mehrBeispiele(this.d)) this.speichern();
    if (this.nachziehen()) this.speichern();
  },
  // Bringt ältere gespeicherte Stände auf den aktuellen Aufbau (läuft bei jedem Laden, ändert nur bei Bedarf)
  nachziehen() {
    // Ticketnummern früherer Formate auf Jahr-Monat-Nummer umstellen (nach Datum durchnummeriert)
    let umgestellt = false;
    if (this.d.meldungen.some(m => !/^\d{4}-\d{2}-\d{3,}$/.test(m.id))) { this.d = nummeriereTickets(this.d); umgestellt = true; }
    const d = this.d; let neu = umgestellt;
    // Top-Nummern sind reine Zahlen: ältere Beispielstände mit „1/07“ umstellen, auch in Texten
    const neuTop = { p1: '7', p2: '14', p3: '21', p4: '35' };
    (typeof BEISPIEL_PERSONEN !== 'undefined' ? BEISPIEL_PERSONEN : []).forEach(([, top], i) => { neuTop['p' + (i + 6)] = top; });
    const tausch = [];
    for (const p of d.personen) if (!p.echt && String(p.tuer).includes('/') && neuTop[p.id]) { tausch.push([p.tuer, neuTop[p.id]]); p.tuer = neuTop[p.id]; neu = true; }
    if (tausch.length) {
      const um = s => typeof s === 'string' ? tausch.reduce((x, [a, b]) => x.split('Tür ' + a).join('Top ' + b).split('Top ' + a).join('Top ' + b), s) : s;
      for (const m of d.meldungen) { m.titel = um(m.titel); m.beschreibung = um(m.beschreibung); const t = tausch.find(([a]) => a === m.tuer); if (t) m.tuer = t[1]; for (const v of m.verlauf) v.text = um(v.text); }
      for (const x of d.dokumente) { x.text = um(x.text); x.betreff = um(x.betreff); }
    }
    // Neu-Marke: was die Hausmeisterei noch nicht geöffnet hat
    for (const m of d.meldungen) if (m.gesehenHm === undefined) { m.gesehenHm = !(m.status === 'neu' && !m.quelle && Date.now() + (d.zeitVersatz || 0) - m.erstellt < 3 * TAG); neu = true; }
    if (!d.raumteams) { d.raumteams = typeof BEISPIEL_RAUMTEAMS !== 'undefined' ? JSON.parse(JSON.stringify(BEISPIEL_RAUMTEAMS)) : {}; neu = true; }
    for (const m of d.meldungen) {
      if (m.kontakt.includes('telefon')) { m.kontakt = [...new Set(m.kontakt.map(k => k === 'telefon' ? 'matrix' : k))]; neu = true; }
      if (!m.gewerk) { m.gewerk = gewerkVorschlag(m.titel + ' ' + m.beschreibung); neu = true; }
      // Abschluss durch die meldende Person aus dem Verlauf ableiten (ältere Stände)
      if (m.abschluss === undefined) {
        const v = m.status === 'erledigt' && [...m.verlauf].reverse().find(x => x.art === 'mieter' && /^Als abgeschlossen markiert/.test(x.text));
        m.abschluss = v ? { zeit: v.zeit, wer: v.wer, personId: '', notiz: v.text.replace(/^Als abgeschlossen markiert[.:]?\s*/, ''), gesehen: this.jetzt() - v.zeit > this.ERFOLG_TAGE * TAG, weg: [] } : null;
        neu = true;
      }
    }
    return neu;
  },

  // ---------- Raumteams und Ansprechpersonen ----------
  raumteam(ort) { return RAUMTEAMS.find(t => t.orte.includes(ort)); },
  istTopOrt(ort) { return TOP_ORTE.includes(ort); },
  teamStand(id) { return this.d.raumteams[id] || (this.d.raumteams[id] = { personId: '', ersatzId: '', ersatzAktiv: false }); },
  // Wer für ein Raumteam gerade ansprechbar ist: die Vertretung, wenn sie als zuständig markiert ist
  teamPerson(id) { const s = this.d.raumteams[id] || {}; return this.person(s.ersatzAktiv && s.ersatzId ? s.ersatzId : s.personId) || this.person(s.ersatzId); },
  teamsVon(personId) { return RAUMTEAMS.filter(t => { const s = this.d.raumteams[t.id] || {}; return s.personId === personId || s.ersatzId === personId; }); },
  // Ansprechperson einer Meldung für Hausverwaltung und Firmen: im Top die meldende Person,
  // auf Allgemeinflächen die Person des Raumteams, sonst die Hausmeisterei
  ansprech(m) {
    // Von der Hausmeisterei für diese Meldung angegebene alternative Kontaktperson (lässt sich deaktivieren)
    if (m.altKontakt && m.altKontakt.aktiv) { const p = this.person(m.altKontakt.personId) || {}; return { ...p, name: m.altKontakt.name, tel: m.altKontakt.tel || p.tel || '', rolle: 'alternative Kontaktperson' }; }
    const team = this.raumteam(m.ort);
    if (this.istTopOrt(m.ort) || (!team && this.melder(m).id !== 'aghaus')) return { ...this.melder(m), rolle: this.istTopOrt(m.ort) ? 'Top ' + this.melder(m).tuer : 'hat gemeldet' };
    const p = team && this.teamPerson(team.id);
    if (p) return { ...p, rolle: team.id };
    const hm = this.d.personen.find(x => x.hausmeisterei) || {};
    return { ...hm, rolle: 'Hausmeisterei' };
  },
  ansprechText(m) { const a = this.ansprech(m); return `${a.name || 'Hausmeisterei'}${a.rolle ? ` (${a.rolle})` : ''}${a.tel ? `, Tel. ${a.tel}` : ''}`; },
  // Mitwohnende: gleiche Top-Nummer wie die meldende Person, nur bei Meldungen im Top
  wohntMit(m, personId) { const p = this.person(personId), w = this.melder(m); return !!p && this.istTopOrt(m.ort) && p.tuer && p.tuer !== '–' && w.tuer === p.tuer && !!p.echt === !!w.echt; },
  zustaendig(m, personId) { const t = this.raumteam(m.ort); return !!t && this.teamsVon(personId).includes(t); },
  meldungenImBereich(personId) { const teams = this.teamsVon(personId); return this.d.meldungen.filter(m => teams.includes(this.raumteam(m.ort))); },

  // ---------- Dringlichkeit durch die Hausmeisterei ----------
  // Die Nachricht an die meldende Person geht erst 2 Minuten nach der Umstellung raus (Zeit zum Korrigieren).
  // Ab der Umstellung kann die meldende Person die Dringlichkeit nicht mehr selbst ändern.
  PRIO_WARTEZEIT: 2 * 60 * 1000,
  setzePrio(m, neu, wer) {
    if (m.dringlichkeit === neu) return;
    const urspruenglich = m.prioWechsel ? m.prioWechsel.alt : m.dringlichkeit;
    m.dringlichkeit = neu; m.prioGesperrt = true;
    m.prioWechsel = urspruenglich === neu ? null : { zeit: this.jetzt(), alt: urspruenglich, wer };
  },
  verschickePrio(namen) {
    let n = 0;
    for (const m of this.d.meldungen) {
      const w = m.prioWechsel; if (!w || this.jetzt() - w.zeit < this.PRIO_WARTEZEIT) continue;
      const p = this.melder(m);
      const dok = this.neuesDokument({ art: 'nachricht', von: 'Hausmeisterei', an: p.name, betreff: `Dringlichkeit geändert: ${m.id}`,
        text: `Hallo ${this.vorname(p)},\n\ndie Hausmeisterei hat die Dringlichkeit Deiner Meldung ${m.id} („${m.titel}“) geändert: von „${namen[w.alt]}“ auf „${namen[m.dringlichkeit]}“.\n\nWenn Du das anders siehst, schreib uns bitte über die Meldung.\n\nLiebe Grüße\nDeine Hausmeisterei` });
      this.eintrag(m, 'Meldesystem', 'system', `${this.vorname(p)} über die geänderte Dringlichkeit informiert.`, dok);
      m.prioWechsel = null; n++;
    }
    if (n) this.speichern();
    return n;
  },
  // gibt false zurück, wenn der Browser-Speicher voll ist (Daten bleiben dann nur bis zum Neuladen)
  speichern() { try { localStorage.setItem(SCHLUESSEL, JSON.stringify(this.d)); return true; } catch (e) { return false; } },
  zuruecksetzen() { this.d = startDaten(); this.nachziehen(); this.speichern(); },

  jetzt() { return Date.now() + this.d.zeitVersatz; },
  zeitVor(tage) { this.d.zeitVersatz += tage * TAG; this.speichern(); },

  person(id) { return this.d.personen.find(p => p.id === id); },
  // Wer gemeldet hat: Kontaktdaten vom Konto, Name und Türnummer so, wie sie in der Meldung eingetragen wurden
  // Sind mehrere Mitglieder eines Tops zugeordnet (m.mitIds), stehen alle Namen da.
  melder(m) {
    const alle = [m.personId, ...(m.mitIds || [])].map(id => this.person(id)).filter(Boolean);
    const namen = alle.length > 1 ? { name: this.reihe(alle.map(p => p.name)), vornamen: this.reihe(alle.map(p => p.name.split(' ')[0])) } : {};
    return { ...alle[0], ...namen, ...(m.name ? { name: m.name, vornamen: '' } : {}), ...(m.tuer ? { tuer: m.tuer } : {}) };
  },
  reihe(l) { return l.length > 1 ? l.slice(0, -1).join(', ') + ' und ' + l[l.length - 1] : l[0] || ''; },
  gehoertZu(m, personId) { return m.personId === personId || (m.mitIds || []).includes(personId); },
  // Türnummer zum Namen aus der Kontaktliste; nur wenn der Anfang des Namens eindeutig ist
  tuerZuName(text) {
    const t = String(text).trim().toLowerCase(); if (t.length < 2) return '';
    const treffer = this.d.personen.filter(p => p.name.toLowerCase().startsWith(t));
    return treffer.length === 1 ? treffer[0].tuer : '';
  },
  vorname(p) { return p.vornamen || p.name.split(' ')[0]; },
  meldung(id) { return this.d.meldungen.find(m => m.id === id); },
  // eigene Meldungen und die der Mitwohnenden im selben Top (Allgemeinflächen nur bei der meldenden Person)
  meldungenVon(personId) { return this.d.meldungen.filter(m => this.gehoertZu(m, personId) || this.wohntMit(m, personId) || this.istZusatz(m, personId)); },
  // Zusätzliche Kontaktperson: beim Melden angegeben, bekommt alle Nachrichten und sieht die Meldung unter „Meine Meldungen“
  istZusatz(m, personId) { return (m.zusatzIds || []).includes(personId); },
  dokument(id) { return this.d.dokumente.find(x => x.id === id); },
  anhang(id) { for (const m of this.d.meldungen) { const a = m.anhaenge.find(x => x.id === id); if (a) return a; } return (this.d.extraAnhaenge || []).find(x => x.id === id); },

  neuesDokument(dok) {
    const id = 'd' + this.d.dokZaehler++;
    this.d.dokumente.push({ id, zeit: this.jetzt(), anhaenge: [], ...dok });
    return id;
  },
  eintrag(m, wer, art, text, dok) { m.verlauf.push({ zeit: this.jetzt(), wer, art, text, ...(dok ? { dok } : {}) }); },

  // Liest die Mängelliste aus altbestand.js ein: ein Mangel = eine Meldung, zugeordnet allen Mitgliedern des Tops
  altbestandEinlesen() {
    if (typeof ALTBESTAND === 'undefined' || this.d.altbestand) return 0;
    const jetzt = this.jetzt(), A = ALTBESTAND;
    const kurz = t => { const k = t.replace(/^(Status Quo )?[0-9]{1,2}[.][0-9]{1,2}[.]?([0-9]{4})?[.:]? */, '').replace(/[.:>, -]+$/, ''); return k.length > 70 ? k.slice(0, 68).replace(/ [^ ]*$/, '') + ' …' : k; };
    if (!this.person('aghaus')) this.d.personen.push({ id: 'aghaus', name: 'AG Haus (Mängelliste)', tuer: '–', email: '', tel: '', matrix: '', hausmeisterei: false, echt: true });
    for (const [top, namen] of Object.entries(A.haushalte)) namen.forEach((name, i) => { if (!this.person(`t${top}-${i}`)) this.d.personen.push({ id: `t${top}-${i}`, name, tuer: top, email: '', tel: '', matrix: '', hausmeisterei: false, echt: true, ...((A.kontakte || {})[name] || {}) }); });
    let n = 0;
    for (const e of A.maengel) if (!e.wie) e.m.forEach((roh, i) => {
      const erledigt = roh.startsWith('[E] '), gelb = roh.startsWith('[G] '), text = erledigt || gelb ? roh.slice(4) : roh;
      const namen = e.top ? A.haushalte[e.top] : [], ids = namen.map((x, j) => `t${e.top}-${j}`);
      let vermerk = `Aus der ${A.quelle.replace('.xlsx', '')} übernommen (Zeile ${e.z}, Mangel ${i + 1}).`;
      if (namen.length > 1) vermerk += ` Top ${e.top} wird von ${this.reihe(namen)} bewohnt; die Meldung ist ${namen.length === 2 ? 'beiden' : 'allen ' + namen.length} zugeordnet.`;
      if (e.top && !namen.length) vermerk += ` Für Top ${e.top} steht kein erwachsenes Mitglied in der Wohnungsliste; die Meldung ist noch niemandem zugeordnet.`;
      if (gelb) vermerk += ' In der Liste gelb markiert, deshalb als dringend übernommen.';
      if (erledigt) vermerk += ' In der Liste als erledigt gekennzeichnet.';
      const m = {
        id: ticketNr(jetzt, naechsteTicketNr(this.d.meldungen, new Date(jetzt).getFullYear())),
        personId: ids[0] || 'aghaus', mitIds: ids.slice(1), name: e.top && !namen.length ? `Top ${e.top} (niemand zugeordnet)` : '', tuer: e.top ? String(e.top) : '',
        titel: kurz(text), beschreibung: text, ort: e.top ? 'Wohnung' : e.ort, dringlichkeit: gelb ? 1 : 2, kontakt: ['email'],
        status: erledigt ? 'erledigt' : 'neu', hvNr: '', erstellt: jetzt, abfrageTage: 14, naechsteAbfrage: erledigt ? null : jetzt + 14 * TAG, abfrageGesendetFuer: null,
        hvErinnerungTage: 7, hvErinnerungPause: false, letzteHvAktion: null, anhaenge: [], verlauf: [], vermerk, quelle: 'maengelliste',
      };
      if (i === 0) for (const x of A.maengel) if (x.wie === e.z) this.doppeltAnhaengen(m, x);
      this.eintrag(m, 'Übernahme aus der Mängelliste', 'system', m.vermerk);
      this.d.meldungen.push(m); n++;
    });
    this.d.altbestand = true; this.speichern();
    return n;
  },
  // Trägt nach, was in altbestand.js nach dem Einlesen ergänzt wurde: neue Mitglieder, Kontaktdaten,
  // und ordnet Meldungen zu, die bisher niemandem gehörten. Läuft bei jedem Laden, ändert nur bei Bedarf.
  altbestandNachtragen() {
    if (typeof ALTBESTAND === 'undefined' || !this.d.altbestand) return;
    const A = ALTBESTAND; let neu = false;
    for (const [top, namen] of Object.entries(A.haushalte)) namen.forEach((name, i) => {
      const id = `t${top}-${i}`, k = (A.kontakte || {})[name] || {};
      let p = this.person(id);
      if (!p) { p = { id, name, tuer: top, email: '', tel: '', matrix: '', hausmeisterei: false, echt: true }; this.d.personen.push(p); neu = true; }
      for (const f of ['tel', 'email']) if (k[f] && p[f] !== k[f]) { p[f] = k[f]; neu = true; }
    });
    for (const m of this.d.meldungen) {
      const namen = m.quelle === 'maengelliste' && m.personId === 'aghaus' && m.tuer ? A.haushalte[m.tuer] || [] : [];
      if (!namen.length) continue;
      const ids = namen.map((x, j) => `t${m.tuer}-${j}`), satz = `Nachträglich ${this.reihe(namen)} zugeordnet (Top ${m.tuer}).`;
      m.personId = ids[0]; m.mitIds = ids.slice(1); m.name = '';
      m.vermerk = m.vermerk.replace(/ Für Top [0-9]+ steht kein erwachsenes Mitglied[^.]*[.]/, '') + ' ' + satz;
      this.eintrag(m, 'Übernahme aus der Mängelliste', 'system', satz);
      neu = true;
    }
    // Doppelte Zeilen der Liste (wie: …), die schon als eigene Meldung eingelesen wurden, zusammenlegen
    const ausZeile = z => this.d.meldungen.find(m => m.quelle === 'maengelliste' && m.vermerk.includes(`(Zeile ${z}, Mangel 1)`));
    for (const x of A.maengel) if (x.wie) {
      const alt = ausZeile(x.z), haupt = ausZeile(x.wie);
      if (!alt || !haupt) continue;
      const satz = this.doppeltAnhaengen(haupt, x) + ` Die Meldung ${alt.id} ist darin aufgegangen.`;
      this.eintrag(haupt, 'Übernahme aus der Mängelliste', 'system', satz);
      this.d.meldungen = this.d.meldungen.filter(m => m !== alt);
      neu = true;
    }
    if (neu) this.speichern();
  },
  // hängt den Text einer doppelten Listenzeile an die Meldung an und gibt den Vermerk-Satz zurück
  doppeltAnhaengen(m, x) {
    const texte = x.m.map(t => t.startsWith('[E] ') || t.startsWith('[G] ') ? t.slice(4) : t);
    const satz = `Zeile ${x.z} der Liste betrifft denselben Mangel und ist hier mit eingetragen.`;
    m.beschreibung += `\n\nZweiter Eintrag in der Mängelliste (Zeile ${x.z}): ${texte.join(' · ')}`;
    m.vermerk += ' ' + satz;
    return satz;
  },

  neueMeldung(person, f, anhaenge) {
    const jetzt = this.jetzt();
    const id = ticketNr(jetzt, naechsteTicketNr(this.d.meldungen, new Date(jetzt).getFullYear()));
    const m = {
      id, personId: person.id, name: (f.name || '').trim(), tuer: (f.tuer || '').trim(), titel: f.titel, beschreibung: f.beschreibung, ort: f.ort,
      dringlichkeit: Number(f.dringlichkeit), kontakt: f.kontakt, status: 'neu', hvNr: '',
      erstellt: jetzt, abfrageTage: 14, naechsteAbfrage: jetzt + 14 * TAG, abfrageGesendetFuer: null,
      hvErinnerungTage: 7, hvErinnerungPause: false, letzteHvAktion: null, anhaenge: anhaenge || [], verlauf: [],
      gewerk: gewerkVorschlag(f.titel + ' ' + f.beschreibung), gesehenHm: false, zusatzIds: f.zusatz || [],
    };
    this.eintrag(m, m.name || person.name, 'mieter', 'Meldung erstellt' + (m.anhaenge.length ? `, ${m.anhaenge.length} ${m.anhaenge.length === 1 ? 'Datei' : 'Dateien'} angehängt.` : '.'));
    this.d.meldungen.push(m);
    // Allgemeinfläche: die Ansprechperson des Raumteams erfährt per Email davon
    const team = this.raumteam(m.ort), zust = team && this.teamPerson(team.id);
    if (zust && zust.id !== person.id) {
      const dok = this.neuesDokument({ art: 'email', von: this.d.einstellungen.absender, an: zust.email || zust.name, betreff: `Neue Meldung in Deinem Bereich: ${m.id}`,
        text: `Hallo ${this.vorname(zust)},\n\nin Deinem Bereich (${team.name}) wurde ein Schaden gemeldet:\n\n${m.id}: ${m.titel}\nOrt: ${m.ort}\nGemeldet von: ${m.name || person.name}\n\n${m.beschreibung}\n\nDu bist als Ansprechperson für die Hausverwaltung und für Firmen eingetragen. Die Meldung findest Du unter „Mein Bereich“.\n\nLiebe Grüße\nDeine Hausmeisterei` });
      this.eintrag(m, 'Meldesystem', 'system', `${zust.name} als Ansprechperson (${team.id}) per Email informiert.`, dok);
    }
    this.speichern();
    return m;
  },

  // Abfragen an MieterInnen: fällig, wenn offen und Termin erreicht
  faelligeAbfragen(personId) {
    return this.meldungenVon(personId).filter(m => m.status !== 'erledigt' && m.naechsteAbfrage && m.naechsteAbfrage <= this.jetzt());
  },
  // Verschickt (im Prototyp: speichert) für jede fällige Abfrage genau eine Email an die MieterIn
  verschickeAbfragen() {
    let n = 0;
    for (const m of this.d.meldungen) {
      if (m.status === 'erledigt' || !m.naechsteAbfrage || m.naechsteAbfrage > this.jetzt() || m.abfrageGesendetFuer === m.naechsteAbfrage) continue;
      const p = this.melder(m), link = 'https://wir.treibhausdonaufeld.at/apps/meldungen/#/' + m.id;
      const dok = this.neuesDokument({ art: 'email', von: this.d.einstellungen.absender, an: p.email, betreff: `Ist das Problem gelöst? ${m.id}: ${m.titel}`,
        text: `Hallo ${this.vorname(p)},\n\nam ${new Date(m.erstellt).toLocaleDateString('de-AT')} hast Du uns gemeldet: „${m.titel}“ (Ticket ${m.id}).\n\nIst das Problem inzwischen gelöst?\n\nJa, erledigt: ${link}/ja\nNein, noch offen: ${link}/nein\n\nAuf der Seite kannst Du uns auch noch etwas mitgeben.\n\nLiebe Grüße\nDeine Hausmeisterei` });
      this.eintrag(m, 'Meldesystem', 'system', `Nachfrage per Email an ${this.vorname(p)} gesendet.`, dok);
      m.abfrageGesendetFuer = m.naechsteAbfrage; n++;
    }
    if (n) this.speichern();
  },
  // Nachrichten an weitere Personen (Firma, Gutachter, Nachbarhaus …), bei denen die Antwort überfällig ist
  faelligeWeitere() {
    const l = [];
    for (const m of this.d.meldungen) if (m.status !== 'erledigt') for (const w of m.weitere || []) if (!w.erledigt && w.erinnern && w.zeit + w.tage * TAG <= this.jetzt()) l.push({ m, w });
    return l;
  },
  // Erinnern lässt sich erst, nachdem wirklich eine Nachricht an die Hausverwaltung gegangen ist
  // ---------- Abschluss durch die meldende Person ----------
  // Markierung in der Liste, bis jemand aus der Hausmeisterei die Meldung öffnet, und ein Erfolgsbanner
  // für jede Person der Hausmeisterei: 3 Tage lang, bis sie es selbst wegklickt.
  ERFOLG_TAGE: 3,
  abschliessenDurchMelder(m, person, notiz) {
    m.status = 'erledigt'; m.naechsteAbfrage = null;
    m.abschluss = { zeit: this.jetzt(), wer: person.name, personId: person.id, notiz: (notiz || '').trim(), gesehen: false, weg: [] };
  },
  // Abschluss automatisch an die Hausverwaltung melden, wenn sie die Meldung kennt (kurz und förmlich)
  hvAbschlussMelden(m) {
    if (!this.hvNachrichtRaus(m)) return;
    const e = this.d.einstellungen, nr = m.hvNr ? ` (Ihre Nummer: ${m.hvNr})` : '', ort = m.ort + (this.istTopOrt(m.ort) ? ', Top ' + this.melder(m).tuer : '');
    const dok = this.neuesDokument({ art: 'email', von: e.absender, an: e.hvEmail, betreff: `Erledigt: ${m.id}${nr}: ${m.titel}`,
      text: `Sehr geehrte Damen und Herren,\n\ndie Meldung ${m.id}${nr} „${m.titel}“ (${ort}) ist erledigt und wurde bei uns abgeschlossen.\n\nMit freundlichen Grüßen\nHausmeisterei Treibhaus Donaufeld` });
    this.eintrag(m, 'Meldesystem', 'system', 'Abschluss automatisch an die Hausverwaltung gemeldet.', dok);
  },
  // Push über Matrix an jede Person der Hausmeisterei, wenn eine Meldung als dringend eingestuft wird.
  // Wer Nachtruhe eingestellt hat, bekommt ihn in dieser Zeit erst an deren Ende.
  pushDringend(m) {
    const hm = this.d.personen.filter(p => p.hausmeisterei); if (!hm.length) return;
    const jetzt = new Date(this.jetzt()), std = jetzt.getHours() + jetzt.getMinutes() / 60;
    const ruht = p => { const r = p.nachtruhe; if (!r || !r.an) return false; return r.von > r.bis ? std >= r.von || std < r.bis : std >= r.von && std < r.bis; };
    const sofort = hm.filter(p => !ruht(p)), spaeter = hm.filter(ruht), w = this.melder(m), ort = m.ort + (this.istTopOrt(m.ort) ? ', Top ' + w.tuer : '');
    const dok = this.neuesDokument({ art: 'nachricht', von: 'Meldesystem', an: hm.map(p => p.name).join(', '), betreff: `Dringend: ${m.id}`,
      text: `🚨 Dringende Meldung ${m.id}\n${m.titel}\nOrt: ${ort}\nGemeldet von ${w.name}\n\n${m.beschreibung}` });
    const vn = p => p.name.split(' ')[0], teile = [sofort.length ? this.reihe(sofort.map(vn)) + ' sofort' : '', ...spaeter.map(p => `${vn(p)} um ${String(p.nachtruhe.bis).padStart(2, '0')}:00 Uhr (Nachtruhe)`)].filter(Boolean);
    this.eintrag(m, 'Meldesystem', 'system', `Dringend: Push über Matrix an die Hausmeisterei, ${teile.join(', ')}.`, dok);
  },
  erfolge(personId) {
    const jetzt = this.jetzt();
    return this.d.meldungen.filter(m => m.status === 'erledigt' && m.abschluss && jetzt - m.abschluss.zeit < this.ERFOLG_TAGE * TAG && !m.abschluss.weg.includes(personId))
      .sort((a, b) => b.abschluss.zeit - a.abschluss.zeit);
  },
  // MieterInnen können ihre Meldung nur bearbeiten, solange sie offen und noch nicht an die Hausverwaltung gemeldet ist
  bearbeitbar(m) { return m.status !== 'erledigt' && !this.hvNachrichtRaus(m); },
  hvNachrichtRaus(m) { return m.verlauf.some(v => v.art === 'hm' && /an die Hausverwaltung (gemeldet|gesendet)/.test(v.text)); },
  gwOffen() { return this.d.meldungen.filter(m => m.gewaehrleistung && m.status !== 'erledigt'); },
  // Erinnerungen für die Hausmeisterei: gemeldet, aber seit X Tagen nichts von der HV
  faelligeHvErinnerungen() {
    return this.d.meldungen.filter(m => m.status === 'gemeldet' && !m.hvErinnerungPause && !m.gewaehrleistung && this.hvNachrichtRaus(m)
      && m.letzteHvAktion && m.letzteHvAktion + m.hvErinnerungTage * TAG <= this.jetzt());
  },
};
DB.laden();
