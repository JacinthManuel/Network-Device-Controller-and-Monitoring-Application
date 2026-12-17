import asyncio

from app.config import get_settings
from app.monitor import HealthMonitor

IP = "172.28.0.11"


def check(client, device):
    r = client.post(f"/api/devices/{device['id']}/health-check")
    assert r.status_code == 200
    return r.json()


def history(client, device):
    return client.get(f"/api/devices/{device['id']}/history").json()


def statuses(client, device):
    return [h["status"] for h in history(client, device)]


def test_successful_echo_keeps_device_online(client, device, fake_client):
    body = check(client, device)
    assert body["health"] == "online" and body["consecutive_failures"] == 0
    assert body["last_seen_at"] and fake_client.echo_calls == [IP]


def test_one_failed_echo_does_not_mark_offline(client, device, fake_client):
    fake_client.down.add(IP)
    body = check(client, device)
    assert body["health"] == "online" and body["consecutive_failures"] == 1
    assert "offline" not in statuses(client, device)


def test_two_consecutive_failures_mark_offline_and_record_history(client, device, fake_client):
    fake_client.down.add(IP)
    check(client, device)
    body = check(client, device)
    assert body["health"] == "offline" and body["consecutive_failures"] == 2
    newest = history(client, device)[0]
    assert newest["status"] == "offline" and "2 consecutive" in newest["detail"]
    summary = client.get("/api/summary").json()
    assert summary["offline"] == 1 and summary["online"] == 0


def test_further_failures_do_not_repeat_the_offline_history_entry(client, device, fake_client):
    fake_client.down.add(IP)
    for _ in range(3):
        body = check(client, device)
    assert body["consecutive_failures"] == 3
    assert statuses(client, device).count("offline") == 1


def test_a_success_resets_the_failure_counter(client, device, fake_client):
    fake_client.down.add(IP)
    check(client, device)
    fake_client.down.clear()
    assert check(client, device)["consecutive_failures"] == 0
    fake_client.down.add(IP)
    body = check(client, device)
    assert body["consecutive_failures"] == 1 and body["health"] == "online"


def test_recovery_marks_online_again(client, device, fake_client):
    fake_client.down.add(IP)
    check(client, device)
    check(client, device)
    fake_client.down.clear()
    body = check(client, device)
    assert body["health"] == "online" and body["consecutive_failures"] == 0
    assert statuses(client, device).count("online") == 2     # onboarding + recovery


def test_synced_device_that_goes_offline_is_flagged_unreachable_then_recovers(client, device, fake_client):
    fake_client.down.add(IP)
    check(client, device)
    body = check(client, device)
    assert body["sync_status"] == "device_unreachable"
    fake_client.down.clear()
    body = check(client, device)
    assert body["sync_status"] == "synced" and body["health"] == "online"
    assert "auto_resync" in statuses(client, device)


def test_out_of_sync_device_is_resynced_automatically_when_echo_succeeds(client, device, fake_client):
    fake_client.down.add(IP)
    client.put(f"/api/devices/{device['id']}/config", json={"ssid": "Corp"})
    assert client.get(f"/api/devices/{device['id']}").json()["sync_status"] == "out_of_sync"
    fake_client.down.clear()
    body = check(client, device)
    assert body["sync_status"] == "synced"
    assert body["applied_version"] == body["desired_version"] == 1
    assert fake_client.state[IP]["config"]["ssid"] == "Corp"
    assert "auto_resync" in statuses(client, device)


def test_offline_device_with_pending_config_stays_out_of_sync(client, device, fake_client):
    fake_client.down.add(IP)
    client.put(f"/api/devices/{device['id']}/config", json={"ssid": "Corp"})
    check(client, device)
    body = check(client, device)
    assert body["health"] == "offline" and body["sync_status"] == "out_of_sync"


def test_answer_from_the_wrong_identity_counts_as_a_failure(client, device, fake_client):
    fake_client.echo_identity[IP] = "device-999"
    body = check(client, device)
    assert body["consecutive_failures"] == 1


def test_health_check_on_unknown_device_is_404(client):
    assert client.post("/api/devices/999/health-check").status_code == 404


def test_monitor_cycle_checks_every_device_and_isolates_the_dead_one(client, fake_client):
    for n in (11, 12, 13):
        assert client.post("/api/devices", json={"ip_address": f"172.28.0.{n}"}).status_code == 201
    fake_client.down.add("172.28.0.13")
    monitor = HealthMonitor(get_settings(), client=fake_client)
    asyncio.run(monitor.run_once())
    asyncio.run(monitor.run_once())
    by_id = {d["device_id"]: d for d in client.get("/api/devices").json()}
    assert by_id["device-003"]["health"] == "offline"
    assert by_id["device-001"]["health"] == "online" and by_id["device-002"]["health"] == "online"
    assert monitor.status()["cycles"] == 2 and len(fake_client.echo_calls) == 6


def test_monitor_status_endpoint(client):
    body = client.get("/api/monitor").json()
    assert body["enabled"] is False and body["interval_s"] == 60
    assert body["offline_after_failures"] == 2 and body["cycles"] == 0
