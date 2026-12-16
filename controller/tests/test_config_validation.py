import pytest


def cfg(client, device, body):
    return client.put(f"/api/devices/{device['id']}/config", json=body)


def test_valid_config_bumps_version_and_marks_out_of_sync(client, device):
    r = cfg(client, device, {"ssid": "Corp-WiFi", "vlan_id": 20, "device_type": "switch"})
    assert r.status_code == 200
    body = r.json()
    assert body["desired_version"] == 1 and body["sync_status"] == "out_of_sync"


def test_identical_config_does_not_bump_version(client, device):
    cfg(client, device, {"ssid": "Corp"})
    r = cfg(client, device, {"ssid": "Corp"})
    assert r.json()["desired_version"] == 1


def test_mac_is_normalised(client, device):
    r = cfg(client, device, {"mac_address": "aa-bb-cc-dd-ee-ff"})
    assert r.json()["mac_address"] == "AA:BB:CC:DD:EE:FF"


@pytest.mark.parametrize("body", [
    {"vlan_id": 0}, {"vlan_id": 4095}, {"vlan_id": "abc"},
    {"mac_address": "not-a-mac"}, {"mac_address": "AA:BB:CC:DD:EE"},
    {"ssid": ""}, {"ssid": "x" * 33},
    {"device_type": "toaster"},
    {"unknown_field": 1},
    {},
])
def test_invalid_config_is_422(client, device, body):
    r = cfg(client, device, body)
    assert r.status_code == 422 and r.json()["error"] == "validation_error"


@pytest.mark.parametrize("ip", ["999.1.1.1", "abc", "172.28.0", ""])
def test_invalid_ip_on_onboarding_is_422(client, ip):
    r = client.post("/api/devices", json={"ip_address": ip, "device_id": "d1"})
    assert r.status_code == 422


def test_invalid_device_id_is_422(client):
    r = client.post("/api/devices", json={"ip_address": "172.28.0.11", "device_id": "bad id!"})
    assert r.status_code == 422
