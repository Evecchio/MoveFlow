from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import SessionLocal
from backend.models import Booking, Customer, Driver, Message
from backend.services.driver_recommender import recommend_driver
from backend.services.pricing_engine import format_ars
from backend.services.push_service import fire_push_async
from backend.services.telegram_service import telegram_service
from backend.services.whatsapp_client import build_wa_me_link, send_whatsapp_message

logger = logging.getLogger("monit_tour.scheduler")

scheduler = AsyncIOScheduler(timezone="America/Argentina/Buenos_Aires")
_deliver_callback: Callable[[Session, Customer, str, str], Awaitable[None]] | None = None
_admin_broadcast_callback: Callable[[dict[str, Any]], Awaitable[None]] | None = None


def set_delivery_handler(
    handler: Callable[[Session, Customer, str, str], Awaitable[None]],
    admin_broadcast: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
) -> None:
    global _deliver_callback, _admin_broadcast_callback
    _deliver_callback = handler
    if admin_broadcast is not None:
        _admin_broadcast_callback = admin_broadcast


async def _deliver_to_customer(db: Session, customer: Customer, text: str) -> None:
    if _deliver_callback:
        await _deliver_callback(db, customer, text, "bot")
    else:
        db.add(Message(customer_id=customer.id, sender="bot", channel=customer.channel, content=text))
        db.commit()
        if customer.channel == "whatsapp" and customer.phone:
            await send_whatsapp_message(customer.phone, text)


async def trigger_confirmation_reminder(db: Session, booking: Booking, hours_before: int = 24) -> dict[str, Any]:
    customer = booking.customer
    text = (
        f"👋 Recordatorio Monit Tour ({hours_before} hs antes):\n"
        f"Confirmamos tu traslado #{booking.id} para {booking.pickup_datetime or 'el horario acordado'} "
        f"desde {booking.pickup_address or 'tu origen'} hacia {booking.destination or 'tu destino'}.\n"
        "Respondé *OK* si todo sigue igual o avisanos si cambió algo."
    )
    await _deliver_to_customer(db, customer, text)

    if hours_before == 24:
        booking.confirmed_24h = True
    else:
        booking.confirmed_3h = True
    db.commit()

    wa_link = build_wa_me_link(customer.phone, text)
    await telegram_service.send_sergio_alert(
        f"⏰ Recordatorio {hours_before}h disparado para Reserva #{booking.id} ({customer.name or customer.phone or customer.session_id[:8]}).",
        wa_me_url=wa_link,
    )
    return {"ok": True, "event": f"reminder_{hours_before}h", "booking_id": booking.id, "wa_me_url": wa_link, "message": text}


async def trigger_flight_delay_alert(
    db: Session,
    booking: Booking,
    delay_minutes: int = 45,
    new_eta: str = "19:20 hs",
) -> dict[str, Any]:
    customer = booking.customer
    flight = booking.flight_number or "AR1304"
    booking.flight_number = flight
    booking.flight_status = f"Demorado +{delay_minutes} min (nuevo arribo {new_eta})"
    db.commit()

    passenger_msg = (
        f"✈️ Seguimiento de vuelo Monit Tour ({flight}):\n"
        f"Detectamos una demora de {delay_minutes} minutos (nuevo arribo estimado: {new_eta}). "
        "Quedate tranquilo/a: ya ajustamos el horario del chofer automáticamente sin costo adicional."
    )
    await _deliver_to_customer(db, customer, passenger_msg)

    wa_link = build_wa_me_link(customer.phone, passenger_msg)
    sergio_alert = (
        f"✈️ ALERTA DE VUELO — Reserva #{booking.id}\n"
        f"Vuelo {flight} demorado +{delay_minutes} min (nuevo arribo: {new_eta}).\n"
        f"Pasajero: {customer.name or customer.phone or customer.session_id[:8]}\n"
        "Ya se avisó al pasajero y al chofer asignado."
    )
    await telegram_service.send_sergio_alert(sergio_alert, wa_me_url=wa_link)

    driver_notified = False
    if booking.driver:
        driver_msg = (
            f"✈️ CAMBIO DE HORARIO — Vuelo {flight} (Reserva #{booking.id})\n"
            f"Demora detectada: +{delay_minutes} min. Nuevo arribo estimado: {new_eta}.\n"
            f"Pasajero: {customer.name or 'Pasajero'} · Destino: {booking.destination or 'A confirmar'}"
        )
        if booking.driver.telegram_chat_id:
            await telegram_service._call("sendMessage", {"chat_id": booking.driver.telegram_chat_id, "text": driver_msg})
            driver_notified = True
        if booking.driver.phone:
            res = await send_whatsapp_message(booking.driver.phone, driver_msg, bypass_allowlist=True)
            driver_notified = driver_notified or bool(res.get("ok"))

    return {
        "ok": True,
        "event": "flight_delay",
        "booking_id": booking.id,
        "flight_number": flight,
        "flight_status": booking.flight_status,
        "driver_notified": driver_notified,
        "wa_me_url": wa_link,
    }


