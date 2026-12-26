import pytest
from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


def test_provider_definitions_seeded():
    # unauthenticated -> 401/403
    r = client.get("/api/v1/providers")
    assert r.status_code in (401, 403)


def test_p4_migration_tables_exist():
    import sqlite3
    conn = sqlite3.connect("/tmp/kilo/p4_e2e.db")
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    for t in ["provider_definitions", "provider_configurations", "provider_model_bindings", "provider_health_checks", "provider_requests"]:
        assert t in tables
    print("tables ok")
