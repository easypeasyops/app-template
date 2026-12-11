"""Logs: one JSON object per line on stdout, the shape the platform's log collector takes
apart (its RUNBOOK, Logs): `ts` becomes the line's time, `msg` its message, and every other
key (`level`, `request_id`, `route`, `status`...) a field to search by. Each line logged
while a request is served carries that request's ID, so one query finds them all. Where the
app sends spans (app/tracing.py), a line logged inside the request's span also carries its
`trace_id` and `span_id`: Grafana links a trace to those lines and a line back to its trace
(the platform's RUNBOOK, Follow one request).
"""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any, Final

from opentelemetry import trace

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_STANDARD_ATTRS: Final = frozenset(
    vars(logging.LogRecord("", 0, "", 0, "", None, None)).keys()
    | {"message", "asctime", "color_message"}  # uvicorn adds an ANSI-colored copy of msg
)


class JsonFormatter(logging.Formatter):
    """One JSON object per line. Fields passed with `extra=` become top-level keys."""

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if (request_id := request_id_var.get()) is not None:
            entry["request_id"] = request_id
        # No span (no provider, a probe, outside a request): an invalid context, no keys.
        span = trace.get_current_span().get_span_context()
        if span.is_valid:
            entry["trace_id"] = format(span.trace_id, "032x")
            entry["span_id"] = format(span.span_id, "016x")
        for key, value in vars(record).items():
            if key not in _STANDARD_ATTRS and not key.startswith("_"):
                entry[key] = value
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    """Every logger, uvicorn's too, through one JSON handler on stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(name).handlers.clear()
        logging.getLogger(name).propagate = True
    # The app's own access log (app.main) has the route and the request ID instead.
    logging.getLogger("uvicorn.access").disabled = True
