"""Health rules: one echo check per device and the state changes that follow from it."""
import logging

from . import repository as repo
from . import services
from .errors import DeviceTimeoutError, DeviceUnreachableError
from .grpc_client import DeviceClient
from .locks import device_lock

log = logging.getLogger("controller.health")

ECHO_ERRORS = (DeviceUnreachableError, DeviceTimeoutError)


def check_device(conn, pk: int, client: DeviceClient, offline_after: int):
    """Send one Echo to the device and update its health. Returns the updated row, or None."""
    with device_lock(pk):
        row = repo.get_device(conn, pk)
        if row is None:
            return None
        try:
            reply = client.echo(row["ip_address"], f"health-{row['device_id']}")
            if reply.device_id != row["device_id"]:
                raise DeviceUnreachableError(
                    f"Identity mismatch: expected {row['device_id']} but {row['ip_address']} "
                    f"answered as {reply.device_id}")
        except ECHO_ERRORS as exc:
            _on_failure(conn, row, exc.detail, offline_after)
        else:
            _on_success(conn, row, client)
        return dict(repo.get_device(conn, pk))


def _on_failure(conn, row, reason: str, offline_after: int) -> None:
    failures = row["consecutive_failures"] + 1
    reached_limit = failures >= offline_after
    went_offline = reached_limit and row["health"] != "offline"
    repo.record_echo_failure(conn, row["id"], failures, "offline" if reached_limit else row["health"])
    if went_offline:
        if row["sync_status"] == "synced":
            repo.set_sync_status(conn, row["id"], "device_unreachable")
        repo.add_history(conn, row["id"], "offline", f"{failures} consecutive echo failures: {reason}")
    conn.commit()
    log.warning("event=echo_failed id=%s device_id=%s failures=%s reason=%s",
                row["id"], row["device_id"], failures, reason)
    if went_offline:
        log.warning("event=device_offline id=%s device_id=%s", row["id"], row["device_id"])


def _on_success(conn, row, client: DeviceClient) -> None:
    previous_health, previous_sync = row["health"], row["sync_status"]
    repo.record_echo_success(conn, row["id"])
    if previous_health != "online":
        repo.add_history(conn, row["id"], "online",
                         f"Device answered an echo after {row['consecutive_failures']} failed check(s)")
    conn.commit()
    log.info("event=echo_ok id=%s device_id=%s", row["id"], row["device_id"])
    if previous_sync != "synced":
        _resync(conn, row["id"], row["device_id"], previous_sync, client)


def _resync(conn, pk: int, device_id: str, previous_sync: str, client: DeviceClient) -> None:
    """The device answered, so re-push the desired configuration automatically."""
    result = services.push_config(conn, pk, client)
    if result["sync_status"] == "synced":
        detail = ("Pending configuration pushed automatically after the device answered a health check"
                  if previous_sync == "out_of_sync"
                  else "Device recovered and its configuration was confirmed in sync")
        repo.add_history(conn, pk, "auto_resync", detail)
        conn.commit()
        log.info("event=auto_resync id=%s device_id=%s", pk, device_id)
