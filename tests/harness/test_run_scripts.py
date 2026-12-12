"""scripts/start.sh and scripts/stop.sh: unit checks, plus a real start and stop of the API."""

import os
import socket
import subprocess
import urllib.error
import urllib.request

import pytest

START = "scripts/start.sh"
STOP = "scripts/stop.sh"


def run(repo, script, *args, env=None, timeout=120):
    return subprocess.run(
        ["bash", str(repo / script), *args],
        text=True,
        capture_output=True,
        timeout=timeout,
        env={**os.environ, **(env or {})},
    )


# --- unit: no processes, no Docker, no network -------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("script", [START, STOP])
def test_scripts_are_executable_and_valid_bash(repo, script):
    assert os.access(repo / script, os.X_OK)
    assert subprocess.run(["bash", "-n", str(repo / script)]).returncode == 0


@pytest.mark.unit
@pytest.mark.parametrize("script", [START, STOP])
def test_help_exits_zero_and_describes_usage(repo, script):
    result = run(repo, script, "--help")
    assert result.returncode == 0
    assert f"scripts/{script.split('/')[-1]}" in result.stdout


@pytest.mark.unit
def test_help_lists_the_observability_options(repo):
    assert "--no-observability" in run(repo, START, "--help").stdout
    assert (
        "--obs" in run(repo, STOP, "--help").stdout and "--all" in run(repo, STOP, "--help").stdout
    )


@pytest.mark.unit
@pytest.mark.parametrize("script", [START, STOP])
def test_unknown_option_is_refused(repo, script):
    result = run(repo, script, "--bogus")
    assert result.returncode == 2
    assert "unknown option" in result.stderr


@pytest.mark.unit
def test_stop_is_safe_when_nothing_is_running(repo, tmp_path):
    result = run(repo, STOP, env={"RUN_DIR": str(tmp_path)})
    assert result.returncode == 0
    assert "api: not running" in result.stdout and "ui: not running" in result.stdout


@pytest.mark.unit
def test_stop_removes_a_stale_pid_file(repo, tmp_path):
    (tmp_path / "api.pid").write_text("999999")  # no such process
    result = run(repo, STOP, env={"RUN_DIR": str(tmp_path)})
    assert result.returncode == 0 and "stale pid file removed" in result.stdout
    assert not (tmp_path / "api.pid").exists()


@pytest.mark.unit
def test_stop_terminates_a_running_process_and_removes_its_pid_file(repo, tmp_path):
    # Detached like a real daemon: reparented to init, so a killed process is reaped at once.
    out = subprocess.run(
        ["bash", "-c", "sleep 60 > /dev/null 2>&1 & echo $!"], capture_output=True, text=True
    )
    pid = int(out.stdout.strip())
    (tmp_path / "ui.pid").write_text(str(pid))
    result = run(repo, STOP, env={"RUN_DIR": str(tmp_path)})
    assert f"ui: stopped (pid {pid})" in result.stdout
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
    assert not (tmp_path / "ui.pid").exists()


@pytest.mark.unit
def test_scripts_contain_no_key_or_password_values(repo):
    text = (repo / START).read_text() + (repo / STOP).read_text()
    assert "sk." not in text and "pk." not in text and "postgres:" not in text
    assert 'JWT_SIGNING_KEY="$(openssl' in text  # generated per run, never written down


# --- integration: really starts the API against the local PostGIS ------------------------------


def db_up() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 5433), timeout=1):
            return True
    except OSError:
        return False


def get(url: str) -> int:
    try:
        return urllib.request.urlopen(url, timeout=2).status
    except urllib.error.URLError:
        return 0


@pytest.mark.integration
def test_start_then_stop_the_api_end_to_end(repo, tmp_path):
    if not db_up() and not os.environ.get("CI"):
        pytest.skip("PostGIS is not running on 5433 (docker compose up -d --wait)")
    port = "18089"
    env = {
        "RUN_DIR": str(tmp_path),
        "API_PORT": port,
        "WAIT_SECONDS": "45",
        "DATABASE_URL": os.environ.get(
            "TEST_DATABASE_URL", "postgresql://postgres@localhost:5433/cityfix_test"
        ),
    }
    try:
        started = run(repo, START, "--no-db", "--no-ui", "--no-observability", env=env, timeout=180)
        assert started.returncode == 0, started.stdout + started.stderr
        assert get(f"http://127.0.0.1:{port}/health/ready") == 200
        again = run(repo, START, "--no-db", "--no-ui", "--no-observability", env=env, timeout=60)
        assert "API already running" in again.stdout  # starting twice is harmless
    finally:
        stopped = run(repo, STOP, env=env)
    assert "api: stopped" in stopped.stdout
    assert get(f"http://127.0.0.1:{port}/health/live") == 0
    assert not (tmp_path / "api.pid").exists()
    log = (tmp_path / "api.log").read_text()
    assert "JWT_SIGNING_KEY" not in log  # the generated key is never logged
