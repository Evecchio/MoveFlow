from __future__ import annotations

import hashlib
import hmac
import secrets
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from backend.config import normalize_phone, settings
from backend.database import Base, SessionLocal, engine
from backend.models import (
    AgentMessage,
    AgentPendingAction,
    AgentThread,
    AppSetting,
    Driver,
    PricingRule,
    Tenant,
    TenantBotConfig,
    User,
)


def _ensure_columns() -> None:
    """Agrega columnas nuevas de forma segura sobre bases SQLite/PostgreSQL existentes."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    migrations = [
        ("drivers", "vehicle_model", "VARCHAR(120)"),
        ("drivers", "license_plate", "VARCHAR(40)"),
        ("drivers", "preferred_channel", "VARCHAR(30) DEFAULT 'default' NOT NULL"),
        ("bookings", "driver_accepted_at", "TIMESTAMP"),
        ("bookings", "driver_progress", "VARCHAR(40)"),
        ("bookings", "en_camino_at", "TIMESTAMP"),
        ("bookings", "arrived_pickup_at", "TIMESTAMP"),
        ("bookings", "on_board_at", "TIMESTAMP"),
        ("bookings", "completed_at", "TIMESTAMP"),
        ("bookings", "driver_timeout_alerted", "BOOLEAN DEFAULT 0 NOT NULL"),
        ("bookings", "rejected_driver_ids", "VARCHAR(255)"),
        # Multi-tenant MoveFlow (todos los registros previos de Monit Tour pasan a tenant_id=1)
        ("users", "tenant_id", "INTEGER DEFAULT 1 NOT NULL"),
        ("pricing_rules", "tenant_id", "INTEGER DEFAULT 1 NOT NULL"),
        ("drivers", "tenant_id", "INTEGER DEFAULT 1 NOT NULL"),
        ("customers", "tenant_id", "INTEGER DEFAULT 1 NOT NULL"),
        ("bookings", "tenant_id", "INTEGER DEFAULT 1 NOT NULL"),
        ("push_subscriptions", "tenant_id", "INTEGER DEFAULT 1 NOT NULL"),
        # CRM Comercial MoveFlow v1.2.0
        ("customers", "email", "VARCHAR(180)"),
        ("customers", "company", "VARCHAR(140)"),
        ("customers", "tags", "VARCHAR(255) DEFAULT ''"),
        ("customers", "notes", "TEXT DEFAULT ''"),
    ]
    with engine.begin() as conn:
        for table_name, col_name, col_type in migrations:
            if table_name not in tables:
                continue
            existing = {c["name"] for c in inspector.get_columns(table_name)}
            if col_name not in existing:
                conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}"))


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return f"pbkdf2_sha256${salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt, expected = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
        return hmac.compare_digest(actual, expected)
    except ValueError:
        return False


DEFAULT_PRICING_RULES = [
    # Ezeiza (EZE)
    ("CABA <-> Ezeiza (EZE)", "auto", 48000.0, 1200.0, "ARS"),
    ("CABA <-> Ezeiza (EZE)", "minivan", 76000.0, 1650.0, "ARS"),
    ("CABA <-> Ezeiza (EZE)", "combi_19", 155000.0, 2400.0, "ARS"),
    # Aeroparque (AEP)
    ("CABA <-> Aeroparque (AEP)", "auto", 24000.0, 1100.0, "ARS"),
    ("CABA <-> Aeroparque (AEP)", "minivan", 39000.0, 1500.0, "ARS"),
    ("CABA <-> Aeroparque (AEP)", "combi_19", 89000.0, 2200.0, "ARS"),
    # Puerto de Buenos Aires / Buquebus
    ("CABA <-> Puerto / Buquebus", "auto", 22000.0, 1100.0, "ARS"),
    ("CABA <-> Puerto / Buquebus", "minivan", 36000.0, 1500.0, "ARS"),
    ("CABA <-> Puerto / Buquebus", "combi_19", 82000.0, 2200.0, "ARS"),
    # Urbano CABA
    ("Traslado Urbano CABA", "auto", 19000.0, 1000.0, "ARS"),
    ("Traslado Urbano CABA", "minivan", 32000.0, 1400.0, "ARS"),
    ("Traslado Urbano CABA", "combi_19", 78000.0, 2100.0, "ARS"),
    # GBA (hasta 50 km)
    ("GBA Norte / Oeste / Sur", "auto", 38000.0, 1300.0, "ARS"),
    ("GBA Norte / Oeste / Sur", "minivan", 62000.0, 1750.0, "ARS"),
    ("GBA Norte / Oeste / Sur", "combi_19", 135000.0, 2500.0, "ARS"),
    # Adicionales
    ("Parada Extra", "auto", 6500.0, 0.0, "ARS"),
    ("Parada Extra", "minivan", 9000.0, 0.0, "ARS"),
    ("Parada Extra", "combi_19", 14000.0, 0.0, "ARS"),
    ("Recargo Nocturno (22-06 hs)", "auto", 7000.0, 0.0, "ARS"),
    ("Recargo Nocturno (22-06 hs)", "minivan", 10000.0, 0.0, "ARS"),
    ("Recargo Nocturno (22-06 hs)", "combi_19", 18000.0, 0.0, "ARS"),
]


DEFAULT_DRIVERS = [
    ("Carlos Méndez (Chofer Demo)", settings.SERGIO_PHONE or "5491100000001", "", "auto"),
    ("Martín Gómez (Minivan Demo)", settings.SERGIO_PHONE or "5491100000002", "", "minivan"),
]


def seed_tenant_pricing(db: Session, tenant_id: int, currency: str = "ARS") -> None:
    for zone, vehicle, base_price, per_km, _cur in DEFAULT_PRICING_RULES:
        db.add(
            PricingRule(
                tenant_id=tenant_id,
                zone_or_service=zone,
                vehicle_type=vehicle,
                base_price=base_price,
                per_km_extra=per_km,
                currency=currency,
            )
        )


def init_db_and_seed(db: Session | None = None) -> None:
    Base.metadata.create_all(bind=engine)
    _ensure_columns()
    own_session = db is None
    if own_session:
        db = SessionLocal()
    try:
        default_tenant = db.query(Tenant).filter(Tenant.id == 1).first()
        if not default_tenant:
            default_tenant = Tenant(
                id=1,
                slug="monit-tour",
                name="Monit Tour",
                accent_color="#22C55E",
                currency="ARS",
                plan_status="active",
            )
            db.add(default_tenant)
            db.flush()

        admin = db.query(User).filter(User.email == settings.ADMIN_EMAIL).first()
        if not admin:
            db.add(
                User(
                    tenant_id=1,
                    email=settings.ADMIN_EMAIL,
                    password_hash=hash_password(settings.ADMIN_PASSWORD),
                    role="superadmin",
                )
            )

        if db.query(PricingRule).filter(PricingRule.tenant_id == 1).count() == 0:
            seed_tenant_pricing(db, tenant_id=1, currency="ARS")

        if db.query(Driver).filter(Driver.tenant_id == 1).count() == 0:
            for name, phone, tg_id, vehicle in DEFAULT_DRIVERS:
                db.add(
                    Driver(
                        tenant_id=1,
                        name=name,
                        phone=phone,
                        telegram_chat_id=tg_id or None,
                        vehicle_type=vehicle,
                        active=True,
                    )
                )

        db.commit()
        load_persisted_settings(db)
    finally:
        if own_session:
            db.close()


def load_persisted_settings(db: Session) -> None:
    """Aplica sobre `settings` los ajustes guardados en SQLite para sobrevivir reinicios."""
    rows = {r.key: r.value for r in db.query(AppSetting).all()}
    if not rows:
        return
    if "company_name" in rows and rows["company_name"].strip():
        settings.APP_NAME = rows["company_name"].strip()
    if "central_enabled" in rows:
        settings.CENTRAL_ENABLED = rows["central_enabled"].lower() in {"1", "true", "yes", "si", "on"}
    if "sergio_phone" in rows:
        settings.SERGIO_PHONE = normalize_phone(rows["sergio_phone"])
    if "sergio_telegram_chat_id" in rows:
        settings.SERGIO_TELEGRAM_CHAT_ID = rows["sergio_telegram_chat_id"].strip()
    if "owner_notify_channel" in rows and rows["owner_notify_channel"] in {"solo_app", "whatsapp", "telegram", "whatsapp_y_telegram"}:
        settings.OWNER_NOTIFY_CHANNEL = rows["owner_notify_channel"]
    if "inbound_channel" in rows and rows["inbound_channel"] in {"whatsapp", "telegram", "ambos"}:
        settings.INBOUND_CHANNEL = rows["inbound_channel"]
    if "inbound_filter_mode" in rows and rows["inbound_filter_mode"] in {"todos", "palabras_clave", "solo_prueba"}:
        settings.INBOUND_FILTER_MODE = rows["inbound_filter_mode"]
    if "inbound_filter_keywords" in rows:
        settings.INBOUND_FILTER_KEYWORDS = rows["inbound_filter_keywords"].strip()
    if "inbound_allowed_contacts" in rows:
        settings.INBOUND_ALLOWED_CONTACTS = rows["inbound_allowed_contacts"].strip()
    if "telegram_group_enabled" in rows:
        settings.TELEGRAM_GROUP_ENABLED = rows["telegram_group_enabled"].lower() in {"1", "true", "yes", "si", "on"}
    if "telegram_group_id" in rows:
        settings.TELEGRAM_GROUP_ID = rows["telegram_group_id"].strip()
    if "ai_auto_reply_enabled" in rows:
        settings.AI_AUTO_REPLY_ENABLED = rows["ai_auto_reply_enabled"].lower() in {"1", "true", "yes", "si", "on"}
    if "gemini_model" in rows and rows["gemini_model"].strip():
        settings.GEMINI_MODEL = rows["gemini_model"].strip()
    if "google_reviews_url" in rows and rows["google_reviews_url"].strip():
        settings.GOOGLE_REVIEWS_URL = rows["google_reviews_url"].strip()
    if "driver_dispatch_channel" in rows and rows["driver_dispatch_channel"] in {"whatsapp", "whatsapp_y_telegram", "telegram"}:
        settings.DRIVER_DISPATCH_CHANNEL = rows["driver_dispatch_channel"]
    if "require_sergio_preapproval_all" in rows:
        settings.REQUIRE_SERGIO_PREAPPROVAL_ALL = rows["require_sergio_preapproval_all"].lower() in {"1", "true", "yes", "si"}
    for key, attr, lo, hi in (
        ("special_trip_km_threshold", "SPECIAL_TRIP_KM_THRESHOLD", 5, 500),
        ("night_surcharge_start", "NIGHT_SURCHARGE_START", 0, 23),
        ("night_surcharge_end", "NIGHT_SURCHARGE_END", 0, 23),
        ("driver_accept_timeout_minutes", "DRIVER_ACCEPT_TIMEOUT_MINUTES", 2, 120),
    ):
        if key in rows:
            try:
                val = int(rows[key])
                if lo <= val <= hi:
                    setattr(settings, attr, val)
            except ValueError:
                pass


if __name__ == "__main__":
    init_db_and_seed()
    print("Base de datos inicializada y seed aplicado correctamente.")
