"""Business rules. Routes call this layer; this layer calls the repository and gRPC client."""
import logging
import sqlite3

from . import repository as repo
from .errors import (BadRequestError, ConflictError, DeviceTimeoutError,
                     DeviceUnreachableError, NotFoundError)
from .grpc_client import DeviceClient
from .locks import device_lock
from .schemas import ConfigUpdate, DeviceCreate, DeviceUpdate

log = logging.getLogger("controller.services")

DELIVERY_ERRORS = (DeviceUnreachableError, DeviceTimeoutError)


def _require(conn, pk: int):
    row = repo.get_device(conn, pk)
    if row is None:
        raise NotFoundError(f"Device {pk} not found")
    return row


def _config_of(row) -> dict:
    return {k: row[k] for k in repo.CONFIG_COLUMNS}


def list_devices(conn):
    return [dict(r) for r in repo.list_devices(conn)]


def get_device(conn, pk: int):
    return dict(_require(conn, pk))


# ---------------------------------------------------------------- configuration push

def _push_failed(conn, pk: int, reason: str) -> None:
    repo.mark_push_failed(conn, pk, reason)
    repo.add_history(conn, pk, "sync_failed", reason)
    conn.commit()
    log.warning("event=config_push_failed id=%s reason=%s", pk, reason)


def push_config(conn, pk: int, client: DeviceClient) -> dict:
    """Serialise pushes per device: the health monitor and an API request can target the same one."""
    with device_lock(pk):
        return _push_config(conn, pk, client)


def _push_config(conn, pk: int, client: DeviceClient) -> dict:
    """Send the desired configuration to the device and record the outcome.

    Delivery problems never raise: the desired config is kept, the device is marked
    out_of_sync, and the reason is stored in last_sync_error.
    """
    row = repo.get_device(conn, pk)
    desired = row["desired_version"]
    config = _config_of(row)
    ack = None

    for _attempt in range(2):
        try:
            ack = client.apply_configuration(row["ip_address"], config, desired)
        except DELIVERY_ERRORS as exc:
            _push_failed(conn, pk, exc.detail)
            return dict(repo.get_device(conn, pk))
        stale = (not ack.success) and ack.applied_version >= desired
        if not stale:
            break
        # The device is already at a version >= ours (for example the controller database was reset).
        # Raise our desired version above the device's and retry once.
        desired = ack.applied_version + 1
        repo.set_desired_version(conn, pk, desired)
        repo.add_history(conn, pk, "version_reconciled",
                         f"Device was at version {ack.applied_version}; desired version raised to {desired}")
        log.info("event=version_reconciled id=%s device_version=%s new_desired=%s",
                 pk, ack.applied_version, desired)

    if ack.success:
        was_online = row["health"] == "online"
        repo.mark_synced(conn, pk, ack.applied_version)
        repo.add_history(conn, pk, "synced", f"Version {ack.applied_version}: {ack.message}")
        if not was_online:
            repo.add_history(conn, pk, "online", "Device answered ApplyConfiguration")
        conn.commit()
        log.info("event=config_pushed id=%s version=%s", pk, ack.applied_version)
    else:
        _push_failed(conn, pk, ack.message)
    return dict(repo.get_device(conn, pk))


def _apply_and_push(conn, row, fields: dict, client: DeviceClient) -> dict:
    changed = {k: v for k, v in fields.items() if row[k] != v}
    if changed:
        repo.update_config(conn, row["id"], changed)
        repo.add_history(conn, row["id"], "config_changed",
                         "Fields changed: " + ", ".join(sorted(changed)))
        conn.commit()
        log.info("event=config_changed id=%s fields=%s", row["id"], sorted(changed))
    # Push when something changed, or when a previous push never landed (acts as a retry).
    if changed or row["sync_status"] != "synced":
        push_config(conn, row["id"], client)
    return dict(repo.get_device(conn, row["id"]))


# ---------------------------------------------------------------- onboarding

