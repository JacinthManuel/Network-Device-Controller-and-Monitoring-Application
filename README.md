# wlan-controller

A simplified cloud-managed WLAN controller. A FastAPI controller onboards, configures and monitors five
simulated network devices. The controller and devices talk over gRPC with Protocol Buffers, both sides keep
their data in SQLite, and a React dashboard drives everything through REST. The whole system runs in Docker
Compose on one host.

## Architecture

    Browser ──▶ React UI (nginx, :3000)
                    │ REST / JSON
                    ▼
              Controller (FastAPI, :8000)  ── SQLite: devices, desired config, health, history
              • REST API  • business rules  • gRPC client  • background health monitor
                    │ gRPC + Protocol Buffers (port 50051)
        ┌───────┬───┴───┬───────┬───────┐
     device1 device2 device3 device4 device5     each: gRPC server + its own SQLite
     .0.11   .0.12   .0.13   .0.14   .0.15       (Docker network 172.28.0.0/24)

Key ideas:

- **Desired vs applied state.** The controller stores what the admin wants (desired). Each device stores what it
  runs (applied). A version number on each side shows whether they match.
- **Sync status:** `synced`, `out_of_sync` (a push failed or is pending) or `device_unreachable` (the device is
  offline). A failed push keeps the desired config and never loses it.
- **Health:** every 60 s the controller sends a gRPC `Echo` to every device (5 s timeout). Two consecutive
  failures mark a device offline. The next success marks it online and, if it was out of sync, the controller
  re-pushes the desired configuration automatically. Every change is stored in the status history.
- **Management IP is immutable** after onboarding, because the controller connects to that address.

## Requirements

- Docker Desktop (Compose v2). Nothing else is needed on the host: Python and Node run inside the containers.

## Run

    docker compose up --build -d --wait
    docker compose ps                 # every container should be "healthy"
    open http://localhost:3000        # dashboard
    open http://localhost:8000/docs   # interactive API docs

Stop with `docker compose down` (data is kept in volumes) or `docker compose down -v` (wipe all data).

| Service | Address | Purpose |
|---|---|---|
| frontend | http://localhost:3000 | React dashboard |
| controller | http://localhost:8000 (172.28.0.2 inside Docker) | REST API, monitor |
| device1 to device5 | 172.28.0.11 to 172.28.0.15, port 50051 | Simulated devices (`DEVICE_ID` device-001 to device-005) |

The device IPs exist only inside the Docker network (a Docker Desktop limit on macOS). The controller reaches
them, your browser does not. Onboard a device by typing its IP in the dashboard.

## Using the dashboard

1. Enter a device IP (for example 172.28.0.11) and click Onboard. The device's identity is read over gRPC.
2. Click Edit to set name, MAC address, SSID, VLAN ID, location and type. Changes are pushed immediately.
3. Click a device name for details: desired configuration compared with what the device really runs.
4. Use Check now to run a health check and Sync now to retry a pending configuration.
5. History shows every status change with a timestamp.

## REST API

| Method | Endpoint | Description |
|---|---|---|
| GET | /api/devices | List devices |
| POST | /api/devices | Onboard a device by IP (gRPC handshake) |
| GET | /api/devices/{id} | Device details |
| PUT | /api/devices/{id} | Update details (management IP is not modifiable) |
| DELETE | /api/devices/{id} | Remove the registration |
| GET | /api/devices/{id}/config | Controller copy, plus the live device copy when reachable |
| PUT | /api/devices/{id}/config | Update and push configuration |
| POST | /api/devices/{id}/sync | Push the desired configuration now |
| POST | /api/devices/{id}/health-check | Run one echo check now |
| GET | /api/devices/{id}/history | Status history, newest first |
| GET | /api/summary | Device counts by health and sync status |
| GET | /api/monitor | State of the background monitor |
| GET | /healthz | Controller health check |

