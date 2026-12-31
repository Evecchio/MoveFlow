from __future__ import annotations

import time
from urllib.parse import quote_plus
import httpx

from backend.config import normalize_phone, settings

_WA_CACHE: dict = {"ts": 0.0, "data": None}
_WA_CACHE_TTL_OFFLINE = 12.0
_WA_CACHE_TTL_ONLINE = 3.0


def build_wa_me_link(phone: str | None, text: str) -> str | None:
    clean = normalize_phone(phone)
    if not clean:
        return None
    return f"https://wa.me/{clean}?text={quote_plus(text)}"


async def get_wa_status(force: bool = False) -> dict:
    now = time.monotonic()
    cached = _WA_CACHE.get("data")
    if not force and cached is not None:
        ttl = _WA_CACHE_TTL_ONLINE if cached.get("reachable") else _WA_CACHE_TTL_OFFLINE
        if now - _WA_CACHE["ts"] < ttl:
            return cached
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(0.8, connect=0.4)) as client:
            resp = await client.get(f"{settings.WA_BRIDGE_URL}/status")
            resp.raise_for_status()
            data = resp.json()
            _WA_CACHE["ts"] = now
            _WA_CACHE["data"] = data
            return data
    except Exception as exc:
        data = {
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
        _WA_CACHE["ts"] = now
        _WA_CACHE["data"] = data
        return data


async def send_whatsapp_message(phone: str, text: str, bypass_allowlist: bool = False) -> dict:
    clean = normalize_phone(phone)
    if not clean:
        return {"ok": False, "error": "Teléfono vacío"}
    # Si sabemos que wa-bridge estuvo offline hace <12s, evitar bloquear el request
    cached = _WA_CACHE.get("data")
    if cached and not cached.get("reachable") and (time.monotonic() - _WA_CACHE["ts"] < _WA_CACHE_TTL_OFFLINE):
        return {"ok": False, "error": "wa-bridge offline (cache)"}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(2.5, connect=0.5)) as client:
            resp = await client.post(
                f"{settings.WA_BRIDGE_URL}/send",
                json={"phone": clean, "text": text, "bypass_allowlist": bypass_allowlist},
            )
            data = resp.json()
            return {"ok": resp.status_code < 400 and data.get("ok", False), **data}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


async def update_wa_allowlist(allowlist_only: bool, allowed_numbers: list[str]) -> dict:
    cleaned = [normalize_phone(n) for n in allowed_numbers if normalize_phone(n)]
    settings.WA_ALLOWLIST_ONLY = allowlist_only
    settings.WA_ALLOWED_NUMBERS = ",".join(cleaned)
    _WA_CACHE["ts"] = 0.0
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(1.5, connect=0.5)) as client:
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
    _WA_CACHE["ts"] = 0.0
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(2.0, connect=0.5)) as client:
            resp = await client.post(f"{settings.WA_BRIDGE_URL}/logout")
            return resp.json()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
