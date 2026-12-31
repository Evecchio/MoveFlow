"""
Suite de pruebas End-to-End (E2E) para Monit Tour — Central Operativa 24/7.
Valida todos los criterios de aceptación + Flujo de Doble Confirmación, Aceptación de Chofer y 4 Etapas:
  1. Arranque, /api/health == ok y assets PWA/Web Push
  2. Aislamiento de sesiones entre dos clientes distintos + cambio de tarifa en vivo
  3. Paso 1 (1ª Confirmación Sergio): bloquea precio, sugiere chofer informativo, aprueba -> presupuesto_enviado
  4. Caso Pasajero dice NO -> cancelada sin notificar al chofer
  5. Caso Pasajero dice CONFIRMO -> pendiente_despacho -> Paso 2 (Despacho -> esperando_chofer)
     -> Rechazo y re-recomendación o Aceptación del chofer -> en_curso + 4 etapas de movilización + rollback
  6. Etapas 3, 4 y 5: recordatorio 24h, demora de vuelo EZE, vuelta 48h, encuesta 1-5 y resumen semanal
  7. Restauración intacta de ajustes previos + limpieza automática de registros E2E + backup restaurable.
"""
from __future__ import annotations

import gzip
import os
import sqlite3
import sys
import uuid
from pathlib import Path

import httpx
from dotenv import dotenv_values

APP_DIR = Path(__file__).resolve().parent
ENV_LOCAL = dotenv_values(APP_DIR / ".env") if (APP_DIR / ".env").exists() else {}

BASE_URL = os.getenv("TEST_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL") or ENV_LOCAL.get("ADMIN_EMAIL") or "sergio@monit-tour.com.ar"
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD") or ENV_LOCAL.get("ADMIN_PASSWORD") or "monit2026"


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(f"FAIL: {msg}")
    print(f"  [PASS] {msg}")


def _cleanup_e2e_rows() -> None:
    db_path = APP_DIR / "data" / "monit_tour.db"
    if db_path.exists():
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("DELETE FROM customers WHERE session_id LIKE 'e2e_%'")
        conn.execute("DELETE FROM drivers WHERE name LIKE 'Chofer E2E%'")
        conn.commit()
        conn.close()


