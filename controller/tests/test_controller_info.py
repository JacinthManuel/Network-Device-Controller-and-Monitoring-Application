def test_controller_info_describes_the_controller_itself(client, device):
    r = client.get("/api/controller")
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "WLAN Controller" and body["status"] == "ok"
    assert body["devices_managed"] == 1
    assert body["uptime_seconds"] >= 0 and body["started_at"]
    assert body["echo_interval_s"] == 60 and body["offline_after_failures"] == 2
    assert body["database_path"].endswith("test.db")


def test_controller_is_not_listed_as_a_device(client):
    assert client.get("/api/devices").json() == []
    assert client.get("/api/controller").status_code == 200
