"""Shared bootstrap for FuzeFront Python telemetry in FuzeAgent services."""

from __future__ import annotations

import atexit
import contextvars
import logging
import os
from typing import Any

from fuzefront_telemetry import (
    TelemetryASGIMiddleware,
    get_logger,
    init_telemetry,
    with_trace_context,
)

_request_logger: contextvars.ContextVar[Any | None] = contextvars.ContextVar(
    "fuzeagent_request_logger", default=None
)


def get_request_logger(**bindings: Any) -> Any:
    """Return a service logger bound to the active HTTP request, when present."""
    logger = _request_logger.get()
    if logger is None:
        logger = get_logger(service=os.getenv("OTEL_SERVICE_NAME", "fuzeagent"))
    return logger.bind(**bindings) if bindings else logger


class _StructuredHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            fields: dict[str, Any] = {"logger": record.name}
            if record.exc_info:
                fields["exception"] = self.format(record)
            logger = _request_logger.get() or get_logger(
                service=os.getenv("OTEL_SERVICE_NAME", "fuzeagent")
            )
            method = (
                logger.error
                if record.levelno >= logging.ERROR
                else (
                    logger.warning
                    if record.levelno >= logging.WARNING
                    else logger.info if record.levelno >= logging.INFO else logger.debug
                )
            )
            method(fields, record.getMessage())
        except Exception:
            self.handleError(record)


class _RequestContext:
    """Bind the telemetry middleware's request IDs for stdlib logs in handlers."""

    def __init__(self, app: Any):
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        token = _request_logger.set(with_trace_context(get_logger(), scope))
        try:
            await self.app(scope, receive, send)
        finally:
            _request_logger.reset(token)


def configure_telemetry(service_name: str) -> Any:
    """Initialize tracing and route existing Python logging through the family logger."""
    os.environ.setdefault("OTEL_SERVICE_NAME", service_name)
    level = os.getenv("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(level=level, handlers=[_StructuredHandler()], force=True)
    handle = init_telemetry(service_name=os.getenv("OTEL_SERVICE_NAME", service_name))
    atexit.register(handle.shutdown)
    return handle


class _InstrumentedASGI(TelemetryASGIMiddleware):
    def __getattr__(self, name: str) -> Any:
        request_context = self.__dict__.get("app")
        fastapi_app = getattr(request_context, "app", None)
        if fastapi_app is None:
            raise AttributeError(name)
        return getattr(fastapi_app, name)


def instrument_asgi(app: Any) -> TelemetryASGIMiddleware:
    # Keep FastAPI's introspection and test hooks available on the exported app
    # while the wrapper is the ASGI entrypoint Uvicorn serves.
    return _InstrumentedASGI(_RequestContext(app))
