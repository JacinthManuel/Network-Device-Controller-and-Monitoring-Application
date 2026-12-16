def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok"}


def test_onboard_returns_201_and_defaults(client):
    r = client.post("/api/devices", json={"ip_address": "172.28.0.11", "device_id": "d1"})
    assert r.status_code == 201
    body = r.json()
    assert body["health"] == "unknown" and body["sync_status"] == "synced"
    assert body["desired_version"] == 0


def test_duplicate_ip_is_409(client, device):
    r = client.post("/api/devices", json={"ip_address": "172.28.0.11", "device_id": "other"})
    assert r.status_code == 409 and r.json()["error"] == "conflict"


def test_duplicate_device_id_is_409(client, device):
    r = client.post("/api/devices", json={"ip_address": "172.28.0.12", "device_id": "device-001"})
    assert r.status_code == 409


def test_list_and_get(client, device):
    assert len(client.get("/api/devices").json()) == 1
    assert client.get(f"/api/devices/{device['id']}").json()["device_id"] == "device-001"


def test_get_unknown_is_404(client):
    r = client.get("/api/devices/999")
    assert r.status_code == 404 and r.json()["error"] == "not_found"


def test_update_name_and_location(client, device):
    r = client.put(f"/api/devices/{device['id']}", json={"name": "AP-Lobby", "location": "L1"})
    assert r.status_code == 200
    assert r.json()["name"] == "AP-Lobby" and r.json()["desired_version"] == 1


def test_ip_change_rejected_but_same_ip_allowed(client, device):
    url = f"/api/devices/{device['id']}"
    assert client.put(url, json={"ip_address": "172.28.0.99"}).status_code == 400
    assert client.put(url, json={"ip_address": "172.28.0.11", "name": "X"}).status_code == 200


def test_delete_then_404(client, device):
    url = f"/api/devices/{device['id']}"
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404
    assert client.delete(url).status_code == 404


def test_history_is_newest_first(client, device):
    client.put(f"/api/devices/{device['id']}/config", json={"ssid": "Corp"})
    rows = client.get(f"/api/devices/{device['id']}/history").json()
    assert [r["status"] for r in rows] == ["config_changed", "registered"]


def test_summary_counts(client, device):
    client.put(f"/api/devices/{device['id']}/config", json={"ssid": "Corp"})
    s = client.get("/api/summary").json()
    assert s["total"] == 1 and s["unknown"] == 1 and s["out_of_sync"] == 1
