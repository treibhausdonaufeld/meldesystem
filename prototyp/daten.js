// Datenschicht des Prototyps.
// Alles läuft über das Objekt DB. Später wird nur diese Datei gegen die echte
// Nextcloud-Anbindung getauscht; app.js bleibt gleich.
// ALLE PERSONEN, MELDUNGEN UND EMAILS HIER SIND ERFUNDEN.

const TAG = 24 * 60 * 60 * 1000;
const SCHLUESSEL = 'treibhaus-meldesystem-v2';
// Mit Server (backend/) setzt /config.js window.MELDESYSTEM. Ohne (z. B. GitHub Pages) bleibt alles im Browser.
const SERVER = window.MELDESYSTEM && window.MELDESYSTEM.server ? window.MELDESYSTEM : null;

// ---------- Verbindung zum Server ----------
// Laden und Anlegen geschehen synchron, damit app.js unverändert bleiben kann; Änderungen gehen im Hintergrund raus.
function serverAnfrage(methode, pfad, daten) {
  const x = new XMLHttpRequest();
  x.open(methode, pfad, false);
  if (daten !== undefined) x.setRequestHeader('Content-Type', 'application/json');
  x.send(daten === undefined ? null : JSON.stringify(daten));
  if (x.status === 401) { location.href = 'auth/login'; throw new Error('Bitte anmelden'); }
  if (x.status < 200 || x.status >= 300) throw new Error(`Server antwortet ${x.status}`);
  return JSON.parse(x.responseText);
}
// Je Meldung die Felder als Text, um beim Speichern nur Geändertes zu schicken
function meldungAbdruck(m) { const a = {}; for (const k of Object.keys(m)) if (k !== 'verlauf') a[k] = JSON.stringify(m[k]); a.__verlauf = m.verlauf.length; return a; }

