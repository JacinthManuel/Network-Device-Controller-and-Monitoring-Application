"""Background health monitor: an asyncio task that echoes every device on a timer."""
import asyncio
import logging
import time
from datetime import datetime, timezone

from . import db, health
from . import repository as repo
from .config import Settings
from .grpc_client import DeviceClient

log = logging.getLogger("controller.monitor")


class HealthMonitor:
    def __init__(self, settings: Settings, client=None):
        self.settings = settings
        self.client = client or DeviceClient(settings.device_grpc_port, settings.echo_timeout_s)
        self.cycles = 0
        self.last_cycle_at = None
        self.last_cycle_ms = None
        self.running = False

    def status(self) -> dict:
        s = self.settings
        return {
            "enabled": s.monitor_enabled, "running": self.running,
            "interval_s": s.echo_interval_s, "timeout_s": s.echo_timeout_s,
            "offline_after_failures": s.offline_after_failures,
            "cycles": self.cycles, "last_cycle_at": self.last_cycle_at,
            "last_cycle_ms": self.last_cycle_ms,
        }

    def _device_ids(self) -> list:
        conn = db.connect()
        try:
            return repo.list_device_ids(conn)
        finally:
            conn.close()

    def _check_one(self, pk: int) -> None:
        conn = db.connect()  # each worker thread uses its own SQLite connection
        try:
            health.check_device(conn, pk, self.client, self.settings.offline_after_failures)
        finally:
            conn.close()

    async def run_once(self) -> None:
        """One sweep: all devices are checked at the same time, so one dead device never delays the rest."""
        started = time.perf_counter()
        ids = await asyncio.to_thread(self._device_ids)
        results = await asyncio.gather(
            *(asyncio.to_thread(self._check_one, pk) for pk in ids), return_exceptions=True)
        for pk, result in zip(ids, results):
            if isinstance(result, Exception):
                log.error("event=health_check_error id=%s error=%r", pk, result)
        self.cycles += 1
        self.last_cycle_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.last_cycle_ms = int((time.perf_counter() - started) * 1000)
        log.info("event=health_cycle devices=%s ms=%s", len(ids), self.last_cycle_ms)

    async def run(self) -> None:
        self.running = True
        log.info("event=monitor_started interval_s=%s timeout_s=%s offline_after=%s",
                 self.settings.echo_interval_s, self.settings.echo_timeout_s,
                 self.settings.offline_after_failures)
        try:
            while True:
                try:
                    await self.run_once()
                except Exception:
                    log.exception("event=health_cycle_failed")
                await asyncio.sleep(self.settings.echo_interval_s)
        finally:
            self.running = False
            log.info("event=monitor_stopped")
