from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import AgentMessage, AgentPendingAction, AgentThread, User
from backend.services.agent_copilot import (
    _propose_write_action,
    execute_confirmed_action,
    run_agent_turn,
)
from backend.services.ai_orchestrator import (
    get_or_create_bot_config,
    resolve_tenant_gemini_config,
    simulate_bot_style,
)


class CreateThreadRequest(BaseModel):
    title: str = "Nueva charla"


class AgentChatRequest(BaseModel):
    message: str


class BotStyleUpdateRequest(BaseModel):
    style_instructions: str
    concise_after_greeting: bool = True


class BotStyleSimulateRequest(BaseModel):
    style_instructions: str
    concise_after_greeting: bool = True


class ProposeActionRequest(BaseModel):
    tool_name: str
    args: dict[str, Any] = {}


def _serialize_action(a: AgentPendingAction | None) -> dict[str, Any] | None:
    if not a:
        return None
    try:
        preview = json.loads(a.preview_json) if a.preview_json else None
    except Exception:
        preview = None
    try:
        result = json.loads(a.result_json) if a.result_json else None
    except Exception:
        result = None
    return {
        "id": a.id,
        "tool_name": a.tool_name,
        "risk_level": a.risk_level,
        "summary": a.summary,
        "preview": preview,
        "status": a.status,
        "result": result,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


def _serialize_message(db: Session, m: AgentMessage) -> dict[str, Any]:
    try:
        tools = json.loads(m.tool_calls_json) if m.tool_calls_json else []
    except Exception:
        tools = []
    try:
        ui_action = json.loads(m.ui_action_json) if m.ui_action_json else None
    except Exception:
        ui_action = None
    pa = None
    if m.pending_action_id:
        pa = db.query(AgentPendingAction).filter(AgentPendingAction.id == m.pending_action_id).first()
    return {
        "id": m.id,
        "thread_id": m.thread_id,
        "role": m.role,
        "content": m.content,
        "tools_used": tools,
        "pending_action": _serialize_action(pa),
        "ui_action": ui_action,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


def build_agent_router(require_admin, broadcast_admin_fn=None):
    router = APIRouter()

    @router.get("/api/admin/agent/threads")
    def list_threads(db: Session = Depends(get_db), user: User = Depends(require_admin)):
        tid = int(user.tenant_id)
        rows = (
            db.query(AgentThread)
            .filter(AgentThread.tenant_id == tid, AgentThread.user_id == user.id)
            .order_by(AgentThread.updated_at.desc(), AgentThread.id.desc())
            .limit(30)
            .all()
        )
        api_key, model = resolve_tenant_gemini_config(db, tid)
        return {
            "gemini_configured": bool(api_key),
            "gemini_model": model,
            "threads": [
                {
                    "id": t.id,
                    "title": t.title,
                    "created_at": t.created_at.isoformat() if t.created_at else None,
                    "updated_at": t.updated_at.isoformat() if t.updated_at else None,
                }
                for t in rows
            ],
        }

    @router.post("/api/admin/agent/threads")
    def create_thread(
        payload: CreateThreadRequest,
        db: Session = Depends(get_db),
        user: User = Depends(require_admin),
    ):
        t = AgentThread(
            tenant_id=int(user.tenant_id),
            user_id=user.id,
            title=(payload.title or "Nueva charla").strip()[:160],
        )
        db.add(t)
        db.commit()
        db.refresh(t)
        return {
            "id": t.id,
            "title": t.title,
            "created_at": t.created_at.isoformat() if t.created_at else None,
            "updated_at": t.updated_at.isoformat() if t.updated_at else None,
        }

    @router.delete("/api/admin/agent/threads/{thread_id}")
    def delete_thread(
        thread_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(require_admin),
    ):
        t = (
            db.query(AgentThread)
            .filter(
                AgentThread.id == thread_id,
                AgentThread.tenant_id == int(user.tenant_id),
                AgentThread.user_id == user.id,
            )
            .first()
        )
        if not t:
            raise HTTPException(status_code=404, detail="Conversación no encontrada")
        db.delete(t)
        db.commit()
        return {"ok": True}

    @router.get("/api/admin/agent/threads/{thread_id}/messages")
    def get_thread_messages(
        thread_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(require_admin),
    ):
        t = (
            db.query(AgentThread)
            .filter(
                AgentThread.id == thread_id,
                AgentThread.tenant_id == int(user.tenant_id),
                AgentThread.user_id == user.id,
            )
            .first()
        )
        if not t:
            raise HTTPException(status_code=404, detail="Conversación no encontrada")
        msgs = (
            db.query(AgentMessage)
            .filter(AgentMessage.thread_id == t.id, AgentMessage.tenant_id == int(user.tenant_id))
            .order_by(AgentMessage.id.asc())
            .all()
        )
        return {
            "thread": {"id": t.id, "title": t.title},
            "messages": [_serialize_message(db, m) for m in msgs],
        }

    @router.post("/api/admin/agent/threads/{thread_id}/chat")
    async def chat_in_thread(
        thread_id: int,
        payload: AgentChatRequest,
        db: Session = Depends(get_db),
        user: User = Depends(require_admin),
    ):
        text = (payload.message or "").strip()
        if not text:
            raise HTTPException(status_code=400, detail="Escribí un mensaje para el Asistente")
        t = (
            db.query(AgentThread)
            .filter(
                AgentThread.id == thread_id,
                AgentThread.tenant_id == int(user.tenant_id),
                AgentThread.user_id == user.id,
            )
            .first()
        )
        if not t:
            raise HTTPException(status_code=404, detail="Conversación no encontrada")

        turn = await run_agent_turn(db, user, t, text)
        return {
            "thread": {"id": t.id, "title": t.title},
            "message": _serialize_message(db, turn["message"]),
            "gemini_configured": turn["gemini_configured"],
        }

    @router.post("/api/admin/agent/threads/{thread_id}/propose")
    async def propose_action_direct(
        thread_id: int,
        payload: ProposeActionRequest,
        db: Session = Depends(get_db),
        user: User = Depends(require_admin),
    ):
        """Endpoint estructurado para proponer una acción pendiente verificable (útil para atajos y tests E2E)."""
        t = (
            db.query(AgentThread)
            .filter(
                AgentThread.id == thread_id,
                AgentThread.tenant_id == int(user.tenant_id),
                AgentThread.user_id == user.id,
            )
            .first()
        )
        if not t:
            raise HTTPException(status_code=404, detail="Conversación no encontrada")
        pa, info = await _propose_write_action(db, user, t.id, payload.tool_name, payload.args)
        if not pa:
            raise HTTPException(status_code=400, detail=info.get("error") or "No se pudo preparar la acción")
        return {"action": _serialize_action(pa)}

    @router.post("/api/admin/agent/actions/{action_id}/confirm")
    async def confirm_action(
        action_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(require_admin),
    ):
        action = (
            db.query(AgentPendingAction)
            .filter(
                AgentPendingAction.id == action_id,
                AgentPendingAction.tenant_id == int(user.tenant_id),
            )
            .first()
        )
        if not action:
            raise HTTPException(status_code=404, detail="Acción pendiente no encontrada")
        result = await execute_confirmed_action(db, user, action)
        if broadcast_admin_fn is not None and result.get("ok"):
            try:
                await broadcast_admin_fn(
                    {"type": "agent_action_confirmed", "tool": action.tool_name, "action_id": action.id},
                    tenant_id=int(user.tenant_id),
                )
            except Exception:
                pass
        return {"ok": bool(result.get("ok")), "detail": result.get("detail", ""), "action": _serialize_action(action)}

    @router.post("/api/admin/agent/actions/{action_id}/cancel")
    def cancel_action(
        action_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(require_admin),
    ):
        action = (
            db.query(AgentPendingAction)
            .filter(
                AgentPendingAction.id == action_id,
                AgentPendingAction.tenant_id == int(user.tenant_id),
            )
            .first()
        )
        if not action:
            raise HTTPException(status_code=404, detail="Acción pendiente no encontrada")
        if action.status == "pending":
            action.status = "cancelled"
            db.add(
                AgentMessage(
                    tenant_id=int(user.tenant_id),
                    thread_id=action.thread_id,
                    role="assistant",
                    content="Acción cancelada. No se aplicó ningún cambio.",
                )
            )
            db.commit()
        return {"ok": True, "action": _serialize_action(action)}

    # ------------------------------------------------------------------
    # Reglas de Estilo del Bot de Atención al Cliente (por empresa)
    # ------------------------------------------------------------------
    @router.get("/api/admin/bot-style")
    def get_bot_style_endpoint(db: Session = Depends(get_db), user: User = Depends(require_admin)):
        cfg = get_or_create_bot_config(db, int(user.tenant_id))
        db.commit()
        return {
            "style_instructions": cfg.style_instructions,
            "concise_after_greeting": cfg.concise_after_greeting,
            "version": cfg.version,
            "has_previous_version": bool(cfg.previous_instructions),
            "updated_at": cfg.updated_at.isoformat() if cfg.updated_at else None,
        }

    @router.put("/api/admin/bot-style")
    def update_bot_style_endpoint(
        payload: BotStyleUpdateRequest,
        db: Session = Depends(get_db),
        user: User = Depends(require_admin),
    ):
        cfg = get_or_create_bot_config(db, int(user.tenant_id))
        cfg.previous_instructions = cfg.style_instructions
        cfg.style_instructions = payload.style_instructions.strip()
        cfg.concise_after_greeting = bool(payload.concise_after_greeting)
        cfg.version = int(cfg.version or 1) + 1
        db.commit()
        db.refresh(cfg)
        return {
            "style_instructions": cfg.style_instructions,
            "concise_after_greeting": cfg.concise_after_greeting,
            "version": cfg.version,
            "has_previous_version": bool(cfg.previous_instructions),
            "updated_at": cfg.updated_at.isoformat() if cfg.updated_at else None,
        }

    @router.post("/api/admin/bot-style/simulate")
    async def simulate_bot_style_endpoint(
        payload: BotStyleSimulateRequest,
        db: Session = Depends(get_db),
        user: User = Depends(require_admin),
    ):
        return await simulate_bot_style(
            db,
            int(user.tenant_id),
            payload.style_instructions,
            concise_after_greeting=payload.concise_after_greeting,
        )

    return router
