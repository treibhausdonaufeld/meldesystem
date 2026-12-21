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
        self.auth_enabled = _bool('AUTH_ENABLED', True)  # Probebetrieb ohne Anmeldung nur ausdrücklich mit AUTH_ENABLED=false
        self.oidc_issuer = e('OIDC_ISSUER', 'https://auth.treibhausdonaufeld.at/application/o/meldesystem/').rstrip('/') + '/'
        self.oidc_client_id = e('OIDC_CLIENT_ID', '')
        self.oidc_client_secret = e('OIDC_CLIENT_SECRET', '')
        self.oidc_scopes = e('OIDC_SCOPES', 'openid email profile')
        # Lese-API für das Dashboard (/api/v1/me/issues): Bearer-Token von authentik (per Token-Exchange für diese App
        # ausgestellt). Geprüft werden Signatur (JWKS), Aussteller und Zielgruppe; Voreinstellung = eigener OIDC-Provider.
        self.api_enabled = _bool('API_ENABLED', True)
        self.api_issuer = e('API_ISSUER', self.oidc_issuer)
        self.api_audience = e('API_AUDIENCE', self.oidc_client_id)
        self.api_jwks_url = e('API_JWKS_URL', '')  # leer: aus {API_ISSUER}.well-known/openid-configuration
        self.api_algorithms = _list('API_ALGORITHMS', 'RS256,ES256')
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
        self.gu_namen = [n.lower() for n in _list('GU_NAMEN')]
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
        # Chat der Hausmeisterei für Fragen und Anliegen (Pille auf der Willkommensseite); leer = keine Pille
        self.hm_chat_url = e('HM_CHAT_URL', 'https://matrix.treibhausdonaufeld.at/#/room/#ug-hausmeisterei:treibhausdonaufeld.at').strip()

        # Sprachmodell (KI) über eine OpenAI-kompatible Schnittstelle, z. B. Mistral (EU) oder ein eigenes Modell mit Ollama.
        # Leer = keine KI: alles läuft wie bisher mit Textbausteinen und Wortsuche. Die KI macht nur Vorschläge.
        self.llm_base_url = e('LLM_BASE_URL', '').strip().rstrip('/')
        self.llm_model = e('LLM_MODEL', '').strip()
        self.llm_api_key = e('LLM_API_KEY', '').strip()
        self.llm_timeout = _float('LLM_TIMEOUT', 6.0)  # Sekunden; danach gilt die Lösung ohne KI
        self.llm_max_per_day = _int('LLM_MAX_PER_DAY', 300)  # Sicherung gegen Schleifen und unerwartete Kosten
        self.llm_match_threshold = _float('LLM_MATCH_THRESHOLD', 0.8)  # Abgleich: so sicher muss die KI sein, damit die App nachfragt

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
    def llm_enabled(self) -> bool:
        return bool(self.llm_base_url and self.llm_model)

    @property
    def matrix_enabled(self) -> bool:
        return bool(self.matrix_homeserver and self.matrix_token)


settings = Settings()
