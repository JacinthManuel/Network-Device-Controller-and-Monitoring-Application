"""gRPC communication with devices. Nothing else in the controller imports grpc."""
import logging
from dataclasses import dataclass

import grpc

from .errors import DeviceTimeoutError, DeviceUnreachableError
from .gen import device_pb2, device_pb2_grpc

log = logging.getLogger("controller.grpc")


@dataclass(frozen=True)
class DeviceInfo:
    device_id: str
    model: str
    firmware_version: str
    hostname: str
    uptime_seconds: int
    config_version: int


@dataclass(frozen=True)
class ApplyResult:
    success: bool
    applied_version: int
    message: str
    applied_at: str


@dataclass(frozen=True)
class EchoResult:
    device_id: str
    message: str
    received_at_ms: int


class DeviceClient:
    def __init__(self, port: int, timeout_s: float):
        self.port = port
        self.timeout_s = timeout_s

    def _call(self, ip: str, method: str, request):
        target = f"{ip}:{self.port}"
        try:
            with grpc.insecure_channel(target) as channel:
                stub = device_pb2_grpc.DeviceServiceStub(channel)
                return getattr(stub, method)(request, timeout=self.timeout_s)
        except grpc.RpcError as exc:
            code = exc.code()
            log.warning("event=grpc_failed target=%s method=%s code=%s", target, method, code.name)
            if code == grpc.StatusCode.DEADLINE_EXCEEDED:
                raise DeviceTimeoutError(
                    f"Device at {ip} did not respond within {self.timeout_s:g} seconds")
            if code == grpc.StatusCode.UNAVAILABLE:
                raise DeviceUnreachableError(
                    f"Cannot reach a device at {target}. Check the IP address and that the device is running")
            raise DeviceUnreachableError(f"Device at {ip} returned an error: {code.name}")

    def get_device_info(self, ip: str) -> DeviceInfo:
        r = self._call(ip, "GetDeviceInfo", device_pb2.GetDeviceInfoRequest())
        log.info("event=grpc_ok method=GetDeviceInfo ip=%s device_id=%s", ip, r.device_id)
        return DeviceInfo(r.device_id, r.model, r.firmware_version, r.hostname,
                          r.uptime_seconds, r.config_version)

    def apply_configuration(self, ip: str, cfg: dict, version: int) -> ApplyResult:
        """Push the full desired configuration. proto3 has no null, so None is sent as '' or 0."""
        msg = device_pb2.DeviceConfiguration(
            name=cfg.get("name") or "", mac_address=cfg.get("mac_address") or "",
            ssid=cfg.get("ssid") or "", vlan_id=cfg.get("vlan_id") or 0,
            location=cfg.get("location") or "", device_type=cfg.get("device_type") or "",
            version=version)
        r = self._call(ip, "ApplyConfiguration", device_pb2.ApplyConfigurationRequest(config=msg))
        log.info("event=grpc_ok method=ApplyConfiguration ip=%s requested=%s success=%s applied=%s",
                 ip, version, r.success, r.applied_version)
        return ApplyResult(r.success, r.applied_version, r.message, r.applied_at)

    def get_configuration(self, ip: str) -> dict:
        r = self._call(ip, "GetConfiguration", device_pb2.GetConfigurationRequest())
        return {"name": r.name or None, "mac_address": r.mac_address or None,
                "ssid": r.ssid or None, "vlan_id": r.vlan_id or None,
                "location": r.location or None, "device_type": r.device_type or None,
                "version": r.version, "updated_at": r.updated_at or None}

    def echo(self, ip: str, message: str = "ping") -> EchoResult:
        """Health check: the device sends the message back together with its identity."""
        r = self._call(ip, "Echo", device_pb2.EchoRequest(message=message))
        log.info("event=grpc_ok method=Echo ip=%s device_id=%s", ip, r.device_id)
        return EchoResult(r.device_id, r.message, r.received_at_ms)
