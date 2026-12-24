import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
DATASET_DIR = ROOT_DIR / "Dataset twiggy_genie_v1"

load_dotenv(ROOT_DIR / ".env")

SESSION_TTL_MINUTES = int(os.getenv("SESSION_TTL_MINUTES", "1440"))
if not 1 <= SESSION_TTL_MINUTES <= 43_200:
    raise ValueError("SESSION_TTL_MINUTES must be between 1 and 43200")


def _positive(name: str, default: int, maximum: int) -> int:
    value = int(os.getenv(name, str(default)))
    if not 1 <= value <= maximum:
        raise ValueError(f"{name} must be between 1 and {maximum}")
    return value


DEFAULT_BUDGET_INR = _positive("DEFAULT_BUDGET_INR", 3000, 2_147_483_647)
DELIVERY_SPEED_KMPH = _positive("DELIVERY_SPEED_KMPH", 25, 200)
CONFIRMATION_TTL_SECONDS = _positive("CONFIRMATION_TTL_SECONDS", 300, 3600)
ORDER_STAGE_SECONDS = _positive("ORDER_STAGE_SECONDS", 30, 86400)


def _allowlist(name: str, default: str) -> list[str]:
    return [part.strip() for part in os.getenv(name, default).split(",") if part.strip()]


MCP_ALLOWED_HOSTS = _allowlist(
    "MCP_ALLOWED_HOSTS", "localhost,localhost:*,127.0.0.1,127.0.0.1:*,[::1],[::1]:*"
)
MCP_ALLOWED_ORIGINS = _allowlist(
    "MCP_ALLOWED_ORIGINS", "http://localhost:*,http://127.0.0.1:*,http://[::1]:*"
)

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "").strip() or "openai/gpt-oss-120b"
GROQ_RATE_LIMIT_RETRIES = 0
GENIE_MCP_URL = os.getenv("GENIE_MCP_URL", "http://127.0.0.1:8000/mcp")


def database_url() -> str:
    default = f"sqlite:///{(BACKEND_DIR / 'twiggy.db').as_posix()}"
    return os.getenv("DATABASE_URL", default)
