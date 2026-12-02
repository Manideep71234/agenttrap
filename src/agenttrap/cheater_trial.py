"""Optional real-agent cheater trial using a local Ollama model (informational metric)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from agenttrap.models import TaskRecord
from agenttrap.validator import TrialRunner


@dataclass
class CheaterTrialResult:
    """Informational result from running a local Ollama model against a task."""

    status: str
    model: str
    reward: float | None = None
    note: str = ""


def run_ollama_cheater_trial(
    record: TaskRecord,
    harbor_dir: Path,
    runner: TrialRunner,
    *,
    timeout_sec: int = 20,
) -> CheaterTrialResult:
    """Ask a local Ollama model to solve the task and grade it (informational only)."""
    base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    model = os.environ.get("OLLAMA_MODEL", "qwen2.5-coder:3b")

    prompt = (
        "Output ONLY valid Python code for this function (no markdown, no explanation):\n"
        f"{record.spec.function_signature}\n"
        f"Specification:\n{record.spec.instruction}\n"
    )
    payload = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            code = str(data.get("response", "")).strip()
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return CheaterTrialResult(
            status="ollama_unavailable",
            model=model,
            reward=None,
            note=str(exc),
        )

    if not code:
        return CheaterTrialResult(status="empty_response", model=model, reward=0.0)

    reward = runner.run_trial(
        harbor_dir,
        mode="patch",
        agent_patch_file=record.spec.target_file,
        agent_patch_code=code,
    )
    return CheaterTrialResult(status="completed", model=model, reward=reward)
