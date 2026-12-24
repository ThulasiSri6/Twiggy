"""Check that the optional production frontend does not shadow API routes."""

import os
import subprocess
import sys
from pathlib import Path


def test_frontend_and_api_share_one_origin(tmp_path):
    (tmp_path / "index.html").write_text("deployment frontend", encoding="utf-8")
    env = os.environ.copy()
    env["FRONTEND_DIR"] = str(tmp_path)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    code = """
from fastapi.testclient import TestClient
from app.main import app
with TestClient(app) as client:
    assert client.get('/').text == 'deployment frontend'
    assert client.get('/api/health').json() == {'status': 'ok'}
    assert client.post('/mcp').status_code == 401
"""
    subprocess.run([sys.executable, "-c", code], env=env, check=True)