function beispielBild(text, farbe) {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="640" height="420"><rect width="640" height="420" fill="${farbe}"/><circle cx="520" cy="90" r="60" fill="rgba(255,255,255,.25)"/><rect x="80" y="150" width="300" height="190" rx="14" fill="rgba(255,255,255,.35)"/><text x="320" y="390" font-family="sans-serif" font-size="26" fill="#fff" text-anchor="middle">${text}</text></svg>`;
  return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
}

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

const KARLSSON ={ id: 'p5', name: 'Karlsson vom Dach', tuer: '51', email: 'karlsson@example.org', tel: '0660 000 00 05', matrix: '@karlsson:treibhaus', hausmeisterei: false };

// Ticketnummer (vorläufiges Format): Top der meldenden Person, Jahr, laufende Nummer im Jahr, z. B. 07-2026-052.
// Top zweistellig (ohne Top „00“), laufende Nummer dreistellig, beginnt jedes Jahr wieder mit 001.
const TICKET_MUSTER = /\b\d{2,3}-\d{4}-\d{3,}\b/g;
function ticketNr(tuer, jahr, nr) { const t = String(tuer || '').trim(); return `${/^\d+$/.test(t) ? t.padStart(2, '0') : '00'}-${jahr}-${String(nr).padStart(3, '0')}`; }
// nächste freie laufende Nummer im Jahr (zählt auch Nummern im alten Format TH-JJJJ-0001 mit)
function naechsteTicketNr(meldungen, jahr) { return 1 + Math.max(0, ...meldungen.map(m => { const x = /(\d{4})-(\d+)$/.exec(m.id); return x && Number(x[1]) === jahr ? Number(x[2]) : 0; })); }

function startDaten() {
  const jetzt = Date.now();
  const vor = (tage, stunden = 0) => jetzt - tage * TAG - stunden * 3600000;
  const hv = 'hausverwaltung@example.org', hm = 'hausmeisterei@example.org';
  const basis = { abfrageTage: 14, hvErinnerungTage: 7, hvErinnerungPause: false, hvNr: '', anhaenge: [], abfrageGesendetFuer: null };
  const d = {
    zeitVersatz: 0,
    dokZaehler: 10,
    einstellungen: { hvName: 'Hausverwaltung (Platzhalter)', hvEmail: hv, absender: hm },
    personen: [
      { id: 'p1', name: 'Mira Beispiel', tuer: '7', email: 'mira@example.org', tel: '0660 000 00 01', matrix: '@mira:treibhaus', hausmeisterei: false },
      { id: 'p2', name: 'Jonas Muster', tuer: '14', email: 'jonas@example.org', tel: '0660 000 00 02', matrix: '@jonas:treibhaus', hausmeisterei: true },
      { id: 'p3', name: 'Aylin Probe', tuer: '21', email: 'aylin@example.org', tel: '0660 000 00 03', matrix: '@aylin:treibhaus', hausmeisterei: false },
      { id: 'p4', name: 'Theo Vorlage', tuer: '35', email: 'theo@example.org', tel: '0660 000 00 04', matrix: '@theo:treibhaus', hausmeisterei: true },
      KARLSSON,
    ],
    dokumente: [
      { id: 'd1', art: 'email', zeit: vor(8), von: hm, an: hv, betreff: 'Schadensmeldung Treibhaus Donaufeld: 07-2026-001', anhaenge: ['a1'],
        text: 'Sehr geehrte Damen und Herren,\n\nim Namen der Hausmeisterei der Baugruppe Treibhaus Donaufeld melden wir folgenden Schaden:\n\nTicket 07-2026-001\nBetrifft: Heizung im Wohnzimmer bleibt kalt\nOrt: Wohnung, Top 7\n\nDer Heizkörper im Wohnzimmer wird seit drei Tagen nicht mehr warm.\n\nVielen Dank und freundliche Grüße\nJonas Muster\nHausmeisterei Treibhaus Donaufeld' },
      { id: 'd2', art: 'email', zeit: vor(19), von: hm, an: hv, betreff: 'Schadensmeldung Treibhaus Donaufeld: 21-2026-002', anhaenge: [],
        text: 'Sehr geehrte Damen und Herren,\n\nwir melden folgenden Schaden:\n\nTicket 21-2026-002\nBetrifft: Wasserhahn in der Küche tropft\nOrt: Wohnung, Top 21\n\nVielen Dank und freundliche Grüße\nTheo Vorlage\nHausmeisterei Treibhaus Donaufeld' },
      { id: 'd3', art: 'email', zeit: vor(12), von: hv, an: hm, betreff: 'AW: Schadensmeldung Treibhaus Donaufeld: 21-2026-002', anhaenge: [],
        text: 'Sehr geehrte Hausmeisterei,\n\nzu 21-2026-002: Der Installateur ist beauftragt und meldet sich wegen eines Termins. Unsere Vorgangsnummer: HV-48213\n\nMit freundlichen Grüßen\nIhre Hausverwaltung' },
      { id: 'd4', art: 'nachricht', zeit: vor(11), von: 'Theo Vorlage (Hausmeisterei)', an: 'Aylin Probe', betreff: 'Nachricht zu 21-2026-002', anhaenge: [],
        text: 'Hallo Aylin,\n\ndie Hausverwaltung hat einen Installateur beauftragt. Er meldet sich bei Dir wegen eines Termins.\n\nLiebe Grüße\nTheo (Hausmeisterei)' },
    ],
    meldungen: [
      { ...basis, id: '07-2026-001', personId: 'p1', titel: 'Heizung im Wohnzimmer bleibt kalt',
        beschreibung: 'Der Heizkörper im Wohnzimmer wird seit drei Tagen nicht mehr warm, die anderen funktionieren. Entlüften hat nichts gebracht.',
        ort: 'Wohnung', dringlichkeit: 1, kontakt: ['matrix'], status: 'gemeldet',
        erstellt: vor(9), naechsteAbfrage: vor(9) + 14 * TAG, letzteHvAktion: vor(8),
        anhaenge: [{ id: 'a1', name: 'heizkoerper.jpg', typ: 'image/svg+xml', groesse: 48000, daten: beispielBild('Beispielfoto: Heizkörper', '#c2553f'), von: 'Mira Beispiel', zeit: vor(9) }],
        verlauf: [
          { zeit: vor(9), wer: 'Mira Beispiel', art: 'mieter', text: 'Meldung erstellt, 1 Datei angehängt.' },
          { zeit: vor(8), wer: 'Jonas Muster (Hausmeisterei)', art: 'hm', text: 'Per Email an die Hausverwaltung gemeldet.', dok: 'd1' },
        ] },
      { ...basis, id: '21-2026-002', personId: 'p3', titel: 'Wasserhahn in der Küche tropft',
        beschreibung: 'Der Wasserhahn tropft dauerhaft, auch wenn er fest zugedreht ist.',
        ort: 'Wohnung', dringlichkeit: 3, kontakt: ['email'], status: 'gemeldet', hvNr: 'HV-48213',
        erstellt: vor(20), naechsteAbfrage: vor(6), letzteHvAktion: vor(12),
        verlauf: [
          { zeit: vor(20), wer: 'Aylin Probe', art: 'mieter', text: 'Meldung erstellt.' },
          { zeit: vor(19), wer: 'Theo Vorlage (Hausmeisterei)', art: 'hm', text: 'Per Email an die Hausverwaltung gemeldet.', dok: 'd2' },
          { zeit: vor(12), wer: 'Hausverwaltung', art: 'hv', text: 'Der Installateur ist beauftragt und meldet sich wegen eines Termins.\nVorgangsnummer der HV: HV-48213', dok: 'd3' },
          { zeit: vor(11), wer: 'Theo Vorlage (Hausmeisterei)', art: 'hm', text: 'Nachricht an Aylin gesendet.', dok: 'd4' },
        ] },
      { ...basis, id: '07-2026-003', personId: 'p1', titel: 'Licht vor Top 7 flackert',
        beschreibung: 'Die Deckenlampe vor Top 7 flackert und geht manchmal ganz aus.',
        ort: 'Gang Stiege', dringlichkeit: 2, kontakt: ['matrix'], status: 'neu',
        erstellt: vor(1, 3), naechsteAbfrage: vor(1, 3) + 14 * TAG, letzteHvAktion: null,
        anhaenge: [{ id: 'a2', name: 'lampe-gang.jpg', typ: 'image/svg+xml', groesse: 51000, daten: beispielBild('Beispielfoto: Lampe im Gang', '#45508a'), von: 'Mira Beispiel', zeit: vor(1, 3) }],
        verlauf: [{ zeit: vor(1, 3), wer: 'Mira Beispiel', art: 'mieter', text: 'Meldung erstellt, 1 Datei angehängt.' }] },
      { ...basis, id: '35-2026-004', personId: 'p4', titel: 'Tür zum Fahrradkeller schließt nicht',
        beschreibung: 'Die Tür fällt nicht mehr ins Schloss und steht nachts offen.',
        ort: 'Fahrradkeller', dringlichkeit: 1, kontakt: ['email', 'matrix'], status: 'neu',
        erstellt: vor(0, 5), naechsteAbfrage: vor(0, 5) + 14 * TAG, letzteHvAktion: null,
        verlauf: [{ zeit: vor(0, 5), wer: 'Theo Vorlage', art: 'mieter', text: 'Meldung erstellt.' }] },
      { ...basis, id: '21-2026-005', personId: 'p3', titel: 'Saunaofen heizt nicht auf',
        beschreibung: 'Der Ofen bleibt lauwarm, die Kontrolllampe blinkt.',
        ort: 'Sauna', dringlichkeit: 2, kontakt: ['email'], status: 'erledigt', hvNr: 'HV-47990',
        erstellt: vor(40), naechsteAbfrage: null, letzteHvAktion: vor(33),
        verlauf: [
          { zeit: vor(40), wer: 'Aylin Probe', art: 'mieter', text: 'Meldung erstellt.' },
          { zeit: vor(39), wer: 'Jonas Muster (Hausmeisterei)', art: 'hm', text: 'Per Email an die Hausverwaltung gemeldet.' },
          { zeit: vor(33), wer: 'Hausverwaltung', art: 'hv', text: 'Elektriker kommt am Donnerstag.\nVorgangsnummer der HV: HV-47990' },
          { zeit: vor(30), wer: 'Aylin Probe', art: 'mieter', text: 'Als abgeschlossen markiert: Elektriker war da, funktioniert wieder.' },
        ] },
    ],
    hvPost: [
      { id: 'm1', von: hv, betreff: 'AW: Schadensmeldungen Treibhaus Donaufeld', zeit: vor(0, 2), verarbeitet: false,
        text: 'Sehr geehrte Hausmeisterei,\n\nvielen Dank für Ihre Meldungen.\n\nZu 07-2026-001 (Heizung): Wir haben die Firma für Heizungstechnik beauftragt. Der Techniker meldet sich telefonisch bei der Mieterin. Unsere Vorgangsnummer: HV-48377\n\nZu 21-2026-002 (Wasserhahn): Der Installateur kommt am kommenden Dienstag zwischen 8 und 10 Uhr. Unsere Vorgangsnummer: HV-48213\n\nMit freundlichen Grüßen\nIhre Hausverwaltung' },
    ],
  };
  if (typeof mehrBeispiele === 'function') mehrBeispiele(d); // weitere erfundene Meldungen aus beispiele.js (zusammen 50)
  return d;
}

const DB = {
  d: null,
  laden() {
    if (SERVER) return this.serverLaden();
    try { this.d = JSON.parse(localStorage.getItem(SCHLUESSEL)); } catch (e) { this.d = null; }
    if (!this.d) { this.d = startDaten(); this.speichern(); }
    if (!this.person('p5')) { this.d.personen.push({ ...KARLSSON }); this.speichern(); }
    if (typeof mehrBeispiele === 'function' && mehrBeispiele(this.d)) this.speichern();
    if (this.nachziehen()) this.speichern();
  },
  // Bringt ältere gespeicherte Stände auf den aktuellen Aufbau (läuft bei jedem Laden, ändert nur bei Bedarf)
  nachziehen() {
    // Ticketnummern im alten Format TH-JJJJ-0001 auf Top-Jahr-Nummer umstellen, auch in allen Texten und Emails
    let umgestellt = false;
    if (this.d.meldungen.some(m => /^TH-\d{4}-\d+$/.test(m.id))) {
      const um = {};
      for (const m of this.d.meldungen) { const x = /^TH-(\d{4})-(\d+)$/.exec(m.id); if (x) um[m.id] = ticketNr(this.melder(m).tuer, Number(x[1]), Number(x[2])); }
      this.d = JSON.parse(JSON.stringify(this.d).replace(/TH-\d{4}-\d{4,}/g, x => um[x] || x));
      umgestellt = true;
    }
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
    if (SERVER) return 0; // macht der Server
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
  // ---------- Serverbetrieb ----------
  serverLaden() {
    this.d = serverAnfrage('GET', 'api/state');
    // Ohne Anmeldung und mit leerem Server: Beispieldaten des Prototyps übernehmen, damit man etwas sieht
    if (SERVER.dev && !this.d.meldungen.length && !localStorage.getItem('meldesystem-ohne-beispiele')) {
      const b = startDaten(); this.d = b; this.nachziehen();
      try { serverAnfrage('POST', 'api/dev/seed', b); } catch (e) { console.warn(e); }
      this.d = serverAnfrage('GET', 'api/state');
    }
    this.merke();
  },
  // Stand merken, gegen den beim nächsten Speichern verglichen wird
  merke() {
    const d = this.d;
    this.basis = { meldungen: new Map(d.meldungen.map(m => [m.id, meldungAbdruck(m)])), doks: new Set(d.dokumente.map(x => x.id)),
      raumteams: JSON.stringify(d.raumteams), hvPost: new Map((d.hvPost || []).map(x => [x.id, JSON.stringify(x)])),
      extra: JSON.stringify(d.extraAnhaenge || []), einst: JSON.stringify(d.einstellungen) };
  },
  ausstehend: 0,
  serverSpeichern() {
    const b = this.basis, d = this.d, paket = { meldungen: [], dokumente: d.dokumente.filter(x => !b.doks.has(x.id)) };
    for (const m of d.meldungen) {
      const alt = b.meldungen.get(m.id); if (!alt) continue; // neue Meldungen legt neueMeldung() direkt an
      const felder = {}; for (const k of Object.keys(m)) if (k !== 'verlauf' && JSON.stringify(m[k]) !== alt[k]) felder[k] = m[k];
      const verlaufNeu = m.verlauf.slice(alt.__verlauf);
      if (Object.keys(felder).length || verlaufNeu.length) paket.meldungen.push({ id: m.id, felder, verlaufNeu });
    }
    if (JSON.stringify(d.raumteams) !== b.raumteams) paket.raumteams = d.raumteams;
    const post = (d.hvPost || []).filter(x => b.hvPost.get(x.id) !== JSON.stringify(x)); if (post.length) paket.hvPost = post;
    if (JSON.stringify(d.extraAnhaenge || []) !== b.extra) paket.extraAnhaenge = d.extraAnhaenge;
    if (JSON.stringify(d.einstellungen) !== b.einst) paket.einstellungen = d.einstellungen;
    if (!paket.meldungen.length && !paket.dokumente.length && Object.keys(paket).length === 2) return;
    this.merke(); this.ausstehend++;
    this.kette = (this.kette || Promise.resolve()).then(() => fetch('api/sync', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(paket) }))
      .then(r => { if (r.status === 401) location.href = 'auth/login'; if (!r.ok) throw new Error('Server antwortet ' + r.status); return r.json(); })
      .then(antwort => {
        // Was der Server daraus gemacht hat (Dateien als Link, Einträge vom Server) übernehmen
        for (const neu of antwort.meldungen) { const m = this.meldung(neu.id); if (m) { Object.assign(m, neu); m.verlauf = neu.verlauf; } else this.d.meldungen.push(neu); this.basis.meldungen.set(neu.id, meldungAbdruck(this.meldung(neu.id))); }
        if (antwort.extraAnhaenge) { this.d.extraAnhaenge = antwort.extraAnhaenge; this.basis.extra = JSON.stringify(antwort.extraAnhaenge); }
        if (this.d.version === antwort.vorher) this.d.version = antwort.version; // eigene Änderung, kein Neuladen nötig
      })
      .catch(e => { this.fehler = true; if (this.beiFehler) this.beiFehler(e); })
      .finally(() => { this.ausstehend--; });
  },
  // Neuen Stand vom Server holen, wenn sich dort etwas geändert hat (eingegangene Emails, andere Personen)
  async aktualisieren() {
    if (!SERVER || this.ausstehend) return false;
    try {
      const v = await (await fetch('api/version')).json();
      if (v.version === this.d.version && !this.fehler) return false;
      const d = await (await fetch('api/state')).json();
      if (this.ausstehend) return false;
      this.d = d; this.fehler = false; this.merke(); return true;
    } catch (e) { return false; }
  },
  // gibt false zurück, wenn der Browser-Speicher voll ist (Daten bleiben dann nur bis zum Neuladen)
  speichern() { if (SERVER) { this.serverSpeichern(); return true; } try { localStorage.setItem(SCHLUESSEL, JSON.stringify(this.d)); return true; } catch (e) { return false; } },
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
  meldungenVon(personId) { return this.d.meldungen.filter(m => this.gehoertZu(m, personId) || this.wohntMit(m, personId)); },
  dokument(id) { return this.d.dokumente.find(x => x.id === id); },
  anhang(id) { for (const m of this.d.meldungen) { const a = m.anhaenge.find(x => x.id === id); if (a) return a; } return (this.d.extraAnhaenge || []).find(x => x.id === id); },

  neuesDokument(dok) {
    const id = SERVER ? 'd' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8) : 'd' + this.d.dokZaehler++;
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
        id: ticketNr(e.top, new Date(jetzt).getFullYear(), naechsteTicketNr(this.d.meldungen, new Date(jetzt).getFullYear())),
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
    if (SERVER) {
      this.serverSpeichern(); // offene Änderungen zuerst
      const a = serverAnfrage('POST', 'api/tickets', { f, anhaenge: anhaenge || [] });
      this.d.meldungen.push(a.meldung);
      for (const x of a.dokumente) if (!this.dokument(x.id)) this.d.dokumente.push(x);
      this.basis.meldungen.set(a.meldung.id, meldungAbdruck(a.meldung)); for (const x of a.dokumente) this.basis.doks.add(x.id);
      return a.meldung;
    }
    const jetzt = this.jetzt();
    const jahr = new Date(jetzt).getFullYear(), id = ticketNr(f.tuer || person.tuer, jahr, naechsteTicketNr(this.d.meldungen, jahr));
    const m = {
      id, personId: person.id, name: (f.name || '').trim(), tuer: (f.tuer || '').trim(), titel: f.titel, beschreibung: f.beschreibung, ort: f.ort,
      dringlichkeit: Number(f.dringlichkeit), kontakt: f.kontakt, status: 'neu', hvNr: '',
      erstellt: jetzt, abfrageTage: 14, naechsteAbfrage: jetzt + 14 * TAG, abfrageGesendetFuer: null,
      hvErinnerungTage: 7, hvErinnerungPause: false, letzteHvAktion: null, anhaenge: anhaenge || [], verlauf: [],
      gewerk: gewerkVorschlag(f.titel + ' ' + f.beschreibung), gesehenHm: false,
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
    if (SERVER) return; // macht der Server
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
  erfolge(personId) {
    const jetzt = this.jetzt();
    return this.d.meldungen.filter(m => m.status === 'erledigt' && m.abschluss && jetzt - m.abschluss.zeit < this.ERFOLG_TAGE * TAG && !m.abschluss.weg.includes(personId))
      .sort((a, b) => b.abschluss.zeit - a.abschluss.zeit);
  },
  // MieterInnen können ihre Meldung nur bearbeiten, solange sie offen und noch nicht an die Hausverwaltung gemeldet ist
  bearbeitbar(m) { return m.status !== 'erledigt' && !this.hvNachrichtRaus(m); },
  hvNachrichtRaus(m) { return m.verlauf.some(v => v.art === 'hm' && /an die Hausverwaltung (gemeldet|gesendet)/.test(v.text)); },
  // Erinnerungen für die Hausmeisterei: gemeldet, aber seit X Tagen nichts von der HV
  faelligeHvErinnerungen() {
    return this.d.meldungen.filter(m => m.status === 'gemeldet' && !m.hvErinnerungPause && this.hvNachrichtRaus(m)
      && m.letzteHvAktion && m.letzteHvAktion + m.hvErinnerungTage * TAG <= this.jetzt());
  },
};
DB.laden();
