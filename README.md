cd ~/wlan-controller
git pull          # in case you edited the README on GitHub; avoids a conflict later

cat > README.md <<'EOF'
# wlan-controller

A simplified cloud-managed WLAN controller. A FastAPI controller onboards, configures and monitors five
simulated network devices. The controller and devices talk over gRPC with Protocol Buffers, both sides keep
their data in SQLite, and a React dashboard drives everything through REST. The whole system runs in Docker
Compose on one host.

## Demo video

https://www.image2url.com/r2/default/videos/1798020760898-655f73d2-9feb-41b3-bbc4-4af6c0061a3d.mp4

The recording shows the full demonstration:

1. Launching the controller, the React UI and five simulated devices with one command.
2. Onboarding devices by IP, including an attempt on a non-existent IP that fails cleanly.
3. The device information appearing in the dashboard and in the controller database.
4. Configuring SSID, VLAN and other settings from the UI.
5. The configuration reaching the correct device over gRPC.
6. The configuration persisted in both SQLite databases, cross-checked on the Database page.
7. The periodic gRPC echo messages.
8. Stopping a device container and watching it go offline after two failed health checks.
9. Restarting it: the device returns online and any pending configuration is re-synced automatically.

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
| frontend | http://localhost:3000 (172.28.0.3 inside Docker) | React dashboard |
| controller | http://localhost:8000 (172.28.0.2 inside Docker) | REST API, health monitor |
| device1 to device5 | 172.28.0.11 to 172.28.0.15, port 50051 | Simulated devices (`DEVICE_ID` device-001 to device-005) |

The device IPs exist only inside the Docker network (a Docker Desktop limit on macOS). The controller reaches
them, your browser does not. Onboard a device by typing its IP in the dashboard.

## Dashboard pages

| Page | URL | What it shows |
|---|---|---|
| Dashboard | / | Controller status, and the overall health and sync state of the fleet |
| Devices | /devices | Search, health and sync filters, sortable table, per-device actions, check all |
| Onboard | /devices/new | Onboard a device by IP over gRPC |
| Device | /devices/:id | Identity, status, desired configuration and the online and offline timeline |
| Edit | /devices/:id/edit | Edit the configuration (the management IP is read-only) |
| Events | /events | Every status change across all devices, paged, filtered by type or device |
| Health checks | /echoes | Every gRPC echo with its result and latency |
| Database | /database | The controller database and every device database, cross-verified field by field |

Typical use:

1. Open Onboard, enter a device IP (for example 172.28.0.11) and submit. The device's identity is read over gRPC.
2. Open the device and choose Edit configuration. Name, MAC address, SSID, VLAN ID, location and type are pushed
   to the device immediately.
3. On Database, check that the controller's copy and the device's own copy match. Use Sync now if they differ.
4. Use Check now for an immediate health check. Events shows the history of every change.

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
| GET | /api/devices/{id}/history | Status history, newest first, paged: `?limit=10&offset=0` returns `{items, total, limit, offset}` |
| GET | /api/devices/{id}/verify | One device: controller record against the device's own stored configuration |
| GET | /api/events | Events across all devices, paged, filter with `status` and `device` |
| GET | /api/echoes | Recent health echoes (result, latency, scheduled or manual), paged |
| GET | /api/database | Controller database facts and a cross-check of every device database |
| GET | /api/discovery | Probe the configured lab device IPs over gRPC (nothing is saved) |
| GET | /api/summary | Device counts by health and sync status |
| GET | /api/monitor | State of the background monitor |
| GET | /api/controller | Status of the controller itself: uptime, database, monitor |
| GET | /healthz | Controller health check |

Status codes: 201 created, 204 deleted, 400 immutable IP, 404 unknown device, 409 duplicate IP or `DEVICE_ID`,
422 validation error, 502 device unreachable, 504 device timeout. Errors are JSON:
`{"error": "...", "detail": "..."}`.

## gRPC contract

`proto/device.proto` defines `DeviceService`: `GetDeviceInfo`, `ApplyConfiguration`, `GetConfiguration` and
`Echo`. Only the `.proto` file is committed. Python stubs are generated while the Docker images build.

A device accepts a configuration with a newer version, treats the same version as a no-op and rejects an older
one, so retrying a push is always safe.

## Configuration

Ports, intervals, timeouts and device identities are not hardcoded. The controller and the devices read them
from environment variables, which are set in `docker-compose.yml`.

## Tests

    ./scripts/test.sh                  # unit and gRPC integration tests for controller and devices (runs in Docker)
    ./scripts/e2e.sh                   # end-to-end demonstration against the running stack (about 3 minutes)
    ./scripts/demo-reset.sh            # wipe all data and start everything clean
    ./scripts/verify-clean-clone.sh    # clone the repository from GitHub and run everything there from scratch

- Controller unit tests cover CRUD, validation, onboarding, config push, health transitions, pagination and the
  database report.
- Controller integration tests run the real gRPC client against a real gRPC server: timeouts, unreachable
  devices, config push, and a full failure and recovery cycle.
- Device tests start a real gRPC server on a temporary SQLite file.
- `e2e.sh` runs the full demonstration: onboarding (including a bad IP), config push checked in both databases,
  periodic echo, stopping a device until it is offline, a config change while offline, restart and automatic
  re-sync, and persistence across a restart.

## Project layout

    proto/device.proto        the gRPC contract
    controller/app/           routes/  API layer (HTTP only)
                              services.py  business rules
                              repository.py  all SQL
                              grpc_client.py  the only file that imports grpc
                              health.py, monitor.py  health rules and the background task
                              echolog.py, locks.py  in-memory echo log, per-device locks
                              schemas.py  Pydantic validation
    controller/tests/         unit tests, integration/ for real gRPC
    device/app/               gRPC server, SQLite store, CLI for manual calls
    frontend/src/             React dashboard: pages/, components/, context/, hooks/
                              (api.js is the only file that calls the controller)
    scripts/                  test.sh, e2e.sh, demo-reset.sh, verify-clean-clone.sh
    docker-compose.yml        all services, static IPs, volumes, healthchecks

## Known limitations

- gRPC uses plaintext (no TLS) and the REST API has no authentication. Fine for a lab network, not for production.
- The controller opens a new gRPC channel for each call. This is simple and fine for five devices, but a larger
  system should reuse channels.
- The monitor runs inside the controller process. Running several controller replicas would need a leader or a
  shared scheduler.
- SQLite allows one writer at a time. This is enough here, and the controller uses WAL mode and short transactions.
- The dashboard polls every 10 seconds instead of receiving pushed updates.
- The echo log shown on Health checks is kept in memory (last 500 checks) and is cleared when the controller
  restarts. Status changes are permanent: they are stored in SQLite and listed under Events.
- A device configuration is replaced as a whole. There is no partial update or config history, only status
  history.
- Container IPs are not reachable from the macOS host (Docker Desktop runs in a VM), so use the dashboard or
  `docker compose exec` to reach devices.
- The containers run as root, which is acceptable for a lab but not for production.
- The UI has no automated tests. The API it calls is covered by the controller tests and `e2e.sh`.
EOF
