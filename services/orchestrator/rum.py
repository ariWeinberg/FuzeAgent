"""Bounded, privacy-conscious browser RUM beacon ingestion."""

from __future__ import annotations

import json
import re
import time
from collections import OrderedDict
from typing import Any

from fastapi import APIRouter, Request, Response
from fuzefront_telemetry import redact

try:
    from telemetry_support import get_request_logger
except ImportError:
    from .telemetry_support import get_request_logger

router = APIRouter()
_WINDOW_SECONDS = 60
_LIMIT_PER_WINDOW = 120
_MAX_BODY = 64 * 1024
_MAX_EVENTS = 50
_MAX_ATTRS = 4096
_requests: OrderedDict[str, tuple[int, int]] = OrderedDict()
_EMAIL = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I)


def _scrub(value: Any, depth: int = 0) -> Any:
    if depth >= 8:
        return "[TRUNCATED]"
    if isinstance(value, str):
        value = re.sub(r"(?i)bearer\s+[A-Za-z0-9._~+/-]+=*", "[REDACTED]", value)
        return _EMAIL.sub("[REDACTED]", value)[:2048]
    if isinstance(value, list):
        return [_scrub(item, depth + 1) for item in value[:100]]
    if isinstance(value, dict):
        return {
            str(key)[:128]: _scrub(item, depth + 1)
            for key, item in list(value.items())[:100]
        }
    return value


def _valid_event(event: Any) -> bool:
    return (
        isinstance(event, dict)
        and event.get("type") in {"web-vital", "navigation", "resource", "error", "log"}
        and isinstance(event.get("ts"), (int, float))
        and isinstance(event.get("name"), str)
    )


@router.post("/api/v1/rum", status_code=204)
async def ingest_rum(request: Request) -> Response:
    """Accept anonymous browser beacons; never persist or echo client payloads."""
    client_ip = request.client.host if request.client else "unknown"
    now = int(time.time())
    window, count = _requests.get(client_ip, (now, 0))
    if now - window >= _WINDOW_SECONDS:
        window, count = now, 0
    if count >= _LIMIT_PER_WINDOW:
        _requests[client_ip] = (window, count)
        return Response(status_code=429)
    _requests[client_ip] = (window, count + 1)
    _requests.move_to_end(client_ip)
    while len(_requests) > 10_000:
        _requests.popitem(last=False)

    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > _MAX_BODY:
            return Response(status_code=413)
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return Response(status_code=400)
    if (
        not isinstance(payload, dict)
        or payload.get("v") != 1
        or not isinstance(payload.get("events"), list)
    ):
        return Response(status_code=400)
    if len(payload["events"]) > 500 or any(
        not _valid_event(event) for event in payload["events"]
    ):
        return Response(status_code=400)
    if any(not isinstance(event.get("attrs", {}), dict) for event in payload["events"]):
        return Response(status_code=400)

    logger = get_request_logger(service="fuzeagent-orchestrator")
    session_id = str(payload.get("session_id", ""))[:128]
    for event in payload["events"][:_MAX_EVENTS]:
        attrs = event.get("attrs", {})
        try:
            encoded_attrs = json.dumps(attrs, separators=(",", ":")).encode("utf-8")
            if len(encoded_attrs) > _MAX_ATTRS:
                attrs = {"truncated": True}
        except (TypeError, ValueError):
            attrs = {"truncated": True}
        record = {
            "source": "rum",
            "clientService": str(payload.get("service", "unknown"))[:128],
            "release": str(payload.get("release", ""))[:128],
            "session_id": session_id,
            "event": _scrub({**event, "attrs": attrs}),
        }
        logger.info(redact(record), "browser rum event")
    return Response(status_code=204)
