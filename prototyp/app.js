// Oberfläche des Prototyps. Daten kommen ausschließlich über DB (daten.js).

const DRINGLICHKEIT = {
  1: { kurz: 'Dringend', lang: 'Dringend', bsp: 'z. B. Heizung ausgefallen, kein Warmwasser' },
  2: { kurz: 'Bald', lang: 'Sollte bald erledigt werden', bsp: 'z. B. flackerndes Licht im Gang' },
  3: { kurz: 'Hat Zeit', lang: 'Hat Zeit, darf aber nicht vergessen werden', bsp: 'z. B. Schaden am Parkett' },
};
const STATUS = { neu: 'Noch nicht gemeldet', gemeldet: 'Gemeldet und in Bearbeitung', erledigt: 'Abgeschlossen' };
const KONTAKT = { matrix: 'Matrix/Element', email: 'Email' };
const ORT_ICON = {
  'Sonstiges': '📍', 'Außenbereich': '🌳', 'Bewegungsraum': '🤸', 'Bibliothek': '📚', 'Fahrradkäfig Erdgeschoss': '🚲', 'Fahrradkeller': '🚲',
  'Foodcoop': '🥕', 'Gang Stiege': '🚪', 'Gemeinschaftsküche': '🍳', 'Haustür hinten': '🔑', 'Haustür vorne': '🔑', 'Lager': '📦',
  'Quartiersküche': '🍲', 'Ruheraum': '🛋️', 'Sauna': '🧖', 'Stiegenhaus': '🪜', 'Viertelraum': '🏘️', 'Waschküche': '🧺', 'Werkstatt': '🔧', 'Wohnung': '🏠',
  'Balkon': '🪴', 'Jugendraum': '🎧', 'Geschosslager': '📦', 'Einlagerungsraum': '📦', 'Multifunktionsraum': '🎪', 'Galerie': '🖼️', 'Speis': '🥫', 'Garten': '🌻', 'Gästezimmer': '🛏️', 'Spielraum': '🧸', ...Object.fromEntries([1, 2, 3, 4, 5, 6, 7, 8, 9].map(n => ['Gang Stock ' + n, '🚪'])),
};
// „Sonstiges“ ganz oben, danach alphabetisch
const ORTE = ['Sonstiges', ...Object.keys(ORT_ICON).filter(o => o !== 'Sonstiges').sort((a, b) => a.localeCompare(b, 'de'))];

const S = { gefeiert: new Set(), personId: 'p2', modus: 'mieter', ansicht: 'meine', meldungId: null, dokId: null, zurueck: null, auswahl: new Set(), zu: new Set(), entwurf: null, filter: 'offen', neuDateien: [] };
try { const g = JSON.parse(localStorage.getItem('treibhaus-ui') || '{}'); if (DB.person(g.personId)) { S.personId = g.personId; S.modus = g.modus || 'mieter'; } S.gruppe = g.gruppe || 'keine'; S.sort = g.sort || 'dringend'; } catch (e) {}
function merkeUi() { try { localStorage.setItem('treibhaus-ui', JSON.stringify({ personId: S.personId, modus: S.modus, gruppe: S.gruppe, sort: S.sort })); } catch (e) {} }

