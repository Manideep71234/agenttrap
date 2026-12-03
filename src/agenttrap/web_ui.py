"""Single-file FastAPI dashboard (thin layer over AgentTrap CLI pipeline)."""

from __future__ import annotations

import asyncio
import hmac
import io
import json
import re
import shutil
import subprocess
import threading
import time
import uuid
import zipfile
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from agenttrap.analyzer import analyze_repository, ensure_repo_checked_out
from agenttrap.builder import build_dataset
from agenttrap.config import AgentTrapConfig, load_config
from agenttrap.llm import LLMProviderError, ProviderRouter
from agenttrap.logging_utils import redact_secrets
from agenttrap.models import TaskRecord
from agenttrap.reporter import collect_report_data, generate_reports
from agenttrap.synthesizer import synthesize_tasks
from agenttrap.validator import (
    DockerTrialRunner,
    ValidationResult,
    validate_all_tasks,
    validate_task,
)

_TASK_ID_RE = re.compile(r"^[a-zA-Z0-9_-]+$")
_GITHUB_URL_RE = re.compile(
    r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?$"
)
_COMMIT_HEX_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")


class RunRequest(BaseModel):
    """Validated payload for POST /api/run."""

    repo_url: str = "https://github.com/pallets/itsdangerous.git"
    commit: str | None = "672971d66a2ef9f85151e53283113f33d642dabd"
    count: int = Field(default=3, ge=1, le=20)
    offline_demo: bool = False

    @field_validator("repo_url")
    @classmethod
    def validate_repo_url(cls, v: str) -> str:
        val = v.strip()
        if not _GITHUB_URL_RE.match(val):
            raise ValueError("repo_url must be a strict https://github.com/<owner>/<repo> URL")
        return val

    @field_validator("commit")
    @classmethod
    def validate_commit(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        val = v.strip()
        if not _COMMIT_HEX_RE.match(val):
            raise ValueError("commit must be 7-40 hexadecimal characters")
        return val


@dataclass
class SSEEvent:
    """Single server-sent event with monotonic ID for Last-Event-ID replay."""

    id: int
    event: str
    data: dict[str, Any]


@dataclass
class JobState:
    """In-memory state for the single active or most recent pipeline job."""

    job_id: str
    mode: str
    status: str = "RUNNING"  # RUNNING | VERIFIED | FAILED | CANCELLED
    step: int = 0  # 0..3 for 4-node stepper
    cancel_event: threading.Event = field(default_factory=threading.Event)
    events: list[SSEEvent] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def emit(self, event_type: str, payload: dict[str, Any]) -> None:
        safe_payload = dict(payload)
        if "message" in safe_payload and isinstance(safe_payload["message"], str):
            safe_payload["message"] = redact_secrets(safe_payload["message"])
        with self.lock:
            seq = len(self.events) + 1
            self.events.append(SSEEvent(id=seq, event=event_type, data=safe_payload))


def _validate_task_id(task_id: str, tasks_root: Path) -> Path:
    if not _TASK_ID_RE.match(task_id):
        raise HTTPException(status_code=400, detail="Invalid task_id format")
    base = tasks_root.resolve()
    target = (base / task_id).resolve()
    try:
        target.relative_to(base)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Path traversal rejected") from exc
    if not target.exists() or not target.is_dir():
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found")
    return target


def _check_docker() -> tuple[bool, str | None]:
    try:
        res = subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if res.returncode == 0:
            return True, None
        return False, (res.stderr or res.stdout or "Docker daemon unavailable").strip()
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)


