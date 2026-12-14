"""Putzsystem: Termine, Rechte, Verteilung, Ablehnen/Übernehmen, Erledigt, überfällig/verpasst, Erinnerungen,
Sperrzeiten, Putzmeldungen, Minga, Material und Lager, Statistik, Mitglieder-Filter, Seiten."""
from datetime import date, datetime

import pytest
from nicegui.testing import User

from meldesystem import config, domain, org, putz, store


class Uhr:
    def __init__(self, monkeypatch, start: datetime):
        self.t = start.timestamp()
        monkeypatch.setattr(domain, 'jetzt', lambda: self.t)

    def tage(self, n: float) -> None:
        self.t += n * domain.TAG

    def auf(self, d: datetime) -> None:
        self.t = d.timestamp()


@pytest.fixture()
def haus(umgebung, monkeypatch):
    """UG Reinigung = Aylin; Raumteam Waschküche = Mira (Waschküche); Uhr: Montag, 4.1.2027, 10:00."""
    d = umgebung
    monkeypatch.setattr(config.settings, 'putz_groups', ['UG Reinigung'])
    monkeypatch.setattr(putz, '_zufall', __import__('random').Random(1))
    d.x("INSERT INTO groups(name) VALUES('UG Reinigung')")
    d.x("INSERT INTO groups(name) VALUES('Raumteam Waschküche')")
    d.x("INSERT INTO memberships(person_id, group_name, role) VALUES('aylin','UG Reinigung','member')")
    d.x("INSERT INTO memberships(person_id, group_name, role) VALUES('mira','Raumteam Waschküche','member')")
    d.x("INSERT INTO room_groups(room, group_name, source) VALUES('Waschküche','Raumteam Waschküche','org')")
    d.x("UPDATE rooms SET group_name='Raumteam Waschküche' WHERE name='Waschküche'")
    d.x("INSERT INTO rooms(name,icon,kind,area,sort,label,source) VALUES('Viertelkammer','📦','common','Keller',300,'Viertelkammer','org')")
    uhr = Uhr(monkeypatch, datetime(2027, 1, 4, 10, 0))
    store.kv_set('putz.einstellungen', {'automatik': True})  # in den meisten Tests geplant wie im Betrieb
    return uhr


def P(pid):
    return store.person(pid)


def woechentlich(raum='Waschküche', wer='mira', **kw):
    daten = {'room': raum, 'title': 'Boden wischen', 'minutes': 30, 'freq': 'weekly', 'weekday': 4, 'window': 'woche', 'materials': ['Wischmopp'], **kw}
    return putz.taetigkeit_speichern(P(wer), daten)


def putz_nachrichten(pid=None):
    sql = "SELECT * FROM documents WHERE sender='Putzsystem'" + (' AND recipient_id=?' if pid else '')
    return store.get_db().q(sql, (pid,) if pid else ())


# ---------- Termine ----------
def test_termine_und_fenster(haus):
    t = {'id': 1, 'freq': 'weekly', 'weekday': 4, 'every_weeks': 1, 'created': datetime(2027, 1, 4).timestamp(), 'window': 'tag'}
    assert putz.naechster_termin(t, date(2027, 1, 4)) == date(2027, 1, 8)
    assert putz.naechster_termin(t, date(2027, 1, 8), inklusiv=True) == date(2027, 1, 8)
    assert putz.naechster_termin({**t, 'every_weeks': 2}, date(2027, 1, 8)) == date(2027, 1, 22)
    assert putz.fenster({**t, 'window': 'woche'}, date(2027, 1, 8)) == (date(2027, 1, 4), date(2027, 1, 10))
    m = {'id': 2, 'freq': 'monthly', 'month_rule': 'first:4', 'window': 'tag', 'created': 0}
    assert putz.naechster_termin(m, date(2027, 1, 4)) == date(2027, 2, 5)  # erster Freitag im Jänner 2027 war der 1.
    assert putz.naechster_termin({**m, 'month_rule': 'first:4'}, date(2027, 1, 1)) == date(2027, 2, 5)
    assert putz.naechster_termin({**m, 'month_rule': 'last:4'}, date(2027, 1, 4)) == date(2027, 1, 29)
    assert putz.naechster_termin({**m, 'month_rule': 'day:15'}, date(2027, 1, 15)) == date(2027, 2, 15)
    alle = {**m, 'month_rule': 'any'}
    assert putz.naechster_termin(alle, date(2027, 1, 1)) == date(2027, 2, 1)
    assert putz.fenster(alle, date(2027, 2, 1)) == (date(2027, 2, 1), date(2027, 2, 28))
    # überfällig nach 50 % bis zum nächsten Termin, verpasst beim nächsten Termin (Fenster-Ende)
    w = {**t, 'window': 'woche'}
    assert putz.grenzen(w, date(2027, 1, 8), date(2027, 1, 10)) == (date(2027, 1, 13), date(2027, 1, 17))
    assert putz.naechster_termin({'freq': 'interval', 'interval_days': 10}, date(2027, 1, 4)) == date(2027, 1, 14)


