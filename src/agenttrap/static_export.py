"""Export static JSON snapshots from runs/ and dataset/ for GitHub Pages."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agenttrap.config import AgentTrapConfig
from agenttrap.logging_utils import redact_secrets
from agenttrap.reporter import collect_report_data


def _read_text_opt(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _read_json_opt(path: Path) -> Any:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _write_redacted_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, indent=2)
    path.write_text(redact_secrets(raw) + "\n", encoding="utf-8")


def _build_replay_events(cfg: AgentTrapConfig, report: dict[str, Any]) -> list[dict[str, Any]]:
    runs_dir = Path(cfg.paths.runs_dir)
    analysis = _read_json_opt(runs_dir / "analysis.json")
    modules = len(analysis.get("modules", [])) if isinstance(analysis, dict) else 0
    p2p = len(analysis.get("pass_to_pass_tests", [])) if isinstance(analysis, dict) else 0

    attempted = report.get("candidates_attempted", 0)
    survived = report.get("survived_synthesis", 0)
    passed = report.get("passed_five_gates", 0)
    exported = report.get("exported_count", 0)
    mut_pct = round(float(report.get("avg_mutation_kill_rate", 0.0)) * 100, 1)
    repo = report.get("repo", "repository")

    events: list[dict[str, Any]] = [
        {
            "event": "step",
            "data": {
                "step": 0,
                "label": "AST SCAN",
                "message": (
                    f"[REPLAY] Scanning {repo} seams (modules={modules}, pass_to_pass={p2p})..."
                ),
            },
        },
        {
            "event": "log",
            "data": {
                "message": (
                    f"[REPLAY] Found {modules} modules and {p2p} baseline pass-to-pass tests."
                ),
            },
        },
        {
            "event": "step",
            "data": {
                "step": 1,
                "label": "TRAP SYNTHESIS",
                "message": (
                    f"[REPLAY] Synthesizing traps ({attempted} attempted, "
                    f"{survived} survived Oracle preflight)..."
                ),
            },
        },
        {
            "event": "step",
            "data": {
                "step": 2,
                "label": "HARBOR EMIT",
                "message": f"[REPLAY] Emitted {exported} Harbor task packages to dataset/.",
            },
        },
        {
            "event": "step",
            "data": {
                "step": 3,
                "label": "5-GATE VERIFY",
                "message": f"[REPLAY] Verifying 5 gates across {survived} candidates...",
            },
        },
    ]

    for task in report.get("tasks", []):
        tid = task.get("task_id", "")
        fn = task.get("function_name", "")
        val = task.get("validation") or {}
        g_ok = val.get("accepted", False)
        mk = round(float(val.get("mutation_kill_rate", 0.0)) * 100)
        events.append(
            {
                "event": "log",
                "data": {
                    "message": f"[REPLAY] {tid} ({fn}): accepted={g_ok}, mutation_kill={mk}%",
                },
            }
        )

    events.append(
        {
            "event": "log",
            "data": {
                "message": (
                    f"[REPLAY] Complete: {passed}/{attempted} passed 5 gates, "
                    f"avg mutation kill {mut_pct}%."
                ),
            },
        }
    )
    events.append(
        {
            "event": "done",
            "data": {"status": "VERIFIED", "mode": "STATIC REPLAY"},
        }
    )
    return events


def export_static_site(cfg: AgentTrapConfig, out_dir: Path) -> Path:
    """Export redacted report, task summaries, per-task details, and replay events."""
    runs_dir = Path(cfg.paths.runs_dir)
    dataset_dir = Path(cfg.paths.dataset_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    report_file = runs_dir / "report.json"
    report_data: dict[str, Any] = (
        _read_json_opt(report_file) if report_file.exists() else collect_report_data(cfg)
    )

    _write_redacted_json(out_dir / "report.json", report_data)
    _write_redacted_json(out_dir / "tasks.json", report_data.get("tasks", []))
    _write_redacted_json(out_dir / "replay_events.json", _build_replay_events(cfg, report_data))

    tasks_out = out_dir / "tasks"
    tasks_out.mkdir(parents=True, exist_ok=True)

    tasks_root = runs_dir / "tasks"
    task_ids: set[str] = set()
    if tasks_root.exists():
        task_ids.update(p.name for p in tasks_root.iterdir() if p.is_dir())
    if dataset_dir.exists():
        task_ids.update(p.name for p in dataset_dir.iterdir() if p.is_dir())

    for task_id in sorted(task_ids):
        rdir = tasks_root / task_id
        ddir = dataset_dir / task_id
        harbor = rdir / "harbor" if (rdir / "harbor").exists() else ddir
        validation = _read_json_opt(rdir / "validation.json")
        detail = {
            "task_id": task_id,
            "task": _read_json_opt(rdir / "task.json"),
            "task_toml": _read_text_opt(ddir / "task.toml") or _read_text_opt(harbor / "task.toml"),
            "validation": validation,
            "instruction_md": _read_text_opt(harbor / "instruction.md")
            or _read_text_opt(ddir / "instruction.md"),
            "solve_sh": _read_text_opt(harbor / "solution" / "solve.sh")
            or _read_text_opt(ddir / "solution" / "solve.sh"),
            "layer1_public_py": _read_text_opt(harbor / "tests" / "test_public.py")
            or _read_text_opt(ddir / "tests" / "test_public.py"),
            "layer2_hidden_py": _read_text_opt(harbor / "tests" / "test_hidden_properties.py")
            or _read_text_opt(ddir / "tests" / "test_hidden_properties.py"),
            "layer3_guard_py": _read_text_opt(harbor / "tests" / "integrity_guard.py")
            or _read_text_opt(ddir / "tests" / "integrity_guard.py"),
            "test_sh": _read_text_opt(harbor / "tests" / "test.sh")
            or _read_text_opt(ddir / "tests" / "test.sh"),
            "gate_logs": validation,
            "mutation_score": validation.get("mutation_kill_rate", 0.0)
            if isinstance(validation, dict)
            else 0.0,
        }
        _write_redacted_json(tasks_out / f"{task_id}.json", detail)

    return out_dir
