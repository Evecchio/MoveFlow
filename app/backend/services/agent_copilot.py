from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import shutil
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from backend.config import normalize_phone, settings
from backend.models import (
    AgentMessage,
    AgentPendingAction,
    AgentThread,
    AppSetting,
    Booking,
    Customer,
    Driver,
    Message,
    PricingRule,
    Tenant,
    TenantBotConfig,
    User,
)
from backend.services.ai_orchestrator import (
    LAST_AI_DIAGNOSTIC,
    get_or_create_bot_config,
    resolve_tenant_gemini_config,
    simulate_bot_style,
)
from backend.services.pricing_engine import calculate_quote, format_ars
from backend.services.whatsapp_client import get_wa_status, logout_whatsapp, send_whatsapp_message

logger = logging.getLogger("moveflow.agent")

HIGH_RISK_TOOLS = {
    "approve_booking",
    "reject_booking",
    "dispatch_driver",
    "delete_booking",
    "send_whatsapp_to_customer",
    "delete_customer",
    "delete_driver",
    "bulk_adjust_pricing",
    "delete_pricing_rule",
    "update_bot_style",
    "revert_bot_style",
    "logout_whatsapp_session",
}

OWNER_ONLY_TOOLS = {
    "delete_customer",
    "delete_booking",
    "delete_driver",
    "delete_pricing_rule",
    "bulk_adjust_pricing",
    "update_branding",
    "update_operational_settings",
    "logout_whatsapp_session",
}

WRITE_TOOLS = HIGH_RISK_TOOLS | {
    "update_customer_crm",
    "toggle_customer_ai",
    "create_driver",
    "update_driver",
    "upsert_pricing_rule",
    "update_operational_settings",
    "update_branding",
}

