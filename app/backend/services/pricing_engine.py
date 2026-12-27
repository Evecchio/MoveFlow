from __future__ import annotations

import re
from dataclasses import dataclass, field
from sqlalchemy.orm import Session

from backend.config import settings
from backend.models import Booking, PricingRule


SPECIAL_KEYWORDS = [
    "rosario",
    "mar del plata",
    "cordoba",
    "córdoba",
    "mendoza",
    "la plata",
    "lujan",
    "luján",
    "chascomus",
    "chascomús",
    "pinamar",
    "carilo",
    "cariló",
    "tandil",
    "areco",
    "san antonio de areco",
    "campana",
    "zarate",
    "zárate",
    "bariloche",
    "cañuelas",
    "canuelas",
    "escobar",
    "pilar",
    "cardales",
    "manzanares",
    "maschwitz",
    "interior",
    "larga distancia",
    "city tour",
    "recorrido a medida",
    "evento",
    "casamiento",
    "recital",
    "congreso",
    "combi",
    "sprinter",
]

GBA_KEYWORDS = [
    "san isidro",
    "vicente lopez",
    "vicente lópez",
    "olivos",
    "martinez",
    "martínez",
    "tigre",
    "nordelta",
    "quilmes",
    "avellaneda",
    "lanus",
    "lanús",
    "lomas de zamora",
    "banfield",
    "temperley",
    "adrogue",
    "adrogué",
    "moron",
    "morón",
    "ramos mejia",
    "ramos mejía",
    "castelar",
    "ituzaingo",
    "ituzaingó",
    "san martin",
    "san martín",
    "caseros",
    "hurlingham",
    "berazategui",
    "munro",
    "florida",
    "acassuso",
    "beccar",
    "san fernando",
    "gba",
]


@dataclass
class QuoteResult:
    vehicle_type: str
    service_zone: str
    estimated_price: float
    currency: str
    requires_approval: bool
    approval_reason: str | None = None
    breakdown: list[str] = field(default_factory=list)


def classify_vehicle(passengers: int | None, large_bags: int | None, raw_text: str = "") -> str:
    pax = passengers or 1
    bags = large_bags or 0
    lowered = (raw_text or "").lower()
    if re.search(r"\b(?:combi|sprinter)\b", lowered) or pax >= 7:
        return "combi_19"
    if re.search(r"\b(?:minivan|van)\b", lowered) or pax >= 4 or bags >= 3:
        return "minivan"
    return "auto"


def detect_service_zone(pickup: str | None, destination: str | None) -> str:
    combined = f"{pickup or ''} {destination or ''}".lower()
    if any(k in combined for k in ("ezeiza", "eze", "pistarini")):
        return "CABA <-> Ezeiza (EZE)"
    if any(k in combined for k in ("aeroparque", "aep", "newbery")):
        return "CABA <-> Aeroparque (AEP)"
    if any(k in combined for k in ("puerto", "buquebus", "colonia express", "crucero", "darsena", "dársena")):
        return "CABA <-> Puerto / Buquebus"
    if any(k in combined for k in GBA_KEYWORDS):
        return "GBA Norte / Oeste / Sur"
    return "Traslado Urbano CABA"


def detect_special_trip(
    pickup: str | None,
    destination: str | None,
    vehicle_type: str,
    distance_km: float | None = None,
    raw_text: str = "",
) -> tuple[bool, str | None]:
    if vehicle_type == "combi_19":
        return True, "Combi grupal (requiere confirmar disponibilidad y seña)"
    if distance_km is not None and distance_km > settings.SPECIAL_TRIP_KM_THRESHOLD:
        return True, f"Distancia estimada ({int(distance_km)} km) supera los {settings.SPECIAL_TRIP_KM_THRESHOLD} km"
    combined = f"{pickup or ''} {destination or ''} {raw_text or ''}".lower()
    for kw in SPECIAL_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", combined):
            return True, f"Viaje especial / larga distancia o evento detectado ({kw})"
    return False, None


def _is_night_hour(pickup_datetime: str | None) -> bool:
    if not pickup_datetime:
        return False
    match = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", pickup_datetime)
    if not match:
        match = re.search(r"\b([01]?\d|2[0-3])\s*(?:hs|h|hrs)\b", pickup_datetime.lower())
    if not match:
        return False
    hour = int(match.group(1))
    return hour >= settings.NIGHT_SURCHARGE_START or hour < settings.NIGHT_SURCHARGE_END


def _count_stops(stops: str | None) -> int:
    if not stops or not stops.strip():
        return 0
    lowered = stops.strip().lower()
    if lowered in {"no", "ninguna", "sin paradas", "0", "none"}:
        return 0
    parts = [p.strip() for p in re.split(r"[,;/+]|\sy\s", stops) if p.strip()]
    return max(1, len(parts))


def _find_rule(db: Session, zone: str, vehicle_type: str) -> PricingRule | None:
    rule = (
        db.query(PricingRule)
        .filter(PricingRule.zone_or_service == zone, PricingRule.vehicle_type == vehicle_type)
        .first()
    )
    if rule:
        return rule
    return (
        db.query(PricingRule)
        .filter(PricingRule.zone_or_service == "Traslado Urbano CABA", PricingRule.vehicle_type == vehicle_type)
        .first()
    )


def calculate_quote(db: Session, booking: Booking, raw_text: str = "") -> QuoteResult:
    vehicle = classify_vehicle(booking.passengers, booking.large_bags, raw_text)
    zone = detect_service_zone(booking.pickup_address, booking.destination)
    requires_approval, approval_reason = detect_special_trip(
        booking.pickup_address,
        booking.destination,
        vehicle,
        booking.distance_km,
        raw_text,
    )

    base_rule = _find_rule(db, zone, vehicle)
    base_price = base_rule.base_price if base_rule else 25000.0
    per_km = base_rule.per_km_extra if base_rule else 1200.0
    currency = base_rule.currency if base_rule else "ARS"

    total = base_price
    breakdown = [f"Base {zone} ({vehicle}): {currency} {base_price:,.0f}"]

    stops_count = _count_stops(booking.stops)
    if stops_count > 0:
        stop_rule = _find_rule(db, "Parada Extra", vehicle)
        stop_fee = (stop_rule.base_price if stop_rule else 6500.0) * stops_count
        total += stop_fee
        breakdown.append(f"{stops_count} parada(s) extra: {currency} {stop_fee:,.0f}")

    if _is_night_hour(booking.pickup_datetime):
        night_rule = _find_rule(db, "Recargo Nocturno (22-06 hs)", vehicle)
        night_fee = night_rule.base_price if night_rule else 7000.0
        total += night_fee
        breakdown.append(f"Recargo nocturno: {currency} {night_fee:,.0f}")

    if booking.distance_km and booking.distance_km > settings.SPECIAL_TRIP_KM_THRESHOLD:
        extra_km = booking.distance_km - settings.SPECIAL_TRIP_KM_THRESHOLD
        km_fee = extra_km * per_km
        total += km_fee
        breakdown.append(f"Km adicionales ({extra_km:.0f} km): {currency} {km_fee:,.0f}")

    return QuoteResult(
        vehicle_type=vehicle,
        service_zone=zone,
        estimated_price=round(total, 2),
        currency=currency,
        requires_approval=requires_approval,
        approval_reason=approval_reason,
        breakdown=breakdown,
    )


def format_ars(amount: float | None, currency: str = "ARS") -> str:
    if amount is None:
        return "A confirmar"
    formatted = f"{amount:,.0f}".replace(",", ".")
    return f"${formatted} {currency}"