def test_haeufigkeit_text():
    assert putz.haeufigkeit_text({'freq': 'weekly', 'weekday': 4, 'every_weeks': 1, 'window': 'tag'}) == 'Jeden Freitag'
    assert 'irgendwann' in putz.haeufigkeit_text({'freq': 'monthly', 'month_rule': 'any'})
    assert putz.haeufigkeit_text({'freq': 'monthly', 'month_rule': 'first:4'}) == 'Einmal im Monat, am ersten Freitag'
    assert putz.haeufigkeit_text({'freq': 'minga'}) == 'Bei der Minga'


# ---------- Rechte und Tätigkeiten ----------
def test_rechte_taetigkeiten(haus):
    assert putz.ist_admin(P('aylin')) and not putz.ist_admin(P('mira'))
    assert putz.raeume_als_mitglied('mira') == ['Waschküche']
    tid = woechentlich(instructions='Schlüssel hängt im Gang.')
    t = putz.taetigkeit(tid)
    assert t['material'] == ['Wischmopp'] and t['instructions'] == 'Schlüssel hängt im Gang.' and t['active']
    with pytest.raises(PermissionError):
        woechentlich('Sauna')
    with pytest.raises(PermissionError):
        woechentlich(wer='ben')
    # UG Reinigung: alle Gemeinschaftsräume, auch ohne Gruppe; neues Material wird angelegt
    tid2 = woechentlich('Sauna', 'aylin', materials=['Saunabürste'])
    assert 'Saunabürste' in [m['name'] for m in putz.materialien()] and putz.taetigkeit(tid2)['room'] == 'Sauna'
    putz.taetigkeit_datei(P('mira'), tid, b'\x89PNG', 'foto.png', 'image/png')
    assert putz.taetigkeit(tid)['dateien'][0]['name'] == 'foto.png'


# ---------- Planen und verteilen ----------
def test_planen_vorlauf_und_benachrichtigung(haus):
    tid = woechentlich()
    assert putz.planen() == 1
    assert putz.planen() == 0  # höchstens ein nicht fälliger Dienst je Tätigkeit
    d = putz.dienste('WHERE d.task_id=?', (tid,))[0]
    assert putz.tag(d['planned']) >= date(2027, 1, 11)  # nie näher als 7 Tage
    assert (d['earliest'], d['due']) == ('2027-01-11', '2027-01-17')
    assert d['person_id'] in {'mira', 'ben', 'jonas', 'aylin'}
    assert d['overdue_at'] == '2027-01-20' and d['close_at'] == '2027-01-24'
    assert putz_nachrichten(d['person_id'])  # Matrix/Email über die Warteschlange
    assert 'eingetragen' in putz_nachrichten(d['person_id'])[0]['body']


def test_ausgenommen_pause_und_nicht(haus):
    tid = woechentlich()
    putz.ausnahme_setzen(P('aylin'), 'ben', True, 'Gesundheit')
    putz.pause_setzen(P('jonas'), date(2027, 1, 5), date(2027, 2, 1))
    putz.vorlieben_setzen('aylin', 'task', 'nicht', [tid])
    with pytest.raises(ValueError):
        putz.pause_setzen(P('mira'), date(2027, 1, 5), date(2027, 6, 1))  # länger als 12 Wochen
    with pytest.raises(PermissionError):
        putz.ausnahme_setzen(P('mira'), 'ben', True)
    putz.planen()
    assert putz.dienste()[0]['person_id'] == 'mira'


