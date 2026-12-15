import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    db_path: str
    log_level: str
    cors_origins: list
    echo_interval_s: int
    echo_timeout_s: float
    device_grpc_port: int


def get_settings() -> Settings:
    """Read configuration from environment variables (no hardcoded values)."""
    origins = os.getenv("CORS_ORIGINS", "http://localhost:3000")
    return Settings(
        db_path=os.getenv("DB_PATH", "/data/controller.db"),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        cors_origins=[o.strip() for o in origins.split(",") if o.strip()],
        echo_interval_s=int(os.getenv("ECHO_INTERVAL_S", "60")),
        echo_timeout_s=float(os.getenv("ECHO_TIMEOUT_S", "5")),
        device_grpc_port=int(os.getenv("DEVICE_GRPC_PORT", "50051")),
    )
