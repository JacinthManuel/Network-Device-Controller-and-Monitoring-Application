IP = "172.28.0.11"


def put_cfg(client, device, body):
    return client.put(f"/api/devices/{device['id']}/config", json=body)


def history(client, device):
    return [h["status"] for h in client.get(f"/api/devices/{device['id']}/history").json()]


def test_successful_push_marks_synced_and_updates_device(client, device, fake_client):
    r = put_cfg(client, device, {"ssid": "Corp", "vlan_id": 20})
    body = r.json()
    assert r.status_code == 200
    assert body["sync_status"] == "synced" and body["last_sync_error"] is None
    assert body["desired_version"] == 1 and body["applied_version"] == 1
    st = fake_client.state[IP]
    assert st["version"] == 1 and st["config"]["ssid"] == "Corp" and st["config"]["vlan_id"] == 20


def test_failed_push_keeps_desired_config_and_marks_out_of_sync(client, device, fake_client):
    fake_client.down.add(IP)
    r = put_cfg(client, device, {"ssid": "Corp"})
    body = r.json()
    assert r.status_code == 200
    assert body["ssid"] == "Corp"                      # desired config retained
    assert body["sync_status"] == "out_of_sync"
    assert body["desired_version"] == 1 and body["applied_version"] == 0
    assert IP in body["last_sync_error"]
    assert fake_client.state[IP]["version"] == 0       # device untouched
    # one failed push is not enough to call the device offline (the monitor decides that)
    assert client.get(f"/api/devices/{device['id']}").json()["health"] == "online"


def test_failed_push_is_recorded_in_history(client, device, fake_client):
    fake_client.down.add(IP)
    put_cfg(client, device, {"ssid": "Corp"})
    assert history(client, device)[0] == "sync_failed"


def test_same_values_retry_the_push_without_bumping_version(client, device, fake_client):
    fake_client.down.add(IP)
    put_cfg(client, device, {"ssid": "Corp"})
    fake_client.down.clear()
    body = put_cfg(client, device, {"ssid": "Corp"}).json()
    assert body["sync_status"] == "synced"
    assert body["desired_version"] == 1 and body["applied_version"] == 1
    assert body["last_sync_error"] is None
    assert fake_client.state[IP]["config"]["ssid"] == "Corp"


def test_no_push_when_nothing_changed_and_already_synced(client, device, fake_client):
    put_cfg(client, device, {"ssid": "Corp"})
    pushes = len(fake_client.apply_calls)
    put_cfg(client, device, {"ssid": "Corp"})
    assert len(fake_client.apply_calls) == pushes


def test_each_change_increments_versions(client, device):
    put_cfg(client, device, {"ssid": "A"})
    body = put_cfg(client, device, {"ssid": "B"}).json()
    assert body["desired_version"] == 2 and body["applied_version"] == 2


def test_device_endpoint_update_also_pushes(client, device, fake_client):
    r = client.put(f"/api/devices/{device['id']}", json={"location": "Floor 2"})
    assert r.json()["sync_status"] == "synced"
    assert fake_client.state[IP]["config"]["location"] == "Floor 2"


def test_get_config_returns_live_device_copy_when_reachable(client, device):
    put_cfg(client, device, {"ssid": "Corp"})
    body = client.get(f"/api/devices/{device['id']}/config").json()
    assert body["source"] == "device"
    assert body["live"]["ssid"] == "Corp" and body["live"]["version"] == 1


def test_get_config_falls_back_to_controller_copy_when_unreachable(client, device, fake_client):
    put_cfg(client, device, {"ssid": "Corp"})
    fake_client.down.add(IP)
    body = client.get(f"/api/devices/{device['id']}/config").json()
    assert body["source"] == "controller" and body["live"] is None
    assert body["ssid"] == "Corp"


def test_stale_device_version_is_reconciled(client, device, fake_client):
    fake_client.state[IP]["version"] = 5               # device is ahead of the controller
    body = put_cfg(client, device, {"ssid": "Corp"}).json()
    assert body["sync_status"] == "synced"
    assert body["desired_version"] == 6 and body["applied_version"] == 6
    assert "version_reconciled" in history(client, device)


def test_onboarding_adopts_an_existing_device_config(client, fake_client):
    fake_client.state["172.28.0.12"] = {"version": 3, "updated_at": "x",
                                        "config": {"ssid": "Old", "vlan_id": 30}}
    body = client.post("/api/devices", json={"ip_address": "172.28.0.12"}).json()
    assert body["ssid"] == "Old" and body["vlan_id"] == 30
    assert body["desired_version"] == 3 and body["applied_version"] == 3
    assert body["sync_status"] == "synced"


def test_onboarding_with_config_pushes_immediately(client, fake_client):
    body = client.post("/api/devices", json={"ip_address": "172.28.0.13", "ssid": "Lab"}).json()
    assert body["sync_status"] == "synced" and body["ssid"] == "Lab"
    assert fake_client.state["172.28.0.13"]["config"]["ssid"] == "Lab"


def test_sync_endpoint_retries_a_failed_push(client, device, fake_client):
    fake_client.down.add(IP)
    put_cfg(client, device, {"ssid": "Corp"})
    fake_client.down.clear()
    r = client.post(f"/api/devices/{device['id']}/sync")
    body = r.json()
    assert r.status_code == 200 and body["sync_status"] == "synced"
    assert body["applied_version"] == body["desired_version"] == 1
    assert fake_client.state[IP]["config"]["ssid"] == "Corp"


def test_sync_endpoint_reports_out_of_sync_while_device_is_down(client, device, fake_client):
    fake_client.down.add(IP)
    put_cfg(client, device, {"ssid": "Corp"})
    r = client.post(f"/api/devices/{device['id']}/sync")
    assert r.status_code == 200
    assert r.json()["sync_status"] == "out_of_sync" and r.json()["last_sync_error"]


def test_sync_unknown_device_is_404(client):
    assert client.post("/api/devices/999/sync").status_code == 404


def test_cleared_field_is_sent_as_null_and_pushed(client, device, fake_client):
    put_cfg(client, device, {"location": "Floor 1"})
    body = put_cfg(client, device, {"location": None}).json()
    assert body["location"] is None and body["sync_status"] == "synced"
    assert fake_client.state[IP]["config"]["location"] is None
