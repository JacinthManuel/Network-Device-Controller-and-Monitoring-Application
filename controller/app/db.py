import os
import sqlite3

from .config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id            TEXT NOT NULL UNIQUE,
    ip_address           TEXT NOT NULL UNIQUE,
    name                 TEXT,
    mac_address          TEXT,
    ssid                 TEXT,
    vlan_id              INTEGER,
    location             TEXT,
    device_type          TEXT,
    model                TEXT,
    firmware_version     TEXT,
    hostname             TEXT,
    last_sync_error      TEXT,
    desired_version      INTEGER NOT NULL DEFAULT 0,
    applied_version      INTEGER NOT NULL DEFAULT 0,
    sync_status          TEXT NOT NULL DEFAULT 'synced'
        CHECK (sync_status IN ('synced','out_of_sync','device_unreachable')),
    health               TEXT NOT NULL DEFAULT 'unknown'
        CHECK (health IN ('online','offline','unknown')),
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    last_seen_at         TEXT,
    created_at           TEXT NOT NULL,
    updated_at           TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS status_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    device_pk   INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    status      TEXT NOT NULL,
    detail      TEXT,
    recorded_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_history_device ON status_history(device_pk, id DESC);
"""

# Columns added after the first release; applied to databases created earlier.
ADDED_COLUMNS = {"model": "TEXT", "firmware_version": "TEXT", "hostname": "TEXT",
                 "last_sync_error": "TEXT"}


def connect() -> sqlite3.Connection:
    path = get_settings().db_path
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    conn = sqlite3.connect(path, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    existing = {row["name"] for row in conn.execute("PRAGMA table_info(devices)")}
    for column, col_type in ADDED_COLUMNS.items():
        if column not in existing:
            conn.execute(f"ALTER TABLE devices ADD COLUMN {column} {col_type}")


def init_db() -> None:
    conn = connect()
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
        _migrate(conn)
        conn.commit()
    finally:
        conn.close()


def get_db():
    """FastAPI dependency: one connection per request."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()