const $ = sel => document.querySelector(sel);
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const zeit = t => new Date(t).toLocaleString('de-AT', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
const datum = t => new Date(t).toLocaleDateString('de-AT', { day: '2-digit', month: '2-digit', year: 'numeric' });
const ich = () => DB.person(S.personId);
const alsHm = () => ich().name + ' (Hausmeisterei)';
const kontaktWert = (p, k) => (k === 'email' ? p.email : k === 'telefon' ? p.tel : p.matrix) || 'noch nicht hinterlegt';
const kontaktText = m => m.kontakt.map(k => KONTAKT[k]).join(', ');
// Telefon kann die App nicht bedienen: Nachrichten gehen per Email/Matrix, sonst als Email-Ersatz
const versandWege = m => { const w = m.kontakt.filter(k => k !== 'telefon').map(k => KONTAKT[k]); return w.length ? w : ['Email']; };
const versandHinweis = m => `Geht per ${versandWege(m).join(' und ')} und erscheint in der Meldung.` + (m.kontakt.includes('telefon') && m.kontakt.length === 1 ? ' (Telefon lässt sich nicht automatisch bedienen, deshalb Email.)' : '');
const mz = (n, eins, viele) => `${n} ${n === 1 ? eins : viele}`;

function toast(text) {
  const t = $('#toast'); t.textContent = text; t.hidden = false;
  clearTimeout(toast.timer); toast.timer = setTimeout(() => { t.hidden = true; }, 2800);
}
function kopiere(text) {
  const ok = () => toast('Kopiert: ' + text);
  const alt = () => { const t = document.createElement('textarea'); t.value = text; document.body.append(t); t.select(); try { document.execCommand('copy'); ok(); } catch (e) { toast('Kopieren nicht möglich'); } t.remove(); };
  if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(ok, alt); else alt();
}
// Feld „An“ für Emails an die Hausverwaltung: Hauptadresse plus beliebig viele weitere Empfänger (eintippen oder aus dem Haus wählen)
const anFeld = (wert, weitere = '') => `<div class="anfeld"><input type="text" name="an" required value="${esc(wert)}" aria-label="An">
    <input type="hidden" name="weitereAn" value="${esc(weitere)}"><div class="anzusatz"></div>
    <div class="anwahl" hidden><select data-c="anperson" aria-label="Person aus dem Haus"><option value="">Person aus dem Haus …</option>${DB.d.personen.filter(x => x.id !== 'aghaus' && x.email).sort((a, b) => a.name.localeCompare(b.name, 'de')).map(x => `<option value="${esc(x.email)}">${esc(x.name)} · ${esc(x.email)}</option>`).join('')}</select>
      <input type="text" data-c="anfrei" placeholder="oder Adresse eintippen und Enter" autocomplete="off" aria-label="Weitere Adresse"></div></div>`;
const anListe = feld => feld.querySelector('[name=weitereAn]').value.split('|').filter(Boolean);
function anZeigen(feld) {
  const l = anListe(feld);
  feld.querySelector('.anzusatz').innerHTML = l.map(a => `<span class="anchip">${esc(a)}<button type="button" data-a="anweg" data-v="${esc(a)}" aria-label="${esc(a)} entfernen" title="Entfernen">✕</button></span>`).join('')
    + '<button type="button" class="plus klein mini" data-a="anplus" aria-label="Weiteren Empfänger hinzufügen" title="Weiteren Empfänger hinzufügen"><span>+</span></button>' + (l.length ? '' : '<span class="hint">weitere Empfänger</span>');
  if (S.entwurf && feld.closest('[data-f=hvsenden]')) S.entwurf.weitere = l.join('|');
}
function anDazu(feld, adresse) {
  const a = String(adresse).trim().replace(/[,;]+$/, ''); if (!a) return;
  if (!a.includes('@')) return toast('Bitte eine Email-Adresse eintragen');
  feld.querySelector('[name=weitereAn]').value = [...new Set([...anListe(feld), a])].join('|'); anZeigen(feld);
}
const alleAn = f => [f.an, ...(f.weitereAn || '').split('|')].map(x => x.trim()).filter(Boolean).join(', ');

// Telefonnummern, Email-Adressen und Matrix-Namen werden überall anklickbar: ein Klick kopiert sie.
// Gilt nicht für die Texte von Emails und Nachrichten selbst. Erwartet bereits maskierten Text (esc).
const KOPIER_MUSTER = /@[\w.-]+:[\w.-]+|[\w.+-]+@[\w-]+(?:\.[\w-]+)+|(?<![\w-])(?:\+|0)\d[\d \/()-]{5,}\d/g;
const kopierbar = html => String(html).replace(KOPIER_MUSTER, x => `<button type="button" class="kopier" data-a="kopiere" data-v="${x}" title="Klicken zum Kopieren">${x}</button>`);
function sichern() { if (!DB.speichern()) toast('Browser-Speicher voll: Änderungen gehen beim Neuladen verloren'); }
function gehe(ansicht, meldungId) { S.ansicht = ansicht; if (meldungId !== undefined) S.meldungId = meldungId; zeichne(); $('#content').scrollTop = 0; }
function oeffneDok(id) { S.zurueck = { ansicht: S.ansicht, meldungId: S.meldungId }; S.dokId = id; gehe('dokument'); }

const pillD = d => `<span class="pill d${d}">${DRINGLICHKEIT[d].kurz}</span>`;
const pillS = s => `<span class="pill s-${s}">${STATUS[s]}</span>`;
const zurueck = (a, v, text) => `<button class="btn small back" data-a="${a}" ${v ? `data-v="${v}"` : ''}>← ${text}</button>`;

// ---------- Dateien ----------
const istBild = a => a.daten && a.typ.startsWith('image/');
const kb = n => n > 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' KB';
function liesDatei(datei) {
  return new Promise(fertig => {
    const basis = { id: 'a' + Date.now() + Math.random().toString(36).slice(2, 7), name: datei.name, typ: datei.type || 'application/octet-stream', groesse: datei.size, von: ich().name, zeit: DB.jetzt() };
    const leser = new FileReader();
    leser.onerror = () => fertig({ ...basis, daten: null });
    leser.onload = () => {
      if (!basis.typ.startsWith('image/') || basis.typ === 'image/svg+xml') return fertig({ ...basis, daten: datei.size < 400000 ? leser.result : null });
      const bild = new Image(); // Fotos werden verkleinert, damit sie in den Browser-Speicher passen
      bild.onerror = () => fertig({ ...basis, daten: null });
      bild.onload = () => {
        const f = Math.min(1, 1400 / Math.max(bild.width, bild.height)), c = document.createElement('canvas');
        c.width = Math.round(bild.width * f); c.height = Math.round(bild.height * f);
        c.getContext('2d').drawImage(bild, 0, 0, c.width, c.height);
        fertig({ ...basis, typ: 'image/jpeg', daten: c.toDataURL('image/jpeg', 0.8) });
      };
      bild.src = leser.result;
    };
    leser.readAsDataURL(datei);
  });
}
const liesDateien = liste => Promise.all([...(liste || [])].filter(d => d.size).map(liesDatei));
function anhangHtml(a, mitHaken) {
  const haken = mitHaken ? `<input type="checkbox" data-c="entwurfanhang" value="${a.id}" ${mitHaken.an ? 'checked' : ''} aria-label="${esc(a.name)} mitsenden">` : '';
  const bild = istBild(a) ? `<button type="button" class="thumb" data-a="bild" data-v="${a.id}" title="Vergrößern"><img src="${a.daten}" alt="${esc(a.name)}"></button>` : `<span class="thumb file">📄</span>`;
  return `<div class="anhang">${bild}<div class="anhang-text">${haken}<span title="${esc(a.name)}">${esc(a.name)}</span><span class="hint">${kb(a.groesse)}${a.daten && !istBild(a) ? ` · <a href="${a.daten}" download="${esc(a.name)}">Laden</a>` : ''}</span></div></div>`;
}
const neuDateienHtml = () => S.neuDateien.length ? `<div class="anhaenge">${S.neuDateien.map(a => `<div class="anhang-wrap">${anhangHtml(a)}<button type="button" class="kreuz klein" data-a="neudateiweg" data-v="${a.id}" aria-label="${esc(a.name)} entfernen" title="Entfernen">✕</button></div>`).join('')}</div>` : '';
const kiZeile = (art, id) => `<div class="row ki"><button type="button" class="btn small" data-a="vorschlag" data-art="${art}" data-v="${id || ''}">✨ Textvorschlag</button><button type="button" class="btn small" data-a="vorschlagweg" hidden>↩ Mein Text</button><span class="hint">Simuliert, noch kein echtes Sprachmodell</span></div>`;
// Ort: frei eintippen oder aus der aufklappenden Vorschlagsliste wählen
const ortFeld = (wert, pflicht) => `<div class="kombi"><input type="text" name="ort" data-kombi ${pflicht ? 'required' : ''} maxlength="60" value="${esc(wert || '')}" placeholder="Ort wählen oder selbst eintippen …" autocomplete="off"><div class="kombi-liste" hidden></div></div>`;
function zeigeOrte(feld) {
  const t = feld.value.trim().toLowerCase(), box = feld.parentElement.querySelector('.kombi-liste');
  const passend = !t || ORTE.some(o => o.toLowerCase() === t) ? ORTE : ORTE.filter(o => o.toLowerCase().includes(t));
  box.innerHTML = passend.map(o => `<button type="button" data-a="ortwahl" data-v="${esc(o)}"><span>${ORT_ICON[o]}</span>${esc(o)}</button>`).join('') || `<div class="hint">Kein Vorschlag. „${esc(feld.value.trim())}“ wird so übernommen.</div>`;
  box.hidden = false;
}
// Schieberegler für Zeiträume in Tagen, mit mitlaufender Anzeige
const tageText = n => n % 7 === 0 ? mz(n / 7, 'Woche', 'Wochen') : mz(n, 'Tag', 'Tagen');
const tageRegler = (name, wert, max = 28) => `<div class="regler"><input type="range" name="${name}" min="1" max="${max}" step="1" value="${wert}" data-regler><output>nach ${tageText(Number(wert))}</output></div>`;
const dateiFeld = text => `<div class="drops"><label class="drop"><input type="file" name="dateien" multiple accept="image/*,.pdf,.doc,.docx,.txt"><span>📎 ${text}</span><span class="hint">Fotos, PDF oder andere Dateien</span></label><label class="drop kamera"><input type="file" name="dateien" accept="image/*" capture="environment"><span>📷 Foto aufnehmen</span><span class="hint">mit der Kamera von Handy oder Tablet</span></label></div>`;
// Spracheingabe: nur, wenn der Browser sie anbietet
const SPRACHE = window.SpeechRecognition || window.webkitSpeechRecognition;

// ---------- Navigation ----------
// Handy-Ansicht: gleiche Regel wie im Stylesheet
const HANDY = matchMedia('(max-width: 820px)');
HANDY.addEventListener('change', () => zeichneNav());
function zeichneNav() {
  const p = ich();
  if (!p.hausmeisterei && S.modus === 'hm') { S.modus = 'mieter'; S.ansicht = 'meine'; }
  $('#avatar').textContent = p.name.split(' ').map(w => w[0]).join('');
  let h = '';
  if (p.hausmeisterei) {
    h += `<div class="switch" role="tablist">
      <button data-a="modus" data-v="mieter" class="${S.modus === 'mieter' ? 'on' : ''}">Meine Meldungen</button>
      <button data-a="modus" data-v="hm" class="${S.modus === 'hm' ? 'on' : ''}">Hausmeisterei</button></div>`;
  }
  const nav = (ansicht, icon, text, zahl, alarm) => `<button class="nav-item ${S.ansicht === ansicht ? 'on' : ''}" data-a="gehe" data-v="${ansicht}"><span><span class="nav-icon">${icon}</span>${text}</span>${zahl ? `<span class="count ${alarm ? 'alert' : ''}">${zahl}</span>` : ''}</button>`;
  if (S.modus === 'mieter') {
    const offen = DB.meldungenVon(p.id).filter(m => m.status !== 'erledigt').length;
    h += `<button class="btn primary wide neu-knopf" data-a="gehe" data-v="neu"><span aria-hidden="true">+</span> Neue Meldung</button><div class="nav-liste">`;
    h += nav('meine', '🗂️', 'Meine Meldungen', offen, DB.faelligeAbfragen(p.id).length > 0);
    if (DB.teamsVon(p.id).length) h += nav('bereich', '🧰', 'Mein Bereich', DB.meldungenImBereich(p.id).filter(m => m.status !== 'erledigt').length);
  } else {
    const alle = DB.d.meldungen;
    h += '<div class="nav-liste">';
    h += nav('alle', '🗂️', 'Alle Meldungen', alle.filter(m => m.status !== 'erledigt').length);
    h += nav('hvmelden', '✉️', 'An HV melden', alle.filter(m => m.status === 'neu').length, true);
    h += nav('posteingang', '📬', 'Posteingang HV', DB.d.hvPost.filter(m => !m.verarbeitet).length, true);
    h += nav('erinnerungen', '⏰', 'Erinnerungen', DB.faelligeHvErinnerungen().length + DB.faelligeWeitere().length + (DB.jetzt() >= GW_ERINNERN_AB && DB.gwOffen().length ? 1 : 0), true);
    h += nav('gewerke', '🧑‍🔧', 'Gewerke bündeln');
    h += nav('raumteams', '🏘️', 'Ansprechpartner RT');
  }
  h += `</div>${S.modus === 'hm' ? pushEinstellung(p) : ''}<div class="nav-spacer"></div>
    <details class="demo-klapp" ${HANDY.matches ? '' : 'open'}><summary>⚙️ Demo</summary>
    <div class="demo"><strong>Nur im Prototyp</strong>
      <span>Angemeldet als:</span>
      <select data-c="person">${DB.d.personen.map(x => `<option value="${x.id}" ${x.id === p.id ? 'selected' : ''}>${esc(x.name)} · Top ${esc(x.tuer)}${x.hausmeisterei ? ' · HM' : ''}</option>`).join('')}</select>
      <span>Heute ist der ${datum(DB.jetzt())}</span>
      <button class="btn small" data-a="zeit">Zeit vorspulen: + 1 Woche</button>
      <button class="btn small" data-a="hvantwort">HV-Antwort simulieren</button>
      ${typeof ALTBESTAND !== 'undefined' && !DB.d.altbestand ? `<button class="btn small" data-a="altbestand">Mängelliste einlesen (echte Daten)</button>` : ''}
      <button class="btn small" data-a="reset">${typeof beispielStart === 'function' ? 'Beispieldaten zurücksetzen' : 'Alles zurücksetzen'}</button>
    </div></details>`;
  $('#nav').innerHTML = h;
  document.body.dataset.ansicht = S.ansicht;
  const ak = $('#aktion'), box = aktionsbox(); if (ak) { if (ak.innerHTML !== box) ak.innerHTML = box; ak.hidden = !box; }
  const an = $('#nav .nav-item.on'); if (an && HANDY.matches) an.scrollIntoView({ block: 'nearest', inline: 'center' });
}

// ---------- Listen ----------
// opt: true = mit Auswahlpunkt; oder { wahl, stand, neu } für Auswahlpunkt, Stand zum Umschalten und NEU-Marke
function liste(meldungen, mitPerson, opt) {
  if (!meldungen.length) return `<div class="empty"><div class="empty-icon">🌱</div>Hier ist gerade nichts zu tun.</div>`;
  const o = opt === true ? { wahl: true } : opt || {};
  return `<div class="tickets">${meldungen.map(m => {
    const p = DB.melder(m), fertig = m.status === 'erledigt', top = DB.istTopOrt(m.ort) && p.tuer && p.tuer !== '–' ? ' · Top ' + p.tuer : '';
    return `
    <div class="ticket ${fertig ? 'fertig' : `d${m.dringlichkeit}-rand`} ${o.wahl && S.auswahl.has(m.id) ? 'gewaehlt' : ''}" data-a="oeffne" data-v="${m.id}" data-id="${m.id}" tabindex="0" role="button">
      ${o.neu && m.gesehenHm === false ? '<span class="neu-marke" title="Noch nicht geöffnet">NEU</span>' : ''}${o.neu && m.status === 'erledigt' && m.abschluss && !m.abschluss.gesehen ? '<span class="fertig-marke" title="Von der meldenden Person abgeschlossen, noch nicht angesehen">✓ Von MelderIn abgeschlossen</span>' : ''}
      ${o.wahl ? `<label class="wahlzone" title="Auswählen"><input type="checkbox" class="punkt" data-c="auswahl" value="${m.id}" ${S.auswahl.has(m.id) ? 'checked' : ''} aria-label="${m.id} auswählen"><span class="ticket-icon">${ORT_ICON[m.ort] || '📍'}</span></label>` : `<div class="ticket-icon">${ORT_ICON[m.ort] || '📍'}</div>`}
      <div class="ticket-main"><div class="ticket-ort">${esc(m.ort + top)}${mitPerson ? ` <span class="ort-name">· ${esc(p.name)}</span>` : ''}</div><div class="ticket-titel">${esc(m.titel)}</div>
        <div class="hint"><span class="nr">${m.id}</span> · ${datum(m.erstellt)}${m.anhaenge.length ? ` · 📎 ${m.anhaenge.length}` : ''}${m.gewaehrleistung ? ' · <span class="gw-tag">🛡️ Gewährleistung GU</span>' : ''}</div></div>
      <div class="ticket-pills">${fertig ? '<span></span>' : pillD(m.dringlichkeit)}${o.stand ? `<button type="button" class="pill s-${m.status} standknopf" data-a="standwahl" data-v="${m.id}" title="Stand ändern">${STATUS[m.status]} <span aria-hidden="true">▾</span></button>` : pillS(m.status)}</div>
    </div>`; }).join('')}</div>`;
}
// Stand einer Meldung setzen (aus der Liste oder für mehrere auf einmal)
function setzeStand(m, neu) {
  if (m.status === neu) return false;
  const alt = m.status; m.status = neu;
  if (neu !== 'erledigt') m.abschluss = null;
  if (neu === 'erledigt') m.naechsteAbfrage = null; else if (!m.naechsteAbfrage) m.naechsteAbfrage = DB.jetzt() + m.abfrageTage * TAG;
  if (neu === 'gemeldet' && !m.letzteHvAktion) m.letzteHvAktion = DB.jetzt();
  DB.eintrag(m, alsHm(), 'hm', `Stand geändert: ${STATUS[alt]} → ${STATUS[neu]}.`);
  if (neu === 'erledigt') DB.hvAbschlussMelden(m);
  return true;
}

// ---------- MieterInnen ----------
function ansichtMeine() {
  const p = ich();
  const meine = DB.meldungenVon(p.id).sort((a, b) => (a.status === 'erledigt') - (b.status === 'erledigt') || b.erstellt - a.erstellt);
  let h = `<div class="row spread"><div><h1>Hallo ${esc(DB.vorname(p))} 👋</h1><p class="sub">Deine Meldungen${p.tuer && p.tuer !== '–' ? ' · Top ' + esc(p.tuer) : ''}${meine.some(m => !DB.gehoertZu(m, p.id)) ? ' · auch die Deiner Mitwohnenden' : ''}</p></div>
    <button class="btn primary" data-a="gehe" data-v="neu">+ Neue Meldung</button></div>`;
  for (const m of DB.faelligeAbfragen(p.id)) {
    h += `<form class="card ask" data-f="abfrage" data-id="${m.id}">
      <div class="ask-kopf">💬 <strong>Ist das Problem gelöst?</strong></div>
      <div><span class="nr">${m.id}</span> · ${esc(m.titel)}</div>
      <label>Möchtest Du der Hausmeisterei noch etwas mitgeben? <span class="hint">(optional)</span></label>
      <textarea name="notiz" placeholder="z. B. Handwerker war da, aber es tropft wieder"></textarea>
      <div class="row" style="margin-top:12px">
        <button class="btn primary" name="antwort" value="ja">Ja, erledigt</button>
        <button class="btn" name="antwort" value="nein">Nein, noch offen</button>
        <span class="hint">Nächste Nachfrage in</span>
        <select name="tage" style="width:auto"><option value="14">2 Wochen</option><option value="21">3 Wochen</option><option value="28">4 Wochen</option></select>
        <button type="button" class="btn small" disabled title="Kommt später: Sprachnachricht wird in Text umgewandelt">🎤 Sprachnachricht</button>
      </div></form>`;
  }
  return h + liste(meine, meine.some(m => !DB.gehoertZu(m, p.id)));
}

function formularFelder(m, p) {
  const d = m ? m.dringlichkeit : 2, k = m ? m.kontakt : ['matrix'], fest = m && m.prioGesperrt;
  return `
    <label>Wo?</label>
    ${ortFeld(m && m.ort, true)}
    <label>Was ist das Problem? <span class="hint">(kurzer Titel)</span></label>
    <input type="text" name="titel" required maxlength="100" value="${esc(m ? m.titel : '')}" placeholder="z. B. Heizung im Schlafzimmer bleibt kalt">
    <label>Beschreibung</label>
    <div class="mit-mikro"><textarea name="beschreibung" required placeholder="Was genau, seit wann, was hast Du schon versucht?">${esc(m ? m.beschreibung : '')}</textarea>${SPRACHE ? '<button type="button" class="btn small mikro" data-a="diktat" title="Beschreibung einsprechen">🎤 Einsprechen</button>' : ''}</div>
    <label>Wie dringend ist es?${fest ? ' <span class="hint">(von der Hausmeisterei festgelegt)</span>' : ''}</label>
    <div class="choice">${[1, 2, 3].map(n => `<label class="wahl d${n}-rand"><input type="radio" name="dringlichkeit" value="${n}" ${d === n ? 'checked' : ''} ${fest ? 'disabled' : ''}><span><strong>${n}. ${DRINGLICHKEIT[n].lang}</strong><br><span class="hint">${DRINGLICHKEIT[n].bsp}</span></span></label>`).join('')}</div>
    <label>Wie möchtest Du von den HausmeisterInnen kontaktiert werden? <span class="hint">(mehrere möglich)</span></label>
    <div class="choice inline">${Object.keys(KONTAKT).map(x => `<label class="wahl"><input type="checkbox" name="kontakt" value="${x}" ${k.includes(x) ? 'checked' : ''}><span>${KONTAKT[x]}<br><span class="hint">${esc(kontaktWert(p, x))}</span></span></label>`).join('')}</div>
    <label>Zusätzliche Kontaktperson informieren <span class="hint">(optional; bekommt alle Nachrichten zur Meldung und sieht sie unter „Meine Meldungen“)</span></label>
    <div class="zusatz-liste">${(m && m.zusatzIds && m.zusatzIds.length ? m.zusatzIds : ['']).map(id => zusatzZeile(id, p)).join('')}</div>
    <button type="button" class="btn small zusatz-plus" data-a="zusatzplus">＋ weitere</button>`;
}
const zusatzZeile = (id, p) => `<div class="zusatz-zeile"><select name="zusatz" aria-label="Zusätzliche Kontaktperson"><option value="">Person aus der Kontaktliste wählen …</option>${DB.d.personen.filter(x => x.id !== p.id && x.id !== 'aghaus' && !!x.echt === !!p.echt).sort((a, b) => a.name.localeCompare(b.name, 'de')).map(x => `<option value="${x.id}" ${x.id === id ? 'selected' : ''}>${esc(x.name)}${x.tuer && x.tuer !== '–' ? ' · Top ' + esc(x.tuer) : ''}</option>`).join('')}</select><button type="button" class="btn small zusatz-weg" data-a="zusatzweg" title="Entfernen" aria-label="Entfernen">✕</button></div>`;
// Alternative Kontaktperson für HV und Firmen, nur für diese Meldung, von der Hausmeisterei angegeben
function altKontaktHtml(m) {
  const a = m.altKontakt, liste = DB.d.personen.filter(x => x.id !== 'aghaus' && !!x.echt === !!DB.melder(m).echt);
  return `<div class="altkontakt nodruck">${a ? `<label class="haken"><input type="checkbox" data-c="altaktiv" data-id="${m.id}" ${a.aktiv ? 'checked' : ''}> Alternative Kontaktperson ${a.aktiv ? 'aktiv' : 'deaktiviert'}: ${esc(a.name)}</label>` : ''}
    <details class="alt-klapp"><summary class="btn small">👤 ${a ? 'Andere Kontaktperson ändern' : 'Andere Kontaktperson angeben'}</summary>
      <form data-f="altkontakt" data-id="${m.id}"><input type="text" name="name" required list="alt-namen" value="${esc(a ? a.name : '')}" placeholder="Name aus dem Haus oder frei eintippen" autocomplete="off">
        <datalist id="alt-namen">${liste.map(x => `<option value="${esc(x.name)}">`).join('')}</datalist>
        <input type="tel" name="tel" value="${esc(a ? a.tel : '')}" placeholder="Telefon (bei Personen aus dem Haus automatisch)">
        <div class="row" style="justify-content:flex-end;margin-top:6px">${a ? `<button type="button" class="btn small" data-a="altweg" data-id="${m.id}">Entfernen</button>` : ''}<button class="btn small primary">Speichern</button></div></form></details></div>`;
}
// Nach der Meldung an die HV: Vorschlag, die Betroffenen zu informieren (wird bearbeitet und von Hand gesendet oder abgelehnt)
function infoEmpfaenger(ids) {
  const l = [];
  for (const id of ids) {
    const m = DB.meldung(id); if (!m) continue;
    const a = DB.ansprech(m), schon = new Set();
    const dazu = (p, rolle) => { if (!p || !p.id || p.id === 'aghaus' || schon.has(p.id)) return; schon.add(p.id); l.push({ m, p, rolle, tel: p.id === a.id }); };
    [m.personId, ...(m.mitIds || [])].forEach(pid => dazu(DB.person(pid), 'hat gemeldet'));
    if (a.id && a.rolle !== 'Hausmeisterei') dazu(DB.person(a.id), a.rolle === 'alternative Kontaktperson' ? 'alternative Kontaktperson' : 'Ansprechperson ' + a.rolle);
    (m.zusatzIds || []).forEach(pid => dazu(DB.person(pid), 'zusätzliche Kontaktperson'));
  }
  return l;
}
function zeigeInfoVorschlag(ids, kopf) {
  const l = infoEmpfaenger(ids); if (!l.length) return false;
  S.info = l;
  $('#info-text').innerHTML = `${kopf} Vorschlag: die Betroffenen informieren. Abwählen, wer nichts bekommen soll, Text anpassen und senden, oder „Nicht senden“.`;
  $('#info-empf').innerHTML = l.map((x, i) => `<label class="haken"><input type="checkbox" name="wer" value="${i}" checked> <b>${esc(x.p.name)}</b> <span class="hint">${esc(x.rolle)} · ${esc(x.m.id)}${x.tel ? ' · Telefonnummer geht an die HV' : ''}</span></label>`).join('');
  $('#infovorschlag textarea').value = `Hallo {Vorname},\n\ndie Meldung {Ticket} („{Titel}“) haben wir an die Hausverwaltung weitergegeben.{Telefonsatz}\n\nSobald wir mehr wissen, melden wir uns.\n\nLiebe Grüße\n${DB.vorname(ich())} (Hausmeisterei)`;
  $('#infovorschlag').showModal(); wachseAlle(true);
  return true;
}
// Linke Spalte der Hausmeisterei: Push bei „dringend“, Nachtruhe je Person einstellbar
function pushEinstellung(p) {
  const r = p.nachtruhe || { an: false, von: 22, bis: 7 }, std = (von, bis, wert) => Array.from({ length: bis - von + 1 }, (_, i) => (von + i) % 24).map(h => `<option value="${h}" ${h === wert ? 'selected' : ''}>${String(h).padStart(2, '0')}:00</option>`).join('');
  return `<details class="demo-klapp push-klapp" ${HANDY.matches ? '' : 'open'}><summary>🔔 Push</summary><div class="demo"><strong>Push bei „dringend“</strong>
    <label class="haken"><input type="checkbox" data-c="ruhean" ${r.an ? 'checked' : ''}> Nachtruhe</label>
    <span class="ruhe-zeit">von <select data-c="ruhevon" ${r.an ? '' : 'disabled'} aria-label="Nachtruhe von">${std(18, 24, r.von)}</select> bis <select data-c="ruhebis" ${r.an ? '' : 'disabled'} aria-label="Nachtruhe bis">${std(4, 11, r.bis)}</select></span>
    <span class="hint">${r.an ? `Nachts kommt der Push erst um ${String(r.bis).padStart(2, '0')}:00 Uhr.` : 'Dringende Meldungen kommen immer sofort.'}</span></div></details>`;
}

function ansichtNeu() {
  const p = ich();
  return `${zurueck('gehe', 'meine', 'Zurück zur Übersicht')}
    <h1>Neue Meldung</h1><p class="sub">Schaden oder Störung an die Hausmeisterei melden</p>
    <form class="form card" data-f="neu">
      <div class="grid2">
        <div><label style="margin-top:0">Name</label><input type="text" name="name" required maxlength="80" value="${esc(p.name)}" placeholder="Karlsson vom Dach" list="namen" autocomplete="off"><datalist id="namen">${DB.d.personen.map(x => `<option value="${esc(x.name)}">`).join('')}</datalist></div>
        <div><label style="margin-top:0">Top</label><input type="text" name="tuer" required maxlength="10" value="${esc(p.tuer)}" placeholder="51" autocomplete="off"></div>
      </div>
      <p class="hint">Name und Top kommen von Deinem Konto. Im Prototyp lassen sie sich zum Ausprobieren überschreiben.</p>
      ${formularFelder(null, p)}
      <label>Fotos oder Dateien <span class="hint">(optional)</span></label>
      <div id="dateiliste">${neuDateienHtml()}</div>${dateiFeld('Dateien auswählen')}
      <div class="row" style="margin-top:22px"><button class="btn primary">Meldung absenden</button><button type="button" class="btn" data-a="gehe" data-v="meine">Abbrechen</button></div>
    </form>`;
}

// ---------- Detailansicht (beide Bereiche) ----------
function ansichtMeldung() {
  const m = DB.meldung(S.meldungId); if (!m) return '<div class="empty">Meldung nicht gefunden.</div>';
  const p = DB.melder(m), hm = S.modus === 'hm', eigen = DB.gehoertZu(m, S.personId), meins = eigen || DB.wohntMit(m, S.personId) || DB.zustaendig(m, S.personId) || DB.istZusatz(m, S.personId), offen = m.status !== 'erledigt';
  const team = DB.raumteam(m.ort), gleiche = DB.d.meldungen.filter(x => x !== m && x.status !== 'erledigt' && x.gewerk === m.gewerk);
  let h = `<div class="row spread nodruck">${zurueck('gehe', hm ? 'alle' : !eigen && DB.zustaendig(m, S.personId) ? 'bereich' : 'meine', 'Zurück zur Übersicht')}<button class="btn small" data-a="drucken" title="Meldung mit Verlauf drucken oder als PDF speichern">🖨 PDF / Drucken</button></div>
    <div class="kopf ${offen ? `d${m.dringlichkeit}-rand` : ''}"><div class="ticket-icon gross">${ORT_ICON[m.ort] || '📍'}</div>
      <div style="flex:1"><h1>${esc(m.titel)}</h1><div class="row"><span class="pill nr-pill">${m.id}</span>${m.hvNr ? `<span class="pill nr-pill">HV: ${esc(m.hvNr)}</span>` : ''}${offen ? pillD(m.dringlichkeit) : ''}${m.gewaehrleistung ? '<span class="pill gw-pill">🛡️ Gewährleistung GU</span>' : ''}<span class="gemeldet-am">Gemeldet am <b>${zeit(m.erstellt)}</b></span></div></div>
      <div class="stand"><span class="hint">Aktueller Stand</span>${pillS(m.status)}</div></div>
    <div class="two"><div>
    <div class="card"><div class="beschreibung"><div class="row spread"><span class="beschr-titel">📝 Beschreibung</span>${hm ? '<button type="button" class="btn small nodruck" data-a="beschrbearbeiten">✏️ Bearbeiten</button>' : ''}</div>
        <div class="beschr-text">${esc(m.beschreibung)}</div>
        ${hm ? `<form data-f="beschreibung" data-id="${m.id}" hidden><textarea name="text" required>${esc(m.beschreibung)}</textarea>
          ${DB.hvNachrichtRaus(m) ? '<p class="hint">ℹ️ Die Hausverwaltung hat noch die frühere Fassung. Wichtige Änderungen bitte über „Nachricht an die Hausverwaltung“ nachreichen.</p>' : ''}
          <div class="row" style="justify-content:flex-end;margin-top:8px"><button type="button" class="btn small" data-a="beschrbearbeiten">Abbrechen</button><button class="btn small primary">Speichern</button></div></form>` : ''}</div>
      <div class="meta">
        <div><span>Gemeldet von</span>${esc(p.name)} · Top ${esc(p.tuer)}</div>
        <div><span>Ort</span>${esc(m.ort)}${team ? `<br><span class="klein">${esc(team.name)}</span>` : ''}</div>
        <div><span>Ansprechperson für HV und Firmen</span>${kopierbar(esc(DB.ansprechText(m)))}${hm ? altKontaktHtml(m) : ''}</div>
        <div><span>Kontakt gewünscht per</span>${m.kontakt.map(k => `${KONTAKT[k]}: ${kopierbar(esc(kontaktWert(p, k)))}`).join('<br>')}</div>
        ${(m.zusatzIds || []).length ? `<div><span>Zusätzlich informiert</span>${esc(DB.reihe(m.zusatzIds.map(id => (DB.person(id) || {}).name).filter(Boolean)))}</div>` : ''}
      </div>${m.vermerk ? `<p class="vermerk">📋 ${esc(m.vermerk)}</p>` : ''}</div>
    <div class="card"><strong>Fotos und Dateien</strong>
      ${m.anhaenge.length ? `<div class="anhaenge">${m.anhaenge.map(a => anhangHtml(a)).join('')}</div>` : '<p class="hint">Noch keine Dateien.</p>'}
      ${hm || meins ? `<div class="drops nodruck"><label class="drop klein"><input type="file" multiple data-c="anhangneu" data-id="${m.id}" accept="image/*,.pdf,.doc,.docx,.txt"><span>📎 Weitere Datei hochladen</span></label><label class="drop klein kamera"><input type="file" data-c="anhangneu" data-id="${m.id}" accept="image/*" capture="environment"><span>📷 Foto aufnehmen</span></label></div>` : ''}</div>
    <div class="row spread verlauf-kopf"><h2>Verlauf</h2>${hm || meins ? `<button type="button" class="btn small nodruck" data-a="zusammen" data-v="${m.id}">✨ Zusammenfassung erstellen</button>` : ''}</div>
    <ul class="timeline">${plusPunkt(m, p, hm, meins, offen)}${m.verlauf.map((v, i) => ({ v, i })).sort((a, b) => b.v.zeit - a.v.zeit || b.i - a.i).map(({ v }) => { const dok = v.dok && DB.dokument(v.dok); return `<li class="${v.art}"><div class="when"><span class="zeitmarke"><b>${new Date(v.zeit).toLocaleDateString('de-AT', { weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric' })}</b> ${new Date(v.zeit).toLocaleTimeString('de-AT', { hour: '2-digit', minute: '2-digit' })} Uhr</span><span class="wer">${esc(v.wer)}</span></div><div class="text">${kopierbar(esc(v.text))}</div>
      ${dok ? `<button class="btn small" data-a="dok" data-v="${dok.id}">${dok.art === 'email' ? '✉️ Email ansehen' : '💬 Nachricht ansehen'}</button>` : ''}</li>`; }).join('')}</ul>
    </div><div>`;
  if (hm) {
    const rt = team && DB.teamPerson(team.id), mitRt = rt && rt.id !== p.id, erstmeldung = !DB.hvNachrichtRaus(m);
    const prioHinweis = m.prioWechsel
      ? `⏳ ${esc(DB.vorname(p))} wird um ${new Date(m.prioWechsel.zeit + DB.PRIO_WARTEZEIT).toLocaleTimeString('de-AT', { hour: '2-digit', minute: '2-digit' })} Uhr automatisch informiert (vorher: ${DRINGLICHKEIT[m.prioWechsel.alt].kurz}). Bis dahin kannst Du noch korrigieren.`
      : `Nach einer Änderung bekommt ${esc(DB.vorname(p))} 2 Minuten später automatisch eine Nachricht und kann die Dringlichkeit nicht mehr selbst ändern.`;
    const massnahmen = (m.massnahmen || []).slice().sort((a, b) => b.zeit - a.zeit), gespraeche = (m.gespraeche || []).slice().sort((a, b) => b.zeit - a.zeit);
    h += `
      <div class="card karte d${m.dringlichkeit}-ton"><div class="karten-titel">📌 Bearbeitungsstand</div>
        <label>Dringlichkeit</label>
        <div class="wahlreihe">${[1, 2, 3].map(n => `<button type="button" class="wahlknopf d${n} ${m.dringlichkeit === n ? 'on' : ''}" data-a="hmprio" data-v="${n}" data-id="${m.id}" aria-pressed="${m.dringlichkeit === n}">${n}. ${DRINGLICHKEIT[n].kurz}</button>`).join('')}</div>
        <p class="hint">${prioHinweis}</p>
        <label>Gewährleistung</label>
        <button type="button" class="wahlknopf gw-knopf ${m.gewaehrleistung ? 'on' : ''}" data-a="gwtoggle" data-id="${m.id}" aria-pressed="${!!m.gewaehrleistung}">🛡️ Gewährleistung GU${m.gewaehrleistung ? ' ✓' : ''}</button>
        <p class="hint">${m.gewaehrleistung ? 'Fällt unter die Gewährleistung des Generalunternehmers, Reparatur bis Ende Juni 2029. Keine Erinnerungen an die SAG.' : 'Markieren, wenn der Mangel unter die Gewährleistung des Generalunternehmers fällt (Reparatur bis Ende Juni 2029).'}</p>
        <label>Stand der Bearbeitung</label>
        <div class="wahlreihe">${Object.keys(STATUS).map(s => `<button type="button" class="wahlknopf st-${s} ${m.status === s ? 'on' : ''}" data-a="hmstatus" data-v="${s}" data-id="${m.id}" aria-pressed="${m.status === s}">${STATUS[s]}</button>`).join('')}</div></div>

      <div class="card karte"><div class="karten-titel">🧑‍🔧 Gewerk</div>
        <select data-c="hmgewerk" data-id="${m.id}" aria-label="Gewerk">${GEWERKE.map(g => `<option ${m.gewerk === g ? 'selected' : ''}>${g}</option>`).join('')}</select></div>

      <div class="card karte" id="k-massnahmen"><div class="karten-titel">🧰 Maßnahmen</div>
        ${massnahmen.map(x => { const leute = (x.werIds || [x.werId]).map(id => DB.person(id)).filter(Boolean); return `<div class="eintrag person ${x.erledigt ? 'fertig' : ''}"><span class="avatare">${(leute.length ? leute : [{ name: x.wer }]).map(l => avatar(l)).join('')}</span><div class="eintrag-text"><strong>${esc(x.wer)}</strong>${x.was ? `<div>${esc(x.was)}</div>` : ''}
          <span class="hint">${x.erledigt ? '✓ erledigt am ' + datum(x.erledigt) : (x.bis ? '⏳ bis ' + bisText(x) : 'ohne Termin') + (x.von && x.von !== x.wer ? ' · übertragen von ' + esc(x.von.split(' ')[0]) : '')}</span></div>${x.erledigt ? '' : `<button type="button" class="btn small" data-a="massnahmefertig" data-v="${x.id}" data-id="${m.id}">✓ Erledigt</button>`}</div>`; }).join('')}
        <button type="button" class="btn primary gross" data-a="massnahme" data-v="${m.id}">🧰 Hausmeister machen das</button>
        <button type="button" class="btn gross reinigung-knopf" disabled title="Kommt später: eigene Meldeliste für die Reinigung">🧽 An die Reinigung weiterleiten</button>
        <p class="hint">Wer kümmert sich, wann, und wer wird benachrichtigt. Das Weiterleiten an die Reinigung kommt später (eigene Meldeliste).</p></div>

      <div class="card karte" id="k-komm"><div class="karten-titel">✉️ Kommunikation</div>
        <details class="klapp ton-gruen" id="k-melder"><summary class="btn">💬 Nachricht an ${esc(DB.vorname(p))}${mitRt ? ' oder Ansprechpartner ' + team.id : ''}</summary>
          <form data-f="nachricht" data-id="${m.id}" data-an="mieter">
          ${mitRt ? `<label style="margin-top:8px">An</label><select name="empf" data-c="empfaenger" data-id="${m.id}"><option value="melder">${esc(p.name)} (hat gemeldet)</option><option value="rt">${esc(rt.name)} (Ansprechpartner ${team.id})</option><option value="beide">beide</option></select>` : ''}
          <div class="hint" style="margin-top:8px">${esc(versandHinweis(m))}${(m.zusatzIds || []).length ? ' Geht auch an ' + esc(DB.reihe(m.zusatzIds.map(id => (DB.person(id) || {}).name).filter(Boolean))) + ' (zusätzliche Kontaktperson).' : ''}</div>
          ${kiZeile('mieter', m.id)}<textarea name="text" required>${esc(`Hallo ${DB.vorname(p)},\n\n\n\nLiebe Grüße\n${DB.vorname(ich())} (Hausmeisterei)`)}</textarea>
          <div class="row" style="justify-content:flex-end;margin-top:10px"><button class="btn primary">Senden</button></div></form></details>
        <details class="klapp ton-orange" id="k-hv"><summary class="btn">✉️ ${erstmeldung ? 'An die Hausverwaltung melden' : 'Nachricht an die Hausverwaltung'}</summary>
          <form data-f="nachricht" data-id="${m.id}" data-an="hv">
          ${erstmeldung ? '<p class="hint" style="margin-top:8px">Erstmeldung an die Hausverwaltung. Bündeln mit anderen Meldungen ist erst nach dem Versand möglich.</p>' : `<div class="row" style="margin-top:8px"><button type="button" class="btn small" data-a="hvbuendeln" data-v="${m.id}">＋ Mit weiteren Meldungen bündeln</button>${gleiche.length ? `<button type="button" class="btn small" data-a="gewerkmail" data-v="${esc(m.gewerk)}">🧑‍🔧 Alle ${gleiche.length + 1} für ${esc(m.gewerk)} bündeln</button>` : ''}</div>`}
          <label>An</label>${anFeld(DB.d.einstellungen.hvEmail)}
          <label>Betreff</label><input type="text" name="betreff" required value="${esc(erstmeldung ? `Schadensmeldung Treibhaus Donaufeld: ${m.id}` : `Ergänzung zu ${m.id}${m.hvNr ? ` (Ihre Nummer: ${m.hvNr})` : ''}: ${m.titel}`)}">
          <label>Text</label>${kiZeile('hv-einzel', m.id)}<textarea name="text" required>${esc(erstmeldung ? baueEntwurf([m.id]).text : hvEinzelText(m))}</textarea>
          ${m.anhaenge.length ? `<label class="haken"><input type="checkbox" data-c="hvalle" data-id="${m.id}"> Anhänge von ${esc(DB.vorname(p))} mitsenden (${m.anhaenge.length})</label>` : ''}
          <div id="hvextra" class="anhaenge"></div>
          <label class="drop klein"><input type="file" multiple data-c="hvextradatei" accept="image/*,.pdf,.doc,.docx,.txt"><span>📎 Eigene Datei anhängen</span></label>
          <div class="row" style="margin-top:10px">${m.anhaenge.length ? `<button type="button" class="btn small" data-a="anhwahl" data-v="${m.id}">📎 Einzelne Anhänge mitsenden</button><span class="hint" id="anhinfo"></span>` : ''}
            <button class="btn primary" style="margin-left:auto">Senden</button></div></form></details>
        <details class="klapp ton-blau" id="k-weitere"><summary class="btn">📨 Nachricht an weitere Person</summary>
          <form data-f="weitere" data-id="${m.id}">
          <label style="margin-top:8px">An</label><input type="text" name="an" required list="hausliste" placeholder="Email-Adresse, Matrix-Name oder Name aus dem Haus" autocomplete="off">
          <datalist id="hausliste">${DB.d.personen.filter(x => x.id !== 'aghaus').map(x => `<option value="${esc(x.name)}">`).join('')}</datalist>
          <label>Betreff</label><input type="text" name="betreff" required value="${esc(`${m.id}: ${m.titel}`)}">
          <label>Text</label><textarea name="text" required>${esc(`Hallo,\n\n\n\nLiebe Grüße\n${DB.vorname(ich())} (Hausmeisterei Treibhaus Donaufeld)`)}</textarea>
          <label class="haken"><input type="checkbox" name="erinnern" checked> Erinnere mich, wenn keine Antwort kommt</label>
          ${tageRegler('tage', 7)}
          <div class="row" style="justify-content:flex-end;margin-top:10px"><button class="btn primary">Senden</button></div></form></details>
        ${(m.weitere || []).filter(w => !w.erledigt).map(w => `<div class="eintrag"><div><strong>${kopierbar(esc(w.an))}</strong><br><span class="hint">⏳ gesendet am ${datum(w.zeit)}${w.erinnern ? ' · Erinnerung nach ' + tageText(w.tage) : ' · ohne Erinnerung'}</span></div><button type="button" class="btn small" data-a="werledigt" data-v="${w.id}" data-id="${m.id}">✓ Antwort da</button></div>`).join('')}
        <label>Nummer der Hausverwaltung</label><input type="text" data-c="hmhvnr" data-id="${m.id}" value="${esc(m.hvNr)}" placeholder="z. B. HV-12345">
        ${DB.hvNachrichtRaus(m) ? `<label>Erinnern, wenn die HV sich nicht meldet</label><div data-hmtage="${m.id}">${tageRegler('tage', m.hvErinnerungTage)}</div><label class="haken"><input type="checkbox" data-c="hmpause" data-id="${m.id}" ${m.hvErinnerungPause ? 'checked' : ''}> Erinnerung pausieren</label>` : ''}</div>

      <div class="card karte" id="k-gespraech"><div class="karten-titel">📞 Gesprächsprotokoll</div>
        ${gespraeche.map(x => `<div class="eintrag"><div><strong>${esc(x.mit)}</strong> · ${zeit(x.zeit)}${x.tel ? `<br><button type="button" class="kopier telnr" data-a="kopiere" data-v="${esc(x.tel)}" title="Klicken zum Kopieren">${esc(x.tel)}</button>` : ''}<div class="text">${kopierbar(esc(x.text))}</div><span class="hint">eingetragen von ${esc(x.wer)}</span></div></div>`).join('')}
        <details class="klapp" id="k-tel" ${gespraeche.length ? '' : ''}><summary class="btn">＋ Gespräch eintragen</summary>
          <form data-f="gespraech" data-id="${m.id}">
          <label style="margin-top:8px">Mit wem?</label><select name="art"><option>Hausverwaltung</option><option>Firma</option><option value="melder">${esc(p.name)} (hat gemeldet)</option>${mitRt ? `<option value="rt">${esc(rt.name)} (Ansprechpartner ${team.id})</option>` : ''}<option>Sonstige</option></select>
          <label>Name <span class="hint">(optional)</span></label><input type="text" name="partner" placeholder="z. B. Frau Beispiel, Firma Muster">
          <label>Telefonnummer <span class="hint">(optional, bleibt zum Kopieren stehen)</span></label><input type="tel" name="tel" placeholder="z. B. 01 234 56 78">
          <label>Zusammenfassung</label><textarea name="text" required placeholder="Was wurde besprochen, was ist vereinbart?"></textarea>
          <label>Nummer der Hausverwaltung <span class="hint">(falls genannt)</span></label><input type="text" name="hvNr" value="${esc(m.hvNr)}" placeholder="z. B. HV-12345">
          <div class="row" style="justify-content:flex-end;margin-top:10px"><button class="btn primary">Eintragen</button></div></form></details></div>`;
  } else if (meins) {
    if (offen) {
      const gesperrt = !DB.bearbeitbar(m);
      h += `<form class="card ask" id="m-erledigt" data-f="erledigt" data-id="${m.id}"><div class="ask-kopf">✅ <strong>Ist das Problem gelöst?</strong></div>
          <textarea name="notiz" placeholder="Anmerkung für die Hausmeisterei (optional)"></textarea>
          <button class="btn primary" style="margin-top:8px">Als abgeschlossen markieren</button></form>
        <div class="card karte" id="m-komm"><div class="karten-titel">💬 Kontakt zur Hausmeisterei</div>
          <details class="klapp ton-gruen notiz" id="m-nachricht"><summary class="btn">📝 Notiz an die Hausmeisterei</summary>
            <form data-f="nachricht" data-id="${m.id}" data-an="hm"><textarea name="text" required placeholder="Ergänzung oder Rückfrage, z. B. „Der Fleck ist seit gestern größer geworden.“"></textarea>
            <div class="row" style="justify-content:flex-end;margin-top:10px"><button class="btn primary">Notiz senden</button></div></form></details>
          ${eigen && gesperrt ? '<p class="hint gesperrt">🔒 Die Meldung ist schon an die Hausverwaltung gemeldet und lässt sich nicht mehr bearbeiten. Ergänzungen bitte als Notiz an die Hausmeisterei.</p>' : ''}</div>
        ${eigen && !gesperrt ? `<details class="card" id="m-bearbeiten"><summary><strong>Meldung bearbeiten</strong></summary>
          <form data-f="bearbeiten" data-id="${m.id}">${formularFelder(m, p)}<button class="btn primary" style="margin-top:14px">Änderungen speichern</button></form></details>` : ''}
        <div class="card"><strong>Nachfragen</strong><p class="hint">Wir fragen alle ${m.abfrageTage / 7} Wochen per Email nach, ob das Problem gelöst ist. Nächste Nachfrage: ${m.naechsteAbfrage ? datum(m.naechsteAbfrage) : '–'}</p></div>`;
    } else {
      h += `<form class="card" data-f="wiederauf" data-id="${m.id}"><strong>Problem wieder aufgetreten?</strong>
        <textarea name="notiz" required placeholder="Was ist passiert?"></textarea><button class="btn" style="margin-top:8px">Meldung wieder öffnen</button></form>`;
    }
  }
  return h + '</div></div>';
}

// Oberster Punkt im Verlauf: großes Plus, das die nächste Aktion anbietet
function plusPunkt(m, p, hm, meins, offen) {
  const wahl = hm
    ? [['k-melder', '💬', 'Nachricht an ' + DB.vorname(p)], ['k-hv', '✉️', 'Nachricht an die Hausverwaltung'], ['k-weitere', '📨', 'Nachricht an weitere Person'], ['k-tel', '📞', 'Gespräch eintragen'], ['massnahme', '🧰', 'Hausmeister machen das'], ['datei', '📎', 'Datei oder Foto hochladen'], ['zusammen', '✨', 'Verlauf zusammenfassen und weiterleiten'], offen ? ['fertig', '✅', 'Als abgeschlossen markieren'] : null]
    : meins && offen ? [['m-nachricht', '📝', 'Notiz an die Hausmeisterei'], ['datei', '📎', 'Datei oder Foto hochladen'], ['m-erledigt', '✅', 'Das Problem ist gelöst']] : [];
  const liste = wahl.filter(Boolean); if (!liste.length) return '';
  return `<li class="plus-li nodruck"><button type="button" class="plus" data-a="plus" aria-expanded="false" aria-label="Nächste Aktion wählen"><span>+</span></button><span class="plus-text">Nächste Aktion</span>
    <div class="plus-menue" hidden>${liste.map(([ziel, icon, text]) => `<button type="button" data-a="plusgeh" data-v="${ziel}" data-id="${m.id}"><span>${icon}</span>${esc(text)}</button>`).join('')}</div></li>`;
}
// Profilbild: im Prototyp Anfangsbuchstaben auf Farbe, in der echten App das Bild aus dem Nextcloud-Profil
const avatar = (p, klasse = '') => { const n = (p && p.name) || '?', h = [...n].reduce((a, c) => (a * 31 + c.charCodeAt(0)) % 360, 7); return `<span class="avatar ${klasse}" style="--h:${h}" title="${esc(n)}">${esc(n.split(' ').map(w => w[0]).slice(0, 2).join(''))}</span>`; };
const tagText = d => new Date(d).toLocaleDateString('de-AT', { weekday: 'long', day: 'numeric', month: 'long' });
const bisText = x => tagText(x.bis) + (x.uhr ? ', ' + x.uhr + ' Uhr' : '');
// Fenster „Hausmeister machen das“: wer (auch mehrere), was, bis wann, und wer benachrichtigt wird
const idListe = s => (s || '').split(',').filter(Boolean);
function massnahmeAngaben(form) {
  const leute = idListe(form.wer.value).map(id => DB.person(id)).filter(Boolean), empf = idListe(form.empf.value).map(id => DB.person(id)).filter(Boolean);
  const bis = form.wann.value ? { bis: new Date(form.wann.value + 'T' + (form.uhr.value || '23:59')).getTime(), uhr: form.uhr.value } : null;
  const andere = leute.filter(x => x.id !== S.personId), mitIch = leute.length > andere.length, kurz = x => x.hausmeisterei ? DB.vorname(x) : x.name;
  let subjekt = 'Die Hausmeisterei', verb = 'kümmert sich';
  if (mitIch && !andere.length) { subjekt = 'Ich'; verb = 'kümmere mich'; }
  else if (mitIch) { subjekt = DB.reihe([...andere.map(kurz), 'ich']); verb = 'kümmern uns'; }
  else if (andere.length === 1) { subjekt = kurz(andere[0]) + (andere[0].hausmeisterei ? ' von der Hausmeisterei' : ''); verb = 'kümmert sich'; }
  else if (andere.length) { subjekt = DB.reihe(andere.map(kurz)); verb = 'kümmern sich'; }
  return { leute, andere, empf, wer: DB.reihe(leute.map(x => x.name)), was: form.was.value.trim(), bis, bisSatz: bis ? bisText(bis) : '', subjekt, verb };
}
function massnahmeText(form, variante = 0) {
  const a = massnahmeAngaben(form);
  return KI.massnahme({ meldungen: [DB.meldung(form.dataset.id)], subjekt: a.subjekt, verb: a.verb, was: a.was, bis: a.bisSatz, absender: ich().name }, variante);
}
// Datum frei eingetippt: „24.12.“ oder „24.12.2026“
function liesDatum(text) {
  const m = String(text).trim().match(/^(\d{1,2})\s*[.\/]\s*(\d{1,2})\s*[.\/]?\s*(\d{2,4})?$/); if (!m) return '';
  const jetzt = new Date(DB.jetzt()); let jahr = m[3] ? Number(m[3].length === 2 ? '20' + m[3] : m[3]) : jetzt.getFullYear();
  let d = new Date(jahr, Number(m[2]) - 1, Number(m[1]), 12);
  if (d.getDate() !== Number(m[1]) || d.getMonth() !== Number(m[2]) - 1) return '';
  if (!m[3] && d.getTime() < DB.jetzt() - TAG) d = new Date(++jahr, Number(m[2]) - 1, Number(m[1]), 12);
  return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
}
function massnahmeZeigen(form) {
  const a = massnahmeAngaben(form), gewaehlt = idListe(form.wer.value), empfIds = idListe(form.empf.value);
  const m = DB.meldung(form.dataset.id), melder = DB.melder(m), team = DB.raumteam(m.ort), rt = team && DB.teamPerson(team.id);
  const hms = DB.d.personen.filter(x => x.hausmeisterei).sort((x, y) => (y.id === S.personId) - (x.id === S.personId));
  const karte = (x, an) => `<div class="personkarte ${an ? 'on' : ''}" data-a="mwer" data-v="${x.id}" role="button" tabindex="0" aria-pressed="${an}">${avatar(x, 'gross')}<span>${x.id === S.personId ? 'Ich' : esc(x.name)}<small>${x.id === S.personId ? esc(x.name) : x.hausmeisterei ? 'Hausmeisterei' : 'Top ' + esc(x.tuer)}</small></span>${an ? `<button type="button" class="kartenkreuz" data-a="mwerweg" data-v="${x.id}" aria-label="${esc(x.name)} entfernen" title="Entfernen">✕</button>` : ''}</div>`;
  form.querySelector('.personen').innerHTML = hms.map(x => karte(x, gewaehlt.includes(x.id))).join('') + a.leute.filter(x => !x.hausmeisterei).map(x => karte(x, true)).join('');
  const info = form.querySelector('.m-info');
  info.hidden = !a.andere.length;
  info.innerHTML = a.andere.length ? `📨 <strong>${esc(DB.reihe(a.andere.map(x => DB.vorname(x))))}</strong> ${a.andere.length > 1 ? 'bekommen' : 'bekommt'} von Dir eine kurze Info per Matrix: wer die Aufgabe übertragen hat, worum es geht${a.bis ? ', bis wann' : ''}${a.leute.length > 1 ? ' und wer sich sonst noch kümmert' : ''}.` : '';
  form.querySelectorAll('[data-a=mtag]').forEach(k => k.classList.toggle('on', k.dataset.v === form.wann.value));
  form.uhr.disabled = !form.wann.value;
  form.querySelector('.m-datum').textContent = form.wann.value ? '→ ' + tagText(form.wann.value + 'T12:00') : form.frei.value.trim() ? 'Datum nicht erkannt, z. B. 24.12.' : '';
  const rolle = x => x.id === melder.id ? 'hat gemeldet' : rt && x.id === rt.id ? 'Ansprechpartner ' + team.id : x.hausmeisterei ? 'Hausmeisterei' : 'Top ' + x.tuer;
  form.querySelector('.empfaenger').innerHTML = a.empf.map(x => `<div class="personkarte on fest">${avatar(x)}<span>${esc(x.name)}<small>${esc(rolle(x))}</small></span><button type="button" class="kartenkreuz" data-a="mempfweg" data-v="${x.id}" aria-label="${esc(x.name)} entfernen" title="Entfernen">✕</button></div>`).join('')
    + `<button type="button" class="plus klein" data-a="mempfplus" aria-label="Weitere Person auswählen" title="Weitere Person auswählen"><span>+</span></button>`
    + (a.empf.length ? '' : '<span class="hint">Niemand wird benachrichtigt.</span>');
  const wahl = form.querySelector('[data-c=mempfwahl]');
  wahl.innerHTML = '<option value="">Person auswählen …</option>' + DB.d.personen.filter(x => x.id !== 'aghaus' && !empfIds.includes(x.id)).sort((x, y) => x.name.localeCompare(y.name, 'de')).map(x => `<option value="${x.id}">${esc(x.name)} · Top ${esc(x.tuer)}</option>`).join('');
  if (!form.text.dataset.hand) form.text.value = massnahmeText(form, Number(form.dataset.variante || 0));
  wachse(form.text);
}
function oeffneMassnahme(id) {
  const m = DB.meldung(id), p = DB.melder(m), team = DB.raumteam(m.ort), rt = team && DB.teamPerson(team.id), form = $('#massnahme-form');
  const heute = new Date(DB.jetzt()); heute.setHours(12, 0, 0, 0);
  const tage = Array.from({ length: 14 }, (_, i) => { const d = new Date(heute.getTime() + i * TAG), iso = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
    return `<button type="button" class="tagknopf" data-a="mtag" data-v="${iso}"><small>${i === 0 ? 'Heute' : i === 1 ? 'Morgen' : d.toLocaleDateString('de-AT', { weekday: 'short' })}</small><b>${d.getDate()}.</b><small>${d.toLocaleDateString('de-AT', { month: 'short' })}</small></button>`; }).join('');
  const zeiten = Array.from({ length: 27 }, (_, i) => String(7 + Math.floor(i / 2)).padStart(2, '0') + ':' + (i % 2 ? '30' : '00'));
  form.dataset.id = id; form.dataset.variante = 0; form.dataset.vonFrei = '';
  form.innerHTML = `<input type="hidden" name="wer" value="${S.personId}"><input type="hidden" name="wann" value="">
    <input type="hidden" name="empf" value="${[...new Set([p.id, rt && rt.id].filter(x => x && x !== 'aghaus'))].join(',')}">
    <section class="m-teil"><h3>Wer macht es? <span class="hint">(auch mehrere)</span></h3>
      <div class="personen"></div>
      <select data-c="mwerandere" aria-label="Jemand anderes aus dem Haus"><option value="">＋ Jemand anderes aus dem Haus …</option>${DB.d.personen.filter(x => !x.hausmeisterei && x.id !== 'aghaus').sort((a, b) => a.name.localeCompare(b.name, 'de')).map(x => `<option value="${x.id}">${esc(x.name)} · Top ${esc(x.tuer)}</option>`).join('')}</select>
      <p class="m-info" hidden></p></section>
    <section class="m-teil"><h3>Was wird gemacht? <span class="hint">(optional)</span></h3>
      <input type="text" name="was" maxlength="140" placeholder="z. B. Türschließer nachstellen"></section>
    <section class="m-teil"><h3>Bis wann? <span class="hint">(optional)</span></h3>
      <div class="tagraster">${tage}</div>
      <div class="datumzeile"><input type="text" name="frei" inputmode="numeric" maxlength="10" placeholder="oder anderes Datum, z. B. 24.12." aria-label="Anderes Datum"><select name="uhr" disabled aria-label="Uhrzeit"><option value="">ohne Uhrzeit</option>${zeiten.map(z => `<option>${z}</option>`).join('')}</select></div>
      <span class="hint m-datum"></span></section>
    <section class="m-teil"><h3>Nachricht an</h3>
      <div class="empfaenger"></div>
      <select data-c="mempfwahl" aria-label="Weitere Person für die Nachricht" hidden></select>
      <div class="row ki"><button type="button" class="btn small" data-a="massnahmeki">✨ Textvorschlag</button><span class="hint">Simuliert. „{Vorname}“ wird je Person eingesetzt.</span></div>
      <textarea name="text"></textarea></section>
    <div class="row m-fuss"><button type="button" class="btn" data-a="massnahmezu">Abbrechen</button><button class="btn primary">Eintragen</button></div>`;
  $('#massnahme').showModal();
  massnahmeZeigen(form);
}

// ---------- Zusammenfassung des Verlaufs: erstellen, bearbeiten, exportieren, weiterleiten ----------
function zusZeigen(form) {
  const ids = idListe(form.empf.value), leute = ids.map(id => DB.person(id)).filter(Boolean);
  form.querySelector('.empfaenger').innerHTML = leute.map(x => `<div class="personkarte on fest">${avatar(x)}<span>${esc(x.name)}<small>${x.hausmeisterei ? 'Hausmeisterei' : 'Top ' + esc(x.tuer)}</small></span><button type="button" class="kartenkreuz" data-a="zempfweg" data-v="${x.id}" aria-label="${esc(x.name)} entfernen" title="Entfernen">✕</button></div>`).join('')
    + '<button type="button" class="plus klein" data-a="zempfplus" aria-label="Person auswählen" title="Person auswählen"><span>+</span></button>' + (leute.length ? '' : '<span class="hint">Person aus dem Haus auswählen</span>');
  form.querySelector('[data-c=zempfwahl]').innerHTML = '<option value="">Person auswählen …</option>' + DB.d.personen.filter(x => x.id !== 'aghaus' && !ids.includes(x.id)).sort((x, y) => x.name.localeCompare(y.name, 'de')).map(x => `<option value="${x.id}">${esc(x.name)} · Top ${esc(x.tuer)}</option>`).join('');
  form.querySelectorAll('[data-a=zkanal]').forEach(k => k.classList.toggle('on', k.dataset.v === form.kanal.value));
  const n = leute.length + form.adressen.value.split(/[,;\s]+/).filter(x => x.includes('@')).length;
  form.querySelector('.zus-senden').disabled = !n; form.querySelector('.zus-senden').textContent = n ? `Weiterleiten an ${mz(n, 'Person', 'Personen')}` : 'Weiterleiten';
}
// Das Blatt: die Zusammenfassung als gestaltete Übersicht. Alle Texte darin lassen sich direkt anklicken und ändern.
function zusBlatt(m, variante) {
  const d = KI.zusDaten(m, variante), offen = m.status !== 'erledigt', feld = 'contenteditable="plaintext-only" spellcheck="false"';
  const kreuz = '<button type="button" class="kartenkreuz" data-a="zbweg" aria-label="Aus der Zusammenfassung nehmen" title="Aus der Zusammenfassung nehmen">✕</button>';
  return `<div class="zb-kopf ${offen ? 'd' + m.dringlichkeit + '-ton' : 'ok-ton'}"><div class="ticket-icon gross">${ORT_ICON[m.ort] || '📍'}</div>
      <div class="zb-kopftext"><div class="zb-titel" ${feld}>${esc(d.titel)}</div>
        <div class="row"><span class="pill nr-pill">${m.id}</span>${pillS(m.status)}${offen ? pillD(m.dringlichkeit) : ''}<span class="hint">Stand am ${datum(DB.jetzt())}</span></div></div></div>
    <div class="zb-quint"><span class="zb-icon">💡</span><div><h4>Quintessenz</h4><div class="zb-quint-text" ${feld}>${esc(d.quintessenz)}</div></div></div>
    <div class="zb-fakten">${d.fakten.map(([icon, name, wert]) => `<div class="zb-fakt"><span class="zb-icon">${icon}</span><div><small>${esc(name)}</small><div class="zb-wert" ${feld}>${esc(wert)}</div></div></div>`).join('')}</div>
    ${d.worum ? `<div class="zb-block"><h4>Worum es geht</h4><div class="zb-worum" ${feld}>${esc(d.worum)}</div></div>` : ''}
    ${d.faeden.length ? `<div class="zb-block"><h4>Was geschrieben und besprochen wurde <span class="hint">${d.faeden.length} von ${d.faedenGesamt}</span></h4>
      <div class="zb-faeden">${d.faeden.map(f => `<div class="zb-faden ${f.art}"><div class="zb-fadenkopf"><span class="zb-tag">${esc(f.tag)}</span><strong class="zb-wer">${esc(f.titel)}</strong>${kreuz}</div>
        <div class="zb-inhalt" ${feld}>${esc(f.inhalt)}</div>
        <div class="zb-reaktion ${f.reaktion ? 'da' : f.wartet ? 'offen' : 'keine'}"><span class="zb-pfeil">${f.reaktion ? '↳' : f.wartet ? '⏳' : ''}</span><span class="zb-rtext" ${feld}>${esc(f.reaktion ? `${f.reaktion.titel}: ${f.reaktion.inhalt}` : f.wartet || '')}</span></div></div>`).join('')}</div></div>` : ''}
    ${variante ? `<div class="zb-block"><h4>Alle Einträge <span class="hint">${d.eintraege.length}</span></h4>
      <ul class="zb-lauf">${d.eintraege.map(e => `<li class="${e.art}"><span class="zb-tag">${esc(e.tag)}</span><span class="zb-text" ${feld}>${esc(e.text)}</span>${kreuz}</li>`).join('')}</ul></div>` : ''}
    <div class="zb-naechst"><span class="zb-icon">➡️</span><div><h4>Nächster Schritt</h4><div class="zb-naechst-text" ${feld}>${esc(d.naechst)}</div></div></div>`;
}
// Text der Zusammenfassung, so wie sie gerade im Blatt steht (für Kopieren, Textdatei und Weiterleiten)
function zusText(form) {
  const b = form.querySelector('.zus-blatt'), m = DB.meldung(form.dataset.id), q = (s, w = b) => { const e = w.querySelector(s); return e ? e.innerText.replace(/\s+\n/g, '\n').trim() : ''; };
  const worum = q('.zb-worum'), lauf = [...b.querySelectorAll('.zb-lauf li')].map(li => `– ${q('.zb-tag', li)}: ${q('.zb-text', li)}`);
  const faeden = [...b.querySelectorAll('.zb-faden')].map(f => { const r = q('.zb-rtext', f); return `${q('.zb-tag', f)} · ${q('.zb-wer', f)}\n  ${q('.zb-inhalt', f)}${r ? '\n  → ' + r : ''}`; });
  return [`Zusammenfassung ${m.id}: ${q('.zb-titel')}`, `Stand am ${datum(DB.jetzt())}: ${STATUS[m.status]}${m.status !== 'erledigt' ? ' · Dringlichkeit: ' + DRINGLICHKEIT[m.dringlichkeit].lang : ''}`, '',
    'Quintessenz:', q('.zb-quint-text'), '',
    ...[...b.querySelectorAll('.zb-fakt')].map(f => `${q('small', f)}: ${q('.zb-wert', f)}`), '',
    ...(worum ? ['Worum es geht:', worum, ''] : []),
    ...(faeden.length ? ['Was geschrieben und besprochen wurde:', ...faeden.flatMap(x => [x, '']),] : []),
    ...(lauf.length ? ['Alle Einträge:', ...lauf, ''] : []),
    'Nächster Schritt:', q('.zb-naechst-text')].join('\n');
}
function oeffneZus(id) {
  const m = DB.meldung(id), form = $('#zus-form');
  form.dataset.id = id; form.dataset.variante = 0;
  form.innerHTML = `<input type="hidden" name="empf" value=""><input type="hidden" name="kanal" value="matrix">
    <section class="m-teil"><div class="row spread"><h3>Zusammenfassung <span class="hint">(Texte anklicken zum Ändern)</span></h3>
      <div class="row ki" style="margin:0"><button type="button" class="btn small" data-a="zusneu">✨ Ausführlicher</button><span class="hint zus-ton">kurz · simuliert</span></div></div>
      <div class="zus-blatt">${zusBlatt(m, 0)}</div></section>
    <section class="m-teil"><h3>Exportieren</h3>
      <div class="exportreihe"><button type="button" class="exportkarte" data-a="zuskopie"><span>📋</span>Kopieren<small>als Text</small></button><button type="button" class="exportkarte" data-a="zustxt"><span>⬇️</span>Textdatei<small>speichern</small></button><button type="button" class="exportkarte" data-a="zuspdf"><span>🖨️</span>PDF<small>oder drucken</small></button></div></section>
    <section class="m-teil"><h3>Weiterleiten <span class="hint">(an eine oder mehrere Personen)</span></h3>
      <div class="empfaenger"></div>
      <select data-c="zempfwahl" aria-label="Person für die Weiterleitung" hidden></select>
      <div class="row"><span class="hint">Personen aus dem Haus bekommen sie per</span><div class="chips"><button type="button" class="chip" data-a="zkanal" data-v="matrix">Matrix</button><button type="button" class="chip" data-a="zkanal" data-v="email">Email</button></div></div>
      <input type="text" name="adressen" placeholder="Weitere Email-Adressen, mit Komma getrennt (z. B. die Hausverwaltung)" autocomplete="off">
      <input type="text" name="betreff" value="${esc(`Zusammenfassung ${m.id}: ${m.titel}`)}" aria-label="Betreff"></section>
    <div class="row m-fuss"><button type="button" class="btn" data-a="zuszu">Schließen</button><button class="btn primary zus-senden" disabled>Weiterleiten</button></div>`;
  $('#zus').showModal(); zusZeigen(form);
}

// Textfelder wachsen mit dem Inhalt, weich animiert und ohne Scrollbalken
function wachse(ta, sofort) {
  if (!ta || !ta.offsetParent || ta.closest('#fb-ebene')) return;
  const alt = ta.offsetHeight; ta.style.transition = 'none'; ta.style.height = 'auto';
  const rand = ta.offsetHeight - ta.clientHeight; let neu = ta.scrollHeight + rand;
  ta.style.height = neu + 'px'; if (ta.scrollHeight > ta.clientHeight) neu = ta.scrollHeight + rand; // zweite Messung: bei kurzer Höhe fehlt sonst eine Zeile
  ta.style.height = alt + 'px'; void ta.offsetHeight;
  if (sofort || Math.abs(neu - alt) < 2) { ta.style.height = neu + 'px'; void ta.offsetHeight; ta.style.transition = ''; return; }
  ta.style.transition = ''; ta.style.height = neu + 'px';
}
const wachseAlle = sofort => document.querySelectorAll('textarea').forEach(ta => wachse(ta, sofort));

// ---------- Einzelnes Dokument (Email oder Nachricht) ----------
function ansichtDokument() {
  const d = DB.dokument(S.dokId); if (!d) return '<div class="empty">Nicht gefunden.</div>';
  const z = S.zurueck || {};
  const anh = (d.anhaenge || []).map(id => DB.anhang(id)).filter(Boolean);
  return `${zurueck('dokzu', '', z.ansicht === 'meldung' ? 'Zurück zur Meldung' : 'Zurück')}
    <div class="card brief"><div class="brief-kopf"><div class="ticket-icon">${d.art === 'email' ? '✉️' : '💬'}</div><div><h1>${esc(d.betreff)}</h1>
      <div class="hint">${zeit(d.zeit)}</div></div></div>
      <div class="meta"><div><span>Von</span>${kopierbar(esc(d.von))}</div><div><span>An</span>${kopierbar(esc(d.an))}</div></div>
      <pre>${esc(d.text)}</pre>
      ${anh.length ? `<strong>${mz(anh.length, 'Anhang', 'Anhänge')}</strong><div class="anhaenge">${anh.map(a => anhangHtml(a)).join('')}</div>` : ''}
    </div>`;
}

// ---------- Email-Entwürfe ----------
function hvBlock(m) {
  const p = DB.melder(m);
  return `Ticket ${m.id}${m.hvNr ? ` (Ihre Nummer: ${m.hvNr})` : ''}\nBetrifft: ${m.titel}\nOrt: ${m.ort}${m.ort === 'Wohnung' ? ', Top ' + p.tuer : ''}\nDringlichkeit: ${DRINGLICHKEIT[m.dringlichkeit].lang}\nGemeldet am: ${datum(m.erstellt)}\nAnsprechperson für Termine: ${DB.ansprechText(m)}\n\n${m.beschreibung}`;
}
function hvEinzelText(m) {
  return `Sehr geehrte Damen und Herren,\n\nzu unserer Meldung ${m.id}${m.hvNr ? ` (Ihre Nummer: ${m.hvNr})` : ''} „${m.titel}“ möchten wir Folgendes ergänzen:\n\n\n\nAnsprechperson für Termine: ${DB.ansprechText(m)}\n\nMit freundlichen Grüßen\n${ich().name}\nHausmeisterei Treibhaus Donaufeld`;
}
function baueEntwurf(ids, nachfassen) {
  const ml = ids.map(id => DB.meldung(id)).sort((a, b) => a.dringlichkeit - b.dringlichkeit);
  const n = ml.length, linie = '────────────────────────────────────────';
  const bloecke = ml.map((m, i) => `${linie}\nMeldung ${i + 1} von ${n}\n${hvBlock(m)}`).join('\n\n');
  const einleitung = nachfassen
    ? `zu ${n === 1 ? 'folgender Meldung' : 'folgenden Meldungen'} haben wir bisher keine Rückmeldung erhalten. Wir bitten Sie um eine kurze Information zum aktuellen Stand:`
    : `im Namen der Hausmeisterei der Baugruppe Treibhaus Donaufeld ${n === 1 ? 'melden wir folgenden Schaden' : `melden wir folgende ${n} Schäden bzw. Störungen`}:`;
  return {
    ids: ml.map(m => m.id), nachfassen: !!nachfassen, an: DB.d.einstellungen.hvEmail,
    haken: Object.fromEntries(ml.flatMap(m => m.anhaenge.map(a => [a.id, !nachfassen]))), extra: [],
    betreff: `${nachfassen ? 'Nachfrage' : 'Schadensmeldung'} Treibhaus Donaufeld: ${ml.map(m => m.id).join(', ')}`,
    text: `Sehr geehrte Damen und Herren,\n\n${einleitung}\n\n${bloecke}\n${linie}\n\nBitte geben Sie in Ihrer Antwort jeweils unsere Ticketnummer an und nennen Sie uns, falls vorhanden, Ihre Vorgangsnummer.\n\nVielen Dank und freundliche Grüße\n${ich().name}\nHausmeisterei Treibhaus Donaufeld`,
  };
}
function merkeEntwurfFelder() {
  const f = $('[data-f=hvsenden]'); if (!f || !S.entwurf) return;
  Object.assign(S.entwurf, { an: f.an.value, weitere: f.weitereAn.value, betreff: f.betreff.value, text: f.text.value });
}

// ---------- Hausmeisterei ----------
const FILTER = { offen: m => m.status !== 'erledigt', neu: m => m.status === 'neu', gemeldet: m => m.status === 'gemeldet', erledigt: m => m.status === 'erledigt', alle: () => true };
// Suche über Türnummer, Name, Ort, Titel, Beschreibung und Ticketnummern; sucht in allen Ständen
function trefferListe() {
  const worte = (S.suche || '').toLowerCase().split(/\s+/).filter(Boolean), art = { wahl: true, stand: true, neu: true };
  let ml = DB.d.meldungen;
  if (worte.length) ml = ml.filter(m => { const p = DB.melder(m), heu = [m.id, m.hvNr, m.titel, m.beschreibung, m.ort, p.name, p.tuer, 'tür ' + p.tuer, 'top ' + p.tuer].join(' ').toLowerCase(); return worte.every(w => heu.includes(w)); });
  else ml = ml.filter(FILTER[S.filter] || FILTER.offen);
  ml = ml.slice().sort((SORTIERT[S.sort] || SORTIERT.dringend).f);
  S.sichtbar = ml; // für den Export: genau das, was gerade zu sehen ist
  const g = GRUPPEN[S.gruppe];
  if (!g || !g.f || !ml.length) return liste(ml, true, art);
  const haufen = new Map();
  for (const m of ml) { const k = g.f(m); if (!haufen.has(k)) haufen.set(k, []); haufen.get(k).push(m); }
  const namen = [...haufen.keys()].sort(g.ordnung || ((a, b) => String(a).localeCompare(String(b), 'de', { numeric: true })));
  return namen.map(k => { const teil = haufen.get(k), eilig = teil.filter(m => m.dringlichkeit === 1 && m.status !== 'erledigt').length, ungesehen = teil.filter(m => m.gesehenHm === false).length, key = S.gruppe + ':' + k;
    return `<details class="gruppe" data-k="${esc(key)}" ${S.zu.has(key) ? '' : 'open'}><summary>
      <label class="gwahl" title="Alle in dieser Gruppe an- oder abwählen"><input type="checkbox" class="punkt" data-c="gruppenwahl" data-ids="${teil.map(m => m.id).join(',')}" aria-label="Alle in ${esc(g.name ? g.name(k) : k)} auswählen"></label>
      <span class="gruppe-name">${esc(g.name ? g.name(k) : k)}</span><span class="count">${teil.length}</span>${eilig ? `<span class="pill d1">${eilig} dringend</span>` : ''}${ungesehen ? `<span class="pill neu-pill">${ungesehen} neu</span>` : ''}${S.gruppe === 'dringlichkeit' && k === 4 ? '<button type="button" class="btn small gw-export" data-a="gwcsv" title="Alle offenen Gewährleistungs-Mängel als Tabelle für den Generalunternehmer">⬇ Liste für GU</button>' : ''}</summary>${liste(teil, true, art)}</details>`; }).join('');
}
// Gruppieren und Sortieren: neue Möglichkeiten kommen einfach als weitere Zeile dazu
const bereichVon = m => DB.istTopOrt(m.ort) ? 'Wohnungen (Tops)' : (DB.raumteam(m.ort) || { name: 'Sonstige Orte' }).name;
const GRUPPEN = {
  keine: { text: 'Keine' },
  bereich: { text: 'Bereich', f: bereichVon, ordnung: (a, b) => (a === 'Wohnungen (Tops)' ? -1 : b === 'Wohnungen (Tops)' ? 1 : a === 'Sonstige Orte' ? 1 : b === 'Sonstige Orte' ? -1 : a.localeCompare(b, 'de', { numeric: true })) },
  gewerk: { text: 'Gewerk', f: m => m.gewerk || 'Sonstiges', ordnung: (a, b) => GEWERKE.indexOf(a) - GEWERKE.indexOf(b) },
  dringlichkeit: { text: 'Dringlichkeit', f: m => m.status === 'erledigt' ? 9 : m.gewaehrleistung ? 4 : m.dringlichkeit, name: k => k === 9 ? 'Abgeschlossen' : k === 4 ? '🛡️ Gewährleistung GU' : k + '. ' + DRINGLICHKEIT[k].lang, ordnung: (a, b) => a - b },
  stand: { text: 'Stand', f: m => m.status, name: k => STATUS[k], ordnung: (a, b) => Object.keys(STATUS).indexOf(a) - Object.keys(STATUS).indexOf(b) },
  top: { text: 'Top', f: m => DB.istTopOrt(m.ort) ? 'Top ' + DB.melder(m).tuer : 'Allgemeinflächen' },
  ansprech: { text: 'Ansprechperson', f: m => DB.ansprech(m).name || 'Hausmeisterei' },
};
const SORTIERT = {
  dringend: { text: 'Dringendes zuerst', f: (a, b) => (a.status === 'erledigt') - (b.status === 'erledigt') || a.dringlichkeit - b.dringlichkeit || b.erstellt - a.erstellt },
  neu: { text: 'Neueste zuerst', f: (a, b) => b.erstellt - a.erstellt },
  alt: { text: 'Älteste zuerst', f: (a, b) => a.erstellt - b.erstellt },
  wartet: { text: 'Wartet am längsten auf die HV', f: (a, b) => (a.letzteHvAktion || Infinity) - (b.letzteHvAktion || Infinity) || a.erstellt - b.erstellt },
  top: { text: 'Nach Top', f: (a, b) => String(DB.melder(a).tuer).localeCompare(String(DB.melder(b).tuer), 'de', { numeric: true }) || b.erstellt - a.erstellt },
};
// Export der gerade sichtbaren Liste als Tabelle (CSV, öffnet sich in Excel und LibreOffice)
function exportiereCsv(ml, name) {
  const spalten = [['Ticket', m => m.id], ['Titel', m => m.titel], ['Ort', m => m.ort], ['Bereich', bereichVon], ['Top', m => DB.istTopOrt(m.ort) ? DB.melder(m).tuer : ''],
    ['Gemeldet von', m => DB.melder(m).name], ['Ansprechperson', m => DB.ansprech(m).name || 'Hausmeisterei'], ['Telefon Ansprechperson', m => DB.ansprech(m).tel || ''],
    ['Gewerk', m => m.gewerk || ''], ['Dringlichkeit', m => DRINGLICHKEIT[m.dringlichkeit].kurz], ['Stand', m => STATUS[m.status]], ['Gewährleistung GU', m => m.gewaehrleistung ? 'ja' : ''], ['Nummer der HV', m => m.hvNr || ''],
    ['Gemeldet am', m => datum(m.erstellt)], ['Letzter Kontakt mit der HV', m => m.letzteHvAktion ? datum(m.letzteHvAktion) : ''], ['Beschreibung', m => m.beschreibung]];
  const zelle = w => '"' + String(w == null ? '' : w).replace(/"/g, '""') + '"';
  const text = [spalten.map(s => zelle(s[0])).join(';'), ...ml.map(m => spalten.map(s => zelle(s[1](m))).join(';'))].join('\r\n');
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob(['\ufeff' + text], { type: 'text/csv;charset=utf-8' }));
  a.download = `${name}-${new Date(DB.jetzt()).toISOString().slice(0, 10)}.csv`; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  toast(`${mz(ml.length, 'Meldung', 'Meldungen')} als Tabelle gespeichert`);
}
const exportKnoepfe = () => `<span class="nodruck export"><button class="btn small" data-a="csv" title="Die sichtbare Liste als Tabelle speichern (öffnet sich in Excel)">⬇ Excel-Tabelle</button><button class="btn small" data-a="drucken" title="Die sichtbare Liste drucken oder als PDF speichern">🖨 PDF / Drucken</button></span>`;
const KACHELN = { offen: { text: 'Offen', icon: '🗂️' }, neu: { text: STATUS.neu, icon: '🆕' }, gemeldet: { text: STATUS.gemeldet, icon: '🛠️' }, erledigt: { text: STATUS.erledigt, icon: '✅' } };
// Die „Mappe“ unter den Kacheln: gehört sichtbar zur gewählten Kachel (gleiche Farbe, Verbindungssteg)
function mappeHtml() {
  const liste = trefferListe(), f = S.suche ? 'suche' : (KACHELN[S.filter] ? S.filter : 'offen');
  return `<div class="mappe-kopf"><span class="mappe-titel">${S.suche ? `🔍 Suche „${esc(S.suche)}“ in allen Meldungen` : KACHELN[f].icon + ' ' + KACHELN[f].text}</span><span class="count">${S.sichtbar.length}</span>${exportKnoepfe()}</div>
    <div class="werkzeug nodruck">
      <div class="rahmen gruppieren"><span class="rahmen-titel">Gruppieren</span><div class="chips">${Object.keys(GRUPPEN).map(k => `<button class="chip ${(S.gruppe || 'keine') === k ? 'on' : ''}" data-a="gruppe" data-v="${k}">${GRUPPEN[k].text}</button>`).join('')}</div></div>
      <div class="rahmen sortieren"><span class="rahmen-titel">Sortieren</span><div class="chips">${Object.keys(SORTIERT).map(k => `<button class="chip ${(S.sort || 'dringend') === k ? 'on' : ''}" data-a="sortiere" data-v="${k}">${SORTIERT[k].text}</button>`).join('')}</div></div>
    </div>
    <div id="treffer">${liste}</div>`;
}
function zeichneMappe() {
  const m = $('#mappe'); if (!m) return;
  m.className = 'mappe f-' + (S.suche ? 'suche' : (KACHELN[S.filter] ? S.filter : 'offen')); m.innerHTML = mappeHtml(); markiereAuswahl();
}
function ansichtAlle() {
  const alle = DB.d.meldungen;
  const frisch = alle.filter(m => m.status === 'erledigt' && m.abschluss && !m.abschluss.gesehen).length;
  const kachel = f => `<button class="kachel ${S.filter === f && !S.suche ? 'on' : ''}" data-a="filter" data-v="${f}">${f === 'erledigt' && frisch ? `<span class="kachel-frisch">✓ ${frisch} neu</span>` : ''}<span class="kachel-icon">${KACHELN[f].icon}</span><span class="kachel-zahl">${alle.filter(FILTER[f]).length}</span><span>${KACHELN[f].text}</span></button>`;
  return `<h1>Alle Meldungen</h1><p class="sub">Überblick der Hausmeisterei</p>
    <div class="such-zeile"><div class="suche"><span>🔍</span><input type="search" id="suche" value="${esc(S.suche || '')}" placeholder="Suchen nach Top, Name, Ort oder Schaden …" autocomplete="off"></div>${erfolgeHtml()}</div>
    <div class="kacheln">${Object.keys(KACHELN).map(kachel).join('')}</div>
    <div id="mappe" class="mappe f-${S.suche ? 'suche' : (KACHELN[S.filter] ? S.filter : 'offen')}">${mappeHtml()}</div>`;
}

// ---------- Erfolgsbanner: von MelderInnen abgeschlossene Fälle ----------
const ERFOLG_SPRUECHE = ['Der Fall ist abgeschlossen', 'Case closed', 'Hat sich erledigt', 'Wieder einer weniger', 'Die Akte ist geschlossen',
  'Mission erfüllt', 'Haken dran', 'Läuft wieder', 'Problem gelöst', 'Alles wieder im Lot', 'Ende gut, alles gut', 'Geschafft!',
  'Der Kas is bissn', 'Feierabend für diesen Fall', 'Ein Problem weniger im Haus', 'Erledigt und abgehakt', 'Das Haus sagt danke',
  'Und wieder läuft’s', 'Schaden behoben', 'Daumen hoch, Team'];
const spruchFuer = id => ERFOLG_SPRUECHE[[...id].reduce((a, c) => (a * 31 + c.charCodeAt(0)) % 9973, 7) % ERFOLG_SPRUECHE.length];
const vorWann = t => { const min = (DB.jetzt() - t) / 60000, tage = Math.round(min / 1440); return min < 60 ? 'gerade eben' : min < 1440 ? `vor ${Math.round(min / 60)} Std.` : `vor ${tage} ${tage === 1 ? 'Tag' : 'Tagen'}`; };
function erfolgeHtml() {
  if (S.modus !== 'hm' || !ich().hausmeisterei) return '';
  const l = DB.erfolge(S.personId); if (!l.length) return '';
  return `<div class="erfolge nodruck" id="erfolge" aria-live="polite">${l.map((m, i) => {
    const p = DB.melder(m), a = DB.ansprech(m), top = DB.istTopOrt(m.ort) && p.tuer && p.tuer !== '–' ? ' · Top ' + p.tuer : '', notiz = m.abschluss.notiz;
    return `<div class="erfolg ${S.gefeiert.has(m.id) ? '' : 'auf'}" data-a="erfolgoeffne" data-v="${m.id}" data-id="${m.id}" role="button" tabindex="0" title="Fall ansehen" style="--i:${i}">
      <canvas class="funken" aria-hidden="true"></canvas>
      <button type="button" class="erfolg-zu" data-a="erfolgweg" data-v="${m.id}" title="Wegklicken" aria-label="Banner wegklicken">✕</button>
      <div class="erfolg-links"><span class="erfolg-nr">${m.id}</span><span class="erfolg-ort">${esc(m.ort + top)}</span></div>
      <div class="erfolg-text"><strong class="erfolg-spruch">🎉 ${esc(spruchFuer(m.id))}</strong>
        <span>${esc(m.abschluss.wer)} hat abgeschlossen · ${vorWann(m.abschluss.zeit)}</span>
        ${a.name && a.name !== m.abschluss.wer && a.rolle !== 'Hausmeisterei' ? `<span>Ansprechperson: ${esc(a.name)}${a.rolle ? ' (' + esc(a.rolle) + ')' : ''}</span>` : ''}
        <span class="erfolg-titel">${esc(m.titel)}${notiz ? ' · „' + esc(notiz.length > 70 ? notiz.slice(0, 68) + ' …' : notiz) + '“' : ''}</span></div></div>`; }).join('')}</div>`;
}
// Kleines Feuerwerk, wenn ein Banner zum ersten Mal erscheint (einmal je Banner und Seitenaufruf)
function feiereErfolge() {
  document.querySelectorAll('#erfolge .erfolg').forEach((b, i) => {
    if (S.gefeiert.has(b.dataset.id)) return; S.gefeiert.add(b.dataset.id);
    setTimeout(() => feuerwerk(b.querySelector('canvas.funken')), 180 + i * 260);
  });
}
function feuerwerk(cv) {
  if (!cv || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const r = cv.getBoundingClientRect(), k = window.devicePixelRatio || 1; if (!r.width) return;
  cv.width = r.width * k; cv.height = r.height * k; const c = cv.getContext('2d'); c.scale(k, k);
  const farben = ['#ffd166', '#ff6b6b', '#4dd4ff', '#ffffff', '#ff9ff3', '#8affc1', '#ffb347', '#c3a6ff'], teile = [], raketen = [];
  const STEIG = 320; // ms, die eine Rakete bis zum Knall braucht
  // eine Rakete steigt vom unteren Rand auf und zerplatzt in einen Funkenregen in zwei Farben
  const rakete = (x, y, start) => {
    raketen.push({ x, y, start });
    const n = 54 + (Math.random() * 16 | 0), f1 = farben[Math.random() * farben.length | 0], f2 = farben[Math.random() * farben.length | 0];
    for (let i = 0; i < n; i++) {
      const w = i / n * Math.PI * 2 + Math.random() * .25, v = 2.2 + Math.random() * 2.2;
      teile.push({ x, y, vx: Math.cos(w) * v, vy: Math.sin(w) * v, start: start + STEIG, leben: 1100 + Math.random() * 700, farbe: i % 3 ? f1 : f2, r: 1.6 + Math.random() * 1.6, funkeln: Math.random() < .35 });
    }
  };
  const B = r.width, H = r.height;
  [[.2, .3, 0], [.62, .22, 300], [.86, .42, 620], [.4, .5, 940], [.74, .18, 1250]].forEach(([x, y, s]) => rakete(B * x, H * y, s));
  const ort = (p, a) => { const s = a / 16, weg = 30 * (1 - Math.exp(-s / 30)); return [p.x + p.vx * weg, p.y + p.vy * weg + .0045 * s * s]; };
  const t0 = performance.now();
  const bild = t => {
    const dt = t - t0; let lebt = false; c.clearRect(0, 0, B, H); c.lineCap = 'round';
    for (const q of raketen) {
      const a = dt - q.start; if (a < 0) { lebt = true; continue; } if (a > STEIG) continue; lebt = true;
      const f = a / STEIG, y = H + 10 - (H + 10 - q.y) * (1 - Math.pow(1 - f, 2)), y0 = Math.min(H + 10, y + 26);
      const g = c.createLinearGradient(q.x, y0, q.x, y); g.addColorStop(0, 'rgba(255,220,150,0)'); g.addColorStop(1, 'rgba(255,240,200,.95)');
      c.strokeStyle = g; c.lineWidth = 2.2; c.beginPath(); c.moveTo(q.x, y0); c.lineTo(q.x, y); c.stroke();
      c.fillStyle = '#fff'; c.beginPath(); c.arc(q.x, y, 2.4, 0, 7); c.fill();
    }
    for (const p of teile) {
      const a = dt - p.start; if (a > p.leben) continue; lebt = true; if (a < 0) continue;
      const f = 1 - a / p.leben, [x, y] = ort(p, a), [x0, y0] = ort(p, Math.max(0, a - 70));
      const hell = p.funkeln && f < .6 ? (Math.sin(a / 35) > 0 ? 1 : .25) : 1;
      c.globalAlpha = Math.max(0, f) * hell; c.strokeStyle = p.farbe; c.lineWidth = p.r * (.6 + f * .8);
      c.beginPath(); c.moveTo(x0, y0); c.lineTo(x, y); c.stroke();
      if (a < 260) { c.globalAlpha = (1 - a / 260) * .5; c.fillStyle = p.farbe; c.beginPath(); c.arc(p.x, p.y, 18 * (1 - a / 260) + 4, 0, 7); c.fill(); }
    }
    c.globalAlpha = 1; if (lebt) requestAnimationFrame(bild); else c.clearRect(0, 0, B, H);
  };
  requestAnimationFrame(bild);
}

// ---------- Auswahl mehrerer Meldungen und Aktionsbox ----------
function markiereAuswahl() {
  document.querySelectorAll('#treffer .ticket').forEach(k => { const an = S.auswahl.has(k.dataset.id), p = k.querySelector('.punkt'); k.classList.toggle('gewaehlt', an); if (p) p.checked = an; });
  document.querySelectorAll('[data-c=gruppenwahl]').forEach(c => { const ids = c.dataset.ids.split(','), n = ids.filter(i => S.auswahl.has(i)).length; c.checked = n === ids.length; c.indeterminate = n > 0 && n < ids.length; });
}
function aktionsbox() {
  if (S.modus !== 'hm' || S.ansicht !== 'alle' || !S.auswahl.size) return '';
  const ml = [...S.auswahl].map(id => DB.meldung(id)).filter(Boolean), personen = new Set(ml.map(m => DB.melder(m).name)).size;
  return `<div class="aktionsbox"><div class="row spread"><strong>${mz(ml.length, 'Meldung', 'Meldungen')} ausgewählt</strong><button class="btn small" data-a="wahlweg">Aufheben</button></div>
    <button class="btn small" data-a="sammelnachricht">💬 Nachricht an ${mz(personen, 'meldende Person', 'meldende Personen')}</button>
    <button class="btn small hv-knopf ${S.rueck ? 'stark' : ''}" data-a="wahlhv">✉️ Gemeinsam an die HV melden</button>
    <label>Stand ändern<select data-c="wahlstand"><option value="">wählen …</option>${Object.keys(STATUS).map(s => `<option value="${s}">${STATUS[s]}</option>`).join('')}</select></label>
    <label>Dringlichkeit ändern<select data-c="wahlprio"><option value="">wählen …</option>${[1, 2, 3].map(n => `<option value="${n}">${n}. ${DRINGLICHKEIT[n].kurz}</option>`).join('')}</select></label>
    <label>Gewerk zuordnen<select data-c="wahlgewerk"><option value="">wählen …</option>${GEWERKE.map(g => `<option>${g}</option>`).join('')}</select></label>
    <label>Gewährleistung GU<select data-c="wahlgw"><option value="">wählen …</option><option value="ja">markieren</option><option value="nein">Markierung entfernen</option></select></label>
    <button class="btn small" data-a="wahlcsv">⬇ Excel-Tabelle der Auswahl</button></div>`;
}
function zeigeStandMenue(knopf, id) {
  const alt = $('#standmenue'); if (alt) alt.remove();
  const m = DB.meldung(id), r = knopf.getBoundingClientRect(), box = document.createElement('div');
  box.id = 'standmenue';
  box.innerHTML = Object.keys(STATUS).map(s => `<button type="button" class="${m.status === s ? 'on' : ''}" data-a="standsetze" data-v="${id}" data-s="${s}"><span class="pill s-${s}">${STATUS[s]}</span>${m.status === s ? ' ✓' : ''}</button>`).join('');
  document.body.append(box);
  box.style.top = Math.max(8, Math.min(innerHeight - box.offsetHeight - 8, r.bottom + 6)) + 'px';
  box.style.left = Math.max(8, Math.min(innerWidth - box.offsetWidth - 8, r.right - box.offsetWidth)) + 'px';
}

// ---------- Mein Bereich (Ansprechperson eines Raumteams) ----------
function ansichtBereich() {
  const p = ich(), teams = DB.teamsVon(p.id);
  if (!teams.length) return '<div class="empty">Du bist für keinen Bereich als Ansprechperson eingetragen.</div>';
  let h = `<h1>Mein Bereich</h1><p class="sub">Meldungen aus den Allgemeinflächen, für die Du Ansprechperson bist. Die Hausverwaltung und Firmen bekommen Deinen Namen und Deine Telefonnummer für Terminabsprachen.</p>`;
  for (const team of teams) {
    const s = DB.teamStand(team.id), ml = DB.d.meldungen.filter(m => DB.raumteam(m.ort) === team).sort(SORTIERT.dringend.f), aktiv = DB.teamPerson(team.id);
    h += `<div class="card"><div class="row spread"><strong>${esc(team.name)}</strong><span class="hint">${esc(team.orte.filter(o => !/^Gang Stock [2-9]/.test(o)).join(', ').replace('Gang Stock 1', 'Gänge Stock 1 bis 9'))}</span></div>
      <p class="hint">Gerade ansprechbar: <strong>${esc(aktiv ? aktiv.name : 'niemand')}</strong>${aktiv && aktiv.tel ? ', Tel. ' + kopierbar(esc(aktiv.tel)) : ''}</p>
      ${teamFelder(team, s)}</div>${liste(ml, true)}`;
  }
  return h;
}
const personenWahl = (gewaehlt, leer) => `<option value="">${leer}</option>` + DB.d.personen.filter(x => x.id !== 'aghaus').sort((a, b) => a.name.localeCompare(b.name, 'de')).map(x => `<option value="${x.id}" ${x.id === gewaehlt ? 'selected' : ''}>${esc(x.name)} · Top ${esc(x.tuer)}</option>`).join('');
const teamFelder = (team, s) => `<div class="teamfelder">
    <label>Ansprechperson<select data-c="team" data-id="${team.id}" data-feld="personId">${personenWahl(s.personId, 'noch nicht benannt')}</select></label>
    <label>Vertretung<select data-c="team" data-id="${team.id}" data-feld="ersatzId">${personenWahl(s.ersatzId, 'keine')}</select></label>
    <label class="haken"><input type="checkbox" data-c="team" data-id="${team.id}" data-feld="ersatzAktiv" ${s.ersatzAktiv ? 'checked' : ''} ${s.ersatzId ? '' : 'disabled'}> Vertretung ist gerade zuständig</label></div>`;

// ---------- Raumteams (Hausmeisterei) ----------
function ansichtRaumteams() {
  return `<h1>Ansprechpartner der Raumteams</h1><p class="sub">Jedes Raumteam betreut bestimmte Allgemeinflächen und benennt eine Ansprechperson. Sie wird per Email informiert, wenn dort ein Schaden gemeldet wird, und steht mit Telefonnummer in jeder Email an die Hausverwaltung. Ist niemand benannt, steht dort die Hausmeisterei.</p>
    ${RAUMTEAMS.map(team => { const s = DB.teamStand(team.id), offen = DB.d.meldungen.filter(m => DB.raumteam(m.ort) === team && m.status !== 'erledigt').length, aktiv = DB.teamPerson(team.id);
      return `<div class="card ${aktiv ? '' : 'warn'}"><div class="row spread"><strong>${esc(team.name)}</strong><span class="pill ${offen ? 'd2' : 's-erledigt'}">${mz(offen, 'offene Meldung', 'offene Meldungen')}</span></div>
        <p class="hint">Orte: ${esc(team.orte.filter(o => !/^Gang Stock [2-9]/.test(o)).join(', ').replace('Gang Stock 1', 'Gänge Stock 1 bis 9'))}${aktiv ? '' : ' · ⚠️ Noch keine Ansprechperson benannt'}</p>${teamFelder(team, s)}</div>`; }).join('')}`;
}

// ---------- Gewerke bündeln (Hausmeisterei) ----------
function ansichtGewerke() {
  const offen = DB.d.meldungen.filter(m => m.status !== 'erledigt');
  let h = `<h1>Gewerke bündeln</h1><p class="sub">Kommt ohnehin eine Firma ins Haus, kann sie gleich mehrere Meldungen erledigen. Wähle das Gewerk: Die App schreibt der Hausverwaltung eine Email mit allen passenden Meldungen, Ansprechpersonen und Telefonnummern.</p>`;
  for (const g of GEWERKE) {
    const ml = offen.filter(m => (m.gewerk || 'Sonstiges') === g).sort(SORTIERT.dringend.f); if (!ml.length) continue;
    h += `<details class="gruppe"><summary><span class="gruppe-name">${esc(g)}</span><span class="count">${ml.length}</span>
      <button class="btn small primary" data-a="gewerkmail" data-v="${esc(g)}">✉️ Email an die HV vorbereiten</button></summary>${liste(ml, true)}</details>`;
  }
  return h + '<p class="hint">Das Gewerk schlägt die App aus dem Text der Meldung vor. In der Meldung lässt es sich ändern.</p>';
}
function baueGewerkEntwurf(gewerk) {
  const ml = DB.d.meldungen.filter(m => m.status !== 'erledigt' && (m.gewerk || 'Sonstiges') === gewerk).sort(SORTIERT.dringend.f);
  const n = ml.length, linie = '────────────────────────────────────────';
  const bloecke = ml.map((m, i) => `${linie}\nMeldung ${i + 1} von ${n}\n${hvBlock(m)}`).join('\n\n');
  return {
    ids: ml.map(m => m.id), nachfassen: false, gewerk, an: DB.d.einstellungen.hvEmail, haken: Object.fromEntries(ml.flatMap(m => m.anhaenge.map(a => [a.id, false]))), extra: [],
    betreff: `Treibhaus Donaufeld: ${gewerk}, bitte ${n === 1 ? 'eine Meldung' : n + ' Meldungen'} bei einem Termin erledigen`,
    text: `Sehr geehrte Damen und Herren,\n\nwir haben erfahren, dass für das Gewerk „${gewerk}“ ein Termin im Haus ansteht. Bei uns ${n === 1 ? 'ist dazu eine weitere Meldung' : `sind dazu ${n} Meldungen`} offen. Wir bitten Sie, die Firma damit gleich mitzubeauftragen, damit sie nur einmal anfahren muss.\n\n${bloecke}\n${linie}\n\nFür Terminabsprachen kann die Firma die jeweils genannte Ansprechperson direkt anrufen. Bitte geben Sie in Ihrer Antwort unsere Ticketnummern an.\n\nVielen Dank und freundliche Grüße\n${ich().name}\nHausmeisterei Treibhaus Donaufeld`,
  };
}

function ansichtHvMelden() {
  if (S.entwurf) {
    const e = S.entwurf;
    const gruppen = e.ids.map(id => DB.meldung(id)).filter(m => m.anhaenge.length);
    return `${zurueck('entwurfzu', '', e.gewerk ? 'Zurück zu den Gewerken' : 'Zurück zur Auswahl')}
      <h1>Email an die Hausverwaltung</h1><p class="sub">Entwurf für ${mz(e.ids.length, 'Meldung', 'Meldungen')}. Du kannst alles anpassen.</p>
      <form class="form card" style="max-width:860px" data-f="hvsenden">
        <label style="margin-top:0">An</label>${anFeld(e.an, e.weitere || '')}
        <label>Betreff</label><input type="text" name="betreff" value="${esc(e.betreff)}">
        <label>Text</label>${kiZeile('hv-sammel')}<textarea class="mail" name="text">${esc(e.text)}</textarea>
        ${gruppen.length || e.extra.length ? '<label>Anhänge <span class="hint">(anhaken, was mitgeschickt werden soll)</span></label>' : '<label>Anhänge</label>'}
        ${gruppen.map(m => `<div class="anhang-gruppe"><span class="pill nr-pill">${m.id}</span> ${esc(m.titel)}<div class="anhaenge">${m.anhaenge.map(a => anhangHtml(a, { an: e.haken[a.id] })).join('')}</div></div>`).join('')}
        ${e.extra.length ? `<div class="anhang-gruppe">Zusätzlich hochgeladen<div class="anhaenge">${e.extra.map(a => anhangHtml(a, { an: e.haken[a.id] })).join('')}</div></div>` : ''}
        <label class="drop klein"><input type="file" multiple data-c="entwurfdatei" accept="image/*,.pdf,.doc,.docx,.txt"><span>📎 Weitere Datei hochladen</span></label>
        <label>Erinnere mich, wenn die Hausverwaltung nicht antwortet</label>${tageRegler('tage', 7)}
        <div class="row" style="margin-top:18px"><button class="btn primary">Senden</button><span class="hint">Im Prototyp wird nichts verschickt, nur im Verlauf gespeichert.</span></div>
      </form>`;
  }
  const neu = DB.d.meldungen.filter(m => m.status === 'neu').sort((a, b) => a.dringlichkeit - b.dringlichkeit);
  return `<h1>An die Hausverwaltung melden</h1><p class="sub hv-einleitung">Meldungen anhaken. Die App schreibt daraus eine gemeinsame Email, klar getrennt und mit Ticketnummern.</p>
    ${neu.length ? `<div class="row hv-wahlknoepfe"><button class="btn" data-a="allewaehlen">Alle auswählen</button>
      <button class="btn primary" data-a="entwurf" ${S.auswahl.size ? '' : 'disabled'}>✉️ Email-Entwurf für ${mz(S.auswahl.size, 'Meldung', 'Meldungen')} erstellen</button></div>` : ''}
    ${liste(neu, true, { wahl: true, neu: true })}`;
}

// Liest aus einer HV-Email Ticketnummern, HV-Nummern und den Text dazu heraus
function analysiere(mail) {
  const treffer = [];
  for (const absatz of mail.text.split(/\n\s*\n/)) {
    const ids = absatz.match(TICKET_MUSTER); if (!ids) continue;
    const hv = absatz.match(/(?:Vorgangs|Ticket|Auftrags|Bearbeitungs)(?:nummer|nr\.?)\s*:?\s*([A-Z]{1,5}[-\/ ]?\d{3,}|\d{4,})/i);
    for (const id of new Set(ids)) if (DB.meldung(id)) {
      const info = absatz.replace(/\s*(?:Unsere\s+)?(?:Vorgangs|Ticket|Auftrags|Bearbeitungs)(?:nummer|nr\.?)\s*:?\s*\S+/i, '').replace(/^Zu\s+\d{4}-\d{2}-\d{3,}\s*(\([^)]*\))?\s*:?\s*/i, '').trim();
      treffer.push({ id, hvNr: hv ? hv[1] : '', info });
    }
  }
  return treffer;
}

function ansichtPosteingang() {
  const post = DB.d.hvPost.slice().sort((a, b) => b.zeit - a.zeit);
  let h = `<h1>Posteingang Hausverwaltung</h1><p class="sub">Die App liest Antworten der HV und schlägt vor, was bei welcher Meldung eingetragen wird.</p>`;
  if (!post.length) h += `<div class="empty"><div class="empty-icon">📭</div>Keine Nachrichten.</div>`;
  for (const mail of post) {
    const t = analysiere(mail);
    h += `<div class="card brief"><div class="row spread"><strong>✉️ ${esc(mail.betreff)}</strong><span class="hint">${zeit(mail.zeit)}</span></div>
      <span class="hint">Von: ${kopierbar(esc(mail.von))}</span><pre>${esc(mail.text)}</pre>
      ${mail.verarbeitet ? `<div class="row"><span class="pill s-erledigt">In die Meldungen übernommen</span>${t.map(x => `<button class="btn small" data-a="oeffne" data-v="${x.id}">${x.id} öffnen</button>`).join('')}</div>` : `
        <strong>Vorschlag der App</strong>
        ${t.length ? t.map(x => `<div class="suggest"><span class="pill nr-pill">${x.id}</span>${x.hvNr ? ` <span class="pill nr-pill">HV: ${esc(x.hvNr)}</span>` : ''}<div>${esc(x.info)}</div></div>`).join('') : '<p class="hint">Keine Ticketnummer erkannt. Bitte von Hand zuordnen.</p>'}
        ${t.length ? `<button class="btn primary" data-a="uebernehmen" data-v="${mail.id}">In ${mz(t.length, 'Meldung', 'Meldungen')} übernehmen</button>` : ''}`}
    </div>`;
  }
  return h;
}

function ansichtErinnerungen() {
  // längste Wartezeit zuerst; Farbton von Rot (wartet am längsten) über Orange nach Grün (wartet am kürzesten)
  const tageSeit = z => Math.floor((DB.jetzt() - z) / TAG);
  const f = [...DB.faelligeHvErinnerungen().map(m => ({ m, tage: tageSeit(m.letzteHvAktion) })), ...DB.faelligeWeitere().map(({ m, w }) => ({ m, w, tage: tageSeit(w.zeit) }))].sort((a, b) => b.tage - a.tage || a.m.dringlichkeit - b.m.dringlichkeit);
  let h = `<h1>Erinnerungen</h1><p class="sub">Meldungen, bei denen die Hausverwaltung oder eine andere angeschriebene Person sich länger nicht gemeldet hat. Die am längsten wartenden stehen oben.</p>`;
  const gw = DB.jetzt() >= GW_ERINNERN_AB ? DB.gwOffen() : [];
  if (gw.length) h += `<div class="card erinnerung gw-erinnerung"><div class="er-zeile er-kopf"><strong>🛡️ Gewährleistung GU endet am ${datum(GW_ENDE)}</strong></div>
      <div class="er-zeile">${mz(gw.length, 'offene Meldung ist', 'offene Meldungen sind')} als Gewährleistung markiert. Bitte rechtzeitig mit dem Generalunternehmer klären.</div>
      <div class="er-zeile er-knoepfe"><button class="btn primary small" data-a="gwcsv">⬇ Liste für GU</button><button class="btn small" data-a="gwzeigen">In der Liste zeigen</button></div></div>`;
  if (!f.length) return h + (gw.length ? '' : `<div class="empty"><div class="empty-icon">🌱</div>Im Moment ist nichts fällig.</div>`);
  const max = f[0].tage, min = f[f.length - 1].tage, hvZahl = f.filter(x => !x.w).length;
  const ton = tage => Math.round(125 * (1 - (f.length > 2 && max > min ? (tage - min) / (max - min) : Math.max(0, Math.min(1, (tage - 7) / 14)))));
  for (const { m, w, tage } of f) {
    h += `<div class="card erinnerung" style="--ton:${ton(tage)}">
      <div class="er-zeile er-kopf"><span class="pill nr-pill">${m.id}</span><strong title="${esc(m.titel)}">${esc(m.titel)}</strong>${pillD(m.dringlichkeit)}</div>
      <div class="er-zeile er-dauer"><span class="er-tage">⏰ ${tage} Tage</span> keine Rückmeldung ${w ? 'von ' + kopierbar(esc(w.an)) : 'der Hausverwaltung'} · zuletzt am ${datum(w ? w.zeit : m.letzteHvAktion)} · ${esc(m.ort)}</div>
      <div class="er-zeile er-knoepfe">${w ? `<button class="btn primary small" data-a="wnach" data-v="${w.id}" data-id="${m.id}">Nachfragen</button>` : `<button class="btn primary small" data-a="nachfassen" data-v="${m.id}">Nachfragen</button>`}
        <span class="spaeter">${tageRegler('tage', 7)}<button class="btn small" data-a="${w ? 'wspaeter' : 'spaeter'}" data-v="${w ? w.id : m.id}" data-id="${m.id}">Dann wieder erinnern</button></span>
        ${w ? `<button class="btn small" data-a="werledigt" data-v="${w.id}" data-id="${m.id}">✓ Antwort da</button>` : `<button class="btn small" data-a="pause" data-v="${m.id}">Pausieren</button>`}
        <button class="btn small" data-a="oeffne" data-v="${m.id}">Öffnen</button></div></div>`;
  }
  if (hvZahl > 1) h += `<button class="btn" data-a="nachfassenalle">Für alle ${hvZahl} an die Hausverwaltung gemeinsam nachfragen</button>`;
  return h;
}

function zeigeHvExtra() {
  const b = $('#hvextra'); if (!b) return;
  b.innerHTML = S.hvExtra.map(x => `<div class="anhang-wrap">${anhangHtml(x)}<button type="button" class="kreuz klein" data-a="hvextraweg" data-v="${x.id}" aria-label="${esc(x.name)} entfernen" title="Entfernen">✕</button></div>`).join('');
}
function zeigeAnhInfo(m) {
  const n = S.hvAnh.size, alle = $('[data-c=hvalle]');
  if (alle) alle.checked = n === m.anhaenge.length;
  if ($('#anhinfo')) $('#anhinfo').textContent = n ? `${n} von ${m.anhaenge.length} ausgewählt` : '';
}

// ---------- Zeichnen ----------
function zeichne() {
  if (!DB.person(S.personId)) S.personId = DB.d.personen[0].id; // z. B. ohne Beispieldaten
  S.hvAnh = new Set(); S.hvExtra = [];
  DB.verschickeAbfragen();
  DB.verschickePrio(Object.fromEntries([1, 2, 3].map(n => [n, DRINGLICHKEIT[n].lang])));
  zeichneNav();
  const ansichten = { meine: ansichtMeine, neu: ansichtNeu, meldung: ansichtMeldung, dokument: ansichtDokument, alle: ansichtAlle, hvmelden: ansichtHvMelden, posteingang: ansichtPosteingang, erinnerungen: ansichtErinnerungen, bereich: ansichtBereich, raumteams: ansichtRaumteams, gewerke: ansichtGewerke };
  try { $('#content').innerHTML = (ansichten[S.ansicht] || ansichtMeine)(); }
  catch (e) { console.error(e); $('#content').innerHTML = '<div class="empty"><div class="empty-icon">🔄</div><strong>Die Seite ist nicht auf dem neuesten Stand.</strong><br>Bitte einmal mit Strg+F5 neu laden.<br><span class="hint">' + esc(e.message) + '</span></div>'; }
  markiereAuswahl(); wachseAlle(true); document.querySelectorAll('.anfeld').forEach(anZeigen); feiereErfolge();
}

// ---------- Aktionen ----------
document.addEventListener('click', ev => {
  if (ev.target.closest('[data-c], a[download], a[href^="tel:"], label.drop, label.wahlbild, label.wahlzone')) return;
  const sm = $('#standmenue'); if (sm && !ev.target.closest('#standmenue, [data-a=standwahl]')) sm.remove();
  const el = ev.target.closest('[data-a]'); if (!el) return;
  const a = el.dataset.a, v = el.dataset.v;
  if (a === 'oeffne' && S.rueck && S.modus === 'hm' && S.ansicht === 'alle' && el.querySelector('.punkt')) { S.auswahl.has(v) ? S.auswahl.delete(v) : S.auswahl.add(v); markiereAuswahl(); zeichneNav(); return; }
  if (a === 'modus') { S.modus = v; S.entwurf = null; merkeUi(); gehe(v === 'hm' ? 'alle' : 'meine'); }
  else if (a === 'gehe') { if (v !== 'gewerke') S.rueck = null; S.entwurf = null; S.neuDateien = []; gehe(v); }
  else if (a === 'oeffne' || a === 'erfolgoeffne') { const m = DB.meldung(v); if (m && S.modus === 'hm' && (m.gesehenHm === false || (m.abschluss && !m.abschluss.gesehen))) { m.gesehenHm = true; if (m.abschluss) m.abschluss.gesehen = true; sichern(); } gehe('meldung', v); }
  else if (a === 'erfolgweg') { const m = DB.meldung(v), b = el.closest('.erfolg'); if (m && m.abschluss && !m.abschluss.weg.includes(S.personId)) { m.abschluss.weg.push(S.personId); sichern(); } if (b) { b.classList.add('weg'); setTimeout(() => { const e = $('#erfolge'); if (e) e.outerHTML = erfolgeHtml(); else zeichne(); }, 280); } }
  else if (a === 'standwahl') zeigeStandMenue(el, v);
  else if (a === 'hmprio') { const m = DB.meldung(el.dataset.id), alt = m.dringlichkeit, neu = Number(v); if (alt !== neu) { DB.setzePrio(m, neu, alsHm()); DB.eintrag(m, alsHm(), 'hm', `Dringlichkeit geändert: ${DRINGLICHKEIT[alt].kurz} → ${DRINGLICHKEIT[neu].kurz}.`); sichern(); zeichne(); toast('Dringlichkeit: ' + DRINGLICHKEIT[neu].kurz); } }
  else if (a === 'zusatzplus') { const l = el.previousElementSibling; l.insertAdjacentHTML('beforeend', zusatzZeile('', ich())); l.lastElementChild.querySelector('select').focus(); }
  else if (a === 'zusatzweg') { const z = el.closest('.zusatz-zeile'); if (z.parentElement.children.length > 1) z.remove(); else z.querySelector('select').value = ''; }
  else if (a === 'altweg') { const m = DB.meldung(el.dataset.id); DB.eintrag(m, alsHm(), 'hm', `Alternative Kontaktperson ${m.altKontakt.name} entfernt.`); m.altKontakt = null; sichern(); zeichne(); toast('Alternative Kontaktperson entfernt'); }
  else if (a === 'infozu') { $('#infovorschlag').close(); S.info = null; toast('Keine Nachricht gesendet'); }
  else if (a === 'gwtoggle') { const m = DB.meldung(el.dataset.id); m.gewaehrleistung = !m.gewaehrleistung; DB.eintrag(m, alsHm(), 'hm', m.gewaehrleistung ? 'Als Gewährleistung GU markiert.' : 'Markierung Gewährleistung GU entfernt.'); sichern(); zeichne(); toast(m.gewaehrleistung ? 'Als Gewährleistung GU markiert' : 'Markierung entfernt'); }
  else if (a === 'gwcsv') { ev.preventDefault(); exportiereCsv(DB.gwOffen(), 'Gewaehrleistung-GU'); }
  else if (a === 'gwzeigen') { S.gruppe = 'dringlichkeit'; S.filter = 'offen'; S.suche = ''; S.zu.delete('dringlichkeit:4'); merkeUi(); gehe('alle'); }
  else if (a === 'hmstatus') { const m = DB.meldung(el.dataset.id); if (setzeStand(m, v)) { sichern(); zeichne(); toast('Stand: ' + STATUS[v]); } }
  else if (a === 'massnahme') oeffneMassnahme(v);
  else if (a === 'massnahmezu') $('#massnahme').close();
  else if (a === 'zusammen') oeffneZus(v);
  else if (a === 'anplus') { const w = el.closest('.anfeld').querySelector('.anwahl'); w.hidden = !w.hidden; if (!w.hidden) w.querySelector('[data-c=anfrei]').focus(); }
  else if (a === 'anweg') { const feld = el.closest('.anfeld'); feld.querySelector('[name=weitereAn]').value = anListe(feld).filter(x => x !== v).join('|'); anZeigen(feld); }
  else if (a === 'hvextraweg') { S.hvExtra = S.hvExtra.filter(x => x.id !== v); zeigeHvExtra(); }
  else if (a === 'werledigt' || a === 'wspaeter' || a === 'wnach') {
    const m = DB.meldung(el.dataset.id), w = (m.weitere || []).find(x => x.id === v); if (!w) return;
    if (a === 'wnach') { gehe('meldung', m.id); const d = $('#k-weitere'); d.open = true; d.querySelector('[name=an]').value = w.an; d.querySelector('[name=betreff]').value = 'Nachfrage zu ' + m.id + ': ' + m.titel; d.scrollIntoView({ block: 'center' }); d.querySelector('textarea').focus({ preventScroll: true }); return; }
    if (a === 'werledigt') { w.erledigt = DB.jetzt(); DB.eintrag(m, alsHm(), 'hm', `Antwort von ${w.an} erhalten.`); toast('Erledigt, keine Erinnerung mehr'); }
    else { const tage = Number(el.closest('.spaeter').querySelector('input').value); w.zeit = DB.jetzt() - (w.tage - tage) * TAG; DB.eintrag(m, alsHm(), 'system', `Erinnerung zu ${w.an} verschoben: wieder nach ${tageText(tage)}.`); }
    sichern(); zeichne();
  }
  else if (a === 'beschrbearbeiten') { const b = el.closest('.beschreibung'), fm = b.querySelector('form'), auf = fm.hidden; fm.hidden = !auf; b.querySelector('.beschr-text').hidden = auf; b.classList.toggle('offen', auf); if (auf) { fm.text.value = DB.meldung(fm.dataset.id).beschreibung; wachse(fm.text, true); fm.text.focus(); } }
  else if (a === 'zuszu') $('#zus').close();
  else if (a === 'zusneu') {
    const fm = el.closest('form'), info = fm.querySelector('.zus-ton'); el.disabled = true; info.textContent = '✨ schreibt …';
    setTimeout(() => { if (!el.isConnected) return; const n = (Number(fm.dataset.variante) + 1) % 2; fm.dataset.variante = n; fm.querySelector('.zus-blatt').innerHTML = zusBlatt(DB.meldung(fm.dataset.id), n); fm.querySelector('.zus-blatt').classList.remove('frisch'); void fm.offsetWidth; fm.querySelector('.zus-blatt').classList.add('frisch'); el.disabled = false; el.textContent = n ? '✨ Kürzer' : '✨ Ausführlicher'; info.textContent = (n ? 'ausführlich' : 'kurz') + ' · simuliert'; }, 700);
  }
  else if (a === 'zuskopie') { const text = zusText(el.closest('form')), ok = () => toast('Zusammenfassung kopiert'); if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(ok, () => toast('Kopieren nicht möglich')); else { const x = document.createElement('textarea'); x.value = text; el.closest('dialog').append(x); x.select(); try { document.execCommand('copy'); ok(); } catch (e) { toast('Kopieren nicht möglich'); } x.remove(); } }
  else if (a === 'zbweg') el.closest('li, .zb-faden').remove();
  else if (a === 'zustxt') { const fm = el.closest('form'), l = document.createElement('a'); l.href = URL.createObjectURL(new Blob(['\ufeff' + zusText(fm).replace(/\n/g, '\r\n')], { type: 'text/plain;charset=utf-8' })); l.download = `Zusammenfassung-${fm.dataset.id}.txt`; document.body.append(l); l.click(); l.remove(); setTimeout(() => URL.revokeObjectURL(l.href), 4000); toast('Als Textdatei gespeichert'); }
  else if (a === 'zuspdf') {
    const fm = el.closest('form'); let b = $('#druckbereich'); if (!b) { b = document.createElement('div'); b.id = 'druckbereich'; document.body.append(b); }
    b.innerHTML = `<div class="zus-blatt">${fm.querySelector('.zus-blatt').innerHTML}</div><p class="druckfuss">Erstellt am ${zeit(DB.jetzt())} · Meldesystem Treibhaus Donaufeld</p>`;
    b.querySelectorAll('button').forEach(x => x.remove()); b.querySelectorAll('[contenteditable]').forEach(x => x.removeAttribute('contenteditable'));
    document.body.classList.add('nur-zus'); window.addEventListener('afterprint', () => document.body.classList.remove('nur-zus'), { once: true }); window.print();
  }
  else if (a === 'zempfweg') { const fm = el.closest('form'); fm.empf.value = idListe(fm.empf.value).filter(x => x !== v).join(','); zusZeigen(fm); }
  else if (a === 'zempfplus') { const w = el.closest('form').querySelector('[data-c=zempfwahl]'); w.hidden = !w.hidden; if (!w.hidden) w.focus(); }
  else if (a === 'zkanal') { const fm = el.closest('form'); fm.kanal.value = v; zusZeigen(fm); }
  else if (a === 'mwer' || a === 'mwerweg') { const fm = el.closest('form'), ids = idListe(fm.wer.value); fm.wer.value = (ids.includes(v) ? ids.filter(x => x !== v) : [...ids, v]).join(','); massnahmeZeigen(fm); }
  else if (a === 'mempfweg') { const fm = el.closest('form'); fm.empf.value = idListe(fm.empf.value).filter(x => x !== v).join(','); massnahmeZeigen(fm); }
  else if (a === 'mempfplus') { const w = el.closest('form').querySelector('[data-c=mempfwahl]'); w.hidden = !w.hidden; if (!w.hidden) w.focus(); }
  else if (a === 'mtag') { const fm = el.closest('form'); fm.wann.value = fm.wann.value === v ? '' : v; fm.frei.value = ''; fm.dataset.vonFrei = ''; if (!fm.wann.value) fm.uhr.value = ''; massnahmeZeigen(fm); }
  else if (a === 'massnahmeki') {
    const fm = el.closest('form'), info = el.nextElementSibling; el.disabled = true; info.textContent = '✨ schreibt …';
    setTimeout(() => { if (!el.isConnected) return; const n = (Number(fm.dataset.variante) + 1) % 3; fm.dataset.variante = n; delete fm.text.dataset.hand; fm.text.value = massnahmeText(fm, n); wachse(fm.text); el.disabled = false; el.textContent = '✨ Anderer Vorschlag'; info.textContent = 'Vorschlag: ' + KI.toeneMassnahme[n] + '. Simuliert, bitte prüfen.'; }, 700);
  }
  else if (a === 'massnahmefertig') { const m = DB.meldung(el.dataset.id), x = (m.massnahmen || []).find(y => y.id === v); if (x) { x.erledigt = DB.jetzt(); DB.eintrag(m, alsHm(), 'hm', `🧰 Maßnahme erledigt: ${x.wer}${x.was ? ' · ' + x.was : ''}.`); sichern(); zeichne(); toast('Maßnahme erledigt'); } }
  else if (a === 'hvbuendeln') { S.rueck = v; S.auswahl = new Set([v]); S.filter = 'offen'; S.suche = ''; gehe('alle'); toast('Weitere Meldungen anhaken, dann „Gemeinsam an die HV melden“'); }
  else if (a === 'plus') { const mn = el.parentElement.querySelector('.plus-menue'); mn.hidden = !mn.hidden; el.setAttribute('aria-expanded', !mn.hidden); el.classList.toggle('on', !mn.hidden); }
  else if (a === 'plusgeh') {
    const li = el.closest('.plus-li'); li.querySelector('.plus-menue').hidden = true; li.querySelector('.plus').classList.remove('on');
    if (v === 'massnahme') return oeffneMassnahme(el.dataset.id);
    if (v === 'zusammen') return oeffneZus(el.dataset.id);
    if (v === 'datei') return $('[data-c=anhangneu]').click();
    if (v === 'fertig') { const m = DB.meldung(el.dataset.id); if (setzeStand(m, 'erledigt')) { sichern(); zeichne(); toast('Als abgeschlossen markiert'); } return; }
    const ziel = $('#' + v); if (!ziel) return;
    if (ziel.tagName === 'DETAILS') ziel.open = true;
    ziel.scrollIntoView({ block: 'center', behavior: 'smooth' }); ziel.classList.add('blink'); setTimeout(() => ziel.classList.remove('blink'), 1400);
    const feld = ziel.querySelector('textarea, input[type=text]'); if (feld) setTimeout(() => feld.focus({ preventScroll: true }), 350);
  }
  else if (a === 'standsetze') { $('#standmenue').remove(); const m = DB.meldung(v); if (setzeStand(m, el.dataset.s)) { sichern(); zeichne(); toast(`${m.id}: ${STATUS[m.status]}`); } }
  else if (a === 'sortiere') { S.sort = v; merkeUi(); zeichneMappe(); }
  else if (a === 'wahlweg') { S.rueck = null; S.auswahl.clear(); markiereAuswahl(); zeichneNav(); }
  else if (a === 'wahlhv') { S.entwurf = baueEntwurf([...S.auswahl]); gehe('hvmelden'); }
  else if (a === 'wahlcsv') exportiereCsv([...S.auswahl].map(id => DB.meldung(id)).filter(Boolean), 'Auswahl');
  else if (a === 'sammelnachricht') {
    const ml = [...S.auswahl].map(id => DB.meldung(id)).filter(Boolean), namen = [...new Set(ml.map(m => DB.melder(m).name))];
    $('#sammel-info').textContent = `Geht einzeln an ${namen.slice(0, 6).join(', ')}${namen.length > 6 ? ` und ${namen.length - 6} weitere` : ''}, jeweils zur eigenen Meldung. „{Vorname}“, „{Ticket}“ und „{Titel}“ werden je Meldung eingesetzt.`;
    $('#sammel textarea').value = `Hallo {Vorname},\n\nzu Deiner Meldung {Ticket} („{Titel}“):\n\n\n\nLiebe Grüße\n${DB.vorname(ich())} (Hausmeisterei)`;
    $('#sammel').showModal(); wachseAlle(true);
  }
  else if (a === 'sammelzu') $('#sammel').close();
  else if (a === 'filter') { S.filter = v; S.suche = ''; zeichne(); }
  else if (a === 'gruppe') { S.gruppe = v; merkeUi(); zeichneMappe(); }
  else if (a === 'csv') exportiereCsv(S.sichtbar || [], 'Meldungen')
  else if (a === 'drucken') window.print();
  else if (a === 'gewerkmail') { ev.preventDefault(); S.rueck = S.ansicht === 'meldung' ? S.meldungId : null; S.entwurf = baueGewerkEntwurf(v); gehe('hvmelden'); }
  else if (a === 'diktat') diktiere(el);
  else if (a === 'dok') oeffneDok(v);
  else if (a === 'dokzu') { const z = S.zurueck || { ansicht: S.modus === 'hm' ? 'alle' : 'meine' }; S.zurueck = null; gehe(z.ansicht, z.meldungId); }
  else if (a === 'bild') { const b = DB.anhang(v) || (S.entwurf && S.entwurf.extra.find(x => x.id === v)) || S.neuDateien.find(x => x.id === v) || (S.hvExtra || []).find(x => x.id === v); if (b) { $('#lightbox img').src = b.daten; $('#lightbox figcaption').textContent = b.name; $('#lightbox').showModal(); } }
  else if (a === 'bildzu') $('#lightbox').close();
  else if (a === 'neudateiweg') { S.neuDateien = S.neuDateien.filter(x => x.id !== v); $('#dateiliste').innerHTML = neuDateienHtml(); }
  else if (a === 'kopiere') kopiere(v);
  else if (a === 'altbestand') { const n = DB.altbestandEinlesen(); zeichne(); toast(n + ' Meldungen aus der Mängelliste angelegt'); }
  else if (a === 'ortwahl') { const k = el.closest('.kombi'); k.querySelector('input').value = v; k.querySelector('.kombi-liste').hidden = true; }
  else if (a === 'hinweiszu') $('#hinweis').close();
  else if (a === 'vorschlag') {
    const zeile = el.closest('.ki'), ta = el.closest('form').querySelector('textarea[name=text]'), info = zeile.querySelector('.hint'), art = el.dataset.art;
    if (ta._eigen === undefined) ta._eigen = ta.value;
    const meldungen = art === 'hv-sammel' ? S.entwurf.ids.map(id => DB.meldung(id)).sort((x, y) => x.dringlichkeit - y.dringlichkeit) : [DB.meldung(v)];
    el.disabled = true; info.textContent = '✨ schreibt …';
    KI.vorschlag({ art, meldungen, nachfassen: art === 'hv-sammel' && S.entwurf.nachfassen, absender: ich().name, variante: el._n || 0 }).then(e => {
      if (!el.isConnected) return;
      el._n = (el._n || 0) + 1; ta.value = e.text; wachse(ta); el.disabled = false; el.textContent = '✨ Anderer Vorschlag';
      info.textContent = `Vorschlag: ${e.ton}. Simuliert, bitte vor dem Senden prüfen.`;
      zeile.querySelector('[data-a=vorschlagweg]').hidden = false;
    });
  }
  else if (a === 'vorschlagweg') {
    const zeile = el.closest('.ki'), ta = el.closest('form').querySelector('textarea[name=text]');
    ta.value = ta._eigen; wachse(ta); el.hidden = true; zeile.querySelector('.hint').textContent = 'Simuliert, noch kein echtes Sprachmodell';
  }
  else if (a === 'anhwahl') {
    const m = DB.meldung(v);
    $('#anhwahl-liste').innerHTML = m.anhaenge.map(x => `<label class="wahlbild"><input type="checkbox" value="${x.id}" ${S.hvAnh.has(x.id) ? 'checked' : ''}>${istBild(x) ? `<img src="${x.daten}" alt="">` : '<span class="thumb file">📄</span>'}<span>${esc(x.name)}</span></label>`).join('');
    $('#anhangwahl').dataset.id = v; $('#anhangwahl').showModal();
  }
  else if (a === 'anhwahlzu') $('#anhangwahl').close();
  else if (a === 'anhwahlok') {
    S.hvAnh = new Set([...document.querySelectorAll('#anhwahl-liste input:checked')].map(x => x.value));
    $('#anhangwahl').close(); zeigeAnhInfo(DB.meldung($('#anhangwahl').dataset.id));
  }
  else if (a === 'zeit') { DB.zeitVor(7); zeichne(); toast('Eine Woche später: ' + datum(DB.jetzt())); }
  else if (a === 'reset') { DB.zuruecksetzen(); S.auswahl.clear(); S.entwurf = null; S.filter = 'offen'; gehe(S.modus === 'hm' ? 'alle' : 'meine'); toast('Beispieldaten zurückgesetzt'); }
  else if (a === 'hvantwort') {
    const m = DB.d.meldungen.find(x => x.status === 'gemeldet' && !x.hvNr) || DB.d.meldungen.find(x => x.status === 'gemeldet');
    if (!m) return toast('Es gibt keine gemeldete Meldung');
    const nr = 'HV-' + (48000 + Math.floor(Math.random() * 999));
    DB.d.hvPost.push({ id: 'm' + DB.jetzt(), von: DB.d.einstellungen.hvEmail, betreff: 'AW: Schadensmeldung Treibhaus Donaufeld: ' + m.id, zeit: DB.jetzt(), verarbeitet: false,
      text: `Sehr geehrte Hausmeisterei,\n\nZu ${m.id}: Wir haben eine Fachfirma beauftragt, sie meldet sich wegen eines Termins. Unsere Vorgangsnummer: ${m.hvNr || nr}\n\nMit freundlichen Grüßen\nIhre Hausverwaltung` });
    sichern(); zeichne(); toast('Neue Email der Hausverwaltung im Posteingang');
  }
  else if (a === 'allewaehlen') { DB.d.meldungen.filter(m => m.status === 'neu').forEach(m => S.auswahl.add(m.id)); zeichne(); }
  else if (a === 'entwurf') { S.entwurf = baueEntwurf([...S.auswahl]); zeichne(); }
  else if (a === 'entwurfzu') { const g = S.entwurf && S.entwurf.gewerk; S.entwurf = null; g ? gehe('gewerke') : zeichne(); }
  else if (a === 'nachfassen') { S.entwurf = baueEntwurf([v], true); gehe('hvmelden'); }
  else if (a === 'nachfassenalle') { S.entwurf = baueEntwurf(DB.faelligeHvErinnerungen().map(m => m.id), true); gehe('hvmelden'); }
  else if (a === 'spaeter' || a === 'pause') {
    const m = DB.meldung(v);
    if (a === 'pause') { m.hvErinnerungPause = true; DB.eintrag(m, alsHm(), 'system', 'Erinnerung pausiert.'); }
    else { const tage = Number(el.closest('.spaeter').querySelector('input').value); m.letzteHvAktion = DB.jetzt() - (m.hvErinnerungTage - tage) * TAG; DB.eintrag(m, alsHm(), 'system', `Erinnerung verschoben: wieder ${$('.spaeter output') ? el.closest('.spaeter').querySelector('output').textContent : ''}.`); }
    sichern(); zeichne();
  }
  else if (a === 'uebernehmen') {
    const mail = DB.d.hvPost.find(x => x.id === v);
    const dok = DB.neuesDokument({ art: 'email', zeit: mail.zeit, von: mail.von, an: DB.d.einstellungen.absender, betreff: mail.betreff, text: mail.text });
    for (const t of analysiere(mail)) {
      const m = DB.meldung(t.id);
      if (t.hvNr) m.hvNr = t.hvNr;
      if (m.status === 'neu') m.status = 'gemeldet';
      m.letzteHvAktion = DB.jetzt();
      m.verlauf.push({ zeit: mail.zeit, wer: 'Hausverwaltung', art: 'hv', text: t.info + (t.hvNr ? `\nVorgangsnummer der HV: ${t.hvNr}` : ''), dok });
      DB.eintrag(m, alsHm(), 'system', 'Antwort der Hausverwaltung in den Bearbeitungsstand übernommen.');
    }
    mail.verarbeitet = true; sichern(); zeichne(); toast('In die Meldungen übernommen');
  }
});
document.addEventListener('input', ev => {
  const z = ev.target;
  if (z.tagName === 'TEXTAREA') wachse(z);
  if (z.form && z.form.id === 'zus-form') { if (z.name === 'adressen') zusZeigen(z.form); return; }
  if (z.form && z.form.id === 'massnahme-form') {
    const fm = z.form;
    if (z.name === 'text') { z.dataset.hand = '1'; return; }
    if (z.name === 'frei') { const iso = liesDatum(z.value); if (iso) fm.wann.value = iso; else if (fm.dataset.vonFrei) fm.wann.value = ''; fm.dataset.vonFrei = iso ? '1' : ''; }
    massnahmeZeigen(fm); return;
  }
  if (z.matches('[data-kombi]')) return zeigeOrte(z);
  if (z.matches('[data-regler]')) { z.nextElementSibling.textContent = 'nach ' + tageText(Number(z.value)); return; }
  if (z.name === 'tuer' && z.closest('[data-f=neu]')) { z.dataset.hand = z.value ? '1' : ''; return; }
  if (z.name === 'name' && z.closest('[data-f=neu]')) { const t = z.form.tuer; if (!t.dataset.hand) t.value = DB.tuerZuName(z.value); return; }
  if (ev.target.id !== 'suche') return;
  S.suche = ev.target.value; zeichneMappe();
  document.querySelectorAll('.kachel').forEach(k => k.classList.toggle('on', !S.suche && k.dataset.v === S.filter));
});
document.addEventListener('focusin', ev => { if (ev.target.matches('[data-kombi]')) zeigeOrte(ev.target); });
document.addEventListener('focusout', ev => { if (ev.target.matches('[data-kombi]')) ev.target.parentElement.querySelector('.kombi-liste').hidden = true; });
document.addEventListener('mousedown', ev => { if (ev.target.closest('.kombi-liste')) ev.preventDefault(); else if (ev.target.matches('[data-kombi]') && document.activeElement === ev.target) zeigeOrte(ev.target); });
document.addEventListener('keydown', ev => {
  if (ev.key === 'Enter' && ev.target.matches('[data-c=anfrei]')) { ev.preventDefault(); anDazu(ev.target.closest('.anfeld'), ev.target.value); ev.target.value = ''; return; }
  if (ev.key === 'Escape' && ev.target.matches('[data-kombi]')) ev.target.parentElement.querySelector('.kombi-liste').hidden = true; if (ev.key === 'Enter' && ev.target.matches('.ticket')) ev.target.click(); });

document.addEventListener('change', async ev => {
  const el = ev.target.closest('[data-c]');
  if (ev.target.form && ev.target.form.id === 'massnahme-form') {
    const fm = ev.target.form, z = ev.target;
    if (z.dataset.c === 'mwerandere' && z.value) { fm.wer.value = [...new Set([...idListe(fm.wer.value), z.value])].join(','); z.value = ''; }
    if (z.dataset.c === 'mempfwahl' && z.value) { fm.empf.value = [...new Set([...idListe(fm.empf.value), z.value])].join(','); z.hidden = true; }
    if (z.name !== 'text') massnahmeZeigen(fm); return;
  }
  if (ev.target.form && ev.target.form.id === 'zus-form') { const fm = ev.target.form, z = ev.target; if (z.dataset.c === 'zempfwahl' && z.value) { fm.empf.value = [...new Set([...idListe(fm.empf.value), z.value])].join(','); z.hidden = true; zusZeigen(fm); } return; }
  const hmTage = ev.target.closest('[data-hmtage]');
  if (hmTage && ev.target.type === 'range') { const m = DB.meldung(hmTage.dataset.hmtage); m.hvErinnerungTage = Number(ev.target.value); sichern(); zeichneNav(); toast('Erinnerung: nach ' + tageText(m.hvErinnerungTage)); return; }
  if (!el) {
    if (ev.target.name === 'dateien' && $('#dateiliste')) {
      for (const a of await liesDateien(ev.target.files)) { if (!a.daten) { toast(`„${a.name}“ ist für den Prototyp zu groß`); continue; } S.neuDateien.push(a); }
      ev.target.value = ''; $('#dateiliste').innerHTML = neuDateienHtml();
    }
    return;
  }
  const c = el.dataset.c;
  if (c === 'person') { S.personId = el.value; S.auswahl.clear(); S.entwurf = null; if (!ich().hausmeisterei) S.modus = 'mieter'; merkeUi(); gehe(S.modus === 'hm' ? 'alle' : 'meine'); }
  else if (c === 'anperson') { if (el.value) { anDazu(el.closest('.anfeld'), el.value); el.value = ''; } }
  else if (c === 'anfrei') { if (el.value.trim()) { anDazu(el.closest('.anfeld'), el.value); el.value = ''; } }
  else if (c === 'hvextradatei') {
    for (const x of await liesDateien(el.files)) { if (!x.daten) { toast(`„${x.name}“ ist für den Prototyp zu groß`); continue; } S.hvExtra.push(x); }
    el.value = ''; zeigeHvExtra();
  }
  else if (c === 'hmgewerk') { const m = DB.meldung(el.dataset.id); if (m.gewerk !== el.value) { DB.eintrag(m, alsHm(), 'hm', `Gewerk geändert: ${m.gewerk || '–'} → ${el.value}.`); m.gewerk = el.value; sichern(); zeichne(); toast('Gewerk: ' + el.value); } }
  else if (c === 'hmhvnr') { const m = DB.meldung(el.dataset.id), neu = el.value.trim(); if (m.hvNr !== neu) { m.hvNr = neu; DB.eintrag(m, alsHm(), 'hm', neu ? `Nummer der Hausverwaltung eingetragen: ${neu}.` : 'Nummer der Hausverwaltung entfernt.'); sichern(); zeichne(); toast('Gespeichert'); } }
  else if (c === 'hmpause') { const m = DB.meldung(el.dataset.id); m.hvErinnerungPause = el.checked; DB.eintrag(m, alsHm(), 'system', el.checked ? 'Erinnerung pausiert.' : 'Erinnerung wieder aktiv.'); sichern(); zeichneNav(); toast(el.checked ? 'Erinnerung pausiert' : 'Erinnerung aktiv'); }
  else if (c === 'empfaenger') {
    const m = DB.meldung(el.dataset.id), tm = DB.raumteam(m.ort), rt = tm && DB.teamPerson(tm.id), ta = el.form.text;
    const name = el.value === 'rt' ? DB.vorname(rt) : el.value === 'beide' ? DB.vorname(DB.melder(m)) + ' und ' + DB.vorname(rt) : DB.vorname(DB.melder(m));
    ta.value = ta.value.replace(/^Hallo [^,\n]*,/, 'Hallo ' + name + ',');
  }
  else if (c === 'sort') { S.sort = el.value; merkeUi(); zeichne(); }
  else if (c === 'team') {
    const s = DB.teamStand(el.dataset.id), feld = el.dataset.feld;
    s[feld] = feld === 'ersatzAktiv' ? el.checked : el.value;
    if (!s.ersatzId) s.ersatzAktiv = false;
    sichern(); zeichne(); toast('Gespeichert');
  }
  else if (c === 'hvalle') { const m = DB.meldung(el.dataset.id); S.hvAnh = new Set(el.checked ? m.anhaenge.map(x => x.id) : []); zeigeAnhInfo(m); }
  else if (c === 'auswahl') { el.checked ? S.auswahl.add(el.value) : S.auswahl.delete(el.value); if (S.ansicht === 'alle') { markiereAuswahl(); zeichneNav(); } else zeichne(); }
  else if (c === 'gruppenwahl') { for (const id of el.dataset.ids.split(',')) el.checked ? S.auswahl.add(id) : S.auswahl.delete(id); markiereAuswahl(); zeichneNav(); }
  else if (c === 'ruhean' || c === 'ruhevon' || c === 'ruhebis') {
    const p = ich(), r = p.nachtruhe = p.nachtruhe || { an: false, von: 22, bis: 7 };
    if (c === 'ruhean') r.an = el.checked; else r[c === 'ruhevon' ? 'von' : 'bis'] = Number(el.value);
    sichern(); zeichneNav(); toast(r.an ? `Nachtruhe ${String(r.von).padStart(2, '0')}–${String(r.bis).padStart(2, '0')} Uhr` : 'Nachtruhe aus: Push kommt immer sofort');
  }
  else if (c === 'altaktiv') { const m = DB.meldung(el.dataset.id); m.altKontakt.aktiv = el.checked; DB.eintrag(m, alsHm(), 'hm', `Alternative Kontaktperson ${m.altKontakt.name} ${el.checked ? 'wieder aktiv' : 'deaktiviert'}.`); sichern(); zeichne(); }
  else if (c === 'wahlstand' || c === 'wahlprio' || c === 'wahlgewerk' || c === 'wahlgw') {
    if (!el.value) return;
    const ml = [...S.auswahl].map(id => DB.meldung(id)).filter(Boolean); let n = 0;
    for (const m of ml) {
      if (c === 'wahlstand') n += setzeStand(m, el.value) ? 1 : 0;
      else if (c === 'wahlprio') { const alt = m.dringlichkeit, neu = Number(el.value); if (alt !== neu) { DB.setzePrio(m, neu, alsHm()); DB.eintrag(m, alsHm(), 'hm', `Dringlichkeit geändert: ${DRINGLICHKEIT[alt].kurz} → ${DRINGLICHKEIT[neu].kurz}.`); n++; } }
      else if (c === 'wahlgw') { const neu = el.value === 'ja'; if (!!m.gewaehrleistung !== neu) { m.gewaehrleistung = neu; DB.eintrag(m, alsHm(), 'hm', neu ? 'Als Gewährleistung GU markiert.' : 'Markierung Gewährleistung GU entfernt.'); n++; } }
      else if (m.gewerk !== el.value) { DB.eintrag(m, alsHm(), 'hm', `Gewerk geändert: ${m.gewerk || '–'} → ${el.value}.`); m.gewerk = el.value; n++; }
    }
    sichern(); zeichne(); toast(n ? `${mz(n, 'Meldung', 'Meldungen')} geändert` : 'Nichts zu ändern');
  }
  else if (c === 'entwurfanhang') S.entwurf.haken[el.value] = el.checked;
  else if (c === 'entwurfdatei') {
    merkeEntwurfFelder();
    for (const a of await liesDateien(el.files)) { if (!a.daten) { toast(`„${a.name}“ ist für den Prototyp zu groß`); continue; } S.entwurf.extra.push(a); S.entwurf.haken[a.id] = true; }
    zeichne();
  }
  else if (c === 'anhangneu') {
    const m = DB.meldung(el.dataset.id), neu = await liesDateien(el.files); if (!neu.length) return;
    m.anhaenge.push(...neu);
    DB.eintrag(m, S.modus === 'hm' ? alsHm() : ich().name, S.modus === 'hm' ? 'hm' : 'mieter', `${mz(neu.length, 'Datei', 'Dateien')} hinzugefügt: ${neu.map(a => a.name).join(', ')}`);
    sichern(); zeichne(); toast(mz(neu.length, 'Datei', 'Dateien') + ' hinzugefügt');
  }
});

document.addEventListener('submit', async ev => {
  ev.preventDefault();
  const form = ev.target, art = form.dataset.f, fd = new FormData(form), f = Object.fromEntries(fd), m = form.dataset.id && DB.meldung(form.dataset.id), p = ich();
  const antwort = ev.submitter && ev.submitter.value;
  if (art === 'zus') {
    const x = DB.meldung(form.dataset.id), leute = idListe(f.empf).map(id => DB.person(id)).filter(Boolean), adressen = f.adressen.split(/[,;\s]+/).filter(a => a.includes('@'));
    if (!leute.length && !adressen.length) return toast('Bitte mindestens eine Person oder Adresse angeben');
    const hm = S.modus === 'hm', von = hm ? alsHm() : p.name, matrix = f.kanal === 'matrix'; f.text = zusText(form);
    const doks = [...leute.map(l => DB.neuesDokument({ art: matrix ? 'nachricht' : 'email', von, an: matrix ? l.name : (l.email || l.name), betreff: f.betreff, text: f.text })),
      ...adressen.map(a => DB.neuesDokument({ art: 'email', von: hm ? DB.d.einstellungen.absender : von, an: a, betreff: f.betreff, text: f.text }))];
    DB.eintrag(x, von, hm ? 'hm' : 'mieter', `✨ Zusammenfassung weitergeleitet${leute.length ? ` per ${matrix ? 'Matrix' : 'Email'} an ${DB.reihe(leute.map(l => l.name))}` : ''}${adressen.length ? `${leute.length ? ' und' : ''} per Email an ${DB.reihe(adressen)}` : ''}.`, doks[0]);
    $('#zus').close(); sichern(); zeichne(); toast(`Zusammenfassung an ${mz(doks.length, 'Person', 'Personen')} weitergeleitet (im Prototyp nur gespeichert)`); return;
  }
  if (art === 'infovorschlag') {
    const l = S.info || []; let n = 0;
    for (const i of fd.getAll('wer').map(Number)) {
      const x = l[i]; if (!x) continue;
      const text = f.text.split('{Vorname}').join(DB.vorname(x.p)).split('{Ticket}').join(x.m.id).split('{Titel}').join(x.m.titel)
        .split('{Telefonsatz}').join(x.tel ? '\n\nWir melden Deine Telefonnummer zwecks Kontaktaufnahme an die Hausverwaltung weiter.' : '');
      DB.eintrag(x.m, alsHm(), 'hm', `Nachricht an ${DB.vorname(x.p)} gesendet (Info: an die Hausverwaltung weitergegeben).`, DB.neuesDokument({ art: 'nachricht', von: alsHm(), an: x.p.name, betreff: `Meldung ${x.m.id} an die Hausverwaltung weitergegeben`, text }));
      n++;
    }
    $('#infovorschlag').close(); S.info = null; sichern(); zeichne(); toast(n ? `${mz(n, 'Nachricht', 'Nachrichten')} gesendet (im Prototyp nur gespeichert)` : 'Keine Nachricht gesendet'); return;
  }
  if (art === 'sammel') {
    const ml = [...S.auswahl].map(id => DB.meldung(id)).filter(Boolean);
    for (const x of ml) {
      for (const empf of [DB.melder(x), ...(x.zusatzIds || []).map(id => DB.person(id)).filter(Boolean)]) {
        const text = f.text.split('{Vorname}').join(DB.vorname(empf)).split('{Ticket}').join(x.id).split('{Titel}').join(x.titel);
        DB.eintrag(x, alsHm(), 'hm', `Nachricht an ${DB.vorname(empf)} gesendet (per ${versandWege(x).join(' und ')}).`, DB.neuesDokument({ art: 'nachricht', von: alsHm(), an: empf.name, betreff: 'Nachricht zu ' + x.id + ': ' + x.titel, text }));
      }
    }
    $('#sammel').close(); sichern(); zeichne(); toast(`${mz(ml.length, 'Nachricht', 'Nachrichten')} gesendet (im Prototyp nur gespeichert)`); return;
  }
  if (art === 'neu' || art === 'bearbeiten') {
    f.kontakt = fd.getAll('kontakt'); f.zusatz = [...new Set(fd.getAll('zusatz').filter(Boolean))];
    if (!f.kontakt.length) return toast('Bitte mindestens einen Kontaktweg auswählen');
  }
  if (art === 'neu') { const neu = DB.neueMeldung(p, f, S.neuDateien);
    const leute = neu.zusatzIds.map(id => DB.person(id)).filter(Boolean);
    if (leute.length) DB.eintrag(neu, 'Meldesystem', 'system', `${DB.reihe(leute.map(x => x.name))} als zusätzliche Kontaktperson informiert (per Matrix).`, DB.neuesDokument({ art: 'nachricht', von: 'Meldesystem', an: leute.map(x => x.name).join(', '), betreff: 'Neue Meldung ' + neu.id,
      text: `Hallo,\n\n${p.name} hat eine Meldung erstellt und Dich als zusätzliche Kontaktperson angegeben:\n\n${neu.id}: ${neu.titel}\nOrt: ${neu.ort}\n\nDu bekommst alle weiteren Nachrichten dazu und siehst die Meldung unter „Meine Meldungen“.\n\nLiebe Grüße\nDeine Hausmeisterei` }));
    if (neu.dringlichkeit === 1) DB.pushDringend(neu); S.neuDateien = []; sichern(); gehe('meldung', neu.id);
    $('#hinweis-titel').textContent = 'Meldung angekommen';
    $('#hinweis-text').innerHTML = `Deine Meldung <strong>${neu.id}</strong> ist bei den HausmeisterInnen angekommen. Sie kümmern sich darum und geben sie bei Bedarf an die Hausverwaltung weiter.<br><br>Den Stand siehst Du jederzeit unter „Meine Meldungen“.`;
    $('#hinweis').showModal(); return; }
  if (art === 'bearbeiten') {
    if (!DB.bearbeitbar(m)) { zeichne(); return toast('Schon an die Hausverwaltung gemeldet, Bearbeiten ist nicht mehr möglich'); }
    const vorher = [['Titel', m.titel, f.titel], ['Beschreibung', m.beschreibung, f.beschreibung], ['Ort', m.ort, f.ort]].filter(([, a, b]) => String(a).trim() !== String(b).trim()).map(([n, a]) => `${n} vorher: ${a}`);
    const warDringend = m.dringlichkeit === 1;
    Object.assign(m, { titel: f.titel, beschreibung: f.beschreibung, ort: f.ort, dringlichkeit: m.prioGesperrt || !f.dringlichkeit ? m.dringlichkeit : Number(f.dringlichkeit), kontakt: f.kontakt, zusatzIds: f.zusatz });
    DB.eintrag(m, p.name, 'mieter', 'Meldung bearbeitet.' + (vorher.length ? '\n' + vorher.join('\n') : '')); toast('Änderungen gespeichert');
    if (m.dringlichkeit === 1 && !warDringend) DB.pushDringend(m);
  } else if (art === 'erledigt' || (art === 'abfrage' && antwort === 'ja')) {
    DB.abschliessenDurchMelder(m, p, f.notiz);
    DB.eintrag(m, p.name, 'mieter', 'Als abgeschlossen markiert.' + (f.notiz ? '\n' + f.notiz : '')); DB.hvAbschlussMelden(m); toast('Als abgeschlossen markiert');
  } else if (art === 'abfrage') {
    m.abfrageTage = Number(f.tage); m.naechsteAbfrage = DB.jetzt() + m.abfrageTage * TAG;
    DB.eintrag(m, p.name, 'mieter', `Nachfrage beantwortet: noch offen. Nächste Nachfrage in ${m.abfrageTage / 7} Wochen.` + (f.notiz ? '\n' + f.notiz : '')); toast('Danke, wir fragen wieder nach');
  } else if (art === 'wiederauf') {
    m.status = m.letzteHvAktion ? 'gemeldet' : 'neu'; m.naechsteAbfrage = DB.jetzt() + m.abfrageTage * TAG; m.abschluss = null;
    DB.eintrag(m, p.name, 'mieter', 'Meldung wieder geöffnet.\n' + f.notiz); toast('Meldung wieder geöffnet');
  } else if (art === 'nachricht') {
    const an = form.dataset.an, empf = DB.melder(m);
    if (an === 'hm') { DB.eintrag(m, p.name, 'mieter', 'Notiz an die Hausmeisterei:\n' + f.text.trim()); sichern(); zeichne(); return toast('Notiz an die Hausmeisterei gesendet'); }
    else if (an === 'mieter') {
      const tm = DB.raumteam(m.ort), rt = tm && DB.teamPerson(tm.id), ziele = f.empf === 'rt' ? [rt] : f.empf === 'beide' ? [empf, rt] : [empf];
      const extra = f.empf === 'rt' ? [] : (m.zusatzIds || []).map(id => DB.person(id)).filter(Boolean);
      for (const z of [...ziele.filter(Boolean), ...extra]) DB.eintrag(m, alsHm(), 'hm', `Nachricht an ${DB.vorname(z)} gesendet${z === empf ? ` (per ${versandWege(m).join(' und ')})` : extra.includes(z) ? ' (zusätzliche Kontaktperson)' : ` (Ansprechpartner ${tm.id})`}.`, DB.neuesDokument({ art: 'nachricht', von: alsHm(), an: z.name, betreff: 'Nachricht zu ' + m.id + ': ' + m.titel, text: f.text }));
    }
    else {
      const anh = [...S.hvAnh, ...S.hvExtra.map(x => x.id)], mehr = (f.weitereAn || '').split('|').filter(Boolean), erst = !DB.hvNachrichtRaus(m);
      (DB.d.extraAnhaenge = DB.d.extraAnhaenge || []).push(...S.hvExtra);
      DB.eintrag(m, alsHm(), 'hm', `Email an die Hausverwaltung gesendet${mehr.length ? ', außerdem an ' + DB.reihe(mehr) : ''}${anh.length ? `, ${mz(anh.length, 'Anhang', 'Anhänge')}` : ''}.`, DB.neuesDokument({ art: 'email', von: DB.d.einstellungen.absender, an: alleAn(f), betreff: f.betreff, text: f.text, anhaenge: anh }));
      m.letzteHvAktion = DB.jetzt(); if (m.status === 'neu') m.status = 'gemeldet';
      if (erst) setTimeout(() => zeigeInfoVorschlag([m.id], '<strong>Erstmeldung an die Hausverwaltung gesendet.</strong>'), 0);
    }
    toast('Gesendet (im Prototyp nur gespeichert)');
  } else if (art === 'beschreibung') {
    const neu = f.text.trim(); if (neu === m.beschreibung.trim()) { zeichne(); return; }
    DB.eintrag(m, alsHm(), 'hm', `Beschreibung geändert.\nVorher: ${m.beschreibung}`); m.beschreibung = neu; toast('Beschreibung gespeichert');
  } else if (art === 'weitere') {
    const an = f.an.trim(), person = DB.d.personen.find(x => x.name.toLowerCase() === an.toLowerCase());
    const weg = person ? 'Matrix' : an.startsWith('@') ? 'Matrix' : an.includes('@') ? 'Email' : 'Nachricht', tage = Number(f.tage) || 7;
    const dok = DB.neuesDokument({ art: weg === 'Email' ? 'email' : 'nachricht', von: weg === 'Email' ? DB.d.einstellungen.absender : alsHm(), an: person ? person.name : an, betreff: f.betreff, text: f.text });
    const alt = (m.weitere || []).find(x => !x.erledigt && x.an.toLowerCase() === (person ? person.name : an).toLowerCase());
    if (alt) Object.assign(alt, { zeit: DB.jetzt(), tage, erinnern: !!f.erinnern });
    else (m.weitere = m.weitere || []).push({ id: 'w' + DB.jetzt(), an: person ? person.name : an, zeit: DB.jetzt(), tage, erinnern: !!f.erinnern, erledigt: null });
    DB.eintrag(m, alsHm(), 'hm', `Nachricht an ${person ? person.name : an} gesendet (per ${weg}).${f.erinnern ? ` Erinnerung, falls bis in ${tageText(tage)} keine Antwort kommt.` : ''}`, dok); toast('Gesendet (im Prototyp nur gespeichert)');
  } else if (art === 'altkontakt') {
    const name = f.name.trim(), person = DB.d.personen.find(x => x.name.toLowerCase() === name.toLowerCase()), tel = f.tel.trim() || (person && person.tel) || '';
    m.altKontakt = { name: person ? person.name : name, personId: person ? person.id : '', tel, aktiv: true };
    DB.eintrag(m, alsHm(), 'hm', `Alternative Kontaktperson für HV und Firmen: ${m.altKontakt.name}${tel ? ', Tel. ' + tel : ''}.`); toast('Alternative Kontaktperson gespeichert');
  } else if (art === 'gespraech') {
    const tm = DB.raumteam(m.ort), rt = tm && DB.teamPerson(tm.id), hv = f.art === 'Hausverwaltung', name = f.partner.trim(), tel = f.tel.trim();
    const mit = f.art === 'melder' ? DB.melder(m).name : f.art === 'rt' ? `${rt.name} (Ansprechpartner ${tm.id})` : [f.art === 'Sonstige' && name ? '' : f.art, name].filter(Boolean).join(': ');
    (m.gespraeche = m.gespraeche || []).push({ zeit: DB.jetzt(), wer: ich().name, mit, tel, text: f.text });
    if (hv) { if (m.status === 'neu') m.status = 'gemeldet'; m.letzteHvAktion = DB.jetzt(); }
    if (f.hvNr.trim() && (hv || f.hvNr.trim() !== m.hvNr)) m.hvNr = f.hvNr.trim();
    const klammer = [hv ? name : '', tel ? 'Tel. ' + tel : ''].filter(Boolean).join(', ');
    DB.eintrag(m, alsHm(), hv ? 'hv' : 'hm', `📞 Gespräch mit ${hv ? 'der Hausverwaltung' : mit}${klammer ? ' (' + klammer + ')' : ''}:\n${f.text}`); toast('Gespräch eingetragen');
  } else if (art === 'massnahme') {
    const a = massnahmeAngaben(form); if (!a.leute.length) return toast('Bitte auswählen, wer es macht');
    (m.massnahmen = m.massnahmen || []).push({ id: 'ma' + DB.jetzt(), zeit: DB.jetzt(), werIds: a.leute.map(x => x.id), wer: a.wer, von: p.name, was: a.was, bis: a.bis ? a.bis.bis : null, uhr: a.bis ? a.bis.uhr : '', erledigt: null });
    const doks = a.empf.map(z => DB.neuesDokument({ art: 'nachricht', von: alsHm(), an: z.name, betreff: 'Nachricht zu ' + m.id + ': ' + m.titel, text: f.text.split('{Vorname}').join(DB.vorname(z)) }));
    DB.eintrag(m, alsHm(), 'hm', `🧰 Hausmeister machen das: ${a.wer}${a.bis ? ', bis ' + a.bisSatz : ''}.${a.was ? '\n' + a.was : ''}${a.empf.length ? '\nBenachrichtigt: ' + DB.reihe(a.empf.map(z => z.name)) + '.' : ''}`, doks[0]);
    const infos = a.andere.map(x => { const sonst = a.leute.filter(y => y.id !== x.id).map(y => y.name);
      return DB.neuesDokument({ art: 'nachricht', von: alsHm(), an: x.name, betreff: 'Aufgabe für Dich: ' + m.id,
        text: `Hallo ${DB.vorname(x)},\n\n${DB.vorname(p)} hat Dir im Meldesystem eine Aufgabe übertragen:\n\n${m.id}: ${m.titel}\nOrt: ${m.ort}${DB.istTopOrt(m.ort) ? ', Top ' + DB.melder(m).tuer : ''}${a.was ? '\nAufgabe: ' + a.was : ''}${a.bis ? '\nBis: ' + a.bisSatz : ''}${sonst.length ? '\nMit dabei: ' + DB.reihe(sonst) : ''}\n\nLiebe Grüße\n${DB.vorname(p)} (Hausmeisterei)` }); });
    if (infos.length) DB.eintrag(m, 'Meldesystem', 'system', `${DB.reihe(a.andere.map(x => x.name))} per Matrix über die übertragene Aufgabe informiert.`, infos[0]);
    $('#massnahme').close(); toast(a.andere.length ? `Maßnahme eingetragen, ${DB.reihe(a.andere.map(x => DB.vorname(x)))} ${a.andere.length > 1 ? 'sind' : 'ist'} informiert` : 'Maßnahme eingetragen');
  } else if (art === 'hvsenden') {
    const e = S.entwurf, mit = Object.keys(e.haken).filter(id => e.haken[id]);
    (DB.d.extraAnhaenge = DB.d.extraAnhaenge || []).push(...e.extra.filter(a => e.haken[a.id]));
    const dok = DB.neuesDokument({ art: 'email', von: DB.d.einstellungen.absender, an: alleAn(f), betreff: f.betreff, text: f.text, anhaenge: mit }), mehr = (f.weitereAn || '').split('|').filter(Boolean);
    for (const id of e.ids) {
      const x = DB.meldung(id);
      if (x.status === 'neu') x.status = 'gemeldet';
      x.letzteHvAktion = DB.jetzt(); x.hvErinnerungTage = Number(f.tage) || x.hvErinnerungTage; x.hvErinnerungPause = false;
      DB.eintrag(x, alsHm(), 'hm', `${e.gewerk ? `Bündelung für ${e.gewerk}` : e.nachfassen ? 'Nachfrage' : 'Meldung'} per Email an die Hausverwaltung gesendet${mehr.length ? ', außerdem an ' + DB.reihe(mehr) : ''}${mit.length ? `, ${mz(mit.length, 'Anhang', 'Anhänge')}` : ''}.`, dok);
    }
    const n = e.ids.length, rueck = S.rueck && DB.meldung(S.rueck) ? S.rueck : null, ids = e.ids.slice();
    S.entwurf = null; S.auswahl.clear(); S.rueck = null; sichern(); S.filter = 'offen';
    rueck ? gehe('meldung', rueck) : gehe('alle');
    if (!e.nachfassen && zeigeInfoVorschlag(ids, `<strong>${n > 1 ? 'Gebündelte Email' : 'Email'} für ${mz(n, 'Meldung', 'Meldungen')} an ${esc(alleAn(f))} gesendet.</strong>`)) return;
    $('#hinweis-titel').textContent = n > 1 ? 'Gebündelte Email gesendet' : 'Email gesendet';
    $('#hinweis-text').innerHTML = `Die Email für <strong>${mz(n, 'Meldung', 'Meldungen')}</strong> ist an ${esc(alleAn(f))} gegangen${mit.length ? `, mit ${mz(mit.length, 'Anhang', 'Anhängen')}` : ''}.<br><span class="hint">${ids.slice(0, 8).join(', ')}${ids.length > 8 ? ` und ${ids.length - 8} weitere` : ''}</span><br><br>Sie steht bei jeder dieser Meldungen im Verlauf.${rueck ? ' Du bist wieder bei der Meldung, von der Du gekommen bist.' : ''}<br><span class="hint">Im Prototyp wird nichts verschickt, nur gespeichert.</span>`;
    $('#hinweis').showModal(); return;
  }
  sichern(); zeichne();
});

// Beschreibung einsprechen (nur wo der Browser Spracherkennung anbietet)
function diktiere(knopf) {
  const feld = knopf.closest('.mit-mikro').querySelector('textarea');
  if (knopf._laeuft) { knopf._laeuft.stop(); return; }
  const r = new SPRACHE(); r.lang = 'de-AT'; r.interimResults = false; r.continuous = true;
  r.onresult = e => { for (let i = e.resultIndex; i < e.results.length; i++) if (e.results[i].isFinal) feld.value = (feld.value.trim() + ' ' + e.results[i][0].transcript.trim()).trim(); };
  r.onerror = e => toast(e.error === 'not-allowed' ? 'Mikrofon ist nicht freigegeben' : 'Spracheingabe nicht möglich');
  r.onend = () => { knopf._laeuft = null; knopf.textContent = '🎤 Einsprechen'; knopf.classList.remove('on'); };
  knopf._laeuft = r; knopf.textContent = '⏹ Fertig'; knopf.classList.add('on'); r.start();
}
document.addEventListener('toggle', ev => { const d = ev.target; if (d.tagName === 'DETAILS' && d.open) d.querySelectorAll('textarea').forEach(x => wachse(x, true)); if (d.matches && d.matches('#treffer details.gruppe')) d.open ? S.zu.delete(d.dataset.k) : S.zu.add(d.dataset.k); }, true);
document.addEventListener('scroll', () => { const sm = $('#standmenue'); if (sm) sm.remove(); }, true);
// Alle 20 Sekunden nachsehen, ob eine Nachricht über geänderte Dringlichkeit fällig ist
setInterval(() => {
  const n = DB.verschickePrio(Object.fromEntries([1, 2, 3].map(x => [x, DRINGLICHKEIT[x].lang])));
  if (!n) return;
  toast('Nachricht über die geänderte Dringlichkeit ist raus');
  if (!document.activeElement || !document.activeElement.matches('input, textarea, select')) zeichne();
}, 20000);

if (S.modus === 'hm') S.ansicht = 'alle';
zeichne();
