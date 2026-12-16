import logging
import signal

from .config import get_settings
from .db import DeviceStore
from .server import create_server

log = logging.getLogger("device")


def main() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s level=%(levelname)s logger=%(name)s %(message)s")
    store = DeviceStore(settings.db_path, settings.device_id)
    store.init()
    server, port = create_server(settings, store)
    server.start()
    log.info("event=device_started device_id=%s port=%s db=%s config_version=%s",
             settings.device_id, port, settings.db_path, store.get_config()["version"])

    def stop(*_):
        log.info("event=device_stopping")
        server.stop(grace=5)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    server.wait_for_termination()
    log.info("event=device_stopped")


if __name__ == "__main__":
    main()
