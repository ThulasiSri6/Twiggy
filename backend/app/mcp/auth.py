"""Authenticate before any SDK handling, including discovery and notifications."""

from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import Message, Receive, Scope, Send

from app.config import database_url
from app.db import application_engine
from app.services.auth import authenticate


def _owner_id(header: str) -> int | None:
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer":
        return None
    with Session(application_engine(database_url())) as db:
        user = authenticate(db, token)
        return user.id if user else None


class AuthenticatedMCP:
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def no_store(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["cache-control"] = "no-store"
            await send(message)

        headers = Headers(scope=scope).getlist("authorization")
        try:
            owner_id = await run_in_threadpool(_owner_id, headers[0]) if len(headers) == 1 else None
        except Exception:
            response = JSONResponse({"detail": "Authentication unavailable"}, status_code=503)
            return await response(scope, receive, no_store)
        if owner_id is None:
            response = JSONResponse({"detail": "Valid bearer token required"}, status_code=401,
                                    headers={"WWW-Authenticate": "Bearer"})
            return await response(scope, receive, no_store)

        # Only an integer identity crosses into the SDK. Never share an ORM session between tasks.
        scope = dict(scope, state={**scope.get("state", {}), "owner_id": owner_id})
        scope["headers"] = [(k, v) for k, v in scope["headers"] if k.lower() != b"authorization"]
        await scope["app"].state.mcp_manager.handle_request(scope, receive, no_store)
