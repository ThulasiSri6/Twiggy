from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.routing import Route

from app.api import router
from app.commerce_api import router as commerce_router
from app.mcp.auth import AuthenticatedMCP
from app.mcp.server import lifespan
from app.services.policy import CommerceError

app = FastAPI(title="Twiggy Genie", version="0.4.0", lifespan=lifespan)
app.include_router(router)
app.include_router(commerce_router)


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
