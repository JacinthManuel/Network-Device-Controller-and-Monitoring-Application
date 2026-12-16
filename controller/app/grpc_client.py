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
