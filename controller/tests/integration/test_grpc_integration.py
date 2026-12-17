"""Integration tests: the real DeviceClient talks to a real gRPC server over TCP (no fakes)."""
import asyncio
import time
from concurrent import futures

import grpc
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.errors import DeviceTimeoutError, DeviceUnreachableError
from app.gen import device_pb2 as pb
from app.gen import device_pb2_grpc
from app.grpc_client import DeviceClient
from app.monitor import HealthMonitor

IP = "127.0.0.1"


class FakeDevice(device_pb2_grpc.DeviceServiceServicer):
    """A device implemented over the same .proto contract, keeping state in memory."""

    def __init__(self, device_id="device-live-1"):
        self.device_id = device_id
        self.version = 0
        self.config = {}
        self.delay = 0.0

    def GetDeviceInfo(self, request, context):
        time.sleep(self.delay)
        return pb.DeviceInfo(device_id=self.device_id, model="SimAP-100", firmware_version="1.0.0",
                             hostname="it-host", uptime_seconds=1, config_version=self.version)

    def ApplyConfiguration(self, request, context):
        time.sleep(self.delay)
        cfg = request.config
        if cfg.version < self.version:
            return pb.ApplyConfigurationResponse(
                success=False, applied_version=self.version, message="Rejected: stale configuration version")
        if cfg.version > self.version:
            self.config = {f: getattr(cfg, f) for f in
                           ("name", "mac_address", "ssid", "vlan_id", "location", "device_type")}
            self.version = cfg.version
            message = "Configuration applied"
        else:
            message = "Already running this version"
        return pb.ApplyConfigurationResponse(
            success=True, applied_version=self.version, message=message, applied_at="2026-01-01T00:00:00+00:00")

    def GetConfiguration(self, request, context):
        time.sleep(self.delay)
        c = self.config
        return pb.DeviceConfiguration(
            name=c.get("name", ""), mac_address=c.get("mac_address", ""), ssid=c.get("ssid", ""),
            vlan_id=c.get("vlan_id", 0), location=c.get("location", ""),
            device_type=c.get("device_type", ""), version=self.version)

    def Echo(self, request, context):
        time.sleep(self.delay)
        return pb.EchoResponse(message=request.message, device_id=self.device_id, received_at_ms=1)


class DeviceServer:
    def __init__(self, servicer):
        self.servicer = servicer
        self.server = None
        self.port = 0

    def start(self, port=0):
        self.server = grpc.server(futures.ThreadPoolExecutor(max_workers=4))
        device_pb2_grpc.add_DeviceServiceServicer_to_server(self.servicer, self.server)
        self.port = self.server.add_insecure_port(f"127.0.0.1:{port}")
        assert self.port, "could not bind the gRPC test server"
        self.server.start()

    def stop(self):
        if self.server:
            self.server.stop(0).wait(5)


@pytest.fixture
def live():
    d = DeviceServer(FakeDevice())
    d.start()
    yield d
    d.stop()


@pytest.fixture
def grpc_client(live):
    return DeviceClient(port=live.port, timeout_s=0.5)


@pytest.fixture
def api(tmp_path, monkeypatch, live):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "it.db"))
    monkeypatch.setenv("MONITOR_ENABLED", "false")
    from app.dependencies import get_device_client
    from app.main import app
    real = DeviceClient(port=live.port, timeout_s=0.5)
    app.dependency_overrides[get_device_client] = lambda: real
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------- the gRPC client on the wire

def test_get_device_info_over_the_wire(grpc_client):
    info = grpc_client.get_device_info(IP)
    assert info.device_id == "device-live-1" and info.model == "SimAP-100" and info.config_version == 0


def test_echo_roundtrip(grpc_client):
    r = grpc_client.echo(IP, "hello")
    assert r.message == "hello" and r.device_id == "device-live-1"


def test_apply_then_get_configuration_roundtrip(grpc_client):
    cfg = {"name": "AP-1", "ssid": "Corp", "vlan_id": 20, "mac_address": "AA:BB:CC:DD:EE:FF",
           "location": None, "device_type": "access_point"}
    result = grpc_client.apply_configuration(IP, cfg, 1)
    assert result.success and result.applied_version == 1
    live = grpc_client.get_configuration(IP)
    assert (live["ssid"], live["vlan_id"], live["version"]) == ("Corp", 20, 1)
    assert live["location"] is None          # proto3 empty string comes back as None