def create_app(
    config_path: str | Path = "config.yaml",
    *,
    fixtures_dir: str | Path = "demo_fixtures",
    auth_token: str | None = None,
) -> FastAPI:
    """Create the FastAPI dashboard application."""
    cfg_path = Path(config_path)
    fixtures_root = Path(fixtures_dir)
    app = FastAPI(title="AgentTrap Dashboard", docs_url=None, redoc_url=None)

    if auth_token is not None:

        @app.middleware("http")
        async def _bearer_auth_middleware(request: Request, call_next: Any) -> Any:
            if request.url.path.startswith("/api/"):
                header = request.headers.get("authorization", "")
                provided = header[7:].strip() if header.lower().startswith("bearer ") else ""
                if not provided or not hmac.compare_digest(provided, auth_token):
                    return JSONResponse({"detail": "Unauthorized"}, status_code=401)
            return await call_next(request)

    jobs_lock = threading.Lock()
    jobs: dict[str, JobState] = {}
    active_job_id: dict[str, str | None] = {"id": None}

    def _get_cfg() -> AgentTrapConfig:
        return load_config(cfg_path)

    def _is_busy() -> bool:
        jid = active_job_id["id"]
        return jid is not None and jid in jobs and jobs[jid].status == "RUNNING"

    def _run_offline_demo(job: JobState, req: RunRequest, cfg: AgentTrapConfig) -> None:
        try:
            src_tasks = fixtures_root / "tasks"
            if not src_tasks.exists():
                raise FileNotFoundError(f"Offline fixtures not found at {src_tasks}")

            runs_dir = Path(cfg.paths.runs_dir)
            dest_tasks = runs_dir / "tasks"
            dest_tasks.mkdir(parents=True, exist_ok=True)

            job.step = 0
            job.emit("step", {"step": 0, "label": "AST SCAN", "message": "OFFLINE DEMO (replayed fixtures): loading pre-computed seam analysis..."})
            time.sleep(0.15)
            if job.cancel_event.is_set():
                job.status = "CANCELLED"
                job.emit("done", {"status": "CANCELLED"})
                return

            fixture_dirs = sorted(p for p in src_tasks.iterdir() if p.is_dir())[: req.count]
            job.step = 1
            job.emit("step", {"step": 1, "label": "TRAP SYNTHESIS", "message": f"Replaying {len(fixture_dirs)} pre-validated itsdangerous fixtures..."})
            time.sleep(0.15)

            for fdir in fixture_dirs:
                if job.cancel_event.is_set():
                    job.status = "CANCELLED"
                    job.emit("done", {"status": "CANCELLED"})
                    return
                target = dest_tasks / fdir.name
                if target.exists():
                    shutil.rmtree(target)
                shutil.copytree(fdir, target)
                job.emit("log", {"message": f"Restored fixture {fdir.name} -> {target}"})

            job.step = 2
            job.emit("step", {"step": 2, "label": "HARBOR EMIT", "message": "Building Harbor dataset/ via agenttrap.builder.build_dataset..."})
            out_dir, exported, checked = build_dataset(cfg, include_fixtures=True)
            job.emit("log", {"message": f"Exported {exported} Harbor tasks -> {out_dir} (harbor_check={checked})"})

            job.step = 3
            job.emit("step", {"step": 3, "label": "5-GATE VERIFY", "message": "Generating report.json, report.html, and report.md..."})
            generate_reports(cfg)
            job.status = "VERIFIED"
            job.emit("done", {"status": "VERIFIED", "mode": "OFFLINE DEMO (replayed fixtures)"})
        except Exception as exc:  # noqa: BLE001
            job.status = "FAILED"
            job.emit("error", {"message": str(exc)})
            job.emit("done", {"status": "FAILED"})
        finally:
            with jobs_lock:
                if active_job_id["id"] == job.job_id:
                    active_job_id["id"] = None

    def _run_live_job(job: JobState, req: RunRequest, cfg: AgentTrapConfig) -> None:
        try:
            cfg.repo.url = req.repo_url
            cfg.repo.name = req.repo_url.rstrip("/").removesuffix(".git").split("/")[-1]
            if req.commit:
                cfg.repo.base_commit = req.commit

            job.step = 0
            job.emit("step", {"step": 0, "label": "AST SCAN", "message": f"Analyzing {cfg.repo.url}..."})
            analysis = analyze_repository(cfg, runs=3, skip_tests=False)
            analysis_path = Path(cfg.paths.runs_dir) / "analysis.json"
            analysis_path.parent.mkdir(parents=True, exist_ok=True)
            analysis_path.write_text(analysis.model_dump_json(indent=2), encoding="utf-8")
            job.emit("log", {"message": f"Found {len(analysis.seams)} modules, {len(analysis.pass_to_pass)} stable tests."})

            if job.cancel_event.is_set():
                job.status = "CANCELLED"
                job.emit("done", {"status": "CANCELLED"})
                return

            job.step = 1
            job.emit("step", {"step": 1, "label": "TRAP SYNTHESIS", "message": "Validating LLM models & synthesizing tasks..."})
            router = ProviderRouter(cfg.llm)
            router.validate_models()
            records = synthesize_tasks(cfg, analysis, router, count=req.count, resume=True)
            job.emit("log", {"message": f"Synthesized {len(records)} tasks."})

            job.step = 2
            job.emit("step", {"step": 2, "label": "HARBOR EMIT", "message": "Materializing Harbor tasks & running 5-gate Docker validation..."})
            job.step = 3
            results = validate_all_tasks(cfg, resume=True, use_docker=True)
            accepted = sum(1 for r in results if r.accepted)
            job.emit("log", {"message": f"Validated {len(results)} tasks: {accepted} accepted."})

            build_dataset(cfg)
            generate_reports(cfg)
            job.status = "VERIFIED"
            job.emit("done", {"status": "VERIFIED", "mode": "LIVE"})
        except Exception as exc:  # noqa: BLE001
            job.status = "FAILED"
            job.emit("error", {"message": str(exc)})
            job.emit("done", {"status": "FAILED"})
        finally:
            with jobs_lock:
                if active_job_id["id"] == job.job_id:
                    active_job_id["id"] = None

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse(content=_DASHBOARD_HTML)

    @app.get("/api/health")
    def health() -> JSONResponse:
        cfg = _get_cfg()
        docker_ok, docker_err = _check_docker()
        model_ok = True
        model_err: str | None = None
        try:
            ProviderRouter(cfg.llm).validate_models()
        except LLMProviderError as exc:
            model_ok = False
            model_err = redact_secrets(str(exc))

        mode = "LIVE" if (docker_ok and model_ok) else "OFFLINE DEMO (replayed fixtures)"
        return JSONResponse(
            {
                "docker_available": docker_ok,
                "docker_error": docker_err,
                "model_validation_ok": model_ok,
                "model_validation_error": model_err,
                "mode": mode,
                "active_job_id": active_job_id["id"],
            }
        )

    @app.post("/api/run")
    def start_run(req: RunRequest) -> JSONResponse:
        with jobs_lock:
            if _is_busy():
                raise HTTPException(status_code=409, detail="Another job is already running")
            job_id = uuid.uuid4().hex[:12]
            mode_label = "OFFLINE DEMO (replayed fixtures)" if req.offline_demo else "LIVE"
            job = JobState(job_id=job_id, mode=mode_label)
            jobs[job_id] = job
            active_job_id["id"] = job_id

        cfg = _get_cfg()
        target_fn = _run_offline_demo if req.offline_demo else _run_live_job
        thread = threading.Thread(target=target_fn, args=(job, req, cfg), daemon=True)
        thread.start()
        return JSONResponse({"job_id": job_id, "status": job.status, "mode": job.mode})

    @app.get("/api/stream/{job_id}")
    async def stream_job(job_id: str, request: Request) -> StreamingResponse:
        if job_id not in jobs:
            raise HTTPException(status_code=404, detail="Job not found")
        job = jobs[job_id]
        last_id_hdr = request.headers.get("last-event-id") or request.query_params.get("lastEventId")
        last_seen = int(last_id_hdr) if (last_id_hdr and last_id_hdr.isdigit()) else 0

        async def event_gen() -> AsyncIterator[str]:
            cursor = last_seen
            last_hb = time.monotonic()
            while True:
                if await request.is_disconnected():
                    break
                with job.lock:
                    pending = [ev for ev in job.events if ev.id > cursor]
                    done_now = job.status != "RUNNING"
                for ev in pending:
                    cursor = ev.id
                    yield f"id: {ev.id}\nevent: {ev.event}\ndata: {json.dumps(ev.data)}\n\n"
                if done_now and not pending:
                    break
                if time.monotonic() - last_hb >= 5.0:
                    last_hb = time.monotonic()
                    yield ": heartbeat\n\n"
                await asyncio.sleep(0.1)

        return StreamingResponse(event_gen(), media_type="text/event-stream")

    @app.post("/api/cancel/{job_id}")
    def cancel_job(job_id: str) -> JSONResponse:
        if job_id not in jobs:
            raise HTTPException(status_code=404, detail="Job not found")
        job = jobs[job_id]
        job.cancel_event.set()
        job.status = "CANCELLED"
        job.emit("log", {"message": f"Cancellation requested for job {job_id}"})
        with jobs_lock:
            if active_job_id["id"] == job_id:
                active_job_id["id"] = None
        return JSONResponse({"job_id": job_id, "status": "CANCELLED"})

    @app.get("/api/tasks")
    def list_tasks() -> JSONResponse:
        cfg = _get_cfg()
        report_file = Path(cfg.paths.runs_dir) / "report.json"
        if report_file.exists():
            data = json.loads(report_file.read_text(encoding="utf-8"))
        else:
            data = collect_report_data(cfg)
        return JSONResponse(data)

    @app.get("/api/tasks/{task_id}")
    def get_task(task_id: str) -> JSONResponse:
        cfg = _get_cfg()
        tasks_root = Path(cfg.paths.runs_dir) / "tasks"
        tdir = _validate_task_id(task_id, tasks_root)

        def _read_opt(p: Path) -> str:
            return p.read_text(encoding="utf-8") if p.exists() else ""

        harbor = tdir / "harbor"
        return JSONResponse(
            {
                "task_id": task_id,
                "task": json.loads(_read_opt(tdir / "task.json") or "{}"),
                "validation": json.loads(_read_opt(tdir / "validation.json") or "{}"),
                "instruction_md": _read_opt(harbor / "instruction.md"),
                "solve_sh": _read_opt(harbor / "solution" / "solve.sh"),
                "layer1_public_py": _read_opt(harbor / "tests" / "test_public.py"),
                "layer2_hidden_py": _read_opt(harbor / "tests" / "test_hidden_properties.py"),
                "layer3_guard_py": _read_opt(harbor / "tests" / "integrity_guard.py"),
                "test_sh": _read_opt(harbor / "tests" / "test.sh"),
            }
        )

    @app.post("/api/tasks/{task_id}/revalidate")
    def revalidate_task(task_id: str) -> JSONResponse:
        with jobs_lock:
            if _is_busy():
                raise HTTPException(status_code=409, detail="Cannot revalidate while a job is running")

        cfg = _get_cfg()
        tasks_root = Path(cfg.paths.runs_dir) / "tasks"
        tdir = _validate_task_id(task_id, tasks_root)
        lock_file = Path(cfg.paths.runs_dir) / ".revalidate.lock"
        lock_file.parent.mkdir(parents=True, exist_ok=True)
        if lock_file.exists():
            raise HTTPException(status_code=409, detail="Revalidation lock is currently held")

        try:
            lock_file.write_text(task_id, encoding="utf-8")
            record = TaskRecord.model_validate_json((tdir / "task.json").read_text(encoding="utf-8"))
            repo_dir = ensure_repo_checked_out(cfg)
            runner = DockerTrialRunner(cfg.validation.docker_image_tag)
            result: ValidationResult = validate_task(cfg, record, [], repo_dir, runner)
            generate_reports(cfg)
            return JSONResponse(result.model_dump())
        finally:
            lock_file.unlink(missing_ok=True)

    @app.get("/api/export")
    def export_reports() -> StreamingResponse:
        cfg = _get_cfg()
        runs_dir = Path(cfg.paths.runs_dir)
        json_p = runs_dir / "report.json"
        html_p = runs_dir / "report.html"
        md_p = runs_dir / "report.md"
        if not (json_p.exists() and html_p.exists() and md_p.exists()):
            generate_reports(cfg)

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for p in (md_p, json_p, html_p):
                if p.exists():
                    zf.write(p, arcname=p.name)
        buf.seek(0)
        return StreamingResponse(
            buf,
            media_type="application/zip",
            headers={"Content-Disposition": 'attachment; filename="agenttrap-reports.zip"'},
        )

    flutter_web = Path("flutter_app/build/web")
    if flutter_web.exists():
        app.mount("/app", StaticFiles(directory=str(flutter_web), html=True), name="flutter_app")

    return app


_DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AGENTTRAP // TRACK-1 FACTORY</title>
<style>
  :root {
    --bg: #07080d;
    --glass: rgba(18, 22, 34, 0.65);
    --border: rgba(255, 255, 255, 0.08);
    --text: #e5e7eb;
    --muted: #9ca3af;
    --cyan: #38bdf8;
    --emerald: #10b981;
    --violet: #a855f7;
    --danger: #f87171;
    --ease: cubic-bezier(0.16, 1, 0.3, 1);
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    min-height: 100vh;
    background: var(--bg);
    background-image: radial-gradient(rgba(255,255,255,0.06) 1px, transparent 1px);
    background-size: 20px 20px;
    color: var(--text);
    font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    overflow-x: hidden;
  }
  .orb {
    position: fixed; border-radius: 50%; filter: blur(90px); opacity: 0.24;
    pointer-events: none; z-index: 0;
  }
  .orb-cyan { width: 360px; height: 360px; background: var(--cyan); top: -80px; left: -60px; }
  .orb-emerald { width: 320px; height: 320px; background: var(--emerald); bottom: -90px; right: 10%; }
  .orb-violet { width: 280px; height: 280px; background: var(--violet); top: 35%; right: -70px; }
  .wrap { position: relative; z-index: 1; max-width: 1220px; margin: 0 auto; padding: 1.5rem; }
  .glass {
    background: var(--glass);
    backdrop-filter: blur(18px);
    -webkit-backdrop-filter: blur(18px);
    border: 1px solid var(--border);
    border-radius: 18px;
    transition: transform 0.35s var(--ease), border-color 0.35s var(--ease);
  }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
  header {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 1rem; padding: 1rem 1.25rem; margin-bottom: 1rem;
  }
  .brand { font-weight: 800; letter-spacing: 0.08em; font-size: 1rem; color: var(--cyan); }
  .badges { display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: center; }
  .pill {
    padding: 0.25rem 0.65rem; border-radius: 6px; font-size: 0.75rem; font-weight: 700;
    border: 1px solid var(--border); background: rgba(255,255,255,0.04); letter-spacing: 0.05em;
  }
  .pill.running { border-color: var(--cyan); color: var(--cyan); animation: pulse 1.4s infinite; }
  .pill.verified { border-color: var(--emerald); color: var(--emerald); }
  .pill.failed { border-color: var(--danger); color: var(--danger); }
  @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.45; } }
  @media (prefers-reduced-motion: reduce) {
    * { animation: none !important; transition: none !important; }
  }
  button, input, select {
    font: inherit; color: var(--text); background: rgba(255,255,255,0.05);
    border: 1px solid var(--border); border-radius: 10px; padding: 0.45rem 0.75rem;
  }
  button { cursor: pointer; font-weight: 600; }
  button:hover { border-color: var(--cyan); }
  button:focus-visible, input:focus-visible, select:focus-visible {
    outline: 2px solid var(--cyan); outline-offset: 2px;
  }
  .btn-primary { background: rgba(56, 189, 248, 0.18); border-color: var(--cyan); color: #f0f9ff; }
  .btn-danger { background: rgba(248, 113, 113, 0.15); border-color: var(--danger); }
  .banner {
    display: none; padding: 0.75rem 1rem; margin-bottom: 1rem; border-radius: 12px;
    border: 1px solid rgba(248,113,113,0.4); background: rgba(248,113,113,0.12); font-size: 0.88rem;
  }
  .launcher { padding: 1.15rem 1.25rem; margin-bottom: 1rem; }
  .row { display: flex; flex-wrap: wrap; gap: 0.65rem; align-items: center; }
  .chips { display: flex; gap: 0.4rem; flex-wrap: wrap; margin-top: 0.6rem; }
  .chip { font-size: 0.75rem; padding: 0.25rem 0.55rem; border-radius: 6px; }
  .stepper {
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.5rem; margin-top: 0.9rem;
  }
  .step-node {
    padding: 0.5rem 0.6rem; border-radius: 10px; border: 1px solid var(--border);
    font-size: 0.72rem; text-align: center; opacity: 0.55;
  }
  .step-node.active { opacity: 1; border-color: var(--cyan); color: var(--cyan); }
  .step-node.done { opacity: 1; border-color: var(--emerald); color: var(--emerald); }
  .kpis {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(165px, 1fr));
    gap: 0.75rem; margin-bottom: 1rem;
  }
  .kpi { padding: 0.9rem 1rem; }
  .kpi-label { font-size: 0.72rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.06em; }
  .kpi-val { font-size: 1.45rem; font-weight: 800; margin-top: 0.2rem; }
  .explorer { padding: 1.15rem 1.25rem; }
  .task-grid {
    display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
    gap: 0.75rem; margin-top: 0.9rem;
  }
  .task-card { padding: 0.9rem; cursor: pointer; }
  .task-card:hover { transform: translateY(-2px); border-color: var(--cyan); }
  .leds { display: flex; gap: 0.3rem; margin-top: 0.6rem; }
  .led { width: 14px; height: 8px; border-radius: 2px; background: #374151; }
  .led.ok { background: var(--emerald); }
  .led.bad { background: var(--danger); }
  .log-box {
    margin-top: 0.75rem; max-height: 180px; overflow: auto; padding: 0.65rem;
    background: rgba(0,0,0,0.45); border-radius: 10px; font-size: 0.78rem;
  }
  .drawer {
    position: fixed; top: 0; right: 0; width: min(620px, 95vw); height: 100vh;
    padding: 1.25rem; z-index: 20; display: none; flex-direction: column;
    background: rgba(11, 14, 23, 0.94); backdrop-filter: blur(20px);
    border-left: 1px solid var(--border); overflow-y: auto;
  }
  .drawer.open { display: flex; }
  .tabs { display: flex; gap: 0.4rem; margin: 0.75rem 0; flex-wrap: wrap; }
  pre {
    background: rgba(0,0,0,0.5); border: 1px solid var(--border); border-radius: 10px;
    padding: 0.75rem; overflow: auto; font-size: 0.8rem; white-space: pre-wrap;
  }
</style>
</head>
<body>
<div class="orb orb-cyan"></div>
<div class="orb orb-emerald"></div>
<div class="orb orb-violet"></div>
<div class="wrap">
  <header class="glass">
    <div class="brand mono">AGENTTRAP // TRACK-1 FACTORY</div>
    <div class="badges">
      <span id="statusPill" class="pill mono">READY</span>
      <span id="modeBadge" class="pill mono">CHECKING...</span>
      <button id="exportBtn" onclick="window.location.href='/api/export'">Export ZIP</button>
    </div>
  </header>

  <div id="healthBanner" class="banner" role="alert"></div>

  <section class="glass launcher">
    <div class="row">
      <input id="repoInput" class="mono" style="flex:1;min-width:260px"
             value="https://github.com/pallets/itsdangerous.git" aria-label="Repository URL">
      <input id="commitInput" class="mono" style="width:170px"
             value="672971d66a2ef9f85151e53283113f33d642dabd" placeholder="commit (hex)" aria-label="Base commit">
      <input id="countInput" type="number" min="1" max="20" value="3" style="width:80px" aria-label="Task count">
      <button id="launchBtn" class="btn-primary" onclick="launchRun(false)">LAUNCH</button>
      <button id="demoBtn" onclick="launchRun(true)">OFFLINE DEMO</button>
      <button id="cancelBtn" class="btn-danger" onclick="cancelRun()" disabled>Cancel</button>
    </div>
    <div class="chips">
      <button class="chip mono" onclick="setRepo('https://github.com/pallets/itsdangerous.git','672971d66a2ef9f85151e53283113f33d642dabd')">itsdangerous</button>
      <button class="chip mono" onclick="setRepo('https://github.com/fastapi/typer.git','')">typer</button>
      <button class="chip mono" onclick="copyCli('uv run agenttrap analyze && uv run agenttrap generate --count 3 --resume && uv run agenttrap validate --resume && uv run agenttrap build && uv run agenttrap report')">Copy CLI Pipeline</button>
    </div>
    <div class="stepper mono" aria-label="Pipeline progress">
      <div class="step-node" id="step0">1. AST SCAN</div>
      <div class="step-node" id="step1">2. TRAP SYNTHESIS</div>
      <div class="step-node" id="step2">3. HARBOR EMIT</div>
      <div class="step-node" id="step3">4. 5-GATE VERIFY</div>
    </div>
    <details style="margin-top:0.75rem">
      <summary class="mono" style="cursor:pointer;font-size:0.8rem">Live Execution Log</summary>
      <div id="liveLog" class="log-box mono">No active run.</div>
    </details>
  </section>

  <section class="kpis" id="kpiGrid">
    <div class="glass kpi"><div class="kpi-label">Tasks</div><div class="kpi-val mono" id="kTasks">0</div></div>
    <div class="glass kpi"><div class="kpi-label">Accepted</div><div class="kpi-val mono" id="kAcc">0</div></div>
    <div class="glass kpi"><div class="kpi-label">Mutation Kill</div><div class="kpi-val mono" id="kMut">0%</div></div>
    <div class="glass kpi"><div class="kpi-label">Rejected</div><div class="kpi-val mono" id="kRej">0</div></div>
  </section>

  <section class="glass explorer">
    <div class="row" style="justify-content:space-between">
      <strong class="mono">TASK EXPLORER</strong>
      <div class="row">
        <select id="catFilter" onchange="renderTasks()" aria-label="Filter by category">
          <option value="">All Categories</option>
        </select>
        <select id="statusFilter" onchange="renderTasks()" aria-label="Filter by status">
          <option value="">All Statuses</option>
          <option value="validated">Validated</option>
          <option value="rejected">Rejected</option>
        </select>
        <button class="chip mono" onclick="copyCli('uv run agenttrap report')">Copy Report CLI</button>
      </div>
    </div>
    <div id="taskGrid" class="task-grid"></div>
  </section>
</div>

<aside id="drawer" class="drawer" aria-label="Task Inspector">
  <div class="row" style="justify-content:space-between">
    <strong id="drawerTitle" class="mono">Task</strong>
    <div class="row">
      <button id="revalBtn" class="btn-primary" onclick="revalidateCurrent()">Re-run 5 Gates</button>
      <button onclick="closeDrawer()">Close</button>
    </div>
  </div>
  <div class="tabs">
    <button onclick="showTab('instruction')">instruction.md</button>
    <button onclick="showTab('solve')">solve.sh</button>
    <button onclick="showTab('tests')">Tests (L1/L2/L3)</button>
    <button onclick="showTab('validation')">Validation Logs</button>
  </div>
  <pre id="drawerBody" class="mono">Loading...</pre>
</aside>

<script>
let allTasks = [];
let currentJobId = null;
let currentTaskDetail = null;
let activeTab = 'instruction';

function esc(s) {
  const d = document.createElement('div');
  d.textContent = String(s ?? '');
  return d.innerHTML;
}

function setRepo(url, commit) {
  document.getElementById('repoInput').value = url;
  document.getElementById('commitInput').value = commit;
}

function copyCli(cmd) {
  if (navigator.clipboard) navigator.clipboard.writeText(cmd);
  appendLog('Copied CLI: ' + cmd);
}

function appendLog(msg) {
  const box = document.getElementById('liveLog');
  const line = document.createElement('div');
  line.textContent = msg;
  box.appendChild(line);
  box.scrollTop = box.scrollHeight;
}

function setStatus(st) {
  const el = document.getElementById('statusPill');
  el.textContent = st;
  el.className = 'pill mono ' + st.toLowerCase();
}

function setStep(idx) {
  for (let i = 0; i < 4; i++) {
    const n = document.getElementById('step' + i);
    n.className = 'step-node' + (i < idx ? ' done' : (i === idx ? ' active' : ''));
  }
}

async function refreshHealth() {
  const r = await fetch('/api/health');
  const h = await r.json();
  document.getElementById('modeBadge').textContent = h.mode;
  const b = document.getElementById('healthBanner');
  const issues = [];
  if (!h.docker_available) issues.push('Docker unavailable: ' + (h.docker_error || 'start Docker Desktop'));
  if (!h.model_validation_ok) issues.push('LLM model check: ' + (h.model_validation_error || 'check .env keys'));
  if (issues.length) {
    b.style.display = 'block';
    b.textContent = issues.join(' | ') + ' — Use OFFLINE DEMO to replay pre-validated fixtures.';
  } else {
    b.style.display = 'none';
  }
}

async function refreshTasks() {
  const r = await fetch('/api/tasks');
  const data = await r.json();
  allTasks = data.tasks || [];
  const s = data.summary || {};
  document.getElementById('kTasks').textContent = s.total_tasks ?? 0;
  document.getElementById('kAcc').textContent = s.accepted ?? 0;
  document.getElementById('kRej').textContent = s.rejected ?? 0;
  document.getElementById('kMut').textContent = Math.round((s.avg_mutation_kill_rate || 0) * 100) + '%';

  const catSel = document.getElementById('catFilter');
  const prev = catSel.value;
  const cats = [...new Set(allTasks.map(t => t.trap_category))];
  catSel.innerHTML = '<option value="">All Categories</option>' +
    cats.map(c => '<option value="' + esc(c) + '">' + esc(c) + '</option>').join('');
  catSel.value = prev;
  renderTasks();
}

function renderTasks() {
  const grid = document.getElementById('taskGrid');
  const cat = document.getElementById('catFilter').value;
  const st = document.getElementById('statusFilter').value;
  const filtered = allTasks.filter(t => (!cat || t.trap_category === cat) && (!st || t.status === st));
  if (!filtered.length) {
    grid.innerHTML = '<div class="mono" style="color:var(--muted)">No tasks found. Run LAUNCH or OFFLINE DEMO.</div>';
    return;
  }
  grid.innerHTML = filtered.map(t => {
    const v = t.validation || {};
    const scOk = v.gate3_shortcut_rewards && Object.values(v.gate3_shortcut_rewards).every(x => x === 0);
    const leds = [
      v.gate1_nop_reward === 0,
      v.gate2_oracle_reward === 1,
      Boolean(scOk),
      Boolean(v.gate4_diversity_passed),
      Boolean(v.gate5_flakiness_passed),
    ].map(ok => '<span class="led ' + (ok ? 'ok' : 'bad') + '"></span>').join('');
    return '<div class="glass task-card" tabindex="0" onclick="openTask(\\'' + esc(t.task_id) + '\\')">' +
      '<div class="row" style="justify-content:space-between">' +
        '<strong class="mono">' + esc(t.task_id) + '</strong>' +
        '<span class="pill mono">' + esc(t.trap_category) + '</span>' +
      '</div>' +
      '<div class="mono" style="margin-top:0.35rem;font-size:0.85rem">' + esc(t.function_name) + '</div>' +
      '<div style="font-size:0.75rem;color:var(--muted)">' + esc(t.status) + ' · mut ' +
        Math.round((v.mutation_kill_rate || 0) * 100) + '%</div>' +
      '<div class="leds">' + leds + '</div>' +
    '</div>';
  }).join('');
}

async function launchRun(offlineDemo) {
  document.getElementById('liveLog').innerHTML = '';
  setStatus('RUNNING');
  setStep(0);
  document.getElementById('cancelBtn').disabled = false;
  const body = {
    repo_url: document.getElementById('repoInput').value,
    commit: document.getElementById('commitInput').value || null,
    count: Number(document.getElementById('countInput').value || 3),
    offline_demo: offlineDemo,
  };
  const r = await fetch('/api/run', {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
  });
  if (!r.ok) {
    const err = await r.json();
    setStatus('FAILED');
    appendLog('Error: ' + (err.detail || r.status));
    return;
  }
  const job = await r.json();
  currentJobId = job.job_id;
  document.getElementById('modeBadge').textContent = job.mode;
  const es = new EventSource('/api/stream/' + encodeURIComponent(job.job_id));
  es.addEventListener('step', e => {
    const d = JSON.parse(e.data);
    setStep(d.step);
    appendLog('[' + d.label + '] ' + d.message);
  });
  es.addEventListener('log', e => appendLog(JSON.parse(e.data).message));
  es.addEventListener('error', e => {
    if (e.data) appendLog('ERROR: ' + JSON.parse(e.data).message);
  });
  es.addEventListener('done', async e => {
    const d = JSON.parse(e.data);
    setStatus(d.status);
    document.getElementById('cancelBtn').disabled = true;
    es.close();
    await refreshTasks();
  });
}

async function cancelRun() {
  if (!currentJobId) return;
  await fetch('/api/cancel/' + encodeURIComponent(currentJobId), {method: 'POST'});
  setStatus('FAILED');
  document.getElementById('cancelBtn').disabled = true;
}

async function openTask(taskId) {
  const r = await fetch('/api/tasks/' + encodeURIComponent(taskId));
  currentTaskDetail = await r.json();
  document.getElementById('drawerTitle').textContent = taskId;
  document.getElementById('drawer').classList.add('open');
  showTab(activeTab);
}

function closeDrawer() {
  document.getElementById('drawer').classList.remove('open');
}

function showTab(tab) {
  activeTab = tab;
  if (!currentTaskDetail) return;
  const body = document.getElementById('drawerBody');
  if (tab === 'instruction') body.textContent = currentTaskDetail.instruction_md;
  else if (tab === 'solve') body.textContent = currentTaskDetail.solve_sh;
  else if (tab === 'tests') {
    body.textContent = '=== LAYER 1: PUBLIC ===\\n' + currentTaskDetail.layer1_public_py +
      '\\n=== LAYER 2: HIDDEN HYPOTHESIS ===\\n' + currentTaskDetail.layer2_hidden_py +
      '\\n=== LAYER 3: INTEGRITY GUARD ===\\n' + currentTaskDetail.layer3_guard_py;
  } else {
    body.textContent = JSON.stringify(currentTaskDetail.validation, null, 2);
  }
}

async function revalidateCurrent() {
  if (!currentTaskDetail) return;
  const tid = currentTaskDetail.task_id;
  document.getElementById('drawerBody').textContent = 'Revalidating ' + tid + ' in Docker...';
  const r = await fetch('/api/tasks/' + encodeURIComponent(tid) + '/revalidate', {method: 'POST'});
  const data = await r.json();
  currentTaskDetail.validation = data;
  showTab('validation');
  await refreshTasks();
}

refreshHealth();
refreshTasks();
</script>
</body>
</html>
"""
