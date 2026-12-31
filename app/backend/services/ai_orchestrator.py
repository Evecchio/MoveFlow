from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from datetime import datetime, timezone
from typing import Any
from sqlalchemy.orm import Session

from backend.config import settings
from backend.models import Booking, Customer, Message, Tenant, TenantBotConfig, TenantIntegration
from backend.services.pricing_engine import calculate_quote, format_ars
from backend.services.vault import decrypt_dict

DEFAULT_BOT_STYLE_INSTRUCTIONS = (
    "Tono cercano, profesional y claro. Saludá y presentate solo en el primer mensaje de la conversación; "
    "en las respuestas siguientes andá directo al grano, economizando palabras pero sin sonar frío ni lejano."
)


def resolve_tenant_gemini_config(db: Session | None, tenant_id: int = 1) -> tuple[str, str]:
    """Devuelve (api_key, model) usando la credencial BYOK del tenant si existe, o fallback global."""
    api_key = settings.GEMINI_API_KEY or ""
    model = settings.GEMINI_MODEL or "gemini-2.5-flash"
    if db is not None:
        row = (
            db.query(TenantIntegration)
            .filter(
                TenantIntegration.tenant_id == int(tenant_id),
                TenantIntegration.provider == "gemini",
                TenantIntegration.enabled.is_(True),
            )
            .first()
        )
        if row and row.config_encrypted:
            cfg = decrypt_dict(row.config_encrypted)
            if str(cfg.get("api_key") or "").strip():
                api_key = str(cfg["api_key"]).strip()
            if str(cfg.get("model") or "").strip():
                model = str(cfg["model"]).strip()
    return api_key, model


def get_or_create_bot_config(db: Session, tenant_id: int) -> TenantBotConfig:
    cfg = db.query(TenantBotConfig).filter(TenantBotConfig.tenant_id == int(tenant_id)).first()
    if not cfg:
        cfg = TenantBotConfig(
            tenant_id=int(tenant_id),
            style_instructions=DEFAULT_BOT_STYLE_INSTRUCTIONS,
            concise_after_greeting=True,
            version=1,
        )
        db.add(cfg)
        db.flush()
    return cfg


def _get_company_name(db: Session, tenant_id: int) -> str:
    tenant = db.query(Tenant).filter(Tenant.id == int(tenant_id)).first()
    return (tenant.name if tenant and tenant.name else settings.APP_NAME or "MoveFlow").strip()


def _call_gemini_text_sync(api_key: str, model: str, prompt: str, temperature: float = 0.3) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=[prompt],
        config=types.GenerateContentConfig(temperature=temperature),
    )
    return (response.text or "").strip()

logger = logging.getLogger("monit_tour.ai")

LAST_AI_DIAGNOSTIC: dict[str, Any] = {
    "engine": "deterministic_fallback",
    "model": "rules-es-en-pt",
    "latency_ms": None,
    "last_error": None,
    "checked_at": None,
}


def _strip_json_fences(raw: str) -> str:
    txt = (raw or "").strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.I)
        txt = re.sub(r"\s*```$", "", txt)
    return txt.strip()


def _call_gemini_sync(api_key: str, model: str, contents: list[Any]) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.1,
        ),
    )
    return (response.text or "").strip()


def _detect_language(text: str, current: str = "es") -> str:
    lowered = text.lower()
    en_hits = sum(
        1
        for w in ("hello", "hi ", "transfer", "airport", "luggage", "bags", "passengers", "flight", "please", "need", "from", "to ", "confirm")
        if w in lowered
    )
    pt_hits = sum(
        1
        for w in ("olá", "ola ", "aeroporto", "malas", "passageiros", "voo", "preciso", "obrigado", "traslado", "por favor", "voltar")
        if w in lowered
    )
    es_hits = sum(
        1
        for w in ("hola", "traslado", "valijas", "pasajeros", "vuelo", "necesito", "ezeiza", "aeroparque", "confirmo", "quiero", "desde", "hasta")
        if w in lowered
    )
    if en_hits >= 2 and en_hits > es_hits and en_hits >= pt_hits:
        return "en"
    if pt_hits >= 2 and pt_hits > es_hits and pt_hits > en_hits:
        return "pt"
    if es_hits >= 1:
        return "es"
    return current or "es"


