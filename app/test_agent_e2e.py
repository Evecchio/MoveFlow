from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from fastapi.testclient import TestClient

from backend.main import app
from backend.seed import init_db_and_seed


def _register_company(client: TestClient, prefix: str) -> tuple[dict[str, str], dict]:
    uid = uuid.uuid4().hex[:8]
    r = client.post(
        "/api/auth/register-tenant",
        json={
            "company_name": f"{prefix} {uid}",
            "email": f"{prefix.lower()}.{uid}@moveflow.test",
            "password": "Password123!",
            "accent_color": "#2563EB",
            "currency": "ARS",
        },
    )
    assert r.status_code == 200, r.text
    data = r.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data


def test_agent_threads_isolation_and_bot_style_and_pricing_confirmation():
    init_db_and_seed()
    with TestClient(app) as client:
        h1, t1_data = _register_company(client, "AlphaMove")
        h2, _t2_data = _register_company(client, "BetaMove")

        # 1. Crear hilo en empresa 1 y verificar aislamiento contra empresa 2
        r_th = client.post("/api/admin/agent/threads", headers=h1, json={"title": "Operación diaria"})
        assert r_th.status_code == 200, r_th.text
        thread_id = r_th.json()["id"]

        r_iso = client.get(f"/api/admin/agent/threads/{thread_id}/messages", headers=h2)
        assert r_iso.status_code == 404, "Empresa 2 no debe ver hilos de Empresa 1"

        # 2. Probar simulación de estilo del bot (Turno 1 saludo vs Turno 2 conciso sin saludo repetido)
        r_sim = client.post(
            "/api/admin/bot-style/simulate",
            headers=h1,
            json={
                "style_instructions": "Después del primer saludo sé conciso y directo al grano sin sonar lejano.",
                "concise_after_greeting": True,
            },
        )
        assert r_sim.status_code == 200, r_sim.text
        sim = r_sim.json()
        assert t1_data["tenant"]["name"] in sim["turn_1"]["bot"]
        assert "gracias por escribir" not in sim["turn_2"]["bot"].lower()

        # 3. Proponer update_bot_style vía Asistente -> confirmar -> verificar v2 -> revertir
        r_prop_style = client.post(
            f"/api/admin/agent/threads/{thread_id}/propose",
            headers=h1,
            json={
                "tool_name": "update_bot_style",
                "args": {
                    "style_instructions": "Ir directo al grano tras el primer saludo, cálido y claro.",
                    "concise_after_greeting": True,
                },
            },
        )
        assert r_prop_style.status_code == 200, r_prop_style.text
        style_action = r_prop_style.json()["action"]
        assert style_action["status"] == "pending"
        assert style_action["preview"]["type"] == "bot_simulation"

        # Empresa 2 no puede confirmar la acción de Empresa 1
        r_forbid = client.post(f"/api/admin/agent/actions/{style_action['id']}/confirm", headers=h2)
        assert r_forbid.status_code == 404

        # Antes de confirmar, sigue en v1
        assert client.get("/api/admin/bot-style", headers=h1).json()["version"] == 1

        # Confirmar por Empresa 1 -> pasa a v2
        r_conf_style = client.post(f"/api/admin/agent/actions/{style_action['id']}/confirm", headers=h1)
        assert r_conf_style.status_code == 200 and r_conf_style.json()["ok"] is True
        st_after = client.get("/api/admin/bot-style", headers=h1).json()
        assert st_after["version"] == 2
        assert "directo al grano" in st_after["style_instructions"]
        assert st_after["has_previous_version"] is True

        # 4. Proponer bulk_adjust_pricing (+10% Ezeiza) -> verificar que NO cambia hasta confirmar
        rules_before = client.get("/api/admin/pricing", headers=h1).json()["pricing_rules"]
        eze_before = [r for r in rules_before if "ezeiza" in r["zone_or_service"].lower() and r["vehicle_type"] == "auto"][0]

        r_prop_price = client.post(
            f"/api/admin/agent/threads/{thread_id}/propose",
            headers=h1,
            json={
                "tool_name": "bulk_adjust_pricing",
                "args": {"percent_change": 10, "zone_filter": "Ezeiza", "round_to": 500},
            },
        )
        assert r_prop_price.status_code == 200, r_prop_price.text
        price_action = r_prop_price.json()["action"]
        assert price_action["preview"]["type"] == "diff"
        assert price_action["preview"]["total_affected"] >= 1

        # Verificar que el precio aún NO cambió antes de confirmar
        rules_mid = client.get("/api/admin/pricing", headers=h1).json()["pricing_rules"]
        eze_mid = [r for r in rules_mid if r["id"] == eze_before["id"]][0]
        assert eze_mid["base_price"] == eze_before["base_price"]

        # Confirmar y verificar que subió ~10%
        r_conf_price = client.post(f"/api/admin/agent/actions/{price_action['id']}/confirm", headers=h1)
        assert r_conf_price.status_code == 200 and r_conf_price.json()["ok"] is True
        rules_after = client.get("/api/admin/pricing", headers=h1).json()["pricing_rules"]
        eze_after = [r for r in rules_after if r["id"] == eze_before["id"]][0]
        assert eze_after["base_price"] > eze_before["base_price"]

        # 5. Proponer acción y cancelarla -> sin cambios
        r_prop_cancel = client.post(
            f"/api/admin/agent/threads/{thread_id}/propose",
            headers=h1,
            json={"tool_name": "bulk_adjust_pricing", "args": {"percent_change": 50, "zone_filter": "Ezeiza"}},
        )
        cancel_id = r_prop_cancel.json()["action"]["id"]
        r_cancel = client.post(f"/api/admin/agent/actions/{cancel_id}/cancel", headers=h1)
        assert r_cancel.status_code == 200 and r_cancel.json()["action"]["status"] == "cancelled"
        rules_final = client.get("/api/admin/pricing", headers=h1).json()["pricing_rules"]
        eze_final = [r for r in rules_final if r["id"] == eze_before["id"]][0]
        assert eze_final["base_price"] == eze_after["base_price"]

        # 6. Chat de respaldo (o Gemini) en el hilo + borrado de hilo
        r_chat = client.post(
            f"/api/admin/agent/threads/{thread_id}/chat",
            headers=h1,
            json={"message": "Dame el resumen operativo de hoy"},
        )
        assert r_chat.status_code == 200, r_chat.text
        assert r_chat.json()["message"]["role"] == "assistant"
        assert len(r_chat.json()["message"]["content"]) > 10

        r_del = client.delete(f"/api/admin/agent/threads/{thread_id}", headers=h1)
        assert r_del.status_code == 200

        # Limpiar empresas de prueba
        client.request("DELETE", "/api/admin/data/tenant", headers=h1, json={"confirm_name": t1_data["tenant"]["name"]})
        client.request("DELETE", "/api/admin/data/tenant", headers=h2, json={"confirm_name": _t2_data["tenant"]["name"]})
