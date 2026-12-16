"""gRPC servicer: thin layer between the protobuf messages and the SQLite store."""
import logging
import socket
import time
from concurrent import futures

import grpc

from .config import Settings
from .db import DeviceStore, FIELDS
from .gen import device_pb2, device_pb2_grpc

log = logging.getLogger("device.server")


class DeviceService(device_pb2_grpc.DeviceServiceServicer):
    def __init__(self, settings: Settings, store: DeviceStore):
        self.settings = settings
        self.store = store
        self._started = time.monotonic()

    def GetDeviceInfo(self, request, context):
        cfg = self.store.get_config()
        log.info("event=rpc method=GetDeviceInfo")
        return device_pb2.DeviceInfo(
            device_id=self.settings.device_id,
            model=self.settings.model,
            firmware_version=self.settings.firmware_version,
            hostname=socket.gethostname(),
            uptime_seconds=int(time.monotonic() - self._started),
            config_version=cfg["version"],
        )

    def ApplyConfiguration(self, request, context):
        cfg = request.config
        if not 0 <= cfg.vlan_id <= 4094:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "vlan_id must be 0 (unset) or 1-4094")
        if cfg.version < 0:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "version must not be negative")
        fields = {f: getattr(cfg, f) for f in FIELDS}
        ok, version, message, applied_at = self.store.apply_config(fields, cfg.version)
        log.info("event=rpc method=ApplyConfiguration requested_version=%s success=%s applied_version=%s",
                 cfg.version, ok, version)
        return device_pb2.ApplyConfigurationResponse(
            success=ok, applied_version=version, message=message, applied_at=applied_at or "")

    def GetConfiguration(self, request, context):
        c = self.store.get_config()
        log.info("event=rpc method=GetConfiguration version=%s", c["version"])
        return device_pb2.DeviceConfiguration(
            name=c["name"] or "", mac_address=c["mac_address"] or "", ssid=c["ssid"] or "",
            vlan_id=c["vlan_id"] or 0, location=c["location"] or "",
            device_type=c["device_type"] or "", version=c["version"],
            updated_at=c["updated_at"] or "")

    def Echo(self, request, context):
        log.info("event=rpc method=Echo")
        return device_pb2.EchoResponse(
            message=request.message, device_id=self.settings.device_id,
            received_at_ms=int(time.time() * 1000))


def create_server(settings: Settings, store: DeviceStore, port=None):
    """Returns (server, bound_port). Pass port=0 in tests to get a free port."""
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=8))
    device_pb2_grpc.add_DeviceServiceServicer_to_server(DeviceService(settings, store), server)
    bound = server.add_insecure_port(f"[::]:{settings.grpc_port if port is None else port}")
    return server, bound
