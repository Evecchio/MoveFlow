from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from backend.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(80), unique=True, nullable=False, index=True)
    name = Column(String(140), nullable=False)
    logo_url = Column(String(500), nullable=True)
    accent_color = Column(String(16), nullable=False, default="#22C55E")
    currency = Column(String(10), nullable=False, default="ARS")
    timezone = Column(String(64), nullable=False, default="America/Argentina/Buenos_Aires")
    plan_status = Column(String(24), nullable=False, default="active")  # trial | active | suspended
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class TenantIntegration(Base):
    __tablename__ = "tenant_integrations"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    provider = Column(String(40), nullable=False, index=True)  # gemini | whatsapp | telegram | flights | reviews
    enabled = Column(Boolean, nullable=False, default=True)
    config_encrypted = Column(Text, nullable=False, default="")
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, default=1, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), nullable=False, default="admin")  # superadmin | owner | admin | operador
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class PricingRule(Base):
    __tablename__ = "pricing_rules"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, default=1, index=True)
    zone_or_service = Column(String(120), nullable=False, index=True)
    vehicle_type = Column(String(50), nullable=False, index=True)  # auto | minivan | combi_19
    base_price = Column(Float, nullable=False, default=0.0)
    per_km_extra = Column(Float, nullable=False, default=0.0)
    currency = Column(String(10), nullable=False, default="ARS")
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Driver(Base):
    __tablename__ = "drivers"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, default=1, index=True)
    name = Column(String(120), nullable=False)
    phone = Column(String(50), nullable=True)
    telegram_chat_id = Column(String(80), nullable=True)
    preferred_channel = Column(String(30), nullable=False, default="default")  # default | whatsapp | telegram | whatsapp_y_telegram
    vehicle_type = Column(String(50), nullable=False, default="auto")  # auto | minivan | combi_19
    vehicle_model = Column(String(120), nullable=True)
    license_plate = Column(String(40), nullable=True)
    active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    bookings = relationship("Booking", back_populates="driver")


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, default=1, index=True)
    session_id = Column(String(120), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=True)
    phone = Column(String(50), nullable=True, index=True)
    email = Column(String(180), nullable=True)
    company = Column(String(140), nullable=True)
    tags = Column(String(255), nullable=True, default="")
    notes = Column(Text, nullable=True, default="")
    channel = Column(String(30), nullable=False, default="web")  # web | whatsapp
    language = Column(String(10), nullable=False, default="es")  # es | en | pt
    telegram_topic_id = Column(Integer, nullable=True, index=True)
    ai_paused = Column(Boolean, nullable=False, default=False)
    awaiting_rating_booking_id = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    messages = relationship("Message", back_populates="customer", cascade="all, delete-orphan")
    bookings = relationship("Booking", back_populates="customer", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    sender = Column(String(30), nullable=False)  # client | bot | sergio
    channel = Column(String(30), nullable=False, default="web")  # web | whatsapp | telegram
    content = Column(Text, nullable=False)
    audio_url = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    customer = relationship("Customer", back_populates="messages")


class Booking(Base):
    __tablename__ = "bookings"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, default=1, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    # nueva_consulta | esperando_aprobacion | confirmada | en_curso | finalizada | cancelada
    status = Column(String(40), nullable=False, default="nueva_consulta", index=True)
    pickup_address = Column(String(255), nullable=True)
    destination = Column(String(255), nullable=True)
    stops = Column(Text, nullable=True)
    pickup_datetime = Column(String(80), nullable=True)
    passengers = Column(Integer, nullable=True)
    luggage_info = Column(String(255), nullable=True)
    large_bags = Column(Integer, nullable=True, default=0)
    pet = Column(Boolean, nullable=False, default=False)
    isofix = Column(Boolean, nullable=False, default=False)
    flight_number = Column(String(40), nullable=True)
    flight_status = Column(String(120), nullable=True)
    distance_km = Column(Float, nullable=True)
    service_zone = Column(String(120), nullable=True)
    vehicle_type = Column(String(50), nullable=True)  # auto | minivan | combi_19
    estimated_price = Column(Float, nullable=True)
    currency = Column(String(10), nullable=False, default="ARS")
    requires_approval = Column(Boolean, nullable=False, default=False)
    approval_reason = Column(String(255), nullable=True)
    approved_by_sergio = Column(Boolean, nullable=False, default=False)
    driver_id = Column(Integer, ForeignKey("drivers.id", ondelete="SET NULL"), nullable=True)
    dispatched_at = Column(DateTime(timezone=True), nullable=True)
    driver_accepted_at = Column(DateTime(timezone=True), nullable=True)
    driver_progress = Column(String(40), nullable=True)  # asignado | en_camino | en_puerta | pasajero_a_bordo | finalizado
    en_camino_at = Column(DateTime(timezone=True), nullable=True)
    arrived_pickup_at = Column(DateTime(timezone=True), nullable=True)
    on_board_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    driver_timeout_alerted = Column(Boolean, nullable=False, default=False)
    rejected_driver_ids = Column(String(255), nullable=True)
    confirmed_24h = Column(Boolean, nullable=False, default=False)
    confirmed_3h = Column(Boolean, nullable=False, default=False)
    return_datetime = Column(String(80), nullable=True)
    return_offer_sent = Column(Boolean, nullable=False, default=False)
    rating = Column(Integer, nullable=True)  # 1-5
    rating_requested = Column(Boolean, nullable=False, default=False)
    rating_comment = Column(Text, nullable=True)
    is_after_hours = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    customer = relationship("Customer", back_populates="bookings")
    driver = relationship("Driver", back_populates="bookings")


class AppSetting(Base):
    __tablename__ = "app_settings"

    key = Column(String(100), primary_key=True)
    value = Column(Text, nullable=False, default="")
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, default=1, index=True)
    endpoint = Column(Text, unique=True, nullable=False)
    p256dh = Column(String(255), nullable=False)
    auth = Column(String(255), nullable=False)
    user_agent = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class TenantBotConfig(Base):
    __tablename__ = "tenant_bot_configs"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    style_instructions = Column(Text, nullable=False, default="")
    concise_after_greeting = Column(Boolean, nullable=False, default=True)
    version = Column(Integer, nullable=False, default=1)
    previous_instructions = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AgentThread(Base):
    __tablename__ = "agent_threads"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(160), nullable=False, default="Nueva charla")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    messages = relationship("AgentMessage", back_populates="thread", cascade="all, delete-orphan")


class AgentMessage(Base):
    __tablename__ = "agent_messages"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    thread_id = Column(Integer, ForeignKey("agent_threads.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(24), nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    tool_calls_json = Column(Text, nullable=True)
    pending_action_id = Column(Integer, ForeignKey("agent_pending_actions.id", ondelete="SET NULL"), nullable=True)
    ui_action_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    thread = relationship("AgentThread", back_populates="messages")


class AgentPendingAction(Base):
    __tablename__ = "agent_pending_actions"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    thread_id = Column(Integer, ForeignKey("agent_threads.id", ondelete="CASCADE"), nullable=False, index=True)
    tool_name = Column(String(80), nullable=False)
    risk_level = Column(String(20), nullable=False, default="write")  # write | high
    args_json = Column(Text, nullable=False, default="{}")
    summary = Column(Text, nullable=False)
    preview_json = Column(Text, nullable=True)
    status = Column(String(24), nullable=False, default="pending", index=True)  # pending | confirmed | cancelled | expired
    result_json = Column(Text, nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