def test_vorlieben_gewichten(haus):
    tid = woechentlich()
    putz.planen()
    d = putz.dienste()[0]
    store.get_db().x('DELETE FROM cleaning_duties')
    did = putz.dienst_anlegen(putz.taetigkeit(tid), date(2027, 1, 15))
    putz.vorlieben_setzen('ben', 'material', 'gern', [putz.taetigkeit(tid)['material_ids'][0]])
    gewichte = {p['id']: w for p, w in putz.kandidaten(putz.dienst(did))}
    assert gewichte['ben'] == pytest.approx(2 * gewichte['jonas'])
    assert d


def test_fairness(haus):
    tid = woechentlich(minutes=60)
    t = putz.taetigkeit(tid)
    for _ in range(3):
        did = putz.dienst_anlegen(t, date(2027, 1, 15))
        store.get_db().x("UPDATE cleaning_duties SET person_id='ben' WHERE id=?", (did,))
    did = putz.dienst_anlegen(t, date(2027, 1, 16))
    g = {p['id']: w for p, w in putz.kandidaten(putz.dienst(did))}
    assert g['ben'] < g['jonas']


# ---------- Ablehnen, übernehmen, zuteilen, erledigen ----------
def test_ablehnen_weitergeben_und_verschieben(haus):
    woechentlich()
    putz.planen()
    d = putz.dienste()[0]
    erster = P(d['person_id'])
    haus.auf(datetime(2027, 1, 16, 9))  # einen Tag vor der Fälligkeit
    neu = putz.ablehnen(d['id'], erster, 'Bin weg')
    d2 = putz.dienst(d['id'])
    assert neu and neu['id'] != erster['id'] and d2['person_id'] == neu['id']
    assert d2['due'] == '2027-01-19'  # verschoben auf heute + 3
    assert any(e['kind'] == 'abgelehnt' for e in putz.verlauf(d['id']))
    with pytest.raises(ValueError):
        putz.ablehnen(d['id'], erster)  # gehört nicht mehr dieser Person


def test_alle_lehnen_ab_ug_info(haus):
    woechentlich()
    putz.planen()
    for _ in range(4):
        d = putz.dienste()[0]
        if not d['person_id']:
            break
        putz.ablehnen(d['id'], P(d['person_id']))
    assert putz.dienste()[0]['person_id'] is None
    assert putz.unverteilte_dienste()
    assert any('niemand gefunden' in x['body'] for x in putz_nachrichten('aylin'))


def test_uebernehmen_zuteilen_erledigen(haus):
    woechentlich()
    putz.planen()
    d = putz.dienste()[0]
    andere = next(x for x in ('mira', 'ben', 'jonas', 'aylin') if x != d['person_id'])
    putz.uebernehmen(d['id'], P(andere))
    assert putz.dienst(d['id'])['person_id'] == andere
    with pytest.raises(PermissionError):
        putz.zuteilen(P('mira'), d['id'], 'ben')
    putz.zuteilen(P('aylin'), d['id'], 'jonas')
    assert putz.dienst(d['id'])['person_id'] == 'jonas'
    putz.erledigen(d['id'], P('ben'), 45, 'Auch die Ecken')
    x = putz.dienst(d['id'])
    assert x['status'] == 'erledigt' and x['done_by'] == 'ben' and x['minutes'] == 45
    assert any('erledigt' in n['body'] for n in putz_nachrichten('jonas'))
    with pytest.raises(ValueError):
        putz.erledigen(d['id'], P('ben'))


