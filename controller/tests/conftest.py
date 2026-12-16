import pytest
from fastapi.testclient import TestClient

from app.errors import DeviceUnreachableError
from app.grpc_client import DeviceInfo


class FakeDeviceClient:
    """Stands in for the real gRPC client: .11-.15 are devices 001-005, anything else is dead."""

    def __init__(self):
        self.devices = {f"172.28.0.{10 + n}": f"device-00{n}" for n in range(1, 6)}
        self.config_version = 0
        self.calls = []

    def get_device_info(self, ip):
        self.calls.append(ip)
        device_id = self.devices.get(ip)
        if device_id is None:
            raise DeviceUnreachableError(f"Cannot reach a device at {ip}:50051")
        return DeviceInfo(device_id=device_id, model="SimAP-100", firmware_version="1.0.0",
                          hostname=f"host-{device_id}", uptime_seconds=5,
                          config_version=self.config_version)


@pytest.fixture
def fake_client():
    return FakeDeviceClient()


@pytest.fixture
def client(tmp_path, monkeypatch, fake_client):
    """Each test gets an empty SQLite file and the fake gRPC client."""
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    from app.dependencies import get_device_client
    from app.main import app
    app.dependency_overrides[get_device_client] = lambda: fake_client
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def device(client):
    r = client.post("/api/devices", json={"ip_address": "172.28.0.11"})
    assert r.status_code == 201
    return r.json()
