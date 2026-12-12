"""The local observability stack: compose file, collector, Prometheus, Tempo and the dashboard."""

import json
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
OBS = ROOT / "deploy" / "observability"
COMPOSE = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
OBS_SERVICES = ["otel-collector", "prometheus", "tempo", "grafana"]


def load(name: str):
    return yaml.safe_load((OBS / name).read_text())


def test_observability_services_are_in_their_own_profile_so_tests_do_not_start_them():
    services = COMPOSE["services"]
    assert "profiles" not in services["db"]
    for name in OBS_SERVICES:
        assert services[name]["profiles"] == ["observability"], name


def test_every_published_port_is_bound_to_localhost():
    for name, service in COMPOSE["services"].items():
        for port in service.get("ports", []):
            assert str(port).startswith("127.0.0.1:"), f"{name} publishes {port} to every interface"


def test_images_are_pinned_and_no_key_or_password_is_in_the_compose_file():
    for name, service in COMPOSE["services"].items():
        assert ":" in service["image"] and not service["image"].endswith(":latest"), name
    for service in COMPOSE["services"].values():
        for key, value in (service.get("environment") or {}).items():
            if "PASSWORD" in key.upper() and "AUTH" not in key.upper():
                pytest.fail(f"{key} must not be set in the compose file: {value}")
            assert not re.search(r"(sk\.|pk\.|eyJ)", str(value)), key


def test_config_files_mounted_by_compose_exist():
    for service in COMPOSE["services"].values():
        for volume in service.get("volumes", []):
            source = str(volume).split(":")[0]
            if source.startswith("./"):
                assert (ROOT / source).exists(), source


def test_collector_sends_metrics_to_prometheus_and_traces_to_tempo():
    cfg = load("otel-collector.yaml")
    pipelines = cfg["service"]["pipelines"]
    assert pipelines["metrics"]["exporters"] == ["prometheus"]
    assert pipelines["traces"]["exporters"] == ["otlp/tempo"]
    assert "attributes/scrub" in pipelines["traces"]["processors"]
    assert cfg["receivers"]["otlp"]["protocols"]["http"]["endpoint"].endswith(":4318")
    scrubbed = {a["key"] for a in cfg["processors"]["attributes/scrub"]["actions"]}
    assert {
        "http.request.header.authorization",
        "http.request.header.cookie",
        "url.query",
    } <= scrubbed


def test_prometheus_scrapes_the_collectors_exporter_port():
    cfg = load("prometheus.yml")
    exporter_port = load("otel-collector.yaml")["exporters"]["prometheus"]["endpoint"].split(":")[
        -1
    ]
    targets = cfg["scrape_configs"][0]["static_configs"][0]["targets"]
    assert targets == [f"otel-collector:{exporter_port}"]


def test_tempo_receives_where_the_collector_sends():
    collector_target = load("otel-collector.yaml")["exporters"]["otlp/tempo"]["endpoint"]
    tempo_port = load("tempo.yaml")["distributor"]["receivers"]["otlp"]["protocols"]["grpc"][
        "endpoint"
    ]
    assert collector_target == f"tempo:{tempo_port.split(':')[-1]}"


def test_grafana_datasources_point_at_compose_services():
    sources = load("grafana/provisioning/datasources/datasources.yaml")["datasources"]
    by_uid = {s["uid"]: s for s in sources}
    assert by_uid["prometheus"]["url"] == "http://prometheus:9090"
    assert by_uid["tempo"]["url"] == "http://tempo:3200"
    assert sum(1 for s in sources if s.get("isDefault")) == 1


# --- dashboard ---------------------------------------------------------------------------------

DASHBOARD = json.loads((OBS / "grafana" / "dashboards" / "cityfix.json").read_text())


def emitted_events() -> set[str]:
    names: set[str] = set()
    for path in (ROOT / "cityfix").rglob("*.py"):
        names.update(re.findall(r'emit\(\s*"([a-z_.]+)"', path.read_text()))
    return names


def test_dashboard_panels_have_unique_ids_and_known_datasources():
    ids = [p["id"] for p in DASHBOARD["panels"]]
    assert len(ids) == len(set(ids)) and DASHBOARD["uid"] == "cityfix-overview"
    for panel in DASHBOARD["panels"]:
        assert panel["datasource"]["uid"] in {"prometheus", "tempo"}


def test_every_event_the_dashboard_charts_is_really_emitted_by_the_code():
    emitted = emitted_events()
    queried = set()
    for panel in DASHBOARD["panels"]:
        for target in panel["targets"]:
            queried.update(re.findall(r'event="([a-z_.]+)"', target.get("expr", "")))
    assert queried and queried <= emitted, queried - emitted


def test_dashboard_metric_names_match_the_instruments_defined_in_code():
    source = (ROOT / "cityfix/infrastructure/observability.py").read_text()
    defined = set(re.findall(r'create_\w+\(\s*"(cityfix\.[a-z_.]+)"', source))
    assert {"cityfix.events", "cityfix.http.duration", "cityfix.priority_score"} <= defined
    text = json.dumps(DASHBOARD)
    for metric in set(re.findall(r"\b(cityfix_[a-z_]+)", text)):
        base = re.sub(r"_(total|bucket|count|sum|milliseconds)$", "", metric)
        base = re.sub(r"_milliseconds$", "", base)
        assert any(d.replace(".", "_") == base for d in defined), metric


def test_the_dashboard_covers_the_required_monitoring_signals():
    text = json.dumps(DASHBOARD)
    for needle in (
        "issue.reported",
        "issue.escalated",
        "cityfix_emergency_queue",
        "oldest_age_minutes",
        "purge.failed",
        "mapbox.failed",
        "auth.login_failed",
        "http.denied",
        "cityfix_http_duration_milliseconds_bucket",
        "cityfix_priority_score_bucket",
    ):
        assert needle in text, needle
    assert any(p["datasource"]["uid"] == "tempo" for p in DASHBOARD["panels"])


def test_start_script_points_the_api_at_the_local_collector():
    text = (ROOT / "scripts" / "start.sh").read_text()
    assert "OTEL_EXPORTER_OTLP_ENDPOINT" in text and "localhost:4318" in text
