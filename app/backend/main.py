from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Session, joinedload

from backend.config import normalize_phone, settings
from backend.database import SessionLocal, get_db
from backend.models import AppSetting, Booking, Customer, Driver, Message, PricingRule, PushSubscription, Tenant, User
from backend.seed import hash_password, init_db_and_seed, verify_password
from backend.services.moveflow_router import build_moveflow_router, serialize_tenant
from backend.services.agent_router import build_agent_router
from backend.services.ai_orchestrator import LAST_AI_DIAGNOSTIC, process_customer_turn, test_llm_connection
from backend.services.driver_recommender import recommend_driver
from backend.services.pricing_engine import format_ars
from backend.services.push_service import fire_push_async, get_vapid_public_key, save_subscription, send_push_to_all
from backend.services.scheduler import (
    build_weekly_metrics,
    send_weekly_summary,
    set_delivery_handler,
    start_scheduler,
    stop_scheduler,
    trigger_confirmation_reminder,
    trigger_flight_delay_alert,
    trigger_rating_request,
    trigger_return_offer_48h,
)
from backend.services.telegram_service import _persist_env_var, telegram_service
from backend.services.whatsapp_client import (
    build_wa_me_link,
    get_wa_status,
    logout_whatsapp,
    send_whatsapp_message,
    update_wa_allowlist,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("monit_tour.api")

FRONTEND_DIR = settings.APP_DIR / "frontend"


# ---------------------------------------------------------------------------
# Signed Bearer Token Auth (zero external JWT deps)
# ---------------------------------------------------------------------------
def create_access_token(email: str, role: str, ttl_seconds: int = 86400 * 7, tenant_id: int = 1) -> str:
    payload = json.dumps(
        {"sub": email, "role": role, "tid": int(tenant_id), "exp": int(time.time()) + ttl_seconds},
        separators=(",", ":"),
    ).encode()
    b64 = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    sig = hmac.new(settings.SECRET_KEY.encode(), b64.encode(), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_access_token(token: str) -> dict[str, Any] | None:
    try:
        b64, sig = token.split(".", 1)
        expected = hmac.new(settings.SECRET_KEY.encode(), b64.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        pad = "=" * (-len(b64) % 4)
        data = json.loads(base64.urlsafe_b64decode(b64 + pad).decode())
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return data
    except Exception:
        return None


def require_admin(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Autenticación requerida")
    token = authorization.split(" ", 1)[1].strip()
    claims = verify_access_token(token)
    if not claims:
        raise HTTPException(status_code=401, detail="Token inválido o expirado")
    user = db.query(User).filter(User.email == claims["sub"]).first()
    if not user:
        raise HTTPException(status_code=401, detail="Usuario no encontrado")
    return user


# ---------------------------------------------------------------------------
# WebSocket Connection Manager (Web Widget + Live CRM)
# ---------------------------------------------------------------------------
class ConnectionManager:
    def __init__(self) -> None:
        self.chat_sockets: dict[str, set[WebSocket]] = {}
        self.admin_sockets: dict[int, set[WebSocket]] = {}

    async def connect_chat(self, session_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self.chat_sockets.setdefault(session_id, set()).add(ws)

    def disconnect_chat(self, session_id: str, ws: WebSocket) -> None:
        sockets = self.chat_sockets.get(session_id)
        if sockets:
            sockets.discard(ws)
            if not sockets:
                self.chat_sockets.pop(session_id, None)

    async def connect_admin(self, ws: WebSocket, tenant_id: int = 1) -> None:
        await ws.accept()
        self.admin_sockets.setdefault(int(tenant_id), set()).add(ws)

    def disconnect_admin(self, ws: WebSocket, tenant_id: int | None = None) -> None:
        if tenant_id is not None:
            s = self.admin_sockets.get(int(tenant_id))
            if s:
                s.discard(ws)
            return
        for s in self.admin_sockets.values():
            s.discard(ws)

    async def send_to_session(self, session_id: str, payload: dict[str, Any]) -> None:
        dead = []
        for ws in list(self.chat_sockets.get(session_id, set())):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect_chat(session_id, ws)

    async def broadcast_admin(self, payload: dict[str, Any], tenant_id: int = 1) -> None:
        dead = []
        for ws in list(self.admin_sockets.get(int(tenant_id), set())):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect_admin(ws, tenant_id=tenant_id)


ws_manager = ConnectionManager()


# ---------------------------------------------------------------------------
# Serializers
# ---------------------------------------------------------------------------
def serialize_message(m: Message) -> dict[str, Any]:
    return {
        "id": m.id,
        "customer_id": m.customer_id,
        "sender": m.sender,
        "channel": m.channel,
        "content": m.content,
        "audio_url": m.audio_url,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


def serialize_customer(c: Customer, last_message: Message | None = None) -> dict[str, Any]:
    return {
        "id": c.id,
        "session_id": c.session_id,
        "name": c.name or (f"+{c.phone}" if c.phone else f"Visitante {c.session_id[:6]}"),
        "phone": c.phone,
        "channel": c.channel,
        "language": c.language,
        "telegram_topic_id": c.telegram_topic_id,
        "ai_paused": c.ai_paused,
        "wa_me_url": build_wa_me_link(c.phone, "Hola! Te escribimos desde Monit Tour.") if c.phone else None,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "last_message": serialize_message(last_message) if last_message else None,
    }


def serialize_booking(b: Booking, db: Session | None = None) -> dict[str, Any]:
    cust = b.customer
    drv = b.driver
    rec = None
    if db is not None and b.status in {"esperando_aprobacion", "presupuesto_enviado", "pendiente_despacho", "confirmada"}:
        rec = recommend_driver(db, b)
    return {
        "id": b.id,
        "customer_id": b.customer_id,
        "customer_name": (cust.name or cust.phone or cust.session_id[:8]) if cust else "Desconocido",
        "customer_phone": cust.phone if cust else None,
        "customer_channel": cust.channel if cust else "web",
        "customer_language": cust.language if cust else "es",
        "status": b.status,
        "pickup_address": b.pickup_address,
        "destination": b.destination,
        "stops": b.stops,
        "pickup_datetime": b.pickup_datetime,
        "passengers": b.passengers,
        "luggage_info": b.luggage_info,
        "large_bags": b.large_bags,
        "pet": b.pet,
        "isofix": b.isofix,
        "flight_number": b.flight_number,
        "flight_status": b.flight_status,
        "distance_km": b.distance_km,
        "service_zone": b.service_zone,
        "vehicle_type": b.vehicle_type,
        "estimated_price": b.estimated_price,
        "formatted_price": format_ars(b.estimated_price, b.currency),
        "currency": b.currency,
        "requires_approval": b.requires_approval,
        "approval_reason": b.approval_reason,
        "approved_by_sergio": b.approved_by_sergio,
        "driver_id": b.driver_id,
        "driver_name": drv.name if drv else None,
        "driver_phone": drv.phone if drv else None,
        "driver_vehicle_model": drv.vehicle_model if drv else None,
        "driver_license_plate": drv.license_plate if drv else None,
        "driver_recommendation": rec,
        "dispatched_at": b.dispatched_at.isoformat() if b.dispatched_at else None,
        "driver_accepted_at": b.driver_accepted_at.isoformat() if b.driver_accepted_at else None,
        "driver_progress": b.driver_progress,
        "en_camino_at": b.en_camino_at.isoformat() if b.en_camino_at else None,
        "arrived_pickup_at": b.arrived_pickup_at.isoformat() if b.arrived_pickup_at else None,
        "on_board_at": b.on_board_at.isoformat() if b.on_board_at else None,
        "completed_at": b.completed_at.isoformat() if b.completed_at else None,
        "driver_wa_me_url": build_wa_me_link(
            drv.phone if drv else None,
            f"🚘 Traslado Monit Tour #{b.id}: {b.pickup_address or 'Origen'} → {b.destination or 'Destino'} ({b.pickup_datetime or 'A coordinar'}). Respondé ACEPTO para confirmar.",
        ),
        "driver_timeout_alerted": b.driver_timeout_alerted,
        "confirmed_24h": b.confirmed_24h,
        "confirmed_3h": b.confirmed_3h,
        "return_datetime": b.return_datetime,
        "return_offer_sent": b.return_offer_sent,
        "rating": b.rating,
        "rating_requested": b.rating_requested,
        "rating_comment": b.rating_comment,
        "is_after_hours": b.is_after_hours,
        "wa_me_url": build_wa_me_link(
            cust.phone if cust else None,
            f"Hola! Te confirmamos desde Monit Tour tu traslado #{b.id}.",
        ),
        "created_at": b.created_at.isoformat() if b.created_at else None,
    }


def serialize_pricing(r: PricingRule) -> dict[str, Any]:
    return {
        "id": r.id,
        "zone_or_service": r.zone_or_service,
        "vehicle_type": r.vehicle_type,
        "base_price": r.base_price,
        "per_km_extra": r.per_km_extra,
        "currency": r.currency,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


def serialize_driver(d: Driver) -> dict[str, Any]:
    bot_user = telegram_service.status().get("bot_username")
    tg_link = f"https://t.me/{bot_user}?start=chofer_{d.id}" if bot_user else None
    return {
        "id": d.id,
        "name": d.name,
        "phone": d.phone,
        "telegram_chat_id": d.telegram_chat_id,
        "telegram_link_url": tg_link,
        "preferred_channel": getattr(d, "preferred_channel", None) or "default",
        "vehicle_type": d.vehicle_type,
        "vehicle_model": d.vehicle_model,
        "license_plate": d.license_plate,
        "active": d.active,
    }


def _resolve_driver_channel(driver: Driver) -> str:
    pref = (getattr(driver, "preferred_channel", None) or "default").strip().lower()
    if pref in {"whatsapp", "telegram", "whatsapp_y_telegram"}:
        return pref
    return (settings.DRIVER_DISPATCH_CHANNEL or "whatsapp").strip().lower()


def _owner_wants_telegram() -> bool:
    ch = (settings.OWNER_NOTIFY_CHANNEL or "whatsapp_y_telegram").strip().lower()
    return ch in {"telegram", "whatsapp_y_telegram"}


def _owner_wants_whatsapp() -> bool:
    ch = (settings.OWNER_NOTIFY_CHANNEL or "whatsapp_y_telegram").strip().lower()
    return ch in {"whatsapp", "whatsapp_y_telegram"}


async def _send_owner_whatsapp(text: str) -> bool:
    if not _owner_wants_whatsapp() or not settings.SERGIO_PHONE:
        return False
    res = await send_whatsapp_message(settings.SERGIO_PHONE, text, bypass_allowlist=True)
    return bool(res.get("ok"))


# ---------------------------------------------------------------------------
# Unified Outbound Delivery (DB + WS + WhatsApp + Telegram Mirror)
# ---------------------------------------------------------------------------
async def deliver_outbound(
    db: Session,
    customer: Customer,
    text: str,
    sender: str = "bot",
    mirror_to_telegram: bool = True,
) -> Message:
    msg = Message(
        customer_id=customer.id,
        sender=sender,
        channel=customer.channel,
        content=text,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)

    msg_data = serialize_message(msg)
    await ws_manager.send_to_session(customer.session_id, {"type": "message", "message": msg_data})
    await ws_manager.broadcast_admin({"type": "message", "customer_id": customer.id, "message": msg_data})

    if customer.channel == "whatsapp" and customer.phone:
        await send_whatsapp_message(customer.phone, text)
    elif customer.channel == "telegram" and customer.phone:
        await telegram_service.send_text(str(customer.phone), text)

    if mirror_to_telegram:
        await telegram_service.mirror_message(db, customer, sender, text)

    return msg


async def approve_booking_flow(
    db: Session,
    booking: Booking,
    adjusted_price: float | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Paso 1: Sergio aprueba disponibilidad y tarifa -> envía presupuesto privado al pasajero."""
    if adjusted_price is not None and adjusted_price > 0:
        booking.estimated_price = float(adjusted_price)
    booking.approved_by_sergio = True
    booking.status = "presupuesto_enviado"
    db.commit()

    customer = booking.customer
    price_str = format_ars(booking.estimated_price, booking.currency)
    extra_note = f"\nNota de Sergio: {note}" if note else ""
    veh_map = {"auto": "Auto ejecutivo", "minivan": "Minivan", "combi_19": "Combi hasta 19 pasajeros"}
    veh_txt = veh_map.get(booking.vehicle_type or "auto", booking.vehicle_type or "a confirmar")
    reply = (
        f"✅ ¡Presupuesto aprobado por Monit Tour (Reserva #{booking.id})!\n"
        f"• Recorrido: {booking.pickup_address or 'Origen'} → {booking.destination or 'Destino'}\n"
        f"• Fecha y hora: {booking.pickup_datetime or 'A coordinar'}\n"
        f"• Vehículo: {veh_txt} ({booking.passengers or '?'} pax · {booking.luggage_info or 'estándar'})\n"
        f"• Tarifa confirmada: {price_str}{extra_note}\n\n"
        "Respondeme *CONFIRMO* para reservar el traslado o *NO* si preferís cancelarlo."
    )
    await deliver_outbound(db, customer, reply, sender="sergio")
    serialized = serialize_booking(booking, db)
    await ws_manager.broadcast_admin({"type": "booking_updated", "booking": serialized})
    return serialized


def _format_driver_vehicle(driver: Driver, booking: Booking, lang: str = "es") -> str:
    veh_labels = {
        "es": {"auto": "Auto ejecutivo", "minivan": "Minivan", "combi_19": "Combi hasta 19 pax"},
        "en": {"auto": "Executive Sedan", "minivan": "Minivan", "combi_19": "19-passenger Minibus"},
        "pt": {"auto": "Carro executivo", "minivan": "Minivan", "combi_19": "Van até 19 passageiros"},
    }
    base = veh_labels.get(lang, veh_labels["es"]).get(
        booking.vehicle_type or driver.vehicle_type, booking.vehicle_type or driver.vehicle_type
    )
    extra = " · ".join(x for x in (driver.vehicle_model, driver.license_plate) if x)
    return f"{base} — {extra}" if extra else base


async def execute_driver_dispatch(
    db: Session,
    booking: Booking,
    driver_id: int | None = None,
    pickup_datetime: str | None = None,
    estimated_price: float | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Paso 2: Sergio despacha la ficha al chofer -> pasa a esperando_chofer hasta que el chofer acepte."""
    if pickup_datetime and pickup_datetime.strip():
        booking.pickup_datetime = pickup_datetime.strip()
    if estimated_price is not None and estimated_price > 0:
        booking.estimated_price = float(estimated_price)

    if driver_id:
        drv = db.query(Driver).filter(Driver.id == driver_id).first()
        if not drv:
            raise HTTPException(status_code=404, detail="Chofer no encontrado")
        booking.driver_id = drv.id
        booking.driver = drv
    elif not booking.driver:
        rec = recommend_driver(db, booking).get("recommended")
        if rec:
            drv = db.query(Driver).filter(Driver.id == rec["driver_id"]).first()
            if drv:
                booking.driver_id = drv.id
                booking.driver = drv

    if not booking.driver:
        raise HTTPException(status_code=400, detail="Primero cargá o asigná un chofer a esta reserva")

    driver = booking.driver
    customer = booking.customer
    price_str = format_ars(booking.estimated_price, booking.currency)
    phone_str = f"+{customer.phone}" if customer.phone else "Chat Web"
    extra_note_es = f"\n• Nota: {note}" if note else ""

    ficha_chofer = (
        f"🚘 FICHA OPERATIVA DE TRASLADO — Monit Tour (#{booking.id})\n"
        f"• Fecha y hora: {booking.pickup_datetime or 'A confirmar'}\n"
        f"• Pasajero: {customer.name or 'Pasajero'} ({phone_str})\n"
        f"• Origen: {booking.pickup_address or 'A confirmar'}\n"
        f"• Destino: {booking.destination or 'A confirmar'}\n"
        f"• Paradas extra: {booking.stops or 'Ninguna'}\n"
        f"• Pax / Valijas: {booking.passengers or 1} pax · {booking.luggage_info or 'estándar'}\n"
        f"• Mascota: {'Sí' if booking.pet else 'No'} · Isofix: {'Sí' if booking.isofix else 'No'}\n"
        f"• Vuelo: {booking.flight_number or 'N/A'} ({booking.flight_status or 'en horario'})\n"
        f"• Vehículo: {_format_driver_vehicle(driver, booking, 'es')}\n"
        f"• Tarifa del viaje: {price_str}{extra_note_es}\n\n"
        "Respondé *ACEPTO* para tomar el viaje o *RECHAZO* si no podés."
    )

    ch = _resolve_driver_channel(driver)
    tg_sent = False
    if ch in {"telegram", "whatsapp_y_telegram"}:
        tg_sent = await telegram_service.send_driver_dispatch(driver, booking, customer, note=note)
    wa_res = {"ok": False}
    if driver.phone and ch in {"whatsapp", "whatsapp_y_telegram"}:
        wa_res = await send_whatsapp_message(driver.phone, ficha_chofer, bypass_allowlist=True)

    booking.dispatched_at = datetime.now(timezone.utc)
    booking.driver_accepted_at = None
    booking.driver_progress = None
    booking.en_camino_at = None
    booking.arrived_pickup_at = None
    booking.on_board_at = None
    booking.completed_at = None
    booking.driver_timeout_alerted = False
    booking.status = "esperando_chofer"
    db.commit()

    canales_chofer = [c for c, ok in (("Telegram", tg_sent), ("WhatsApp", wa_res.get("ok"))) if ok]
    registro_sergio = (
        f"⏳ Ficha del traslado #{booking.id} enviada a {driver.name} "
        f"({', '.join(canales_chofer) if canales_chofer else 'panel'}). "
        f"Esperando aceptación del chofer (alerta automática en {settings.DRIVER_ACCEPT_TIMEOUT_MINUTES} min si no responde)."
    )
    await telegram_service.mirror_message(db, customer, "sergio", registro_sergio)

    serialized = serialize_booking(booking, db)
    await ws_manager.broadcast_admin({"type": "booking_updated", "booking": serialized})

    return {
        "ok": True,
        "booking_id": booking.id,
        "booking": serialized,
        "driver": serialize_driver(driver),
        "telegram_sent": tg_sent,
        "whatsapp_sent": wa_res.get("ok", False),
        "awaiting_driver_acceptance": True,
        "wa_me_url": build_wa_me_link(driver.phone, ficha_chofer),
        "ficha": ficha_chofer,
    }


async def handle_driver_accept(db: Session, booking: Booking, driver_id: int | None = None) -> dict[str, Any]:
    """Paso 3A: El chofer aceptó el viaje -> pasa a en_curso, avisa a Sergio y envía datos del chofer al pasajero."""
    if driver_id:
        drv = db.query(Driver).filter(Driver.id == driver_id).first()
        if drv:
            booking.driver_id = drv.id
            booking.driver = drv
    if not booking.driver:
        raise HTTPException(status_code=400, detail="Reserva sin chofer asignado")

    driver = booking.driver
    customer = booking.customer
    booking.driver_accepted_at = datetime.now(timezone.utc)
    booking.driver_progress = "asignado"
    booking.status = "en_curso"
    db.commit()

    lang = customer.language if customer.language in {"es", "en", "pt"} else "es"
    veh_cust = _format_driver_vehicle(driver, booking, lang)
    price_str = format_ars(booking.estimated_price, booking.currency)
    flight_line_es = f"\n• Seguimiento de vuelo: {booking.flight_number}" if booking.flight_number else ""
    flight_line_en = f"\n• Flight tracking: {booking.flight_number}" if booking.flight_number else ""
    flight_line_pt = f"\n• Acompanhamento de voo: {booking.flight_number}" if booking.flight_number else ""

    if lang == "en":
        aviso_pasajero = (
            f"🚘 Driver confirmed for your Monit Tour transfer (#{booking.id})!\n"
            f"• Driver: {driver.name}\n"
            f"• Vehicle: {veh_cust}\n"
            f"• Date & time: {booking.pickup_datetime or 'As scheduled'}\n"
            f"• Route: {booking.pickup_address or 'Origin'} → {booking.destination or 'Destination'}\n"
            f"• Confirmed rate: {price_str}{flight_line_en}\n\n"
            "Your driver confirmed the transfer and will meet you on time. Have a great trip!"
        )
    elif lang == "pt":
        aviso_pasajero = (
            f"🚘 Motorista confirmado para seu traslado Monit Tour (#{booking.id})!\n"
            f"• Motorista: {driver.name}\n"
            f"• Veículo: {veh_cust}\n"
            f"• Data e horário: {booking.pickup_datetime or 'Conforme combinado'}\n"
            f"• Trajeto: {booking.pickup_address or 'Origem'} → {booking.destination or 'Destino'}\n"
            f"• Valor confirmado: {price_str}{flight_line_pt}\n\n"
            "Seu motorista confirmou o traslado e estará te esperando no horário. Boa viagem!"
        )
    else:
        aviso_pasajero = (
            f"🚘 ¡Chofer confirmado para tu traslado Monit Tour (#{booking.id})!\n"
            f"• Chofer: {driver.name}\n"
            f"• Vehículo: {veh_cust}\n"
            f"• Fecha y hora: {booking.pickup_datetime or 'Según lo acordado'}\n"
            f"• Recorrido: {booking.pickup_address or 'Origen'} → {booking.destination or 'Destino'}\n"
            f"• Tarifa confirmada: {price_str}{flight_line_es}\n\n"
            "Tu chofer ya aceptó el viaje y te va a estar esperando en horario. ¡Buen viaje!"
        )

    await deliver_outbound(db, customer, aviso_pasajero, sender="bot", mirror_to_telegram=False)

    # Avisar a Sergio en el Topic y por alerta CRM
    aviso_sergio = (
        f"✅ CHOFER CONFIRMADO — Reserva #{booking.id}\n"
        f"• {driver.name} aceptó hacer el traslado ({booking.pickup_address} → {booking.destination} · {booking.pickup_datetime}).\n"
        f"• Ya enviamos los datos del chofer al pasajero ({customer.name or customer.phone or 'Web'})."
    )
    drv_ch = _resolve_driver_channel(driver)
    await telegram_service.mirror_message(db, customer, "sergio", aviso_sergio)
    if drv_ch in {"telegram", "whatsapp_y_telegram"}:
        await telegram_service.send_driver_active_controls(driver, booking, customer)

    if driver.phone and drv_ch in {"whatsapp", "whatsapp_y_telegram"}:
        guia_chofer = (
            f"✅ ¡Viaje #{booking.id} confirmado a tu nombre!\n"
            f"Ya le avisamos al pasajero. Durante el traslado podés reportar cada etapa respondiendo acá con el número o palabra:\n"
            "• *1* o *EN CAMINO* (saliendo a buscar al pasajero)\n"
            "• *2* o *LLEGUE* (en el punto de encuentro)\n"
            "• *3* o *A BORDO* (pasajero a bordo, iniciando viaje)\n"
            "• *4* o *FINALICE* (traslado completado)"
        )
        await send_whatsapp_message(driver.phone, guia_chofer, bypass_allowlist=True)

    fire_push_async(
        title=f"Chofer confirmado · #{booking.id}",
        body=f"{driver.name} aceptó {booking.pickup_address or 'Origen'} → {booking.destination or 'Destino'}",
        url="/",
        tag=f"booking-{booking.id}",
    )

    serialized = serialize_booking(booking, db)
    await ws_manager.broadcast_admin({"type": "booking_updated", "booking": serialized})
    await ws_manager.broadcast_admin(
        {
            "type": "alert",
            "level": "ok",
            "title": f"Chofer confirmado — Reserva #{booking.id}",
            "detail": f"{driver.name} aceptó el traslado. Pasajero notificado.",
            "booking_id": booking.id,
        }
    )
    return {"ok": True, "booking": serialized, "aviso_pasajero": aviso_pasajero}


async def handle_driver_reject(db: Session, booking: Booking, driver_id: int | None = None) -> dict[str, Any]:
    """Paso 3B: El chofer rechazó el viaje -> vuelve a pendiente_despacho y alerta urgente a Sergio."""
    rej_driver = None
    if driver_id:
        rej_driver = db.query(Driver).filter(Driver.id == driver_id).first()
    elif booking.driver:
        rej_driver = booking.driver
    drv_name = rej_driver.name if rej_driver else "El chofer"
    rej_id = rej_driver.id if rej_driver else driver_id

    existing_rej = [x.strip() for x in (booking.rejected_driver_ids or "").split(",") if x.strip()]
    if rej_id and str(rej_id) not in existing_rej:
        existing_rej.append(str(rej_id))
    booking.rejected_driver_ids = ",".join(existing_rej) or None
    booking.driver_id = None
    booking.driver = None
    booking.dispatched_at = None
    booking.driver_accepted_at = None
    booking.driver_progress = None
    booking.driver_timeout_alerted = False
    booking.status = "pendiente_despacho"
    db.commit()

    rec = recommend_driver(db, booking)
    if _owner_wants_telegram():
        await telegram_service.send_final_dispatch_card(
            db,
            booking,
            booking.customer,
            recommendation=rec,
            heading=f"⚠️ CHOFER RECHAZÓ EL VIAJE — {drv_name} no puede tomar la Reserva #{booking.id}. Reasigná abajo:",
        )
    await _send_owner_whatsapp(
        f"⚠️ CHOFER RECHAZÓ — Reserva #{booking.id}\n"
        f"{drv_name} no puede tomar el traslado ({booking.pickup_address or 'Origen'} → {booking.destination or 'Destino'}).\n"
        f"Ingresá a la App Monit Tour para reasignar otro chofer."
    )

    serialized = serialize_booking(booking, db)
    fire_push_async(
        title=f"⚠️ {drv_name} rechazó #{booking.id}",
        body="Tocá para reasignar otro chofer ahora.",
        url="/",
        tag=f"booking-{booking.id}",
    )
    await ws_manager.broadcast_admin({"type": "booking_updated", "booking": serialized})
    await ws_manager.broadcast_admin(
        {
            "type": "alert",
            "level": "error",
            "title": f"{drv_name} rechazó la Reserva #{booking.id}",
            "detail": "Volvió a '2ª Conf. / Despachar' para asignar otro chofer.",
            "booking_id": booking.id,
        }
    )
    return {"ok": True, "booking": serialized}


async def handle_driver_progress(
    db: Session,
    booking: Booking,
    stage: str,
    driver_id: int | None = None,
    notify_driver_wa: bool = False,
    notify_driver_tg: bool = False,
) -> dict[str, Any]:
    """Actualiza o corrige/retrocede las etapas de movilización del chofer durante un traslado."""
    order = ["asignado", "en_camino", "en_puerta", "pasajero_a_bordo", "finalizado"]
    if stage not in order:
        raise HTTPException(status_code=400, detail=f"Etapa inválida: {stage}")

    drv = db.query(Driver).filter(Driver.id == driver_id).first() if driver_id else booking.driver
    drv_name = drv.name if drv else "Tu chofer"
    now = datetime.now(timezone.utc)

    prev_stage = booking.driver_progress or ("finalizado" if booking.status == "finalizada" else "asignado")
    prev_idx = order.index(prev_stage) if prev_stage in order else 0
    new_idx = order.index(stage)
    is_rollback = (new_idx < prev_idx) or (booking.status == "finalizada" and stage != "finalizado")

    booking.driver_progress = stage
    if stage != "finalizado":
        booking.status = "en_curso"
        booking.completed_at = None
    if new_idx < order.index("pasajero_a_bordo"):
        booking.on_board_at = None
    if new_idx < order.index("en_puerta"):
        booking.arrived_pickup_at = None
    if new_idx < order.index("en_camino"):
        booking.en_camino_at = None

    cust_msg = None
    push_title = ""
    push_body = f"{drv_name} · #{booking.id} ({booking.pickup_address or 'Origen'} → {booking.destination or 'Destino'})"
    driver_ack = ""

    if stage == "asignado":
        push_title = f"↩️ Etapa corregida: Aceptado · #{booking.id}"
        driver_ack = f"↩️ Etapa corregida a *Aceptado* (Reserva #{booking.id}). Actualizado en la App."
    elif stage == "en_camino":
        if not booking.en_camino_at:
            booking.en_camino_at = now
        veh = _format_driver_vehicle(drv, booking, booking.customer.language or "es") if drv else ""
        if not is_rollback:
            cust_msg = (
                f"🚗 ¡Tu chofer ya está en camino! (Reserva #{booking.id})\n"
                f"• Chofer: {drv_name}{f' ({veh})' if veh else ''}\n"
                "Te avisaremos apenas llegue al punto de encuentro."
            )
        push_title = f"{'↩️ Corregido: ' if is_rollback else '🚗 '}Chofer en camino · #{booking.id}"
        driver_ack = (
            f"↩️ Etapa corregida a *En camino* (Reserva #{booking.id}). Actualizado en la App."
            if is_rollback
            else f"👍 Registrado: *En camino* (Reserva #{booking.id}). Ya le avisamos a Sergio y al pasajero."
        )
    elif stage == "en_puerta":
        if not booking.arrived_pickup_at:
            booking.arrived_pickup_at = now
        veh = _format_driver_vehicle(drv, booking, booking.customer.language or "es") if drv else ""
        if not is_rollback:
            cust_msg = (
                f"📍 ¡Tu chofer ya llegó al punto de encuentro! (Reserva #{booking.id})\n"
                f"• {drv_name}{f' ({veh})' if veh else ''} te está esperando."
            )
        push_title = f"{'↩️ Corregido: ' if is_rollback else '📍 '}Chofer en puerta · #{booking.id}"
        driver_ack = (
            f"↩️ Etapa corregida a *En puerta* (Reserva #{booking.id}). Actualizado en la App."
            if is_rollback
            else f"👍 Registrado: *En puerta* (Reserva #{booking.id}). Ya le avisamos a Sergio y al pasajero."
        )
    elif stage == "pasajero_a_bordo":
        if not booking.on_board_at:
            booking.on_board_at = now
        push_title = f"{'↩️ Corregido: ' if is_rollback else '🛫 '}Pasajero a bordo · #{booking.id}"
        driver_ack = (
            f"↩️ Etapa corregida a *Pasajero a bordo* (Reserva #{booking.id}). Actualizado en la App."
            if is_rollback
            else f"👍 Registrado: *Pasajero a bordo* (Reserva #{booking.id}). ¡Buen viaje!"
        )
    elif stage == "finalizado":
        booking.completed_at = now
        booking.status = "finalizada"
        push_title = f"✅ Traslado finalizado · #{booking.id}"
        driver_ack = f"✅ ¡Gracias! Traslado #{booking.id} marcado como *Finalizado*."

    db.commit()

    if cust_msg:
        await deliver_outbound(db, booking.customer, cust_msg, sender="bot", mirror_to_telegram=False)

    await telegram_service.mirror_message(db, booking.customer, "sergio", f"{push_title} — {push_body}")
    fire_push_async(title=push_title, body=push_body, url="/", tag=f"booking-{booking.id}")

    if notify_driver_wa and drv and drv.phone and driver_ack:
        await send_whatsapp_message(drv.phone, driver_ack, bypass_allowlist=True)
    if notify_driver_tg and drv and drv.telegram_chat_id and driver_ack:
        await telegram_service.send_text(drv.telegram_chat_id, driver_ack.replace("*", ""))

    if stage == "finalizado":
        await trigger_rating_request(db, booking)

    serialized = serialize_booking(booking, db)
    await ws_manager.broadcast_admin({"type": "booking_updated", "booking": serialized})
    await ws_manager.broadcast_admin(
        {
            "type": "alert",
            "level": "ok",
            "title": push_title,
            "detail": push_body,
            "booking_id": booking.id,
        }
    )
    return {"ok": True, "stage": stage, "booking": serialized}


async def handle_driver_onway(db: Session, booking: Booking, driver_id: int | None = None) -> dict[str, Any]:
    return await handle_driver_progress(db, booking, "en_camino", driver_id=driver_id)


async def handle_driver_finish(db: Session, booking: Booking, driver_id: int | None = None) -> dict[str, Any]:
    return await handle_driver_progress(db, booking, "finalizado", driver_id=driver_id)


# ---------------------------------------------------------------------------
# Telegram Incoming Handlers (Replies inside Topics + Inline Buttons)
# ---------------------------------------------------------------------------
async def _handle_telegram_topic_reply(topic_id: int, text: str) -> None:
    db = SessionLocal()
    try:
        customer = db.query(Customer).filter(Customer.telegram_topic_id == topic_id).first()
        if not customer:
            return
        await deliver_outbound(db, customer, text, sender="sergio", mirror_to_telegram=False)
    finally:
        db.close()


async def _handle_telegram_price_edit(booking_id: int, amount: float, _chat_id: str, _topic_id: int | None) -> str:
    db = SessionLocal()
    try:
        booking = db.query(Booking).options(joinedload(Booking.customer)).filter(Booking.id == booking_id).first()
        if not booking:
            return f"No se encontró la Reserva #{booking_id}."
        await approve_booking_flow(db, booking, adjusted_price=amount)
        return f"✅ Importe de Reserva #{booking_id} actualizado a {format_ars(amount, booking.currency)} y presupuesto enviado al pasajero."
    finally:
        db.close()


async def _handle_telegram_callback(data: str, actor: str | None, chat_id: str | None, topic_id: int | None) -> str:
    db = SessionLocal()
    try:
        if data.startswith("approve:"):
            bid = int(data.split(":", 1)[1])
            booking = db.query(Booking).options(joinedload(Booking.customer)).filter(Booking.id == bid).first()
            if not booking:
                return "Reserva no encontrada"
            await approve_booking_flow(db, booking)
            return f"Paso 1 OK: Presupuesto #{bid} enviado al pasajero."

        if data.startswith("edit_price:"):
            bid = int(data.split(":", 1)[1])
            if chat_id:
                telegram_service.start_price_edit(chat_id, topic_id, bid)
                await telegram_service.send_text(
                    chat_id,
                    f"✏️ Escribí el nuevo importe en ARS para la Reserva #{bid} (solo números, ej. 85000) o escribí 'cancelar'.",
                    topic_id=topic_id,
                )
            return f"Esperando nuevo importe para Reserva #{bid}..."

        if data.startswith("dispatch:"):
            parts = data.split(":")
            bid = int(parts[1])
            did = int(parts[2]) if len(parts) > 2 else None
            booking = (
                db.query(Booking)
                .options(joinedload(Booking.customer), joinedload(Booking.driver))
                .filter(Booking.id == bid)
                .first()
            )
            if not booking:
                return "Reserva no encontrada"
            res = await execute_driver_dispatch(db, booking, driver_id=did)
            return f"Ficha #{bid} enviada a {res['driver']['name']} (esperando aceptación)."

        if data.startswith("driver_accept:"):
            parts = data.split(":")
            bid = int(parts[1])
            did = int(parts[2]) if len(parts) > 2 else None
            booking = (
                db.query(Booking)
                .options(joinedload(Booking.customer), joinedload(Booking.driver))
                .filter(Booking.id == bid)
                .first()
            )
            if not booking:
                return "Reserva no encontrada"
            await handle_driver_accept(db, booking, driver_id=did)
            return f"✅ ¡Viaje #{bid} aceptado! Sergio y el pasajero ya fueron notificados."

        if data.startswith("driver_reject:"):
            parts = data.split(":")
            bid = int(parts[1])
            did = int(parts[2]) if len(parts) > 2 else None
            booking = (
                db.query(Booking)
                .options(joinedload(Booking.customer), joinedload(Booking.driver))
                .filter(Booking.id == bid)
                .first()
            )
            if not booking:
                return "Reserva no encontrada"
            await handle_driver_reject(db, booking, driver_id=did)
            return f"Rechazo registrado para #{bid}. Avisamos a Sergio para reasignar."

        if data.startswith("driver_stage:"):
            parts = data.split(":")
            bid = int(parts[1])
            did = int(parts[2]) if len(parts) > 2 else None
            stage = parts[3] if len(parts) > 3 else "en_camino"
            booking = (
                db.query(Booking)
                .options(joinedload(Booking.customer), joinedload(Booking.driver))
                .filter(Booking.id == bid)
                .first()
            )
            if not booking:
                return "Reserva no encontrada"
            await handle_driver_progress(db, booking, stage, driver_id=did, notify_driver_tg=True)
            labels = {
                "en_camino": "🚗 En camino",
                "en_puerta": "📍 En puerta",
                "pasajero_a_bordo": "🛫 Pasajero a bordo",
                "finalizado": "🏁 Finalizado",
            }
            return f"Registrado: {labels.get(stage, stage)} (#{bid})."

        if data.startswith("driver_onway:"):
            parts = data.split(":")
            bid = int(parts[1])
            did = int(parts[2]) if len(parts) > 2 else None
            booking = (
                db.query(Booking)
                .options(joinedload(Booking.customer), joinedload(Booking.driver))
                .filter(Booking.id == bid)
                .first()
            )
            if not booking:
                return "Reserva no encontrada"
            await handle_driver_onway(db, booking, driver_id=did)
            return f"📍 Aviso 'En camino / En puerta' enviado al pasajero (#{bid})."

        if data.startswith("driver_finish:"):
            parts = data.split(":")
            bid = int(parts[1])
            did = int(parts[2]) if len(parts) > 2 else None
            booking = (
                db.query(Booking)
                .options(joinedload(Booking.customer), joinedload(Booking.driver))
                .filter(Booking.id == bid)
                .first()
            )
            if not booking:
                return "Reserva no encontrada"
            await handle_driver_finish(db, booking, driver_id=did)
            return f"🏁 Viaje #{bid} finalizado. Encuesta 1–5 enviada al pasajero."

        if data.startswith("reject:"):
            bid = int(data.split(":", 1)[1])
            booking = db.query(Booking).options(joinedload(Booking.customer)).filter(Booking.id == bid).first()
            if not booking:
                return "Reserva no encontrada"
            booking.status = "cancelada"
            db.commit()
            await deliver_outbound(
                db,
                booking.customer,
                "Por el momento no contamos con disponibilidad para ese recorrido especial. Si querés evaluar otra fecha u horario, escribinos por acá.",
                sender="sergio",
            )
            await ws_manager.broadcast_admin({"type": "booking_updated", "booking": serialize_booking(booking)})
            return f"Reserva #{bid} rechazada."

        if data.startswith("pause:"):
            cid = int(data.split(":", 1)[1])
            cust = db.query(Customer).filter(Customer.id == cid).first()
            if not cust:
                return "Cliente no encontrado"
            cust.ai_paused = not cust.ai_paused
            db.commit()
            state = "pausada" if cust.ai_paused else "activa"
            await ws_manager.broadcast_admin({"type": "customer_updated", "customer": serialize_customer(cust)})
            return f"IA {state} para {cust.name or cust.session_id[:8]}."
        return "Acción desconocida"
    finally:
        db.close()


def _passes_inbound_filter(db: Session, channel: str, contact_id: str, text: str, session_id: str) -> tuple[bool, str]:
    """Aplica el interruptor general de la Central, el canal de bandeja y el filtro opcional."""
    if not settings.CENTRAL_ENABLED:
        return False, "central_disabled"
    inb = (settings.INBOUND_CHANNEL or "whatsapp").strip().lower()
    if channel == "whatsapp" and inb not in {"whatsapp", "ambos"}:
        return False, "channel_disabled"
    if channel == "telegram" and inb not in {"telegram", "ambos"}:
        return False, "channel_disabled"

    mode = (settings.INBOUND_FILTER_MODE or "todos").strip().lower()
    if mode == "todos":
        return True, "ok"

    clean_contact = normalize_phone(contact_id) or str(contact_id).strip()
    allowed_raw = [x.strip() for x in (settings.INBOUND_ALLOWED_CONTACTS or "").replace("\n", ",").split(",") if x.strip()]
    allowed_clean = {normalize_phone(x) or x for x in allowed_raw}
    in_allowed = bool(clean_contact and any(
        clean_contact == a or (len(clean_contact) >= 10 and len(a) >= 10 and clean_contact[-10:] == a[-10:])
        for a in allowed_clean
    ))

    if mode == "solo_prueba":
        return (True, "ok") if in_allowed else (False, "not_in_test_list")

    if mode == "palabras_clave":
        # Si ya tiene una consulta o reserva abierta, continúa la conversación sin exigir palabra clave otra vez
        existing = db.query(Customer).filter(Customer.session_id == session_id).first()
        if existing:
            open_b = (
                db.query(Booking)
                .filter(
                    Booking.customer_id == existing.id,
                    Booking.status.in_(["nueva_consulta", "esperando_aprobacion", "presupuesto_enviado", "pendiente_despacho", "esperando_chofer", "en_curso"]),
                )
                .first()
            )
            if open_b or existing.awaiting_rating_booking_id:
                return True, "active_conversation"
        kws = [k.strip().lower() for k in (settings.INBOUND_FILTER_KEYWORDS or "").split(",") if k.strip()]
        if not kws:
            return True, "ok"
        low = (text or "").lower()
        if any(kw in low for kw in kws):
            return True, "keyword_match"
        return False, "keyword_mismatch"

    return True, "ok"


async def _handle_telegram_driver_link(driver_id: int, chat_id: str, sender_name: str | None) -> str:
    """Vincula automáticamente el Telegram Chat ID de un chofer cuando abre https://t.me/<bot>?start=chofer_<id>."""
    db = SessionLocal()
    try:
        drv = db.query(Driver).filter(Driver.id == driver_id).first()
        if not drv:
            return "⚠️ No encontramos ese chofer en Monit Tour. Pedile al administrador un enlace actualizado."
        drv.telegram_chat_id = str(chat_id)
        db.commit()
        db.refresh(drv)
        await ws_manager.broadcast_admin({"type": "drivers_updated", "driver": serialize_driver(drv)})
        await ws_manager.broadcast_admin(
            {
                "type": "alert",
                "level": "ok",
                "title": f"Telegram vinculado — {drv.name}",
                "detail": f"Ya puede recibir viajes y reportar etapas por Telegram.",
            }
        )
        return (
            f"✅ ¡Listo, {drv.name}! Tu Telegram quedó vinculado automáticamente a Monit Tour.\n"
            "Acá vas a recibir tus fichas de viaje y vas a poder confirmar y reportar cada etapa en 1 toque."
        )
    finally:
        db.close()


async def _handle_telegram_driver_message(chat_id: str, text: str) -> bool:
    """Detecta respuestas escritas de choferes activos desde Telegram (mismos comandos que WhatsApp)."""
    db = SessionLocal()
    try:
        driver = (
            db.query(Driver)
            .filter(Driver.telegram_chat_id == str(chat_id), Driver.active.is_(True))
            .first()
        )
        if not driver:
            return False

        pending_booking = (
            db.query(Booking)
            .options(joinedload(Booking.customer), joinedload(Booking.driver))
            .filter(Booking.driver_id == driver.id, Booking.status == "esperando_chofer")
            .order_by(Booking.id.desc())
            .first()
        )
        active_booking = (
            db.query(Booking)
            .options(joinedload(Booking.customer), joinedload(Booking.driver))
            .filter(Booking.driver_id == driver.id, Booking.status == "en_curso")
            .order_by(Booking.id.desc())
            .first()
        )
        recent_finished = None
        if not active_booking:
            cand = (
                db.query(Booking)
                .options(joinedload(Booking.customer), joinedload(Booking.driver))
                .filter(Booking.driver_id == driver.id, Booking.status == "finalizada")
                .order_by(Booking.id.desc())
                .first()
            )
            if cand and cand.completed_at:
                ts = cand.completed_at if cand.completed_at.tzinfo else cand.completed_at.replace(tzinfo=timezone.utc)
                if (datetime.now(timezone.utc) - ts).total_seconds() <= 7200:
                    recent_finished = cand
        if not pending_booking and not active_booking and not recent_finished:
            return False

        cmd = _parse_driver_command(text)
        if pending_booking and cmd == "accept":
            await handle_driver_accept(db, pending_booking, driver_id=driver.id)
            return True
        if pending_booking and cmd == "reject":
            await handle_driver_reject(db, pending_booking, driver_id=driver.id)
            await telegram_service.send_text(str(chat_id), f"👍 Entendido {driver.name}, liberamos la Reserva #{pending_booking.id} y avisamos a Sergio.")
            return True
        target_active = active_booking or recent_finished
        if target_active and cmd in {"asignado", "en_camino", "en_puerta", "pasajero_a_bordo", "finalizado"}:
            await handle_driver_progress(db, target_active, cmd, driver_id=driver.id, notify_driver_tg=True)
            return True

        if pending_booking:
            await telegram_service.send_text(
                str(chat_id),
                f"Tenés la Reserva #{pending_booking.id} pendiente. Respondé ACEPTO para tomarla o RECHAZO si no podés.",
            )
            return True
        if active_booking:
            await telegram_service.send_text(
                str(chat_id),
                f"Reserva #{active_booking.id} en curso. Respondé 1 (En camino), 2 (En puerta), 3 (A bordo) o 4 (Finalizado).",
            )
            return True
        return False
    finally:
        db.close()


async def _handle_telegram_client_message(chat_id: str, name: str | None, text: str) -> None:
    db = SessionLocal()
    try:
        # Ignorar si es un chofer registrado (los choferes usan botones inline)
        drv = db.query(Driver).filter(Driver.telegram_chat_id == str(chat_id), Driver.active.is_(True)).first()
        if drv:
            return
        sid = f"tg_{chat_id}"
        allowed, reason = _passes_inbound_filter(db, "telegram", str(chat_id), text, sid)
        if not allowed:
            logger.info("Mensaje Telegram ignorado (%s): chat_id=%s", reason, chat_id)
            return
        await _handle_passenger_inbound(
            db=db,
            session_id=sid,
            channel="telegram",
            content=text,
            name=name,
            phone=str(chat_id),
        )
    finally:
        db.close()


# ---------------------------------------------------------------------------
# FastAPI App Lifespan
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db_and_seed()
    set_delivery_handler(
        lambda db, cust, txt, snd: deliver_outbound(db, cust, txt, sender=snd),
        admin_broadcast=ws_manager.broadcast_admin,
    )
    telegram_service.set_handlers(
        _handle_telegram_topic_reply,
        _handle_telegram_callback,
        _handle_telegram_price_edit,
        _handle_telegram_client_message,
        _handle_telegram_driver_message,
        _handle_telegram_driver_link,
    )
    await telegram_service.start_polling()
    start_scheduler()
    logger.info("Monit Tour Central Operativa iniciada en http://localhost:%s", settings.BACKEND_PORT)
    yield
    stop_scheduler()
    await telegram_service.stop_polling()


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------
class LoginRequest(BaseModel):
    email: str
    password: str


class WhatsAppIncoming(BaseModel):
    phone: str
    name: str | None = None
    text: str = ""
    audio_base64: str | None = None
    audio_mime: str | None = None


class AllowlistUpdate(BaseModel):
    allowlist_only: bool = True
    allowed_numbers: list[str] = []


class BookingPatch(BaseModel):
    status: str | None = None
    driver_id: int | None = None
    estimated_price: float | None = None
    pickup_datetime: str | None = None
    flight_number: str | None = None
    flight_status: str | None = None
    return_datetime: str | None = None


class ApproveRequest(BaseModel):
    estimated_price: float | None = None
    note: str | None = None


class DispatchRequest(BaseModel):
    driver_id: int | None = None
    pickup_datetime: str | None = None
    estimated_price: float | None = None
    note: str | None = None


class PricingRuleUpdate(BaseModel):
    id: int | None = None
    zone_or_service: str
    vehicle_type: str
    base_price: float
    per_km_extra: float = 0.0
    currency: str = "ARS"


class DriverCreate(BaseModel):
    name: str
    phone: str | None = None
    telegram_chat_id: str | None = None
    preferred_channel: str = "default"
    vehicle_type: str = "auto"
    vehicle_model: str | None = None
    license_plate: str | None = None
    active: bool = True


class DriverPatch(BaseModel):
    name: str | None = None
    phone: str | None = None
    telegram_chat_id: str | None = None
    preferred_channel: str | None = None
    vehicle_type: str | None = None
    vehicle_model: str | None = None
    license_plate: str | None = None
    active: bool | None = None


class SettingsUpdate(BaseModel):
    central_enabled: bool | None = None
    require_sergio_preapproval_all: bool | None = None
    driver_accept_timeout_minutes: int | None = None
    company_name: str | None = None
    sergio_phone: str | None = None
    sergio_telegram_chat_id: str | None = None
    owner_notify_channel: str | None = None
    inbound_channel: str | None = None
    inbound_filter_mode: str | None = None
    inbound_filter_keywords: str | None = None
    inbound_allowed_contacts: str | None = None
    telegram_group_enabled: bool | None = None
    telegram_group_id: str | None = None
    ai_auto_reply_enabled: bool | None = None
    gemini_model: str | None = None
    gemini_api_key: str | None = None
    driver_dispatch_channel: str | None = None
    special_trip_km_threshold: int | None = None
    night_surcharge_start: int | None = None
    night_surcharge_end: int | None = None
    google_reviews_url: str | None = None


class AiTestRequest(BaseModel):
    sample_text: str | None = None


class DriverProgressRequest(BaseModel):
    stage: str  # en_camino | en_puerta | pasajero_a_bordo | finalizado


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class PushSubscribeRequest(BaseModel):
    endpoint: str
    keys: dict[str, str]
    user_agent: str | None = None


class ManualReplyRequest(BaseModel):
    content: str


class SimulateRequest(BaseModel):
    booking_id: int | None = None
    delay_minutes: int = 45
    new_eta: str = "19:20 hs"


# ---------------------------------------------------------------------------
# Core Helper: Process Incoming Passenger Message (Web or WhatsApp)
# ---------------------------------------------------------------------------
async def _handle_passenger_inbound(
    db: Session,
    session_id: str,
    channel: str,
    content: str,
    name: str | None = None,
    phone: str | None = None,
    audio_bytes: bytes | None = None,
    audio_mime: str | None = None,
) -> dict[str, Any]:
    clean_phone = normalize_phone(phone) if phone else None
    customer = db.query(Customer).filter(Customer.session_id == session_id).first()
    if not customer:
        customer = Customer(
            session_id=session_id,
            name=name,
            phone=clean_phone,
            channel=channel,
            language="es",
        )
        db.add(customer)
        db.commit()
        db.refresh(customer)
    else:
        changed = False
        if name and not customer.name:
            customer.name = name
            changed = True
        if clean_phone and not customer.phone:
            customer.phone = clean_phone
            changed = True
        if changed:
            db.commit()

    audio_url = None
    if audio_bytes:
        ext = "ogg" if (audio_mime and "ogg" in audio_mime) else "webm"
        fname = f"audio_{customer.id}_{uuid.uuid4().hex[:8]}.{ext}"
        fpath = settings.UPLOADS_DIR / fname
        fpath.write_bytes(audio_bytes)
        audio_url = f"/uploads/{fname}"

    display_in = content.strip() if content and content.strip() else "🎤 Nota de voz"
    in_msg = Message(
        customer_id=customer.id,
        sender="client",
        channel=channel,
        content=display_in,
        audio_url=audio_url,
    )
    db.add(in_msg)
    db.commit()
    db.refresh(in_msg)

    await ws_manager.broadcast_admin(
        {
            "type": "message",
            "customer_id": customer.id,
            "customer": serialize_customer(customer, in_msg),
            "message": serialize_message(in_msg),
        }
    )
    await telegram_service.mirror_message(db, customer, "client", display_in)

    if not settings.AI_AUTO_REPLY_ENABLED or customer.ai_paused:
        reason = "global" if not settings.AI_AUTO_REPLY_ENABLED else "customer"
        who = customer.name or (f"+{customer.phone}" if customer.phone else f"Visitante {customer.session_id[:6]}")
        fire_push_async(
            title=f"💬 Mensaje de {who} (IA pausada)",
            body=display_in[:140],
            url="/",
            tag=f"chat-{customer.id}",
        )
        manual_alert = (
            f"💬 MENSAJE DE CLIENTE (IA pausada — modo manual)\n"
            f"• Cliente: {who}\n"
            f"• Mensaje: {display_in[:260]}\n"
            "Respondé desde la App Monit Tour (Chats en Vivo)."
        )
        if _owner_wants_telegram():
            await telegram_service.send_sergio_alert(manual_alert)
        await _send_owner_whatsapp(manual_alert)
        return {
            "ok": True,
            "session_id": customer.session_id,
            "customer_id": customer.id,
            "ai_paused": True,
            "ai_paused_reason": reason,
            "reply": None,
            "booking": None,
        }

    result = await process_customer_turn(db, customer, content or "", audio_bytes=audio_bytes, audio_mime=audio_mime)
    booking: Booking = result["booking"]
    reply_text: str = result["reply"]

    # If audio was transcribed, update incoming message text to include transcript
    if audio_bytes and result.get("transcript") and result["transcript"] != display_in:
        in_msg.content = f"🎤 {result['transcript']}"
        db.commit()

    await deliver_outbound(db, customer, reply_text, sender="bot")
    serialized_booking = serialize_booking(booking, db)
    await ws_manager.broadcast_admin({"type": "booking_updated", "booking": serialized_booking})

    if result.get("needs_approval_alert"):
        rec = recommend_driver(db, booking)
        if _owner_wants_telegram():
            await telegram_service.send_approval_card(db, booking, customer, recommendation=rec)
        rec_name = rec["recommended"]["name"] if rec.get("recommended") else "Sin chofer"
        await _send_owner_whatsapp(
            f"🟡 PASO 1 — 1ª APROBACIÓN (Reserva #{booking.id})\n"
            f"• Pasajero: {customer.name or customer.phone or customer.session_id[:8]}\n"
            f"• Recorrido: {booking.pickup_address or 'Origen'} → {booking.destination or 'Destino'}\n"
            f"• Fecha/Hora: {booking.pickup_datetime or 'A confirmar'}\n"
            f"• Tarifa sugerida: {format_ars(booking.estimated_price, booking.currency)}\n"
            f"• Chofer sugerido: {rec_name}\n"
            "Abrí la App Monit Tour para aprobar o ajustar el importe."
        )
        await ws_manager.broadcast_admin(
            {
                "type": "alert",
                "level": "warning",
                "title": f"Paso 1: 1ª Aprobación Sergio — Reserva #{booking.id}",
                "detail": f"{booking.pickup_address} → {booking.destination} · Sugerido (info): {rec_name}",
                "booking_id": booking.id,
            }
        )

    if result.get("just_confirmed"):
        rec = recommend_driver(db, booking)
        if _owner_wants_telegram():
            await telegram_service.send_final_dispatch_card(db, booking, customer, recommendation=rec)
        rec_name = rec["recommended"]["name"] if rec.get("recommended") else "Sin chofer"
        await _send_owner_whatsapp(
            f"🟢 PASO 2 — PASAJERO CONFIRMÓ (Reserva #{booking.id})\n"
            f"• Pasajero: {customer.name or customer.phone or customer.session_id[:8]}\n"
            f"• Recorrido: {booking.pickup_address or 'Origen'} → {booking.destination or 'Destino'}\n"
            f"• Tarifa aceptada: {format_ars(booking.estimated_price, booking.currency)}\n"
            f"• Chofer recomendado: {rec_name}\n"
            "Abrí la App Monit Tour para confirmar y despachar al chofer."
        )
        await ws_manager.broadcast_admin(
            {
                "type": "alert",
                "level": "ok",
                "title": f"Paso 2: Pasajero confirmó Reserva #{booking.id}",
                "detail": f"Listo para despachar · Recomendado: {rec_name}",
                "booking_id": booking.id,
            }
        )

    if result.get("just_cancelled"):
        cancel_alert = (
            f"❌ PRESUPUESTO RECHAZADO POR EL PASAJERO — Reserva #{booking.id}\n"
            f"Pasajero: {customer.name or customer.phone or customer.session_id[:8]}\n"
            f"Recorrido: {booking.pickup_address} → {booking.destination}\n"
            "No se notificó a ningún chofer."
        )
        if _owner_wants_telegram():
            await telegram_service.send_sergio_alert(cancel_alert)
        await _send_owner_whatsapp(cancel_alert)
        await ws_manager.broadcast_admin(
            {
                "type": "alert",
                "level": "warn",
                "title": f"Reserva #{booking.id} rechazada por el pasajero",
                "detail": f"{booking.pickup_address} → {booking.destination}",
                "booking_id": booking.id,
            }
        )

    if result.get("low_rating_alert"):
        lr = result["low_rating_alert"]
        alert_txt = (
            f"🚨 ALERTA PRIVADA DE CALIFICACIÓN BAJA — Reserva #{lr['booking_id']}\n"
            f"Pasajero: {customer.name or customer.phone or customer.session_id[:8]}\n"
            f"Calificación: {lr['rating']}/5\n"
            f"Comentario: {lr['comment']}\n"
            "No se envió el enlace a Google Reviews."
        )
        if _owner_wants_telegram():
            await telegram_service.send_sergio_alert(alert_txt, wa_me_url=build_wa_me_link(customer.phone, "Hola! Soy Sergio de Monit Tour..."))
        await _send_owner_whatsapp(alert_txt)
        await ws_manager.broadcast_admin(
            {
                "type": "alert",
                "level": "error",
                "title": f"Alerta privada {lr['rating']}/5 — Reserva #{lr['booking_id']}",
                "detail": lr["comment"],
                "booking_id": lr["booking_id"],
            }
        )

    if booking and booking.status == "esperando_aprobacion":
        fire_push_async(
            title=f"Nueva consulta · #{booking.id}",
            body=f"{booking.pickup_address or 'Origen'} → {booking.destination or 'Destino'} ({format_ars(booking.estimated_price, booking.currency)})",
            url="/",
            tag=f"booking-{booking.id}",
        )
    elif booking and booking.status in {"pendiente_despacho", "confirmada"} and result.get("just_confirmed"):
        fire_push_async(
            title=f"✅ Pasajero confirmó · #{booking.id}",
            body=f"Listo para despachar chofer: {booking.pickup_address or 'Origen'} → {booking.destination or 'Destino'}",
            url="/",
            tag=f"booking-{booking.id}",
        )

    return {
        "ok": True,
        "session_id": customer.session_id,
        "customer_id": customer.id,
        "ai_paused": False,
        "reply": reply_text,
        "booking": serialized_booking,
    }


def _find_driver_by_phone(db: Session, phone: str) -> Driver | None:
    clean = normalize_phone(phone)
    if not clean:
        return None
    tail = clean[-10:] if len(clean) >= 10 else clean
    for drv in db.query(Driver).filter(Driver.active.is_(True)).all():
        d_clean = normalize_phone(drv.phone)
        if not d_clean:
            continue
        if d_clean == clean or (len(d_clean) >= 10 and d_clean[-10:] == tail):
            return drv
    return None


def _parse_driver_command(raw_text: str) -> str | None:
    import re
    t = re.sub(r"[^\w\s]", "", (raw_text or "").strip().lower())
    t = t.replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u")
    t = " ".join(t.split())
    if not t:
        return None
    if t in {"acepto", "aceptar", "si", "ok", "dale", "tomo", "confirmo", "voy"} or t.startswith("acepto"):
        return "accept"
    if t in {"rechazo", "rechazar", "no", "no puedo", "ocupado", "paso"} or t.startswith("rechaz"):
        return "reject"
    if t in {"0", "asignado", "volver", "corregir"}:
        return "asignado"
    if t in {"1", "en camino", "camino", "sali", "saliendo", "voy para alla"} or "en camino" in t:
        return "en_camino"
    if t in {"2", "llegue", "en puerta", "puerta", "estoy", "aca estoy", "esperando"} or "en puerta" in t or t.startswith("llegu"):
        return "en_puerta"
    if t in {"3", "a bordo", "abordo", "inicie", "inicio", "subio", "pasajero a bordo", "arrancamos"} or "a bordo" in t:
        return "pasajero_a_bordo"
    if t in {"4", "finalice", "finalizado", "fin", "llegamos", "termine", "terminado", "completado"} or t.startswith("finaliz"):
        return "finalizado"
    return None


async def _try_handle_driver_whatsapp_inbound(db: Session, phone: str, text: str) -> dict[str, Any] | None:
    """Detecta respuestas de choferes activos desde su WhatsApp personal (sin mezclar con pasajeros)."""
    driver = _find_driver_by_phone(db, phone)
    if not driver:
        return None

    cmd = _parse_driver_command(text)
    pending_booking = (
        db.query(Booking)
        .options(joinedload(Booking.customer), joinedload(Booking.driver))
        .filter(Booking.driver_id == driver.id, Booking.status == "esperando_chofer")
        .order_by(Booking.id.desc())
        .first()
    )
    active_booking = (
        db.query(Booking)
        .options(joinedload(Booking.customer), joinedload(Booking.driver))
        .filter(Booking.driver_id == driver.id, Booking.status == "en_curso")
        .order_by(Booking.id.desc())
        .first()
    )
    recent_finished = None
    if not active_booking:
        cand = (
            db.query(Booking)
            .options(joinedload(Booking.customer), joinedload(Booking.driver))
            .filter(Booking.driver_id == driver.id, Booking.status == "finalizada")
            .order_by(Booking.id.desc())
            .first()
        )
        if cand and cand.completed_at:
            ts = cand.completed_at if cand.completed_at.tzinfo else cand.completed_at.replace(tzinfo=timezone.utc)
            if (datetime.now(timezone.utc) - ts).total_seconds() <= 7200:
                recent_finished = cand

    if not pending_booking and not active_booking and not recent_finished:
        return None

    if pending_booking and cmd == "accept":
        res = await handle_driver_accept(db, pending_booking, driver_id=driver.id)
        return {"ok": True, "handled_by": "driver_whatsapp", "action": "accept", **res}
    if pending_booking and cmd == "reject":
        res = await handle_driver_reject(db, pending_booking, driver_id=driver.id)
        if driver.phone:
            await send_whatsapp_message(
                driver.phone,
                f"👍 Entendido {driver.name}, liberamos la Reserva #{pending_booking.id} y avisamos a Sergio.",
                bypass_allowlist=True,
            )
        return {"ok": True, "handled_by": "driver_whatsapp", "action": "reject", **res}
    target_active = active_booking or recent_finished
    if target_active and cmd in {"asignado", "en_camino", "en_puerta", "pasajero_a_bordo", "finalizado"}:
        res = await handle_driver_progress(db, target_active, cmd, driver_id=driver.id, notify_driver_wa=True)
        return {"ok": True, "handled_by": "driver_whatsapp", "action": cmd, **res}

    # Driver has an active/pending trip but sent an unrecognized text -> send quick help without creating a customer
    if pending_booking and driver.phone:
        await send_whatsapp_message(
            driver.phone,
            f"Tenés la Reserva #{pending_booking.id} pendiente. Respondé *ACEPTO* para tomarla o *RECHAZO* si no podés.",
            bypass_allowlist=True,
        )
        return {"ok": True, "handled_by": "driver_whatsapp", "action": "help_pending", "booking_id": pending_booking.id}
    if active_booking and driver.phone:
        await send_whatsapp_message(
            driver.phone,
            f"Reserva #{active_booking.id} en curso. Respondé *1* (En camino), *2* (En puerta), *3* (A bordo) o *4* (Finalizado).",
            bypass_allowlist=True,
        )
        return {"ok": True, "handled_by": "driver_whatsapp", "action": "help_active", "booking_id": active_booking.id}
    return None


# ---------------------------------------------------------------------------
# Public / Auth / Health Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/health")
async def health(db: Session = Depends(get_db)):
    db_ok = True
    try:
        db.execute(sql_text("SELECT 1"))
    except Exception:
        db_ok = False
    wa_info = await get_wa_status()
    return {
        "status": "ok" if db_ok else "degraded",
        "central_enabled": settings.CENTRAL_ENABLED,
        "inbound": {
            "channel": settings.INBOUND_CHANNEL,
            "filter_mode": settings.INBOUND_FILTER_MODE,
        },
        "database": {
            "ok": db_ok,
            "engine": "postgresql" if settings.DATABASE_URL.startswith("postgres") else "sqlite",
        },
        "ai": {
            "auto_reply_enabled": settings.AI_AUTO_REPLY_ENABLED,
            "mode": "gemini" if settings.GEMINI_API_KEY else "deterministic_fallback",
            "model": settings.GEMINI_MODEL if settings.GEMINI_API_KEY else "rules-es-en-pt",
            "last_diagnostic": LAST_AI_DIAGNOSTIC,
        },
        "telegram": telegram_service.status(),
        "whatsapp_bridge": {
            "reachable": wa_info.get("reachable", True) if "error" not in wa_info else False,
            "connected": wa_info.get("connected", False),
            "status": wa_info.get("status", "offline"),
            "phone": wa_info.get("phone"),
            "allowlist_only": wa_info.get("allowlist_only", settings.WA_ALLOWLIST_ONLY),
        },
    }


# ---------------------------------------------------------------------------
# Rate Limiter liviano en memoria para endpoints de autenticación
# ---------------------------------------------------------------------------
_AUTH_HITS: dict[str, list[float]] = {}


def _check_auth_rate_limit(request: Request, max_requests: int = 15, window_seconds: int = 60) -> None:
    ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "unknown")).split(",")[0].strip()
    now = time.time()
    hits = [t for t in _AUTH_HITS.get(ip, []) if now - t < window_seconds]
    if len(hits) >= max_requests:
        raise HTTPException(status_code=429, detail="Demasiados intentos. Esperá un minuto y volvé a probar.")
    hits.append(now)
    _AUTH_HITS[ip] = hits


@app.post("/api/auth/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    _check_auth_rate_limit(request)
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if not user:
        user = db.query(User).filter(User.email == payload.email.strip()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Credenciales incorrectas")
    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
    if tenant and tenant.plan_status == "suspended":
        raise HTTPException(status_code=403, detail="Cuenta suspendida. Contactá al soporte de MoveFlow.")
    token = create_access_token(user.email, user.role, tenant_id=user.tenant_id)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"email": user.email, "role": user.role, "tenant_id": user.tenant_id},
        "tenant": serialize_tenant(tenant) if tenant else None,
    }


@app.get("/api/auth/me")
def me(user: User = Depends(require_admin)):
    return {"email": user.email, "role": user.role}


# ---------------------------------------------------------------------------
# Web Chat & WhatsApp Bridge Endpoints
# ---------------------------------------------------------------------------
@app.post("/api/chat/message")
async def chat_message(request: Request, db: Session = Depends(get_db)):
    content_type = request.headers.get("content-type", "")
    audio_bytes = None
    audio_mime = None
    if "multipart/form-data" in content_type:
        form = await request.form()
        session_id = str(form.get("session_id") or f"web_{uuid.uuid4().hex[:10]}")
        content = str(form.get("content") or "")
        name = str(form.get("name") or "") or None
        phone = str(form.get("phone") or "") or None
        channel = str(form.get("channel") or "web")
        upload = form.get("audio")
        if upload and hasattr(upload, "read"):
            audio_bytes = await upload.read()
            audio_mime = getattr(upload, "content_type", "audio/webm")
    else:
        body = await request.json()
        session_id = str(body.get("session_id") or f"web_{uuid.uuid4().hex[:10]}")
        content = str(body.get("content") or "")
        name = body.get("name")
        phone = body.get("phone")
        channel = str(body.get("channel") or "web")
        if body.get("audio_base64"):
            audio_bytes = base64.b64decode(body["audio_base64"])
            audio_mime = body.get("audio_mime", "audio/webm")

    return await _handle_passenger_inbound(
        db=db,
        session_id=session_id,
        channel=channel,
        content=content,
        name=name,
        phone=phone,
        audio_bytes=audio_bytes,
        audio_mime=audio_mime,
    )


@app.get("/api/chat/history/{session_id}")
def chat_history(session_id: str, db: Session = Depends(get_db)):
    customer = db.query(Customer).filter(Customer.session_id == session_id).first()
    if not customer:
        return {"session_id": session_id, "messages": []}
    msgs = db.query(Message).filter(Message.customer_id == customer.id).order_by(Message.id.asc()).all()
    return {"session_id": session_id, "messages": [serialize_message(m) for m in msgs]}


@app.post("/api/whatsapp/incoming")
async def whatsapp_incoming(payload: WhatsAppIncoming, db: Session = Depends(get_db)):
    if not settings.CENTRAL_ENABLED:
        return {"ok": True, "ignored": True, "reason": "central_disabled"}
    phone = normalize_phone(payload.phone)
    if not phone:
        raise HTTPException(status_code=400, detail="Teléfono inválido")
    # Prioridad 1: verificar si el remitente es un chofer activo respondiendo sobre un traslado
    if payload.text and not payload.audio_base64:
        driver_res = await _try_handle_driver_whatsapp_inbound(db, phone, payload.text)
        if driver_res is not None:
            return driver_res
    sid = f"wa_{phone}"
    allowed, reason = _passes_inbound_filter(db, "whatsapp", phone, payload.text or "", sid)
    if not allowed:
        return {"ok": True, "ignored": True, "reason": reason}
    audio_bytes = base64.b64decode(payload.audio_base64) if payload.audio_base64 else None
    return await _handle_passenger_inbound(
        db=db,
        session_id=sid,
        channel="whatsapp",
        content=payload.text,
        name=payload.name,
        phone=phone,
        audio_bytes=audio_bytes,
        audio_mime=payload.audio_mime or "audio/ogg",
    )


@app.get("/api/whatsapp/status")
async def whatsapp_status(_user: User = Depends(require_admin)):
    return await get_wa_status()


@app.put("/api/whatsapp/allowlist")
async def whatsapp_allowlist(payload: AllowlistUpdate, _user: User = Depends(require_admin)):
    res = await update_wa_allowlist(payload.allowlist_only, payload.allowed_numbers)
    await ws_manager.broadcast_admin({"type": "wa_status_changed", "data": res})
    return res


@app.post("/api/whatsapp/logout")
async def whatsapp_logout(_user: User = Depends(require_admin)):
    return await logout_whatsapp()


@app.post("/api/telegram/webhook")
async def telegram_webhook(request: Request):
    update = await request.json()
    await telegram_service.handle_update(update)
    return {"ok": True}


# ---------------------------------------------------------------------------
# WebSockets
# ---------------------------------------------------------------------------
@app.websocket("/ws/chat/{session_id}")
async def ws_chat(ws: WebSocket, session_id: str):
    await ws_manager.connect_chat(session_id, ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect_chat(session_id, ws)


@app.websocket("/ws/admin")
async def ws_admin(ws: WebSocket, token: str = ""):
    claims = verify_access_token(token)
    if not claims:
        await ws.close(code=4401)
        return
    tid = int(claims.get("tid", 1))
    await ws_manager.connect_admin(ws, tenant_id=tid)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect_admin(ws, tenant_id=tid)


# ---------------------------------------------------------------------------
# Admin CRM Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/admin/bookings")
def list_bookings(db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    rows = (
        db.query(Booking)
        .options(joinedload(Booking.customer), joinedload(Booking.driver))
        .filter(Booking.tenant_id == _user.tenant_id)
        .order_by(Booking.id.desc())
        .all()
    )
    return {"bookings": [serialize_booking(b, db) for b in rows]}


@app.patch("/api/admin/bookings/{booking_id}")
async def patch_booking(
    booking_id: int,
    payload: BookingPatch,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    booking = (
        db.query(Booking)
        .options(joinedload(Booking.customer), joinedload(Booking.driver))
        .filter(Booking.id == booking_id, Booking.tenant_id == _user.tenant_id)
        .first()
    )
    if not booking:
        raise HTTPException(status_code=404, detail="Reserva no encontrada")

    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(booking, k, v)
    db.commit()
    db.refresh(booking)
    serialized = serialize_booking(booking)
    await ws_manager.broadcast_admin({"type": "booking_updated", "booking": serialized}, tenant_id=_user.tenant_id)
    return serialized


@app.post("/api/admin/bookings/{booking_id}/approve")
async def approve_booking(
    booking_id: int,
    payload: ApproveRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    booking = db.query(Booking).options(joinedload(Booking.customer)).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Reserva no encontrada")
    return await approve_booking_flow(db, booking, adjusted_price=payload.estimated_price, note=payload.note)


@app.post("/api/admin/bookings/{booking_id}/reject")
async def reject_booking(
    booking_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    booking = db.query(Booking).options(joinedload(Booking.customer)).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Reserva no encontrada")
    booking.status = "cancelada"
    db.commit()
    await deliver_outbound(
        db,
        booking.customer,
        "Por el momento no contamos con disponibilidad para ese recorrido especial. Si querés consultar otra fecha u horario, escribinos por acá.",
        sender="sergio",
    )
    serialized = serialize_booking(booking)
    await ws_manager.broadcast_admin({"type": "booking_updated", "booking": serialized})
    return serialized


@app.post("/api/admin/bookings/{booking_id}/dispatch-driver")
async def dispatch_driver(
    booking_id: int,
    payload: DispatchRequest | None = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    booking = (
        db.query(Booking)
        .options(joinedload(Booking.customer), joinedload(Booking.driver))
        .filter(Booking.id == booking_id)
        .first()
    )
    if not booking:
        raise HTTPException(status_code=404, detail="Reserva no encontrada")

    p = payload or DispatchRequest()
    return await execute_driver_dispatch(
        db=db,
        booking=booking,
        driver_id=p.driver_id,
        pickup_datetime=p.pickup_datetime,
        estimated_price=p.estimated_price,
        note=p.note,
    )


@app.post("/api/admin/bookings/{booking_id}/driver-accept")
async def rest_driver_accept(booking_id: int, db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    booking = db.query(Booking).options(joinedload(Booking.customer), joinedload(Booking.driver)).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Reserva no encontrada")
    return await handle_driver_accept(db, booking)


@app.post("/api/admin/bookings/{booking_id}/driver-reject")
async def rest_driver_reject(booking_id: int, db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    booking = db.query(Booking).options(joinedload(Booking.customer), joinedload(Booking.driver)).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Reserva no encontrada")
    return await handle_driver_reject(db, booking)


@app.post("/api/admin/bookings/{booking_id}/driver-progress")
async def rest_driver_progress(
    booking_id: int,
    payload: DriverProgressRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    booking = db.query(Booking).options(joinedload(Booking.customer), joinedload(Booking.driver)).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Reserva no encontrada")
    return await handle_driver_progress(db, booking, payload.stage, notify_driver_wa=False)


def _save_app_setting(db: Session, key: str, value: str) -> None:
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    if row:
        row.value = value
    else:
        db.add(AppSetting(key=key, value=value))


def _serialize_admin_settings() -> dict[str, Any]:
    key = settings.GEMINI_API_KEY or ""
    hint = f"••••{key[-4:]}" if len(key) >= 4 else ("configurada" if key else "")
    return {
        "central_enabled": settings.CENTRAL_ENABLED,
        "company_name": settings.APP_NAME,
        "sergio_phone": settings.SERGIO_PHONE,
        "sergio_telegram_chat_id": settings.SERGIO_TELEGRAM_CHAT_ID,
        "owner_notify_channel": settings.OWNER_NOTIFY_CHANNEL,
        "inbound_channel": settings.INBOUND_CHANNEL,
        "inbound_filter_mode": settings.INBOUND_FILTER_MODE,
        "inbound_filter_keywords": settings.INBOUND_FILTER_KEYWORDS,
        "inbound_allowed_contacts": settings.INBOUND_ALLOWED_CONTACTS,
        "telegram_group_enabled": settings.TELEGRAM_GROUP_ENABLED,
        "telegram_group_id": settings.TELEGRAM_GROUP_ID,
        "ai_auto_reply_enabled": settings.AI_AUTO_REPLY_ENABLED,
        "gemini_model": settings.GEMINI_MODEL,
        "has_gemini_api_key": bool(key),
        "gemini_api_key_hint": hint,
        "driver_dispatch_channel": settings.DRIVER_DISPATCH_CHANNEL,
        "require_sergio_preapproval_all": settings.REQUIRE_SERGIO_PREAPPROVAL_ALL,
        "driver_accept_timeout_minutes": settings.DRIVER_ACCEPT_TIMEOUT_MINUTES,
        "special_trip_km_threshold": settings.SPECIAL_TRIP_KM_THRESHOLD,
        "night_surcharge_start": settings.NIGHT_SURCHARGE_START,
        "night_surcharge_end": settings.NIGHT_SURCHARGE_END,
        "google_reviews_url": settings.GOOGLE_REVIEWS_URL,
    }


@app.get("/api/admin/settings")
def get_admin_settings(_user: User = Depends(require_admin)):
    return _serialize_admin_settings()


@app.put("/api/admin/settings")
async def put_admin_settings(payload: SettingsUpdate, db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    if payload.central_enabled is not None:
        settings.CENTRAL_ENABLED = payload.central_enabled
        val = "true" if payload.central_enabled else "false"
        _save_app_setting(db, "central_enabled", val)
        _persist_env_var("CENTRAL_ENABLED", val)
    if payload.require_sergio_preapproval_all is not None:
        settings.REQUIRE_SERGIO_PREAPPROVAL_ALL = payload.require_sergio_preapproval_all
        val = "true" if payload.require_sergio_preapproval_all else "false"
        _save_app_setting(db, "require_sergio_preapproval_all", val)
        _persist_env_var("REQUIRE_SERGIO_PREAPPROVAL_ALL", val)
    if payload.driver_accept_timeout_minutes is not None and 2 <= payload.driver_accept_timeout_minutes <= 120:
        settings.DRIVER_ACCEPT_TIMEOUT_MINUTES = payload.driver_accept_timeout_minutes
        _save_app_setting(db, "driver_accept_timeout_minutes", str(payload.driver_accept_timeout_minutes))
        _persist_env_var("DRIVER_ACCEPT_TIMEOUT_MINUTES", str(payload.driver_accept_timeout_minutes))
    if payload.company_name is not None and payload.company_name.strip():
        settings.APP_NAME = payload.company_name.strip()
        _save_app_setting(db, "company_name", settings.APP_NAME)
    if payload.sergio_phone is not None:
        settings.SERGIO_PHONE = normalize_phone(payload.sergio_phone)
        _save_app_setting(db, "sergio_phone", settings.SERGIO_PHONE)
        _persist_env_var("SERGIO_PHONE", settings.SERGIO_PHONE)
    if payload.sergio_telegram_chat_id is not None:
        settings.SERGIO_TELEGRAM_CHAT_ID = payload.sergio_telegram_chat_id.strip()
        _save_app_setting(db, "sergio_telegram_chat_id", settings.SERGIO_TELEGRAM_CHAT_ID)
        _persist_env_var("SERGIO_TELEGRAM_CHAT_ID", settings.SERGIO_TELEGRAM_CHAT_ID)
    if payload.owner_notify_channel in {"solo_app", "whatsapp", "telegram", "whatsapp_y_telegram"}:
        settings.OWNER_NOTIFY_CHANNEL = payload.owner_notify_channel
        _save_app_setting(db, "owner_notify_channel", payload.owner_notify_channel)
        _persist_env_var("OWNER_NOTIFY_CHANNEL", payload.owner_notify_channel)
    sync_wa_filter = False
    if payload.inbound_channel in {"whatsapp", "telegram", "ambos"}:
        settings.INBOUND_CHANNEL = payload.inbound_channel
        _save_app_setting(db, "inbound_channel", payload.inbound_channel)
        _persist_env_var("INBOUND_CHANNEL", payload.inbound_channel)
    if payload.inbound_filter_mode in {"todos", "palabras_clave", "solo_prueba"}:
        settings.INBOUND_FILTER_MODE = payload.inbound_filter_mode
        _save_app_setting(db, "inbound_filter_mode", payload.inbound_filter_mode)
        _persist_env_var("INBOUND_FILTER_MODE", payload.inbound_filter_mode)
        sync_wa_filter = True
    if payload.inbound_filter_keywords is not None:
        settings.INBOUND_FILTER_KEYWORDS = payload.inbound_filter_keywords.strip()
        _save_app_setting(db, "inbound_filter_keywords", settings.INBOUND_FILTER_KEYWORDS)
        _persist_env_var("INBOUND_FILTER_KEYWORDS", settings.INBOUND_FILTER_KEYWORDS)
    if payload.inbound_allowed_contacts is not None:
        settings.INBOUND_ALLOWED_CONTACTS = payload.inbound_allowed_contacts.strip()
        _save_app_setting(db, "inbound_allowed_contacts", settings.INBOUND_ALLOWED_CONTACTS)
        _persist_env_var("INBOUND_ALLOWED_CONTACTS", settings.INBOUND_ALLOWED_CONTACTS)
        sync_wa_filter = True
    if sync_wa_filter:
        nums = [normalize_phone(x) for x in settings.INBOUND_ALLOWED_CONTACTS.replace("\n", ",").split(",") if normalize_phone(x)]
        await update_wa_allowlist(settings.INBOUND_FILTER_MODE == "solo_prueba", nums)
    if payload.telegram_group_enabled is not None:
        settings.TELEGRAM_GROUP_ENABLED = payload.telegram_group_enabled
        val = "true" if payload.telegram_group_enabled else "false"
        _save_app_setting(db, "telegram_group_enabled", val)
        _persist_env_var("TELEGRAM_GROUP_ENABLED", val)
    if payload.telegram_group_id is not None:
        settings.TELEGRAM_GROUP_ID = payload.telegram_group_id.strip()
        _save_app_setting(db, "telegram_group_id", settings.TELEGRAM_GROUP_ID)
        _persist_env_var("TELEGRAM_GROUP_ID", settings.TELEGRAM_GROUP_ID)
    if payload.ai_auto_reply_enabled is not None:
        settings.AI_AUTO_REPLY_ENABLED = payload.ai_auto_reply_enabled
        val = "true" if payload.ai_auto_reply_enabled else "false"
        _save_app_setting(db, "ai_auto_reply_enabled", val)
        _persist_env_var("AI_AUTO_REPLY_ENABLED", val)
    if payload.gemini_model is not None and payload.gemini_model.strip():
        settings.GEMINI_MODEL = payload.gemini_model.strip()
        _save_app_setting(db, "gemini_model", settings.GEMINI_MODEL)
        _persist_env_var("GEMINI_MODEL", settings.GEMINI_MODEL)
    if payload.gemini_api_key is not None:
        cleaned_key = payload.gemini_api_key.strip()
        # Only update if user explicitly sent a new key (or "__CLEAR__" to remove)
        if cleaned_key == "__CLEAR__":
            settings.GEMINI_API_KEY = ""
            _persist_env_var("GEMINI_API_KEY", "")
        elif cleaned_key:
            settings.GEMINI_API_KEY = cleaned_key
            _persist_env_var("GEMINI_API_KEY", cleaned_key)
    if payload.driver_dispatch_channel in {"whatsapp", "whatsapp_y_telegram", "telegram"}:
        settings.DRIVER_DISPATCH_CHANNEL = payload.driver_dispatch_channel
        _save_app_setting(db, "driver_dispatch_channel", payload.driver_dispatch_channel)
        _persist_env_var("DRIVER_DISPATCH_CHANNEL", payload.driver_dispatch_channel)
    if payload.special_trip_km_threshold is not None and 5 <= payload.special_trip_km_threshold <= 500:
        settings.SPECIAL_TRIP_KM_THRESHOLD = payload.special_trip_km_threshold
        _save_app_setting(db, "special_trip_km_threshold", str(payload.special_trip_km_threshold))
        _persist_env_var("SPECIAL_TRIP_KM_THRESHOLD", str(payload.special_trip_km_threshold))
    if payload.night_surcharge_start is not None and 0 <= payload.night_surcharge_start <= 23:
        settings.NIGHT_SURCHARGE_START = payload.night_surcharge_start
        _save_app_setting(db, "night_surcharge_start", str(payload.night_surcharge_start))
        _persist_env_var("NIGHT_SURCHARGE_START", str(payload.night_surcharge_start))
    if payload.night_surcharge_end is not None and 0 <= payload.night_surcharge_end <= 23:
        settings.NIGHT_SURCHARGE_END = payload.night_surcharge_end
        _save_app_setting(db, "night_surcharge_end", str(payload.night_surcharge_end))
        _persist_env_var("NIGHT_SURCHARGE_END", str(payload.night_surcharge_end))
    if payload.google_reviews_url is not None and payload.google_reviews_url.strip():
        settings.GOOGLE_REVIEWS_URL = payload.google_reviews_url.strip()
        _save_app_setting(db, "google_reviews_url", settings.GOOGLE_REVIEWS_URL)
        _persist_env_var("GOOGLE_REVIEWS_URL", settings.GOOGLE_REVIEWS_URL)
    db.commit()
    out = {"ok": True, **_serialize_admin_settings()}
    await ws_manager.broadcast_admin({"type": "settings_updated", "settings": out})
    return out


@app.post("/api/admin/ai/test")
async def admin_test_ai(payload: AiTestRequest, _user: User = Depends(require_admin)):
    return await test_llm_connection(payload.sample_text)


@app.post("/api/auth/change-password")
def change_password(payload: ChangePasswordRequest, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Contraseña actual incorrecta")
    if len(payload.new_password.strip()) < 6:
        raise HTTPException(status_code=400, detail="La nueva contraseña debe tener al menos 6 caracteres")
    user.password_hash = hash_password(payload.new_password.strip())
    db.commit()
    return {"ok": True}


@app.get("/api/push/public-key")
def push_public_key(_user: User = Depends(require_admin)):
    return {"public_key": get_vapid_public_key()}


@app.post("/api/push/subscribe")
def push_subscribe(payload: PushSubscribeRequest, db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    p256dh = (payload.keys or {}).get("p256dh", "")
    auth = (payload.keys or {}).get("auth", "")
    if not payload.endpoint or not p256dh or not auth:
        raise HTTPException(status_code=400, detail="Suscripción Push incompleta")
    sub = save_subscription(db, payload.endpoint, p256dh, auth, payload.user_agent)
    return {"ok": True, "id": sub.id}


@app.post("/api/push/test")
def push_test(db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    res = send_push_to_all(
        db,
        title="Monit Tour · Notificaciones activas",
        body="Vas a recibir avisos al instante cuando entren consultas, confirmaciones o avances de choferes.",
        url="/",
        tag="test-push",
    )
    return {"ok": True, **res}


@app.get("/api/admin/customers")
def list_customers(db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    customers = db.query(Customer).filter(Customer.tenant_id == _user.tenant_id).order_by(Customer.id.desc()).all()
    out = []
    for c in customers:
        last = db.query(Message).filter(Message.customer_id == c.id).order_by(Message.id.desc()).first()
        out.append(serialize_customer(c, last))
    return {"customers": out}


@app.get("/api/admin/customers/{customer_id}/messages")
def list_customer_messages(customer_id: int, db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    cust = db.query(Customer).filter(Customer.id == customer_id, Customer.tenant_id == _user.tenant_id).first()
    if not cust:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    msgs = db.query(Message).filter(Message.customer_id == customer_id).order_by(Message.id.asc()).all()
    return {"customer": serialize_customer(cust), "messages": [serialize_message(m) for m in msgs]}


@app.post("/api/admin/customers/{customer_id}/reply")
async def manual_reply(
    customer_id: int,
    payload: ManualReplyRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    cust = db.query(Customer).filter(Customer.id == customer_id, Customer.tenant_id == _user.tenant_id).first()
    if not cust:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    msg = await deliver_outbound(db, cust, payload.content.strip(), sender="sergio")
    return {"ok": True, "message": serialize_message(msg)}


@app.post("/api/admin/customers/{customer_id}/toggle-ai")
async def toggle_ai(customer_id: int, db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    cust = db.query(Customer).filter(Customer.id == customer_id, Customer.tenant_id == _user.tenant_id).first()
    if not cust:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    cust.ai_paused = not cust.ai_paused
    db.commit()
    serialized = serialize_customer(cust)
    await ws_manager.broadcast_admin({"type": "customer_updated", "customer": serialized}, tenant_id=_user.tenant_id)
    return serialized


@app.get("/api/admin/pricing")
def get_pricing(db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    rules = db.query(PricingRule).filter(PricingRule.tenant_id == _user.tenant_id).order_by(PricingRule.id.asc()).all()
    return {"pricing_rules": [serialize_pricing(r) for r in rules]}


@app.put("/api/admin/pricing")
async def put_pricing(
    rules: list[PricingRuleUpdate],
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    updated = []
    for item in rules:
        if item.id:
            row = db.query(PricingRule).filter(PricingRule.id == item.id, PricingRule.tenant_id == _user.tenant_id).first()
        else:
            row = (
                db.query(PricingRule)
                .filter(
                    PricingRule.tenant_id == _user.tenant_id,
                    PricingRule.zone_or_service == item.zone_or_service,
                    PricingRule.vehicle_type == item.vehicle_type,
                )
                .first()
            )
        if row:
            row.zone_or_service = item.zone_or_service
            row.vehicle_type = item.vehicle_type
            row.base_price = item.base_price
            row.per_km_extra = item.per_km_extra
            row.currency = item.currency
        else:
            row = PricingRule(
                tenant_id=_user.tenant_id,
                zone_or_service=item.zone_or_service,
                vehicle_type=item.vehicle_type,
                base_price=item.base_price,
                per_km_extra=item.per_km_extra,
                currency=item.currency,
            )
            db.add(row)
        db.flush()
        updated.append(row)
    db.commit()
    out = [serialize_pricing(r) for r in updated]
    await ws_manager.broadcast_admin({"type": "pricing_updated", "pricing_rules": out}, tenant_id=_user.tenant_id)
    return {"ok": True, "pricing_rules": out}


@app.get("/api/admin/drivers")
def list_drivers(db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    return {
        "drivers": [
            serialize_driver(d)
            for d in db.query(Driver).filter(Driver.tenant_id == _user.tenant_id).order_by(Driver.id.asc()).all()
        ]
    }


@app.post("/api/admin/drivers")
def create_driver(payload: DriverCreate, db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    pref = (payload.preferred_channel or "default").strip().lower()
    if pref not in {"default", "whatsapp", "telegram", "whatsapp_y_telegram"}:
        pref = "default"
    drv = Driver(
        tenant_id=_user.tenant_id,
        name=payload.name.strip(),
        phone=normalize_phone(payload.phone) if payload.phone else None,
        telegram_chat_id=(payload.telegram_chat_id or "").strip() or None,
        preferred_channel=pref,
        vehicle_type=payload.vehicle_type,
        vehicle_model=(payload.vehicle_model or "").strip() or None,
        license_plate=(payload.license_plate or "").strip().upper() or None,
        active=payload.active,
    )
    db.add(drv)
    db.commit()
    db.refresh(drv)
    return serialize_driver(drv)


@app.patch("/api/admin/drivers/{driver_id}")
def patch_driver(driver_id: int, payload: DriverPatch, db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    drv = db.query(Driver).filter(Driver.id == driver_id, Driver.tenant_id == _user.tenant_id).first()
    if not drv:
        raise HTTPException(status_code=404, detail="Chofer no encontrado")
    data = payload.model_dump(exclude_unset=True)
    if "phone" in data:
        data["phone"] = normalize_phone(data["phone"]) if data["phone"] else None
    if "telegram_chat_id" in data:
        data["telegram_chat_id"] = (data["telegram_chat_id"] or "").strip() or None
    if "preferred_channel" in data:
        pref = (data["preferred_channel"] or "default").strip().lower()
        data["preferred_channel"] = pref if pref in {"default", "whatsapp", "telegram", "whatsapp_y_telegram"} else "default"
    if "license_plate" in data and data["license_plate"]:
        data["license_plate"] = data["license_plate"].strip().upper()
    for k, v in data.items():
        setattr(drv, k, v)
    db.commit()
    db.refresh(drv)
    return serialize_driver(drv)


@app.delete("/api/admin/drivers/{driver_id}")
def delete_driver(driver_id: int, db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    drv = db.query(Driver).filter(Driver.id == driver_id, Driver.tenant_id == _user.tenant_id).first()
    if not drv:
        raise HTTPException(status_code=404, detail="Chofer no encontrado")
    db.delete(drv)
    db.commit()
    return {"ok": True, "deleted_id": driver_id}


@app.get("/api/admin/metrics/weekly")
def weekly_metrics(db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    return build_weekly_metrics(db)


@app.post("/api/admin/simulate/{event_type}")
async def simulate_event(
    event_type: str,
    payload: SimulateRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    if event_type == "weekly_summary":
        return await send_weekly_summary(db)

    booking = None
    if payload.booking_id:
        booking = (
            db.query(Booking)
            .options(joinedload(Booking.customer), joinedload(Booking.driver))
            .filter(Booking.id == payload.booking_id)
            .first()
        )
    else:
        booking = (
            db.query(Booking)
            .options(joinedload(Booking.customer), joinedload(Booking.driver))
            .order_by(Booking.id.desc())
            .first()
        )
    if not booking:
        raise HTTPException(status_code=404, detail="No hay reservas para simular este evento")

    if event_type == "reminder_24h":
        res = await trigger_confirmation_reminder(db, booking, hours_before=24)
    elif event_type == "reminder_3h":
        res = await trigger_confirmation_reminder(db, booking, hours_before=3)
    elif event_type == "flight_delay":
        res = await trigger_flight_delay_alert(db, booking, delay_minutes=payload.delay_minutes, new_eta=payload.new_eta)
    elif event_type == "return_offer_48h":
        res = await trigger_return_offer_48h(db, booking)
    elif event_type == "rating_request":
        res = await trigger_rating_request(db, booking)
    else:
        raise HTTPException(status_code=400, detail=f"Evento desconocido: {event_type}")

    await ws_manager.broadcast_admin({"type": "booking_updated", "booking": serialize_booking(booking)})
    return res


# ---------------------------------------------------------------------------
# Static Frontend & Uploads
# ---------------------------------------------------------------------------
app.mount("/uploads", StaticFiles(directory=str(settings.UPLOADS_DIR)), name="uploads")


# ---------------------------------------------------------------------------
# MoveFlow Router (Multi-Tenant, Branding, BYOK, Borrado Libre y Superadmin)
# ---------------------------------------------------------------------------
app.include_router(build_moveflow_router(create_access_token, require_admin))
app.include_router(build_agent_router(require_admin, broadcast_admin_fn=ws_manager.broadcast_admin))


# ---------------------------------------------------------------------------
# App Android nativa MoveFlow — distribución directa sin Google Play
# ---------------------------------------------------------------------------
ANDROID_APK_NAME = "moveflow.apk"
LEGACY_APK_NAME = "monit-tour.apk"


def _resolve_apk_file() -> Path | None:
    for name in (ANDROID_APK_NAME, LEGACY_APK_NAME):
        p = settings.ANDROID_DIR / name
        if p.exists():
            return p
    return None


def _read_android_json(name: str) -> Any:
    target = settings.ANDROID_DIR / name
    if not target.exists():
        return None
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        logger.warning("No se pudo leer %s", target)
        return None


@app.get("/.well-known/assetlinks.json")
def serve_assetlinks():
    """Digital Asset Links."""
    data = _read_android_json("assetlinks.json")
    if data is None:
        fingerprints = [f.strip().upper() for f in settings.ANDROID_SHA256_FINGERPRINTS.split(",") if f.strip()]
        data = (
            [
                {
                    "relation": ["delegate_permission/common.handle_all_urls"],
                    "target": {
                        "namespace": "android_app",
                        "package_name": settings.ANDROID_PACKAGE_ID,
                        "sha256_cert_fingerprints": fingerprints,
                    },
                }
            ]
            if fingerprints
            else []
        )
    return JSONResponse(data, headers={"Cache-Control": "public, max-age=300"})


@app.get("/api/app/version")
def android_app_version():
    release = _read_android_json("release.json") or {}
    apk = _resolve_apk_file()
    return {
        "available": bool(release) and apk is not None,
        "package_id": release.get("package_id") or settings.ANDROID_PACKAGE_ID,
        "version_code": int(release.get("version_code", 0) or 0),
        "version_name": release.get("version_name", ""),
        "notes": release.get("notes", ""),
        "published_at": release.get("published_at", ""),
        "sha256": release.get("sha256", ""),
        "apk_url": f"/app/{apk.name}" if apk else f"/app/{ANDROID_APK_NAME}",
    }


@app.get(f"/app/{ANDROID_APK_NAME}")
@app.get(f"/app/{LEGACY_APK_NAME}")
def download_android_apk():
    target = _resolve_apk_file()
    if not target:
        raise HTTPException(status_code=404, detail="Todavía no hay una versión de la app publicada")
    return FileResponse(
        target,
        media_type="application/vnd.android.package-archive",
        filename=ANDROID_APK_NAME,
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/app")
def serve_android_download_page():
    return FileResponse(FRONTEND_DIR / "descargar.html", media_type="text/html")


@app.get("/offline.html")
def serve_offline():
    return FileResponse(FRONTEND_DIR / "offline.html", media_type="text/html")


@app.get("/widget.js")
def serve_widget():
    return FileResponse(FRONTEND_DIR / "widget.js", media_type="application/javascript")


@app.get("/demo-web.html")
def serve_demo_web():
    return FileResponse(FRONTEND_DIR / "demo-web.html", media_type="text/html")


@app.get("/styles.css")
def serve_styles():
    return FileResponse(FRONTEND_DIR / "styles.css", media_type="text/css")


@app.get("/app.js")
def serve_app_js():
    return FileResponse(FRONTEND_DIR / "app.js", media_type="application/javascript")


@app.get("/manifest.webmanifest")
def serve_manifest():
    return FileResponse(FRONTEND_DIR / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js")
def serve_sw():
    return FileResponse(FRONTEND_DIR / "sw.js", media_type="application/javascript")


@app.get("/icons/{filename}")
def serve_icon(filename: str):
    safe = Path(filename).name
    target = FRONTEND_DIR / "icons" / safe
    if not target.exists():
        raise HTTPException(status_code=404, detail="Ícono no encontrado")
    return FileResponse(target, media_type="image/png")


@app.get("/")
def serve_index():
    return FileResponse(FRONTEND_DIR / "index.html", media_type="text/html")
