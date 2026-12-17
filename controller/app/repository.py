"""Database access only. No business rules and no commits (services commit)."""
import sqlite3
from datetime import datetime, timezone
from typing import Optional

CONFIG_COLUMNS = ("name", "mac_address", "ssid", "vlan_id", "location", "device_type")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def list_devices(conn: sqlite3.Connection):
    return conn.execute("SELECT * FROM devices ORDER BY id").fetchall()


def get_device(conn: sqlite3.Connection, pk: int) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM devices WHERE id = ?", (pk,)).fetchone()


def find_by_ip(conn, ip_address: str):
    return conn.execute("SELECT * FROM devices WHERE ip_address = ?", (ip_address,)).fetchone()


def find_by_device_id(conn, device_id: str):
    return conn.execute("SELECT * FROM devices WHERE device_id = ?", (device_id,)).fetchone()


def insert_device(conn, d: dict) -> int:
    """Insert a device that has just answered the gRPC handshake (so it starts online)."""
    ts = now()
    cur = conn.execute(
        """INSERT INTO devices (device_id, ip_address, name, mac_address, ssid, vlan_id, location,
               device_type, model, firmware_version, hostname, desired_version, applied_version,
               sync_status, health, consecutive_failures, last_seen_at, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'online', 0, ?, ?, ?)""",
        (d["device_id"], d["ip_address"], d.get("name"), d.get("mac_address"), d.get("ssid"),
         d.get("vlan_id"), d.get("location"), d.get("device_type"), d.get("model"),
         d.get("firmware_version"), d.get("hostname"), d["desired_version"],
         d["applied_version"], d["sync_status"], ts, ts, ts),
    )
    return cur.lastrowid


def update_config(conn, pk: int, fields: dict) -> None:
    cols = [c for c in CONFIG_COLUMNS if c in fields]  # whitelist, never user input
    sets = ", ".join(f"{c} = ?" for c in cols)
    conn.execute(
        f"UPDATE devices SET {sets}, desired_version = desired_version + 1, "
        f"sync_status = 'out_of_sync', updated_at = ? WHERE id = ?",
        [*(fields[c] for c in cols), now(), pk],
    )


def delete_device(conn, pk: int) -> None:
    conn.execute("DELETE FROM devices WHERE id = ?", (pk,))


def add_history(conn, pk: int, status: str, detail: Optional[str] = None) -> None:
    conn.execute(
        "INSERT INTO status_history (device_pk, status, detail, recorded_at) VALUES (?, ?, ?, ?)",
        (pk, status, detail, now()),
    )


def list_history(conn, pk: int, limit: int):
    return conn.execute(
        "SELECT id, status, detail, recorded_at FROM status_history "
        "WHERE device_pk = ? ORDER BY id DESC LIMIT ?",
        (pk, limit),
    ).fetchall()


def summary_counts(conn) -> dict:
    row = conn.execute(
        """SELECT COUNT(*) AS total,
                  COALESCE(SUM(health = 'online'), 0)  AS online,
                  COALESCE(SUM(health = 'offline'), 0) AS offline,
                  COALESCE(SUM(health = 'unknown'), 0) AS unknown,
                  COALESCE(SUM(sync_status = 'synced'), 0)             AS synced,
                  COALESCE(SUM(sync_status = 'out_of_sync'), 0)        AS out_of_sync,
                  COALESCE(SUM(sync_status = 'device_unreachable'), 0) AS device_unreachable
           FROM devices"""
    ).fetchone()
    return dict(row)


def set_desired_version(conn, pk: int, version: int) -> None:
    conn.execute("UPDATE devices SET desired_version = ?, updated_at = ? WHERE id = ?",
                 (version, now(), pk))


def mark_synced(conn, pk: int, applied_version: int) -> None:
    """The device acknowledged: it also proves the device is alive."""
    ts = now()
    conn.execute(
        """UPDATE devices SET applied_version = ?,
               sync_status = CASE WHEN ? >= desired_version THEN 'synced' ELSE 'out_of_sync' END,
               last_sync_error = NULL, health = 'online', consecutive_failures = 0,
               last_seen_at = ?, updated_at = ? WHERE id = ?""",
        (applied_version, applied_version, ts, ts, pk))


def mark_push_failed(conn, pk: int, error: str) -> None:
    """Delivery failed: keep the desired config, flag the device out of sync."""
    conn.execute(
        "UPDATE devices SET sync_status = 'out_of_sync', last_sync_error = ?, updated_at = ? WHERE id = ?",
        (error, now(), pk))


def list_device_ids(conn) -> list:
    return [r["id"] for r in conn.execute("SELECT id FROM devices ORDER BY id")]


def record_echo_success(conn, pk: int) -> None:
    conn.execute(
        "UPDATE devices SET health = 'online', consecutive_failures = 0, last_seen_at = ? WHERE id = ?",
        (now(), pk))


def record_echo_failure(conn, pk: int, failures: int, health: str) -> None:
    conn.execute(
        "UPDATE devices SET consecutive_failures = ?, health = ? WHERE id = ?",
        (failures, health, pk))


def set_sync_status(conn, pk: int, status: str) -> None:
    conn.execute("UPDATE devices SET sync_status = ?, updated_at = ? WHERE id = ?", (status, now(), pk))
