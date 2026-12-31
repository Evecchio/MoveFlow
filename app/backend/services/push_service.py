from __future__ import annotations

import base64
import json
import logging
import threading
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import SessionLocal
from backend.models import PushSubscription

logger = logging.getLogger("monit_tour.push")

VAPID_FILE: Path = settings.DATA_DIR / "vapid_keys.json"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _ensure_vapid_keys() -> dict[str, str]:
    if VAPID_FILE.exists():
        try:
            data = json.loads(VAPID_FILE.read_text(encoding="utf-8"))
            if data.get("public_key") and data.get("private_key"):
                return data
        except Exception:
            pass

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    private_key = ec.generate_private_key(ec.SECP256R1())
    raw_priv = private_key.private_numbers().private_value.to_bytes(32, "big")
    private_b64 = _b64url(raw_priv)
    pub_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    public_key = _b64url(pub_bytes)
    payload = {
        "public_key": public_key,
        "private_key": private_b64,
        "subject": f"mailto:{settings.ADMIN_EMAIL}",
    }
    VAPID_FILE.parent.mkdir(parents=True, exist_ok=True)
    VAPID_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def get_vapid_public_key() -> str:
    return _ensure_vapid_keys()["public_key"]


def save_subscription(
    db: Session,
    endpoint: str,
    p256dh: str,
    auth: str,
    user_agent: str | None = None,
) -> PushSubscription:
    existing = db.query(PushSubscription).filter(PushSubscription.endpoint == endpoint).first()
    if existing:
        existing.p256dh = p256dh
        existing.auth = auth
        if user_agent:
            existing.user_agent = user_agent[:250]
        db.commit()
        db.refresh(existing)
        return existing
    sub = PushSubscription(
        endpoint=endpoint,
        p256dh=p256dh,
        auth=auth,
        user_agent=(user_agent or "")[:250] or None,
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return sub


def send_push_to_all(
    db: Session,
    title: str,
    body: str,
    url: str = "/",
    tag: str = "monit-tour",
) -> dict[str, Any]:
    subs = db.query(PushSubscription).all()
    if not subs:
        return {"sent": 0, "failed": 0, "total": 0}

    try:
        from pywebpush import WebPushException, webpush
    except ImportError:
        logger.warning("pywebpush no instalado; omitiendo envío Push.")
        return {"sent": 0, "failed": 0, "total": len(subs), "error": "pywebpush_missing"}

    keys = _ensure_vapid_keys()
    payload = json.dumps({"title": title, "body": body, "url": url, "tag": tag}, ensure_ascii=False)
    sent = 0
    failed = 0
    stale_ids: list[int] = []

    for sub in subs:
        try:
            webpush(
                subscription_info={
                    "endpoint": sub.endpoint,
                    "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
                },
                data=payload,
                vapid_private_key=keys["private_key"],
                vapid_claims={"sub": keys.get("subject", f"mailto:{settings.ADMIN_EMAIL}")},
                ttl=3600,
                timeout=5,
            )
            sent += 1
        except WebPushException as exc:
            failed += 1
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status in (404, 410):
                stale_ids.append(sub.id)
            else:
                logger.warning("Error Push (%s): %s", status, exc)
        except Exception as exc:
            failed += 1
            logger.warning("Error inesperado Push: %s", exc)

    if stale_ids:
        db.query(PushSubscription).filter(PushSubscription.id.in_(stale_ids)).delete(synchronize_session=False)
        db.commit()

    return {"sent": sent, "failed": failed, "total": len(subs)}


def fire_push_async(title: str, body: str, url: str = "/", tag: str = "monit-tour") -> None:
    """Envía Push en segundo plano sin bloquear jamás la respuesta HTTP."""
    def _worker():
        db = SessionLocal()
        try:
            send_push_to_all(db, title=title, body=body, url=url, tag=tag)
        except Exception as exc:
            logger.warning("Error en push background: %s", exc)
        finally:
            db.close()

    threading.Thread(target=_worker, daemon=True).start()
