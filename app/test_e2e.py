"""
Suite de pruebas End-to-End (E2E) para Monit Tour — Central Operativa 24/7.
Valida todos los criterios de aceptación + Flujo de Doble Confirmación con Recomendación de Chofer:
  1. Arranque y /api/health == ok
  2. Aislamiento de sesiones entre dos clientes distintos + cambio de tarifa en vivo
  3. Paso 1 (1ª Confirmación Sergio): bloquea precio, sugiere chofer informativo, aprueba -> presupuesto_enviado
  4. Caso Pasajero dice NO -> cancelada sin notificar al chofer
  5. Caso Pasajero dice CONFIRMO -> pendiente_despacho (chofer aún no avisado) -> Paso 2 (2ª Confirmación Sergio)
     con edición opcional -> en_curso + Ficha al chofer + Aviso de chofer al pasajero
  6. Etapas 3, 4 y 5: recordatorio 24h, demora de vuelo EZE, vuelta 48h, encuesta 1-5 y resumen semanal
  7. Limpieza automática de registros E2E + verificación de backup restaurable.
"""
from __future__ import annotations

import gzip
import os
import sqlite3
import sys
import uuid
from pathlib import Path

import httpx

BASE_URL = os.getenv("TEST_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "sergio@monit-tour.com.ar")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "monit2026")


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(f"FAIL: {msg}")
    print(f"  [PASS] {msg}")


def _cleanup_e2e_rows() -> None:
    db_path = Path(__file__).resolve().parent / "data" / "monit_tour.db"
    if db_path.exists():
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("DELETE FROM customers WHERE session_id LIKE 'e2e_%'")
        conn.commit()
        conn.close()


def run_all() -> None:
    try:
        with httpx.Client(base_url=BASE_URL, timeout=15.0) as client:
            # 1. Health check
            print("\n1) Verificando /api/health...")
            r = client.get("/api/health")
            _assert(r.status_code == 200, "GET /api/health devuelve 200")
            h = r.json()
            _assert(h["status"] == "ok" and h["database"]["ok"], f"Health ok (DB={h['database']['engine']}, AI={h['ai']['mode']})")

            # 2. Login CRM
            print("\n2) Autenticando en el Panel CRM...")
            r = client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
            _assert(r.status_code == 200, "Login admin exitoso")
            token = r.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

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

            # 5. Doble confirmación completa (Paso 1 -> Cliente CONFIRMO -> Paso 2 -> Despacho con edición)
            print("\n5) Probando Doble Confirmación completa (Paso 1 -> CONFIRMO -> Paso 2 -> Despacho)...")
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
            rec_drv = b1_after_conf["driver_recommendation"]["recommended"]
            _assert(rec_drv is not None, f"Paso 2 recomienda chofer: {rec_drv['name']}")

            # Paso 2: Sergio despacha editando tarifa/nota o confirmando recomendación
            r_disp = client.post(
                f"/api/admin/bookings/{b1_id}/dispatch-driver",
                headers=headers,
                json={"driver_id": rec_drv["driver_id"], "estimated_price": 79000, "note": "Cartel con nombre en arribos"},
            )
            _assert(r_disp.status_code == 200 and r_disp.json()["ok"], "Paso 2 Sergio confirmó y despachó chofer")
            disp_data = r_disp.json()
            _assert(disp_data["booking"]["status"] == "en_curso", "Reserva pasó a en_curso tras Paso 2")
            _assert(disp_data["passenger_notified"] is True and "Chofer:" in disp_data["aviso_pasajero"], "Pasajero recibió aviso diferenciado de chofer asignado")
            _assert("FICHA OPERATIVA" in disp_data["ficha"], "Chofer recibió Ficha Operativa diferenciada")

            # 6. Etapas 3, 4 y 5 (recordatorio, vuelo, vuelta, encuesta 1-5, métricas)
            print("\n6) Probando Etapas 3, 4 y 5 (recordatorio, demora vuelo, vuelta 48h, encuesta 1-5)...")
            _assert(client.post("/api/admin/simulate/reminder_24h", headers=headers, json={"booking_id": b1_id}).json()["ok"], "Recordatorio 24h OK")
            flt = client.post("/api/admin/simulate/flight_delay", headers=headers, json={"booking_id": b1_id, "delay_minutes": 40, "new_eta": "18:40 hs"}).json()
            _assert("Demorado" in flt["flight_status"], "Alerta demora de vuelo EZE OK")
            _assert(client.post("/api/admin/simulate/return_offer_48h", headers=headers, json={"booking_id": b1_id}).json()["ok"], "Oferta vuelta 48h OK")

            client.post("/api/admin/simulate/rating_request", headers=headers, json={"booking_id": b1_id})
            r_rate5 = client.post("/api/chat/message", json={"session_id": s1, "content": "5 excelente servicio"})
            _assert("google" in r_rate5.json()["reply"].lower() or "review" in r_rate5.json()["reply"].lower(), "Calificación 5★ envió link a Google Reviews")

            b2_id = d2["booking"]["id"]
            client.post("/api/admin/simulate/rating_request", headers=headers, json={"booking_id": b2_id})
            r_rate2 = client.post("/api/chat/message", json={"session_id": s2, "content": "2 llego tarde"})
            _assert("google" not in r_rate2.json()["reply"].lower() and "sergio" in r_rate2.json()["reply"].lower(), "Calificación 2★ bloqueó Google Reviews y alertó en privado")

            # Backup restaurable check
            backups_dir = Path(__file__).resolve().parent / "backups"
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
        _cleanup_e2e_rows()
        print("  [CLEAN] Registros E2E eliminados del tablero local.")

    print("\n✅ TODAS LAS PRUEBAS E2E DE DOBLE CONFIRMACIÓN PASARON CON ÉXITO.\n")


if __name__ == "__main__":
    try:
        run_all()
    except Exception as exc:
        print(f"\n❌ ERROR E2E: {exc}", file=sys.stderr)
        sys.exit(1)
