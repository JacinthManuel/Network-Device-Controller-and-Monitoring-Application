import grpc
import pytest

from app.db import DeviceStore
from app.gen import device_pb2 as pb


def apply(stub, version, **fields):
    cfg = pb.DeviceConfiguration(version=version, **fields)
    return stub.ApplyConfiguration(pb.ApplyConfigurationRequest(config=cfg))


def test_device_info_returns_identity(stub):
    info = stub.GetDeviceInfo(pb.GetDeviceInfoRequest())
    assert info.device_id == "device-test"
    assert info.config_version == 0


def test_echo_returns_same_message_and_identity(stub):
    r = stub.Echo(pb.EchoRequest(message="hello"))
    assert r.message == "hello" and r.device_id == "device-test" and r.received_at_ms > 0


def test_fresh_device_has_version_zero(stub):
    assert stub.GetConfiguration(pb.GetConfigurationRequest()).version == 0


def test_apply_then_get_roundtrip(stub):
    r = apply(stub, 1, name="AP-1", ssid="Corp", vlan_id=20, mac_address="AA:BB:CC:DD:EE:FF")
    assert r.success and r.applied_version == 1 and r.applied_at
    cfg = stub.GetConfiguration(pb.GetConfigurationRequest())
    assert (cfg.ssid, cfg.vlan_id, cfg.version) == ("Corp", 20, 1)
    assert cfg.updated_at


def test_same_version_is_idempotent(stub):
    apply(stub, 1, ssid="Corp")
    r = apply(stub, 1, ssid="Different")
    assert r.success and "Already" in r.message
    assert stub.GetConfiguration(pb.GetConfigurationRequest()).ssid == "Corp"


def test_stale_version_is_rejected(stub):
    apply(stub, 3, ssid="New")
    r = apply(stub, 2, ssid="Old")
    assert not r.success and r.applied_version == 3
    assert stub.GetConfiguration(pb.GetConfigurationRequest()).ssid == "New"


def test_newer_version_replaces_whole_config(stub):
    apply(stub, 1, ssid="A", location="L1")
    apply(stub, 2, ssid="B")
    cfg = stub.GetConfiguration(pb.GetConfigurationRequest())
    assert cfg.ssid == "B" and cfg.location == "" and cfg.version == 2


def test_invalid_vlan_is_rejected(stub):
    with pytest.raises(grpc.RpcError) as exc:
        apply(stub, 1, vlan_id=5000)
    assert exc.value.code() == grpc.StatusCode.INVALID_ARGUMENT


def test_config_persists_across_store_reopen(stub, tmp_path):
    apply(stub, 4, ssid="Persist")
    reopened = DeviceStore(str(tmp_path / "device.db"), "device-test")
    reopened.init()
    cfg = reopened.get_config()
    assert cfg["ssid"] == "Persist" and cfg["version"] == 4


def test_database_refuses_a_different_device_id(tmp_path):
    DeviceStore(str(tmp_path / "d.db"), "device-001").init()
    with pytest.raises(RuntimeError):
        DeviceStore(str(tmp_path / "d.db"), "device-002").init()
