from __future__ import annotations

import asyncio
import logging
import re
from typing import Awaitable, Callable
import httpx
from sqlalchemy.orm import Session

from backend.config import ENV_FILE, settings
from backend.models import Booking, Customer, Driver
from backend.services.pricing_engine import format_ars

logger = logging.getLogger("monit_tour.telegram")


def _persist_env_var(key: str, value: str) -> None:
    """Actualiza o agrega una variable en app/.env sin tocar el resto."""
    try:
        if not ENV_FILE.exists():
            ENV_FILE.write_text(f"{key}={value}\n", encoding="utf-8")
            return
        content = ENV_FILE.read_text(encoding="utf-8")
        pattern = re.compile(rf"^{re.escape(key)}=.*$", re.MULTILINE)
        if pattern.search(content):
            content = pattern.sub(f"{key}={value}", content, count=1)
        else:
            if content and not content.endswith("\n"):
                content += "\n"
            content += f"{key}={value}\n"
        ENV_FILE.write_text(content, encoding="utf-8")
    except Exception as exc:
        logger.warning("No se pudo persistir %s en .env: %s", key, exc)


class TelegramService:
    def __init__(self) -> None:
        self._poll_task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()
        self._offset: int = 0
        self._last_error: str | None = None
        self._bot_username: str | None = None
        self._on_topic_reply: Callable[[int, str], Awaitable[None]] | None = None
        self._on_callback_action: Callable[[str, str | None, str | None, int | None], Awaitable[str]] | None = None
        self._on_price_edit_submit: Callable[[int, float, str, int | None], Awaitable[str]] | None = None
        self._on_client_message: Callable[[str, str | None, str], Awaitable[None]] | None = None
        self._on_driver_message: Callable[[str, str], Awaitable[bool]] | None = None
        self._on_driver_link: Callable[[int, str, str | None], Awaitable[str]] | None = None
        # Pending price edits keyed by (chat_id, topic_id) -> booking_id
        self._pending_price_edits: dict[tuple[str, int | None], int] = {}

    @property
    def configured(self) -> bool:
        return bool(settings.TELEGRAM_BOT_TOKEN)

    @property
    def base_url(self) -> str:
        return f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}"

    def status(self) -> dict:
        return {
            "configured": self.configured,
            "bot_username": self._bot_username,
            "group_enabled": settings.TELEGRAM_GROUP_ENABLED,
            "group_id_set": bool(settings.TELEGRAM_GROUP_ID),
            "sergio_chat_set": bool(settings.SERGIO_TELEGRAM_CHAT_ID),
            "polling_active": bool(self._poll_task and not self._poll_task.done()),
            "last_error": self._last_error,
        }

    def set_handlers(
        self,
        on_topic_reply: Callable[[int, str], Awaitable[None]],
        on_callback_action: Callable[[str, str | None, str | None, int | None], Awaitable[str]],
        on_price_edit_submit: Callable[[int, float, str, int | None], Awaitable[str]] | None = None,
        on_client_message: Callable[[str, str | None, str], Awaitable[None]] | None = None,
        on_driver_message: Callable[[str, str], Awaitable[bool]] | None = None,
        on_driver_link: Callable[[int, str, str | None], Awaitable[str]] | None = None,
    ) -> None:
        self._on_topic_reply = on_topic_reply
        self._on_callback_action = on_callback_action
        self._on_price_edit_submit = on_price_edit_submit
        self._on_client_message = on_client_message
        self._on_driver_message = on_driver_message
        self._on_driver_link = on_driver_link

    def start_price_edit(self, chat_id: str, topic_id: int | None, booking_id: int) -> None:
        self._pending_price_edits[(str(chat_id), topic_id)] = booking_id

    async def _call(self, method: str, payload: dict) -> dict | None:
        if not self.configured:
            return None
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(f"{self.base_url}/{method}", json=payload)
                data = resp.json()
                if not data.get("ok"):
                    self._last_error = data.get("description", "Telegram API error")
                    logger.warning("Telegram %s error: %s", method, self._last_error)
                    return None
                self._last_error = None
                return data.get("result")
        except Exception as exc:
            self._last_error = str(exc)
            logger.warning("Telegram %s exception: %s", method, exc)
            return None

    async def send_text(self, chat_id: str, text: str, topic_id: int | None = None, reply_markup: dict | None = None) -> dict | None:
        payload: dict = {"chat_id": chat_id, "text": text}
        if topic_id:
            payload["message_thread_id"] = topic_id
        if reply_markup:
            payload["reply_markup"] = reply_markup
        return await self._call("sendMessage", payload)

    async def ensure_customer_topic(self, db: Session, customer: Customer, hint: str = "") -> int | None:
        if not self.configured or not settings.TELEGRAM_GROUP_ENABLED or not settings.TELEGRAM_GROUP_ID:
            return customer.telegram_topic_id
        if customer.telegram_topic_id:
            return customer.telegram_topic_id

        label_name = (customer.name or customer.phone or customer.session_id[:8]).replace(" ", "_")
        label_hint = (hint or customer.channel or "Consulta").replace(" ", "_")
        topic_name = f"#{label_name}_{label_hint}"[:60]

        result = await self._call(
            "createForumTopic",
            {"chat_id": settings.TELEGRAM_GROUP_ID, "name": topic_name},
        )
        if result and "message_thread_id" in result:
            customer.telegram_topic_id = int(result["message_thread_id"])
            db.commit()
            return customer.telegram_topic_id
        return None

    async def mirror_message(
        self,
        db: Session,
        customer: Customer,
        sender: str,
        text: str,
        hint: str = "",
    ) -> None:
        if not self.configured:
            return

        prefix = {
            "client": f"👤 Pasajero {customer.name or customer.phone or customer.session_id[:8]} ({customer.channel.upper()}):",
            "bot": "🤖 Bot Monit Tour:",
            "sergio": "🧑‍💼 Sergio (CRM):",
        }.get(sender, f"{sender}:")

        if settings.TELEGRAM_GROUP_ENABLED and settings.TELEGRAM_GROUP_ID:
            topic_id = await self.ensure_customer_topic(db, customer, hint=hint)
            await self.send_text(settings.TELEGRAM_GROUP_ID, f"{prefix}\n{text}", topic_id=topic_id)
            return

        # Si el grupo está deshabilitado, no espejamos cada mensaje al chat privado para no saturar al dueño.
        return

    async def send_approval_card(
        self,
        db: Session,
        booking: Booking,
        customer: Customer,
        recommendation: dict | None = None,
    ) -> None:
        """Paso 1: Primera confirmación de Sergio antes de enviar presupuesto al cliente (con edición de importe)."""
        if not self.configured:
            return
        use_group = bool(settings.TELEGRAM_GROUP_ENABLED and settings.TELEGRAM_GROUP_ID)
        chat_id = settings.TELEGRAM_GROUP_ID if use_group else settings.SERGIO_TELEGRAM_CHAT_ID
        if not chat_id:
            return
        topic_id = None
        if use_group:
            topic_id = await self.ensure_customer_topic(db, customer, hint=booking.destination or "Consulta")

        price_ref = format_ars(booking.estimated_price, booking.currency)
        rec = (recommendation or {}).get("recommended")
        rec_line = (
            f"💡 Chofer sugerido (solo informativo): {rec['name']} ({rec['reason']})"
            if rec
            else "💡 Chofer sugerido (solo informativo): sin choferes activos cargados"
        )
        text = (
            f"🟡 PASO 1 — 1ª APROBACIÓN DE SERGIO (Reserva #{booking.id})\n"
            f"Pasajero: {customer.name or 'Sin nombre'} ({customer.phone or customer.session_id[:10]})\n"
            f"Origen: {booking.pickup_address or 'A confirmar'}\n"
            f"Destino: {booking.destination or 'A confirmar'}\n"
            f"Fecha/Hora: {booking.pickup_datetime or 'A confirmar'}\n"
            f"Pax / Valijas: {booking.passengers or '?'} pax · {booking.luggage_info or 'sin detalle'}\n"
            f"Mascota: {'Sí' if booking.pet else 'No'} · Isofix: {'Sí' if booking.isofix else 'No'} · Vuelo: {booking.flight_number or 'N/A'}\n"
            f"Vehículo: {booking.vehicle_type or 'a definir'}\n"
            f"Tarifa sugerida (lista vigente): {price_ref}\n"
            f"{rec_line}\n\n"
            f"🔒 Aún NO se envió precio al cliente ni se notificó a ningún chofer."
        )
        markup = {
            "inline_keyboard": [
                [
                    {"text": f"✅ Aprobar ({price_ref})", "callback_data": f"approve:{booking.id}"},
                    {"text": "✏️ Editar importe", "callback_data": f"edit_price:{booking.id}"},
                ],
                [
                    {"text": "❌ Rechazar", "callback_data": f"reject:{booking.id}"},
                    {"text": "⏸️ Pausar / Reanudar IA", "callback_data": f"pause:{customer.id}"},
                ],
            ]
        }
        await self.send_text(
            chat_id,
            text,
            topic_id=topic_id if chat_id == settings.TELEGRAM_GROUP_ID else None,
            reply_markup=markup,
        )

    async def send_final_dispatch_card(
        self,
        db: Session,
        booking: Booking,
        customer: Customer,
        recommendation: dict | None = None,
        heading: str | None = None,
    ) -> None:
        """Paso 2: El pasajero confirmó el presupuesto; vuelve a Sergio para elegir/confirmar chofer y despachar."""
        if not self.configured:
            return
        use_group = bool(settings.TELEGRAM_GROUP_ENABLED and settings.TELEGRAM_GROUP_ID)
        chat_id = settings.TELEGRAM_GROUP_ID if use_group else settings.SERGIO_TELEGRAM_CHAT_ID
        if not chat_id:
            return
        topic_id = None
        if use_group:
            topic_id = await self.ensure_customer_topic(db, customer, hint=booking.destination or "Confirmado")

        price_ref = format_ars(booking.estimated_price, booking.currency)
        rec = (recommendation or {}).get("recommended")
        candidates = (recommendation or {}).get("candidates") or []
        rec_line = (
            f"💡 Chofer recomendado: {rec['name']} ({rec['reason']})"
            if rec
            else "💡 Sin choferes activos — agregá uno en el Panel CRM."
        )
        title = heading or f"🟢 PASO 2 — PASAJERO CONFIRMÓ (Reserva #{booking.id})"
        text = (
            f"{title}\n"
            f"Pasajero: {customer.name or 'Pasajero'} ({customer.phone or customer.session_id[:10]})\n"
            f"Recorrido: {booking.pickup_address or 'Origen'} → {booking.destination or 'Destino'}\n"
            f"Fecha/Hora: {booking.pickup_datetime or 'A confirmar'}\n"
            f"Vehículo: {booking.vehicle_type or 'auto'} · {booking.passengers or '?'} pax · {booking.luggage_info or 'estándar'}\n"
            f"Tarifa aceptada: {price_ref}\n\n"
            f"{rec_line}\n"
            f"🔒 El chofer recibirá la ficha con botones Aceptar / Rechazar. También podés editar en http://localhost:{settings.BACKEND_PORT}"
        )
        keyboard: list[list[dict]] = []
        if rec:
            keyboard.append(
                [
                    {
                        "text": f"🚘 Enviar ficha a {rec['name']} (recomendado)",
                        "callback_data": f"dispatch:{booking.id}:{rec['driver_id']}",
                    }
                ]
            )
            for alt in candidates[1:4]:
                keyboard.append(
                    [
                        {
                            "text": f"🔄 Enviar ficha a {alt['name']} ({alt['vehicle_type']})",
                            "callback_data": f"dispatch:{booking.id}:{alt['driver_id']}",
                        }
                    ]
                )
        keyboard.append([{"text": "❌ Cancelar reserva", "callback_data": f"reject:{booking.id}"}])

        await self.send_text(
            chat_id,
            text,
            topic_id=topic_id if chat_id == settings.TELEGRAM_GROUP_ID else None,
            reply_markup={"inline_keyboard": keyboard},
        )

    async def send_driver_dispatch(
        self,
        driver: Driver,
        booking: Booking,
        customer: Customer,
        note: str | None = None,
    ) -> bool:
        """Paso 3: Ficha Operativa al Chofer con confirmación obligatoria (Acepto / No puedo)."""
        if not self.configured or not driver.telegram_chat_id:
            return False
        veh_labels = {"auto": "Auto ejecutivo", "minivan": "Minivan", "combi_19": "Combi hasta 19 pax"}
        veh = veh_labels.get(booking.vehicle_type or driver.vehicle_type, booking.vehicle_type or driver.vehicle_type)
        phone_str = f"+{customer.phone}" if customer.phone else "Chat Web"
        note_line = f"\n• Nota de Sergio: {note}" if note else ""
        text = (
            f"🚘 FICHA OPERATIVA DE TRASLADO — Monit Tour (#{booking.id})\n"
            f"• Fecha y hora: {booking.pickup_datetime or 'A confirmar'}\n"
            f"• Pasajero: {customer.name or 'Pasajero'} ({phone_str})\n"
            f"• Origen: {booking.pickup_address or 'A confirmar'}\n"
            f"• Destino: {booking.destination or 'A confirmar'}\n"
            f"• Paradas extra: {booking.stops or 'Ninguna'}\n"
            f"• Pax / Valijas: {booking.passengers or 1} pax · {booking.luggage_info or 'estándar'}\n"
            f"• Mascota: {'Sí' if booking.pet else 'No'} · Isofix: {'Sí' if booking.isofix else 'No'}\n"
            f"• Vuelo: {booking.flight_number or 'N/A'} ({booking.flight_status or 'en horario'})\n"
            f"• Vehículo: {veh}\n"
            f"• Tarifa del viaje: {format_ars(booking.estimated_price, booking.currency)}{note_line}\n\n"
            "👉 Confirmá abajo si podés tomar este traslado:"
        )
        markup = {
            "inline_keyboard": [
                [
                    {"text": "✅ Acepto hacer el viaje", "callback_data": f"driver_accept:{booking.id}:{driver.id}"},
                    {"text": "❌ No puedo tomarlo", "callback_data": f"driver_reject:{booking.id}:{driver.id}"},
                ]
            ]
        }
        res = await self.send_text(driver.telegram_chat_id, text, reply_markup=markup)
        return res is not None

    async def send_driver_active_controls(self, driver: Driver, booking: Booking, customer: Customer) -> bool:
        """Controles rápidos del chofer tras aceptar el viaje (4 etapas de movilización)."""
        if not self.configured or not driver.telegram_chat_id:
            return False
        text = (
            f"✅ ¡Confirmado! Quedaste asignado al traslado #{booking.id} "
            f"({booking.pickup_address} → {booking.destination} · {booking.pickup_datetime}).\n"
            "Reportá cada etapa tocando un botón o escribiendo (1/EN CAMINO, 2/EN PUERTA, 3/A BORDO, 4/FINALICE):"
        )
        markup = {
            "inline_keyboard": [
                [
                    {"text": "🚗 1 · En camino", "callback_data": f"driver_stage:{booking.id}:{driver.id}:en_camino"},
                    {"text": "📍 2 · En puerta", "callback_data": f"driver_stage:{booking.id}:{driver.id}:en_puerta"},
                ],
                [
                    {"text": "🛫 3 · Pasajero a bordo", "callback_data": f"driver_stage:{booking.id}:{driver.id}:pasajero_a_bordo"},
                    {"text": "🏁 4 · Finalizado", "callback_data": f"driver_stage:{booking.id}:{driver.id}:finalizado"},
                ],
            ]
        }
        res = await self.send_text(driver.telegram_chat_id, text, reply_markup=markup)
        return res is not None

    async def send_sergio_alert(self, text: str, wa_me_url: str | None = None) -> None:
        if not self.configured:
            return
        chat_id = settings.SERGIO_TELEGRAM_CHAT_ID or (settings.TELEGRAM_GROUP_ID if settings.TELEGRAM_GROUP_ENABLED else "")
        if not chat_id:
            return
        markup = None
        if wa_me_url:
            markup = {"inline_keyboard": [[{"text": "📲 Abrir WhatsApp con mensaje listo", "url": wa_me_url}]]}
        await self.send_text(chat_id, text, reply_markup=markup)

    async def _bind_group(self, chat_id: str, title: str, is_forum: bool) -> None:
        if settings.TELEGRAM_GROUP_ID != chat_id:
            settings.TELEGRAM_GROUP_ID = chat_id
            _persist_env_var("TELEGRAM_GROUP_ID", chat_id)
            logger.info("TELEGRAM_GROUP_ID auto-vinculado: %s (%s, forum=%s)", chat_id, title, is_forum)
            msg = (
                f"✅ Grupo '{title}' vinculado a Monit Tour Central Operativa 24/7.\n"
                + (
                    "Los Temas (Topics) están activos: cada pasajero de WhatsApp o Web abrirá su propio Topic acá, "
                    "y cualquier respuesta tuya dentro del Topic se enviará directo al pasajero."
                    if is_forum
                    else "⚠️ Activá 'Temas (Topics)' en los ajustes del grupo y dame permiso de Administrador para abrir un Topic separado por cada pasajero."
                )
            )
            await self.send_text(chat_id, msg)

    async def handle_update(self, update: dict) -> None:
        if "callback_query" in update:
            cb = update["callback_query"]
            data = cb.get("data", "")
            cb_id = cb.get("id")
            cb_msg = cb.get("message") or {}
            cb_chat_id = str(cb_msg.get("chat", {}).get("id", "")) or None
            cb_topic_id = cb_msg.get("message_thread_id")
            if cb_topic_id is not None:
                cb_topic_id = int(cb_topic_id)
            reply_text = "Acción procesada"
            if self._on_callback_action:
                reply_text = await self._on_callback_action(
                    data,
                    cb.get("from", {}).get("first_name"),
                    cb_chat_id,
                    cb_topic_id,
                )
            if cb_id:
                await self._call("answerCallbackQuery", {"callback_query_id": cb_id, "text": reply_text[:180]})
            return

        if "my_chat_member" in update:
            chat = update["my_chat_member"].get("chat") or {}
            ctype = chat.get("type")
            if ctype in {"group", "supergroup"} and chat.get("id"):
                await self._bind_group(str(chat["id"]), chat.get("title", "Grupo"), bool(chat.get("is_forum")))
            return

        msg = update.get("message")
        if not msg:
            return
        if msg.get("from", {}).get("is_bot"):
            return
        if not settings.CENTRAL_ENABLED:
            return

        chat = msg.get("chat") or {}
        ctype = chat.get("type", "")
        chat_id = str(chat.get("id", ""))
        text = (msg.get("text") or "").strip()
        topic_id = msg.get("message_thread_id")
        if topic_id is not None:
            topic_id = int(topic_id)

        # Handle group -> supergroup migration
        if msg.get("migrate_to_chat_id"):
            new_id = str(msg["migrate_to_chat_id"])
            await self._bind_group(new_id, chat.get("title", "Monit Tour"), True)
            return

        # Intercept pending price edit from Sergio before treating as normal message
        edit_key = (chat_id, topic_id)
        if edit_key in self._pending_price_edits and text:
            bid = self._pending_price_edits[edit_key]
            if text.lower() in {"cancelar", "cancel"}:
                self._pending_price_edits.pop(edit_key, None)
                await self.send_text(chat_id, f"Edición de importe cancelada para la Reserva #{bid}.", topic_id=topic_id)
                return
            cleaned_digits = re.sub(r"[^\d]", "", text)
            if cleaned_digits and int(cleaned_digits) > 0:
                self._pending_price_edits.pop(edit_key, None)
                amount = float(int(cleaned_digits))
                if self._on_price_edit_submit:
                    confirm_msg = await self._on_price_edit_submit(bid, amount, chat_id, topic_id)
                    await self.send_text(chat_id, confirm_msg, topic_id=topic_id)
                return
            else:
                await self.send_text(
                    chat_id,
                    f"Por favor ingresá solo el importe numérico en ARS para la Reserva #{bid} (ej. 85000) o escribí 'cancelar'.",
                    topic_id=topic_id,
                )
                return

        # Mensajes privados (DM) en Telegram
        if ctype == "private" and chat_id:
            sender_info = msg.get("from") or {}
            sender_name = " ".join(x for x in (sender_info.get("first_name"), sender_info.get("last_name")) if x).strip() or sender_info.get("username")
            # Auto-vinculación de chofer en 1 toque: /start chofer_<id>
            m_link = re.match(r"^/start\s+(?:chofer|drv)_(\d+)\b", text.strip(), re.I)
            if m_link and self._on_driver_link:
                drv_id = int(m_link.group(1))
                reply_msg = await self._on_driver_link(drv_id, chat_id, sender_name)
                await self.send_text(chat_id, reply_msg)
                return
            if text.lower().startswith("/id"):
                await self.send_text(chat_id, f"Tu Chat ID de Telegram es: {chat_id}")
                return
            # Prioridad 1: chofer activo respondiendo sobre un traslado pendiente o en curso
            if self._on_driver_message and text and not text.startswith("/"):
                handled = await self._on_driver_message(chat_id, text)
                if handled:
                    return
            if not settings.SERGIO_TELEGRAM_CHAT_ID and text.lower().startswith("/start"):
                settings.SERGIO_TELEGRAM_CHAT_ID = chat_id
                _persist_env_var("SERGIO_TELEGRAM_CHAT_ID", chat_id)
                logger.info("SERGIO_TELEGRAM_CHAT_ID auto-vinculado: %s", chat_id)
                await self.send_text(chat_id, f"✅ Chat de administrador vinculado (ID: {chat_id}).")
                return
            if settings.SERGIO_TELEGRAM_CHAT_ID == chat_id:
                if text.lower().startswith("/start"):
                    await self.send_text(chat_id, f"✅ Monit Tour conectado (Chat ID: {chat_id}).")
                return
            # Si la bandeja de entrada incluye Telegram, enrutar como cliente entrante
            if settings.INBOUND_CHANNEL in {"telegram", "ambos"} and self._on_client_message and text:
                if text.lower().startswith("/start"):
                    text = "Hola"
                await self._on_client_message(chat_id, sender_name, text)
                return
            if text.lower().startswith("/start"):
                await self.send_text(
                    chat_id,
                    f"✅ ¡Hola! Tu Chat ID de Telegram para recibir fichas de chofer en Monit Tour es: {chat_id}",
                )
            return

        if ctype in {"group", "supergroup"} and chat_id:
            if settings.TELEGRAM_GROUP_ID != chat_id:
                await self._bind_group(chat_id, chat.get("title", "Monit Tour"), bool(chat.get("is_forum")))

        if topic_id and text and self._on_topic_reply:
            await self._on_topic_reply(topic_id, text)

    async def start_polling(self) -> None:
        if not self.configured or not settings.TELEGRAM_USE_POLLING:
            return
        if self._poll_task and not self._poll_task.done():
            return
        me = await self._call("getMe", {})
        if me:
            self._bot_username = me.get("username")
            logger.info("Telegram bot conectado: @%s", self._bot_username)
        self._stop_event.clear()
        self._poll_task = asyncio.create_task(self._poll_loop())

    async def stop_polling(self) -> None:
        self._stop_event.set()
        if self._poll_task:
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
            self._poll_task = None

    async def _poll_loop(self) -> None:
        logger.info("Iniciando Telegram Long Polling...")
        while not self._stop_event.is_set():
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    resp = await client.get(
                        f"{self.base_url}/getUpdates",
                        params={"timeout": 20, "offset": self._offset},
                    )
                    data = resp.json()
                    if data.get("ok"):
                        self._last_error = None
                        for upd in data.get("result", []):
                            self._offset = max(self._offset, int(upd["update_id"]) + 1)
                            await self.handle_update(upd)
                    else:
                        self._last_error = data.get("description", "Error en getUpdates")
                        await asyncio.sleep(5)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                self._last_error = str(exc)
                await asyncio.sleep(5)


telegram_service = TelegramService()
