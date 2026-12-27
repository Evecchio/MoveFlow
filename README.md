# Proyecto Monit Tour — Central Operativa 24/7

Proyecto comercial y técnico de **FVision** para **Monit Tour** (agencia de transporte turístico y traslados puerta a puerta 24/7 en Buenos Aires: CABA, Ezeiza, Aeroparque, Puerto de Buenos Aires y viajes de media/larga distancia hasta 19 pasajeros).

- **Contacto del cliente:** Sergio (`sergio@monit-tour.com.ar` · WhatsApp `+54 9 11 2596-2002`)
- **Web:** https://monit-tour.com.ar/servicios-de-monit-tour/
- **Cuaderno en NotebookLM:** *Propuesta Monit Tour — Solución Operativa 24/7* (`125e37a5-09f3-4d17-ac25-41a192502d66`)

---

## Mapa de Carpetas

### `01_comercial/`
- `Presentacion_Operativa_Monit_Tour.pdf` — Presentación ejecutiva de 8 diapositivas generada en NotebookLM (100% en español argentino, estética corporativa azul marino).
- `propuesta_solucion_monit_tour.md` — Documento maestro de la solución (sin precios ni jerga técnica).
- `pricing_y_paquetes_argentina.md` — Paquetes recomendados para Argentina (Esencial, Completo y Caso de Éxito) + desglose de costos operativos reales.
- `mensajes_y_guion_venta.md` — Mensajes listos para enviar por WhatsApp junto al video, guion narrado de 90s y enfoque para la reunión de 15 minutos.
- `cuestionario_relevamiento_sergio.md` — Checklist de preguntas para la reunión de relevamiento de 30 minutos una vez cerrado el acuerdo.

### `02_videos_y_demo/`
- `Monit_Tour_Presentacion_Final_AR.mp4` — **Video final recomendado (Full HD 1080p, 11,8 MB · 3 min 31 s):** diapositivas ejecutivas de NotebookLM 100% en español argentino (cero palabras en inglés), verdadera voz argentina serena y ejecutiva (`es-AR-TomasNeural`), en primera persona, puramente descriptivo, con notificaciones a choferes y sin invitación a reunión al final.
- `Monit_Tour_Presentacion_Ejecutiva_AR.mp4` — Versión anterior directo de NotebookLM.
- `Monit_Tour_Presentacion_NotebookLM.mp4` — Primera versión NotebookLM estilo clásico.
- `Monit_Tour_Propuesta_Demo.mp4` — Video HD grabado sobre la demo interactiva con voz argentina (~2 min, 7,4 MB).
- `demo_interactiva/index.html` — Demo interactiva en vivo autocontenida (se abre directo con doble clic en cualquier navegador para mostrar en reuniones).

### `03_onboarding_meta/`
- `guia_llamada_meta_15min.md` — Guion minuto a minuto para la videollamada de 15 minutos con Sergio (alta oficial en Meta WhatsApp Cloud API) + resolución de imprevistos.
- `opciones_coexistencia.md` — Comparativa práctica entre número nuevo dedicado, Coexistencia vía proveedor homologado y alta propia como Meta Tech Provider.

### `04_plan_tecnico/`
- `arquitectura_y_plan_14_dias.md` — Diseño de los 2 entornos (externo pasajero vs. interno Sergio), roles exactos por etapa, cronograma de 14 días y desglose de infraestructura.

---

## Próximos Pasos Inmediatos
1. Revisar `02_videos_y_demo/Monit_Tour_Presentacion_NotebookLM.mp4` y enviarlo por WhatsApp a Sergio con el mensaje de `01_comercial/mensajes_y_guion_venta.md`.
2. En la reunión de 15 minutos, abrir `02_videos_y_demo/demo_interactiva/index.html` en pantalla compartida y presentar las opciones de `01_comercial/pricing_y_paquetes_argentina.md`.
3. Al confirmar la seña (50%), agendar el relevamiento con `01_comercial/cuestionario_relevamiento_sergio.md` y la llamada de Meta con `03_onboarding_meta/guia_llamada_meta_15min.md`.

---

## Flujo de Versionado (Git Local + NotebookLM)

- **Git local (`main`)** es la fuente de verdad del código, la documentación y el historial exacto (`CHANGELOG.md` y `DECISIONS.md`). Los secretos (`app/.env`, `app/data/wa_auth/`), la base SQLite en vivo, los backups y los videos `.mp4` están excluidos en `.gitignore`.
- **NotebookLM** (`125e37a5-09f3-4d17-ac25-41a192502d66`) mantiene la memoria semántica del proyecto mediante una fuente viva `[SNAPSHOT VIVO]` generada desde Git.

### Rutina en cada hito o cierre de sesión
```powershell
# 1. Registrar cambios relevantes en CHANGELOG.md (y en DECISIONS.md si hubo una decisión clave)
# 2. Guardar versión en Git local
git add -A
git commit -m "feat: descripcion del hito"
# (Opcional para hitos) git tag v0.2.0

# 3. Generar snapshot limpio para NotebookLM (sin secretos ni binarios)
.\scripts\build_notebooklm_snapshot.ps1
```
Luego se reemplaza la fuente `[SNAPSHOT VIVO]` en NotebookLM con el archivo generado en `.notebooklm_snapshots/monit_tour_snapshot_latest.md` (directamente desde Antigravity vía MCP `notebooklm` o subiéndolo manualmente).
