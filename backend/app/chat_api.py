"""Authenticated SSE for Genie messages and explicit checkout approvals."""

import json
from contextlib import aclosing
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app import config, genie
from app.api import bearer, current_user
from app.db import get_session
from app.genie_provider import ChatError

router = APIRouter(prefix="/api", tags=["genie"])


def chat_identity(
    request: Request,
    db: Annotated[Session, Depends(get_session, scope="function")],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> tuple[int, str, dict]:
    owner = current_user(request, db, credentials)
    assert credentials is not None  # Authentication already rejected missing credentials.
    profile = owner.profile
    if profile is None:
        raise HTTPException(409, "Account is incomplete")
    return owner.id, credentials.credentials, {
        "city": profile.city, "diet": profile.diet, "allergens": profile.allergens,
        "budget": profile.budget if profile.budget is not None else config.DEFAULT_BUDGET_INR,
    }


def event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def stream(store: genie.ChatStore, state: genie.Conversation, token: str, profile: dict, data: genie.ChatInput):
    if state.owner in store.active:
        yield event("error", {"code": "chat_busy", "message": "Wait for the current response to finish."})
        yield event("done", {})
        return
    store.active.add(state.owner)
    try:
        yield event("start", {"conversation_id": str(state.id)})
        if data.message and not config.GROQ_API_KEY:
            raise ChatError("provider_unconfigured", "Genie is unavailable because Groq is not configured.")
        if data.restrictions:
            state.remember(data.restrictions)
        async with genie.connect(token) as client:
            try:
                if data.approval:
                    events = genie.approve(client, store, state, data.approval, data.reply_language)
                else:
                    tools = genie.definitions((await client.list_tools()).tools)
                    message = data.message.replace(token, "[redacted]")
                    events = genie.converse(client, tools, store, state, profile, message, data.reply_language)
                async with aclosing(events):
                    async for name, payload in events:
                        yield event(name, payload)
            except ChatError as exc:
                if exc.telemetry is not None:
                    yield event("usage", exc.telemetry)
                yield event("error", {"code": exc.code, "message": str(exc)})
    except ChatError as exc:
        yield event("error", {"code": exc.code, "message": str(exc)})
    except Exception:
        yield event("error", {"code": "mcp_unavailable",
                              "message": "Genie could not complete the commerce request. Check the cart or order status before retrying."})
    finally:
        store.active.discard(state.owner)
    yield event("done", {})


@router.post("/chat", response_class=StreamingResponse)
async def chat(data: genie.ChatInput, request: Request, identity: Annotated[tuple[int, str, dict], Depends(chat_identity)]):
    owner_id, token, profile = identity
    store: genie.ChatStore = request.app.state.chat_store
    if data.conversation_id:
        state = store.find(owner_id, data.conversation_id)
        if state is None:
            raise HTTPException(404, "Conversation not found")
    else:
        try:
            state = store.create(owner_id)
        except ChatError as exc:
            raise HTTPException(503, str(exc)) from None
    return StreamingResponse(
        stream(store, state, token, profile, data), media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
