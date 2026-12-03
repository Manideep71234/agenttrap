"""Tests for Phase 8: Dashboard API, security, SSE replay, export, and lazy UI imports."""

from __future__ import annotations

import builtins
import io
import json
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest
from typer.testing import CliRunner

from agenttrap.logging_utils import redact_secrets


def test_cli_does_not_import_fastapi_at_module_load() -> None:
    res = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, agenttrap.cli; assert 'fastapi' not in sys.modules, 'fastapi imported!'",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr


def test_ui_command_prints_install_hint_when_uvicorn_missing(monkeypatch) -> None:
    from agenttrap.cli import app

    real_import = builtins.__import__

    def _fake_import(name, *args, **kwargs):
        if name == "uvicorn":
            raise ImportError("No module named 'uvicorn'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _fake_import)
    res = CliRunner().invoke(app, ["ui"])
    assert res.exit_code == 1
    assert "agenttrap[ui]" in res.output


def test_secret_redaction_in_logs() -> None:
    raw = "Error calling Groq with key gsk_abc1234567890xyz and AIzaSyD1234567890abcdef"
    redacted = redact_secrets(raw)
    assert "gsk_" not in redacted
    assert "AIza" not in redacted
    assert "[REDACTED_KEY]" in redacted


def _make_test_client(tmp_path: Path):
    fastapi = pytest.importorskip("fastapi")
    del fastapi
    from fastapi.testclient import TestClient

    from agenttrap.web_ui import create_app

    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        Path("config.yaml")
        .read_text(encoding="utf-8")
        .replace('runs_dir: "runs"', f'runs_dir: "{(tmp_path / "runs").as_posix()}"')
        .replace('dataset_dir: "dataset"', f'dataset_dir: "{(tmp_path / "dataset").as_posix()}"'),
        encoding="utf-8",
    )
    app = create_app(config_path=cfg_file, fixtures_dir="demo_fixtures")
    return TestClient(app), tmp_path


def test_path_traversal_and_bad_repo_url_rejected(tmp_path: Path) -> None:
    client, _ = _make_test_client(tmp_path)

    for bad_id in ("..%2Fetc%2Fpasswd", "bad$id", "a/b"):
        r = client.get(f"/api/tasks/{bad_id}")
        assert r.status_code in (400, 404)

    r_bad_url = client.post(
        "/api/run",
        json={"repo_url": "file:///etc/passwd", "count": 1, "offline_demo": True},
    )
    assert r_bad_url.status_code == 422

    r_bad_commit = client.post(
        "/api/run",
        json={
            "repo_url": "https://github.com/pallets/itsdangerous.git",
            "commit": "not_hex;rm -rf /",
            "count": 1,
            "offline_demo": True,
        },
    )
    assert r_bad_commit.status_code == 422


def test_no_wildcard_cors_header(tmp_path: Path) -> None:
    client, _ = _make_test_client(tmp_path)
    r = client.get("/", headers={"Origin": "https://evil.example"})
    assert r.headers.get("access-control-allow-origin") != "*"


def test_non_loopback_without_allow_lan_refuses_to_start() -> None:
    pytest.importorskip("uvicorn")
    from agenttrap.cli import app

    res = CliRunner().invoke(app, ["ui", "--host", "0.0.0.0"])
    assert res.exit_code == 1
    assert "--allow-lan" in res.output


def test_bearer_token_required_when_configured(tmp_path: Path) -> None:
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from agenttrap.web_ui import create_app

    app = create_app(config_path="config.yaml", fixtures_dir="demo_fixtures", auth_token="tok-123")
    client = TestClient(app)

    assert client.get("/api/tasks").status_code == 401
    assert client.get("/api/tasks", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/api/tasks", headers={"Authorization": "Bearer tok-123"}).status_code == 200


def test_offline_demo_sse_replay_concurrent_409_and_export(tmp_path: Path) -> None:
    client, root = _make_test_client(tmp_path)

    r1 = client.post(
        "/api/run",
        json={
            "repo_url": "https://github.com/pallets/itsdangerous.git",
            "commit": "672971d66a2ef9f85151e53283113f33d642dabd",
            "count": 2,
            "offline_demo": True,
        },
    )
    assert r1.status_code == 200
    payload = r1.json()
    assert payload["mode"] == "OFFLINE DEMO (replayed fixtures)"
    job_id = payload["job_id"]

    # Immediately firing a second run while running must return 409
    r2 = client.post(
        "/api/run",
        json={
            "repo_url": "https://github.com/pallets/itsdangerous.git",
            "count": 1,
            "offline_demo": True,
        },
    )
    assert r2.status_code == 409

    # Wait for completion
    for _ in range(40):
        stream = client.get(f"/api/stream/{job_id}")
        if "VERIFIED" in stream.text:
            break
        time.sleep(0.1)

    # Test Last-Event-ID replay: event 1 should be skipped when Last-Event-ID: 1
    replay = client.get(f"/api/stream/{job_id}", headers={"Last-Event-ID": "1"})
    assert replay.status_code == 200
    assert "id: 1\n" not in replay.text
    assert "id: 2\n" in replay.text

    # Test cursor polling fallback: GET /api/jobs/{job_id}/events?after=1
    poll = client.get(f"/api/jobs/{job_id}/events?after=1")
    assert poll.status_code == 200
    poll_data = poll.json()
    assert poll_data["events"][0]["id"] == 2
    assert poll_data["next_after"] >= 2

    # Test CSP header on /
    root_resp = client.get("/")
    assert "content-security-policy" in root_resp.headers
    assert "wasm-unsafe-eval" in root_resp.headers["content-security-policy"]

    # Verify tasks & export zip
    tasks_resp = client.get("/api/tasks")
    assert tasks_resp.status_code == 200
    assert tasks_resp.json()["summary"]["accepted"] >= 2

    detail = client.get("/api/tasks/fixture_001")
    assert detail.status_code == 200
    assert "bounded_b64_encode" in detail.json()["instruction_md"]

    exp = client.get("/api/export")
    assert exp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(exp.content)) as zf:
        names = set(zf.namelist())
        assert {"report.md", "report.json", "report.html"}.issubset(names)
        rep = json.loads(zf.read("report.json"))
        assert rep["summary"]["accepted"] >= 2
    assert (root / "dataset" / "fixture_001" / "task.toml").exists()

    # Test standalone POST /api/build
    bld = client.post("/api/build")
    assert bld.status_code == 200
    assert "exported" in bld.json()
