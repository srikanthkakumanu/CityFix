"""The real exporters send metrics and traces over OTLP/HTTP to a collector, with nothing sensitive.

A fake collector (an HTTP server in this process) stands in for the compose stack; the exporting
code runs in a subprocess because OpenTelemetry providers are process-global.
"""

import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

EXPORTER = """
import logging, sys
from cityfix.infrastructure.observability import OtelEvents, setup_telemetry
from opentelemetry import trace

telemetry = setup_telemetry(sys.argv[1], "cityfix-api-test")
events = OtelEvents(logging.getLogger("cityfix.export-test"))
with trace.get_tracer("test").start_as_current_span("POST /issues") as span:
    events.emit("issue.reported", issue_type="pothole", priority_score=5.0,
                reporter_contact="555-0100", username="alice", password="hunter2hunter2")
telemetry.shutdown()
"""


class Collector(BaseHTTPRequestHandler):
    received: list[tuple[str, bytes]] = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        type(self).received.append((self.path, body))
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture
def collector():
    Collector.received = []
    server = HTTPServer(("127.0.0.1", 0), Collector)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}", Collector.received
    server.shutdown()


def test_metrics_and_traces_reach_the_collector_without_personal_data(repo, collector):
    endpoint, received = collector
    result = subprocess.run(
        [sys.executable, "-c", EXPORTER, endpoint],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    paths = {path for path, _ in received}
    assert {"/v1/traces", "/v1/metrics"} <= paths
    traces = b"".join(body for path, body in received if path == "/v1/traces")
    metrics = b"".join(body for path, body in received if path == "/v1/metrics")
    assert b"cityfix-api-test" in traces and b"POST /issues" in traces
    assert b"cityfix.events" in metrics and b"issue.reported" in metrics
    assert b"cityfix.priority_score" in metrics
    everything = traces + metrics + result.stdout.encode()
    for forbidden in (b"555-0100", b"alice", b"hunter2hunter2"):
        assert forbidden not in everything


def test_without_an_endpoint_nothing_is_exported_and_shutdown_is_safe():
    from cityfix.infrastructure.observability import setup_telemetry

    handle = setup_telemetry(None)
    handle.shutdown()
