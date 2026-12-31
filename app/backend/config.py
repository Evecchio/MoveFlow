from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

APP_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = APP_DIR / ".env"
if os.getenv("SKIP_DOTENV") != "1":
    if ENV_FILE.exists():
        load_dotenv(ENV_FILE)
    else:
        load_dotenv()


def _bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "si", "on"}


def _int(name: str, default: int = 0) -> int:
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def normalize_phone(phone: str | None) -> str:
    if not phone:
        return ""
    return "".join(ch for ch in str(phone) if ch.isdigit())


class Settings:
    APP_NAME: str = "Monit Tour — Central Operativa 24/7"
    APP_DIR: Path = APP_DIR
    DATA_DIR: Path = APP_DIR / "data"
    BACKUPS_DIR: Path = APP_DIR / "backups"
    UPLOADS_DIR: Path = APP_DIR / "data" / "uploads"

    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(APP_DIR / 'data' / 'monit_tour.db').as_posix()}",
    )

    BACKEND_HOST: str = os.getenv("BACKEND_HOST", "0.0.0.0")
    BACKEND_PORT: int = _int("BACKEND_PORT", 8000)
    PUBLIC_URL: str = os.getenv("PUBLIC_URL", "http://localhost:8000").rstrip("/")

    # App Android nativa (TWA) distribuida sin Google Play
    ANDROID_DIR: Path = APP_DIR / "data" / "android"
    ANDROID_PACKAGE_ID: str = os.getenv("ANDROID_PACKAGE_ID", "ar.com.monittour.central").strip()
    ANDROID_SHA256_FINGERPRINTS: str = os.getenv("ANDROID_SHA256_FINGERPRINTS", "").strip()

    # Auth CRM
    ADMIN_EMAIL: str = os.getenv("ADMIN_EMAIL", "sergio@monit-tour.com.ar")
    ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "monit2026")
    SECRET_KEY: str = os.getenv("SECRET_KEY", "monit-tour-local-secret-change-me")

    # IA (Gemini)
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    AI_AUTO_REPLY_ENABLED: bool = _bool("AI_AUTO_REPLY_ENABLED", True)

    # Telegram Bot API (Long Polling por defecto en local)
    TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    TELEGRAM_GROUP_ID: str = os.getenv("TELEGRAM_GROUP_ID", "").strip()
    TELEGRAM_GROUP_ENABLED: bool = _bool("TELEGRAM_GROUP_ENABLED", False)
    TELEGRAM_USE_POLLING: bool = _bool("TELEGRAM_USE_POLLING", True)
    SERGIO_TELEGRAM_CHAT_ID: str = os.getenv("SERGIO_TELEGRAM_CHAT_ID", "").strip()

    # WhatsApp QR Bridge (Node + Baileys)
    WA_BRIDGE_URL: str = os.getenv("WA_BRIDGE_URL", "http://127.0.0.1:3001").rstrip("/")
    WA_ALLOWLIST_ONLY: bool = _bool("WA_ALLOWLIST_ONLY", True)
    WA_ALLOWED_NUMBERS: str = os.getenv("WA_ALLOWED_NUMBERS", "").strip()

    # Operación Monit Tour
    CENTRAL_ENABLED: bool = _bool("CENTRAL_ENABLED", True)
    SERGIO_PHONE: str = normalize_phone(os.getenv("SERGIO_PHONE", ""))
    OWNER_NOTIFY_CHANNEL: str = os.getenv("OWNER_NOTIFY_CHANNEL", "solo_app").strip().lower()
    INBOUND_CHANNEL: str = os.getenv("INBOUND_CHANNEL", "whatsapp").strip().lower()  # whatsapp | telegram | ambos
    INBOUND_FILTER_MODE: str = os.getenv("INBOUND_FILTER_MODE", "todos").strip().lower()  # todos | palabras_clave | solo_prueba
    INBOUND_FILTER_KEYWORDS: str = os.getenv(
        "INBOUND_FILTER_KEYWORDS",
        "traslado, ezeiza, aeroparque, viaje, presupuesto, transfer, remis, aeropuerto",
    ).strip()
    INBOUND_ALLOWED_CONTACTS: str = os.getenv("INBOUND_ALLOWED_CONTACTS", "").strip()
    GOOGLE_REVIEWS_URL: str = os.getenv(
        "GOOGLE_REVIEWS_URL",
        "https://g.page/r/monit-tour-buenos-aires/review",
    ).strip()
    NIGHT_SURCHARGE_START: int = _int("NIGHT_SURCHARGE_START", 22)
    NIGHT_SURCHARGE_END: int = _int("NIGHT_SURCHARGE_END", 6)
    SPECIAL_TRIP_KM_THRESHOLD: int = _int("SPECIAL_TRIP_KM_THRESHOLD", 50)
    REQUIRE_SERGIO_PREAPPROVAL_ALL: bool = _bool("REQUIRE_SERGIO_PREAPPROVAL_ALL", True)
    DRIVER_ACCEPT_TIMEOUT_MINUTES: int = _int("DRIVER_ACCEPT_TIMEOUT_MINUTES", 15)
    DRIVER_DISPATCH_CHANNEL: str = os.getenv("DRIVER_DISPATCH_CHANNEL", "whatsapp").strip().lower()
    FLIGHT_API_KEY: str = os.getenv("FLIGHT_API_KEY", "").strip()

    @property
    def allowed_numbers_list(self) -> list[str]:
        nums = [normalize_phone(x) for x in self.WA_ALLOWED_NUMBERS.split(",")]
        return [n for n in nums if n]


settings = Settings()
settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
settings.BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
settings.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
settings.ANDROID_DIR.mkdir(parents=True, exist_ok=True)
