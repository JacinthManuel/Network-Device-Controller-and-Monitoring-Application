import sqlite3

from fastapi import APIRouter, Depends, Query, Response

from .. import health, services
from ..config import get_settings
from ..errors import NotFoundError
from ..db import get_db
from ..dependencies import get_device_client
from ..grpc_client import DeviceClient
from ..schemas import (ConfigOut, ConfigUpdate, DeviceCreate, DeviceOut,
                       DeviceUpdate, HistoryOut)

router = APIRouter(prefix="/api/devices", tags=["devices"])


@router.get("", response_model=list[DeviceOut])
def list_devices(conn: sqlite3.Connection = Depends(get_db)):
    return services.list_devices(conn)


@router.post("", response_model=DeviceOut, status_code=201)
def onboard_device(payload: DeviceCreate, conn: sqlite3.Connection = Depends(get_db),
                   client: DeviceClient = Depends(get_device_client)):
    return services.onboard_device(conn, payload, client)


@router.get("/{device_pk}", response_model=DeviceOut)
def get_device(device_pk: int, conn: sqlite3.Connection = Depends(get_db)):
    return services.get_device(conn, device_pk)


@router.put("/{device_pk}", response_model=DeviceOut)
def update_device(device_pk: int, payload: DeviceUpdate, conn: sqlite3.Connection = Depends(get_db),
                  client: DeviceClient = Depends(get_device_client)):
    return services.update_device(conn, device_pk, payload, client)


@router.delete("/{device_pk}", status_code=204)
def delete_device(device_pk: int, conn: sqlite3.Connection = Depends(get_db)):
    services.delete_device(conn, device_pk)
    return Response(status_code=204)


@router.get("/{device_pk}/config", response_model=ConfigOut)
def get_config(device_pk: int, conn: sqlite3.Connection = Depends(get_db),
               client: DeviceClient = Depends(get_device_client)):
    return services.get_config(conn, device_pk, client)


@router.put("/{device_pk}/config", response_model=ConfigOut)
def update_config(device_pk: int, payload: ConfigUpdate, conn: sqlite3.Connection = Depends(get_db),
                  client: DeviceClient = Depends(get_device_client)):
    return services.update_config(conn, device_pk, payload, client)


@router.get("/{device_pk}/history", response_model=list[HistoryOut])
def get_history(device_pk: int, limit: int = Query(100, ge=1, le=500),
                conn: sqlite3.Connection = Depends(get_db)):
    return services.get_history(conn, device_pk, limit)


@router.post("/{device_pk}/sync", response_model=DeviceOut)
def sync_device(device_pk: int, conn: sqlite3.Connection = Depends(get_db),
                client: DeviceClient = Depends(get_device_client)):
    return services.sync_device(conn, device_pk, client)


@router.post("/{device_pk}/health-check", response_model=DeviceOut)
def health_check(device_pk: int, conn: sqlite3.Connection = Depends(get_db),
                 client: DeviceClient = Depends(get_device_client)):
    """Run one echo check now. It counts like a scheduled check (two failures mean offline)."""
    result = health.check_device(conn, device_pk, client, get_settings().offline_after_failures)
    if result is None:
        raise NotFoundError(f"Device {device_pk} not found")
    return result
