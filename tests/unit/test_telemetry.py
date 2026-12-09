"""OTel telemetry: spans, metrics, propagation, redaction (M5.1 RED)."""

from opentelemetry import trace
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from retailops.infrastructure.telemetry import (
    SEMCONV_VERSION,
    configure_meter,
    configure_tracing,
    inject_trace_context,
    record_generation,
    record_run_metrics,
    sanitize_attributes,
)


def _provider(exporter: InMemorySpanExporter) -> TracerProvider:
    return configure_tracing(
        service_name="retailops-test",
        span_exporter=exporter,
        resource=Resource.create({"service.name": "retailops-test"}),
    )


def test_generation_span_attributes_and_unknown_usage() -> None:
    exporter = InMemorySpanExporter()
    tracer = _provider(exporter).get_tracer("test")

    result = record_generation(
        tracer,
        provider_name="fake",
        model="fake-model-1",
        usage=None,
        latency_ms=12,
        prompt_secret="Bearer super-secret-token",
    )
    assert result is not None

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    attrs = dict(spans[0].attributes or {})
    assert attrs["gen_ai.provider.name"] == "fake"
    assert attrs["gen_ai.request.model"] == "fake-model-1"
    assert attrs["retailops.usage_known"] is False
    assert "gen_ai.usage.input_tokens" not in attrs
    assert "super-secret-token" not in str(attrs)
    assert spans[0].resource.attributes["retailops.semconv_version"] == SEMCONV_VERSION


def test_generation_span_with_usage() -> None:
    exporter = InMemorySpanExporter()
    tracer = _provider(exporter).get_tracer("test")
    from retailops.providers.base import Usage

    record_generation(
        tracer,
        provider_name="openai",
        model="gpt-test",
        usage=Usage(input_tokens=10, output_tokens=5),
        latency_ms=42,
    )
    attrs = dict(exporter.get_finished_spans()[0].attributes or {})
    assert attrs["gen_ai.usage.input_tokens"] == 10
    assert attrs["gen_ai.usage.output_tokens"] == 5
    assert attrs["retailops.usage_known"] is True


def test_sanitize_attributes_redacts_secrets() -> None:
    cleaned = sanitize_attributes(
        {"api_key": "sk-live-123", "note": "Bearer abc.def", "count": 3}
    )
    assert cleaned["api_key"] == "[REDACTED]"
    assert "abc.def" not in cleaned["note"]
    assert cleaned["count"] == 3


def test_trace_context_inject_extract_roundtrip() -> None:
    exporter = InMemorySpanExporter()
    provider = _provider(exporter)
    tracer = provider.get_tracer("test")
    carrier: dict[str, str] = {}
    with tracer.start_as_current_span("parent") as span:
        inject_trace_context(carrier)
        parent_trace_id = span.get_span_context().trace_id
    assert "traceparent" in carrier

    from opentelemetry.propagate import extract

    ctx = extract(carrier)
    with tracer.start_as_current_span("child", context=ctx) as child:
        assert child.get_span_context().trace_id == parent_trace_id


def test_run_metrics_sample() -> None:
    reader = InMemoryMetricReader()
    meter_provider = MeterProvider(metric_readers=[reader])
    meter = configure_meter(meter_provider)
    record_run_metrics(
        meter, status="COMPLETED", duration_ms=25, tool_calls=3, total_tokens=120
    )
    data = reader.get_metrics_data()
    assert data is not None
    names = {
        metric.name
        for resource_metrics in data.resource_metrics
        for scope in resource_metrics.scope_metrics
        for metric in scope.metrics
    }
    assert {"retailops.runs_total", "retailops.run.duration_ms", "retailops.tool_calls_total"} <= names


def test_global_tracer_fallback_does_not_crash() -> None:
    tracer = trace.get_tracer("retailops.test")
    record_generation(
        tracer, provider_name="fake", model="m", usage=None, latency_ms=1
    )