def _heuristic_extract(text: str, existing: Booking) -> dict[str, Any]:
    lowered = text.lower()
    out: dict[str, Any] = {}

    # Confirmation & cancellation intent
    if re.search(r"\b(confirmo|confirmar|confirm|yes confirm|dale confirmo|quiero reservar|reservalo|resérvalo|confirmo la reserva)\b", lowered):
        out["wants_confirm"] = True
    elif re.match(r"^\s*(no|no gracias|cancelo|cancelar|no me sirve|descartar|cancel|no thanks)\b", lowered):
        out["wants_cancel"] = True

    # Rating 1-5
    rating_m = re.match(r"^\s*([1-5])(?:\s*(?:estrellas?|stars?|/\s*5))?(?:\s*[-:,]?\s*(.*))?$", text.strip(), re.I)
    if rating_m:
        out["rating_value"] = int(rating_m.group(1))
        if rating_m.group(2):
            out["rating_comment"] = rating_m.group(2).strip()

    # Passengers
    pax_m = re.search(r"\b(\d{1,2})\s*(?:pasajeros?|personas?|pax|adultos?|passengers?|people|passageiros?)\b", lowered)
    if not pax_m:
        pax_m = re.search(r"\bsomos\s+(\d{1,2})\b", lowered)
    if pax_m:
        out["passengers"] = max(1, min(19, int(pax_m.group(1))))

    # Luggage / large bags (supports ES/PT "2 valijas grandes" and EN "2 large bags")
    bags_m = re.search(
        r"\b(\d{1,2})\s*(?:(grandes?|large|big|chicas?|small|carry[- ]?on)\s+)?(?:valijas?|maletas?|malas?|bags?|suitcases?)(?:\s+(grandes?|large|big|chicas?|small|carry[- ]?on))?",
        lowered,
    )
    if bags_m:
        count = int(bags_m.group(1))
        size = (bags_m.group(2) or bags_m.group(3) or "").lower()
        out["large_bags"] = count if not any(s in size for s in ("chica", "small", "carry")) else max(0, count - 1)
        out["luggage_info"] = bags_m.group(0).strip()
    elif any(k in lowered for k in ("sin valija", "sin equipaje", "no luggage", "solo mochila", "carry on")):
        out["large_bags"] = 0
        out["luggage_info"] = "Equipaje de mano / sin valijas grandes"

    # Pet & Isofix
    if any(k in lowered for k in ("mascota", "perro", "gato", "pet", "dog", "cat", "cachorro")):
        if not any(k in lowered for k in ("sin mascota", "no pet", "sin perro")):
            out["pet"] = True
    if any(k in lowered for k in ("isofix", "sillita", "butaca", "baby seat", "car seat", "cadeirinha")):
        out["isofix"] = True

    # Flight number (e.g. AR1304, LA 8012, AA900, IB6845, G3 7650)
    flight_m = re.search(r"\b(?:vuelo|flight|voo)?\s*([A-Z]{2}\s?\d{3,4})\b", text.upper())
    if flight_m and flight_m.group(1).replace(" ", "") not in {"EN24", "AR00"}:
        code = flight_m.group(1).replace(" ", "")
        if not code.startswith(("KM", "HS")):
            out["flight_number"] = code

    # Distance km
    km_m = re.search(r"\b(\d{2,4})\s*km\b", lowered)
    if km_m:
        out["distance_km"] = float(km_m.group(1))

    # Date / time
    dt_parts = []
    day_m = re.search(
        r"\b(hoy|mañana|manana|pasado mañana|today|tomorrow|amanhã|lunes|martes|miércoles|miercoles|jueves|viernes|sábado|sabado|domingo|\d{1,2}/\d{1,2}(?:/\d{2,4})?|\d{1,2}\s+de\s+[a-záéíóú]+)\b",
        lowered,
    )
    time_m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b|\b([01]?\d|2[0-3])\s*(?:hs|h|hrs|am|pm)\b", lowered)
    if day_m:
        dt_parts.append(day_m.group(0))
    if time_m:
        dt_parts.append(time_m.group(0))
    if dt_parts:
        out["pickup_datetime"] = " ".join(dt_parts)

    # Extra stops
    stop_m = re.search(r"(?:parada(?:s)?\s+(?:en\s+)?|pasando por\s+)([^,.;\n]+)", text, re.I)
    if stop_m:
        out["stops"] = stop_m.group(1).strip()

    # Origin & destination patterns ("desde X hasta/a Y", "de X a Y", "from X to Y")
    route_m = re.search(
        r"(?:desde|de|from|saliendo de)\s+([^,\n.;]+?)\s+(?:hasta|hacia|a|para|to)\s+([^,\n.;]+)",
        text,
        re.I,
    )
    if route_m:
        orig = route_m.group(1).strip()
        dest = route_m.group(2).strip()
        dest = re.split(
            r"\b(?:el|para|mañana|manana|hoy|tomorrow|today|amanhã|somos|con|vuelo|flight|a las|\d+\s*(?:pasajeros|personas|pax|passengers|valijas|bags))\b",
            dest,
            maxsplit=1,
            flags=re.I,
        )[0].strip()
        if orig:
            out["pickup_address"] = orig
        if dest:
            out["destination"] = dest
    else:
        # Airport shortcut detection when only destination/origin is named
        if not existing.destination:
            if "ezeiza" in lowered or " eze" in lowered:
                out["destination"] = "Aeropuerto Internacional de Ezeiza (EZE)"
            elif "aeroparque" in lowered or " aep" in lowered:
                out["destination"] = "Aeroparque Jorge Newbery (AEP)"
            elif "buquebus" in lowered or "puerto" in lowered:
                out["destination"] = "Puerto de Buenos Aires / Buquebus"
            elif "rosario" in lowered:
                out["destination"] = "Rosario (Santa Fe)"
                out.setdefault("distance_km", 300.0)
            elif "mar del plata" in lowered:
                out["destination"] = "Mar del Plata"
                out.setdefault("distance_km", 405.0)
            elif "la plata" in lowered:
                out["destination"] = "La Plata"
                out.setdefault("distance_km", 62.0)

        if not existing.pickup_address and "destination" not in out:
            # Check known CABA neighborhoods if user answered origin
            for barrio in (
                "palermo", "recoleta", "belgrano", "caballito", "puerto madero", "microcentro",
                "san telmo", "almagro", "flores", "villa urquiza", "nuñez", "núñez", "colegiales",
                "retiro", "san isidro", "olivos", "vicente lopez", "quilmes", "avellaneda",
            ):
                if barrio in lowered:
                    out["pickup_address"] = barrio.title() + ", Buenos Aires"
                    break

    # Return trip mention
    ret_m = re.search(r"(?:vuelta|regreso|return|volta)\s+(?:el\s+)?([^,.;\n]+)", text, re.I)
    if ret_m:
        out["return_datetime"] = ret_m.group(1).strip()

    return out


