import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session

from app.config import BACKEND_DIR, database_url
from app.db import make_engine
from scripts.seed import seed


@pytest.fixture
def migration_config(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    return Config(str(BACKEND_DIR / "alembic.ini"))


@pytest.fixture
def session(migration_config):
    command.upgrade(migration_config, "head")
    engine = make_engine(database_url())
    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()


@pytest.fixture
def catalog(session):
    seed(session)
    return session
