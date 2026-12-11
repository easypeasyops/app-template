import json

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind
from pytest import CaptureFixture, MonkeyPatch
from starlette.testclient import TestClient

from app import main
from app.logs import configure_logging
from app.tracing import SERVICE_NAME, traced, tracer_provider_from_env

TRACE_ID = "4bf92f3577b34da6a3ce929d0e0e4736"


def _traced_client() -> tuple[TestClient, InMemorySpanExporter]:
    spans = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(spans))
    return TestClient(traced(main.app, provider)), spans


def test_no_endpoint_no_tracing(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    assert tracer_provider_from_env() is None
    assert traced(main.app, None) is main.app


def test_an_endpoint_names_the_service(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://127.0.0.1:4318")
    provider = tracer_provider_from_env()
    assert provider is not None
    assert provider.resource.attributes["service.name"] == SERVICE_NAME
    provider.shutdown()


def test_a_request_continues_the_callers_trace() -> None:
    client, spans = _traced_client()
    traceparent = f"00-{TRACE_ID}-00f067aa0ba902b7-01"
    assert client.get("/", headers={"traceparent": traceparent}).status_code == 200
    (span,) = spans.get_finished_spans()
    assert span.context is not None
    assert format(span.context.trace_id, "032x") == TRACE_ID
    assert span.kind == SpanKind.SERVER


def test_the_access_line_carries_the_spans_trace_id(capsys: CaptureFixture[str]) -> None:
    """The line is logged inside the span, so Grafana can join the two on trace_id."""
    configure_logging()
    client, spans = _traced_client()
    client.get("/", headers={"traceparent": f"00-{TRACE_ID}-00f067aa0ba902b7-01"})
    (span,) = spans.get_finished_spans()
    assert span.context is not None
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    (line,) = [entry for entry in lines if entry["msg"] == "request"]
    assert line["trace_id"] == TRACE_ID
    assert line["span_id"] == format(span.context.span_id, "016x")


def test_no_span_no_trace_id(capsys: CaptureFixture[str]) -> None:
    configure_logging()
    TestClient(main.app).get("/")
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    (line,) = [entry for entry in lines if entry["msg"] == "request"]
    assert {"trace_id", "span_id"}.isdisjoint(line)


def test_probes_get_no_span() -> None:
    client, spans = _traced_client()
    client.get("/healthz")
    client.get("/readyz")
    assert spans.get_finished_spans() == ()
