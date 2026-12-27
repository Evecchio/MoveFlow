from __future__ import annotations

import hashlib
import hmac
import secrets
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import Base, SessionLocal, engine
from backend.models import Driver, PricingRule, User


def _ensure_columns() -> None:
    """Agrega columnas nuevas de forma segura sobre bases SQLite/PostgreSQL existentes."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    migrations = [
        ("drivers", "vehicle_model", "VARCHAR(120)"),
        ("drivers", "license_plate", "VARCHAR(40)"),
        ("bookings", "driver_accepted_at", "TIMESTAMP"),
        ("bookings", "driver_timeout_alerted", "BOOLEAN DEFAULT 0 NOT NULL"),
        ("bookings", "rejected_driver_ids", "VARCHAR(255)"),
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


def init_db_and_seed(db: Session | None = None) -> None:
    Base.metadata.create_all(bind=engine)
    _ensure_columns()
    own_session = db is None
    if own_session:
        db = SessionLocal()
    try:
        admin = db.query(User).filter(User.email == settings.ADMIN_EMAIL).first()
        if not admin:
            db.add(
                User(
                    email=settings.ADMIN_EMAIL,
                    password_hash=hash_password(settings.ADMIN_PASSWORD),
                    role="admin",
                )
            )

        if db.query(PricingRule).count() == 0:
            for zone, vehicle, base_price, per_km, currency in DEFAULT_PRICING_RULES:
                db.add(
                    PricingRule(
                        zone_or_service=zone,
                        vehicle_type=vehicle,
                        base_price=base_price,
                        per_km_extra=per_km,
                        currency=currency,
                    )
                )

        if db.query(Driver).count() == 0:
            for name, phone, tg_id, vehicle in DEFAULT_DRIVERS:
                db.add(
                    Driver(
                        name=name,
                        phone=phone,
                        telegram_chat_id=tg_id or None,
                        vehicle_type=vehicle,
                        active=True,
                    )
                )

        db.commit()
    finally:
        if own_session:
            db.close()


if __name__ == "__main__":
    init_db_and_seed()
    print("Base de datos inicializada y seed aplicado correctamente.")
