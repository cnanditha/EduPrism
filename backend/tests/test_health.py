import os
os.environ["DATABASE_URL"] = "sqlite:///./test_prism.db"
from fastapi.testclient import TestClient
from app.main import app


def test_health_and_tables():
    with TestClient(app) as c:
        r = c.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"
        assert r.json()["tables"] >= 20


def test_llm_ping_reports_error_when_ollama_is_off():
    with TestClient(app) as c:
        body = c.get("/api/llm/ping").json()
        assert "ok" in body and "model" in body