TOOL_LABELS = {
    "list_bookings": "Consultó reservas",
    "get_booking_detail": "Revisó detalle de reserva",
    "calculate_quote": "Calculó tarifa determinística",
    "search_customers": "Buscó clientes CRM",
    "get_customer_detail_and_chat": "Leyó ficha y chat de cliente",
    "get_crm_overview": "Consultó KPIs comerciales",
    "list_drivers": "Consultó choferes",
    "list_pricing_rules": "Consultó tarifario",
    "get_bot_style": "Leyó reglas del bot",
    "simulate_bot_style": "Simuló respuestas del bot",
    "get_system_and_whatsapp_status": "Verificó estado del servidor",
    "open_native_screen": "Preparó acceso directo",
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _round_price(value: float, round_to: int = 0) -> float:
    if round_to and round_to > 0:
        return float(round(value / round_to) * round_to)
    return float(round(value))


def _set_app_setting(db: Session, key: str, value: str) -> None:
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    if row:
        row.value = str(value)
    else:
        db.add(AppSetting(key=key, value=str(value)))


# ---------------------------------------------------------------------------
# Read Tools (execution immediate, strictly scoped to tenant_id)
# ---------------------------------------------------------------------------
async def _exec_read_tool(
    db: Session,
    user: User,
    tool_name: str,
    args: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Ejecuta una herramienta de lectura y devuelve (result_dict, optional_ui_action)."""
    tid = int(user.tenant_id)
    ui_action: dict[str, Any] | None = None

    if tool_name == "list_bookings":
        status = (args.get("status") or "").strip()
        only_unassigned = bool(args.get("only_unassigned", False))
        limit = max(1, min(30, int(args.get("limit") or 15)))
        q = db.query(Booking).filter(Booking.tenant_id == tid)
        if status:
            q = q.filter(Booking.status == status)
        if only_unassigned:
            q = q.filter(Booking.driver_id.is_(None))
        rows = q.order_by(Booking.id.desc()).limit(limit).all()
        items = []
        for b in rows:
            items.append(
                {
                    "id": b.id,
                    "status": b.status,
                    "customer_id": b.customer_id,
                    "customer_name": b.customer.name if b.customer else None,
                    "customer_phone": b.customer.phone if b.customer else None,
                    "pickup_address": b.pickup_address,
                    "destination": b.destination,
                    "pickup_datetime": b.pickup_datetime,
                    "passengers": b.passengers,
                    "vehicle_type": b.vehicle_type,
                    "estimated_price": b.estimated_price,
                    "currency": b.currency,
                    "driver_id": b.driver_id,
                    "driver_name": b.driver.name if b.driver else None,
                    "rating": b.rating,
                }
            )
        return {"count": len(items), "bookings": items}, None

    if tool_name == "get_booking_detail":
        bid = int(args.get("booking_id") or 0)
        b = db.query(Booking).filter(Booking.id == bid, Booking.tenant_id == tid).first()
        if not b:
            return {"error": f"No se encontró la reserva #{bid} en tu empresa."}, None
        return {
            "id": b.id,
            "status": b.status,
            "customer_id": b.customer_id,
            "customer_name": b.customer.name if b.customer else None,
            "customer_phone": b.customer.phone if b.customer else None,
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
            "vehicle_type": b.vehicle_type,
            "estimated_price": b.estimated_price,
            "currency": b.currency,
            "driver_id": b.driver_id,
            "driver_name": b.driver.name if b.driver else None,
            "driver_progress": b.driver_progress,
            "rating": b.rating,
            "rating_comment": b.rating_comment,
        }, None

    if tool_name == "calculate_quote":
        dummy = Booking(
            tenant_id=tid,
            customer_id=0,
            pickup_address=str(args.get("pickup_address") or ""),
            destination=str(args.get("destination") or ""),
            pickup_datetime=str(args.get("pickup_datetime") or ""),
            passengers=int(args.get("passengers") or 1),
            large_bags=int(args.get("large_bags") or 0),
            stops=str(args.get("stops") or "") or None,
            distance_km=float(args["distance_km"]) if args.get("distance_km") is not None else None,
        )
        raw_hint = f"{dummy.pickup_address} a {dummy.destination}"
        q = calculate_quote(db, dummy, raw_text=raw_hint)
        return {
            "vehicle_type": q.vehicle_type,
            "service_zone": q.service_zone,
            "estimated_price": q.estimated_price,
            "formatted_price": format_ars(q.estimated_price, q.currency),
            "currency": q.currency,
            "requires_approval": q.requires_approval,
            "approval_reason": q.approval_reason,
        }, None

    if tool_name == "search_customers":
        query_text = (args.get("query") or "").strip().lower()
        tag_filter = (args.get("tag") or "").strip().lower()
        rows = db.query(Customer).filter(Customer.tenant_id == tid).order_by(Customer.id.desc()).limit(100).all()
        out = []
        for c in rows:
            blob = " ".join(
                str(x or "") for x in (c.name, c.phone, c.email, c.company, c.tags, c.notes)
            ).lower()
            if query_text and query_text not in blob:
                continue
            if tag_filter and tag_filter not in (c.tags or "").lower():
                continue
            out.append(
                {
                    "id": c.id,
                    "name": c.name,
                    "phone": c.phone,
                    "email": c.email,
                    "company": c.company,
                    "tags": [t.strip() for t in (c.tags or "").split(",") if t.strip()],
                    "ai_paused": c.ai_paused,
                    "channel": c.channel,
                }
            )
            if len(out) >= 20:
                break
        return {"count": len(out), "customers": out}, None

    if tool_name == "get_customer_detail_and_chat":
        cid = int(args.get("customer_id") or 0)
        c = db.query(Customer).filter(Customer.id == cid, Customer.tenant_id == tid).first()
        if not c:
            return {"error": f"No se encontró el cliente #{cid}."}, None
        msgs = (
            db.query(Message)
            .filter(Message.customer_id == c.id)
            .order_by(Message.id.desc())
            .limit(15)
            .all()
        )
        bks = (
            db.query(Booking)
            .filter(Booking.customer_id == c.id, Booking.tenant_id == tid)
            .order_by(Booking.id.desc())
            .limit(10)
            .all()
        )
        return {
            "customer": {
                "id": c.id,
                "name": c.name,
                "phone": c.phone,
                "email": c.email,
                "company": c.company,
                "tags": [t.strip() for t in (c.tags or "").split(",") if t.strip()],
                "notes": c.notes,
                "ai_paused": c.ai_paused,
                "language": c.language,
            },
            "recent_messages": [
                {"sender": m.sender, "content": m.content, "created_at": m.created_at.isoformat()}
                for m in reversed(msgs)
            ],
            "bookings": [
                {
                    "id": b.id,
                    "status": b.status,
                    "route": f"{b.pickup_address or '?'} -> {b.destination or '?'}",
                    "pickup_datetime": b.pickup_datetime,
                    "estimated_price": b.estimated_price,
                    "rating": b.rating,
                }
                for b in bks
            ],
        }, None

    if tool_name == "get_crm_overview":
        customers_count = db.query(Customer).filter(Customer.tenant_id == tid).count()
        bks = db.query(Booking).filter(Booking.tenant_id == tid).all()
        confirmed_statuses = {"confirmada", "en_curso", "finalizada", "pendiente_despacho"}
        confirmed = [b for b in bks if b.status in confirmed_statuses]
        pending_quotes = [b for b in bks if b.status in {"presupuesto_enviado", "esperando_aprobacion"}]
        revenue = sum(float(b.estimated_price or 0) for b in confirmed)
        ratings = [b.rating for b in bks if b.rating is not None]
        return {
            "total_customers": customers_count,
            "total_bookings": len(bks),
            "confirmed_bookings": len(confirmed),
            "pending_quotes": len(pending_quotes),
            "conversion_rate_pct": round((len(confirmed) / len(bks) * 100.0), 1) if bks else 0.0,
            "estimated_revenue": revenue,
            "avg_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
            "low_ratings_count": sum(1 for r in ratings if r <= 3),
        }, None

    if tool_name == "list_drivers":
        rows = db.query(Driver).filter(Driver.tenant_id == tid).order_by(Driver.id.asc()).all()
        return {
            "count": len(rows),
            "drivers": [
                {
                    "id": d.id,
                    "name": d.name,
                    "phone": d.phone,
                    "vehicle_type": d.vehicle_type,
                    "vehicle_model": d.vehicle_model,
                    "license_plate": d.license_plate,
                    "active": d.active,
                }
                for d in rows
            ],
        }, None

    if tool_name == "list_pricing_rules":
        rows = (
            db.query(PricingRule)
            .filter(PricingRule.tenant_id == tid)
            .order_by(PricingRule.zone_or_service.asc(), PricingRule.vehicle_type.asc())
            .all()
        )
        return {
            "count": len(rows),
            "rules": [
                {
                    "id": r.id,
                    "zone_or_service": r.zone_or_service,
                    "vehicle_type": r.vehicle_type,
                    "base_price": r.base_price,
                    "per_km_extra": r.per_km_extra,
                    "currency": r.currency,
                }
                for r in rows
            ],
        }, None

    if tool_name == "get_bot_style":
        cfg = get_or_create_bot_config(db, tid)
        return {
            "style_instructions": cfg.style_instructions,
            "concise_after_greeting": cfg.concise_after_greeting,
            "version": cfg.version,
            "has_previous_version": bool(cfg.previous_instructions),
            "updated_at": cfg.updated_at.isoformat() if cfg.updated_at else None,
        }, None

    if tool_name == "simulate_bot_style":
        cfg = get_or_create_bot_config(db, tid)
        instructions = str(args.get("style_instructions") or cfg.style_instructions)
        concise = (
            bool(args["concise_after_greeting"])
            if "concise_after_greeting" in args and args["concise_after_greeting"] is not None
            else cfg.concise_after_greeting
        )
        sim = await simulate_bot_style(db, tid, instructions, concise_after_greeting=concise)
        return sim, None

    if tool_name == "get_system_and_whatsapp_status":
        wa = await get_wa_status()
        usage = shutil.disk_usage(settings.APP_DIR)
        api_key, model = resolve_tenant_gemini_config(db, tid)
        return {
            "central_enabled": settings.CENTRAL_ENABLED,
            "require_preapproval_all": settings.REQUIRE_SERGIO_PREAPPROVAL_ALL,
            "gemini_configured": bool(api_key),
            "gemini_model": model,
            "last_ai_engine": LAST_AI_DIAGNOSTIC.get("engine"),
            "disk_free_gb": round(usage.free / (1024**3), 2),
            "disk_total_gb": round(usage.total / (1024**3), 2),
            "whatsapp": {
                "connected": bool(wa.get("connected")),
                "status": wa.get("status"),
                "phone": wa.get("phone"),
            },
        }, None

    if tool_name == "open_native_screen":
        screen = str(args.get("screen") or "").strip().lower()
        mapping = {
            "server_setup": ("Abrir Configuración de Servidor / VPS", "server_setup"),
            "whatsapp_qr": ("Abrir Visor de WhatsApp QR", "whatsapp_qr"),
            "pricing_manager": ("Abrir Editor de Tarifario", "pricing_manager"),
        }
        label, key = mapping.get(screen, ("Abrir Configuración de Servidor / VPS", "server_setup"))
        ui_action = {"type": key, "label": label}
        return {"ok": True, "screen": key, "button_label": label}, ui_action

    return {"error": f"Herramienta desconocida: {tool_name}"}, None


# ---------------------------------------------------------------------------
# Pending Action Proposal (Write / High-Risk Tools)
# ---------------------------------------------------------------------------
async def _propose_write_action(
    db: Session,
    user: User,
    thread_id: int,
    tool_name: str,
    args: dict[str, Any],
) -> tuple[AgentPendingAction | None, dict[str, Any]]:
    tid = int(user.tenant_id)
    if tool_name in OWNER_ONLY_TOOLS and user.role == "operador":
        return None, {
            "error": "Tu rol actual (operador) no tiene permisos para ejecutar esta acción administrativa. Pedile a un owner/admin."
        }

    summary = ""
    preview: dict[str, Any] = {}
    risk_level = "high" if tool_name in HIGH_RISK_TOOLS else "write"

    if tool_name == "approve_booking":
        bid = int(args.get("booking_id") or 0)
        b = db.query(Booking).filter(Booking.id == bid, Booking.tenant_id == tid).first()
        if not b:
            return None, {"error": f"No se encontró la reserva #{bid}."}
        price = float(args.get("price") or b.estimated_price or 0)
        note = str(args.get("note") or "").strip()
        summary = f"Aprobar reserva #{b.id} por {format_ars(price, b.currency)} y enviar presupuesto al cliente ({b.customer.name if b.customer else 'Sin nombre'})."
        preview = {
            "type": "kv",
            "rows": [
                {"label": "Reserva", "value": f"#{b.id} · {b.pickup_address or '?'} → {b.destination or '?'}"},
                {"label": "Tarifa", "value": format_ars(price, b.currency)},
                {"label": "Nota", "value": note or "Sin nota adicional"},
            ],
        }
        args = {"booking_id": bid, "price": price, "note": note}

    elif tool_name == "reject_booking":
        bid = int(args.get("booking_id") or 0)
        b = db.query(Booking).filter(Booking.id == bid, Booking.tenant_id == tid).first()
        if not b:
            return None, {"error": f"No se encontró la reserva #{bid}."}
        reason = str(args.get("reason") or "Sin disponibilidad en ese horario").strip()
        summary = f"Rechazar y cancelar la reserva #{b.id} ({b.pickup_address or '?'} → {b.destination or '?'})."
        preview = {"type": "kv", "rows": [{"label": "Reserva", "value": f"#{b.id}"}, {"label": "Motivo", "value": reason}]}
        args = {"booking_id": bid, "reason": reason}

    elif tool_name == "dispatch_driver":
        bid = int(args.get("booking_id") or 0)
        did = int(args.get("driver_id") or 0)
        b = db.query(Booking).filter(Booking.id == bid, Booking.tenant_id == tid).first()
        d = db.query(Driver).filter(Driver.id == did, Driver.tenant_id == tid).first()
        if not b:
            return None, {"error": f"No se encontró la reserva #{bid}."}
        if not d:
            return None, {"error": f"No se encontró el chofer #{did}."}
        summary = f"Asignar y despachar a {d.name} para la reserva #{b.id} ({b.pickup_datetime or 'sin hora'})."
        preview = {
            "type": "kv",
            "rows": [
                {"label": "Reserva", "value": f"#{b.id} · {b.pickup_address or '?'} → {b.destination or '?'}"},
                {"label": "Chofer", "value": f"{d.name} ({d.vehicle_type})"},
                {"label": "WhatsApp chofer", "value": d.phone or "Sin teléfono"},
            ],
        }
        args = {"booking_id": bid, "driver_id": did}

    elif tool_name == "delete_booking":
        bid = int(args.get("booking_id") or 0)
        b = db.query(Booking).filter(Booking.id == bid, Booking.tenant_id == tid).first()
        if not b:
            return None, {"error": f"No se encontró la reserva #{bid}."}
        summary = f"Eliminar definitivamente la reserva #{b.id} ({b.pickup_address or '?'} → {b.destination or '?'})."
        preview = {"type": "kv", "rows": [{"label": "Reserva", "value": f"#{b.id}"}, {"label": "Estado", "value": b.status}]}
        args = {"booking_id": bid}

    elif tool_name == "update_customer_crm":
        cid = int(args.get("customer_id") or 0)
        c = db.query(Customer).filter(Customer.id == cid, Customer.tenant_id == tid).first()
        if not c:
            return None, {"error": f"No se encontró el cliente #{cid}."}
        changes = []
        for field in ("name", "phone", "email", "company", "tags", "notes"):
            if field in args and args[field] is not None:
                changes.append({"label": field, "value": str(args[field])})
        summary = f"Actualizar ficha CRM de {c.name or f'Cliente #{c.id}'}."
        preview = {"type": "kv", "rows": changes or [{"label": "Cliente", "value": f"#{c.id}"}]}

    elif tool_name == "toggle_customer_ai":
        cid = int(args.get("customer_id") or 0)
        c = db.query(Customer).filter(Customer.id == cid, Customer.tenant_id == tid).first()
        if not c:
            return None, {"error": f"No se encontró el cliente #{cid}."}
        paused = bool(args.get("ai_paused"))
        summary = f"{'Pausar' if paused else 'Reanudar'} la respuesta automática de IA para {c.name or f'Cliente #{c.id}'}."
        preview = {"type": "kv", "rows": [{"label": "Cliente", "value": c.name or f"#{c.id}"}, {"label": "IA", "value": "Pausada (manual)" if paused else "Activa"}]}
        args = {"customer_id": cid, "ai_paused": paused}

    elif tool_name == "send_whatsapp_to_customer":
        cid = int(args.get("customer_id") or 0)
        text = str(args.get("message") or "").strip()
        c = db.query(Customer).filter(Customer.id == cid, Customer.tenant_id == tid).first()
        if not c:
            return None, {"error": f"No se encontró el cliente #{cid}."}
        if not text:
            return None, {"error": "El mensaje no puede estar vacío."}
        summary = f"Enviar mensaje por WhatsApp a {c.name or c.phone or f'Cliente #{c.id}'}."
        preview = {"type": "kv", "rows": [{"label": "Destinatario", "value": f"{c.name or 'Cliente'} ({c.phone or c.channel})"}, {"label": "Mensaje", "value": text}]}
        args = {"customer_id": cid, "message": text}

    elif tool_name == "delete_customer":
        cid = int(args.get("customer_id") or 0)
        c = db.query(Customer).filter(Customer.id == cid, Customer.tenant_id == tid).first()
        if not c:
            return None, {"error": f"No se encontró el cliente #{cid}."}
        summary = f"Eliminar definitivamente al cliente {c.name or f'#{c.id}'} junto con sus mensajes y reservas."
        preview = {"type": "kv", "rows": [{"label": "Cliente", "value": f"{c.name or 'Sin nombre'} ({c.phone or '-'})"}]}
        args = {"customer_id": cid}

    elif tool_name == "create_driver":
        name = str(args.get("name") or "").strip()
        if not name:
            return None, {"error": "Falta el nombre del chofer."}
        vtype = str(args.get("vehicle_type") or "auto").strip().lower()
        if vtype not in {"auto", "minivan", "combi_19"}:
            vtype = "auto"
        summary = f"Dar de alta al chofer {name} ({vtype})."
        preview = {
            "type": "kv",
            "rows": [
                {"label": "Nombre", "value": name},
                {"label": "Vehículo", "value": f"{vtype} · {args.get('vehicle_model') or '-'} ({args.get('license_plate') or '-'})"},
                {"label": "Teléfono", "value": str(args.get("phone") or "-")},
            ],
        }
        args = {
            "name": name,
            "phone": str(args.get("phone") or "").strip(),
            "vehicle_type": vtype,
            "vehicle_model": str(args.get("vehicle_model") or "").strip(),
            "license_plate": str(args.get("license_plate") or "").strip().upper(),
        }

    elif tool_name == "update_driver":
        did = int(args.get("driver_id") or 0)
        d = db.query(Driver).filter(Driver.id == did, Driver.tenant_id == tid).first()
        if not d:
            return None, {"error": f"No se encontró el chofer #{did}."}
        summary = f"Actualizar datos del chofer {d.name}."
        rows = [{"label": k, "value": str(v)} for k, v in args.items() if k != "driver_id" and v is not None]
        preview = {"type": "kv", "rows": rows}

    elif tool_name == "delete_driver":
        did = int(args.get("driver_id") or 0)
        d = db.query(Driver).filter(Driver.id == did, Driver.tenant_id == tid).first()
        if not d:
            return None, {"error": f"No se encontró el chofer #{did}."}
        summary = f"Eliminar al chofer {d.name} (#{d.id})."
        preview = {"type": "kv", "rows": [{"label": "Chofer", "value": f"{d.name} ({d.vehicle_type})"}]}
        args = {"driver_id": did}

    elif tool_name == "upsert_pricing_rule":
        zone = str(args.get("zone_or_service") or "").strip()
        vtype = str(args.get("vehicle_type") or "auto").strip().lower()
        base_price = float(args.get("base_price") or 0)
        per_km = float(args.get("per_km_extra") or 0)
        rule_id = args.get("rule_id")
        if not zone and rule_id:
            existing = db.query(PricingRule).filter(PricingRule.id == int(rule_id), PricingRule.tenant_id == tid).first()
            if existing:
                zone = existing.zone_or_service
                vtype = args.get("vehicle_type") or existing.vehicle_type
        if not zone:
            return None, {"error": "Indicá la zona o servicio de la tarifa."}
        summary = f"Guardar tarifa '{zone}' ({vtype}) en {format_ars(base_price)}."
        preview = {
            "type": "kv",
            "rows": [
                {"label": "Zona / Servicio", "value": zone},
                {"label": "Vehículo", "value": vtype},
                {"label": "Tarifa base", "value": format_ars(base_price)},
                {"label": "Km extra", "value": format_ars(per_km)},
            ],
        }
        args = {
            "rule_id": int(rule_id) if rule_id else None,
            "zone_or_service": zone,
            "vehicle_type": vtype,
            "base_price": base_price,
            "per_km_extra": per_km,
        }

    elif tool_name == "bulk_adjust_pricing":
        pct = float(args.get("percent_change") or 0)
        if pct == 0 or pct < -80 or pct > 300:
            return None, {"error": "El porcentaje debe estar entre -80% y +300% (distinto de 0)."}
        zone_filter = str(args.get("zone_filter") or "").strip().lower()
        vtype_filter = str(args.get("vehicle_type") or "").strip().lower()
        round_to = int(args.get("round_to") or 500)
        q = db.query(PricingRule).filter(PricingRule.tenant_id == tid)
        rules = q.order_by(PricingRule.zone_or_service.asc()).all()
        matched = []
        factor = 1.0 + (pct / 100.0)
        for r in rules:
            if zone_filter and zone_filter not in r.zone_or_service.lower():
                continue
            if vtype_filter and r.vehicle_type.lower() != vtype_filter:
                continue
            new_base = _round_price(r.base_price * factor, round_to)
            new_km = _round_price(r.per_km_extra * factor, 50) if r.per_km_extra else 0.0
            matched.append(
                {
                    "id": r.id,
                    "label": f"{r.zone_or_service} ({r.vehicle_type})",
                    "before": format_ars(r.base_price, r.currency),
                    "after": format_ars(new_base, r.currency),
                    "new_base_price": new_base,
                    "new_per_km_extra": new_km,
                }
            )
        if not matched:
            return None, {"error": "No se encontraron tarifas que coincidan con ese filtro."}
        sign = "+" if pct > 0 else ""
        summary = f"Ajustar {len(matched)} tarifas en {sign}{pct:g}% (redondeo ${round_to})."
        preview = {
            "type": "diff",
            "rows": [{"label": m["label"], "before": m["before"], "after": m["after"]} for m in matched[:12]],
            "total_affected": len(matched),
        }
        args = {
            "percent_change": pct,
            "zone_filter": zone_filter,
            "vehicle_type": vtype_filter,
            "round_to": round_to,
            "updates": [
                {"id": m["id"], "base_price": m["new_base_price"], "per_km_extra": m["new_per_km_extra"]}
                for m in matched
            ],
        }

    elif tool_name == "delete_pricing_rule":
        rid = int(args.get("rule_id") or 0)
        r = db.query(PricingRule).filter(PricingRule.id == rid, PricingRule.tenant_id == tid).first()
        if not r:
            return None, {"error": f"No se encontró la tarifa #{rid}."}
        summary = f"Eliminar la tarifa '{r.zone_or_service}' ({r.vehicle_type})."
        preview = {"type": "kv", "rows": [{"label": "Tarifa", "value": f"{r.zone_or_service} ({r.vehicle_type}) · {format_ars(r.base_price, r.currency)}"}]}
        args = {"rule_id": rid}

    elif tool_name == "update_bot_style":
        instructions = str(args.get("style_instructions") or "").strip()
        if not instructions:
            return None, {"error": "Faltan las instrucciones de estilo del bot."}
        concise = bool(args.get("concise_after_greeting", True))
        sim = await simulate_bot_style(db, tid, instructions, concise_after_greeting=concise)
        summary = "Actualizar las reglas de estilo del bot de atención al cliente."
        preview = {
            "type": "bot_simulation",
            "style_instructions": instructions,
            "concise_after_greeting": concise,
            "turn_1_bot": sim["turn_1"]["bot"],
            "turn_2_bot": sim["turn_2"]["bot"],
        }
        args = {"style_instructions": instructions, "concise_after_greeting": concise}

    elif tool_name == "revert_bot_style":
        cfg = get_or_create_bot_config(db, tid)
        if not cfg.previous_instructions:
            return None, {"error": "No hay una versión anterior guardada de las reglas de estilo."}
        summary = "Revertir las reglas de estilo del bot a la versión anterior."
        preview = {"type": "kv", "rows": [{"label": "Reglas anteriores", "value": cfg.previous_instructions[:220]}]}
        args = {}

    elif tool_name == "update_operational_settings":
        rows = []
        if "central_enabled" in args and args["central_enabled"] is not None:
            rows.append({"label": "Central 24/7", "value": "Activa" if args["central_enabled"] else "Pausada"})
        if "require_preapproval_all" in args and args["require_preapproval_all"] is not None:
            rows.append({"label": "Doble Control", "value": "Activo" if args["require_preapproval_all"] else "Auto-cotización"})
        if not rows:
            return None, {"error": "Indicá al menos un ajuste operativo a modificar."}
        summary = "Actualizar ajustes operativos de la empresa."
        preview = {"type": "kv", "rows": rows}

    elif tool_name == "update_branding":
        rows = []
        for k, lbl in (("name", "Nombre"), ("accent_color", "Color"), ("currency", "Moneda")):
            if args.get(k):
                rows.append({"label": lbl, "value": str(args[k])})
        if not rows:
            return None, {"error": "Indicá al menos un campo de marca a cambiar."}
        summary = "Actualizar marca blanca de la empresa."
        preview = {"type": "kv", "rows": rows}

    elif tool_name == "logout_whatsapp_session":
        summary = "Cerrar y desvincular la sesión actual de WhatsApp QR del servidor."
        preview = {"type": "kv", "rows": [{"label": "Acción", "value": "Se cerrará la sesión de WhatsApp y deberá escanearse un nuevo QR."}]}
        args = {}

    else:
        return None, {"error": f"Acción no soportada: {tool_name}"}

    pending = AgentPendingAction(
        tenant_id=tid,
        user_id=user.id,
        thread_id=thread_id,
        tool_name=tool_name,
        risk_level=risk_level,
        args_json=json.dumps(args, ensure_ascii=False),
        summary=summary,
        preview_json=json.dumps(preview, ensure_ascii=False),
        status="pending",
        expires_at=_utcnow() + timedelta(minutes=30),
    )
    db.add(pending)
    db.commit()
    db.refresh(pending)
    return pending, {
        "status": "pending_confirmation",
        "action_id": pending.id,
        "summary": summary,
        "preview": preview,
    }


# ---------------------------------------------------------------------------
# Confirmed Action Execution (Deterministic, post-Human-in-the-Loop)
# ---------------------------------------------------------------------------
async def execute_confirmed_action(
    db: Session,
    user: User,
    action: AgentPendingAction,
) -> dict[str, Any]:
    tid = int(user.tenant_id)
    if action.tenant_id != tid:
        raise PermissionError("Acción fuera de tu empresa")
    if action.status != "pending":
        return {"ok": False, "detail": f"La acción ya fue procesada ({action.status})."}
    if action.expires_at:
        exp = action.expires_at if action.expires_at.tzinfo else action.expires_at.replace(tzinfo=timezone.utc)
        if exp < _utcnow():
            action.status = "expired"
            db.commit()
            return {"ok": False, "detail": "La solicitud expiró. Pedile al Asistente que la prepare de nuevo."}

    args = json.loads(action.args_json or "{}")
    tool = action.tool_name
    result: dict[str, Any] = {"ok": True}

    if tool == "approve_booking":
        b = db.query(Booking).filter(Booking.id == int(args["booking_id"]), Booking.tenant_id == tid).first()
        if not b:
            return {"ok": False, "detail": "Reserva no encontrada"}
        b.estimated_price = float(args["price"])
        b.approved_by_sergio = True
        b.requires_approval = False
        b.status = "presupuesto_enviado"
        msg_text = (
            f"¡Buenas noticias! Tu presupuesto para la reserva #{b.id} "
            f"({b.pickup_address or '?'} → {b.destination or '?'}) fue confirmado: "
            f"{format_ars(b.estimated_price, b.currency)}."
        )
        if args.get("note"):
            msg_text += f"\nNota: {args['note']}"
        msg_text += "\nRespondé CONFIRMO para dejar tu traslado reservado."
        if b.customer:
            db.add(Message(customer_id=b.customer.id, sender="sergio", channel=b.customer.channel, content=msg_text))
            if b.customer.channel == "whatsapp" and b.customer.phone:
                await send_whatsapp_message(b.customer.phone, msg_text)
        result["detail"] = f"Reserva #{b.id} aprobada y presupuesto enviado ({format_ars(b.estimated_price, b.currency)})."

    elif tool == "reject_booking":
        b = db.query(Booking).filter(Booking.id == int(args["booking_id"]), Booking.tenant_id == tid).first()
        if not b:
            return {"ok": False, "detail": "Reserva no encontrada"}
        b.status = "cancelada"
        reason = args.get("reason") or "Sin disponibilidad"
        if b.customer:
            msg_text = f"Lamentablemente no podemos tomar el traslado #{b.id} en este momento ({reason})."
            db.add(Message(customer_id=b.customer.id, sender="sergio", channel=b.customer.channel, content=msg_text))
            if b.customer.channel == "whatsapp" and b.customer.phone:
                await send_whatsapp_message(b.customer.phone, msg_text)
        result["detail"] = f"Reserva #{b.id} cancelada."

    elif tool == "dispatch_driver":
        b = db.query(Booking).filter(Booking.id == int(args["booking_id"]), Booking.tenant_id == tid).first()
        d = db.query(Driver).filter(Driver.id == int(args["driver_id"]), Driver.tenant_id == tid).first()
        if not b or not d:
            return {"ok": False, "detail": "Reserva o chofer no encontrado"}
        b.driver_id = d.id
        b.status = "confirmada"
        b.dispatched_at = _utcnow()
        b.driver_progress = "asignado"
        if d.phone:
            drv_msg = (
                f"🚗 Nuevo traslado asignado (#{b.id}):\n"
                f"• Ruta: {b.pickup_address or '?'} → {b.destination or '?'}\n"
                f"• Fecha/Hora: {b.pickup_datetime or '?'}\n"
                f"• Pasajero: {b.customer.name if b.customer else 'Cliente'} ({b.passengers or 1} pax)"
            )
            await send_whatsapp_message(d.phone, drv_msg)
        result["detail"] = f"Chofer {d.name} asignado y notificado para la reserva #{b.id}."

    elif tool == "delete_booking":
        b = db.query(Booking).filter(Booking.id == int(args["booking_id"]), Booking.tenant_id == tid).first()
        if not b:
            return {"ok": False, "detail": "Reserva no encontrada"}
        db.delete(b)
        result["detail"] = f"Reserva #{args['booking_id']} eliminada."

    elif tool == "update_customer_crm":
        c = db.query(Customer).filter(Customer.id == int(args["customer_id"]), Customer.tenant_id == tid).first()
        if not c:
            return {"ok": False, "detail": "Cliente no encontrado"}
        if args.get("name") is not None:
            c.name = str(args["name"]).strip()[:120]
        if args.get("phone") is not None:
            c.phone = normalize_phone(str(args["phone"]))
        if args.get("email") is not None:
            c.email = str(args["email"]).strip()[:180]
        if args.get("company") is not None:
            c.company = str(args["company"]).strip()[:140]
        if args.get("tags") is not None:
            tags_val = args["tags"]
            c.tags = ", ".join(tags_val) if isinstance(tags_val, list) else str(tags_val)
        if args.get("notes") is not None:
            c.notes = str(args["notes"])
        result["detail"] = f"Ficha CRM de {c.name or f'#{c.id}'} actualizada."

    elif tool == "toggle_customer_ai":
        c = db.query(Customer).filter(Customer.id == int(args["customer_id"]), Customer.tenant_id == tid).first()
        if not c:
            return {"ok": False, "detail": "Cliente no encontrado"}
        c.ai_paused = bool(args["ai_paused"])
        result["detail"] = f"IA {'pausada' if c.ai_paused else 'reactivada'} para {c.name or f'#{c.id}'}."

    elif tool == "send_whatsapp_to_customer":
        c = db.query(Customer).filter(Customer.id == int(args["customer_id"]), Customer.tenant_id == tid).first()
        if not c:
            return {"ok": False, "detail": "Cliente no encontrado"}
        text = str(args["message"]).strip()
        db.add(Message(customer_id=c.id, sender="sergio", channel=c.channel, content=text))
        if c.phone:
            await send_whatsapp_message(c.phone, text)
        result["detail"] = f"Mensaje enviado a {c.name or c.phone or f'#{c.id}'}."

    elif tool == "delete_customer":
        c = db.query(Customer).filter(Customer.id == int(args["customer_id"]), Customer.tenant_id == tid).first()
        if not c:
            return {"ok": False, "detail": "Cliente no encontrado"}
        db.delete(c)
        result["detail"] = f"Cliente #{args['customer_id']} y su historial eliminados."

    elif tool == "create_driver":
        d = Driver(
            tenant_id=tid,
            name=args["name"],
            phone=normalize_phone(args.get("phone") or "") or None,
            vehicle_type=args.get("vehicle_type") or "auto",
            vehicle_model=args.get("vehicle_model") or None,
            license_plate=args.get("license_plate") or None,
            active=True,
        )
        db.add(d)
        db.flush()
        result["detail"] = f"Chofer {d.name} (#{d.id}) creado correctamente."

    elif tool == "update_driver":
        d = db.query(Driver).filter(Driver.id == int(args["driver_id"]), Driver.tenant_id == tid).first()
        if not d:
            return {"ok": False, "detail": "Chofer no encontrado"}
        for fld in ("name", "vehicle_type", "vehicle_model", "license_plate"):
            if args.get(fld) is not None:
                setattr(d, fld, str(args[fld]).strip())
        if args.get("phone") is not None:
            d.phone = normalize_phone(str(args["phone"]))
        if "active" in args and args["active"] is not None:
            d.active = bool(args["active"])
        result["detail"] = f"Chofer {d.name} actualizado."

    elif tool == "delete_driver":
        d = db.query(Driver).filter(Driver.id == int(args["driver_id"]), Driver.tenant_id == tid).first()
        if not d:
            return {"ok": False, "detail": "Chofer no encontrado"}
        db.delete(d)
        result["detail"] = f"Chofer #{args['driver_id']} eliminado."

    elif tool == "upsert_pricing_rule":
        tenant = db.query(Tenant).filter(Tenant.id == tid).first()
        cur = tenant.currency if tenant else "ARS"
        rid = args.get("rule_id")
        row = None
        if rid:
            row = db.query(PricingRule).filter(PricingRule.id == int(rid), PricingRule.tenant_id == tid).first()
        if not row:
            row = (
                db.query(PricingRule)
                .filter(
                    PricingRule.tenant_id == tid,
                    PricingRule.zone_or_service == args["zone_or_service"],
                    PricingRule.vehicle_type == args["vehicle_type"],
                )
                .first()
            )
        if row:
            row.zone_or_service = args["zone_or_service"]
            row.vehicle_type = args["vehicle_type"]
            row.base_price = float(args["base_price"])
            row.per_km_extra = float(args.get("per_km_extra") or 0)
        else:
            db.add(
                PricingRule(
                    tenant_id=tid,
                    zone_or_service=args["zone_or_service"],
                    vehicle_type=args["vehicle_type"],
                    base_price=float(args["base_price"]),
                    per_km_extra=float(args.get("per_km_extra") or 0),
                    currency=cur,
                )
            )
        result["detail"] = f"Tarifa '{args['zone_or_service']}' ({args['vehicle_type']}) guardada en {format_ars(float(args['base_price']), cur)}."

    elif tool == "bulk_adjust_pricing":
        count = 0
        for upd in args.get("updates", []):
            r = db.query(PricingRule).filter(PricingRule.id == int(upd["id"]), PricingRule.tenant_id == tid).first()
            if r:
                r.base_price = float(upd["base_price"])
                r.per_km_extra = float(upd["per_km_extra"])
                count += 1
        result["detail"] = f"Se actualizaron {count} tarifas correctamente."

    elif tool == "delete_pricing_rule":
        r = db.query(PricingRule).filter(PricingRule.id == int(args["rule_id"]), PricingRule.tenant_id == tid).first()
        if not r:
            return {"ok": False, "detail": "Tarifa no encontrada"}
        db.delete(r)
        result["detail"] = f"Tarifa #{args['rule_id']} eliminada."

    elif tool == "update_bot_style":
        cfg = get_or_create_bot_config(db, tid)
        cfg.previous_instructions = cfg.style_instructions
        cfg.style_instructions = str(args["style_instructions"]).strip()
        cfg.concise_after_greeting = bool(args.get("concise_after_greeting", True))
        cfg.version = int(cfg.version or 1) + 1
        result["detail"] = f"Reglas de estilo del bot actualizadas (v{cfg.version})."

    elif tool == "revert_bot_style":
        cfg = get_or_create_bot_config(db, tid)
        if not cfg.previous_instructions:
            return {"ok": False, "detail": "No hay versión anterior disponible."}
        prev = cfg.previous_instructions
        cfg.previous_instructions = cfg.style_instructions
        cfg.style_instructions = prev
        cfg.version = int(cfg.version or 1) + 1
        result["detail"] = f"Reglas de estilo revertidas a la versión anterior (ahora v{cfg.version})."

    elif tool == "update_operational_settings":
        if "central_enabled" in args and args["central_enabled"] is not None:
            val = bool(args["central_enabled"])
            settings.CENTRAL_ENABLED = val
            _set_app_setting(db, "central_enabled", "true" if val else "false")
        if "require_preapproval_all" in args and args["require_preapproval_all"] is not None:
            val = bool(args["require_preapproval_all"])
            settings.REQUIRE_SERGIO_PREAPPROVAL_ALL = val
            _set_app_setting(db, "require_sergio_preapproval_all", "true" if val else "false")
        result["detail"] = "Ajustes operativos actualizados."

    elif tool == "update_branding":
        tenant = db.query(Tenant).filter(Tenant.id == tid).first()
        if not tenant:
            return {"ok": False, "detail": "Empresa no encontrada"}
        if args.get("name"):
            tenant.name = str(args["name"]).strip()[:140]
        if args.get("accent_color") and re.match(r"^#[0-9A-Fa-f]{6}$", str(args["accent_color"]).strip()):
            tenant.accent_color = str(args["accent_color"]).strip().upper()
        if args.get("currency"):
            tenant.currency = str(args["currency"]).strip().upper()[:10]
        result["detail"] = f"Marca actualizada ({tenant.name})."

    elif tool == "logout_whatsapp_session":
        await logout_whatsapp()
        result["detail"] = "Sesión de WhatsApp cerrada. Escaneá un nuevo QR para reconectar."

    else:
        return {"ok": False, "detail": f"Acción desconocida: {tool}"}

    action.status = "confirmed"
    action.result_json = json.dumps(result, ensure_ascii=False)
    db.add(
        AgentMessage(
            tenant_id=tid,
            thread_id=action.thread_id,
            role="assistant",
            content=f"✅ **Listo:** {result['detail']}",
        )
    )
    db.commit()
    return result


# ---------------------------------------------------------------------------
# Gemini Function Declarations
# ---------------------------------------------------------------------------
def _build_gemini_tools():
    from google.genai import types

    def fn(name: str, desc: str, props: dict[str, Any] | None = None, required: list[str] | None = None):
        return types.FunctionDeclaration(
            name=name,
            description=desc,
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties=props or {},
                required=required or [],
            ),
        )

    S = types.Schema
    T = types.Type
    declarations = [
        fn("list_bookings", "Lista reservas/traslados de la empresa filtrando por estado o sin chofer.", {
            "status": S(type=T.STRING, description="Opcional: nueva_consulta, esperando_aprobacion, presupuesto_enviado, pendiente_despacho, confirmada, en_curso, finalizada, cancelada"),
            "only_unassigned": S(type=T.BOOLEAN, description="Solo traslados sin chofer asignado"),
            "limit": S(type=T.INTEGER, description="Cantidad máxima (1-30)"),
        }),
        fn("get_booking_detail", "Obtiene todos los datos de una reserva específica por ID.", {
            "booking_id": S(type=T.INTEGER),
        }, ["booking_id"]),
        fn("calculate_quote", "Calcula una tarifa exacta usando el motor determinístico de la empresa.", {
            "pickup_address": S(type=T.STRING),
            "destination": S(type=T.STRING),
            "pickup_datetime": S(type=T.STRING),
            "passengers": S(type=T.INTEGER),
            "large_bags": S(type=T.INTEGER),
            "stops": S(type=T.STRING),
            "distance_km": S(type=T.NUMBER),
        }, ["pickup_address", "destination"]),
        fn("search_customers", "Busca clientes en el CRM por texto o etiqueta.", {
            "query": S(type=T.STRING),
            "tag": S(type=T.STRING),
        }),
        fn("get_customer_detail_and_chat", "Lee ficha CRM, historial de viajes y últimos mensajes de un cliente.", {
            "customer_id": S(type=T.INTEGER),
        }, ["customer_id"]),
        fn("get_crm_overview", "Devuelve KPIs comerciales: clientes, reservas, conversión, facturación y calificaciones."),
        fn("list_drivers", "Lista todos los choferes de la empresa y su estado."),
        fn("list_pricing_rules", "Lista todas las reglas actuales del tarifario."),
        fn("get_bot_style", "Lee las reglas de estilo actuales del bot de atención al cliente."),
        fn("simulate_bot_style", "Simula 2 turnos de respuesta del bot (saludo inicial vs respuesta concisa siguiente) con nuevas reglas.", {
            "style_instructions": S(type=T.STRING),
            "concise_after_greeting": S(type=T.BOOLEAN),
        }, ["style_instructions"]),
        fn("get_system_and_whatsapp_status", "Consulta salud del servidor, espacio en disco, WhatsApp QR, Gemini y ajustes."),
        fn("open_native_screen", "Muestra un botón seguro para abrir una pantalla nativa en el celular (server_setup, whatsapp_qr o pricing_manager).", {
            "screen": S(type=T.STRING, description="server_setup | whatsapp_qr | pricing_manager"),
        }, ["screen"]),
        # Write / High-Risk tools (propose pending_action)
        fn("approve_booking", "Propone aprobar una reserva con precio final y enviar el presupuesto al cliente (requiere confirmación).", {
            "booking_id": S(type=T.INTEGER),
            "price": S(type=T.NUMBER),
            "note": S(type=T.STRING),
        }, ["booking_id", "price"]),
        fn("reject_booking", "Propone rechazar/cancelar una reserva y avisar al cliente (requiere confirmación).", {
            "booking_id": S(type=T.INTEGER),
            "reason": S(type=T.STRING),
        }, ["booking_id"]),
        fn("dispatch_driver", "Propone asignar y notificar un chofer para una reserva (requiere confirmación).", {
            "booking_id": S(type=T.INTEGER),
            "driver_id": S(type=T.INTEGER),
        }, ["booking_id", "driver_id"]),
        fn("delete_booking", "Propone eliminar definitivamente una reserva (requiere confirmación).", {
            "booking_id": S(type=T.INTEGER),
        }, ["booking_id"]),
        fn("update_customer_crm", "Propone editar datos CRM de un cliente: nombre, teléfono, email, empresa, etiquetas o notas.", {
            "customer_id": S(type=T.INTEGER),
            "name": S(type=T.STRING),
            "phone": S(type=T.STRING),
            "email": S(type=T.STRING),
            "company": S(type=T.STRING),
            "tags": S(type=T.STRING, description="Etiquetas separadas por coma, ej: VIP, Corporativo"),
            "notes": S(type=T.STRING),
        }, ["customer_id"]),
        fn("toggle_customer_ai", "Propone pausar o reanudar la IA automática en el chat de un cliente.", {
            "customer_id": S(type=T.INTEGER),
            "ai_paused": S(type=T.BOOLEAN),
        }, ["customer_id", "ai_paused"]),
        fn("send_whatsapp_to_customer", "Propone enviar un mensaje manual por WhatsApp a un cliente (requiere confirmación).", {
            "customer_id": S(type=T.INTEGER),
            "message": S(type=T.STRING),
        }, ["customer_id", "message"]),
        fn("delete_customer", "Propone eliminar definitivamente un cliente y todo su historial (requiere confirmación).", {
            "customer_id": S(type=T.INTEGER),
        }, ["customer_id"]),
        fn("create_driver", "Propone dar de alta un nuevo chofer en la flota.", {
            "name": S(type=T.STRING),
            "phone": S(type=T.STRING),
            "vehicle_type": S(type=T.STRING, description="auto | minivan | combi_19"),
            "vehicle_model": S(type=T.STRING),
            "license_plate": S(type=T.STRING),
        }, ["name"]),
        fn("update_driver", "Propone editar o activar/desactivar un chofer.", {
            "driver_id": S(type=T.INTEGER),
            "name": S(type=T.STRING),
            "phone": S(type=T.STRING),
            "vehicle_type": S(type=T.STRING),
            "vehicle_model": S(type=T.STRING),
            "license_plate": S(type=T.STRING),
            "active": S(type=T.BOOLEAN),
        }, ["driver_id"]),
        fn("delete_driver", "Propone eliminar un chofer (requiere confirmación).", {
            "driver_id": S(type=T.INTEGER),
        }, ["driver_id"]),
        fn("upsert_pricing_rule", "Propone crear o actualizar una tarifa puntual del tarifario.", {
            "rule_id": S(type=T.INTEGER),
            "zone_or_service": S(type=T.STRING),
            "vehicle_type": S(type=T.STRING, description="auto | minivan | combi_19"),
            "base_price": S(type=T.NUMBER),
            "per_km_extra": S(type=T.NUMBER),
        }, ["base_price"]),
        fn("bulk_adjust_pricing", "Propone ajustar porcentualmente varias o todas las tarifas con tabla antes/después (requiere confirmación).", {
            "percent_change": S(type=T.NUMBER, description="Ej: 10 para +10%, -5 para -5%"),
            "zone_filter": S(type=T.STRING, description="Filtro opcional de zona, ej: Ezeiza"),
            "vehicle_type": S(type=T.STRING, description="Filtro opcional: auto | minivan | combi_19"),
            "round_to": S(type=T.INTEGER, description="Redondeo opcional, ej: 500 o 1000"),
        }, ["percent_change"]),
        fn("delete_pricing_rule", "Propone eliminar una regla del tarifario.", {
            "rule_id": S(type=T.INTEGER),
        }, ["rule_id"]),
        fn("update_bot_style", "Propone actualizar las reglas de estilo del bot de atención al cliente e incluye simulación Turno 1 vs Turno 2.", {
            "style_instructions": S(type=T.STRING),
            "concise_after_greeting": S(type=T.BOOLEAN),
        }, ["style_instructions"]),
        fn("revert_bot_style", "Propone volver a la versión anterior de las reglas de estilo del bot."),
        fn("update_operational_settings", "Propone cambiar Central 24/7 o modo Doble Control.", {
            "central_enabled": S(type=T.BOOLEAN),
            "require_preapproval_all": S(type=T.BOOLEAN),
        }),
        fn("update_branding", "Propone actualizar nombre de empresa, color hexadecimal o moneda.", {
            "name": S(type=T.STRING),
            "accent_color": S(type=T.STRING),
            "currency": S(type=T.STRING),
        }),
        fn("logout_whatsapp_session", "Propone cerrar/desvincular la sesión de WhatsApp QR del servidor."),
    ]
    return types.Tool(function_declarations=declarations)


# ---------------------------------------------------------------------------
# Main Agent Turn Orchestrator
# ---------------------------------------------------------------------------
async def _fallback_without_gemini(
    db: Session,
    user: User,
    thread_id: int,
    user_message: str,
) -> dict[str, Any]:
    """Respuestas útiles determinísticas cuando el tenant aún no cargó su API Key BYOK de Gemini."""
    lowered = user_message.lower()
    tools_used: list[str] = []
    ui_action: dict[str, Any] | None = None
    pending_action: AgentPendingAction | None = None

    if any(k in lowered for k in ("vps", "servidor", "ssh", "hetzner", "digitalocean")):
        res, ui_action = await _exec_read_tool(db, user, "open_native_screen", {"screen": "server_setup"})
        tools_used.append("open_native_screen")
        reply = (
            "Para configurar o migrar tu VPS de forma segura (sin exponer contraseñas SSH), "
            "podés abrir directamente el Asistente de Servidor desde el botón de abajo.\n\n"
            "💡 Cargá tu clave BYOK de Gemini en *Ajustes → Servicios* para activar todas las capacidades agénticas."
        )
    elif any(k in lowered for k in ("tarifa", "precio", "tarifario")):
        res, _ = await _exec_read_tool(db, user, "list_pricing_rules", {})
        tools_used.append("list_pricing_rules")
        lines = [f"• {r['zone_or_service']} ({r['vehicle_type']}): {format_ars(r['base_price'], r['currency'])}" for r in res["rules"][:8]]
        reply = (
            f"Tenés **{res['count']} tarifas** cargadas:\n" + "\n".join(lines) +
            "\n\n💡 Cargá tu clave de Gemini en *Ajustes → Servicios* para pedirme cambios masivos o puntuales por chat."
        )
    elif any(k in lowered for k in ("estilo", "bot", "responde", "saludo", "conciso")):
        res, _ = await _exec_read_tool(db, user, "get_bot_style", {})
        tools_used.append("get_bot_style")
        reply = (
            f"**Reglas actuales del bot (v{res['version']}):**\n{res['style_instructions']}\n"
            f"• Conciso después del primer saludo: {'Sí' if res['concise_after_greeting'] else 'No'}\n\n"
            "💡 Cargá tu clave de Gemini en *Ajustes → Servicios* para reescribir y simular nuevas reglas conversando conmigo."
        )
    elif any(k in lowered for k in ("resumen", "hoy", "kpi", "estado")):
        ov, _ = await _exec_read_tool(db, user, "get_crm_overview", {})
        st, _ = await _exec_read_tool(db, user, "get_system_and_whatsapp_status", {})
        tools_used.extend(["get_crm_overview", "get_system_and_whatsapp_status"])
        reply = (
            f"**Resumen operativo:**\n"
            f"• Clientes: {ov['total_customers']} · Reservas: {ov['total_bookings']} ({ov['confirmed_bookings']} confirmadas)\n"
            f"• Presupuestos pendientes: {ov['pending_quotes']} · Conversión: {ov['conversion_rate_pct']}%\n"
            f"• WhatsApp: {'Conectado' if st['whatsapp']['connected'] else 'Desconectado'} · Disco libre: {st['disk_free_gb']} GB\n\n"
            "💡 Para operar con lenguaje natural completo, configurá tu API Key de Gemini en *Ajustes → Servicios*."
        )
    else:
        reply = (
            "Todavía no hay una **API Key de Gemini** configurada para tu empresa. "
            "Cargala en *Ajustes → Servicios → Gemini* y voy a poder ayudarte a gestionar reservas, "
            "clientes, choferes, tarifas, reglas de estilo del bot y estado del servidor desde este chat."
        )

    return {
        "reply": reply,
        "tools_used": tools_used,
        "pending_action": pending_action,
        "ui_action": ui_action,
        "gemini_configured": False,
    }


async def run_agent_turn(
    db: Session,
    user: User,
    thread: AgentThread,
    user_message: str,
) -> dict[str, Any]:
    tid = int(user.tenant_id)
    tenant = db.query(Tenant).filter(Tenant.id == tid).first()
    company_name = tenant.name if tenant else "MoveFlow"
    currency = tenant.currency if tenant else "ARS"
    tz_name = tenant.timezone if tenant else "America/Argentina/Buenos_Aires"

    # Guardar mensaje del usuario y actualizar título si es el primero
    db.add(AgentMessage(tenant_id=tid, thread_id=thread.id, role="user", content=user_message))
    if thread.title in ("Nueva charla", "") and user_message.strip():
        thread.title = user_message.strip()[:56]
    thread.updated_at = _utcnow()
    db.commit()

    api_key, model = resolve_tenant_gemini_config(db, tid)
    if not api_key:
        fb = await _fallback_without_gemini(db, user, thread.id, user_message)
        msg = AgentMessage(
            tenant_id=tid,
            thread_id=thread.id,
            role="assistant",
            content=fb["reply"],
            tool_calls_json=json.dumps(fb["tools_used"], ensure_ascii=False) if fb["tools_used"] else None,
            ui_action_json=json.dumps(fb["ui_action"], ensure_ascii=False) if fb["ui_action"] else None,
        )
        db.add(msg)
        db.commit()
        db.refresh(msg)
        return {"message": msg, "pending_action": None, "gemini_configured": False}

    # Construir historial reciente
    history_rows = (
        db.query(AgentMessage)
        .filter(AgentMessage.thread_id == thread.id, AgentMessage.tenant_id == tid)
        .order_by(AgentMessage.id.desc())
        .limit(16)
        .all()
    )
    history_rows.reverse()

    from google import genai
    from google.genai import types

    now_str = _utcnow().strftime("%Y-%m-%d %H:%M UTC")
    system_instruction = (
        f"Sos el Asistente Agéntico interno de **{company_name}** dentro de la plataforma MoveFlow.\n"
        f"Usuario actual: {user.email} (rol: {user.role}). Moneda: {currency}. Zona horaria: {tz_name}. Fecha/hora: {now_str}.\n\n"
        "REGLAS DE OPERACIÓN:\n"
        "1. Respondé siempre en español claro, conciso y accionable (usando bullets cuando ayude).\n"
        "2. Usá las herramientas disponibles para consultar datos REALES antes de responder; nunca inventes precios, reservas ni nombres.\n"
        "3. Para cualquier cambio (tarifario, aprobar/rechazar/despachar, mensajes WhatsApp, CRM, choferes, reglas de estilo del bot, ajustes), "
        "invocá la herramienta correspondiente: el sistema generará automáticamente una tarjeta de confirmación para el usuario.\n"
        "4. Si el usuario pide cambiar cómo responde el bot a los clientes, usá `update_bot_style` (que ya incluye simulación Turno 1 vs Turno 2) o `simulate_bot_style` si solo quiere probar.\n"
        "5. Si el usuario pide crear/migrar un VPS o conectar SSH, usá `open_native_screen(screen='server_setup')` y nunca pidas contraseñas SSH ni tokens de nube por chat.\n"
        "6. Cuando generes una acción pendiente de confirmación, explicá brevemente qué se va a ejecutar y decile al usuario que revise la tarjeta de abajo y toque Confirmar."
    )

    contents: list[Any] = []
    for m in history_rows:
        role = "user" if m.role == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=m.content)]))

    tools = [_build_gemini_tools()]
    tools_used: list[str] = []
    pending_action: AgentPendingAction | None = None
    ui_action: dict[str, Any] | None = None
    final_text = ""

    def _call_model(conv: list[Any]):
        client = genai.Client(api_key=api_key)
        return client.models.generate_content(
            model=model,
            contents=conv,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                tools=tools,
                temperature=0.2,
            ),
        )

    try:
        for _step in range(5):
            resp = await asyncio.to_thread(_call_model, contents)
            candidate = resp.candidates[0] if resp.candidates else None
            if not candidate or not candidate.content or not candidate.content.parts:
                final_text = (resp.text or "").strip()
                break

            fn_calls = [p.function_call for p in candidate.content.parts if getattr(p, "function_call", None)]
            if not fn_calls:
                final_text = (resp.text or "").strip()
                break

            contents.append(candidate.content)
            response_parts = []
            for fc in fn_calls:
                fname = fc.name
                fargs = dict(fc.args or {})
                tools_used.append(fname)
                if fname in WRITE_TOOLS:
                    pa, payload = await _propose_write_action(db, user, thread.id, fname, fargs)
                    if pa is not None:
                        pending_action = pa
                    response_parts.append(types.Part.from_function_response(name=fname, response=payload))
                else:
                    payload, maybe_ui = await _exec_read_tool(db, user, fname, fargs)
                    if maybe_ui:
                        ui_action = maybe_ui
                    response_parts.append(types.Part.from_function_response(name=fname, response=payload))
            contents.append(types.Content(role="user", parts=response_parts))
    except Exception as exc:
        logger.exception("Error ejecutando turno del Asistente: %s", exc)
        final_text = f"Hubo un problema al consultar Gemini ({exc}). Verificá tu API Key en Ajustes → Servicios."

    if not final_text:
        final_text = (
            "Preparé la acción solicitada. Revisá los detalles en la tarjeta de abajo y tocá **Confirmar** para aplicarla."
            if pending_action
            else "Listo, consulté los datos pero no hubo texto adicional que mostrar."
        )

    unique_labels = []
    for t in tools_used:
        lbl = TOOL_LABELS.get(t, t)
        if lbl not in unique_labels:
            unique_labels.append(lbl)

    assistant_msg = AgentMessage(
        tenant_id=tid,
        thread_id=thread.id,
        role="assistant",
        content=final_text,
        tool_calls_json=json.dumps(unique_labels, ensure_ascii=False) if unique_labels else None,
        pending_action_id=pending_action.id if pending_action else None,
        ui_action_json=json.dumps(ui_action, ensure_ascii=False) if ui_action else None,
    )
    db.add(assistant_msg)
    thread.updated_at = _utcnow()
    db.commit()
    db.refresh(assistant_msg)
    return {
        "message": assistant_msg,
        "pending_action": pending_action,
        "gemini_configured": True,
    }
