"""OpenTelemetry tracing + metrics (ADR-009).

Conventions are pinned: the semantic-conventions package version is recorded
as a resource attribute on every provider. GenAI attributes follow that pinned
revision and are treated as unstable (additive only). Prompt/content text is
never recorded as span attributes; secrets are redacted defensively if a
caller passes them anyway. Missing usage is recorded as unknown, never
fabricated.
"""

from importlib import metadata
from typing import Any

from opentelemetry import propagate, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.metrics import Meter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import (
    ConsoleMetricExporter,
    PeriodicExportingMetricReader,
)
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
)

from retailops.infrastructure.redaction import redact, redact_text

SEMCONV_VERSION = metadata.version("opentelemetry-semantic-conventions")


def _resource(service_name: str, extra: dict[str, Any] | None = None) -> Resource:
    attributes: dict[str, Any] = {
        "service.name": service_name,
        "service.version": "0.1.0",
        "retailops.semconv_version": SEMCONV_VERSION,
    }
    if extra:
        attributes.update(extra)
    return Resource.create(attributes)


def configure_tracing(
    *,
    service_name: str = "retailops-ai",
    endpoint: str | None = None,
    console: bool = False,
    span_exporter: Any = None,
    resource: Resource | None = None,
) -> TracerProvider:
    base_resource = _resource(service_name)
    effective_resource = (
        base_resource.merge(resource) if resource is not None else base_resource
    )
    provider = TracerProvider(resource=effective_resource)
    if span_exporter is not None:
        provider.add_span_processor(SimpleSpanProcessor(span_exporter))
    elif endpoint:
        traces_endpoint = (
            endpoint
            if endpoint.rstrip("/").endswith("/v1/traces")
            else f"{endpoint.rstrip('/')}/v1/traces"
        )
        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=traces_endpoint))
        )
    elif console:
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    return provider


def setup_global_tracing(
    *,
    service_name: str = "retailops-ai",
    endpoint: str | None = None,
    console: bool = False,
) -> TracerProvider:
    """Configure and register the global tracer provider (once per process)."""
    provider = configure_tracing(
        service_name=service_name, endpoint=endpoint, console=console
    )
    from opentelemetry.trace import ProxyTracerProvider

    if isinstance(trace.get_tracer_provider(), ProxyTracerProvider):
        trace.set_tracer_provider(provider)
    return provider


def configure_meter(meter_provider: MeterProvider) -> Meter:
    return meter_provider.get_meter("retailops")


def make_meter_provider(
    *, endpoint: str | None = None, console: bool = False
) -> MeterProvider:
    readers = []
    if endpoint:
        metrics_endpoint = (
            endpoint
            if endpoint.rstrip("/").endswith("/v1/metrics")
            else f"{endpoint.rstrip('/')}/v1/metrics"
        )
        readers.append(
            PeriodicExportingMetricReader(OTLPMetricExporter(endpoint=metrics_endpoint))
        )
    elif console:
        readers.append(PeriodicExportingMetricReader(ConsoleMetricExporter()))
    return MeterProvider(metric_readers=readers, resource=_resource("retailops-ai"))


def sanitize_attributes(attributes: dict[str, Any]) -> dict[str, Any]:
    cleaned = redact(attributes)
    out: dict[str, Any] = {}
    for key, value in cleaned.items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            out[key] = value
        elif isinstance(value, list) and all(
            isinstance(item, (str, int, float, bool)) for item in value
        ):
            out[key] = value
        else:
            out[key] = redact_text(str(value))
    return out


def record_generation(
    tracer: Any,
    *,
    provider_name: str,
    model: str,
    usage: Any = None,
    latency_ms: int = 0,
    outcome: str | None = None,
    prompt_secret: str | None = None,
) -> Any:
    """Record one generation span. Prompt content is never recorded."""
    del prompt_secret  # deliberately unused: prompts are never span attributes
    attributes: dict[str, Any] = {
        "gen_ai.provider.name": provider_name,
        "gen_ai.request.model": model,
        "gen_ai.response.model": model,
        "retailops.latency_ms": latency_ms,
        "retailops.usage_known": usage is not None
        and getattr(usage, "input_tokens", None) is not None
        and getattr(usage, "output_tokens", None) is not None,
    }
    if outcome is not None:
        attributes["retailops.outcome"] = outcome
    with tracer.start_as_current_span(
        "gen_ai.chat", attributes=sanitize_attributes(attributes)
    ) as span:
        if attributes["retailops.usage_known"]:
            span.set_attribute("gen_ai.usage.input_tokens", int(usage.input_tokens))
            span.set_attribute("gen_ai.usage.output_tokens", int(usage.output_tokens))
        return span


_instruments: dict[int, Any] = {}


def _get_instruments(meter: Meter) -> Any:
    key = id(meter)
    if key not in _instruments:
        _instruments[key] = (
            meter.create_counter("retailops.runs_total"),
            meter.create_histogram("retailops.run.duration_ms", unit="ms"),
            meter.create_counter("retailops.tool_calls_total"),
            meter.create_histogram("retailops.generation.tokens", unit="By"),
        )
    return _instruments[key]


def record_run_metrics(
    meter: Meter,
    *,
    status: str,
    duration_ms: float,
    tool_calls: int,
    total_tokens: int,
) -> None:
    runs_total, duration_histogram, tool_calls_total, tokens_histogram = (
        _get_instruments(meter)
    )
    runs_total.add(1, {"status": status})
    duration_histogram.record(duration_ms, {"status": status})
    tool_calls_total.add(tool_calls, {"status": status})
    tokens_histogram.record(total_tokens, {"status": status})


def inject_trace_context(carrier: dict[str, str]) -> None:
    propagate.inject(carrier)


def extract_trace_context(carrier: dict[str, str]) -> Any:
    return propagate.extract(carrier)


def instrument_fastapi_app(
    app: Any, tracer_provider: TracerProvider, meter_provider: MeterProvider
) -> None:
    FastAPIInstrumentor().instrument_app(  # type: ignore[no-untyped-call]
        app, tracer_provider=tracer_provider, meter_provider=meter_provider
    )
