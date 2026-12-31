# Especificación de Requerimientos Funcionales (ERS / SRS)

**Proyecto:** Central Operativa 24/7 e Inteligencia de Traslados — Monit Tour  
**Autor:** Analista Funcional (FVision)  
**Versión:** 1.0 Línea Base  

---

## 1. Requerimientos Funcionales (RF)

### RF-01: Atención Multicanal & Transcripción de Voz
* El sistema debe procesar mensajes entrantes de texto y **notas de voz** por WhatsApp y Web.
* Debe detectar el idioma del pasajero (Español, Inglés, Portugués) y responder en el mismo idioma.

### RF-02: Cotización Determinística Inmediata
* El sistema debe cotizar traslados en $<1$ minuto evaluando: origen, destino, horario, pax y valijas.
* No debe presentar alucinaciones de precios (consulta la tabla `pricing_rules`).

### RF-03: Solicitud de Aprobación Humana
* Servicios $>50$ km o para $>6$ pax quedan en estado `esperando_aprobacion` y envían una ficha a Sergio por Telegram/CRM con botones `[Aprobar]`, `[Editar]` y `[Rechazar]`.

### RF-04: Control Manual (AI Pause)
* Sergio puede presionar el botón "Tomar control manual" en cualquier chat, pausando la respuesta del bot para ese cliente específico.

### RF-05: Gestion de Choferes y Estados de Viaje
* Despacho a choferes vía WhatsApp/Telegram.
* El chofer reporta estados: `asignado` $\rightarrow$ `en_camino` $\rightarrow$ `en_puerta` $\rightarrow$ `pasajero_a_bordo` $\rightarrow$ `finalizado`.

### RF-06: Radar de Vuelos y Recordatorios
* Monitoreo automático del vuelo (EZE/AEP) 4 horas antes del arribo.
* Envió de recordatorios automáticos al pasajero 24 horas y 3 horas antes del traslado.

### RF-07: Encuesta CSAT & Oferta de Regreso
* 2 horas post-viaje se solicita calificación (1-5 estrellas). Si es de 1 a 3 estrellas, genera alerta privada a Sergio.
* A las 48 horas se ofrece el traslado de regreso.

---

## 2. Matriz de Reglas de Negocio (RN)

| Código | Regla | Lógica Aplicada |
| :--- | :--- | :--- |
| **RN-01** | Equipaje y Vehículo | 1 Valija grande = 2 Maletas de mano. Si equipaje equivalente es $>4$ valijas grandes $\rightarrow$ Asignar Minivan o Combi. |
| **RN-02** | Recargo Nocturno | Horario 22:00 a 06:00 hs aplica un recargo automático de +20%. |
| **RN-03** | Larga Distancia | Distancia $>50$ km requiere `approved_by_sergio = true`. |
| **RN-04** | Aislamiento Demo | El puente WhatsApp procesa únicamente los números habilitados en la lista blanca en vivo. |
