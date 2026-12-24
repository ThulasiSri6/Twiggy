from contextlib import asynccontextmanager
import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.routing import Route
from starlette.staticfiles import StaticFiles

from app.api import router
from app.chat_api import router as chat_router
from app.commerce_api import router as commerce_router
from app.genie import ChatStore
from app.mcp.auth import AuthenticatedMCP
from app.mcp.server import lifespan as mcp_lifespan
from app.services.policy import CommerceError

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.chat_store = ChatStore()
    async with mcp_lifespan(app):
        yield


app = FastAPI(title="Twiggy Genie", version="0.5.0", lifespan=lifespan)
app.include_router(router)
app.include_router(commerce_router)
app.include_router(chat_router)


@app.exception_handler(CommerceError)
async def commerce_error(request: Request, exc: CommerceError) -> JSONResponse:
    status = 404 if exc.issue.code.endswith("_not_found") else 409
    return JSONResponse(status_code=status, content={"detail": exc.issue.model_dump(exclude_none=True)})


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # FastAPI's default 422 body can echo a password or even the entire signup body.
    errors = []
    for error in exc.errors():
        location = error["loc"]
        if error["type"] == "extra_forbidden":
            location = location[:-1]
        errors.append({"loc": location, "msg": error["msg"], "type": error["type"]})
    return JSONResponse(status_code=422, content={"detail": errors})


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    """Process liveness. Startup and probes never migrate or seed the database."""
    return {"status": "ok"}


app.router.routes.append(Route("/mcp", endpoint=AuthenticatedMCP()))

# Production can serve the built frontend from the same origin as the API.
# Mount last so API and MCP routes always take precedence.
if frontend_dir := os.getenv("FRONTEND_DIR"):
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
