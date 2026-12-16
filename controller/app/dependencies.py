from .config import get_settings
from .grpc_client import DeviceClient


def get_device_client() -> DeviceClient:
    """FastAPI dependency. Tests replace this with a fake client."""
    s = get_settings()
    return DeviceClient(s.device_grpc_port, s.echo_timeout_s)
