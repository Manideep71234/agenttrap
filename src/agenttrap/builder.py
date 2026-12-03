"""Export validated Harbor-compliant tasks into dataset/ and run `harbor check`."""

from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path

from agenttrap.analyzer import ensure_repo_checked_out
from agenttrap.config import AgentTrapConfig
from agenttrap.difficulty import compute_difficulty
from agenttrap.models import TaskRecord
from agenttrap.validator import ValidationResult
from agenttrap.verifier_builder import write_harbor_task

logger = logging.getLogger("agenttrap.builder")


def build_dataset(
    cfg: AgentTrapConfig,
    output_dir: Path | None = None,
    *,
    include_fixtures: bool = False,
) -> tuple[Path, int, bool]:
    """Export all accepted tasks to `dataset/` and run `harbor check` if available."""
    out_dir = output_dir or Path(cfg.paths.dataset_dir)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    repo_dir = ensure_repo_checked_out(cfg)
    tasks_root = Path(cfg.paths.runs_dir) / "tasks"

    exported = 0
    if tasks_root.exists():
        for task_dir in sorted(tasks_root.iterdir()):
            if not include_fixtures and task_dir.name.startswith("fixture_"):
                continue
            spec_file = task_dir / "task.json"
            val_file = task_dir / "validation.json"
            if not spec_file.exists() or not val_file.exists():
                continue
            val = ValidationResult.model_validate_json(val_file.read_text(encoding="utf-8"))
            if not val.accepted:
                continue
            record = TaskRecord.model_validate_json(spec_file.read_text(encoding="utf-8"))
            diff = compute_difficulty(record, val)
            dest = out_dir / record.task_id
            write_harbor_task(dest, cfg, record, repo_dir, difficulty=diff.label)
            exported += 1

    harbor_checked = False
    harbor_bin = shutil.which("harbor")
    if harbor_bin and exported > 0:
        for task_path in sorted(out_dir.iterdir()):
            if task_path.is_dir():
                res = subprocess.run(
                    [harbor_bin, "tasks", "check", str(task_path)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                logger.info("harbor tasks check %s -> rc=%d", task_path.name, res.returncode)
        harbor_checked = True

    return out_dir, exported, harbor_checked
