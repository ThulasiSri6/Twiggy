import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
DATASET_DIR = ROOT_DIR / "Dataset twiggy_genie_v1"

load_dotenv(ROOT_DIR / ".env")


def database_url() -> str:
    default = f"sqlite:///{(BACKEND_DIR / 'twiggy.db').as_posix()}"
    return os.getenv("DATABASE_URL", default)
