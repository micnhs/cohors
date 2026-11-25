"""OpenTelemetry setup (Azure Monitor when APPLICATIONINSIGHTS_CONNECTION_STRING is set) + business metrics.

Telemetry names (contract with infra workbook/alerts):
  spans   : ``invoke_agent <name>`` with attribute ``gen_ai.agent.name``
  metrics : signal_to_decision_seconds (histogram), ai_override_total{agent,field},
            deadline_escalations_total{level,deadline_type}, gateway_ack_total{ack_code,channel},
            agent_failures_total{agent}
"""
from __future__ import annotations

import contextvars
import logging
import os
import uuid
from contextlib import contextmanager
from typing import Iterator

from opentelemetry import metrics, trace
from opentelemetry.propagate import inject

log = logging.getLogger(__name__)
_configured = False

tracer = trace.get_tracer("pms.backend")
meter = metrics.get_meter("pms.backend")

signal_to_decision_seconds = meter.create_histogram(
    "signal_to_decision_seconds", unit="s", description="Awareness date -> first human (RA) decision"
)
ai_override_total = meter.create_counter("ai_override_total", description="Human overrides of AI proposals")
deadline_escalations_total = meter.create_counter("deadline_escalations_total", description="Deadline escalations")
gateway_ack_total = meter.create_counter("gateway_ack_total", description="Gateway acknowledgements")
agent_failures_total = meter.create_counter("agent_failures_total", description="Failed agent runs (fail-safe)")
medical_dissent_total = meter.create_counter("medical_dissent_total", description="Medical verifier dissent vs. primary assessment")


def setup_observability(service_name: str | None = None) -> None:
    """Configure exporters once. Without a connection string the no-op/global SDK is used (local dev)."""
    global _configured
    if _configured:
        return
    _configured = True
    if service_name:
        os.environ.setdefault("OTEL_SERVICE_NAME", service_name)
    conn = os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING")
    if conn:
        try:
            from azure.monitor.opentelemetry import configure_azure_monitor

            configure_azure_monitor(connection_string=conn, logger_name="app")
            log.info("Azure Monitor OpenTelemetry configured")
        except Exception as exc:  # pragma: no cover
            log.warning("Azure Monitor OpenTelemetry not available: %s", exc)
    else:
        try:
            from opentelemetry.sdk.trace import TracerProvider

            if not isinstance(trace.get_tracer_provider(), TracerProvider):
                trace.set_tracer_provider(TracerProvider())
        except Exception:  # pragma: no cover
            pass


def instrument_app(app) -> None:
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app, excluded_urls="api/health")
    except Exception:  # pragma: no cover - optional dependency
        pass
    try:
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

        HTTPXClientInstrumentor().instrument()
    except Exception:  # pragma: no cover
        pass


_fallback_trace: "contextvars.ContextVar[str | None]" = contextvars.ContextVar("pms_trace_id", default=None)


def set_fallback_trace_id(trace_id: str | None = None) -> str:
    trace_id = trace_id or uuid.uuid4().hex
    _fallback_trace.set(trace_id)
    return trace_id


def current_trace_id() -> str:
    ctx = trace.get_current_span().get_span_context()
    if ctx and ctx.trace_id:
        return format(ctx.trace_id, "032x")
    return _fallback_trace.get() or set_fallback_trace_id()


def propagation_headers() -> dict[str, str]:
    headers: dict[str, str] = {}
    inject(headers)
    headers.setdefault("x-trace-id", current_trace_id())
    return headers


@contextmanager
def agent_span(agent_name: str, **attrs) -> Iterator[trace.Span]:
    with tracer.start_as_current_span(f"invoke_agent {agent_name}") as span:
        span.set_attribute("gen_ai.operation.name", "invoke_agent")
        span.set_attribute("gen_ai.agent.name", agent_name)
        for k, v in attrs.items():
            if v is not None:
                span.set_attribute(k, v if isinstance(v, (str, int, float, bool)) else str(v))
        yield span
