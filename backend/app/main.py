from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api import router

app = FastAPI(title="Twiggy Genie", version="0.2.0")
app.include_router(router)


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