async def trigger_return_offer_48h(db: Session, booking: Booking) -> dict[str, Any]:
    customer = booking.customer
    text = (
        f"🚘 ¡Hola {customer.name or ''}! En 48 hs es tu fecha estimada de regreso.\n"
        f"¿Querés que dejemos reservado tu traslado de vuelta puerta a puerta desde {booking.destination or 'el aeropuerto'} "
        f"hasta {booking.pickup_address or 'tu domicilio'}? Respondeme el horario o número de vuelo y te lo confirmamos."
    )
    await _deliver_to_customer(db, customer, text)
    booking.return_offer_sent = True
    db.commit()
    wa_link = build_wa_me_link(customer.phone, text)
    return {"ok": True, "event": "return_offer_48h", "booking_id": booking.id, "wa_me_url": wa_link, "message": text}


async def trigger_rating_request(db: Session, booking: Booking) -> dict[str, Any]:
    customer = booking.customer
    booking.rating_requested = True
    customer.awaiting_rating_booking_id = booking.id
    db.commit()

    text = (
        f"⭐ ¡Gracias por viajar con Monit Tour! (Reserva #{booking.id})\n"
        "¿Cómo calificarías tu traslado del 1 al 5? (Respondé con un número del 1 al 5)"
    )
    await _deliver_to_customer(db, customer, text)
    wa_link = build_wa_me_link(customer.phone, text)
    return {"ok": True, "event": "rating_request", "booking_id": booking.id, "wa_me_url": wa_link, "message": text}


def build_weekly_metrics(db: Session) -> dict[str, Any]:
    since = datetime.now(timezone.utc) - timedelta(days=7)
    bookings = db.query(Booking).filter(Booking.created_at >= since).all()
    total_bookings = len(bookings)
    confirmed = sum(1 for b in bookings if b.status in {"pendiente_despacho", "confirmada", "en_curso", "finalizada"})
    pending_approval = sum(1 for b in bookings if b.status in {"esperando_aprobacion", "pendiente_despacho"})
    after_hours = sum(1 for b in bookings if b.is_after_hours)
    return_offers = sum(1 for b in bookings if b.return_offer_sent)
    flights_tracked = sum(1 for b in bookings if b.flight_number)
    ratings = [b.rating for b in bookings if b.rating is not None]
    positive_ratings = sum(1 for r in ratings if r >= 4)
    negative_alerts = sum(1 for r in ratings if r <= 3)
    estimated_revenue = sum((b.estimated_price or 0.0) for b in bookings if b.status in {"pendiente_despacho", "confirmada", "en_curso", "finalizada"})
    total_messages = db.query(Message).filter(Message.created_at >= since).count()
    # Estimación conservadora: 6 min ahorrados por consulta automatizada + 10 min por reserva gestionada
    hours_saved = round((total_messages * 1.5 + confirmed * 10) / 60.0, 1)

    return {
        "period_days": 7,
        "total_inquiries": total_bookings,
        "after_hours_inquiries": after_hours,
        "confirmed_bookings": confirmed,
        "pending_approvals": pending_approval,
        "flights_tracked": flights_tracked,
        "return_offers_sent": return_offers,
        "positive_reviews_4_5": positive_ratings,
        "private_alerts_1_3": negative_alerts,
        "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "estimated_confirmed_revenue_ars": round(estimated_revenue, 2),
        "total_messages": total_messages,
        "estimated_hours_saved": hours_saved,
    }


