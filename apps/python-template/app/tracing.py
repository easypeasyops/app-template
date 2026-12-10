"""Traces: one span per request, sent over OTLP/HTTP, only when OTEL_EXPORTER_OTLP_ENDPOINT is
set. The platform sets it to its collector where traces run (the service chart's
`otel.endpoint`, which deploy/service/values.yaml passes on); elsewhere, and in tests, the
app sends nothing and needs no collector. The exporter reads the other standard OTEL_*
variables itself (OTEL_RESOURCE_ATTRIBUTES adds the environment).

A request that comes with a W3C `traceparent` header continues that trace, so a caller can
find the app's span by a trace ID it chose.
"""

import os
from typing import Final

from opentelemetry.instrumentation.asgi import OpenTelemetryMiddleware
from opentelemetry.sdk.trace import TracerProvider
from starlette.types import ASGIApp

SERVICE_NAME: Final = "python-template"


def tracer_provider_from_env() -> TracerProvider | None:
    """A provider exporting over OTLP/HTTP if OTEL_EXPORTER_OTLP_ENDPOINT is set, else None.
    Its spans are batched; the provider flushes them when the process exits."""
    if not os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return None

    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create({"service.name": SERVICE_NAME}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    return provider


def traced(app: ASGIApp, provider: TracerProvider | None) -> ASGIApp:
    """The app inside a span per request, or the app as it is without a provider. Probes get
    no span (they would drown the requests), nor does each ASGI message (`send`, `receive`:
    three times the spans, nothing to learn from them)."""
    if provider is None:
        return app
    return OpenTelemetryMiddleware(
        app,
        excluded_urls="healthz,readyz",
        exclude_spans=["send", "receive"],
        tracer_provider=provider,
    )
