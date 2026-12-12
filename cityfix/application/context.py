"""Per-request correlation ID. Stdlib only; set by the interface, read by observability adapters."""

from contextvars import ContextVar

correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)
