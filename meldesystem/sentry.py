"""Fehlerberichte an Sentry. Ohne SENTRY_DSN bleibt Sentry vollständig aus."""
import logging

import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.logging import LoggingIntegration
from sentry_sdk.integrations.starlette import StarletteIntegration

from .config import settings

log = logging.getLogger('meldesystem.sentry')
_eingerichtet = False


def einrichten() -> bool:
    """Sentry einmalig initialisieren, sofern ein DSN in den Einstellungen steht."""
    global _eingerichtet
    if _eingerichtet:
        return True
    if not settings.sentry_dsn:
        return False
    try:
        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.sentry_environment or None,
            release=settings.sentry_release or None,
            traces_sample_rate=settings.sentry_traces_sample_rate,
            # Keine Benutzerdaten, Anfrage-/Antwortinhalte oder lokalen Variablen senden.
            data_collection={'user_info': False, 'http_bodies': [], 'stack_frame_variables': False},
            integrations=[
                StarletteIntegration(),
                FastApiIntegration(),
                # ERROR-Logs (auch aus Hintergrund-Threads) werden zu Sentry-Ereignissen,
                # INFO-Logs nur zu Breadcrumbs. Sentry-Logs bleiben aus.
                LoggingIntegration(level=None, event_level=logging.ERROR, breadcrumb_level=logging.INFO),
            ],
        )
    except Exception:  # noqa: BLE001  (Sentry darf den Start der App nie verhindern)
        log.exception('Sentry konnte nicht initialisiert werden')
        return False
    _eingerichtet = True
    log.info('Sentry aktiviert (Umgebung %s)', settings.sentry_environment or 'Standard')
    return True
