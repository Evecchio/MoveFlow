from __future__ import annotations

import csv
import io
import os
import re
import shutil
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.config import normalize_phone, settings
from backend.database import get_db
from backend.models import Booking, Customer, Driver, Message, PricingRule, Tenant, TenantIntegration, User
from backend.seed import hash_password, seed_tenant_pricing
from backend.services.ai_orchestrator import test_llm_connection
from backend.services.pricing_engine import format_ars
from backend.services.telegram_service import _persist_env_var
from backend.services.vault import decrypt_dict, encrypt_dict, mask_secret
from backend.services.whatsapp_client import build_wa_me_link

VALID_PROVIDERS = {"gemini", "whatsapp", "telegram", "flights", "reviews"}
SECRET_FIELDS = {"api_key", "access_token", "bot_token", "verify_token"}


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return s[:48] or "empresa"


def serialize_tenant(t: Tenant) -> dict[str, Any]:
    return {
        "id": t.id,
        "slug": t.slug,
        "name": t.name,
        "logo_url": t.logo_url,
        "accent_color": t.accent_color or "#22C55E",
        "currency": t.currency or "ARS",
        "timezone": t.timezone or "America/Argentina/Buenos_Aires",
        "plan_status": t.plan_status or "active",
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


class RegisterTenantRequest(BaseModel):
    company_name: str
    email: str
    password: str
    accent_color: str = "#22C55E"
    currency: str = "ARS"


class BrandingUpdate(BaseModel):
    name: str | None = None
    accent_color: str | None = None
    currency: str | None = None
    timezone: str | None = None


class IntegrationUpdate(BaseModel):
    provider: str
    enabled: bool = True
    config: dict[str, Any]


class GeminiModelsRequest(BaseModel):
    api_key: str = ""


class PurgeRequest(BaseModel):
    scope: str  # older_than_days | all_activity
    days: int = 30
    confirm_name: str = ""


class DeleteTenantRequest(BaseModel):
    confirm_name: str


class SuperadminTenantUpdate(BaseModel):
    plan_status: str


class CrmCustomerUpdate(BaseModel):
    name: str | None = None
    phone: str | None = None
    email: str | None = None
    company: str | None = None
    tags: list[str] | None = None
    notes: str | None = None


def _parse_tags(raw: str | None) -> list[str]:
    if not raw:
        return []
    out: list[str] = []
    for part in str(raw).split(","):
        clean = part.strip()
        if clean and clean not in out:
            out.append(clean)
    return out


def build_moveflow_router(create_access_token, require_admin):
    router = APIRouter()

    # ------------------------------------------------------------------
    # Registro autogestionado de nuevas empresas (Onboarding MoveFlow)
    # ------------------------------------------------------------------
    _reg_hits: dict[str, list[float]] = {}

    @router.post("/api/auth/register-tenant")
    def register_tenant(payload: RegisterTenantRequest, request: Request, db: Session = Depends(get_db)):
        ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "unknown")).split(",")[0].strip()
        now = time.time()
        hits = [t for t in _reg_hits.get(ip, []) if now - t < 60]
        if len(hits) >= 10:
            raise HTTPException(status_code=429, detail="Demasiados registros desde esta IP. Esperá un minuto.")
        hits.append(now)
        _reg_hits[ip] = hits
        company = payload.company_name.strip()
        email = payload.email.strip().lower()
        if len(company) < 2:
            raise HTTPException(status_code=400, detail="Ingresá un nombre de empresa válido")
        if "@" not in email or len(payload.password) < 6:
            raise HTTPException(status_code=400, detail="Correo inválido o contraseña muy corta (mínimo 6 caracteres)")
        if db.query(User).filter(User.email == email).first():
            raise HTTPException(status_code=409, detail="Ese correo ya está registrado")

        base_slug = _slugify(company)
        slug = base_slug
        n = 2
        while db.query(Tenant).filter(Tenant.slug == slug).first():
            slug = f"{base_slug}-{n}"
            n += 1

        color = payload.accent_color.strip()
        if not re.match(r"^#[0-9A-Fa-f]{6}$", color):
            color = "#22C55E"

        tenant = Tenant(
            slug=slug,
            name=company,
            accent_color=color.upper(),
            currency=(payload.currency or "ARS").strip().upper()[:10],
            plan_status="trial",
        )
        db.add(tenant)
        db.flush()

        user = User(
            tenant_id=tenant.id,
            email=email,
            password_hash=hash_password(payload.password),
            role="owner",
        )
        db.add(user)
        seed_tenant_pricing(db, tenant_id=tenant.id, currency=tenant.currency)
        db.commit()
        db.refresh(tenant)

        token = create_access_token(user.email, user.role, tenant_id=tenant.id)
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": {"email": user.email, "role": user.role, "tenant_id": tenant.id},
            "tenant": serialize_tenant(tenant),
        }

    # ------------------------------------------------------------------
    # Marca blanca en vivo (Nombre, Color y Logo por empresa)
    # ------------------------------------------------------------------
    @router.get("/api/admin/branding")
    def get_branding(db: Session = Depends(get_db), user: User = Depends(require_admin)):
        tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
        if not tenant:
            raise HTTPException(status_code=404, detail="Empresa no encontrada")
        return serialize_tenant(tenant)

    @router.put("/api/admin/branding")
    def update_branding(payload: BrandingUpdate, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
        if not tenant:
            raise HTTPException(status_code=404, detail="Empresa no encontrada")
        if payload.name is not None and payload.name.strip():
            tenant.name = payload.name.strip()[:140]
            if tenant.id == 1:
                settings.APP_NAME = tenant.name
        if payload.accent_color is not None and re.match(r"^#[0-9A-Fa-f]{6}$", payload.accent_color.strip()):
            tenant.accent_color = payload.accent_color.strip().upper()
        if payload.currency is not None and payload.currency.strip():
            tenant.currency = payload.currency.strip().upper()[:10]
        if payload.timezone is not None and payload.timezone.strip():
            tenant.timezone = payload.timezone.strip()[:64]
        db.commit()
        db.refresh(tenant)
        return serialize_tenant(tenant)

    @router.post("/api/admin/branding/logo")
    async def upload_branding_logo(
        file: UploadFile = File(...),
        db: Session = Depends(get_db),
        user: User = Depends(require_admin),
    ):
        tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
        if not tenant:
            raise HTTPException(status_code=404, detail="Empresa no encontrada")
        content = await file.read()
        if not content or len(content) > 5 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Logo inválido o demasiado pesado (máximo 5 MB)")
        ext = Path(file.filename or "logo.png").suffix.lower()
        if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
            ext = ".png"
        logos_dir = settings.UPLOADS_DIR / "logos"
        logos_dir.mkdir(parents=True, exist_ok=True)
        fname = f"tenant_{tenant.id}_{int(time.time())}{ext}"
        (logos_dir / fname).write_bytes(content)
        tenant.logo_url = f"/uploads/logos/{fname}"
        db.commit()
        db.refresh(tenant)
        return serialize_tenant(tenant)

    # ------------------------------------------------------------------
    # Integraciones y Servicios Consumibles BYOK (cifrados por empresa)
    # ------------------------------------------------------------------
    def _public_integration_view(provider: str, row: TenantIntegration | None) -> dict[str, Any]:
        cfg = decrypt_dict(row.config_encrypted) if row else {}
        masked: dict[str, Any] = {}
        configured = False
        for k, v in cfg.items():
            if v is not None and str(v).strip():
                configured = True
            if k in SECRET_FIELDS:
                masked[k] = mask_secret(str(v)) if v else ""
                masked[f"{k}_set"] = bool(v)
            else:
                masked[k] = v
        return {
            "provider": provider,
            "enabled": bool(row.enabled) if row else False,
            "configured": configured,
            "config": masked,
            "updated_at": row.updated_at.isoformat() if row and row.updated_at else None,
        }

    @router.get("/api/admin/integrations")
    def list_integrations(db: Session = Depends(get_db), user: User = Depends(require_admin)):
        rows = {
            r.provider: r
            for r in db.query(TenantIntegration).filter(TenantIntegration.tenant_id == user.tenant_id).all()
        }
        return {"integrations": [_public_integration_view(p, rows.get(p)) for p in sorted(VALID_PROVIDERS)]}

    @router.put("/api/admin/integrations")
    def upsert_integration(payload: IntegrationUpdate, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        provider = payload.provider.strip().lower()
        if provider not in VALID_PROVIDERS:
            raise HTTPException(status_code=400, detail=f"Proveedor no soportado: {provider}")
        row = (
            db.query(TenantIntegration)
            .filter(TenantIntegration.tenant_id == user.tenant_id, TenantIntegration.provider == provider)
            .first()
        )
        existing_cfg = decrypt_dict(row.config_encrypted) if row else {}
        merged = dict(existing_cfg)
        for k, v in payload.config.items():
            if k in SECRET_FIELDS and isinstance(v, str) and v.startswith("••••"):
                continue  # conservar secreto ya guardado si el cliente reenvió la máscara
            merged[k] = v.strip() if isinstance(v, str) else v

        enc = encrypt_dict(merged)
        if row:
            row.enabled = payload.enabled
            row.config_encrypted = enc
        else:
            row = TenantIntegration(
                tenant_id=user.tenant_id,
                provider=provider,
                enabled=payload.enabled,
                config_encrypted=enc,
            )
            db.add(row)
        db.commit()
        db.refresh(row)

        # Sincronizar en caliente para tenant #1 (Monit Tour) sin reiniciar
        if user.tenant_id == 1:
            if provider == "gemini":
                if merged.get("api_key") is not None:
                    settings.GEMINI_API_KEY = str(merged.get("api_key", "")).strip()
                    _persist_env_var("GEMINI_API_KEY", settings.GEMINI_API_KEY)
                if merged.get("model"):
                    settings.GEMINI_MODEL = str(merged["model"]).strip()
                    _persist_env_var("GEMINI_MODEL", settings.GEMINI_MODEL)
            elif provider == "telegram":
                if merged.get("bot_token") is not None:
                    settings.TELEGRAM_BOT_TOKEN = str(merged.get("bot_token", "")).strip()
                    _persist_env_var("TELEGRAM_BOT_TOKEN", settings.TELEGRAM_BOT_TOKEN)
                if merged.get("owner_chat_id") is not None:
                    settings.SERGIO_TELEGRAM_CHAT_ID = str(merged.get("owner_chat_id", "")).strip()
                    _persist_env_var("SERGIO_TELEGRAM_CHAT_ID", settings.SERGIO_TELEGRAM_CHAT_ID)
            elif provider == "reviews" and merged.get("google_reviews_url"):
                settings.GOOGLE_REVIEWS_URL = str(merged["google_reviews_url"]).strip()
                _persist_env_var("GOOGLE_REVIEWS_URL", settings.GOOGLE_REVIEWS_URL)
            elif provider == "flights" and merged.get("api_key") is not None:
                settings.FLIGHT_API_KEY = str(merged.get("api_key", "")).strip()
                _persist_env_var("FLIGHT_API_KEY", settings.FLIGHT_API_KEY)

        return _public_integration_view(provider, row)

    @router.delete("/api/admin/integrations/{provider}")
    def delete_integration(provider: str, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        p = provider.strip().lower()
        row = (
            db.query(TenantIntegration)
            .filter(TenantIntegration.tenant_id == user.tenant_id, TenantIntegration.provider == p)
            .first()
        )
        if row:
            db.delete(row)
            db.commit()
        if user.tenant_id == 1 and p == "gemini":
            settings.GEMINI_API_KEY = ""
            _persist_env_var("GEMINI_API_KEY", "")
        return {"ok": True, "provider": p}

    @router.post("/api/admin/integrations/gemini/models")
    async def list_gemini_models(
        payload: GeminiModelsRequest,
        db: Session = Depends(get_db),
        user: User = Depends(require_admin),
    ):
        key = (payload.api_key or "").strip()
        if not key or key.startswith("••••"):
            row = (
                db.query(TenantIntegration)
                .filter(TenantIntegration.tenant_id == user.tenant_id, TenantIntegration.provider == "gemini")
                .first()
            )
            cfg = decrypt_dict(row.config_encrypted) if row else {}
            key = str(cfg.get("api_key", "")).strip() or (settings.GEMINI_API_KEY if user.tenant_id == 1 else "")
        if not key:
            raise HTTPException(status_code=400, detail="Ingresá una Gemini API Key para consultar sus modelos.")

        seen: dict[str, str] = {}
        async with httpx.AsyncClient(timeout=10.0) as client:
            for ver in ("v1", "v1beta"):
                try:
                    r = await client.get(f"https://generativelanguage.googleapis.com/{ver}/models", params={"key": key})
                    if r.status_code != 200:
                        continue
                    for m in r.json().get("models", []):
                        methods = m.get("supportedGenerationMethods") or []
                        if "generateContent" not in methods:
                            continue
                        mid = str(m.get("name", "")).removeprefix("models/").strip()
                        low = mid.lower()
                        if not low.startswith("gemini"):
                            continue
                        if any(bad in low for bad in ("tts", "image", "embedding", "vision", "customtools", "robotics", "computer-use")):
                            continue
                        if mid not in seen:
                            seen[mid] = str(m.get("displayName") or mid)
                except Exception:
                    continue

        if not seen:
            raise HTTPException(status_code=400, detail="No se pudieron obtener modelos para esa API Key. Verificá que sea válida.")

        def _rank(item: tuple[str, str]) -> tuple[int, str]:
            mid = item[0].lower()
            if mid == "gemini-3.5-flash-lite":
                return (0, mid)
            if mid.startswith("gemini-3.5"):
                return (1, mid)
            if mid.startswith("gemini-3"):
                return (2, mid)
            if mid == "gemini-2.5-flash":
                return (3, mid)
            if mid.startswith("gemini-2.5"):
                return (4, mid)
            return (5, mid)

        ordered = sorted(seen.items(), key=_rank)
        return {"models": [{"id": mid, "display_name": dname} for mid, dname in ordered[:20]]}

    @router.post("/api/admin/integrations/test/{provider}")
    async def test_integration(provider: str, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        p = provider.strip().lower()
        row = (
            db.query(TenantIntegration)
            .filter(TenantIntegration.tenant_id == user.tenant_id, TenantIntegration.provider == p)
            .first()
        )
        cfg = decrypt_dict(row.config_encrypted) if row else {}
        if p == "gemini":
            key = str(cfg.get("api_key", "")).strip() or (settings.GEMINI_API_KEY if user.tenant_id == 1 else "")
            if not key:
                return {"ok": False, "detail": "No hay clave Gemini configurada (usando motor determinístico gratis)."}
            prev = settings.GEMINI_API_KEY
            settings.GEMINI_API_KEY = key
            try:
                res = await test_llm_connection()
                return {"ok": bool(res.get("ok")), "detail": res.get("reply") or res.get("error") or "OK"}
            finally:
                settings.GEMINI_API_KEY = prev
        if p == "telegram":
            tok = str(cfg.get("bot_token", "")).strip() or (settings.TELEGRAM_BOT_TOKEN if user.tenant_id == 1 else "")
            if not tok:
                return {"ok": False, "detail": "Falta Bot Token de Telegram."}
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    r = await client.get(f"https://api.telegram.org/bot{tok}/getMe")
                    data = r.json()
                    if data.get("ok"):
                        return {"ok": True, "detail": f"Bot @{data['result'].get('username')} conectado"}
                    return {"ok": False, "detail": data.get("description", "Token inválido")}
            except Exception as exc:
                return {"ok": False, "detail": str(exc)}
        if p == "whatsapp":
            mode = str(cfg.get("mode", "qr")).lower()
            if mode == "meta_cloud":
                ok = bool(cfg.get("phone_number_id") and cfg.get("access_token"))
                return {"ok": ok, "detail": "Credenciales Meta Cloud cargadas" if ok else "Falta Phone Number ID o Access Token"}
            return {"ok": True, "detail": "Modo WhatsApp QR activo"}
        return {"ok": bool(cfg), "detail": "Configurado" if cfg else "Sin configurar"}

    # ------------------------------------------------------------------
    # Borrado libre puntual y masivo + Exportación ZIP
    # ------------------------------------------------------------------
    @router.delete("/api/admin/bookings/{booking_id}")
    def delete_booking(booking_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        b = db.query(Booking).filter(Booking.id == booking_id, Booking.tenant_id == user.tenant_id).first()
        if not b:
            raise HTTPException(status_code=404, detail="Reserva no encontrada")
        db.delete(b)
        db.commit()
        return {"ok": True, "deleted_id": booking_id}

    @router.delete("/api/admin/customers/{customer_id}")
    def delete_customer(customer_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        c = db.query(Customer).filter(Customer.id == customer_id, Customer.tenant_id == user.tenant_id).first()
        if not c:
            raise HTTPException(status_code=404, detail="Cliente no encontrado")
        db.delete(c)
        db.commit()
        return {"ok": True, "deleted_id": customer_id}

    @router.delete("/api/admin/messages/{message_id}")
    def delete_message(message_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        m = (
            db.query(Message)
            .join(Customer, Message.customer_id == Customer.id)
            .filter(Message.id == message_id, Customer.tenant_id == user.tenant_id)
            .first()
        )
        if not m:
            raise HTTPException(status_code=404, detail="Mensaje no encontrado")
        db.delete(m)
        db.commit()
        return {"ok": True, "deleted_id": message_id}

    @router.delete("/api/admin/pricing/{rule_id}")
    def delete_pricing_rule(rule_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        r = db.query(PricingRule).filter(PricingRule.id == rule_id, PricingRule.tenant_id == user.tenant_id).first()
        if not r:
            raise HTTPException(status_code=404, detail="Tarifa no encontrada")
        db.delete(r)
        db.commit()
        return {"ok": True, "deleted_id": rule_id}

    @router.get("/api/admin/data/export")
    def export_tenant_data(db: Session = Depends(get_db), user: User = Depends(require_admin)):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            def _write_csv(name: str, headers: list[str], rows: list[list[Any]]):
                sio = io.StringIO()
                w = csv.writer(sio)
                w.writerow(headers)
                for r in rows:
                    w.writerow(r)
                zf.writestr(name, sio.getvalue().encode("utf-8"))

            bks = db.query(Booking).filter(Booking.tenant_id == user.tenant_id).all()
            _write_csv(
                "bookings.csv",
                ["id", "customer_id", "status", "pickup", "destination", "datetime", "passengers", "price", "created_at"],
                [[b.id, b.customer_id, b.status, b.pickup_address, b.destination, b.pickup_datetime, b.passengers, b.estimated_price, b.created_at] for b in bks],
            )
            custs = db.query(Customer).filter(Customer.tenant_id == user.tenant_id).all()
            _write_csv(
                "customers.csv",
                ["id", "name", "phone", "channel", "language", "ai_paused", "created_at"],
                [[c.id, c.name, c.phone, c.channel, c.language, c.ai_paused, c.created_at] for c in custs],
            )
            drvs = db.query(Driver).filter(Driver.tenant_id == user.tenant_id).all()
            _write_csv(
                "drivers.csv",
                ["id", "name", "phone", "vehicle_type", "vehicle_model", "license_plate", "active"],
                [[d.id, d.name, d.phone, d.vehicle_type, d.vehicle_model, d.license_plate, d.active] for d in drvs],
            )
        return Response(
            content=buf.getvalue(),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="moveflow_export_t{user.tenant_id}.zip"'},
        )

    @router.post("/api/admin/data/purge")
    def purge_tenant_data(payload: PurgeRequest, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
        if not tenant:
            raise HTTPException(status_code=404, detail="Empresa no encontrada")
        if payload.scope == "all_activity":
            if payload.confirm_name.strip().lower() != tenant.name.strip().lower():
                raise HTTPException(status_code=400, detail="Escribí el nombre exacto de la empresa para confirmar el vaciado")
            deleted_bookings = db.query(Booking).filter(Booking.tenant_id == user.tenant_id).delete()
            cust_ids = [c.id for c in db.query(Customer.id).filter(Customer.tenant_id == user.tenant_id).all()]
            deleted_msgs = db.query(Message).filter(Message.customer_id.in_(cust_ids)).delete(synchronize_session=False) if cust_ids else 0
            deleted_custs = db.query(Customer).filter(Customer.tenant_id == user.tenant_id).delete()
            db.commit()
            return {"ok": True, "deleted_bookings": deleted_bookings, "deleted_customers": deleted_custs, "deleted_messages": deleted_msgs}

        if payload.scope == "older_than_days":
            days = max(1, min(3650, int(payload.days or 30)))
            cutoff = datetime.now(timezone.utc) - timedelta(days=days)
            deleted_bookings = (
                db.query(Booking)
                .filter(Booking.tenant_id == user.tenant_id, Booking.created_at < cutoff)
                .delete()
            )
            cust_ids = [c.id for c in db.query(Customer.id).filter(Customer.tenant_id == user.tenant_id).all()]
            deleted_msgs = (
                db.query(Message)
                .filter(Message.customer_id.in_(cust_ids), Message.created_at < cutoff)
                .delete(synchronize_session=False)
                if cust_ids
                else 0
            )
            db.commit()
            return {"ok": True, "days": days, "deleted_bookings": deleted_bookings, "deleted_messages": deleted_msgs}

        raise HTTPException(status_code=400, detail="Alcance inválido (usá 'older_than_days' o 'all_activity')")

    @router.delete("/api/admin/tenant")
    def delete_own_tenant(payload: DeleteTenantRequest, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        if user.tenant_id == 1:
            raise HTTPException(status_code=400, detail="La empresa principal del servidor no puede eliminarse desde aquí")
        tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
        if not tenant:
            raise HTTPException(status_code=404, detail="Empresa no encontrada")
        if payload.confirm_name.strip().lower() != tenant.name.strip().lower():
            raise HTTPException(status_code=400, detail="El nombre de confirmación no coincide")
        db.delete(tenant)
        db.commit()
        return {"ok": True, "deleted_tenant_id": user.tenant_id}

    # ------------------------------------------------------------------
    # CRM Comercial: Directorio, Ficha Editable, Historial y Métricas
    # ------------------------------------------------------------------
    def _serialize_crm_customer(c: Customer, bookings: list[Booking], currency: str = "ARS") -> dict[str, Any]:
        confirmed = [b for b in bookings if b.status in {"confirmada", "en_curso", "finalizada"}]
        total_spent = sum(float(b.estimated_price or 0.0) for b in confirmed)
        ratings = [int(b.rating) for b in bookings if b.rating is not None]
        avg_rating = round(sum(ratings) / len(ratings), 1) if ratings else None
        last_trip = max((b.created_at for b in bookings if b.created_at), default=None)
        return {
            "id": c.id,
            "name": c.name or (f"+{c.phone}" if c.phone else f"Visitante {c.session_id[:6]}"),
            "phone": c.phone,
            "email": getattr(c, "email", None) or "",
            "company": getattr(c, "company", None) or "",
            "tags": _parse_tags(getattr(c, "tags", "")),
            "notes": getattr(c, "notes", None) or "",
            "channel": c.channel,
            "ai_paused": c.ai_paused,
            "wa_me_url": build_wa_me_link(c.phone, "Hola! Te escribimos desde nuestra central.") if c.phone else None,
            "trips_count": len(bookings),
            "confirmed_trips": len(confirmed),
            "total_spent": total_spent,
            "formatted_spent": format_ars(total_spent, currency),
            "avg_rating": avg_rating,
            "last_trip_at": last_trip.isoformat() if last_trip else None,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }

    @router.get("/api/admin/crm/customers")
    def crm_list_customers(
        q: str = "",
        tag: str = "",
        db: Session = Depends(get_db),
        user: User = Depends(require_admin),
    ):
        tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
        currency = tenant.currency if tenant else "ARS"
        customers = db.query(Customer).filter(Customer.tenant_id == user.tenant_id).order_by(Customer.id.desc()).all()
        all_bookings = db.query(Booking).filter(Booking.tenant_id == user.tenant_id).all()
        by_cust: dict[int, list[Booking]] = {}
        for b in all_bookings:
            by_cust.setdefault(b.customer_id, []).append(b)

        q_low = q.strip().lower()
        tag_low = tag.strip().lower()
        out = []
        for c in customers:
            item = _serialize_crm_customer(c, by_cust.get(c.id, []), currency=currency)
            if q_low:
                hay = f"{item['name']} {item['phone'] or ''} {item['company']} {item['email']} {' '.join(item['tags'])}".lower()
                if q_low not in hay:
                    continue
            if tag_low and all(t.lower() != tag_low for t in item["tags"]):
                continue
            out.append(item)
        return {"customers": out}

    @router.get("/api/admin/crm/customers/{customer_id}")
    def crm_customer_detail(customer_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        c = db.query(Customer).filter(Customer.id == customer_id, Customer.tenant_id == user.tenant_id).first()
        if not c:
            raise HTTPException(status_code=404, detail="Cliente no encontrado")
        tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
        currency = tenant.currency if tenant else "ARS"
        bookings = (
            db.query(Booking)
            .filter(Booking.customer_id == c.id, Booking.tenant_id == user.tenant_id)
            .order_by(Booking.id.desc())
            .all()
        )
        profile = _serialize_crm_customer(c, bookings, currency=currency)
        trips = [
            {
                "id": b.id,
                "status": b.status,
                "pickup_address": b.pickup_address,
                "destination": b.destination,
                "pickup_datetime": b.pickup_datetime,
                "passengers": b.passengers or 1,
                "formatted_price": format_ars(b.estimated_price, b.currency),
                "rating": b.rating,
                "created_at": b.created_at.isoformat() if b.created_at else None,
            }
            for b in bookings
        ]
        return {"customer": profile, "bookings": trips}

    @router.put("/api/admin/crm/customers/{customer_id}")
    def crm_update_customer(
        customer_id: int,
        payload: CrmCustomerUpdate,
        db: Session = Depends(get_db),
        user: User = Depends(require_admin),
    ):
        c = db.query(Customer).filter(Customer.id == customer_id, Customer.tenant_id == user.tenant_id).first()
        if not c:
            raise HTTPException(status_code=404, detail="Cliente no encontrado")
        if payload.name is not None:
            c.name = payload.name.strip()[:120] or c.name
        if payload.phone is not None:
            norm = normalize_phone(payload.phone)
            c.phone = norm if norm else None
        if payload.email is not None:
            c.email = payload.email.strip()[:180]
        if payload.company is not None:
            c.company = payload.company.strip()[:140]
        if payload.tags is not None:
            cleaned = [t.strip()[:28] for t in payload.tags if t.strip()]
            c.tags = ",".join(dict.fromkeys(cleaned))[:255]
        if payload.notes is not None:
            c.notes = payload.notes.strip()[:2000]
        db.commit()
        db.refresh(c)
        tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
        bookings = db.query(Booking).filter(Booking.customer_id == c.id, Booking.tenant_id == user.tenant_id).all()
        return {"customer": _serialize_crm_customer(c, bookings, currency=tenant.currency if tenant else "ARS")}

    @router.get("/api/admin/crm/overview")
    def crm_overview(db: Session = Depends(get_db), user: User = Depends(require_admin)):
        tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
        currency = tenant.currency if tenant else "ARS"
        customers = db.query(Customer).filter(Customer.tenant_id == user.tenant_id).all()
        bookings = db.query(Booking).filter(Booking.tenant_id == user.tenant_id).order_by(Booking.id.desc()).all()
        cust_map = {c.id: c for c in customers}

        total_inquiries = len(bookings)
        confirmed = [b for b in bookings if b.status in {"confirmada", "en_curso", "finalizada"}]
        conversion = round((len(confirmed) / total_inquiries) * 100, 1) if total_inquiries > 0 else 0.0
        revenue = sum(float(b.estimated_price or 0.0) for b in confirmed)
        ratings = [int(b.rating) for b in bookings if b.rating is not None]
        avg_rating = round(sum(ratings) / len(ratings), 1) if ratings else None

        # Presupuestos enviados sin respuesta aún (seguimiento comercial)
        followups = []
        for b in bookings:
            if b.status == "presupuesto_enviado":
                c = cust_map.get(b.customer_id)
                followups.append(
                    {
                        "booking_id": b.id,
                        "customer_id": b.customer_id,
                        "customer_name": (c.name or c.phone or "Cliente") if c else "Cliente",
                        "destination": b.destination or "Destino a definir",
                        "formatted_price": format_ars(b.estimated_price, b.currency),
                        "wa_me_url": build_wa_me_link(
                            c.phone if c else None,
                            f"Hola! Te consultamos si pudiste ver el presupuesto del traslado #{b.id} ({b.destination or ''}).",
                        ),
                    }
                )

        # Top 5 clientes
        by_cust: dict[int, list[Booking]] = {}
        for b in bookings:
            by_cust.setdefault(b.customer_id, []).append(b)
        top_list = [_serialize_crm_customer(c, by_cust.get(c.id, []), currency=currency) for c in customers]
        top_list.sort(key=lambda x: (x["total_spent"], x["trips_count"]), reverse=True)

        return {
            "total_customers": len(customers),
            "total_inquiries": total_inquiries,
            "confirmed_trips": len(confirmed),
            "conversion_rate": conversion,
            "estimated_revenue": revenue,
            "formatted_revenue": format_ars(revenue, currency),
            "avg_rating": avg_rating,
            "pending_followups": followups[:10],
            "top_customers": top_list[:5],
        }

    # ------------------------------------------------------------------
    # Diagnóstico de infraestructura del VPS (para Ajustes -> Servidor)
    # ------------------------------------------------------------------
    @router.get("/api/admin/system/status")
    def system_status(db: Session = Depends(get_db), user: User = Depends(require_admin)):
        disk = shutil.disk_usage(str(settings.DATA_DIR))
        db_file = settings.DATA_DIR / "monit_tour.db"
        db_mb = round(db_file.stat().st_size / (1024 * 1024), 2) if db_file.exists() else 0.0
        tenants_count = db.query(Tenant).count()
        bookings_count = db.query(Booking).filter(Booking.tenant_id == user.tenant_id).count()
        customers_count = db.query(Customer).filter(Customer.tenant_id == user.tenant_id).count()
        return {
            "app": "MoveFlow",
            "version": "1.3.0",
            "public_url": settings.PUBLIC_URL,
            "disk_free_gb": round(disk.free / (1024 ** 3), 2),
            "disk_total_gb": round(disk.total / (1024 ** 3), 2),
            "db_size_mb": db_mb,
            "tenants_count": tenants_count,
            "tenant_bookings": bookings_count,
            "tenant_customers": customers_count,
        }

    # ------------------------------------------------------------------
    # Superadmin (control de cuentas MoveFlow)
    # ------------------------------------------------------------------
    @router.get("/api/superadmin/tenants")
    def superadmin_list_tenants(db: Session = Depends(get_db), user: User = Depends(require_admin)):
        if user.role != "superadmin":
            raise HTTPException(status_code=403, detail="Solo superadmin")
        return {"tenants": [serialize_tenant(t) for t in db.query(Tenant).order_by(Tenant.id.asc()).all()]}

    @router.put("/api/superadmin/tenants/{tenant_id}")
    def superadmin_update_tenant(
        tenant_id: int,
        payload: SuperadminTenantUpdate,
        db: Session = Depends(get_db),
        user: User = Depends(require_admin),
    ):
        if user.role != "superadmin":
            raise HTTPException(status_code=403, detail="Solo superadmin")
        if payload.plan_status not in {"trial", "active", "suspended"}:
            raise HTTPException(status_code=400, detail="Estado inválido")
        t = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not t:
            raise HTTPException(status_code=404, detail="Empresa no encontrada")
        t.plan_status = payload.plan_status
        db.commit()
        db.refresh(t)
        return serialize_tenant(t)

    return router
