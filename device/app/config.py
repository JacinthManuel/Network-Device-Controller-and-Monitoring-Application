import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    device_id: str
    db_path: str
    grpc_port: int
    log_level: str
    model: str
    firmware_version: str


def get_settings() -> Settings:
    """All values come from environment variables."""
    device_id = os.getenv("DEVICE_ID", "").strip()
    if not device_id:
        raise RuntimeError("DEVICE_ID environment variable is required")
    return Settings(
        device_id=device_id,
        db_path=os.getenv("DEVICE_DB_PATH", "/data/device.db"),
        grpc_port=int(os.getenv("GRPC_PORT", "50051")),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        model=os.getenv("DEVICE_MODEL", "SimAP-100"),
        firmware_version=os.getenv("FIRMWARE_VERSION", "1.0.0"),
    )
