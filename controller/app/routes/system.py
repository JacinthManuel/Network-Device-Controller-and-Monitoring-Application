import sqlite3

from fastapi import APIRouter, Depends, Request

from .. import services
from ..db import get_db
from ..schemas import MonitorOut, SummaryOut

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