def test_kommentar_und_beanstandung(haus):
    woechentlich()
    putz.planen()
    d = putz.dienste()[0]
    with pytest.raises(PermissionError):
        putz.kommentieren(d['id'], P('ben'), 'Hm')
    putz.kommentieren(d['id'], P('mira'), 'Bitte auch hinter der Maschine')
    with pytest.raises(ValueError):
        putz.kommentieren(d['id'], P('aylin'), 'nicht ordentlich', True)  # noch nicht erledigt
    putz.erledigen(d['id'], P('jonas'), 20)
    putz.kommentieren(d['id'], P('aylin'), 'Boden noch nass und dreckig', True)
    assert putz.dienst(d['id'])['status'] == 'beanstandet'
    assert putz.statistik()['gesamt'] == 0  # beanstandete Zeit zählt nicht
    assert any('Nicht ordentlich' in n['body'] for n in putz_nachrichten('jonas'))


# ---------- überfällig, Erinnerung, verpasst, Sperrzeit ----------
def test_ueberfaellig_erinnerung_verpasst(haus):
    woechentlich()
    putz.planen()
    d = putz.dienste()[0]
    pid = d['person_id']
    vorher = len(putz_nachrichten(pid))
    haus.auf(datetime(2027, 1, 20, 6))  # überfällig, aber vor 7 Uhr
    assert putz.dienst(d['id'])['ueberfaellig'] and putz.erinnern() == 0
    haus.auf(datetime(2027, 1, 20, 7, 5))
    assert putz.erinnern() == 1 and putz.erinnern() == 0  # einmal am Tag
    haus.auf(datetime(2027, 1, 21, 8))
    assert putz.erinnern() == 1
    assert len(putz_nachrichten(pid)) == vorher + 2
    putz.einstellungen_setzen(P('aylin'), erinnerung_uhrzeit=9)
    haus.auf(datetime(2027, 1, 22, 8))
    assert putz.erinnern() == 0
    haus.auf(datetime(2027, 1, 24, 10))
    assert putz.schliessen() == 1 and putz.dienst(d['id'])['status'] == 'verpasst'
    assert putz.statistik()['personen'][0]['verpasst'] == 1


def test_erinnerung_am_vortag(haus):
    woechentlich()
    putz.planen()
    d = putz.dienste()[0]
    pid = d['person_id']
    vortag = putz.tag(d['due']) - __import__('datetime').timedelta(days=1)
    haus.auf(datetime(vortag.year, vortag.month, vortag.day, 8))
    assert putz.vortag_erinnern() == 0  # nicht eingestellt
    putz.vortag_setzen(P(pid), True)
    vorher = len(putz_nachrichten(pid))
    assert putz.vortag_erinnern() == 1 and putz.vortag_erinnern() == 0
    assert len(putz_nachrichten(pid)) == vorher + 1


def test_automatik_zum_start_aus_mit_vorschau(haus):
    store.kv_set('putz.einstellungen', {})
    assert not putz.automatik()
    woechentlich()
    putz.vorlieben_setzen('ben', 'room', 'nicht', ['Waschküche'])
    assert putz.planen() == 0 and putz.hintergrund().get('geplant') is None and not putz.dienste()
    vs = putz.vorschau()
    assert len(vs) == 1 and vs[0]['termin'] == date(2027, 1, 15) and vs[0]['im_horizont'] and len(vs[0]['folgende']) == 3
    assert vs[0]['kandidaten'] == len(putz.pool()) - 1  # Ben kann nicht in der Waschküche
    assert not putz.dienste()  # die Vorschau legt nichts an
    with pytest.raises(putz.KeinRecht):
        putz.einstellungen_setzen(P('ben'), automatik=True)
    putz.einstellungen_setzen(P('aylin'), automatik=True)
    assert putz.planen() == 1
    v = putz.vorschau()[0]
    assert v['termin'] is None and v['offen']


def test_ueberfaellig_noch_erledigen(haus):
    woechentlich()
    putz.planen()
    d = putz.dienste()[0]
    haus.auf(datetime(2027, 1, 22, 10))
    putz.erledigen(d['id'], P(d['person_id']))
    assert putz.dienst(d['id'])['status'] == 'erledigt'


