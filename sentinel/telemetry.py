import os

from opentelemetry import trace
from prometheus_client import Counter, Histogram

if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider()
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)


def span(name):
    return trace.get_tracer("sentinel").start_as_current_span(
        name, record_exception=False, set_status_on_exception=False
    )


latency = Histogram("sentinel_generation_seconds", "Attempt latency")
calls = Counter("sentinel_calls", "Inference attempts")
failed = Counter("sentinel_failures", "Failed attempts")
retries = Counter("sentinel_retries", "Retried calls")
tokens = Counter("sentinel_tokens", "Prompt and completion tokens")
routes = Counter("sentinel_routes", "Decisions", ["route"])
