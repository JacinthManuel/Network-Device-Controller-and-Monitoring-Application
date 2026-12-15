import sqlite3

from fastapi import APIRouter, Depends

from .. import services
from ..db import get_db
from ..schemas import SummaryOut

router = APIRouter(tags=["system"])


@router.get("/healthz")
def healthz(conn: sqlite3.Connection = Depends(get_db)):
    conn.execute("SELECT 1")
    return {"status": "ok"}


@router.get("/api/summary", response_model=SummaryOut)
def summary(conn: sqlite3.Connection = Depends(get_db)):
    return services.get_summary(conn)