def test_sperrzeit(haus):
    woechentlich()
    putz.planen()
    d = putz.dienste()[0]
    putz.sperrzeit_anlegen(P('aylin'), 'Winterpause', date(2027, 1, 11), date(2027, 1, 24))
    assert putz.dienst(d['id'])['status'] == 'abgesagt'
    haus.tage(1)
    store.kv_set('putz.geplant_um', 0)
    putz.planen()
    neu = putz.dienste("WHERE d.status='geplant'")
    assert neu == [] or putz.tag(neu[0]['planned']) > date(2027, 1, 24)
    haus.auf(datetime(2027, 1, 20, 10))
    putz.planen()
    neu = putz.dienste("WHERE d.status='geplant'")[0]
    assert putz.tag(neu['planned']) == date(2027, 1, 29)


def test_folgetermin_nach_erledigt(haus):
    woechentlich()
    putz.planen()
    d = putz.dienste()[0]
    putz.erledigen(d['id'], P(d['person_id']))
    haus.auf(datetime(2027, 1, 12, 10))
    assert putz.planen() == 1
    assert putz.dienste("WHERE d.status='geplant'")[0]['planned'] == '2027-01-22'


# ---------- Putzmeldungen ----------
def test_putzmeldung_an_ug_reinigung(haus):
    t = store.meldung_anlegen(P('ben'), 'Spinnweben in der Waschküche', 'Überall an der Decke', 'Waschküche', 3, art='putz')
    assert t['kind'] == 'putz' and t['next_check'] is None
    assert t['id'] not in [x['id'] for x in store.meldungen("WHERE kind<>'putz'")]  # nicht bei der Hausmeisterei
    assert store.sichtbar(t, P('aylin')) and not store.sichtbar(t, P('mira'))
    assert [x['id'] for x in putz.putzmeldungen()] == [t['id']]
    did = putz.meldung_einmalig(P('aylin'), t['id'], 'gruppe', 'Raumteam Waschküche', date(2027, 1, 8), 20)
    d = putz.dienst(did)
    assert d['group_name'] == 'Raumteam Waschküche' and d['person_id'] is None
    assert store.meldung(t['id'])['status'] == 'gemeldet'
    haus.tage(3.1)
    assert putz.gruppen_rueckfall() == 1 and putz.dienst(did)['group_name'] is None
    putz.uebernehmen(did, P('mira'))
    putz.erledigen(did, P('mira'))
    x = store.meldung(t['id'])
    assert x['status'] == 'erledigt'
    assert any('erledigt' in n['body'] for n in store.get_db().q("SELECT * FROM documents WHERE recipient_id='ben' AND sender='UG Reinigung'"))


def test_putzmeldung_zu_taetigkeit_und_schaden(haus):
    t = store.meldung_anlegen(P('ben'), 'Fenster in der Sauna', '', 'Sauna', 3, art='putz')
    tid = putz.meldung_zu_taetigkeit(P('aylin'), t['id'], {'freq': 'monthly', 'month_rule': 'any', 'minutes': 40})
    assert putz.taetigkeit(tid)['ticket_id'] == t['id'] and store.meldung(t['id'])['status'] == 'erledigt'
    t2 = store.meldung_anlegen(P('ben'), 'Tür klemmt', '', 'Sauna', 3, art='putz')
    putz.meldung_zu_schaden(P('aylin'), t2['id'])
    assert store.meldung(t2['id'])['kind'] == 'schaden'
    t3 = store.meldung_anlegen(P('ben'), 'Staub', '', 'Sauna', 3, art='putz')
    did = putz.meldung_einmalig(P('aylin'), t3['id'], 'zufall', None, date(2027, 1, 6))
    assert putz.dienst(did)['person_id']
    with pytest.raises(PermissionError):
        putz.meldung_ablehnen(P('mira'), t3['id'], 'nein')


