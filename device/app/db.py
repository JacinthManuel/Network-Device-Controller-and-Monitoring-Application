"""Device-side SQLite: identity, applied configuration, version, last update time."""
import os
import sqlite3
from datetime import datetime, timezone
from typing import Optional, Tuple

SCHEMA = """
CREATE TABLE IF NOT EXISTS identity (
    device_id  TEXT PRIMARY KEY,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS config (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    name        TEXT,
    mac_address TEXT,
    ssid        TEXT,
    vlan_id     INTEGER,
    location    TEXT,
    device_type TEXT,
    version     INTEGER NOT NULL DEFAULT 0,
    updated_at  TEXT
);
"""

FIELDS = ("name", "mac_address", "ssid", "vlan_id", "location", "device_type")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _nullable(value):
    """proto3 has no null: empty string / 0 means 'unset'."""
    return None if value in ("", 0) else value


class DeviceStore:
    def __init__(self, db_path: str, device_id: str):
        self.db_path = db_path
        self.device_id = device_id

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    def init(self) -> None:
        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
        conn = self._connect()
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA)
            row = conn.execute("SELECT device_id FROM identity").fetchone()
            if row is None:
                conn.execute("INSERT INTO identity (device_id, created_at) VALUES (?, ?)",
                             (self.device_id, now()))
            elif row["device_id"] != self.device_id:
                raise RuntimeError(
                    f"Database belongs to '{row['device_id']}' but DEVICE_ID is "
                    f"'{self.device_id}'. Use a separate volume per device.")
            conn.execute("INSERT OR IGNORE INTO config (id, version) VALUES (1, 0)")
        finally:
            conn.close()

    def get_config(self) -> dict:
        conn = self._connect()
        try:
            return dict(conn.execute("SELECT * FROM config WHERE id = 1").fetchone())
        finally:
            conn.close()

    def apply_config(self, fields: dict, version: int) -> Tuple[bool, int, str, Optional[str]]:
        """Returns (success, applied_version, message, applied_at)."""
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT version, updated_at FROM config WHERE id = 1").fetchone()
            current = row["version"]
            if version < current:
                conn.execute("ROLLBACK")
                return False, current, "Rejected: stale configuration version", row["updated_at"]
            if version == current:
                conn.execute("ROLLBACK")
                return True, current, "Already running this version", row["updated_at"]
            ts = now()
            values = [_nullable(fields.get(f)) for f in FIELDS]
            conn.execute(
                "UPDATE config SET name=?, mac_address=?, ssid=?, vlan_id=?, location=?, "
                "device_type=?, version=?, updated_at=? WHERE id = 1",
                [*values, version, ts])
            conn.execute("COMMIT")
            return True, version, "Configuration applied", ts
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
