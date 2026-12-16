import sqlite3

from app.db import init_db


def test_init_db_adds_new_columns_to_an_old_database(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE devices (id INTEGER PRIMARY KEY, device_id TEXT)")
    old.commit()
    old.close()

    monkeypatch.setenv("DB_PATH", str(path))
    init_db()

    columns = {r[1] for r in sqlite3.connect(path).execute("PRAGMA table_info(devices)")}
    assert {"model", "firmware_version", "hostname"} <= columns
