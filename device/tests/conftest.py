import grpc
import pytest

from app.config import Settings
from app.db import DeviceStore
from app.gen import device_pb2_grpc
from app.server import create_server


def make_settings(tmp_path, device_id="device-test"):
    return Settings(device_id=device_id, db_path=str(tmp_path / "device.db"), grpc_port=0,
                    log_level="INFO", model="SimAP-100", firmware_version="1.0.0")


@pytest.fixture
def stub(tmp_path):
    """A real in-process gRPC server on a free port, backed by a temporary SQLite file."""
    settings = make_settings(tmp_path)
    store = DeviceStore(settings.db_path, settings.device_id)
    store.init()
    server, port = create_server(settings, store, port=0)
    server.start()
    channel = grpc.insecure_channel(f"localhost:{port}")
    yield device_pb2_grpc.DeviceServiceStub(channel)
    channel.close()
    server.stop(0)
