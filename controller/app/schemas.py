import ipaddress
import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DeviceType = Literal["access_point", "switch", "router", "gateway"]
MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$")


def _clean_ip(value: str) -> str:
    try:
        return str(ipaddress.IPv4Address(value.strip()))
    except ValueError:
        raise ValueError("must be a valid IPv4 address")


class ConfigFields(BaseModel):
    """Editable configuration fields (all optional)."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Optional[str] = Field(None, min_length=1, max_length=64)
    mac_address: Optional[str] = None
    ssid: Optional[str] = Field(None, min_length=1, max_length=32)
    vlan_id: Optional[int] = Field(None, ge=1, le=4094)
    location: Optional[str] = Field(None, max_length=128)
    device_type: Optional[DeviceType] = None

    @field_validator("mac_address")
    @classmethod
    def _mac(cls, v):
        if v is None:
            return v
        if not MAC_RE.match(v):
            raise ValueError("must look like AA:BB:CC:DD:EE:FF")
        return v.replace("-", ":").upper()


class DeviceCreate(ConfigFields):
    """Onboarding request. The device's identity is read from the device itself over gRPC."""
    ip_address: str

    @field_validator("ip_address")
    @classmethod
    def _ip(cls, v):
        return _clean_ip(v)


class DeviceUpdate(ConfigFields):
    # Accepted only so a UI can send the whole object back; a changed IP is rejected.
    ip_address: Optional[str] = None

    @field_validator("ip_address")
    @classmethod
    def _ip(cls, v):
        return None if v is None else _clean_ip(v)

    @model_validator(mode="after")
    def _not_empty(self):
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        return self


class ConfigUpdate(ConfigFields):
    @model_validator(mode="after")
    def _not_empty(self):
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        return self


class DeviceOut(BaseModel):
    id: int
    device_id: str
    ip_address: str
    name: Optional[str]
    mac_address: Optional[str]
    ssid: Optional[str]
    vlan_id: Optional[int]
    location: Optional[str]
    device_type: Optional[str]
    model: Optional[str]
    firmware_version: Optional[str]
    hostname: Optional[str]
    last_sync_error: Optional[str]
    desired_version: int
    applied_version: int
    sync_status: str
    health: str
    consecutive_failures: int
    last_seen_at: Optional[str]
    created_at: str
    updated_at: str


class LiveConfig(BaseModel):
    """What the device itself reports as its applied configuration."""
    name: Optional[str]
    mac_address: Optional[str]
    ssid: Optional[str]
    vlan_id: Optional[int]
    location: Optional[str]
    device_type: Optional[str]
    version: int
    updated_at: Optional[str]


class ConfigOut(BaseModel):
    # Controller copy (the desired configuration)
    name: Optional[str]
    mac_address: Optional[str]
    ssid: Optional[str]
    vlan_id: Optional[int]
    location: Optional[str]
    device_type: Optional[str]
    desired_version: int
    applied_version: int
    sync_status: str
    last_sync_error: Optional[str]
    live: Optional[LiveConfig] = None   # device copy, only when the device answered
    source: str                          # "device" if live was fetched, else "controller"


class HistoryOut(BaseModel):
    id: int
    status: str
    detail: Optional[str]
    recorded_at: str


class SummaryOut(BaseModel):
    total: int
    online: int
    offline: int
    unknown: int
    synced: int
    out_of_sync: int
    device_unreachable: int


class MonitorOut(BaseModel):
    enabled: bool
    running: bool
    interval_s: float
    timeout_s: float
    offline_after_failures: int
    cycles: int
    last_cycle_at: Optional[str]
    last_cycle_ms: Optional[int]


class ControllerOut(BaseModel):
    name: str
    version: str
    status: str
    address: Optional[str]
    api_port: int
    uptime_seconds: int
    started_at: str
    database_path: str
    database_size_bytes: int
    devices_managed: int
    monitor_enabled: bool
    monitor_running: bool
    echo_interval_s: float
    echo_timeout_s: float
    offline_after_failures: int
    monitor_cycles: int
    last_cycle_at: Optional[str]
    last_cycle_ms: Optional[int]
