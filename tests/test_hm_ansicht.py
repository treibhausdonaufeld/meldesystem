"""Wünsche von Christian vom 16.12.2026: „Auf einen Blick“ ohne Widersprüche, GU-Gruppe und GU-Suche,
Zählung „Alle Meldungen“, Räume & Zuständigkeit mit Vertretung und Team."""
from nicegui.testing.user_interaction import UserInteraction

from meldesystem import store, texts

AM_ZUG = 'Die Hausverwaltung ist am Zug.'
NICHTS = 'Die Hausverwaltung weiß davon bisher nichts.'


def _blick(t: dict) -> dict:
    return texts.zusammenfassung(store.meldung(t['id']))


def test_gemeldet_ohne_kontakt_ist_kein_am_zug(umgebung):
    """Stand von Hand auf „Gemeldet“, aber keine Nachricht an die HV: nicht „weiß nichts“ und zugleich „am Zug“."""
    hm = store.person('jonas')
    t = store.meldung_anlegen(store.person('mira'), 'Heizung kalt', 'Heizkörper bleiben kalt', 'Wohnung')
    store.stand_setzen(store.meldung(t['id']), 'gemeldet', hm)
    z = _blick(t)
    assert AM_ZUG not in z['quintessenz']
    assert any('eine Nachricht an die Hausverwaltung ist aber nicht vermerkt' in s for s in z['quintessenz'])
    assert z['naechst'].startswith('An die Hausverwaltung melden')


def test_altbestand_ohne_kontakt(umgebung):
    t = store.meldung_importieren(store.person('mira'), 'Wasserhahn tropft', 'Tropft auch zugedreht', 'Waschküche', status='gemeldet',
                                  quelle='liste', notiz='Aus dem Altbestand übernommen (Liste Nr. 1).\nDatum der ursprünglichen Meldung unbekannt.')
    z = _blick(t)
    assert z['quintessenz'][0].startswith('Aus dem Altbestand übernommen (Waschküche): Tropft')
    assert 'Eintrag vom' not in z['quintessenz'][0]
    assert NICHTS not in z['quintessenz'] and AM_ZUG not in z['quintessenz']
    assert 'In den alten Listen gilt der Mangel als gemeldet.' in z['quintessenz']
    assert z['naechst'].startswith('Bei der Hausverwaltung nachfragen, ob der Mangel bekannt ist')


def test_altbestand_erledigt_ohne_hv_satz(umgebung):
    t = store.meldung_importieren(store.person('mira'), 'Cut im Parkett', '', 'Wohnung', status='erledigt', quelle='liste',
                                  notiz='Aus dem Altbestand übernommen (Liste Nr. 3).')
    z = _blick(t)
    assert ', Eintrag vom ' in z['quintessenz'][0]
    assert z['quintessenz'][1:] == ['Die Sache ist erledigt.']


def test_gespraech_weitergeleitet_zaehlt_als_informiert(umgebung):
    hm = store.person('jonas')
    t = store.meldung_anlegen(store.person('mira'), 'Mülleimer tauschen', 'Bitte an die SAG weiterleiten', 'Müllraum')
    store.stand_setzen(store.meldung(t['id']), 'gemeldet', hm)
    store.gespraech_eintragen(store.meldung(t['id']), hm, 'sonstige', 'Ben Beispiel', '', 'Laut Ben an die Hausverwaltung weitergeleitet.')
    z = _blick(t)
    assert NICHTS not in z['quintessenz']
    assert any(s.startswith('Laut Gesprächsprotokoll vom ') and s.endswith('ist die Hausverwaltung informiert.') for s in z['quintessenz'])
    assert AM_ZUG in z['quintessenz']


def _gu_und_andere() -> tuple[dict, dict]:
    mira = store.person('mira')
    a = store.meldung_anlegen(mira, 'Fenster undicht', 'Zieht durch', 'Wohnung')
    b = store.meldung_anlegen(mira, 'Gummidichtung kaputt', 'gut sichtbar', 'Wohnung')
    store.get_db().x('UPDATE tickets SET warranty=1 WHERE id=?', (a['id'],))
    return a, b


def test_gu_suche(umgebung):
    from meldesystem.ui import hm
    a, b = _gu_und_andere()
    alle = store.meldungen()
    for q in ('GU', ' gu ', 'Generalunternehmer', 'Generalunternehmen', 'Gewährleistung', 'Gewährleistung GU'):
        assert [t['id'] for t in hm.suche(alle, q)] == [a['id']], q
    assert [t['id'] for t in hm.suche(alle, 'gummi')] == [b['id']]


async def test_gu_gruppe_und_zaehlung(user, umgebung) -> None:
    _gu_und_andere()
    t = store.meldung_anlegen(store.person('ben'), 'Licht kaputt', '', 'Waschküche')
    store.stand_setzen(store.meldung(t['id']), 'erledigt', store.person('jonas'))
    await user.open('/hm')
    await user.should_see('3 Meldungen, davon 2 offen und 1 abgeschlossen')
    # „GU“ steht auch im Suchfeld und in den Karten: nur die Pille anklicken
    pille = {e for e in user.find('GU').elements if getattr(e, 'text', '') == 'GU'}
    UserInteraction(user, pille, None).click()
    await user.should_see('🛡️ Gewährleistung GU')
    await user.should_see('Ohne Gewährleistung GU')


async def test_raeume_mit_vertretung_team_und_bearbeiten(user, umgebung) -> None:
    from nicegui import ui

    store.raum_gruppe_setzen('Waschküche', 'Hausmeisterei')
    store.kontakt_setzen('Hausmeisterei', 'jonas', 'mira', True)
    await user.open('/hm/raeume')
    await user.should_see('Keller')  # Bereichszeile mit Spaltenköpfen
    await user.should_see('Zuständige Gruppe')
    await user.should_see('vertritt gerade')
    await user.should_see('wird gerade vertreten')
    await user.should_not_see('Ansprechpersonen der Gruppen')
    user.find('Team (1)').click()
    await user.should_see('👥 Hausmeisterei (1)')
    # Bearbeiten-Fenster der Waschküche: zeigt die Räume der Gruppe, speichert Ansprechperson und Vertretung
    stift = next(e for e in user.find(kind=ui.button).elements if 'z-bearbeiten' in e.classes
                 and any(getattr(k, 'text', '').endswith('Waschküche') for k in e.parent_slot.parent.default_slot.children))
    UserInteraction(user, {stift}, None).click()
    await user.should_see('Räume der Gruppe Hausmeisterei')
    wahl = {e.options.get(''): e for e in user.find(kind=ui.select).elements if isinstance(e.options, dict)}
    haupt = next(e for k, e in wahl.items() if (k or '').startswith('– aus den Rollen'))
    vertretung = wahl['– keine –']
    assert (haupt.value, vertretung.value) == ('jonas', 'mira')
    haupt.value, vertretung.value = 'ben', ''
    user.find('Speichern').click()
    ks = store.kontakt_stand('Hausmeisterei')
    assert (ks['person_id'], ks['deputy_id']) == ('ben', None)
    await user.should_see('Ben Beispiel')
