"""Unit tests for Phase 6: difficulty rating, cheater trial, reporter, and dataset builder."""

from __future__ import annotations

import json
from pathlib import Path

from agenttrap.builder import build_dataset
from agenttrap.config import AgentTrapConfig, PathsConfig, RepoConfig
from agenttrap.difficulty import compute_difficulty
from agenttrap.models import SynthesizedTaskSpec, TaskRecord, TrapCategory
from agenttrap.reporter import generate_reports
from agenttrap.validator import ValidationResult


def _sample_record(task_id: str = "task_001") -> TaskRecord:
    return TaskRecord(
        task_id=task_id,
        seam_file="src/pkg/mod.py",
        function_name="safe_slice",
        provider_used="groq/llama-3.3-70b-versatile",
        status="validated",
        spec=SynthesizedTaskSpec(
            instruction=(
                "Implement `safe_slice(data: bytes, max_len: int) -> bytes` in `src/pkg/mod.py`. "
                "Raise ValueError if max_len < 0."
            ),
            target_file="src/pkg/mod.py",
            function_signature="def safe_slice(data: bytes, max_len: int) -> bytes",
            reference_solution=(
                "def safe_slice(data: bytes, max_len: int) -> bytes:\n"
                "    if max_len < 0:\n"
                "        raise ValueError('negative')\n"
                "    return data[:max_len]\n"
            ),
            public_tests="def test_pub():\n    assert True\n",
            hidden_property_tests=(
                "from hypothesis import given, strategies as st\n"
                "@given(st.binary())\n"
                "def test_prop(b):\n"
                "    assert isinstance(b, bytes)\n"
            ),
            trap_category=TrapCategory.BOUNDARY_OVERFLOW,
            known_shortcuts=["hardcode"],
        ),
    )


def _sample_validation(task_id: str = "task_001", accepted: bool = True) -> ValidationResult:
    return ValidationResult(
        task_id=task_id,
        accepted=accepted,
        gate1_nop_reward=0.0,
        gate2_oracle_reward=1.0,
        gate3_shortcut_rewards={"shortcut_a_hardcode": 0.0, "shortcut_e_constant": 0.0},
        gate4_diversity_passed=True,
        gate4_max_tfidf=0.12,
        gate5_flakiness_passed=True,
        oracle_independence_passed=True,
        mutation_kill_rate=0.90,
        mutants_killed=9,
        mutants_total=10,
        rejection_reasons=[] if accepted else ["Weak mutation score"],
    )


def test_difficulty_rating() -> None:
    rec = _sample_record()
    val = _sample_validation()
    diff = compute_difficulty(rec, val)
    assert diff.label in ("easy", "medium", "hard")
    assert diff.score > 50.0


def test_report_and_build_dataset(tmp_path: Path, monkeypatch) -> None:
    repo_dir = tmp_path / "repo"
    (repo_dir / "tests").mkdir(parents=True)
    (repo_dir / "tests" / "test_x.py").write_text("def test_x(): pass\n", encoding="utf-8")
    (repo_dir / "pyproject.toml").write_text("[project]\nname='pkg'\n", encoding="utf-8")

    runs_dir = tmp_path / "runs"
    task_dir = runs_dir / "tasks" / "task_001"
    task_dir.mkdir(parents=True)
    (task_dir / "task.json").write_text(_sample_record().model_dump_json(), encoding="utf-8")
    (task_dir / "validation.json").write_text(
        _sample_validation(accepted=True).model_dump_json(), encoding="utf-8"
    )

    cfg = AgentTrapConfig(
        repo=RepoConfig(url="https://example.com/pkg.git", name="pkg", base_commit="abc"),
        paths=PathsConfig(runs_dir=str(runs_dir), dataset_dir=str(tmp_path / "dataset")),
    )
    json_path, html_path = generate_reports(cfg)
    assert json_path.exists()
    assert html_path.exists()
    report_data = json.loads(json_path.read_text(encoding="utf-8"))
    assert report_data["summary"]["accepted"] == 1

    monkeypatch.setattr("agenttrap.builder.ensure_repo_checked_out", lambda _cfg: repo_dir)
    monkeypatch.setattr("agenttrap.builder.shutil.which", lambda _name: None)
    out_dir, count, checked = build_dataset(cfg)
    assert count == 1
    assert checked is False
    assert (out_dir / "task_001" / "task.toml").exists()
    assert (out_dir / "task_001" / "tests" / "test.sh").exists()