def test_stale_version_is_rejected_over_the_wire(grpc_client):
    grpc_client.apply_configuration(IP, {"ssid": "New"}, 3)
    result = grpc_client.apply_configuration(IP, {"ssid": "Old"}, 2)
    assert not result.success and result.applied_version == 3


def test_stopped_device_raises_unreachable(live, grpc_client):
    live.stop()
    with pytest.raises(DeviceUnreachableError):
        grpc_client.echo(IP)


def test_slow_device_raises_timeout(live, grpc_client):
    live.servicer.delay = 1.5
    with pytest.raises(DeviceTimeoutError):
        grpc_client.echo(IP)


# ---------------------------------------------------------------- controller + gRPC together

def test_onboarding_reads_the_identity_from_a_real_device(api):
    r = api.post("/api/devices", json={"ip_address": IP})
    assert r.status_code == 201
    body = r.json()
    assert body["device_id"] == "device-live-1" and body["health"] == "online"
    assert body["model"] == "SimAP-100" and body["hostname"] == "it-host"


def test_onboarding_a_slow_device_returns_504(api, live):
    live.servicer.delay = 1.5
    r = api.post("/api/devices", json={"ip_address": IP})
    assert r.status_code == 504 and r.json()["error"] == "device_timeout"
    assert api.get("/api/devices").json() == []


def test_onboarding_a_stopped_device_returns_502(api, live):
    live.stop()
    r = api.post("/api/devices", json={"ip_address": IP})
    assert r.status_code == 502 and r.json()["error"] == "device_unreachable"


def test_config_push_reaches_the_device(api, live):
    pk = api.post("/api/devices", json={"ip_address": IP}).json()["id"]
    r = api.put(f"/api/devices/{pk}/config", json={"ssid": "Corp", "vlan_id": 20})
    assert r.status_code == 200 and r.json()["sync_status"] == "synced"
    assert live.servicer.config["ssid"] == "Corp" and live.servicer.config["vlan_id"] == 20
    assert live.servicer.version == 1
    cfg = api.get(f"/api/devices/{pk}/config").json()
    assert cfg["source"] == "device" and cfg["live"]["ssid"] == "Corp"


def test_full_failure_and_recovery_cycle(api, live):
    """Onboard, push, device dies, config is edited, device returns, everything heals by itself."""
    port = live.port
    pk = api.post("/api/devices", json={"ip_address": IP}).json()["id"]
    api.put(f"/api/devices/{pk}/config", json={"ssid": "Corp"})

    live.stop()
    first = api.post(f"/api/devices/{pk}/health-check").json()
    assert first["health"] == "online" and first["consecutive_failures"] == 1
    second = api.post(f"/api/devices/{pk}/health-check").json()
    assert second["health"] == "offline"

    pending = api.put(f"/api/devices/{pk}/config", json={"ssid": "Corp-2"}).json()
    assert pending["sync_status"] == "out_of_sync" and pending["ssid"] == "Corp-2"

    live.start(port=port)                      # same address, same device state
    healed = api.post(f"/api/devices/{pk}/health-check").json()
    assert healed["health"] == "online" and healed["sync_status"] == "synced"
    assert healed["applied_version"] == healed["desired_version"] == 2
    assert live.servicer.config["ssid"] == "Corp-2"
    events = [h["status"] for h in api.get(f"/api/devices/{pk}/history").json()]
    assert {"offline", "online", "auto_resync", "sync_failed"} <= set(events)


def test_monitor_sweep_detects_a_stopped_device_over_real_grpc(api, live):
    port = live.port
    assert api.post("/api/devices", json={"ip_address": IP}).status_code == 201
    monitor = HealthMonitor(get_settings(), client=DeviceClient(port=port, timeout_s=0.5))
    asyncio.run(monitor.run_once())
    assert api.get("/api/devices").json()[0]["health"] == "online"
    live.stop()
    asyncio.run(monitor.run_once())
    asyncio.run(monitor.run_once())
    assert api.get("/api/devices").json()[0]["health"] == "offline"
    live.start(port=port)
    asyncio.run(monitor.run_once())
    assert api.get("/api/devices").json()[0]["health"] == "online"
