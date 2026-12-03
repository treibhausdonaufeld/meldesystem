"""Einstellungen aus Umgebungsvariablen. Alle Werte haben Voreinstellungen, damit die App ohne
Konfiguration lokal startet (ohne Anmeldung, ohne Email und Matrix)."""
import json
import os
from pathlib import Path


def _bool(name: str, default: bool = False) -> bool:
    v = os.environ.get(name)
    return default if v is None or v == "" else v.strip().lower() in ("1", "true", "yes", "ja", "on")


def _list(name: str, default: str = "") -> list[str]:
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


class Settings:
    def __init__(self) -> None:
        e = os.environ.get
        # Allgemein
        self.public_url = e("PUBLIC_URL", "http://localhost:8000").rstrip("/")
        self.data_dir = Path(e("DATA_DIR", "./data"))
        self.static_dir = Path(e("STATIC_DIR", str(Path(__file__).resolve().parents[2] / "prototyp")))
        self.max_upload_mb = _int("MAX_UPLOAD_MB", 25)
        self.session_secret = e("SESSION_SECRET", "")
        self.timezone = e("TZ", "Europe/Vienna")

        # Anmeldung über authentik (OpenID Connect)
        self.auth_enabled = _bool("AUTH_ENABLED", False)
        self.oidc_issuer = e("OIDC_ISSUER", "https://auth.treibhausdonaufeld.at/application/o/meldesystem/").rstrip("/") + "/"
        self.oidc_client_id = e("OIDC_CLIENT_ID", "")
        self.oidc_client_secret = e("OIDC_CLIENT_SECRET", "")
        self.oidc_scopes = e("OIDC_SCOPES", "openid email profile")
        # Ohne Anmeldung: Personenwechsel wie im Prototyp und Beispieldaten erlaubt (nur zum Ausprobieren!)
        self.dev_mode = not self.auth_enabled and _bool("DEV_MODE", True)

        # Organisationsstruktur (log.treibhausdonaufeld.at, Nextcloud-Bot)
        self.org_api_url = e("ORG_API_URL", "").rstrip("/")
        self.org_api_token = e("ORG_API_TOKEN", "")
        self.org_sync_minutes = _int("ORG_SYNC_MINUTES", 60)
        self.hausmeisterei_groups = _list("HAUSMEISTEREI_GROUPS", "Hausmeisterei")
        # z. B. {"RT1": "Raumteam 1", "PG Jugendraum": "PG Jugendraum"}; Rolle coordination = Ansprechperson, delegate = Vertretung
        self.raumteam_groups: dict[str, str] = json.loads(e("RAUMTEAM_GROUPS", "{}") or "{}")
        # Gruppenname, aus dem sich die Top-Nummer ergibt, z. B. "^Top (\\d+)$"
        self.top_group_regex = e("TOP_GROUP_REGEX", "")
        self.matrix_user_template = e("MATRIX_USER_TEMPLATE", "@{username}:treibhausdonaufeld.at")
        self.email_template = e("EMAIL_TEMPLATE", "")  # z. B. "{username}@treibhausdonaufeld.at"

        # Email (SMTP zum Senden, IMAP zum Empfangen)
        self.mail_from = e("MAIL_FROM", "hausmeisterei@treibhausdonaufeld.at")
        self.mail_from_name = e("MAIL_FROM_NAME", "Hausmeisterei Treibhaus Donaufeld")
        self.smtp_host = e("SMTP_HOST", "")
        self.smtp_port = _int("SMTP_PORT", 587)
        self.smtp_user = e("SMTP_USER", "")
        self.smtp_password = e("SMTP_PASSWORD", "")
        self.smtp_security = e("SMTP_SECURITY", "starttls").lower()  # starttls | ssl | none
        self.imap_host = e("IMAP_HOST", "")
        self.imap_port = _int("IMAP_PORT", 993)
        self.imap_user = e("IMAP_USER", "")
        self.imap_password = e("IMAP_PASSWORD", "")
        self.imap_folder = e("IMAP_FOLDER", "INBOX")
        self.imap_done_folder = e("IMAP_DONE_FOLDER", "")  # leer: nur als gelesen markieren
        self.imap_poll_seconds = _int("IMAP_POLL_SECONDS", 60)
        # Plus-Adresse je Ticket (hausmeisterei+07-2026-052@…), wenn der Mailserver das kann
        self.mail_plus_addressing = _bool("MAIL_PLUS_ADDRESSING", False)
        # Wer als Hausverwaltung gilt (Adressen und/oder Domains)
        self.hv_email = e("HV_EMAIL", "")
        self.hv_name = e("HV_NAME", "Hausverwaltung")
        self.hv_addresses = [a.lower() for a in _list("HV_ADDRESSES", self.hv_email)]
        self.hv_domains = [d.lower().lstrip("@") for d in _list("HV_DOMAINS")]
        # Neue Meldungen per Email nur von bekannten Personen annehmen (sonst landen sie im Posteingang)
        self.mail_inbound_known_only = _bool("MAIL_INBOUND_KNOWN_ONLY", True)

        # Matrix
        self.matrix_homeserver = e("MATRIX_HOMESERVER", "").rstrip("/")
        self.matrix_user = e("MATRIX_USER", "")
        self.matrix_token = e("MATRIX_ACCESS_TOKEN", "")
        self.matrix_room = e("MATRIX_ROOM", "#hausmeisterei:treibhausdonaufeld.at")
        self.matrix_reply = _bool("MATRIX_REPLY", True)

        # Zeitplan
        self.scheduler_seconds = _int("SCHEDULER_SECONDS", 60)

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