# ---------- Minga ----------
def test_minga_verteilt_und_unverteilt(haus):
    for titel in ('Fenster putzen', 'Regale abwischen', 'Boden schrubben'):
        putz.taetigkeit_speichern(P('mira'), {'room': 'Waschküche', 'title': titel, 'minutes': 45, 'freq': 'minga'})
    assert putz.planen() == 0  # Minga wird nie automatisch geplant
    mid = putz.minga_anlegen(P('aylin'), 'Frühjahrsputz', date(2027, 3, 20), ['Waschküche'])
    putz.minga_dabei(mid, 'mira', True)
    putz.minga_dabei(mid, 'jonas', True)
    assert putz.minga_aktivieren(P('aylin'), mid) == 3
    ds = putz.dienste('WHERE d.minga_id=?', (mid,))
    assert {d['person_id'] for d in ds} <= {'mira', 'jonas'} and all(d['person_id'] for d in ds)
    putz.abgeben(ds[0]['id'], P(ds[0]['person_id']))
    putz.uebernehmen(ds[0]['id'], P('ben'))
    putz.erledigen(ds[0]['id'], P('ben'))
    assert putz.minga_abschliessen(P('aylin'), mid) == 2
    s = putz.statistik()
    assert s['minga'] == 45 and s['gesamt'] == 45
    mid2 = putz.minga_anlegen(P('aylin'), 'Herbstputz', date(2027, 10, 2), [], verteilen_=False)
    putz.minga_aktivieren(P('aylin'), mid2)
    assert all(d['person_id'] is None for d in putz.dienste('WHERE d.minga_id=?', (mid2,)))


# ---------- Material ----------
def test_material_melden_und_lager(haus):
    sauger = putz.material_anlegen('Staubsauger', None)
    tid = woechentlich(materials=[sauger])
    putz.material_melden(sauger, 'kaputt', P('ben'), 'Saugt nicht mehr')
    assert putz.material(sauger)['state'] == 'kaputt'
    assert [m['name'] for m in putz.material_probleme(putz.taetigkeit(tid)['material_ids'])] == ['Staubsauger']
    assert any('kaputt' in n['body'] for n in putz_nachrichten('aylin'))
    reiniger = putz.material_anlegen('Allzweckreiniger', None)
    with pytest.raises(PermissionError):
        putz.bestand_buchen(P('mira'), reiniger, 'eingekauft', 3)
    putz.bestand_buchen(P('aylin'), reiniger, 'inventur', 1)
    putz.material_aendern(P('aylin'), reiniger, min_stock=2)
    putz.material_melden(reiniger, 'leer', P('ben'))
    assert {m['name'] for m in putz.einkaufsliste()} == {'Allzweckreiniger'}
    assert putz.bestand_buchen(P('aylin'), reiniger, 'eingekauft', 4) == 5
    assert putz.einkaufsliste() == [] and putz.material(reiniger)['state'] == 'ok'
    assert putz.einstellungen()['lager_raum'] == 'Viertelkammer'


# ---------- Statistik ----------
def test_statistik_summen(haus):
    tid = woechentlich(minutes=30)
    t = putz.taetigkeit(tid)
    for pid, m in (('ben', 30), ('ben', 50), ('mira', 20)):
        did = putz.dienst_anlegen(t, date(2027, 1, 4))
        putz.erledigen(did, P(pid), m)
    s = putz.statistik(*putz.zeitraum('monat'))
    assert s['gesamt'] == 100
    assert [(x['name'], x['minuten'], x['anzahl']) for x in s['personen'][:2]] == [('Ben Beispiel', 80, 2), ('Mira Beispiel', 20, 1)]
    assert s['raeume'][0] == {'name': 'Waschküche', 'minuten': 100, 'anzahl': 3, 'minga': 0}
    assert 'Ben Beispiel' in putz.statistik_csv()


# ---------- Org-API: Mitglieder-Filter ----------
def test_mitglieder_filter(haus):
    assert {p['id'] for p in putz.pool()} == {'mira', 'ben', 'jonas', 'aylin'}  # ohne Filter: alle
    org.mitglieder_markieren({'mira', 'jonas'})
    assert {p['id'] for p in putz.pool()} == {'mira', 'jonas'}
    assert org.mitglieder_markieren(None) == -1
    assert {p['id'] for p in putz.pool()} == {'mira', 'jonas'}

    class Antwort:
        def __init__(self, daten, code=200):
            self.daten, self.status_code = daten, code

        def json(self):
            return self.daten

    class Client:
        def __init__(self, liste):
            self.liste, self.params = liste, None

        def get(self, pfad, params=None):
            self.params = params
            return Antwort({'members': [{'username': u} for u in self.liste]})
    c = Client(['mira'])
    assert org.mitglieder_filter(c, [{'username': 'mira'}, {'username': 'ben'}]) == {'mira'}
    assert c.params == {'authentik_group': 'Mitglieder'}
    assert org.mitglieder_filter(Client(['mira', 'ben']), [{'username': 'mira'}, {'username': 'ben'}]) is None  # ungefiltert


