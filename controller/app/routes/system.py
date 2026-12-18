import os
import socket
import sqlite3
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request

from .. import services
from ..config import get_settings
from ..db import get_db
from ..schemas import ControllerOut, MonitorOut, SummaryOut

router = APIRouter(tags=["system"])


@router.get("/healthz")
def healthz(conn: sqlite3.Connection = Depends(get_db)):
    conn.execute("SELECT 1")
    return {"status": "ok"}


@router.get("/api/summary", response_model=SummaryOut)
def summary(conn: sqlite3.Connection = Depends(get_db)):
    return services.get_summary(conn)


@router.get("/api/monitor", response_model=MonitorOut)
def monitor_status(request: Request):
    """State of the background health monitor (interval, last sweep, cycle count)."""
    return request.app.state.monitor.status()


@router.get("/api/controller", response_model=ControllerOut)
def controller_info(request: Request, conn: sqlite3.Connection = Depends(get_db)):
    """Status of the controller itself (the controller is not a managed device, so it has its own endpoint)."""
    cfg = get_settings()
    mon = request.app.state.monitor.status()
    started = request.app.state.started_at
    try:
        address = socket.gethostbyname(socket.gethostname())
    except OSError:
        address = None
    try:
        size = os.path.getsize(cfg.db_path)
    except OSError:
        size = 0
    return {
        "name": "WLAN Controller",
        "version": request.app.version,
        "status": "ok",
        "address": address,
        "api_port": 8000,
        "uptime_seconds": int(time.time() - started),
        "started_at": datetime.fromtimestamp(started, timezone.utc).isoformat(timespec="seconds"),
        "database_path": cfg.db_path,
        "database_size_bytes": size,
        "devices_managed": services.get_summary(conn)["total"],
        "monitor_enabled": mon["enabled"],
        "monitor_running": mon["running"],
        "echo_interval_s": mon["interval_s"],
        "echo_timeout_s": mon["timeout_s"],
        "offline_after_failures": mon["offline_after_failures"],
        "monitor_cycles": mon["cycles"],
        "last_cycle_at": mon["last_cycle_at"],
        "last_cycle_ms": mon["last_cycle_ms"],
    }
