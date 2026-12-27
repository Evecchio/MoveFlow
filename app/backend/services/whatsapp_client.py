from __future__ import annotations

from urllib.parse import quote_plus
import httpx

from backend.config import normalize_phone, settings


def build_wa_me_link(phone: str | None, text: str) -> str | None:
    clean = normalize_phone(phone)
    if not clean:
        return None
    return f"https://wa.me/{clean}?text={quote_plus(text)}"


async def get_wa_status() -> dict:
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get(f"{settings.WA_BRIDGE_URL}/status")
            resp.raise_for_status()
            return resp.json()
    except Exception as exc:
        return {
            "reachable": False,
            "connected": False,
            "status": "offline",
            "qr_data_url": None,
            "phone": None,
            "name": None,
            "allowlist_only": settings.WA_ALLOWLIST_ONLY,
            "allowed_numbers": settings.allowed_numbers_list,
            "error": str(exc),
        }


async def send_whatsapp_message(phone: str, text: str) -> dict:
    clean = normalize_phone(phone)
    if not clean:
        return {"ok": False, "error": "Teléfono vacío"}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{settings.WA_BRIDGE_URL}/send",
                json={"phone": clean, "text": text},
            )
            data = resp.json()
            return {"ok": resp.status_code < 400 and data.get("ok", False), **data}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


async def update_wa_allowlist(allowlist_only: bool, allowed_numbers: list[str]) -> dict:
    cleaned = [normalize_phone(n) for n in allowed_numbers if normalize_phone(n)]
    settings.WA_ALLOWLIST_ONLY = allowlist_only
    settings.WA_ALLOWED_NUMBERS = ",".join(cleaned)
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.put(
                f"{settings.WA_BRIDGE_URL}/allowlist",
                json={"allowlist_only": allowlist_only, "allowed_numbers": cleaned},
            )
            resp.raise_for_status()
            return resp.json()
    except Exception as exc:
        return {
            "ok": False,
            "allowlist_only": allowlist_only,
            "allowed_numbers": cleaned,
            "error": f"Guardado en backend; wa-bridge no respondió: {exc}",
        }


async def logout_whatsapp() -> dict:
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(f"{settings.WA_BRIDGE_URL}/logout")
            return resp.json()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
