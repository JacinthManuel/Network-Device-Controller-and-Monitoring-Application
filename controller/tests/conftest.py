import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Each test gets a brand-new empty SQLite file."""
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture
def device(client):
    r = client.post("/api/devices", json={
        "ip_address": "172.28.0.11", "device_id": "device-001", "name": "AP-1"})
    assert r.status_code == 201
    return r.json()
