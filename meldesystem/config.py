"""Einstellungen aus Umgebungsvariablen. Alle Werte haben Voreinstellungen, damit die App ohne
Konfiguration lokal startet (Probebetrieb ohne Anmeldung, ohne Email und Matrix)."""
import json
import os
from pathlib import Path


def _bool(name: str, default: bool = False) -> bool:
    v = os.environ.get(name)
    return default if v is None or v == '' else v.strip().lower() in ('1', 'true', 'yes', 'ja', 'on')


def _list(name: str, default: str = '') -> list[str]:
    return [x.strip() for x in os.environ.get(name, default).split(',') if x.strip()]


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def _json(name: str) -> dict:
    try:
        return json.loads(os.environ.get(name) or '{}')
    except json.JSONDecodeError:
        return {}


class Settings:
    def __init__(self) -> None:
        e = os.environ.get
        # Allgemein
        self.public_url = e('PUBLIC_URL', 'http://localhost:8080').rstrip('/')
        self.host = e('HOST', '0.0.0.0')
        self.port = _int('PORT', 8080)
        self.data_dir = Path(e('DATA_DIR', './data'))
        self.max_upload_mb = _int('MAX_UPLOAD_MB', 25)
        self.session_secret = e('SESSION_SECRET', '')
        self.backup_keep = _int('BACKUP_KEEP', 10)  # Sicherungen vor Migrationen

        # Anmeldung über authentik (OpenID Connect)
        self.auth_enabled = _bool('AUTH_ENABLED', False)
        self.oidc_issuer = e('OIDC_ISSUER', 'https://auth.treibhausdonaufeld.at/application/o/meldesystem/').rstrip('/') + '/'
        self.oidc_client_id = e('OIDC_CLIENT_ID', '')
        self.oidc_client_secret = e('OIDC_CLIENT_SECRET', '')
        self.oidc_scopes = e('OIDC_SCOPES', 'openid email profile')
        # Ohne Anmeldung: Personenwechsel und Beispieldaten (nur zum Ausprobieren!)
        self.dev_mode = not self.auth_enabled and _bool('DEV_MODE', True)
        self.seed_examples = self.dev_mode and _bool('SEED_EXAMPLES', False)  # ohne Beispieldaten startet die App leer

        # Organisationsstruktur (log.treibhausdonaufeld.at, Nextcloud-Bot)
        self.org_api_url = e('ORG_API_URL', '').rstrip('/')
        self.org_api_token = e('ORG_API_TOKEN', '')
        self.org_sync_minutes = _int('ORG_SYNC_MINUTES', 60)
        self.hausmeisterei_groups = _list('HAUSMEISTEREI_GROUPS', 'Hausmeisterei')
        # Raum -> zuständige Gruppe, z. B. {"Werkstatt": "Raumteam Werkstatt"}; ergänzt die automatische Zuordnung
        self.room_groups: dict[str, str] = _json('ROOM_GROUPS')
        self.matrix_user_template = e('MATRIX_USER_TEMPLATE', '@{username}:treibhausdonaufeld.at')
        self.email_template = e('EMAIL_TEMPLATE', '')  # z. B. "{username}@treibhausdonaufeld.at"

        # Email (SMTP zum Senden, IMAP zum Empfangen)
        self.mail_from = e('MAIL_FROM', 'hausmeisterei@treibhausdonaufeld.at')
        self.mail_from_name = e('MAIL_FROM_NAME', 'Hausmeisterei Treibhaus Donaufeld')
        self.smtp_host = e('SMTP_HOST', '')
        self.smtp_port = _int('SMTP_PORT', 587)
        self.smtp_user = e('SMTP_USER', '')
        self.smtp_password = e('SMTP_PASSWORD', '')
        self.smtp_security = e('SMTP_SECURITY', 'starttls').lower()  # starttls | ssl | none
        self.imap_host = e('IMAP_HOST', '')
        self.imap_port = _int('IMAP_PORT', 993)
        self.imap_user = e('IMAP_USER', '')
        self.imap_password = e('IMAP_PASSWORD', '')
        self.imap_folder = e('IMAP_FOLDER', 'INBOX')
        self.imap_done_folder = e('IMAP_DONE_FOLDER', '')
        self.imap_poll_seconds = _int('IMAP_POLL_SECONDS', 60)
        self.mail_plus_addressing = _bool('MAIL_PLUS_ADDRESSING', False)
        self.hv_email = e('HV_EMAIL', '')
        self.hv_name = e('HV_NAME', 'Hausverwaltung')
        self.hv_addresses = [a.lower() for a in _list('HV_ADDRESSES', self.hv_email)]
        self.hv_domains = [d.lower().lstrip('@') for d in _list('HV_DOMAINS')]
        # Generalunternehmer und Baufirmen: Absender-Domains und Namensteile, für die Farbe im Verlauf
        self.gu_domains = [d.lower().lstrip('@') for d in _list('GU_DOMAINS')]
        self.gu_namen = [n.lower() for n in _list('GU_NAMEN', 'ARGE,Schanze,Sedlak')]
        self.mail_inbound_known_only = _bool('MAIL_INBOUND_KNOWN_ONLY', True)
        self.inbound_token = e('INBOUND_TOKEN', '')

        # Matrix
        self.matrix_homeserver = e('MATRIX_HOMESERVER', '').rstrip('/')
        self.matrix_token = e('MATRIX_ACCESS_TOKEN', '')
        self.matrix_room = e('MATRIX_ROOM', '').strip()  # leer: keine Meldungen aus Matrix, nur Versand
        self.matrix_reply = _bool('MATRIX_REPLY', True)
        # Matrix-Kanal einer Gruppe, wenn die Organisations-API keinen liefert ({name} = Gruppenname, Leer- und
        # Sonderzeichen werden zu „-“); leer = kein Fallback
        self.matrix_group_room_template = e('MATRIX_GROUP_ROOM_TEMPLATE', '#{name}:treibhausdonaufeld.at').strip()

        # Putzsystem (docs/putzsystem-plan.md); einige Werte sind Startwerte, die UG Reinigung ändert sie in der App
        self.putz_enabled = _bool('PUTZ_ENABLED', True)
        self.putz_groups = _list('PUTZ_GROUPS', 'UG Reinigung')
        self.putz_mitglieder_gruppe = e('PUTZ_MITGLIEDER_GRUPPE', 'Mitglieder').strip()
        self.putz_vorlauf_tage = _int('PUTZ_VORLAUF_TAGE', 7)
        self.putz_horizont_tage = _int('PUTZ_HORIZONT_TAGE', 14)
        self.putz_erinnerung_uhrzeit = _int('PUTZ_ERINNERUNG_UHRZEIT', 7)
        self.putz_gruppe_tage = _int('PUTZ_GRUPPE_TAGE', 3)
        self.putz_ueberfaellig_anteil = min(0.95, max(0.05, _float('PUTZ_UEBERFAELLIG_ANTEIL', 0.5)))
        self.putz_pause_max_wochen = _int('PUTZ_PAUSE_MAX_WOCHEN', 12)
        self.putz_lager_raum = e('PUTZ_LAGER_RAUM', 'Viertelkammer').strip()
        # Startwert: automatisches Anlegen und Verteilen der Dienste (zum Start aus; die UG Reinigung schaltet es in der App ein)
        self.putz_automatik = _bool('PUTZ_AUTOMATIK', False)

        # Zeitplan
        self.scheduler_seconds = _int('SCHEDULER_SECONDS', 60)
        self.background = _bool('BACKGROUND', True)

        # Fehlerberichte an Sentry (leerer DSN = aus)
        self.sentry_dsn = e('SENTRY_DSN', '').strip()
        self.sentry_environment = e('SENTRY_ENVIRONMENT', 'production').strip()
        self.sentry_release = e('SENTRY_RELEASE', '').strip()
        self.sentry_traces_sample_rate = _float('SENTRY_TRACES_SAMPLE_RATE', 0.0)

    @property
    def sentry_enabled(self) -> bool:
        return bool(self.sentry_dsn)

    @property
    def smtp_enabled(self) -> bool:
        return bool(self.smtp_host)

    @property
    def imap_enabled(self) -> bool:
        return bool(self.imap_host and self.imap_user)

    @property
    def matrix_enabled(self) -> bool:
        return bool(self.matrix_homeserver and self.matrix_token)


settings = Settings()
