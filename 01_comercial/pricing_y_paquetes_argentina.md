# Pricing, Paquetes y Costos Operativos (Argentina)

## 1. Anclas de valor para Monit Tour
- **Costo de 1 administrativo de medio tiempo en blanco en Argentina:** USD 600 – 900 / mes (sin cobertura 24/7, sin idiomas ni seguimiento nocturno de vuelos).
- **Retorno conservador de la solución:** +USD 850 a USD 2.500 / mes entre consultas fuera de horario cerradas, viajes de vuelta recuperados y demoras/no-shows evitados (+45 a 70 hs/mes liberadas).
- **Punto de equilibrio para Sergio:** con recuperar apenas **3 a 4 traslados a Ezeiza por mes**, el abono mensual ya se paga solo.

---

## 2. Paquetes recomendados

| Paquete | Qué incluye | Implementación (única vez) | Abono mensual (todo incluido) | Margen limpio mensual estimado |
| :--- | :--- | :--- | :--- | :--- |
| **Plan Esencial** *(Cero pantallas nuevas)* | Cotizador 24/7 (ES/EN/PT) + Planilla Google Sheets + Confirmaciones anti no-show + Aprobaciones en celular | **USD 500 – 700** | **USD 150 – 200 / mes** | ~USD 130 – 170 / mes |
| **Plan Completo** *(Todo lo de la demo)* | Todo lo anterior + Radar de vuelos (EZE/AEP) + Oferta de vuelta 48h + Filtro reseñas Google + Panel Web propio (chats en vivo, tarifas y tablero ROI) | **USD 900 – 1.400** | **USD 220 – 300 / mes** | ~USD 180 – 250 / mes |

---

## 3. Oferta “Cliente Pionero / Caso de Éxito” (recomendada para cerrar rápido)
- **Ancla de lista:** USD 1.200 de implementación + USD 250 / mes.
- **Precio Caso de Éxito (Monit Tour):** **USD 650 de implementación** (50% al iniciar / 50% al aprobar pruebas en vivo) + **USD 180 / mes** todo incluido (a cambio de autorización para usar métricas y testimonio como caso de éxito).
- **Garantía de riesgo cero:** *“Si en el primer mes en vivo no ves claramente que el sistema se pagó solo con viajes recuperados y horas ahorradas, el segundo mes no lo pagás y cortamos sin ataduras.”*

---

## 4. Desglose del costo operativo real mensual (tuyo, por detrás)
Asumiendo 500 a 1.500 consultas/mes y 150 a 350 traslados/mes con infraestructura directa (sin intermediarios caros):

| Componente | Proveedor / Capa | Costo mensual estimado |
| :--- | :--- | :--- |
| Consultas entrantes de clientes (ventana 24 hs) | Meta WhatsApp Cloud API directa *(servicio)* | **USD 0** |
| Recordatorios operativos 24h / 3h y alertas | Meta Cloud API *(plantillas Utility)* | **USD 6 – 15** |
| Seguimiento de viaje de vuelta (48 hs) | Meta Cloud API *(plantillas Marketing)* | **USD 5 – 11** |
| Comprensión de texto, audios e idiomas | Gemini Flash (solo lenguaje; tarifas por código) | **USD 1 – 4** |
| Radar de vuelos (solo vuelos agendados) | AeroDataBox (RapidAPI) o FlightAware AeroAPI | **USD 0 – 10** |
| Servidor 24/7 + Base de datos | Google Cloud Run (free tier) + Firestore/SQLite | **USD 0 – 5** |
| Tarifario + Agenda + Canal interno Sergio | Google Sheets + Google Calendar + Telegram Bot | **USD 0** |
| **TOTAL COSTO OPERATIVO REAL** | | **USD 12 – 45 / mes** |

*(Si Sergio exige Coexistencia desde el día 1 mediante proveedor externo homologado, sumar ~USD 15–35 / mes al costo o al abono.)*

---

## 5. Reglas de cobranza en Argentina
1. Cotizar siempre en **USD** (pagadero en ARS al tipo de cambio acordado del día o en USD).
2. Cobrar siempre **50% de seña** antes de iniciar la implementación.
3. Fijar un techo incluido en el abono (ej. hasta 1.500 consultas y 400 recordatorios/mes) para escalar si el volumen se dispara.
4. Mostrar el tablero de ROI en la reunión **antes** de mencionar el precio.
