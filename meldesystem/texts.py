"""Textbausteine für Emails und Nachrichten, mit je drei Tonarten (Vorschläge zum Bearbeiten in der Oberfläche).

Die Texte werden aus Bausteinen zusammengesetzt. Ist ein Sprachmodell eingerichtet (ki.py), kann es sie auf Klick
überarbeiten; die Bausteine bleiben die Grundlage und gelten, wenn die KI nicht antwortet."""
import html
import re
from datetime import datetime

from .config import settings
from .domain import TAG, TICKET_RE, datum, jetzt, vorname

TOENE = ['sachlich und kurz', 'freundlich und ausführlich', 'mit Nachdruck']
TOENE_MASSNAHME = ['sachlich und kurz', 'freundlich und ausführlich', 'mit Bitte um Rückmeldung']


def link(tid: str) -> str:
    return f'{settings.public_url}/meldung/{tid}'


def verlinken(text: str, ts: list[dict]) -> str:
    """Erwähnungen der Meldungen als Markdown-Link auf die Meldung, für Matrix: „Meldung 2026-12-004: Titel“,
    „Meldung 2026-12-004 („Titel“)“ oder nur „Meldung 2026-12-004“ werden zu [Meldung …](Link)."""
    for t in ts:
        url = link(t['id'])
        if url in text:  # schon verlinkt
            continue
        tid, titel = re.escape(t['id']), re.escape(t.get('title') or '')
        zusatz = rf'(?: \(„{titel}“\)| „{titel}“|: {titel}(?=\n|$))?' if titel else ''
        text = re.sub(rf'(?<![\w/\[-])((?:Meldung |Ticket )?{tid}(?![\w-]){zusatz})', lambda m, url=url: f'[{m.group(1)}]({url})', text, flags=re.M)
    return text


