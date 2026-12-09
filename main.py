"""Start ohne -m (wird auch von den NiceGUI-Tests benutzt): python main.py – gleichwertig zu python -m meldesystem."""
import sys

# Die NiceGUI-Tests führen diese Datei je Test neu aus und entfernen dazwischen alle Seiten:
# die Module mit Seiten und Routen neu laden (Einstellungen und Datenbank bleiben).
for _name in [m for m in sys.modules if m in ('meldesystem.__main__', 'meldesystem.main', 'meldesystem.auth') or m.startswith('meldesystem.ui')]:
    del sys.modules[_name]

from meldesystem.__main__ import starten  # noqa: E402

if __name__ in {'__main__', '__mp_main__'}:
    starten()