def test_hintergrund_stuendlich(haus):
    woechentlich()
    assert putz.hintergrund()['geplant'] == 1
    assert 'geplant' not in putz.hintergrund()
    haus.tage(1 / 24 + 0.001)
    assert putz.hintergrund()['geplant'] == 0


def test_pause_gibt_dienste_weiter(haus):
    woechentlich()
    putz.planen()
    d = putz.dienste()[0]
    pid = d['person_id']
    assert putz.pause_setzen(P(pid), date(2027, 1, 10), date(2027, 1, 31)) == 1
    assert putz.dienst(d['id'])['person_id'] != pid


# ---------- Oberfläche ----------
async def test_seiten(user: User, haus) -> None:
    from nicegui import app

    woechentlich()
    putz.planen()
    d = putz.dienste()[0]
    await user.open('/')
    app.storage.user['dev_uid'] = d['person_id']
    await user.open('/')
    await user.should_see('Anstehende Putzdienste')
    await user.should_see('Boden wischen')
    app.storage.user['dev_uid'] = 'aylin'
    for pfad, text in [('/putzen', 'Meine Putzdienste'), ('/putzen/alle', 'Boden wischen'), (f'/putzen/dienst/{d["id"]}', 'Was ist zu tun?'),
                       ('/putzen/raeume', 'Waschküche'), ('/putzen/profil', 'Am Tag vor der Fälligkeit erinnern'), ('/putzen/material', 'Einkaufsliste'),
                       ('/putzen/statistik', 'Wer hat wann was geputzt'), ('/putzen/meldungen', 'Keine offenen Putzmeldungen'),
                       ('/putzen/koordination', 'Automatische Planung'), ('/neu', 'Putzbedarf')]:
        await user.open(pfad)
        await user.should_see(text)
    app.storage.user['dev_uid'] = 'ben'
    await user.open('/putzen/koordination')
    await user.should_see('nur für die UG Reinigung')


async def test_putzbedarf_melden(user: User, haus) -> None:
    from nicegui import app

    await user.open('/')
    app.storage.user['dev_uid'] = 'ben'
    await user.open('/neu')
    from nicegui import ui
    user.find(ui.toggle).elements.pop().value = 'putz'
    user.find('Heizung im Schlafzimmer bleibt kalt').type('Spinnweben im Gang')
    user.find('Meldung absenden').click()
    await user.should_see('Putzmeldung – zuständig ist die UG Reinigung')
    t = store.meldungen("WHERE title='Spinnweben im Gang'")[0]
    assert t['kind'] == 'putz' and store.raum(t['room'])['kind'] == 'common'


def test_beispieldaten(tmp_path, monkeypatch):
    from meldesystem import beispiele, db

    monkeypatch.setattr(config.settings, 'data_dir', tmp_path)
    monkeypatch.setattr(config.settings, 'putz_groups', ['UG Reinigung'])
    (tmp_path / 'files').mkdir()
    d = db.set_db_for_tests(tmp_path / 'b.sqlite3')
    try:
        assert beispiele.laden()
        assert len(putz.taetigkeiten()) >= 8
        st = putz.statistik(*putz.zeitraum('alles'))
        assert st['gesamt'] > 0 and st['personen']
        assert not putz.offene_dienste() and putz.vorschau() and putz.ist_admin(store.person('aylin'))  # Automatik zum Start aus
        assert not d.q("SELECT 1 FROM outbox WHERE status='offen'")  # Beispiele verschicken nichts
    finally:
        d.close()
