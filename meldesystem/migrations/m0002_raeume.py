"""Räume und Orte im Haus mit Symbol und Bereich (aus dem Prototyp). Zuständige Gruppen kommen aus der
Organisations-API, aus ROOM_GROUPS oder werden von der Hausmeisterei unter „Räume“ gesetzt."""

BEREICHE = [
    ('Wohnungen', 'top', [('Wohnung', '🏠'), ('Balkon', '🪴')]),
    ('Eingänge, Stiegenhaus & Geschosslager', 'common', [('Haustür vorne', '🔑'), ('Haustür hinten', '🔑'), ('Stiegenhaus', '🪜'), ('Gang Stiege', '🚪'),
                                                         ('Geschosslager', '📦'), *[(f'Gang Stock {n}', '🚪') for n in range(1, 10)]]),
    ('Bewegungsraum, Ruheraum & Sauna', 'common', [('Bewegungsraum', '🤸'), ('Ruheraum', '🛋️'), ('Sauna', '🧖')]),
    ('Werkstatt, Waschküche & Einlagerung', 'common', [('Werkstatt', '🔧'), ('Waschküche', '🧺'), ('Einlagerungsraum', '📦'), ('Lager', '📦')]),
    ('Fahrräder', 'common', [('Fahrradkeller', '🚲'), ('Fahrradkäfig Erdgeschoss', '🚲')]),
    ('Multifunktionsraum, Küche & Galerie', 'common', [('Multifunktionsraum', '🎪'), ('Quartiersküche', '🍲'), ('Galerie', '🖼️'), ('Speis', '🥫'),
                                                       ('Viertelraum', '🏘️'), ('Foodcoop', '🥕')]),
    ('Freiraum & Garten', 'common', [('Außenbereich', '🌳'), ('Garten', '🌻')]),
    ('Gästezimmer & Bibliothek', 'common', [('Gästezimmer', '🛏️'), ('Bibliothek', '📚')]),
    ('Kochen & Spielen', 'common', [('Gemeinschaftsküche', '🍳'), ('Spielraum', '🧸')]),
    ('Jugendraum', 'common', [('Jugendraum', '🎧')]),
    ('Sonstiges', 'other', [('Sonstiges', '📍')]),
]


def up(conn):
    sort = 0
    for bereich, art, raeume in BEREICHE:
        for name, icon in raeume:
            sort += 1
            conn.execute('INSERT OR IGNORE INTO rooms(name, icon, kind, area, sort) VALUES (?,?,?,?,?)', (name, icon, art, bereich, sort))
