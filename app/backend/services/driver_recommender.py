from __future__ import annotations

import re
from typing import Any
from sqlalchemy.orm import Session

from backend.models import Booking, Driver

VEHICLE_RANK = {"auto": 1, "minivan": 2, "combi_19": 3}
VEHICLE_LABELS = {
    "auto": "Auto ejecutivo",
    "minivan": "Minivan",
    "combi_19": "Combi 19 pax",
}


def _extract_date_and_hour(dt_text: str | None) -> tuple[str | None, float | None]:
    if not dt_text:
        return None, None
    lowered = dt_text.lower()
    date_m = re.search(
        r"\b(\d{1,2}/\d{1,2}(?:/\d{2,4})?|hoy|mañana|manana|pasado mañana|today|tomorrow|lunes|martes|miércoles|miercoles|jueves|viernes|sábado|sabado|domingo)\b",
        lowered,
    )
    date_key = date_m.group(1) if date_m else None
    if date_key == "manana":
        date_key = "mañana"

    hour_val = None
    t_colon = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", lowered)
    if t_colon:
        hour_val = int(t_colon.group(1)) + int(t_colon.group(2)) / 60.0
    else:
        t_hs = re.search(r"\b([01]?\d|2[0-3])\s*(?:hs|h|hrs)\b", lowered)
        if t_hs:
            hour_val = float(int(t_hs.group(1)))
    return date_key, hour_val


def _has_time_conflict(dt_a: str | None, dt_b: str | None) -> bool:
    d1, h1 = _extract_date_and_hour(dt_a)
    d2, h2 = _extract_date_and_hour(dt_b)
    if not d1 or not d2:
        return False
    if d1 != d2:
        return False
    if h1 is None or h2 is None:
        return True
    return abs(h1 - h2) < 2.0


def recommend_driver(db: Session, booking: Booking) -> dict[str, Any]:
    """
    Motor determinístico de recomendación de chofer según:
      1. Aptitud / capacidad del vehículo (auto < minivan < combi_19)
      2. Disponibilidad horaria (sin superposición ±2 hs con viajes activos)
      3. Balanceo de carga (menor cantidad de traslados activos)
    """
    drivers = db.query(Driver).filter(Driver.active.is_(True)).order_by(Driver.id.asc()).all()
    if not drivers:
        return {"recommended": None, "candidates": []}

    active_bookings = (
        db.query(Booking)
        .filter(
            Booking.id != booking.id,
            Booking.driver_id.isnot(None),
            Booking.status.in_(["pendiente_despacho", "esperando_chofer", "confirmada", "en_curso"]),
        )
        .all()
    )

    rejected_ids = {
        int(x)
        for x in (booking.rejected_driver_ids or "").split(",")
        if x.strip().isdigit()
    }

    req_vehicle = booking.vehicle_type or "auto"
    req_rank = VEHICLE_RANK.get(req_vehicle, 1)

    candidates: list[dict[str, Any]] = []
    for drv in drivers:
        drv_rank = VEHICLE_RANK.get(drv.vehicle_type or "auto", 1)
        drv_active = [b for b in active_bookings if b.driver_id == drv.id]
        conflict = next((b for b in drv_active if _has_time_conflict(booking.pickup_datetime, b.pickup_datetime)), None)

        reasons: list[str] = []
        score = 0
        capacity_ok = drv_rank >= req_rank
        rejected_before = drv.id in rejected_ids

        if rejected_before:
            score -= 120
            reasons.append("rechazó este traslado")

        if drv_rank == req_rank:
            score += 50
            reasons.append(f"vehículo exacto ({VEHICLE_LABELS.get(drv.vehicle_type, drv.vehicle_type)})")
        elif drv_rank > req_rank:
            score += 35
            reasons.append(f"capacidad sobrada ({VEHICLE_LABELS.get(drv.vehicle_type, drv.vehicle_type)})")
        else:
            score -= 80
            reasons.append(f"vehículo chico ({drv.vehicle_type} < {req_vehicle})")

        if conflict:
            score -= 45
            reasons.append(f"posible superposición con #{conflict.id} ({conflict.pickup_datetime})")
        else:
            score += 40
            reasons.append("libre en esa franja")

        if drv.telegram_chat_id:
            score += 5

        score -= len(drv_active) * 3
        if len(drv_active) > 0:
            reasons.append(f"{len(drv_active)} traslado(s) activo(s)")

        candidates.append(
            {
                "driver_id": drv.id,
                "name": drv.name,
                "vehicle_type": drv.vehicle_type,
                "vehicle_label": VEHICLE_LABELS.get(drv.vehicle_type, drv.vehicle_type),
                "vehicle_model": drv.vehicle_model,
                "license_plate": drv.license_plate,
                "has_telegram": bool(drv.telegram_chat_id),
                "capacity_ok": capacity_ok,
                "available": (conflict is None) and (not rejected_before),
                "rejected_before": rejected_before,
                "active_load": len(drv_active),
                "score": score,
                "reason": " · ".join(reasons),
            }
        )

    candidates.sort(key=lambda c: (-c["score"], c["active_load"], c["driver_id"]))
    best = candidates[0] if candidates else None
    return {"recommended": best, "candidates": candidates}
