"""Observability adapter: JSON logs on stdout plus OpenTelemetry metrics, behind the Events port.

Two defences keep personal data and secrets out of telemetry: an attribute allow-list by type
(only str/int/float/bool) and a deny-list of names that must never appear.
"""

import json
import logging
import re
import sys
from datetime import UTC, datetime

from opentelemetry import metrics

from cityfix.application.context import correlation_id

FORBIDDEN = re.compile(
    r"(pass|secret|token|key|contact|email|phone|username|name|authorization|cookie|hash)",
    re.IGNORECASE,
)
# Events that are warnings or errors; everything else is INFO.
_LEVELS = {
    "auth.login_failed": logging.WARNING,
    "auth.login_locked": logging.WARNING,
    "auth.signup_rejected_role": logging.WARNING,
    "auth.change_password_failed": logging.WARNING,
    "mapbox.failed": logging.WARNING,
    "purge.failed": logging.ERROR,
    "http.error": logging.ERROR,
}
_RESERVED = {"event", "level", "ts", "correlation_id"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        body = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "event": getattr(record, "event", record.getMessage()),
            "correlation_id": correlation_id.get(),
        }
        body.update(getattr(record, "attrs", {}))
        return json.dumps(body, default=str)


def configure_logging(level: int = logging.INFO) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    # httpx logs full URLs at INFO; the Mapbox call carries a key in the query string.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def scrub(attributes: dict) -> dict:
    return {
        k: v
        for k, v in attributes.items()
        if k not in _RESERVED
        and not FORBIDDEN.search(k)
        and isinstance(v, str | int | float | bool)
    }


# Attributes that are IDs for audit trails: logged, never used as metric labels.
_HIGH_CARDINALITY = {"actor_id", "target_id", "route_raw"}


class OtelEvents:
    """Implements the application's Events port."""

    def __init__(self, logger: logging.Logger | None = None) -> None:
        self._log = logger or logging.getLogger("cityfix")
        meter = metrics.get_meter("cityfix")
        self._counter = meter.create_counter("cityfix.events", description="Business events")
        self._latency = meter.create_histogram("cityfix.http.duration", unit="ms")
        self._gauges: dict[str, float] = {}
        meter.create_observable_gauge(
            "cityfix.emergency_queue",
            callbacks=[self._observe_queue],
            description="Emergency queue depth and age of the oldest item",
        )
        self._score_hist = meter.create_histogram("cityfix.priority_score")

    def _observe_queue(self, _options):
        for name, value in self._gauges.items():
            yield metrics.Observation(value, {"measure": name})

    def emit(self, event: str, **attributes: str | int | float | bool) -> None:
        attrs = scrub(attributes)
        self._log.log(
            _LEVELS.get(event, logging.INFO), event, extra={"event": event, "attrs": attrs}
        )
        labels = {
            k: v
            for k, v in attrs.items()
            if k not in _HIGH_CARDINALITY and isinstance(v, str | bool)
        }
        if event == "http.request":
            self._latency.record(float(attrs.get("duration_ms", 0)), labels)
        if event == "emergency_queue.snapshot":
            self._gauges["depth"] = float(attrs.get("depth", 0))
            self._gauges["oldest_age_minutes"] = float(attrs.get("oldest_age_minutes", 0))
        self._counter.add(1, {"event": event, **labels})


def setup_telemetry(otlp_endpoint: str | None) -> None:
    """Export metrics (and traces, when instrumented) over OTLP to the collector sidecar.
    Without an endpoint, metrics stay in-process and logs still go to stdout."""
    if not otlp_endpoint:
        return
    from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader

    reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(endpoint=otlp_endpoint.rstrip("/") + "/v1/metrics")
    )
    metrics.set_meter_provider(MeterProvider(metric_readers=[reader]))
