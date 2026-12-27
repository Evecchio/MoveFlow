# Arquitectura de la Solución y Plan de Implementación (14 Días)

## 1. Arquitectura en 2 entornos separados (nunca se mezclan)

1. **Entorno Externo (Cara al pasajero — WhatsApp Oficial Monit Tour):**
   - Recibe texto y audios 24/7 en español, inglés y portugués.
   - Responde cotizaciones exactas en < 1 minuto, confirma reservas, envía recordatorios 24h/3h, avisa demoras de vuelo, ofrece viaje de vuelta (48h) y solicita calificación post-viaje.
2. **Entorno Interno (Centro de mando privado de Sergio):**
   - Recibe tarjetas de aprobación en 1 clic para viajes especiales (>50 km, combis grupales, eventos), alertas de vuelos demorados, avisos de posibles ausencias y alertas privadas si un pasajero califica bajo (1–3 estrellas).
   - Permite ver conversaciones en vivo con botón **“Tomar control manual”**, editar tarifas al instante y consultar el resumen semanal de resultados.
   - Puede entregarse en **Telegram/WhatsApp interno + Google Sheets** (Plan Esencial) o sumando un **Panel Web privado** `panel.monit-tour.com.ar` (Plan Completo).

---

## 2. Separación Neuro-Simbólica (Cero errores de precios)
- **Capa IA (Gemini Flash):** únicamente transcribe audios, detecta idioma, interpreta mensajes desordenados y redacta respuestas cordiales y naturales.
- **Capa Determinística (Código Python / FastAPI):** asigna el vehículo según pasajeros y valijas, calcula tarifas leyendo la planilla vigente de Sergio, gestiona ventanas gratuitas de 24 hs de WhatsApp, dispara recordatorios programados y consulta vuelos bajo demanda (4 hs antes del arribo).

---

## 3. Reparto de roles (carga mínima para el cliente)
- **Sergio (~1 hora total en 2 semanas):**
  1. Relevamiento de tarifas y reglas (30 min).
  2. Videollamada de alta oficial en Meta: acceso socio, código SMS y tarjeta (15 min).
  3. Prueba final con 5 mensajes desde su celular (15 min).
- **Ezequiel (~3–4 horas total):** venta, acompañamiento en las 3 llamadas cortas, control de calidad final y envío/comentario del reporte mensual.
- **Automatización / Implementación (~85% del trabajo):** construcción del motor de cotización, planilla maestra, integración Meta Cloud API, plantillas preaprobadas, radar de vuelos, panel web/alertas y monitoreo automático.

---

## 4. Cronograma de entrega en 14 días
- **Días 1–2:** Relevamiento con Sergio y armado de la planilla maestra de tarifas y reglas.
- **Días 2–3:** Videollamada de 15 min para conexión oficial en Meta + aprovisionamiento automático de webhook, perfil comercial y plantillas (Utility y Marketing).
- **Días 3–8:** Desarrollo e integración del cotizador 24/7 (ES/EN/PT + audios), flujo de aprobación en 1 clic, recordatorios 24h/3h, radar de vuelos EZE/AEP, motor de vuelta/reseñas y panel web (si aplica).
- **Días 9–11:** Pruebas internas y prueba guiada de 15 min con Sergio (ajuste fino de tono y casos borde).
- **Días 12–14:** Salida en producción, monitoreo activo de errores y primer resumen semanal automático de ROI.
