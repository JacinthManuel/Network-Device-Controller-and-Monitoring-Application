"""Business rules. Routes call this layer; this layer calls the repository and gRPC client."""
import logging
import sqlite3

from . import repository as repo
from .errors import BadRequestError, ConflictError, NotFoundError
from .grpc_client import DeviceClient
from .schemas import ConfigUpdate, DeviceCreate, DeviceUpdate

log = logging.getLogger("controller.services")


def _require(conn, pk: int):
    row = repo.get_device(conn, pk)
    if row is None:
        raise NotFoundError(f"Device {pk} not found")
    return row


def list_devices(conn):
    return [dict(r) for r in repo.list_devices(conn)]


def get_device(conn, pk: int):
    return dict(_require(conn, pk))


def onboard_device(conn, payload: DeviceCreate, client: DeviceClient):
    ip = payload.ip_address

    # 1. Cheap check first: no network call for an IP we already know.
    known = repo.find_by_ip(conn, ip)
    if known:
        raise ConflictError(f"A device with IP address {ip} is already registered (id={known['id']})")

    # 2. gRPC handshake. Raises DeviceUnreachableError (502) or DeviceTimeoutError (504).
    info = client.get_device_info(ip)

    # 3. The identity comes from the device, so this check can only happen now.
    known = repo.find_by_device_id(conn, info.device_id)
    if known:
        raise ConflictError(
            f"Device {info.device_id} is already registered with IP {known['ip_address']} "
            f"(id={known['id']})")

    # 4. Store it. Any config fields supplied by the user are desired config to push on Day 6.
    extra = payload.model_dump(exclude={"ip_address"}, exclude_unset=True)
    data = {
        **extra,
        "ip_address": ip,
        "device_id": info.device_id,
        "name": extra.get("name") or info.device_id,
        "model": info.model,
        "firmware_version": info.firmware_version,
        "hostname": info.hostname,
        "applied_version": info.config_version,
        "desired_version": info.config_version + (1 if len(extra) > 0 else 0),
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
    return dict(repo.get_device(conn, pk))


def _apply_config_change(conn, row, fields: dict):
    changed = {k: v for k, v in fields.items() if row[k] != v}
    if changed:
        repo.update_config(conn, row["id"], changed)
        repo.add_history(conn, row["id"], "config_changed",
                         "Fields changed: " + ", ".join(sorted(changed)))
        conn.commit()
        log.info("event=config_changed id=%s fields=%s", row["id"], sorted(changed))
        # Day 6: push to the device over gRPC here.
    return dict(repo.get_device(conn, row["id"]))


def update_device(conn, pk: int, payload: DeviceUpdate):
    row = _require(conn, pk)
    if payload.ip_address and payload.ip_address != row["ip_address"]:
        raise BadRequestError(
            "The management IP is set at onboarding and cannot be changed. "
            "Remove the device and onboard it again to use a new IP."
        )
    fields = payload.model_dump(exclude_unset=True, exclude={"ip_address"})
    return _apply_config_change(conn, row, fields)


def delete_device(conn, pk: int) -> None:
    _require(conn, pk)
    repo.delete_device(conn, pk)
    conn.commit()
    log.info("event=device_deleted id=%s", pk)


def get_config(conn, pk: int):
    row = _require(conn, pk)
    cfg = {k: row[k] for k in repo.CONFIG_COLUMNS}
    cfg.update(desired_version=row["desired_version"], applied_version=row["applied_version"],
               sync_status=row["sync_status"], source="controller")
    return cfg


def update_config(conn, pk: int, payload: ConfigUpdate):
    row = _require(conn, pk)
    _apply_config_change(conn, row, payload.model_dump(exclude_unset=True))
    return get_config(conn, pk)


def get_history(conn, pk: int, limit: int):
    _require(conn, pk)
    return [dict(r) for r in repo.list_history(conn, pk, limit)]


def get_summary(conn):
    return repo.summary_counts(conn)
