"""OpenTelemetry setup (Azure Monitor when APPLICATIONINSIGHTS_CONNECTION_STRING is set) and gateway metrics."""

from __future__ import annotations

import logging

from opentelemetry import metrics, trace

from .config import Settings

log = logging.getLogger(__name__)
_configured = False

meter = metrics.get_meter("eudamed-gateway")
tracer = trace.get_tracer("eudamed-gateway")
_ack_counter = None


def setup_telemetry(settings: Settings) -> None:
    """Configure exporters once per process. FastAPI/httpx instrumentation propagates W3C trace context."""
    global _configured, _ack_counter, meter, tracer
    if _configured:
        return
    _configured = True
    if settings.applicationinsights_connection_string:
        try:
            from azure.monitor.opentelemetry import configure_azure_monitor

            # service.name is taken from OTEL_SERVICE_NAME (standard OTel resource detection)
            configure_azure_monitor(connection_string=settings.applicationinsights_connection_string)
        except Exception as exc:  # pragma: no cover - depends on Azure package
            log.warning("Azure Monitor OpenTelemetry not configured: %s", exc)
    else:
        try:
            from opentelemetry.sdk.metrics import MeterProvider
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace import TracerProvider

            resource = Resource.create({"service.name": settings.service_name, "deployment.environment": settings.app_env})
            trace.set_tracer_provider(TracerProvider(resource=resource))
            metrics.set_meter_provider(MeterProvider(resource=resource))
        except Exception as exc:  # pragma: no cover
            log.debug("OpenTelemetry SDK unavailable: %s", exc)
    try:
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

        HTTPXClientInstrumentor().instrument()
    except Exception as exc:  # pragma: no cover - optional
        log.debug("httpx instrumentation unavailable: %s", exc)
    meter = metrics.get_meter("eudamed-gateway")
    tracer = trace.get_tracer("eudamed-gateway")
    _ack_counter = None


def instrument_app(app) -> None:
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app, excluded_urls="health")
    except Exception as exc:  # pragma: no cover - optional
        log.debug("FastAPI instrumentation unavailable: %s", exc)


def record_ack(ack_code: str, channel: str) -> None:
    """Metric ``gateway_ack_total{ack_code,channel}`` (contract with infra workbook/alerts)."""
    global _ack_counter
    if _ack_counter is None:
        _ack_counter = meter.create_counter("gateway_ack_total", unit="1", description="Acknowledgements received per ackCode and channel")
    _ack_counter.add(1, {"ack_code": ack_code or "NONE", "channel": channel})


def current_trace_id() -> str | None:
    ctx = trace.get_current_span().get_span_context()
    return format(ctx.trace_id, "032x") if ctx and ctx.is_valid else None