async def send_weekly_summary(db: Session) -> dict[str, Any]:
    m = build_weekly_metrics(db)
    summary_text = (
        "📊 RESUMEN SEMANAL — Monit Tour (Últimos 7 días)\n"
        f"• Consultas atendidas: {m['total_inquiries']} (fuera de horario: {m['after_hours_inquiries']})\n"
        f"• Traslados confirmados: {m['confirmed_bookings']} ({format_ars(m['estimated_confirmed_revenue_ars'])})\n"
        f"• Pendientes de aprobación: {m['pending_approvals']}\n"
        f"• Vuelos monitoreados: {m['flights_tracked']}\n"
        f"• Ofertas de vuelta enviadas: {m['return_offers_sent']}\n"
        f"• Reseñas 4-5★ derivadas a Google: {m['positive_reviews_4_5']} | Alertas privadas 1-3★: {m['private_alerts_1_3']}\n"
        f"• Horas administrativas ahorradas estimadas: {m['estimated_hours_saved']} hs"
    )
    await telegram_service.send_sergio_alert(summary_text)
    return {"ok": True, "summary_text": summary_text, "metrics": m}


async def _scheduled_weekly_job() -> None:
    db = SessionLocal()
    try:
        await send_weekly_summary(db)
    finally:
        db.close()


async def check_driver_accept_timeouts() -> None:
    """Si un chofer no acepta/rechaza en DRIVER_ACCEPT_TIMEOUT_MINUTES, alerta automáticamente a Sergio."""
    db = SessionLocal()
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=settings.DRIVER_ACCEPT_TIMEOUT_MINUTES)
        pending = (
            db.query(Booking)
            .filter(
                Booking.status == "esperando_chofer",
                Booking.driver_timeout_alerted.is_(False),
                Booking.dispatched_at.isnot(None),
            )
            .all()
        )
        owner_ch = (settings.OWNER_NOTIFY_CHANNEL or "solo_app").strip().lower()
        for b in pending:
            disp_at = b.dispatched_at
            if disp_at.tzinfo is None:
                disp_at = disp_at.replace(tzinfo=timezone.utc)
            if disp_at <= cutoff:
                b.driver_timeout_alerted = True
                db.commit()
                drv_name = b.driver.name if b.driver else "Chofer"
                rec = recommend_driver(db, b)
                title = f"⏰ Sin respuesta de {drv_name} · #{b.id}"
                detail = (
                    f"Pasaron {settings.DRIVER_ACCEPT_TIMEOUT_MINUTES} min sin aceptación "
                    f"({b.pickup_address or 'Origen'} → {b.destination or 'Destino'}). Podés reasignar."
                )
                fire_push_async(title=title, body=detail, url="/", tag=f"timeout-{b.id}")
                if _admin_broadcast_callback:
                    await _admin_broadcast_callback(
                        {
                            "type": "alert",
                            "level": "warn",
                            "title": title,
                            "detail": detail,
                            "booking_id": b.id,
                        }
                    )
                if owner_ch in {"telegram", "whatsapp_y_telegram"}:
                    await telegram_service.send_final_dispatch_card(
                        db,
                        b,
                        b.customer,
                        recommendation=rec,
                        heading=f"⏰ SIN RESPUESTA DEL CHOFER ({settings.DRIVER_ACCEPT_TIMEOUT_MINUTES} min) — Reserva #{b.id} ({drv_name} aún no aceptó)",
                    )
                if owner_ch in {"whatsapp", "whatsapp_y_telegram"} and settings.SERGIO_PHONE:
                    await send_whatsapp_message(
                        settings.SERGIO_PHONE,
                        f"{title}\n{detail}\nAbrí la App Monit Tour para reasignar chofer.",
                        bypass_allowlist=True,
                    )
    except Exception as exc:
        logger.warning("Error revisando timeouts de chofer: %s", exc)
    finally:
        db.close()


def start_scheduler() -> None:
    if not scheduler.running:
        scheduler.add_job(
            _scheduled_weekly_job,
            "cron",
            day_of_week="mon",
            hour=8,
            minute=0,
            id="weekly_summary_monday",
            replace_existing=True,
        )
        scheduler.add_job(
            check_driver_accept_timeouts,
            "interval",
            minutes=1,
            id="driver_accept_timeout_check",
            replace_existing=True,
        )
        scheduler.start()
        logger.info("APScheduler iniciado (resumen lunes 08:00 hs + timeout chofer %s min).", settings.DRIVER_ACCEPT_TIMEOUT_MINUTES)


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