async def transcribe_and_extract_with_gemini(
    text: str,
    audio_bytes: bytes | None,
    audio_mime: str | None,
    existing_booking: Booking,
    language: str,
    api_key: str | None = None,
    model: str | None = None,
) -> tuple[str, dict[str, Any]]:
    """Usa Gemini (SDK google-genai) en un hilo separado si hay GEMINI_API_KEY configurada."""
    effective_key = (api_key if api_key is not None else settings.GEMINI_API_KEY) or ""
    effective_model = (model if model is not None else settings.GEMINI_MODEL) or "gemini-2.5-flash"
    if not effective_key:
        LAST_AI_DIAGNOSTIC.update(
            {
                "engine": "deterministic_fallback",
                "model": "rules-es-en-pt",
                "latency_ms": 0,
                "last_error": "GEMINI_API_KEY no configurada",
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        return text, {}

    t0 = time.perf_counter()
    try:
        from google.genai import types

        current_state = {
            "pickup_address": existing_booking.pickup_address,
            "destination": existing_booking.destination,
            "stops": existing_booking.stops,
            "pickup_datetime": existing_booking.pickup_datetime,
            "passengers": existing_booking.passengers,
            "large_bags": existing_booking.large_bags,
            "luggage_info": existing_booking.luggage_info,
            "pet": existing_booking.pet,
            "isofix": existing_booking.isofix,
            "flight_number": existing_booking.flight_number,
            "distance_km": existing_booking.distance_km,
            "return_datetime": existing_booking.return_datetime,
        }
        prompt = (
            "Sos el extractor estructurado de Monit Tour (traslados privados en Buenos Aires). "
            "Analizá el mensaje (y el audio si se adjunta) y devolvé ÚNICAMENTE un JSON válido con las claves que puedas inferir:\n"
            '{"transcript": str, "language": "es"|"en"|"pt", "customer_name": str|null, '
            '"pickup_address": str|null, "destination": str|null, "stops": str|null, '
            '"pickup_datetime": str|null, "passengers": int|null, "large_bags": int|null, '
            '"luggage_info": str|null, "pet": bool|null, "isofix": bool|null, '
            '"flight_number": str|null, "distance_km": float|null, "return_datetime": str|null, '
            '"wants_confirm": bool, "rating_value": int|null, "rating_comment": str|null}.\n'
            f"Estado actual de la reserva: {json.dumps(current_state, ensure_ascii=False)}\n"
            f"Idioma previo: {language}\n"
            f"Texto recibido: {text or '(solo audio)'}"
        )

        contents: list[Any] = [prompt]
        if audio_bytes:
            contents.append(types.Part.from_bytes(data=audio_bytes, mime_type=audio_mime or "audio/ogg"))

        raw_json = await asyncio.to_thread(
            _call_gemini_sync, effective_key, effective_model, contents
        )
        cleaned = _strip_json_fences(raw_json)
        parsed = json.loads(cleaned) if cleaned else {}
        transcript = parsed.pop("transcript", None) or text
        latency_ms = int((time.perf_counter() - t0) * 1000)
        LAST_AI_DIAGNOSTIC.update(
            {
                "engine": "gemini",
                "model": effective_model,
                "latency_ms": latency_ms,
                "last_error": None,
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        return transcript, parsed
    except Exception as exc:
        latency_ms = int((time.perf_counter() - t0) * 1000)
        LAST_AI_DIAGNOSTIC.update(
            {
                "engine": "deterministic_fallback",
                "model": "rules-es-en-pt",
                "latency_ms": latency_ms,
                "last_error": str(exc),
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        logger.warning("Gemini fallback activado: %s", exc)
        return text, {}


async def test_llm_connection(sample_text: str | None = None) -> dict[str, Any]:
    """Prueba real del motor LLM (o fallback) sin modificar reservas en base de datos."""
    probe = (sample_text or "").strip() or (
        "Hola, mañana a las 15:30 hs somos 3 personas con 2 valijas grandes desde Palermo a Ezeiza, vuelo AR1304."
    )
    dummy = Booking(customer_id=0, status="nueva_consulta")
    t0 = time.perf_counter()
    if not settings.GEMINI_API_KEY:
        heur = _heuristic_extract(probe, dummy)
        heur["language"] = _detect_language(probe, "es")
        return {
            "ok": False,
            "engine": "deterministic_fallback",
            "model": "rules-es-en-pt",
            "api_key_configured": False,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "sample_text": probe,
            "extracted": heur,
            "error": "No hay GEMINI_API_KEY configurada. El sistema está usando reglas locales (sin LLM ni transcripción de audios).",
        }

    transcript, extracted = await transcribe_and_extract_with_gemini(probe, None, None, dummy, "es")
    latency_ms = int((time.perf_counter() - t0) * 1000)
    if LAST_AI_DIAGNOSTIC.get("engine") == "gemini" and extracted:
        return {
            "ok": True,
            "engine": "gemini",
            "model": settings.GEMINI_MODEL,
            "api_key_configured": True,
            "latency_ms": latency_ms,
            "sample_text": probe,
            "transcript": transcript,
            "extracted": extracted,
            "error": None,
        }
    return {
        "ok": False,
        "engine": "deterministic_fallback",
        "model": settings.GEMINI_MODEL,
        "api_key_configured": True,
        "latency_ms": latency_ms,
        "sample_text": probe,
        "extracted": _heuristic_extract(probe, dummy),
        "error": LAST_AI_DIAGNOSTIC.get("last_error") or "Gemini no devolvió datos válidos",
    }


def _merge_extracted(booking: Booking, customer: Customer, data: dict[str, Any]) -> None:
    if data.get("language") in {"es", "en", "pt"}:
        customer.language = data["language"]
    if data.get("customer_name") and not customer.name:
        customer.name = str(data["customer_name"])[:120]

    for field in (
        "pickup_address",
        "destination",
        "stops",
        "pickup_datetime",
        "luggage_info",
        "flight_number",
        "return_datetime",
    ):
        val = data.get(field)
        if val is not None and str(val).strip():
            setattr(booking, field, str(val).strip())

    if data.get("passengers") is not None:
        try:
            booking.passengers = max(1, min(19, int(data["passengers"])))
        except (TypeError, ValueError):
            pass

    if data.get("large_bags") is not None:
        try:
            booking.large_bags = max(0, int(data["large_bags"]))
        except (TypeError, ValueError):
            pass

    if data.get("distance_km") is not None:
        try:
            booking.distance_km = float(data["distance_km"])
        except (TypeError, ValueError):
            pass

    if data.get("pet") is True:
        booking.pet = True
    if data.get("isofix") is True:
        booking.isofix = True


def _missing_fields(booking: Booking) -> list[str]:
    missing = []
    if not booking.pickup_address:
        missing.append("pickup")
    if not booking.destination:
        missing.append("destination")
    if not booking.pickup_datetime:
        missing.append("datetime")
    if not booking.passengers:
        missing.append("passengers")
    if not booking.luggage_info and not booking.large_bags:
        missing.append("luggage")
    return missing


def _vehicle_label(vehicle: str, lang: str) -> str:
    labels = {
        "es": {"auto": "Auto ejecutivo", "minivan": "Minivan", "combi_19": "Combi hasta 19 pasajeros"},
        "en": {"auto": "Executive Sedan", "minivan": "Minivan", "combi_19": "19-passenger Minibus"},
        "pt": {"auto": "Carro executivo", "minivan": "Minivan", "combi_19": "Van / Micro-ônibus até 19 passageiros"},
    }
    return labels.get(lang, labels["es"]).get(vehicle, vehicle)


def _compose_missing_prompt(
    missing: list[str],
    booking: Booking,
    lang: str,
    company_name: str = "MoveFlow",
    is_first_bot_reply: bool = True,
    concise_after_greeting: bool = True,
) -> str:
    field_names = {
        "es": {
            "pickup": "dirección o barrio de salida",
            "destination": "destino",
            "datetime": "fecha y horario",
            "passengers": "cantidad de pasajeros",
            "luggage": "cantidad y tamaño de valijas",
        },
        "en": {
            "pickup": "pickup address or neighborhood",
            "destination": "destination",
            "datetime": "date and time",
            "passengers": "number of passengers",
            "luggage": "number and size of bags",
        },
        "pt": {
            "pickup": "endereço ou bairro de saída",
            "destination": "destino",
            "datetime": "data e horário",
            "passengers": "quantidade de passageiros",
            "luggage": "quantidade e tamanho das malas",
        },
    }[lang]
    bullets = "\n".join(f"• {field_names[m]}" for m in missing)

    if not is_first_bot_reply and concise_after_greeting:
        if lang == "en":
            return f"Got it! I just need these details to quote right away:\n{bullets}"
        if lang == "pt":
            return f"Perfeito! Só falta confirmar:\n{bullets}"
        return f"¡Genial! Para pasarte el presupuesto solo me falta:\n{bullets}"

    if lang == "en":
        return (
            f"Hello! Welcome to {company_name} (24/7 private transfers).\n"
            f"To give you an exact quote, could you share:\n{bullets}\n"
            "(Let us know if you travel with a pet, need Isofix, extra stops, or a flight number.)"
        )
    if lang == "pt":
        return (
            f"Olá! Bem-vindo à {company_name} (traslados privados 24h).\n"
            f"Para passar o orçamento exato agora mesmo, só preciso de:\n{bullets}\n"
            "(Se viajar com pet, precisar de Isofix, paradas extras ou tiver número de voo, pode me avisar.)"
        )
    return (
        f"¡Hola! Gracias por escribir a {company_name} (traslados privados 24 hs).\n"
        f"Para pasarte el presupuesto exacto en el acto, solo me falta que me confirmes:\n{bullets}\n"
        "(Si viajás con mascota, necesitás Isofix, paradas extra o tenés número de vuelo, avisame así lo dejamos anotado.)"
    )


def _compose_quote_reply(booking: Booking, lang: str, company_name: str = "MoveFlow") -> str:
    veh = _vehicle_label(booking.vehicle_type or "auto", lang)
    price = format_ars(booking.estimated_price, booking.currency)
    extras = []
    if booking.pet:
        extras.append("Mascota" if lang == "es" else "Pet")
    if booking.isofix:
        extras.append("Isofix")
    if booking.flight_number:
        extras.append(f"Vuelo {booking.flight_number}" if lang == "es" else f"Flight {booking.flight_number}")
    if booking.stops:
        extras.append(f"Parada: {booking.stops}")
    extras_line = f"\nAdicionales: {', '.join(extras)}" if extras else ""

    if lang == "en":
        return (
            f"Here is your {company_name} quote:\n"
            f"• Route: {booking.pickup_address} → {booking.destination}\n"
            f"• Date & time: {booking.pickup_datetime}\n"
            f"• Vehicle: {veh} ({booking.passengers} pax · {booking.luggage_info or f'{booking.large_bags} bags'})\n"
            f"• Total rate: {price} (no deposit required for urban/airport transfers){extras_line}\n\n"
            "Reply *CONFIRM* to book your transfer right now."
        )
    if lang == "pt":
        return (
            f"Segue o seu orçamento na {company_name}:\n"
            f"• Trajeto: {booking.pickup_address} → {booking.destination}\n"
            f"• Data e horário: {booking.pickup_datetime}\n"
            f"• Veículo: {veh} ({booking.passengers} pax · {booking.luggage_info or f'{booking.large_bags} malas'})\n"
            f"• Valor total: {price} (sem sinal prévio para traslados urbanos/aeroporto){extras_line}\n\n"
            "Responda *CONFIRMO* para deixar sua reserva garantida."
        )
    return (
        f"Acá tenés tu presupuesto de {company_name}:\n"
        f"• Recorrido: {booking.pickup_address} → {booking.destination}\n"
        f"• Fecha y hora: {booking.pickup_datetime}\n"
        f"• Vehículo asignado: {veh} ({booking.passengers} pax · {booking.luggage_info or f'{booking.large_bags} valijas'})\n"
        f"• Tarifa vigente: {price} (sin seña previa en traslados urbanos/aeropuerto){extras_line}\n\n"
        "Si te sirve, respondeme *CONFIRMO* y te dejo reservado el traslado ahora mismo."
    )


def _compose_special_pending_reply(booking: Booking, lang: str) -> str:
    if lang == "en":
        return (
            "Thank you! We received all your trip details. "
            "Sergio is verifying availability and confirming your exact quote right now. "
            "You will receive the approved quote here in a few minutes."
        )
    if lang == "pt":
        return (
            "Obrigado! Recebemos todos os dados do seu traslado. "
            "O Sergio já está verificando disponibilidade e confirmando o valor exato. "
            "Em instantes você recebe o orçamento aprovado por aqui."
        )
    return (
        "¡Perfecto, ya tomé todos los datos de tu traslado! "
        "Le acabo de pasar tu ficha ordenada a Sergio para confirmar disponibilidad y presupuesto. "
        "En cuanto lo apruebe te llega el valor confirmado por acá."
    )


def _compose_passenger_confirmed_pending_dispatch_reply(booking: Booking, lang: str) -> str:
    price = format_ars(booking.estimated_price, booking.currency)
    if lang == "en":
        return (
            f"✅ Booking #{booking.id} confirmed!\n"
            f"• Route: {booking.pickup_address} → {booking.destination}\n"
            f"• Date & time: {booking.pickup_datetime}\n"
            f"• Confirmed rate: {price}\n\n"
            "Your transfer is reserved. As soon as your driver confirms the assignment, we will send you their name and vehicle details here."
        )
    if lang == "pt":
        return (
            f"✅ Reserva #{booking.id} confirmada!\n"
            f"• Trajeto: {booking.pickup_address} → {booking.destination}\n"
            f"• Data e horário: {booking.pickup_datetime}\n"
            f"• Valor confirmado: {price}\n\n"
            "Seu traslado já está garantido. Assim que o motorista confirmar a designação, enviamos os dados dele e do veículo por aqui."
        )
    return (
        f"✅ ¡Reserva #{booking.id} confirmada!\n"
        f"• Recorrido: {booking.pickup_address} → {booking.destination}\n"
        f"• Fecha y hora: {booking.pickup_datetime}\n"
        f"• Tarifa confirmada: {price}\n\n"
        "Tu traslado ya quedó reservado. Apenas el chofer confirme la asignación te enviamos por acá su nombre y los datos del vehículo."
    )


def _compose_passenger_cancelled_reply(booking: Booking, lang: str) -> str:
    if lang == "en":
        return "Understood — we cancelled this quote. Whenever you need a transfer in Buenos Aires, just message us here."
    if lang == "pt":
        return "Combinado — cancelamos este orçamento. Quando precisar de um traslado em Buenos Aires, é só chamar por aqui."
    return "Perfecto, dejamos cancelado este presupuesto sin ningún compromiso. Cuando necesites un traslado en Buenos Aires, escribinos cuando quieras."


def _compose_confirmed_reply(booking: Booking, lang: str) -> str:
    price = format_ars(booking.estimated_price, booking.currency)
    if lang == "en":
        return (
            f"✅ Booking #{booking.id} confirmed!\n"
            f"{booking.pickup_address} → {booking.destination} · {booking.pickup_datetime}\n"
            f"Vehicle: {_vehicle_label(booking.vehicle_type or 'auto', lang)} · Rate: {price}\n"
            "We will send a quick confirmation 24h and 3h before pickup."
        )
    if lang == "pt":
        return (
            f"✅ Reserva #{booking.id} confirmada!\n"
            f"{booking.pickup_address} → {booking.destination} · {booking.pickup_datetime}\n"
            f"Veículo: {_vehicle_label(booking.vehicle_type or 'auto', lang)} · Valor: {price}\n"
            "Vamos enviar um lembrete 24h e 3h antes do embarque."
        )
    return (
        f"✅ ¡Reserva #{booking.id} confirmada!\n"
        f"{booking.pickup_address} → {booking.destination} · {booking.pickup_datetime}\n"
        f"Vehículo: {_vehicle_label(booking.vehicle_type or 'auto', lang)} · Tarifa: {price}\n"
        "Te vamos a escribir 24 hs y 3 hs antes para reconfirmar el horario, y si tenés vuelo en Ezeiza o Aeroparque lo seguimos en tiempo real."
    )


async def _render_natural_reply(
    base_reply: str,
    *,
    company_name: str,
    lang: str,
    is_first_bot_reply: bool,
    bot_cfg: TenantBotConfig,
    recent_history: list[str],
    api_key: str,
    model: str,
) -> str:
    """Reescribe la respuesta determinística con Gemini respetando las reglas de estilo de la empresa.
    Nunca altera precios, fechas, rutas ni números de reserva; cae al texto base si falla o no hay API Key.
    """
    instructions = (bot_cfg.style_instructions or "").strip()
    if not api_key or not instructions:
        return base_reply

    history_block = "\n".join(recent_history[-6:]) if recent_history else "(sin mensajes previos)"
    concise_rule = (
        "Como ya te presentaste y saludaste anteriormente en esta conversación, NO vuelvas a saludar ni presentarte; andá directo al grano economizando palabras pero manteniendo cercanía."
        if (not is_first_bot_reply and bot_cfg.concise_after_greeting)
        else (
            "Es tu primer mensaje en esta conversación: podés saludar brevemente y mencionar a la empresa."
            if is_first_bot_reply
            else "Respondé de forma natural según las directivas de estilo."
        )
    )
    lang_label = {"es": "español rioplatense/argentino", "en": "English", "pt": "português"}.get(lang, "español")
    prompt = (
        f"Sos el asistente de atención al cliente de {company_name}.\n"
        f"Idioma obligatorio: {lang_label}.\n"
        f"Directivas de estilo de la empresa:\n{instructions}\n\n"
        f"Regla de turno actual: {concise_rule}\n\n"
        f"Historial reciente del chat:\n{history_block}\n\n"
        "REGLAS ESTRICTAS:\n"
        "1. Conservá EXACTAMENTE todos los números, tarifas, monedas, direcciones, fechas, horarios, vehículos y códigos de reserva del mensaje base.\n"
        "2. No inventes datos ni promesas que no estén en el mensaje base.\n"
        "3. Devolvé ÚNICAMENTE el texto final para enviar al cliente (sin comillas ni explicaciones).\n\n"
        f"Mensaje base determinístico:\n{base_reply}"
    )
    try:
        rewritten = await asyncio.to_thread(_call_gemini_text_sync, api_key, model, prompt, 0.25)
        if rewritten and len(rewritten) >= 12:
            return rewritten.strip()
    except Exception as exc:
        logger.warning("Natural reply fallback activado: %s", exc)
    return base_reply


async def simulate_bot_style(
    db: Session,
    tenant_id: int,
    style_instructions: str,
    concise_after_greeting: bool = True,
) -> dict[str, Any]:
    """Simula 2 turnos de atención (Turno 1 saludo vs Turno 2 seguimiento) para previsualizar el estilo."""
    company_name = _get_company_name(db, tenant_id)
    api_key, model = resolve_tenant_gemini_config(db, tenant_id)
    tmp_cfg = TenantBotConfig(
        tenant_id=int(tenant_id),
        style_instructions=style_instructions.strip(),
        concise_after_greeting=bool(concise_after_greeting),
        version=1,
    )
    dummy_booking = Booking(
        tenant_id=int(tenant_id),
        customer_id=0,
        pickup_address="Palermo, Buenos Aires",
        destination="Aeropuerto Internacional de Ezeiza (EZE)",
        pickup_datetime="mañana 15:30 hs",
    )
    turn1_client = "Hola, necesito un traslado mañana a las 15:30 desde Palermo a Ezeiza"
    turn1_base = _compose_missing_prompt(
        ["passengers", "luggage"],
        dummy_booking,
        "es",
        company_name=company_name,
        is_first_bot_reply=True,
        concise_after_greeting=concise_after_greeting,
    )
    turn1_reply = await _render_natural_reply(
        turn1_base,
        company_name=company_name,
        lang="es",
        is_first_bot_reply=True,
        bot_cfg=tmp_cfg,
        recent_history=[f"Cliente: {turn1_client}"],
        api_key=api_key,
        model=model,
    )

    turn2_client = "Somos 3 pasajeros"
    turn2_base = _compose_missing_prompt(
        ["luggage"],
        dummy_booking,
        "es",
        company_name=company_name,
        is_first_bot_reply=False,
        concise_after_greeting=concise_after_greeting,
    )
    turn2_reply = await _render_natural_reply(
        turn2_base,
        company_name=company_name,
        lang="es",
        is_first_bot_reply=False,
        bot_cfg=tmp_cfg,
        recent_history=[f"Cliente: {turn1_client}", f"Bot: {turn1_reply}", f"Cliente: {turn2_client}"],
        api_key=api_key,
        model=model,
    )
    return {
        "engine": "gemini" if api_key else "deterministic_fallback",
        "company_name": company_name,
        "concise_after_greeting": bool(concise_after_greeting),
        "turn_1": {"client": turn1_client, "bot": turn1_reply},
        "turn_2": {"client": turn2_client, "bot": turn2_reply},
    }


async def process_customer_turn(
    db: Session,
    customer: Customer,
    raw_text: str,
    audio_bytes: bytes | None = None,
    audio_mime: str | None = None,
) -> dict[str, Any]:
    """
    Orquesta un turno entrante del pasajero:
    - Transcribe audio si corresponde
    - Resuelve encuesta 1-5 si estaba pendiente
    - Extrae datos (Gemini + fallback determinístico)
    - Ejecuta motor determinístico de precios y reglas de aprobación
    - Redacta respuesta respetando TenantBotConfig y si ya saludó previamente
    Devuelve: {reply, transcript, booking, needs_approval_alert, low_rating_alert}
    """
    tenant_id = int(customer.tenant_id or 1)
    company_name = _get_company_name(db, tenant_id)
    bot_cfg = get_or_create_bot_config(db, tenant_id)
    api_key, model = resolve_tenant_gemini_config(db, tenant_id)

    prior_bot_msgs = (
        db.query(Message)
        .filter(Message.customer_id == customer.id, Message.sender == "bot")
        .count()
    )
    is_first_bot_reply = prior_bot_msgs == 0
    recent_rows = (
        db.query(Message)
        .filter(Message.customer_id == customer.id)
        .order_by(Message.id.desc())
        .limit(6)
        .all()
    )
    recent_history = [
        f"{'Cliente' if m.sender == 'client' else 'Bot'}: {m.content}" for m in reversed(recent_rows)
    ]

    booking = (
        db.query(Booking)
        .filter(
            Booking.customer_id == customer.id,
            Booking.status.in_(["nueva_consulta", "esperando_aprobacion", "presupuesto_enviado"]),
        )
        .order_by(Booking.id.desc())
        .first()
    )
    if not booking:
        now_hour = datetime.now().hour
        booking = Booking(
            tenant_id=tenant_id,
            customer_id=customer.id,
            status="nueva_consulta",
            is_after_hours=(now_hour >= 20 or now_hour < 8),
        )
        db.add(booking)
        db.flush()

    transcript, gemini_data = await transcribe_and_extract_with_gemini(
        raw_text, audio_bytes, audio_mime, booking, customer.language, api_key=api_key, model=model
    )
    effective_text = (transcript or raw_text or "").strip()
    if not effective_text and audio_bytes:
        effective_text = "[Nota de voz recibida — cargá GEMINI_API_KEY en Ajustes para transcribir audios automáticamente]"

    heur_data = _heuristic_extract(effective_text, booking)
    # Merge: Gemini takes precedence when non-null, heuristics fill gaps
    merged = {**heur_data}
    for k, v in gemini_data.items():
        if v is not None and v != "":
            merged[k] = v

    if "language" not in merged:
        merged["language"] = _detect_language(effective_text, customer.language)

    async def _finalize(base_reply: str) -> str:
        return await _render_natural_reply(
            base_reply,
            company_name=company_name,
            lang=customer.language or "es",
            is_first_bot_reply=is_first_bot_reply,
            bot_cfg=bot_cfg,
            recent_history=recent_history + [f"Cliente: {effective_text}"],
            api_key=api_key,
            model=model,
        )

    # 1) Check pending post-trip rating (Stage 5)
    if customer.awaiting_rating_booking_id and merged.get("rating_value"):
        rating_val = int(merged["rating_value"])
        rated_booking = db.query(Booking).filter(Booking.id == customer.awaiting_rating_booking_id).first()
        customer.awaiting_rating_booking_id = None
        if rated_booking:
            rated_booking.rating = rating_val
            rated_booking.rating_comment = merged.get("rating_comment") or effective_text
            rated_booking.status = "finalizada"
        db.commit()

        lang = customer.language or "es"
        if rating_val >= 4:
            reply = (
                f"¡Muchas gracias por tu {rating_val}/5! Nos alegra que el traslado haya salido excelente. "
                f"Si tenés 30 segundos, tu reseña en Google nos ayuda un montón: {settings.GOOGLE_REVIEWS_URL}"
                if lang == "es"
                else f"Thank you for rating us {rating_val}/5! We'd love your quick review on Google: {settings.GOOGLE_REVIEWS_URL}"
            )
            return {
                "reply": await _finalize(reply),
                "transcript": effective_text,
                "booking": rated_booking or booking,
                "needs_approval_alert": False,
                "low_rating_alert": None,
            }
        else:
            reply = (
                f"Lamentamos mucho que el traslado no haya estado a la altura. "
                f"Ya le avisé en privado al responsable de {company_name} para que te contacte personalmente hoy mismo y lo resuelva."
                if lang == "es"
                else f"We are very sorry your experience wasn't great. I just alerted the manager of {company_name} privately so they can follow up personally."
            )
            return {
                "reply": await _finalize(reply),
                "transcript": effective_text,
                "booking": rated_booking or booking,
                "needs_approval_alert": False,
                "low_rating_alert": {
                    "booking_id": rated_booking.id if rated_booking else booking.id,
                    "rating": rating_val,
                    "comment": effective_text,
                },
            }

    # 2) Normal quote/booking flow
    # If already waiting for Step 1 approval, don't overwrite or reveal price
    if booking.status == "esperando_aprobacion" and not booking.approved_by_sergio:
        lang = customer.language or "es"
        return {
            "reply": await _finalize(_compose_special_pending_reply(booking, lang)),
            "transcript": effective_text,
            "booking": booking,
            "needs_approval_alert": False,
            "just_confirmed": False,
            "just_cancelled": False,
            "low_rating_alert": None,
        }

    _merge_extracted(booking, customer, merged)
    lang = customer.language or "es"

    # If customer is responding to an already-sent quote (presupuesto_enviado)
    if booking.status == "presupuesto_enviado":
        if merged.get("wants_cancel"):
            booking.status = "cancelada"
            db.commit()
            return {
                "reply": await _finalize(_compose_passenger_cancelled_reply(booking, lang)),
                "transcript": effective_text,
                "booking": booking,
                "needs_approval_alert": False,
                "just_confirmed": False,
                "just_cancelled": True,
                "low_rating_alert": None,
            }
        if merged.get("wants_confirm") and booking.estimated_price:
            booking.status = "pendiente_despacho"
            db.commit()
            return {
                "reply": await _finalize(_compose_passenger_confirmed_pending_dispatch_reply(booking, lang)),
                "transcript": effective_text,
                "booking": booking,
                "needs_approval_alert": False,
                "just_confirmed": True,
                "just_cancelled": False,
                "low_rating_alert": None,
            }

    # Check missing required fields
    missing = _missing_fields(booking)
    if missing:
        db.commit()
        base_missing = _compose_missing_prompt(
            missing,
            booking,
            lang,
            company_name=company_name,
            is_first_bot_reply=is_first_bot_reply,
            concise_after_greeting=bot_cfg.concise_after_greeting,
        )
        return {
            "reply": await _finalize(base_missing),
            "transcript": effective_text,
            "booking": booking,
            "needs_approval_alert": False,
            "just_confirmed": False,
            "just_cancelled": False,
            "low_rating_alert": None,
        }

    # All required fields present -> run deterministic pricing engine!
    quote = calculate_quote(db, booking, raw_text=effective_text)
    booking.vehicle_type = quote.vehicle_type
    booking.service_zone = quote.service_zone
    booking.estimated_price = quote.estimated_price
    booking.currency = quote.currency
    must_preapprove = settings.REQUIRE_SERGIO_PREAPPROVAL_ALL or quote.requires_approval
    booking.requires_approval = must_preapprove
    booking.approval_reason = quote.approval_reason or (
        "1ª confirmación de presupuesto y disponibilidad" if must_preapprove else None
    )

    if must_preapprove and not booking.approved_by_sergio:
        booking.status = "esperando_aprobacion"
        db.commit()
        return {
            "reply": await _finalize(_compose_special_pending_reply(booking, lang)),
            "transcript": effective_text,
            "booking": booking,
            "needs_approval_alert": True,
            "just_confirmed": False,
            "just_cancelled": False,
            "low_rating_alert": None,
        }

    # Auto-quote mode (only when REQUIRE_SERGIO_PREAPPROVAL_ALL=false and standard trip)
    booking.status = "presupuesto_enviado"
    db.commit()
    return {
        "reply": await _finalize(_compose_quote_reply(booking, lang, company_name=company_name)),
        "transcript": effective_text,
        "booking": booking,
        "needs_approval_alert": False,
        "just_confirmed": False,
        "just_cancelled": False,
        "low_rating_alert": None,
    }