Status codes: 201 created, 204 deleted, 400 immutable IP, 404 unknown device, 409 duplicate IP or `DEVICE_ID`,
422 validation error, 502 device unreachable, 504 device timeout. Errors are JSON:
`{"error": "...", "detail": "..."}`.

## gRPC contract

`proto/device.proto` defines `DeviceService`: `GetDeviceInfo`, `ApplyConfiguration`, `GetConfiguration` and
`Echo`. Only the `.proto` file is committed. Python stubs are generated while the Docker images build.

A device accepts a configuration with a newer version, treats the same version as a no-op and rejects an older
one, so retrying a push is always safe.

## Configuration (environment variables)

| Variable | Default | Used by | Meaning |
|---|---|---|---|
| DB_PATH | /data/controller.db | controller | SQLite file |
| ECHO_INTERVAL_S | 60 | controller | Seconds between health sweeps |
| ECHO_TIMEOUT_S | 5 | controller | gRPC timeout per call |
| OFFLINE_AFTER_FAILURES | 2 | controller | Failed echoes before a device is offline |
| MONITOR_ENABLED | true | controller | Start the background monitor |
| DEVICE_GRPC_PORT | 50051 | controller | Port the devices listen on |
| CORS_ORIGINS | http://localhost:3000 | controller | Allowed browser origins |
| LOG_LEVEL | INFO | controller, device | Logging level |
| DEVICE_ID | (required) | device | Identity returned by `GetDeviceInfo` |
| DEVICE_DB_PATH | /data/device.db | device | Device SQLite file |
| GRPC_PORT | 50051 | device | gRPC listen port |

Copy `.env.example` to `.env` to override `ECHO_INTERVAL_S` and `ECHO_TIMEOUT_S` for Compose.

## Tests

    ./scripts/test.sh      # unit and gRPC integration tests for controller and devices (runs in Docker)
    ./scripts/e2e.sh       # end-to-end demo against the running stack (about 3 minutes)

- Controller unit tests cover CRUD, validation, onboarding, config push, health transitions and the DB migration.
- Controller integration tests run the real gRPC client against a real gRPC server: timeouts, unreachable
  devices, config push, and a full failure and recovery cycle.
- Device tests start a real gRPC server on a temporary SQLite file.
- `e2e.sh` runs the final demonstration: onboarding (including a bad IP), config push checked in both
  databases, periodic echo, stopping a device until it is offline, a config change while offline, restart and
  automatic re-sync, and persistence across a restart.

## Project layout

    proto/device.proto        the gRPC contract
    controller/app/           routes/  API layer (HTTP only)
                              services.py  business rules
                              repository.py  all SQL
                              grpc_client.py  the only file that imports grpc
                              health.py, monitor.py  health rules and the background task
                              schemas.py  Pydantic validation
    controller/tests/         unit tests, integration/ for real gRPC
    device/app/               gRPC server, SQLite store, CLI for manual calls
    frontend/src/            React dashboard (api.js is the only file that calls the controller)
    scripts/                  test.sh and e2e.sh
    docker-compose.yml        all services, static IPs, volumes, healthchecks

## Known limitations

- gRPC uses plaintext (no TLS) and the REST API has no authentication. Fine for a lab network, not for production.
- The controller opens a new gRPC channel for each call. This is simple and fine for five devices, but a larger
  system should reuse channels.
- The monitor runs inside the controller process. Running several controller replicas would need a leader or a
  shared scheduler.
- SQLite allows one writer at a time. This is enough here, and the controller uses WAL mode and short transactions.
- The dashboard polls every 10 seconds instead of receiving pushed updates.
- A device configuration is replaced as a whole. There is no partial update or config history, only status
  history.
- Container IPs are not reachable from the macOS host (Docker Desktop runs in a VM), so use the dashboard or
  `docker compose exec` to reach devices.
- The UI has no automated tests. The API it calls is covered by the controller tests and `e2e.sh`.
