"""Tiny gRPC client for poking a device by hand (a developer tool, not part of the controller)."""
import argparse
import sys

import grpc
from google.protobuf import text_format

from .gen import device_pb2, device_pb2_grpc


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Call a simulated device over gRPC")
    p.add_argument("target", help="host:port, e.g. 172.28.0.11:50051")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("info")
    sub.add_parser("get")
    e = sub.add_parser("echo")
    e.add_argument("message", nargs="?", default="ping")
    a = sub.add_parser("apply")
    a.add_argument("--version", type=int, required=True)
    a.add_argument("--name", default="")
    a.add_argument("--mac", default="")
    a.add_argument("--ssid", default="")
    a.add_argument("--vlan", type=int, default=0)
    a.add_argument("--location", default="")
    a.add_argument("--type", default="")
    args = p.parse_args(argv)

    with grpc.insecure_channel(args.target) as channel:
        stub = device_pb2_grpc.DeviceServiceStub(channel)
        try:
            if args.cmd == "info":
                resp = stub.GetDeviceInfo(device_pb2.GetDeviceInfoRequest(), timeout=5)
            elif args.cmd == "get":
                resp = stub.GetConfiguration(device_pb2.GetConfigurationRequest(), timeout=5)
            elif args.cmd == "echo":
                resp = stub.Echo(device_pb2.EchoRequest(message=args.message), timeout=5)
            else:
                cfg = device_pb2.DeviceConfiguration(
                    name=args.name, mac_address=args.mac, ssid=args.ssid, vlan_id=args.vlan,
                    location=args.location, device_type=args.type, version=args.version)
                resp = stub.ApplyConfiguration(
                    device_pb2.ApplyConfigurationRequest(config=cfg), timeout=5)
        except grpc.RpcError as exc:
            print(f"gRPC error: {exc.code().name}: {exc.details()}")
            return 1
        print(text_format.MessageToString(resp))
    return 0


if __name__ == "__main__":
    sys.exit(main())
