def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok"}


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
    assert [r["status"] for r in rows] == ["synced", "config_changed", "online", "registered"]


def test_summary_counts(client, device, fake_client):
    fake_client.down.add("172.28.0.11")
    client.put(f"/api/devices/{device['id']}/config", json={"ssid": "Corp"})
    s = client.get("/api/summary").json()
    assert s["total"] == 1 and s["online"] == 1 and s["unknown"] == 0
    assert s["out_of_sync"] == 1 and s["synced"] == 0
