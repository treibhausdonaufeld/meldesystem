"""Kleine Lücken aus dem Abgleich mit dem Prototyp (12.12.2026): Marke nach Abschluss durch die meldende Person,
fester Spruch im Erfolgsbanner, Hinweis zur Fassung bei der HV, Kontakte im Verlauf und Gesprächsprotokoll kopierbar."""
import zlib

from nicegui.testing import User

from meldesystem import store
from meldesystem.domain import ERFOLG_SPRUECHE, erfolg_spruch, kontakt_teile

SUCHE = '🔍 Suchen nach Top, Name, Ort, Nummer, Schaden oder „GU“ …'


def test_spruch_fest_je_meldung() -> None:
    """Gleiche Nummer, gleicher Spruch, auch nach einem Neustart (keine zufällige hash()-Streuung)."""
    assert erfolg_spruch('2026-12-052') == ERFOLG_SPRUECHE[zlib.crc32(b'2026-12-052') % len(ERFOLG_SPRUECHE)]
    assert {erfolg_spruch(f'2026-12-{n:03d}') for n in range(1, 60)} <= set(ERFOLG_SPRUECHE)


def test_kontakt_teile() -> None:
    text = 'Ersatz: Karl, Tel. 0660 000 00 05, karl@example.org oder @karl:treibhaus.example. Meldung 2026-12-052 vom 01.12.2026, HV-48213'
    teile = kontakt_teile(text)
    assert [s for s, k in teile if k] == ['0660 000 00 05', 'karl@example.org', '@karl:treibhaus.example']
    assert ''.join(s for s, _ in teile) == text
    assert kontakt_teile('Meldung erstellt.') == [('Meldung erstellt.', False)]
    assert kontakt_teile('') == [('', False)]
    assert [s for s, k in kontakt_teile('Rückruf unter +43 1 234 56 78 bitte') if k] == ['+43 1 234 56 78']


async def test_marke_nach_abschluss_durch_melder(user: User, umgebung) -> None:
    t = store.meldung_anlegen(store.person('mira'), 'Licht in der Waschküche', 'Geht nicht an', 'Waschküche', 2)
    store.abschliessen_durch_melder(store.meldung(t['id']), store.person('mira'), 'Danke!')
    assert store.frisch_abgeschlossen(store.meldung(t['id']))
    await user.open('/hm')
    await user.should_see('✓ 1 neu')
    user.find(SUCHE).type(t['id'])
    await user.should_see('✓ Von MelderIn abgeschlossen')
    store.als_gesehen(store.meldung(t['id']))  # die Hausmeisterei hat die Meldung geöffnet
    assert not store.frisch_abgeschlossen(store.meldung(t['id']))


async def test_hinweis_hv_hat_fruehere_fassung(user: User, umgebung) -> None:
    t = store.meldung_anlegen(store.person('mira'), 'Fenster klemmt', 'Lässt sich nicht kippen', 'Wohnung', 2)
    store.get_db().x('UPDATE tickets SET hv_mail_sent=1 WHERE id=?', (t['id'],))
    await user.open(f'/meldung/{t["id"]}')
    user.find('✏️ Bearbeiten').click()
    await user.should_see('Die Hausverwaltung hat noch die frühere Fassung', retries=5)


async def test_kontakte_im_gespraechsprotokoll(user: User, umgebung) -> None:
    t = store.meldung_anlegen(store.person('mira'), 'Heizung kalt', 'Seit gestern', 'Wohnung', 1)
    store.gespraech_eintragen(store.meldung(t['id']), store.person('jonas'), 'Firma', 'Firma Muster', '0660 123 45 67',
                              'Termin am Montag, Rückfragen an buero@muster.example')
    await user.open(f'/meldung/{t["id"]}')
    await user.should_see('Tel. 0660 123 45 67 📋')
    await user.should_see('buero@muster.example 📋')
