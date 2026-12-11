"""python -m meldesystem – startet das Meldesystem."""
import os

from .config import settings

os.environ.setdefault('NICEGUI_STORAGE_PATH', str(settings.data_dir / '.nicegui'))

from . import sentry  # noqa: E402

sentry.einrichten()  # vor NiceGUI initialisieren, damit FastAPI-Anfragen erfasst werden

from nicegui import ui  # noqa: E402

from . import main  # noqa: E402


def starten() -> None:
    ui.run(host=settings.host, port=settings.port, title='Meldesystem Treibhaus Donaufeld', favicon=os.path.join(main.STATIC, 'favicon.svg'),
           dark=None, language='de', storage_secret=main.storage_secret(), reload=False, show=False, show_welcome_message=False,
           session_middleware_kwargs={'max_age': 30 * 24 * 3600, 'same_site': 'lax', 'https_only': settings.public_url.startswith('https://')})


if __name__ in {'__main__', '__mp_main__'}:
    starten()
