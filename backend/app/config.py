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


def database_url() -> str:
    default = f"sqlite:///{(BACKEND_DIR / 'twiggy.db').as_posix()}"
    return os.getenv("DATABASE_URL", default)
