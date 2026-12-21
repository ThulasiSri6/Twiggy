from fastapi import FastAPI

app = FastAPI(title="Twiggy Genie", version="0.1.0")


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    """Process liveness. Startup and probes never migrate or seed the database."""
    return {"status": "ok"}
