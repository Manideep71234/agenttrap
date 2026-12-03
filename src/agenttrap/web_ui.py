"""FastAPI API & static Flutter Web host (thin layer over AgentTrap CLI pipeline)."""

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

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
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

_CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'wasm-unsafe-eval' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "connect-src 'self'; "
    "font-src 'self' data:; "
    "worker-src 'self' blob:;"
)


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
    """Single event with monotonic ID for SSE Last-Event-ID and cursor polling."""

    id: int
    event: str
    data: dict[str, Any]


@dataclass
class JobState:
    """In-memory state for the single active or most recent pipeline job."""

    job_id: str
    mode: str
    status: str = "RUNNING"  # RUNNING | VERIFIED | FAILED | CANCELLED
    step: int = 0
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
    web_dir: str | Path | None = None,
) -> FastAPI:
    """Create the FastAPI API + Flutter Web host application."""
    cfg_path = Path(config_path)
    fixtures_root = Path(fixtures_dir)
    static_web_dir = (
        Path(web_dir) if web_dir is not None else Path(__file__).resolve().parent / "web"
    )
    app = FastAPI(title="AgentTrap API", docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def _security_middleware(request: Request, call_next: Any) -> Any:
        if auth_token is not None and request.url.path.startswith("/api/"):
            header = request.headers.get("authorization", "")
            provided = header[7:].strip() if header.lower().startswith("bearer ") else ""
            if not provided or not hmac.compare_digest(provided, auth_token):
                return JSONResponse({"detail": "Unauthorized"}, status_code=401)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = _CSP_POLICY
        return response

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
            job.emit(
                "step",
                {
                    "step": 0,
                    "label": "AST SCAN",
                    "message": "OFFLINE DEMO (replayed fixtures): loading pre-computed seam analysis...",
                },
            )
            time.sleep(0.15)
            if job.cancel_event.is_set():
                job.status = "CANCELLED"
                job.emit("done", {"status": "CANCELLED"})
                return

            fixture_dirs = sorted(p for p in src_tasks.iterdir() if p.is_dir())[: req.count]
            job.step = 1
            job.emit(
                "step",
                {
                    "step": 1,
                    "label": "TRAP SYNTHESIS",
                    "message": f"Replaying {len(fixture_dirs)} pre-validated itsdangerous fixtures...",
                },
            )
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
            job.emit(
                "step",
                {
                    "step": 2,
                    "label": "HARBOR EMIT",
                    "message": "Building Harbor dataset/ via agenttrap.builder.build_dataset...",
                },
            )
            out_dir, exported, checked = build_dataset(cfg, include_fixtures=True)
            job.emit(
                "log",
                {"message": f"Exported {exported} Harbor tasks -> {out_dir} (harbor_check={checked})"},
            )

            job.step = 3
            job.emit(
                "step",
                {
                    "step": 3,
                    "label": "5-GATE VERIFY",
                    "message": "Generating report.json, report.html, and report.md...",
                },
            )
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
            job.emit(
                "log",
                {
                    "message": (
                        f"Found {len(analysis.seams)} modules, "
                        f"{len(analysis.pass_to_pass)} stable tests."
                    )
                },
            )

            if job.cancel_event.is_set():
                job.status = "CANCELLED"
                job.emit("done", {"status": "CANCELLED"})
                return

            job.step = 1
            job.emit(
                "step",
                {
                    "step": 1,
                    "label": "TRAP SYNTHESIS",
                    "message": "Validating LLM models & synthesizing tasks...",
                },
            )
            router = ProviderRouter(cfg.llm)
            router.validate_models()
            records = synthesize_tasks(cfg, analysis, router, count=req.count, resume=True)
            job.emit("log", {"message": f"Synthesized {len(records)} tasks."})

            job.step = 2
            job.emit(
                "step",
                {
                    "step": 2,
                    "label": "HARBOR EMIT",
                    "message": "Materializing Harbor tasks & running 5-gate Docker validation...",
                },
            )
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

    @app.get("/api/jobs/{job_id}/events")
    def poll_job_events(
        job_id: str,
        after: int = Query(default=0, ge=0),
    ) -> JSONResponse:
        """Cursor polling fallback sharing the exact same event log as SSE."""
        if job_id not in jobs:
            raise HTTPException(status_code=404, detail="Job not found")
        job = jobs[job_id]
        with job.lock:
            evs = [
                {"id": ev.id, "event": ev.event, "data": ev.data}
                for ev in job.events
                if ev.id > after
            ]
            next_after = evs[-1]["id"] if evs else after
            return JSONResponse(
                {
                    "job_id": job_id,
                    "status": job.status,
                    "step": job.step,
                    "events": evs,
                    "next_after": next_after,
                }
            )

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

    @app.post("/api/analyze")
    def run_analyze() -> JSONResponse:
        with jobs_lock:
            if _is_busy():
                raise HTTPException(status_code=409, detail="Cannot analyze while a job is running")
        cfg = _get_cfg()
        analysis = analyze_repository(cfg, runs=3, skip_tests=False)
        out_path = Path(cfg.paths.runs_dir) / "analysis.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(analysis.model_dump_json(indent=2), encoding="utf-8")
        return JSONResponse(
            {
                "modules": len(analysis.seams),
                "pass_to_pass": len(analysis.pass_to_pass),
                "flaky_dropped": len(analysis.flaky_tests),
                "analysis_path": str(out_path),
            }
        )

    @app.post("/api/build")
    def run_build() -> JSONResponse:
        with jobs_lock:
            if _is_busy():
                raise HTTPException(status_code=409, detail="Cannot build while a job is running")
        cfg = _get_cfg()
        out_dir, exported, checked = build_dataset(cfg)
        generate_reports(cfg)
        return JSONResponse(
            {
                "exported": exported,
                "output_dir": str(out_dir),
                "harbor_checked": checked,
            }
        )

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

    @app.get("/{full_path:path}")
    def serve_flutter_spa(full_path: str) -> Any:
        """Serve built Flutter Web bundle from src/agenttrap/web/ with SPA fallback."""
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="API endpoint not found")
        base = static_web_dir.resolve()
        if not base.exists():
            return HTMLResponse(
                "<html><body><h1>AgentTrap Flutter Web bundle not built.</h1>"
                "<p>Run <code>flutter build web --release --no-web-resources-cdn</code> "
                "and copy to <code>src/agenttrap/web/</code>.</p></body></html>",
                status_code=503,
            )
        rel = full_path.lstrip("/")
        if rel:
            candidate = (base / rel).resolve()
            try:
                candidate.relative_to(base)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="Invalid path") from exc
            if candidate.is_file():
                headers = (
                    {"Cache-Control": "no-cache"}
                    if candidate.name in ("index.html", "flutter_bootstrap.js")
                    else {}
                )
                return FileResponse(candidate, headers=headers)
        index_file = base / "index.html"
        if not index_file.is_file():
            raise HTTPException(status_code=404, detail="index.html not found")
        return FileResponse(index_file, headers={"Cache-Control": "no-cache"})

    return app
