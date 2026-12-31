# Arquitectura Técnica y Plan de Implementación de 14 Días

**Proyecto:** Monit Tour — Central Operativa 24/7  
**Arquitecto:** Tech Lead FVision  

---

## 1. Separación Neuro-Simbólica
* **Capa Neuro (Gemini 2.5 Flash):** Transcripción nativa de notas de voz, detección de idioma (ES/EN/PT) e interpretación NLU.
* **Capa Simbólica (FastAPI / Python):** Matriz de precios determinística (`pricing_engine.py`), motor de asignación de choferes (`driver_recommender.py`) y tareas programadas (`scheduler.py`). Cero alucinaciones.

---

## 2. Cronograma de Entrega en 14 Días

- **Días 1–2:** Relevamiento operativo con Sergio y carga de la matriz de precios base.
- **Días 2–3:** Videollamada de 15 min para alta oficial en Meta Cloud API o configuración del puente QR local.
- **Días 3–8:** Desarrollo del backend FastAPI, integraciones de IA (Gemini), motor determinístico, bot de Telegram con Topics y CRM Web con Tablero Kanban.
- **Días 9–11:** Pruebas internas automatizadas (`test_e2e.py`) y prueba guiada de 15 min con Sergio.
- **Días 12–14:** Salida a producción, monitoreo activo y primer reporte semanal de ROI.