def markdown_html(text: str) -> str:
    """Markdown-Links und Zeilenumbrüche als HTML (formatted_body für Matrix)."""
    h = html.escape(text, quote=False)
    h = re.sub(r'\[([^\]\n]+)\]\((https?://[^)\s"]+)\)', lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', h)
    return h.replace('\n', '<br>')


def satz(s: str) -> str:
    s = re.sub(r'\s+', ' ', str(s or '')).strip()
    return s if not s or s[-1] in '.!?…' else s + '.'


def ort(t: dict) -> str:
    from . import store
    return f'Wohnung Top {t["top"]}' if t['room'] == 'Wohnung' and t.get('top') else (f'{t["room"]} Top {t["top"]}' if store.ist_top_ort(t['room']) and t.get('top') else t['room'])


def gruss_hv(absender: str, v: int) -> str:
    return f'{"Vielen Dank für Ihre Unterstützung und freundliche Grüße" if v == 1 else "Freundliche Grüße"}\n{absender}\nHausmeisterei Treibhaus Donaufeld'


def letzte_hv(tid: str) -> str:
    from . import store
    e = [x for x in store.verlauf(tid) if x['kind'] == 'hv']
    if not e:
        return ''
    zeilen = [z for z in e[-1]['text'].split('\n') if not z.startswith(('Vorgangsnummer', 'Ticketnummer der Hausverwaltung'))]
    return re.sub(r'^📞 Gespräch mit der Hausverwaltung[^:]*:\s*', '', ' '.join(zeilen))


def hv_sammel(ts: list[dict], absender: str, v: int, nachfassen: bool = False) -> str:
    from . import store
    n = len(ts)

    def nr(t):
        return f'{t["id"]}{f" (Ihre Nummer: {t["hv_nr"]})" if t["hv_nr"] else ""}'

    def punkt(t, i):
        kopf = f'{f"{i + 1}. " if n > 1 else ""}{t["title"]} – {ort(t)} – Ticket {nr(t)}'
        dring = ('Die Sache ist dringend und duldet keinen Aufschub. ' if v == 2 else 'Die Sache ist dringend. ') if t['urgency'] == 1 else \
            ('Es eilt nicht, sollte aber nicht untergehen. ' if t['urgency'] == 3 and v == 1 else '')
        frage = f'Gemeldet haben wir das am {datum(t["last_hv_action"] or t["created"])}. ' if nachfassen else f'Aufgefallen am {datum(t["created"])}. '
        return f'{kopf}\n{"" if v == 0 else frage}{dring}{satz(t["description"] or t["title"])}\nAnsprechperson für Termine: {store.ansprech_text(t)}'

    einer = n == 1
    if nachfassen:
        ein = [f'zu {"folgender Meldung" if einer else f"folgenden {n} Meldungen"} fehlt uns noch eine Rückmeldung. Bitte teilen Sie uns den Stand mit.',
               f'wir möchten freundlich nachfragen, wie es um {"die folgende Meldung" if einer else f"die folgenden {n} Meldungen"} steht. Die betroffenen BewohnerInnen fragen bei uns nach, und wir würden ihnen gern eine Auskunft geben.',
               f'trotz unserer Meldung haben wir zu {"folgendem Punkt" if einer else f"folgenden {n} Punkten"} bisher keine Antwort erhalten. Wir ersuchen Sie um eine Rückmeldung bis Ende dieser Woche.'][v]
    else:
        schaden = 'folgenden Schaden' if einer else f'folgende {n} Schäden bzw. Störungen'
        ein = [f'wir melden {schaden} im Haus Treibhaus Donaufeld.',
               f'im Namen der Hausmeisterei der Baugruppe Treibhaus Donaufeld {"möchten wir Ihnen einen Schaden melden" if einer else f"möchten wir Ihnen {n} Schäden bzw. Störungen melden"}. Die Einzelheiten haben wir unten zusammengestellt.',
               f'wir melden {schaden} und ersuchen um rasche Bearbeitung.'][v]
    eilig = [t['id'] for t in ts if t['urgency'] == 1]
    if eilig and n > 1:
        ein += f' Besonders dringend {"ist" if len(eilig) == 1 else "sind"} {" und ".join(eilig)}.'
    schluss = ['Bitte nennen Sie in Ihrer Antwort unsere Ticketnummer und, falls vorhanden, Ihre Vorgangsnummer.',
               'Damit wir Ihre Antwort richtig zuordnen können, bitten wir Sie, jeweils unsere Ticketnummer anzugeben und uns Ihre Vorgangsnummer mitzuteilen. Für Rückfragen stehen wir gern zur Verfügung.',
               'Bitte bestätigen Sie den Eingang und nennen Sie uns je Ticketnummer Ihre Vorgangsnummer sowie einen voraussichtlichen Termin.'][v]
    punkte = '\n\n'.join(punkt(t, i) for i, t in enumerate(ts))
    return f'Sehr geehrte Damen und Herren,\n\n{ein}\n\n{punkte}\n\n{schluss}\n\n{gruss_hv(absender, v)}'


def hv_einzel(t: dict, absender: str, v: int) -> str:
    """Nachfrage zu einer Meldung, die die HV schon kennt."""
    from . import store
    nr = f'{t["id"]}{f" (Ihre Nummer: {t["hv_nr"]})" if t["hv_nr"] else ""}'
    hv = letzte_hv(t['id'])
    neues = [e for e in store.verlauf(t['id']) if e['kind'] == 'mieter' and e['at'] > t['created'] + 1]
    stand = f'Von der betroffenen Person haben wir zuletzt am {datum(neues[-1]["at"])} gehört: {satz(neues[-1]["text"])}' if neues else \
        f'Der Schaden besteht nach unserem Stand weiterhin: {satz(t["description"] or t["title"])}'
    bezug = f' Ihre letzte Auskunft dazu war: „{satz(hv)}“' if hv else ''
    bitte = ['Bitte teilen Sie uns den aktuellen Stand mit.',
             'Wir würden uns freuen, wenn Sie uns kurz mitteilen, wie es weitergeht und wann mit einem Termin zu rechnen ist.',
             'Da die Sache dringend ist, ersuchen wir um eine Rückmeldung bis morgen.' if t['urgency'] == 1 else 'Wir ersuchen um eine Rückmeldung bis Ende dieser Woche.'][v]
    return (f'Sehr geehrte Damen und Herren,\n\nzu unserer Meldung {nr} „{t["title"]}“ ({ort(t)}) {"möchten wir uns noch einmal melden" if v == 1 else "melden wir uns erneut"}.{bezug}'
            f'\n\n{stand}\n\nAnsprechperson für Termine: {store.ansprech_text(t)}\n\n{bitte}\n\n{gruss_hv(absender, v)}')


def hv_betreff(ts: list[dict], nachfassen: bool = False) -> str:
    if len(ts) == 1:
        t = ts[0]
        return f'{"Nachfrage: " if nachfassen else ""}{t["title"]} – {ort(t)} [{t["id"]}]'
    return f'{"Nachfrage zu" if nachfassen else "Schadensmeldung:"} {len(ts)} Meldungen Treibhaus Donaufeld [{", ".join(t["id"] for t in ts)}]'


def mieter(t: dict, absender: str, v: int) -> str:
    from . import store
    vor = store.melder(t)['vorname']
    hv = letzte_hv(t['id'])
    nr = f' (deren Nummer: {t["hv_nr"]})' if t['hv_nr'] else ''
    if t['status'] == 'neu':
        kern = [f'Deine Meldung {t["id"]} („{t["title"]}“) ist bei uns angekommen. Wir geben sie an die Hausverwaltung weiter.',
                f'danke für Deine Meldung {t["id"]} („{t["title"]}“). Wir haben sie uns angesehen und geben sie in den nächsten Tagen an die Hausverwaltung weiter. Sobald wir von dort etwas hören, melden wir uns bei Dir.',
                f'Deine Meldung {t["id"]} („{t["title"]}“) haben wir vorgemerkt{" und melden sie noch heute als dringend an die Hausverwaltung" if t["urgency"] == 1 else " und melden sie an die Hausverwaltung"}.'][v]
    elif t['status'] == 'gemeldet':
        kern = [f'kurzer Zwischenstand zu {t["id"]} („{t["title"]}“): Die Hausverwaltung ist informiert{nr}.{f" Letzte Auskunft: {satz(hv)}" if hv else " Eine Antwort haben wir noch nicht."}',
                f'wir wollten Dir kurz sagen, wie es um {t["id"]} („{t["title"]}“) steht. Wir haben das an die Hausverwaltung gemeldet{f", dort läuft es unter der Nummer {t["hv_nr"]}" if t["hv_nr"] else ""}.'
                f'{f" Die letzte Auskunft von dort: {satz(hv)}" if hv else " Bisher haben wir noch keine Antwort, wir fragen aber nach."} Wenn sich bei Dir etwas ändert, schreib uns gern über die Meldung.',
                f'zu {t["id"]} („{t["title"]}“): Die Hausverwaltung hat die Meldung{nr}. Wir bleiben dran und melden uns, sobald wir mehr wissen.{f" Stand von dort: {satz(hv)}" if hv else ""}'][v]
    else:
        kern = [f'die Meldung {t["id"]} („{t["title"]}“) ist abgeschlossen.',
                f'die Meldung {t["id"]} („{t["title"]}“) ist jetzt abgeschlossen. Sollte das Problem wieder auftreten, kannst Du die Meldung jederzeit wieder öffnen.',
                f'wir haben {t["id"]} („{t["title"]}“) abgeschlossen. Passt etwas nicht, öffne die Meldung bitte wieder.'][v]
    return f'Hallo {vor},\n\n{kern}\n\nLiebe Grüße\n{vorname(absender)} (Hausmeisterei)'


def massnahme(t: dict, absender: str, wer: str, bis: str, was: str, v: int) -> str:
    """{Vorname} wird beim Senden je Empfänger eingesetzt."""
    bis = f' bis {bis}' if bis else ''
    was = f' Geplant: {satz(was)}' if was else ''
    kern = [f'zur Meldung {t["id"]} („{t["title"]}“): {wer} selbst darum{bis}.{was}',
            f'gute Nachricht zur Meldung {t["id"]} („{t["title"]}“): Dafür müssen wir nicht auf die Hausverwaltung warten. {wer} selbst darum{bis}.{was} Sobald es erledigt ist, steht es in der Meldung.',
            f'zur Meldung {t["id"]} („{t["title"]}“): {wer} selbst darum{bis}.{was} Passt das für Dich? Wenn etwas dagegen spricht oder wir vorher etwas wissen sollten, schreib uns bitte kurz über die Meldung.'][v % 3]
    return f'Hallo {{Vorname}},\n\n{kern}\n\nLiebe Grüße\n{vorname(absender)} (Hausmeisterei)'


def aufgabe(t: dict, an: dict, von: dict, was: str, bis_text: str, andere: list[str]) -> str:
    from .domain import reihe
    mit = f' Zusammen mit {reihe(andere)}.' if andere else ''
    return (f'Hallo {vorname(an["name"])},\n\n{vorname(von["name"])} hat Dir die Meldung {t["id"]} („{t["title"]}“, {ort(t)}) übertragen{bis_text}.{mit}'
            f'{chr(10) * 2 + "Was zu tun ist: " + satz(was) if was else ""}\n\nAlles Weitere steht in der Meldung:\n{link(t["id"])}\n\nLiebe Grüße\nDeine Hausmeisterei')


def neu_im_bereich(t: dict, an: dict, gruppe: str, von: str) -> str:
    return (f'Hallo {vorname(an["name"])},\n\n{von} hat eine Meldung für einen Raum gemacht, um den sich {gruppe} kümmert:\n\n'
            f'{t["title"]} – {t["room"]}\n{satz(t["description"])}\n\nDu bist dafür als Ansprechperson eingetragen. Die Hausmeisterei kümmert sich um die Meldung; '
            f'den Stand siehst Du hier:\n{link(t["id"])}\n\nLiebe Grüße\nDeine Hausmeisterei')


def neu_fuer_gruppe(t: dict, gruppe: str, von: str) -> str:
    """Nachricht in den Matrix-Kanal der zuständigen Gruppe über eine neue Meldung."""
    return (f'📋 Neue Meldung in Eurem Bereich ({gruppe}): {t["id"]}\n\n{t["title"]} – {t["room"]}\n{satz(t["description"])}\n\n'
            f'Gemeldet von {von}. Die Hausmeisterei kümmert sich darum; den Stand seht Ihr hier:\n{link(t["id"])}')


def zusatz_info(t: dict, an: dict, von: str) -> str:
    return (f'Hallo {vorname(an["name"])},\n\n{von} hat eine Meldung erstellt und Dich als zusätzliche Kontaktperson angegeben:\n\n'
            f'{t["id"]}: {t["title"]}\nOrt: {ort(t)}\n\nDu bekommst alle weiteren Nachrichten dazu und siehst die Meldung unter „Meine Meldungen“:\n'
            f'{link(t["id"])}\n\nLiebe Grüße\nDeine Hausmeisterei')


def ansprech_info(t: dict, an: dict, von: str) -> str:
    """Nachricht an eine Person aus dem Haus, die die Hausmeisterei als Ansprechperson für HV und Firmen einträgt."""
    return (f'Hallo {vorname(an["name"])},\n\nwir haben Dich als Ansprechperson für diese Meldung eingetragen:\n\n'
            f'{t["id"]}: {t["title"]}\nOrt: {ort(t)}\n\nHausverwaltung und Firmen melden sich wegen Terminen bei Dir. Du bekommst alle weiteren '
            f'Nachrichten dazu und siehst die Meldung unter „Meine Meldungen“:\n{link(t["id"])}\n\nLiebe Grüße\n{vorname(von)} (Hausmeisterei)')


def info_nach_hv(absender: str) -> str:
    """Vorschlag für die Nachricht an die Betroffenen nach der Erstmeldung an die HV (Platzhalter werden je Person ersetzt)."""
    return (f'Hallo {{Vorname}},\n\ndie Meldung {{Ticket}} („{{Titel}}“) haben wir an die Hausverwaltung weitergegeben.{{Telefonsatz}}\n\n'
            f'Sobald wir mehr wissen, melden wir uns.\n\nLiebe Grüße\n{vorname(absender)} (Hausmeisterei)')


def nachfrage(t: dict, an_vorname: str) -> str:
    return (f'Hallo {an_vorname},\n\nam {datum(t["created"])} hast Du uns gemeldet: „{t["title"]}“ (Ticket {t["id"]}).\n\n'
            f'Ist das Problem inzwischen gelöst? Sag es uns hier mit einem Klick:\n{link(t["id"])}\n\nLiebe Grüße\nDeine Hausmeisterei')


def prio_geaendert(t: dict, an_vorname: str, alt: str, neu: str) -> str:
    return (f'Hallo {an_vorname},\n\ndie Hausmeisterei hat die Dringlichkeit Deiner Meldung {t["id"]} („{t["title"]}“) geändert: von „{alt}“ auf „{neu}“.\n\n'
            f'Wenn Du das anders siehst, schreib uns bitte über die Meldung:\n{link(t["id"])}\n\nLiebe Grüße\nDeine Hausmeisterei')


def abschluss_nur_melden(t: dict, an_vorname: str) -> str:
    """Kurze Nachricht beim Abschluss an Meldende, die „Gar nicht, nur melden“ gewählt haben."""
    return (f'Hallo {an_vorname},\n\nDeine Meldung {t["id"]} „{t["title"]}“ ({ort(t)}) ist erledigt, die Hausmeisterei hat sie abgeschlossen. '
            f'Danke fürs Melden!\n\nDen Verlauf siehst Du hier: {link(t["id"])}\n\nLiebe Grüße\nDeine Hausmeisterei')


def bestaetigung_email(t: dict, an_vorname: str) -> str:
    return (f'Hallo {an_vorname},\n\ndanke für Deine Meldung. Sie ist bei der Hausmeisterei angekommen und hat die Nummer {t["id"]}.\n'
            f'Du kannst einfach auf diese Email antworten, um etwas zu ergänzen.\n\nDen Stand siehst Du hier: {link(t["id"])}\n\nLiebe Grüße\nDeine Hausmeisterei')


def bestaetigung_matrix(t: dict) -> str:
    return f'Danke! Deine Meldung ist als {t["id"]} angelegt (Ort: {t["room"]}). Antworte in diesem Thread, um etwas zu ergänzen oder Fotos zu schicken. Stand: {link(t["id"])}'


# ---------- Zusammenfassung des Verlaufs ----------
_RAUS = re.compile(r'^(Sehr geehrte|Hallo|Liebe[rs]? |Guten |Ticket |Betrifft:|Ort:|Dringlichkeit:|Gemeldet am:|Ansprechperson|Kontakt:|─)')
_ENDE = re.compile(r'^(Mit freundlichen|Vielen Dank|Liebe Grüße|Freundliche Grüße|Beste Grüße|Ihre Hausverwaltung|Deine Hausmeisterei)')
_ADRESSE = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
_WEITER = re.compile(r'an die Hausverwaltung (weiter)?(geleitet|gegeben|gemeldet|geschickt|gesendet)', re.I)


def kern(text: str, n: int = 230) -> str:
    """Kern eines Email- oder Nachrichtentexts: ohne Anrede, Gruß und Verwaltungszeilen."""
    zeilen = []
    for z in (x.strip() for x in str(text or '').split('\n')):
        if not z:
            continue
        if _ENDE.match(z) or z.startswith('>') or re.match(r'^(Am .+ schrieb|On .+ wrote|-{2,}\s*Original)', z):
            break
        if not _RAUS.match(z):
            zeilen.append(re.sub(r'^📞 Gespräch mit [^:]*:\s*', '', re.sub(r'\s*((Unsere\s+)?Vorgangsnummer( der HV)?|Ticketnummer der Hausverwaltung( laut Email)?)\s*:\s*\S+\.?( \(eingetragen bleibt [^)]*\))?', '', z, flags=re.I)).strip())
    s = re.sub(r'\s+', ' ', ' '.join(x for x in zeilen if x)).strip()
    s = re.sub(r'^zu ' + TICKET_RE.pattern + r'\s*(\([^)]*\))?\s*:\s*', '', s, flags=re.I)
    s = s[:1].upper() + s[1:]
    if len(s) > n:
        k = s[:n]
        p = k.rfind('. ')
        s = k[:p + 1] if p > 80 else k.rsplit(' ', 1)[0] + ' …'
    return s


def zusammenfassung(t: dict) -> dict:
    """Quintessenz, nächster Schritt und die wichtigsten Fäden (Nachricht und Reaktion darauf)."""
    from . import store
    m = store.melder(t)
    lauf = store.verlauf(t['id'])
    offen = t['status'] != 'erledigt'
    # Altbestand aus den alten Mängellisten: meldende Person ist nur zugeordnet, das Datum oft der Importtag
    altbestand = t.get('source') == 'liste'
    datum_unbekannt = altbestand and any('Datum der ursprünglichen Meldung unbekannt' in e['text'] for e in lauf)
    durch_hm = (m.get('email') or '').lower() == settings.mail_from.lower()

    def tage(a, b=None):
        return max(0, round(((b or jetzt()) - a) / TAG))

    def nach(n):
        return 'am selben Tag' if n == 0 else 'nach 1 Tag' if n == 1 else f'nach {n} Tagen'

    def inhalt(e):
        d = store.dokument(e['document_id']) if e['document_id'] else None
        return kern(d['body']) if d and kern(d['body']) else kern(e['text'])

    def kurz(at):
        return datetime.fromtimestamp(at).strftime('%d.%m.')

    def an_die_hv(e) -> bool:
        """Nachricht an die Hausverwaltung: aus der App gesendet oder eine Email an eine ihrer Adressen,
        z. B. aus dem Postfach-Altbestand oder vom Vorstand mit der Hausmeisterei in Kopie."""
        if e['kind'] == 'hv':
            return False
        if e['kind'] == 'hm' and re.search(r'an die Hausverwaltung (gesendet|gemeldet)', e['text']):
            return True
        d = store.dokument(e['document_id']) if e['document_id'] else None
        if not d or d['kind'] != 'email' or any(store.ist_hv_adresse(a) for a in _ADRESSE.findall(d['sender'] or '')):
            return False
        return any(store.ist_hv_adresse(a) for a in _ADRESSE.findall(d['recipient'] or ''))

    an_hv = [e for e in lauf if an_die_hv(e)]
    hv_rein = [e for e in lauf if e['kind'] == 'hv']
    faeden = []
    for e in an_hv:
        r = next((x for x in hv_rein if x['at'] >= e['at']), None)
        f = {'tag': kurz(e['at']), 'titel': f'{e["who"].replace(" (Hausmeisterei)", "")} an die Hausverwaltung', 'inhalt': inhalt(e), 'art': 'raus'}
        if r:
            f['reaktion'] = {'titel': f'Hausverwaltung antwortet {nach(tage(e["at"], r["at"]))} ({kurz(r["at"])})', 'inhalt': inhalt(r)}
        elif offen:
            f['wartet'] = f'Noch keine Reaktion der Hausverwaltung, seit {tage(e["at"])} Tagen.'
        faeden.append((e['at'], f))
    for e in lauf:
        if e['text'].startswith('📞'):
            z = e['text'].split('\n')
            faeden.append((e['at'], {'tag': kurz(e['at']), 'titel': z[0].lstrip('📞 ').rstrip(':'), 'inhalt': ' '.join(z[1:]), 'art': 'tel'}))
        elif e['kind'] == 'mieter' and not e['text'].startswith('Meldung erstellt'):
            faeden.append((e['at'], {'tag': kurz(e['at']), 'titel': f'{vorname(e["who"])} meldet sich', 'inhalt': inhalt(e), 'art': 'mieter'}))
        elif e['text'].startswith('🧰'):
            faeden.append((e['at'], {'tag': kurz(e['at']), 'titel': 'Hausmeisterei übernimmt', 'inhalt': e['text'].lstrip('🧰 ').replace('\n', ' '), 'art': 'hm'}))
    faeden = [f for _, f in sorted(faeden, key=lambda x: x[0])]

    # Gesprächsprotokoll, laut dem jemand die Sache an die Hausverwaltung weitergegeben hat (z. B. „Laut Vorstand an die HV weitergeleitet“)
    indirekt = [e for e in lauf if e['text'].startswith('📞') and e['kind'] != 'hv' and _WEITER.search(e['text'])]
    kontakt = bool(an_hv or hv_rein or indirekt)
    was = kern(t['description'] or t['title'], 170)
    if altbestand:
        saetze = [f'Aus dem Altbestand übernommen ({ort(t)}{"" if datum_unbekannt else ", Eintrag vom " + kurz(t["created"])}): {was}']
    elif durch_hm:
        saetze = [f'Die Hausmeisterei hat am {kurz(t["created"])} eingetragen ({ort(t)}): {was}']
    else:
        saetze = [f'{m["name"]} hat am {kurz(t["created"])} gemeldet ({ort(t)}): {was}']
    if not kontakt:
        if not altbestand:
            saetze.append('Die Hausverwaltung weiß davon bisher nichts.')
        elif offen:
            saetze.append('Ob die Hausverwaltung davon weiß, ist im Meldesystem nicht vermerkt.')
    elif not an_hv and not hv_rein:
        saetze.append(f'Laut Gesprächsprotokoll vom {kurz(indirekt[-1]["at"])} ist die Hausverwaltung informiert.')
    else:
        antw = [f for f in faeden if f.get('reaktion')]
        saetze.append(f'Die Hausverwaltung ist{" seit " + kurz(an_hv[0]["at"]) if an_hv else ""} informiert'
                      f'{f", wir haben {len(an_hv)}-mal geschrieben" if len(an_hv) > 1 else ""}'
                      f'{" und sie hat geantwortet" if antw or hv_rein else ", eine Antwort fehlt noch"}.')
        if hv_rein:
            saetze.append(f'Ihre letzte Auskunft: {satz(inhalt(hv_rein[-1]))}')
    offen_m = [x for x in store.massnahmen(t['id']) if not x['done_at']]
    tage_hv = tage(t['last_hv_action']) if t['last_hv_action'] else None
    if not offen:
        saetze.append('Die Sache ist erledigt.')
        naechst = 'Nichts mehr zu tun.'
    elif offen_m:
        saetze.append('Die Hausmeisterei kümmert sich jetzt selbst darum.')
        naechst = f'{"; ".join(x["what"] or "Hausmeister machen das" for x in offen_m)}. Danach als erledigt abhaken und {m["vorname"]} Bescheid geben.'
    elif t['status'] == 'neu' and kontakt:
        saetze.append('Die Hausverwaltung weiß davon, die Meldung steht aber noch auf „Noch nicht gemeldet“.')
        naechst = 'Stand auf „Gemeldet und in Bearbeitung“ setzen oder selbst erledigen („Hausmeister machen das“).'
    elif t['status'] == 'neu':
        saetze.append('Es liegt im Moment bei der Hausmeisterei: Die Meldung ist noch nicht weitergegeben.')
        naechst = 'An die Hausverwaltung melden oder selbst erledigen („Hausmeister machen das“).'
    elif not kontakt:
        # Stand „Gemeldet“ (Altbestand oder von Hand gesetzt), aber nichts im Verlauf, was zur Hausverwaltung ging:
        # nicht „Die Hausverwaltung ist am Zug“ sagen
        if altbestand:
            saetze.append('In den alten Listen gilt der Mangel als gemeldet.')
            naechst = ('Bei der Hausverwaltung nachfragen, ob der Mangel bekannt ist und wann er behoben wird, '
                       'oder ihn ihr melden („An die Hausverwaltung melden“).')
        else:
            saetze.append('Der Stand sagt „Gemeldet und in Bearbeitung“, eine Nachricht an die Hausverwaltung ist aber nicht vermerkt.')
            naechst = 'An die Hausverwaltung melden oder, wenn das schon telefonisch passiert ist, ein Gesprächsprotokoll eintragen.'
    elif tage_hv is not None and tage_hv > 7:
        saetze.append(f'Es hängt an der Hausverwaltung: seit {tage_hv} Tagen ist nichts passiert.')
        naechst = f'Bei der Hausverwaltung nachfragen{f" (deren Nummer: {t["hv_nr"]})" if t["hv_nr"] else ""} und um einen Termin bitten. {m["vorname"]} über den Stand informieren.'
    else:
        saetze.append('Die Hausverwaltung ist am Zug.')
        naechst = f'Auf die Hausverwaltung warten{f" (deren Nummer: {t["hv_nr"]})" if t["hv_nr"] else ""}; ohne Nachricht in einigen Tagen nachfragen.'
    return {'quintessenz': saetze, 'naechst': naechst, 'faeden': faeden}


LINIE = '─' * 40


def gewerk_betreff(gewerk: str, n: int) -> str:
    return f'Treibhaus Donaufeld: {gewerk}, bitte {"eine Meldung" if n == 1 else f"{n} Meldungen"} bei einem Termin erledigen'


def gewerk_mail(gewerk: str, ts: list[dict], absender: str) -> str:
    """Kommt ohnehin eine Firma ins Haus: alle offenen Meldungen eines Gewerks in einer Email, je Meldung ein Block."""
    from . import store
    n = len(ts)

    def block(t: dict, i: int) -> str:
        return (f'{LINIE}\nMeldung {i + 1} von {n}\n{t["title"]} – {ort(t)}\nTicket {t["id"]}{f" (Ihre Nummer: {t["hv_nr"]})" if t["hv_nr"] else ""}'
                f'\nAufgefallen am {datum(t["created"])}{", dringend" if t["urgency"] == 1 else ""}\n{satz(t["description"] or t["title"])}'
                f'\nAnsprechperson für Termine: {store.ansprech_text(t)}')
    bloecke = '\n\n'.join(block(t, i) for i, t in enumerate(ts))
    return (f'Sehr geehrte Damen und Herren,\n\nwir haben erfahren, dass für das Gewerk „{gewerk}“ ein Termin im Haus ansteht. Bei uns '
            f'{"ist dazu eine weitere Meldung" if n == 1 else f"sind dazu {n} Meldungen"} offen. Wir bitten Sie, die Firma damit gleich mitzubeauftragen, '
            f'damit sie nur einmal anfahren muss.\n\n{bloecke}\n{LINIE}\n\nFür Terminabsprachen kann die Firma die jeweils genannte Ansprechperson direkt anrufen. '
            f'Bitte geben Sie in Ihrer Antwort unsere Ticketnummern an.\n\nVielen Dank und freundliche Grüße\n{absender}\nHausmeisterei Treibhaus Donaufeld')


def zusammenfassung_text(t: dict) -> str:
    """Zusammenfassung als Blatt zum Bearbeiten, Kopieren, Drucken oder Weiterleiten."""
    from . import store
    from .domain import DRINGLICHKEIT, STATUS
    z = zusammenfassung(t)
    zeilen = [f'Meldung {t["id"]}: {t["title"]}', f'{ort(t)} · {STATUS[t["status"]]} · {DRINGLICHKEIT[t["urgency"]]["lang"]}'
              + (f' · Nummer der HV: {t["hv_nr"]}' if t['hv_nr'] else ''), f'Ansprechperson: {store.ansprech_text(t)}', '',
              'Auf einen Blick', *[f'• {x}' for x in z['quintessenz']], '', f'Nächster Schritt: {z["naechst"]}']
    if z['faeden']:
        zeilen += ['', 'Verlauf in Kürze']
        for f in z['faeden']:
            zeilen.append(f'{f["tag"]} {f["titel"]}: {f["inhalt"]}')
            if f.get('reaktion'):
                zeilen.append(f'   ↳ {f["reaktion"]["titel"]}: {f["reaktion"]["inhalt"]}')
            if f.get('wartet'):
                zeilen.append(f'   ↳ {f["wartet"]}')
    zeilen += ['', f'Stand: {datetime.now():%d.%m.%Y, %H:%M} · Meldesystem Treibhaus Donaufeld']
    return '\n'.join(zeilen)


HAUSHALT_BETREFF = 'Bitte kontrolliere Deine Meldungen'


def haushalt_erinnerung() -> str:
    """Erinnerung an Haushalte, die „Habe alles kontrolliert“ noch nicht bestätigt haben; {Vorname} und {Top} ersetzt die App."""
    return ('Hallo {Vorname},\n\n'
            'wir haben alle bisher gemeldeten Schäden ins neue Meldesystem übertragen. Bitte schau unter „Meine Meldungen“ nach, '
            'ob für Top {Top} alles stimmt und nichts fehlt, und klicke dann auf „Habe alles kontrolliert“:\n'
            f'{settings.public_url}/meine\n\n'
            'Fehlt etwas oder stimmt etwas nicht? Dann melde es bitte neu.\n\n'
            'Danke!\nDeine Hausmeisterei')