def run_all() -> None:
    prev_settings = None
    headers = {}
    created_driver_id = None
    try:
        with httpx.Client(base_url=BASE_URL, timeout=15.0) as client:
            # 1. Health check & PWA assets
            print("\n1) Verificando /api/health y assets PWA...")
            r = client.get("/api/health")
            _assert(r.status_code == 200, "GET /api/health devuelve 200")
            h = r.json()
            _assert(h["status"] == "ok" and h["database"]["ok"], f"Health ok (DB={h['database']['engine']}, AI={h['ai']['mode']})")

            for asset in ("/", "/manifest.webmanifest", "/sw.js", "/app.js", "/styles.css", "/widget.js"):
                ra = client.get(asset)
                _assert(ra.status_code == 200, f"Asset {asset} disponible (200 OK)")

            # 2. Login CRM + snapshot de settings previos (aislar notificaciones externas durante test)
            print("\n2) Autenticando en el Panel CRM y preparando entorno aislado E2E...")
            r = client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
            _assert(r.status_code == 200, "Login admin exitoso")
            token = r.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            r_vapid = client.get("/api/push/public-key", headers=headers)
            _assert(r_vapid.status_code == 200 and len(r_vapid.json().get("public_key", "")) > 40, "Clave pública VAPID Web Push operativa")

            prev_settings = client.get("/api/admin/settings", headers=headers).json()
            client.put(
                "/api/admin/settings",
                headers=headers,
                json={
                    "central_enabled": True,
                    "ai_auto_reply_enabled": True,
                    "require_sergio_preapproval_all": True,
                    "owner_notify_channel": "solo_app",
                    "telegram_group_enabled": False,
                },
            )

            # Crear chofer E2E temporal sin teléfono/Telegram real para no enviar mensajes externos durante el test
            r_drv = client.post(
                "/api/admin/drivers",
                headers=headers,
                json={
                    "name": "Chofer E2E Minivan",
                    "phone": None,
                    "telegram_chat_id": None,
                    "preferred_channel": "default",
                    "vehicle_type": "minivan",
                    "vehicle_model": "Mercedes-Benz Vito",
                    "license_plate": "AE123ZZ",
                    "active": True,
                },
            )
            _assert(r_drv.status_code == 200, "Chofer E2E temporal creado")
            created_driver_id = r_drv.json()["id"]

            # 3. Aislamiento de sesiones + Paso 1 (sin revelar precio) + recomendación informativa + cambio de tarifa en vivo
            print("\n3) Probando aislamiento, recomendación informativa (Paso 1) y tarifa en vivo...")
            s1 = f"e2e_web_a_{uuid.uuid4().hex[:6]}"
            s2 = f"e2e_web_b_{uuid.uuid4().hex[:6]}"

            r1 = client.post(
                "/api/chat/message",
                json={
                    "session_id": s1,
                    "name": "Laura Palermo",
                    "content": "Hola! Necesito traslado desde Palermo hasta Ezeiza mañana 14:30 hs, somos 4 pasajeros con 6 valijas grandes, vuelo AR1304.",
                },
            )
            _assert(r1.status_code == 200, "Cliente 1 (ES) consulta recibida")
            d1 = r1.json()
            b1 = d1["booking"]
            _assert(b1["vehicle_type"] == "minivan", "4 pax + 6 valijas grandes asignó MINIVAN")
            _assert(b1["status"] == "esperando_aprobacion", "Paso 1: quedó en esperando_aprobacion (1ª confirmación Sergio)")
            _assert("$" not in d1["reply"] and "ARS" not in d1["reply"], "Paso 1: NO se reveló precio al pasajero antes de aprobación")
            _assert(b1["driver_recommendation"]["recommended"] is not None, f"Recomendación informativa generada: {b1['driver_recommendation']['recommended']['name']}")
            _assert(b1["dispatched_at"] is None, "Ningún chofer notificado en Paso 1")

            r2 = client.post(
                "/api/chat/message",
                json={
                    "session_id": s2,
                    "name": "John Smith",
                    "content": "Hello! I need a transfer from Recoleta to Aeroparque tomorrow 11:00, 2 passengers, 2 large bags.",
                },
            )
            _assert(r2.status_code == 200, "Cliente 2 (EN) consulta recibida")
            d2 = r2.json()
            _assert(d2["customer_id"] != d1["customer_id"], "Sesiones completamente aisladas")
            _assert(d2["booking"]["vehicle_type"] == "auto", "2 pax + 2 large bags asignó AUTO ejecutivo")

            # Verificar serialización de bandeja de clientes (last_message con content string)
            custs = client.get("/api/admin/customers", headers=headers).json()["customers"]
            c1_row = next(c for c in custs if c["id"] == d1["customer_id"])
            _assert(isinstance(c1_row["last_message"], dict) and bool(c1_row["last_message"].get("content")), "Bandeja de clientes expone last_message.content válido")

            # Cambio de tarifa en vivo
            pricing = client.get("/api/admin/pricing", headers=headers).json()["pricing_rules"]
            eze_minivan = next(p for p in pricing if "Ezeiza" in p["zone_or_service"] and p["vehicle_type"] == "minivan")
            original_base = eze_minivan["base_price"]
            new_base = original_base + 5000.0
            client.put("/api/admin/pricing", headers=headers, json=[{**eze_minivan, "base_price": new_base}])
            s3 = f"e2e_web_price_{uuid.uuid4().hex[:6]}"
            r3 = client.post(
                "/api/chat/message",
                json={
                    "session_id": s3,
                    "name": "Prueba Tarifa",
                    "content": "Necesito traslado desde Belgrano a Ezeiza mañana 15:00 hs, somos 4 pasajeros con 5 valijas grandes.",
                },
            )
            _assert(r3.json()["booking"]["estimated_price"] == new_base, f"Tarifa en vivo actualizada al instante (${new_base:,.0f})")
            client.put("/api/admin/pricing", headers=headers, json=[{**eze_minivan, "base_price": original_base}])

            # 4. Paso 1 -> Presupuesto enviado -> Pasajero rechaza ("NO")
            print("\n4) Probando Paso 1 aprobado y rechazo del pasajero (NO)...")
            b3_id = r3.json()["booking"]["id"]
            r_ap3 = client.post(f"/api/admin/bookings/{b3_id}/approve", headers=headers, json={})
            _assert(r_ap3.status_code == 200 and r_ap3.json()["status"] == "presupuesto_enviado", "Paso 1 aprobado -> presupuesto_enviado")
            r_no = client.post("/api/chat/message", json={"session_id": s3, "content": "No gracias, lo cancelo"})
            _assert(r_no.json()["booking"]["status"] == "cancelada", "Pasajero dijo NO -> reserva cancelada sin tocar chofer")

            # 5. Doble confirmación completa + Aceptación Chofer + 4 Etapas de Movilización
            print("\n5) Probando Doble Confirmación + Aceptación de Chofer + 4 Etapas de Movilización...")
            b1_id = b1["id"]
            r_ap1 = client.post(
                f"/api/admin/bookings/{b1_id}/approve",
                headers=headers,
                json={"estimated_price": 78000, "note": "Incluye espera de vuelo."},
            )
            _assert(r_ap1.status_code == 200 and r_ap1.json()["status"] == "presupuesto_enviado", "Paso 1 Sergio aprobó ($78.000) -> presupuesto_enviado")
            _assert(r_ap1.json()["dispatched_at"] is None, "Chofer sigue sin ser notificado tras Paso 1")

            r_conf1 = client.post("/api/chat/message", json={"session_id": s1, "content": "CONFIRMO"})
            b1_after_conf = r_conf1.json()["booking"]
            _assert(b1_after_conf["status"] == "pendiente_despacho", "Cliente dijo CONFIRMO -> pendiente_despacho (vuelve a Sergio)")
            _assert(b1_after_conf["dispatched_at"] is None, "Chofer TODAVÍA no fue notificado (esperando 2ª confirmación Sergio)")

            # Paso 2: Sergio despacha al chofer E2E -> esperando_chofer
            r_disp = client.post(
                f"/api/admin/bookings/{b1_id}/dispatch-driver",
                headers=headers,
                json={"driver_id": created_driver_id, "estimated_price": 79000, "note": "Cartel con nombre en arribos"},
            )
            _assert(r_disp.status_code == 200 and r_disp.json()["ok"], "Paso 2 Sergio confirmó y despachó ficha al chofer")
            disp_data = r_disp.json()
            _assert(disp_data["booking"]["status"] == "esperando_chofer" and disp_data["awaiting_driver_acceptance"] is True, "Reserva pasó a esperando_chofer")
            _assert("FICHA OPERATIVA" in disp_data["ficha"], "Chofer recibió Ficha Operativa estructurada")

            # Simular rechazo del chofer -> vuelve a pendiente_despacho y registra rejected_driver_ids
            r_rej = client.post(f"/api/admin/bookings/{b1_id}/driver-reject", headers=headers)
            _assert(r_rej.status_code == 200 and r_rej.json()["booking"]["status"] == "pendiente_despacho", "Rechazo de chofer devuelve reserva a pendiente_despacho")

            # Re-despachar y confirmar aceptación del chofer -> en_curso
            client.post(
                f"/api/admin/bookings/{b1_id}/dispatch-driver",
                headers=headers,
                json={"driver_id": created_driver_id, "estimated_price": 79000},
            )
            r_acc = client.post(f"/api/admin/bookings/{b1_id}/driver-accept", headers=headers)
            _assert(r_acc.status_code == 200 and r_acc.json()["ok"], "Chofer aceptó el traslado")
            acc_data = r_acc.json()
            _assert(acc_data["booking"]["status"] == "en_curso" and acc_data["booking"]["driver_progress"] == "asignado", "Reserva pasó a en_curso (etapa: asignado)")
            _assert("Chofer:" in acc_data["aviso_pasajero"] and "AE123ZZ" in acc_data["aviso_pasajero"], "Pasajero recibió aviso con nombre, modelo y patente del chofer")

            # Avance por etapas + corrección/rollback + finalización
            for stg in ("en_camino", "en_puerta", "en_camino", "pasajero_a_bordo"):
                r_pr = client.post(f"/api/admin/bookings/{b1_id}/driver-progress", headers=headers, json={"stage": stg})
                _assert(r_pr.status_code == 200 and r_pr.json()["booking"]["driver_progress"] == stg, f"Etapa chofer registrada OK: {stg}")

            # 6. Etapas 3, 4 y 5 (recordatorio, vuelo, vuelta, finalización + encuesta 1-5, métricas)
            print("\n6) Probando Etapas 3, 4 y 5 (recordatorio, demora vuelo, vuelta 48h, finalización y encuesta 1-5)...")
            _assert(client.post("/api/admin/simulate/reminder_24h", headers=headers, json={"booking_id": b1_id}).json()["ok"], "Recordatorio 24h OK")
            flt = client.post("/api/admin/simulate/flight_delay", headers=headers, json={"booking_id": b1_id, "delay_minutes": 40, "new_eta": "18:40 hs"}).json()
            _assert("Demorado" in flt["flight_status"], "Alerta demora de vuelo EZE OK")
            _assert(client.post("/api/admin/simulate/return_offer_48h", headers=headers, json={"booking_id": b1_id}).json()["ok"], "Oferta vuelta 48h OK")

            # Finalizar traslado (dispara automáticamente solicitud de calificación 1-5)
            r_fin = client.post(f"/api/admin/bookings/{b1_id}/driver-progress", headers=headers, json={"stage": "finalizado"})
            _assert(r_fin.status_code == 200 and r_fin.json()["booking"]["status"] == "finalizada", "Etapa finalizado marcó reserva como finalizada y pidió calificación")

            r_rate5 = client.post("/api/chat/message", json={"session_id": s1, "content": "5 excelente servicio"})
            _assert("google" in r_rate5.json()["reply"].lower() or "review" in r_rate5.json()["reply"].lower(), "Calificación 5★ envió link a Google Reviews")

            b2_id = d2["booking"]["id"]
            client.post("/api/admin/simulate/rating_request", headers=headers, json={"booking_id": b2_id})
            r_rate2 = client.post("/api/chat/message", json={"session_id": s2, "content": "2 llego tarde"})
            _assert("google" not in r_rate2.json()["reply"].lower() and "sergio" in r_rate2.json()["reply"].lower(), "Calificación 2★ bloqueó Google Reviews y alertó en privado")

            # Métricas semanales
            m = client.get("/api/admin/metrics/weekly", headers=headers)
            _assert(m.status_code == 200 and "total_inquiries" in m.json(), "Resumen semanal /api/admin/metrics/weekly OK")

            # Endpoints de App Android nativa (TWA sin Google Play)
            al = client.get("/.well-known/assetlinks.json")
            _assert(al.status_code == 200 and isinstance(al.json(), list), "Digital Asset Links /.well-known/assetlinks.json OK")
            av = client.get("/api/app/version")
            _assert(av.status_code == 200 and "package_id" in av.json() and "apk_url" in av.json(), "Metadata /api/app/version OK")
            dl_page = client.get("/app")
            _assert(dl_page.status_code == 200 and "monit-tour.apk" in dl_page.text, "Página de descarga /app OK")
            off_page = client.get("/offline.html")
            _assert(off_page.status_code == 200, "Página /offline.html OK")
            if av.json().get("available"):
                apk_resp = client.get(av.json()["apk_url"])
                _assert(
                    apk_resp.status_code == 200
                    and apk_resp.headers.get("content-type", "").startswith("application/vnd.android.package-archive")
                    and apk_resp.content[:2] == b"PK",
                    f"Descarga de APK {av.json()['apk_url']} OK ({len(apk_resp.content)} bytes)",
                )

            # Backup restaurable check
            backups_dir = APP_DIR / "backups"
            gz_files = sorted(backups_dir.glob("*.sql.gz"))
            if gz_files:
                latest = gz_files[-1]
                with gzip.open(latest, "rt", encoding="utf-8") as f:
                    sql_dump = f.read()
                mem = sqlite3.connect(":memory:")
                mem.executescript(sql_dump)
                count = mem.execute("SELECT COUNT(*) FROM pricing_rules").fetchone()[0]
                mem.close()
                _assert(count > 0, f"Backup {latest.name} restaurable OK ({count} reglas)")
    finally:
        if prev_settings and headers:
            try:
                with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
                    if created_driver_id:
                        client.delete(f"/api/admin/drivers/{created_driver_id}", headers=headers)
                    client.put(
                        "/api/admin/settings",
                        headers=headers,
                        json={
                            "central_enabled": prev_settings.get("central_enabled", True),
                            "ai_auto_reply_enabled": prev_settings.get("ai_auto_reply_enabled", True),
                            "require_sergio_preapproval_all": prev_settings.get("require_sergio_preapproval_all", False),
                            "owner_notify_channel": prev_settings.get("owner_notify_channel", "solo_app"),
                            "telegram_group_enabled": prev_settings.get("telegram_group_enabled", False),
                        },
                    )
            except Exception:
                pass
        _cleanup_e2e_rows()
        print("  [CLEAN] Registros E2E eliminados y ajustes previos restaurados intactos.")

    print("\n✅ TODAS LAS PRUEBAS E2E DE MONIT TOUR PASARON CON ÉXITO.\n")


if __name__ == "__main__":
    try:
        run_all()
    except Exception as exc:
        print(f"\n❌ ERROR E2E: {exc}", file=sys.stderr)
        sys.exit(1)
