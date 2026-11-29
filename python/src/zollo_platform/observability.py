"""Logs and metrics every app exposes the same way (pattern P6).

    install_observability(app, service="navi")

* **Logs**: one JSON object per line on stdout (Alloy ships them to Loki), with
  `request_id`, plus one `request` line per HTTP request (method, route, status,
  duration). uvicorn's own access log is turned off in JSON mode to avoid doubles.
  `?key=` values (API keys from URL-only MCP clients) never reach a log line.
* **Request id**: taken from an incoming `X-Request-ID` header or generated, and
  returned on the response.
* **Metrics**: Prometheus text at `GET /metrics` (not in the OpenAPI schema):
  `http_requests_total{method,route,status}`, `http_request_duration_seconds{method,route}`
  and `http_requests_in_progress`, labelled by the route template (`/api/pages/{handle}`),
  never the raw path, so label cardinality stays bounded.
"""

from __future__ import annotations

import contextvars
import json
import logging
import re
import sys
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)

_REQUEST_ID_HEADER = b"x-request-id"
_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_UNMATCHED = "unmatched"

REQUESTS = Counter("http_requests_total", "HTTP requests handled.", ["service", "method", "route", "status"])
DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ["service", "method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)
IN_PROGRESS = Gauge(
    "http_requests_in_progress", "HTTP requests being handled.", ["service"], multiprocess_mode="livesum"
)


# --------------------------------------------------------------------------- logging


class RedactQueryParams(logging.Filter):
    """Replace the values of the given query parameters in log messages and args."""

    def __init__(self, names: tuple[str, ...] = ("key",)) -> None:
        super().__init__()
        alt = "|".join(re.escape(n) for n in names)
        self._pattern = re.compile(rf"([?&](?:{alt})=)[^&\s\"]*")

    def _sub(self, value: Any) -> Any:
        return self._pattern.sub(r"\1[redacted]", value) if isinstance(value, str) else value

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(self._sub(a) for a in record.args)
        elif isinstance(record.args, dict):
            record.args = {k: self._sub(v) for k, v in record.args.items()}
        record.msg = self._sub(record.msg)
        return True


_STANDARD_ATTRS = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName"}


class JsonFormatter(logging.Formatter):
    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        out: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "service": self.service,
            "message": record.getMessage(),
        }
        request_id = request_id_var.get()
        if request_id:
            out["request_id"] = request_id
        for key, value in vars(record).items():
            if key not in _STANDARD_ATTRS and not key.startswith("_"):
                out[key] = value
        if record.exc_info:
            out["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(out, default=str, ensure_ascii=False)


class _StdoutHandler(logging.StreamHandler):
    """Writes to whatever `sys.stdout` is at the time (test capture, reloaders)."""

    @property
    def stream(self):  # type: ignore[override]
        return sys.stdout

    @stream.setter
    def stream(self, _value) -> None:
        pass


def configure_logging(
    service: str,
    *,
    json_logs: bool = True,
    level: str = "INFO",
    redact_query_params: tuple[str, ...] = ("key",),
) -> None:
    """Route the root and uvicorn loggers through one stdout handler."""
    handler = _StdoutHandler()
    if json_logs:
        handler.setFormatter(JsonFormatter(service))
    else:
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    handler.addFilter(RedactQueryParams(redact_query_params))

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers = []
        logger.propagate = True
    # Our middleware writes one structured line per request instead.
    logging.getLogger("uvicorn.access").disabled = json_logs
    # The in-process MCP calls and outbound clients would log every request at INFO.
    for name in ("httpx", "httpx2", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


# --------------------------------------------------------------------------- middleware


def _route_template(scope: Scope) -> str:
    # FastAPI versions that keep included routers nested set scope["route"] to the inner
    # route (its path lacks the routers' prefixes) and record the full template here.
    context = (scope.get("fastapi") or {}).get("effective_route_context")
    full = getattr(context, "path_format", None)
    if isinstance(full, str) and full:
        return full
    # Otherwise FastAPI routes set scope["route"]; for plain Starlette routes (e.g. /mcp)
    # find the matched route by its endpoint.
    route = scope.get("route")
    if route is None and scope.get("endpoint") is not None:
        app = scope.get("app")
        for candidate in getattr(getattr(app, "router", None), "routes", ()):
            if getattr(candidate, "endpoint", None) is scope["endpoint"]:
                route = candidate
                break
    path = getattr(route, "path", None)
    return path if isinstance(path, str) and path else _UNMATCHED


class ObservabilityMiddleware:
    """Request id, one access log line and Prometheus metrics per HTTP request."""

    def __init__(self, app: ASGIApp, *, service: str, skip_paths: tuple[str, ...] = ()) -> None:
        self.app = app
        self.service = service
        self.skip_paths = set(skip_paths)
        self.log = logging.getLogger("zollo.access")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = dict(scope.get("headers") or []).get(_REQUEST_ID_HEADER, b"").decode("latin-1")
        request_id = incoming if _SAFE_REQUEST_ID.match(incoming) else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        status = 500
        start = time.perf_counter()

        async def send_wrapper(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = [h for h in message.get("headers", []) if h[0].lower() != _REQUEST_ID_HEADER]
                headers.append((_REQUEST_ID_HEADER, request_id.encode()))
                message = {**message, "headers": headers}
            await send(message)

        IN_PROGRESS.labels(self.service).inc()
        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            IN_PROGRESS.labels(self.service).dec()
            elapsed = time.perf_counter() - start
            method = scope.get("method", "")
            route = _route_template(scope)
            if scope.get("path") not in self.skip_paths:
                REQUESTS.labels(self.service, method, route, str(status)).inc()
                DURATION.labels(self.service, method, route).observe(elapsed)
                self.log.info(
                    "request",
                    extra={
                        "method": method,
                        "route": route,
                        "path": scope.get("path"),
                        "status": status,
                        # The peer address (the real client behind uvicorn --proxy-headers).
                        "client": (scope.get("client") or ("", 0))[0],
                        "duration_ms": round(elapsed * 1000, 1),
                    },
                )
            request_id_var.reset(token)


def install_observability(
    app: FastAPI,
    *,
    service: str,
    json_logs: bool = True,
    log_level: str = "INFO",
    metrics_path: str = "/metrics",
    quiet_paths: tuple[str, ...] = ("/api/health", "/api/health/ready"),
) -> None:
    """JSON logging, request ids, access logs and `/metrics` for `app`.

    `quiet_paths` (the probes Kubernetes calls every few seconds) are neither logged
    nor counted.
    """
    configure_logging(service, json_logs=json_logs, level=log_level)

    async def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    app.add_api_route(metrics_path, metrics, methods=["GET"], include_in_schema=False)
    app.add_middleware(ObservabilityMiddleware, service=service, skip_paths=(metrics_path, *quiet_paths))
