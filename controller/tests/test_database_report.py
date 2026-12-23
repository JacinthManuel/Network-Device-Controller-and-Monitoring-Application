IP = "172.28.0.11"


def report(client):
    r = client.get("/api/database")
    assert r.status_code == 200
    return r.json()


def test_empty_system_still_describes_the_controller_database(client):
    body = report(client)
    assert body["summary"] == {"total": 0, "reachable": 0, "matched": 0, "mismatched": 0, "unreachable": 0}
    assert body["devices"] == []
    assert {"devices", "status_history"} <= {t["name"] for t in body["controller"]["tables"]}
    assert body["controller"]["size_bytes"] > 0 and body["controller"]["path"].endswith("test.db")


def test_both_databases_match_after_a_successful_push(client, device):
    client.put(f"/api/devices/{device['id']}/config", json={"ssid": "Corp", "vlan_id": 20})
    body = report(client)
    d = body["devices"][0]
    assert body["summary"]["matched"] == 1 and body["summary"]["mismatched"] == 0
    assert d["device_id"] == "device-001" and d["all_match"] is True
    assert d["controller_record"]["ssid"] == "Corp" and d["device"]["config"]["ssid"] == "Corp"
    tables = {t["name"]: t["rows"] for t in body["controller"]["tables"]}
    assert tables["devices"] == 1 and tables["status_history"] >= 3


def test_a_pending_push_shows_as_a_mismatch(client, device, fake_client):
    fake_client.down.add(IP)
    client.put(f"/api/devices/{device['id']}/config", json={"ssid": "Corp"})
    fake_client.down.clear()
    body = report(client)
    assert body["summary"]["mismatched"] == 1 and body["summary"]["matched"] == 0
    ssid = {c["field"]: c for c in body["devices"][0]["checks"]}["ssid"]
    assert ssid["controller"] == "Corp" and ssid["device"] is None and ssid["match"] is False


def test_an_unreachable_device_is_reported_not_failed(client, device, fake_client):
    fake_client.down.add(IP)
    body = report(client)
    d = body["devices"][0]
    assert body["summary"]["unreachable"] == 1 and body["summary"]["reachable"] == 0
    assert d["device_reachable"] is False and IP in d["device_error"] and d["checks"] == []


def test_each_device_is_checked_against_its_own_database(client, fake_client):
    for n in (11, 12, 13):
        client.post("/api/devices", json={"ip_address": f"172.28.0.{n}"})
    fake_client.down.add("172.28.0.13")
    body = report(client)
    assert body["summary"] == {"total": 3, "reachable": 2, "matched": 2, "mismatched": 0, "unreachable": 1}
    by_id = {d["device_id"]: d for d in body["devices"]}
    assert by_id["device-001"]["device"]["device_id"] == "device-001"
    assert by_id["device-002"]["device"]["device_id"] == "device-002"
    assert by_id["device-003"]["device_reachable"] is False


def test_a_freshly_onboarded_device_matches_before_any_configuration(client, device):
    body = report(client)
    d = body["devices"][0]
    assert body["summary"]["matched"] == 1 and d["all_match"] is True
    name = {c["field"]: c for c in d["checks"]}["name"]
    assert name["controller"] is None and name["device"] is None and name["match"] is True


def test_an_explicit_name_is_compared_once_configured(client, device, fake_client):
    fake_client.down.add(IP)
    client.put(f"/api/devices/{device['id']}/config", json={"name": "AP-Lobby"})
    fake_client.down.clear()
    body = report(client)
    name = {c["field"]: c for c in body["devices"][0]["checks"]}["name"]
    assert name["controller"] == "AP-Lobby" and name["device"] is None and name["match"] is False
