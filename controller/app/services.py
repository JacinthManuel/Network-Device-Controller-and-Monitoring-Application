"""Business rules. Routes call this layer; this layer calls the repository."""
import logging
import sqlite3

from . import repository as repo
from .errors import BadRequestError, ConflictError, NotFoundError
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


def onboard_device(conn, payload: DeviceCreate):
    clash = repo.find_conflict(conn, payload.ip_address, payload.device_id)
    if clash:
        what = "IP address" if clash["ip_address"] == payload.ip_address else "DEVICE_ID"
        raise ConflictError(f"A device with this {what} is already registered (id={clash['id']})")
    try:
        pk = repo.insert_device(conn, payload.model_dump())
        repo.add_history(conn, pk, "registered", "Device onboarded")
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise ConflictError("Device with this IP address or DEVICE_ID already exists")
    log.info("event=device_onboarded id=%s device_id=%s ip=%s", pk, payload.device_id, payload.ip_address)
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
