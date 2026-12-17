import pytest
from fastapi.testclient import TestClient

from app.errors import DeviceUnreachableError
from app.grpc_client import ApplyResult, DeviceInfo, EchoResult

CONFIG_FIELDS = ("name", "mac_address", "ssid", "vlan_id", "location", "device_type")


class FakeDeviceClient:
    """Stands in for the real gRPC client.

    .11-.15 are devices 001-005. Each IP keeps a version and a config, and follows the same rules
    as the real device: newer version applied, same version a no-op, older version rejected.
    Put an IP in `down` to simulate an unreachable device.
    """

    def __init__(self):
        self.devices = {f"172.28.0.{10 + n}": f"device-00{n}" for n in range(1, 6)}
        self.state = {}
        self.down = set()
        self.calls = []
        self.apply_calls = []
        self.echo_calls = []
        self.echo_identity = {}   # ip -> identity to answer with (simulates a wrong device)

    def _state(self, ip):
        return self.state.setdefault(ip, {"version": 0, "config": {}, "updated_at": None})

    def _check(self, ip):
        if ip in self.down or ip not in self.devices:
            raise DeviceUnreachableError(f"Cannot reach a device at {ip}:50051")

    def get_device_info(self, ip):
        self.calls.append(ip)
        self._check(ip)
        device_id = self.devices[ip]
        return DeviceInfo(device_id=device_id, model="SimAP-100", firmware_version="1.0.0",
                          hostname=f"host-{device_id}", uptime_seconds=5,
                          config_version=self._state(ip)["version"])

    def apply_configuration(self, ip, cfg, version):
        self.apply_calls.append((ip, dict(cfg), version))
        self._check(ip)
        st = self._state(ip)
        if version < st["version"]:
            return ApplyResult(False, st["version"], "Rejected: stale configuration version", "")
        if version == st["version"]:
            return ApplyResult(True, version, "Already running this version", st["updated_at"] or "")
        st.update(version=version, config=dict(cfg), updated_at="2026-01-01T00:00:00+00:00")
        return ApplyResult(True, version, "Configuration applied", st["updated_at"])

    def get_configuration(self, ip):
        self._check(ip)
        st = self._state(ip)
        out = {k: st["config"].get(k) for k in CONFIG_FIELDS}
        out.update(version=st["version"], updated_at=st["updated_at"])
        return out


    def echo(self, ip, message="ping"):
        self.echo_calls.append(ip)
        self._check(ip)
        return EchoResult(device_id=self.echo_identity.get(ip, self.devices[ip]),
                          message=message, received_at_ms=1)


@pytest.fixture
def fake_client():
    return FakeDeviceClient()


@pytest.fixture
def client(tmp_path, monkeypatch, fake_client):
    """Each test gets an empty SQLite file and the fake gRPC client."""
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("MONITOR_ENABLED", "false")   # tests drive checks by hand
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
