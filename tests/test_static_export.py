"""Tests for static site JSON export and secret redaction."""

from __future__ import annotations

import json
import re
from pathlib import Path

from agenttrap.config import AgentTrapConfig
from agenttrap.static_export import export_static_site


def test_export_static_site_redacts_secrets(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    dataset_dir = tmp_path / "dataset"
    tdir = runs_dir / "tasks" / "task_001"
    harbor = tdir / "harbor"
    (harbor / "solution").mkdir(parents=True)
    (harbor / "tests").mkdir(parents=True)
    (dataset_dir / "task_001").mkdir(parents=True)

    (runs_dir / "analysis.json").write_text(
        json.dumps({"modules": ["m1"], "pass_to_pass_tests": ["t1"]}),
        encoding="utf-8",
    )
    (runs_dir / "report.json").write_text(
        json.dumps(
            {
                "repo": "https://github.com/pallets/itsdangerous.git",
                "base_commit": "abc123",
                "candidates_attempted": 1,
                "survived_synthesis": 1,
                "passed_five_gates": 1,
                "exported_count": 1,
                "total_tasks": 1,
                "accepted": 1,
                "rejected": 0,
                "synthesis_failed": 0,
                "avg_mutation_kill_rate": 1.0,
                "category_distribution": {"Boundary/Overflow": 1},
                "rejection_reasons": {},
                "synthesis_failures": [],
                "tasks": [
                    {
                        "task_id": "task_001",
                        "function_name": "split_signed",
                        "target_file": "src/itsdangerous/signer.py",
                        "trap_category": "Boundary/Overflow",
                        "status": "validated",
                        "difficulty": "medium",
                        "difficulty_score": 80.0,
                        "validation": {
                            "accepted": True,
                            "gate1_nop_reward": 0.0,
                            "gate2_oracle_reward": 1.0,
                            "gate3_shortcut_rewards": {"shortcut_a_hardcode": 0.0},
                            "gate4_diversity_passed": True,
                            "gate4_max_tfidf": 0.1,
                            "gate5_flakiness_passed": True,
                            "mutation_kill_rate": 1.0,
                            "rejection_reasons": [],
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (tdir / "task.json").write_text('{"task_id": "task_001"}', encoding="utf-8")
    (tdir / "validation.json").write_text(
        json.dumps(
            {
                "accepted": True,
                "mutation_kill_rate": 1.0,
                "debug_note": (
                    "leaked gsk_FakeSecretKey1234567890 and AIzaSyFakeGoogleKey1234567890"
                ),
            }
        ),
        encoding="utf-8",
    )
    (harbor / "instruction.md").write_text("# Task 001", encoding="utf-8")
    (harbor / "solution" / "solve.sh").write_text("#!/bin/bash\necho ok", encoding="utf-8")
    (harbor / "tests" / "test_public.py").write_text("def test_p(): pass", encoding="utf-8")
    (harbor / "tests" / "test_hidden_properties.py").write_text(
        "def test_h(): pass", encoding="utf-8"
    )
    (harbor / "tests" / "integrity_guard.py").write_text("def main(): return 0", encoding="utf-8")
    (dataset_dir / "task_001" / "task.toml").write_text('version = "1.0"\n', encoding="utf-8")

    cfg = AgentTrapConfig(
        repo={
            "name": "itsdangerous",
            "url": "https://github.com/pallets/itsdangerous.git",
            "base_commit": "abc123",
        }
    )
    cfg.paths.runs_dir = str(runs_dir)
    cfg.paths.dataset_dir = str(dataset_dir)

    out_dir = tmp_path / "site_data"
    export_static_site(cfg, out_dir)

    assert (out_dir / "report.json").exists()
    assert (out_dir / "tasks.json").exists()
    assert (out_dir / "replay_events.json").exists()
    assert (out_dir / "tasks" / "task_001.json").exists()

    tasks_list = json.loads((out_dir / "tasks.json").read_text(encoding="utf-8"))
    assert isinstance(tasks_list, list) and len(tasks_list) == 1

    secret_re = re.compile(r"gsk_[A-Za-z0-9_-]{4,}|AIza[A-Za-z0-9_-]{4,}")
    for json_file in out_dir.rglob("*.json"):
        txt = json_file.read_text(encoding="utf-8")
        assert secret_re.search(txt) is None, f"Secret pattern found in {json_file}"

    task_detail_txt = (out_dir / "tasks" / "task_001.json").read_text(encoding="utf-8")
    assert "[REDACTED_KEY]" in task_detail_txt