def onboard_device(conn, payload: DeviceCreate, client: DeviceClient):
    ip = payload.ip_address

    # 1. Cheap check first: no network call for an IP we already know.
    known = repo.find_by_ip(conn, ip)
    if known:
        raise ConflictError(f"{known['device_id']} is already registered with IP address {ip}")

    # 2. gRPC handshake. Raises DeviceUnreachableError (502) or DeviceTimeoutError (504).
    info = client.get_device_info(ip)

    # 3. The identity comes from the device, so this check can only happen now.
    known = repo.find_by_device_id(conn, info.device_id)
    if known:
        raise ConflictError(
            f"Device {info.device_id} is already registered with IP {known['ip_address']}")

    # 4. If the device already holds a configuration, adopt it as the starting point.
    extra = payload.model_dump(exclude={"ip_address"}, exclude_unset=True)
    base = {}
    if info.config_version > 0:
        try:
            live = client.get_configuration(ip)
            base = {k: live[k] for k in repo.CONFIG_COLUMNS if live.get(k) is not None}
        except DELIVERY_ERRORS:
            base = {}
    fields = {**base, **extra}

    # 5. Store it. Config fields supplied by the user are desired config, pushed right after.
    data = {
        **fields,
        "ip_address": ip,
        "device_id": info.device_id,
        "name": fields.get("name") or info.device_id,
        "model": info.model,
        "firmware_version": info.firmware_version,
        "hostname": info.hostname,
        "applied_version": info.config_version,
        "desired_version": info.config_version + (1 if extra else 0),
        "sync_status": "out_of_sync" if extra else "synced",
    }
    try:
        pk = repo.insert_device(conn, data)
        repo.add_history(conn, pk, "registered", f"Onboarded via gRPC handshake ({info.device_id})")
        repo.add_history(conn, pk, "online", "Device answered GetDeviceInfo")
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise ConflictError("Device with this IP address or DEVICE_ID already exists")
    log.info("event=device_onboarded id=%s device_id=%s ip=%s", pk, info.device_id, ip)

    if extra:
        push_config(conn, pk, client)
    return dict(repo.get_device(conn, pk))


# ---------------------------------------------------------------- update / delete / read

def update_device(conn, pk: int, payload: DeviceUpdate, client: DeviceClient):
    row = _require(conn, pk)
    if payload.ip_address and payload.ip_address != row["ip_address"]:
        raise BadRequestError(
            "The management IP is set at onboarding and cannot be changed. "
            "Remove the device and onboard it again to use a new IP."
        )
    fields = payload.model_dump(exclude_unset=True, exclude={"ip_address"})
    return _apply_and_push(conn, row, fields, client)


def delete_device(conn, pk: int) -> None:
    _require(conn, pk)
    repo.delete_device(conn, pk)
    conn.commit()
    log.info("event=device_deleted id=%s", pk)


def _config_view(row, live=None) -> dict:
    view = _config_of(row)
    view.update(desired_version=row["desired_version"], applied_version=row["applied_version"],
                sync_status=row["sync_status"], last_sync_error=row["last_sync_error"],
                live=live, source="device" if live else "controller")
    return view


def get_config(conn, pk: int, client: DeviceClient):
    """Controller copy always; plus the live device copy when the device answers."""
    row = _require(conn, pk)
    live = None
    try:
        live = client.get_configuration(row["ip_address"])
    except DELIVERY_ERRORS:
        pass
    return _config_view(row, live)


def update_config(conn, pk: int, payload: ConfigUpdate, client: DeviceClient):
    row = _require(conn, pk)
    _apply_and_push(conn, row, payload.model_dump(exclude_unset=True), client)
    return _config_view(repo.get_device(conn, pk))


def get_history(conn, pk: int, limit: int):
    _require(conn, pk)
    return [dict(r) for r in repo.list_history(conn, pk, limit)]


def get_summary(conn):
    return repo.summary_counts(conn)


def sync_device(conn, pk: int, client: DeviceClient) -> dict:
    """Push the desired configuration now (used by the 'Sync now' button)."""
    _require(conn, pk)
    return push_config(conn, pk, client)
