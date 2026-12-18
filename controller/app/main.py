import asyncio
import contextlib
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import get_settings
from .db import init_db
from .errors import AppError
from .monitor import HealthMonitor
from .routes import devices, system

log = logging.getLogger("controller")


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s level=%(levelname)s logger=%(name)s %(message)s",
    )

    @asynccontextmanager
    async def lifespan(_app):
        cfg = get_settings()
        init_db()
        monitor = HealthMonitor(cfg)
        _app.state.monitor = monitor
        _app.state.started_at = time.time()
        task = asyncio.create_task(monitor.run()) if cfg.monitor_enabled else None
        log.info("event=startup db_path=%s monitor=%s", cfg.db_path, cfg.monitor_enabled)
        try:
            yield
        finally:
            if task:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            log.info("event=shutdown")

    app = FastAPI(title="WLAN Controller API", version="0.2.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                       allow_methods=["*"], allow_headers=["*"])

    @app.middleware("http")
    async def access_log(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        log.info("event=request method=%s path=%s status=%s ms=%.1f", request.method,
                 request.url.path, response.status_code, (time.perf_counter() - start) * 1000)
        return response

    @app.exception_handler(AppError)
    async def app_error(_req, exc: AppError):
        return JSONResponse(status_code=exc.status_code,
                            content={"error": exc.error, "detail": exc.detail})

    @app.exception_handler(RequestValidationError)
    async def validation_error(_req, exc: RequestValidationError):
        detail = [{"field": ".".join(str(p) for p in e["loc"][1:]) or "body", "message": e["msg"]}
                  for e in exc.errors()]
        return JSONResponse(status_code=422, content={"error": "validation_error", "detail": detail})

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_req, exc: StarletteHTTPException):
        return JSONResponse(status_code=exc.status_code,
                            content={"error": "http_error", "detail": exc.detail})

    @app.exception_handler(Exception)
    async def unhandled(_req, exc: Exception):
        log.exception("event=unhandled_error")
        return JSONResponse(status_code=500,
                            content={"error": "internal_error", "detail": "Unexpected server error"})

    app.include_router(system.router)
    app.include_router(devices.router)
    return app


app = create_app()
