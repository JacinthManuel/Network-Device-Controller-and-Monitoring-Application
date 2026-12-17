import pytest

from app.errors import DeviceTimeoutError, DeviceUnreachableError
from app.grpc_client import DeviceClient


def test_onboard_reads_identity_from_the_device(client):
    r = client.post("/api/devices", json={"ip_address": "172.28.0.12"})
    assert r.status_code == 201
    body = r.json()
    assert body["device_id"] == "device-002"
    assert body["name"] == "device-002"
    assert body["model"] == "SimAP-100" and body["firmware_version"] == "1.0.0"
    assert body["hostname"] == "host-device-002"
    assert body["health"] == "online" and body["last_seen_at"]
    assert body["sync_status"] == "synced" and body["desired_version"] == 0


def test_onboard_with_config_fields_is_pushed_immediately(client, fake_client):
    r = client.post("/api/devices", json={"ip_address": "172.28.0.11", "ssid": "Corp", "vlan_id": 10})
    body = r.json()
    assert r.status_code == 201
    assert body["ssid"] == "Corp" and body["sync_status"] == "synced"
    assert body["desired_version"] == 1 and body["applied_version"] == 1
    assert fake_client.state["172.28.0.11"]["config"]["ssid"] == "Corp"


def test_device_id_in_request_body_is_rejected(client):
    r = client.post("/api/devices", json={"ip_address": "172.28.0.11", "device_id": "fake"})
    assert r.status_code == 422


def test_duplicate_ip_is_409_without_calling_the_device(client, device, fake_client):
    calls_before = len(fake_client.calls)
    r = client.post("/api/devices", json={"ip_address": "172.28.0.11"})
    assert r.status_code == 409 and r.json()["error"] == "conflict"
    assert len(fake_client.calls) == calls_before


def test_duplicate_device_id_on_a_new_ip_is_409(client, device, fake_client):
    fake_client.devices["172.28.0.99"] = "device-001"
    r = client.post("/api/devices", json={"ip_address": "172.28.0.99"})
    assert r.status_code == 409 and "device-001" in r.json()["detail"]


def test_unreachable_device_fails_cleanly_and_saves_nothing(client):
    r = client.post("/api/devices", json={"ip_address": "172.28.0.50"})
    assert r.status_code == 502
    assert r.json()["error"] == "device_unreachable" and "172.28.0.50" in r.json()["detail"]
    assert client.get("/api/devices").json() == []


def test_device_timeout_maps_to_504(client, fake_client):
    def slow(ip):
        raise DeviceTimeoutError(f"Device at {ip} did not respond within 5 seconds")
    fake_client.get_device_info = slow
    r = client.post("/api/devices", json={"ip_address": "172.28.0.11"})
    assert r.status_code == 504 and r.json()["error"] == "device_timeout"


def test_onboard_records_history(client):
    pk = client.post("/api/devices", json={"ip_address": "172.28.0.13"}).json()["id"]
    statuses = [h["status"] for h in client.get(f"/api/devices/{pk}/history").json()]
    assert statuses == ["online", "registered"]


def test_five_devices_can_be_onboarded(client):
    for n in range(11, 16):
        assert client.post("/api/devices", json={"ip_address": f"172.28.0.{n}"}).status_code == 201
    assert client.get("/api/summary").json()["online"] == 5


def test_real_client_maps_a_closed_port_to_unreachable():
    # Nothing listens on this port, so the real gRPC client must raise our own error type.
    with pytest.raises(DeviceUnreachableError):
        DeviceClient(port=1, timeout_s=2).get_device_info("127.0.0.1")
