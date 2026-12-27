"""Configure OpenTelemetry export. Langfuse accepts OTLP, so it needs no SDK of its own."""

from __future__ import annotations

from ..config import Settings


def configure_tracing(settings: Settings) -> bool:
    """Install an exporter for each configured destination. Returns False when there are none."""
    targets: list[tuple[str, dict[str, str]]] = []
    if settings.otlp_endpoint:
        targets.append((traces_url(settings.otlp_endpoint), {}))
    if settings.langfuse_host:
        targets.append(langfuse_target(settings))
    if not targets:
        return False

    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import (  # type: ignore[import-not-found,unused-ignore]
        OTLPSpanExporter,
    )
    from opentelemetry.sdk.resources import Resource  # type: ignore[import-not-found,unused-ignore]
    from opentelemetry.sdk.trace import TracerProvider  # type: ignore[import-not-found,unused-ignore]
    from opentelemetry.sdk.trace.export import (  # type: ignore[import-not-found,unused-ignore]
        BatchSpanProcessor,
    )

    provider = TracerProvider(resource=Resource.create({"service.name": "data-rag-agent"}))
    for endpoint, headers in targets:
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, headers=headers)))
    trace.set_tracer_provider(provider)
    return True


def traces_url(endpoint: str) -> str:
    """The exporter posts to exactly the URL it is given, so a bare collector address needs the path."""
    base = endpoint.rstrip("/")
    return base if base.endswith("/v1/traces") else f"{base}/v1/traces"


def langfuse_target(settings: Settings) -> tuple[str, dict[str, str]]:
    url = f"{settings.langfuse_host.rstrip('/')}/api/public/otel/v1/traces"
    return url, {
        "Authorization": f"Bearer {settings.langfuse_secret_key.get_secret_value()}",
        "langfuse-project-id": settings.langfuse_project_id,
        "x-langfuse-ingestion-version": "4",
    }
