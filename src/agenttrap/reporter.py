"""Report generator producing report.json and report.html from validation runs."""

from __future__ import annotations

import html
import json
from collections import Counter
from pathlib import Path
from typing import Any

from agenttrap.config import AgentTrapConfig
from agenttrap.difficulty import compute_difficulty
from agenttrap.models import TaskRecord
from agenttrap.validator import ValidationResult


def collect_report_data(cfg: AgentTrapConfig) -> dict[str, Any]:
    """Aggregate per-task validation, synthesis failures, funnel, and trap category stats."""
    tasks_root = Path(cfg.paths.runs_dir) / "tasks"
    entries: list[dict[str, Any]] = []
    synthesis_failures: list[dict[str, Any]] = []
    cat_counts: Counter[str] = Counter()
    rejection_counts: Counter[str] = Counter()

    if tasks_root.exists():
        for task_dir in sorted(tasks_root.iterdir()):
            spec_file = task_dir / "task.json"
            fail_file = task_dir / "synthesis_failure.json"
            val_file = task_dir / "validation.json"
            if not spec_file.exists():
                if fail_file.exists():
                    synthesis_failures.append(json.loads(fail_file.read_text(encoding="utf-8")))
                continue
            record = TaskRecord.model_validate_json(spec_file.read_text(encoding="utf-8"))
            cat_counts[record.spec.trap_category.value] += 1

            val_data: dict[str, Any] = {}
            diff_label = "unknown"
            diff_score = 0.0
            if val_file.exists():
                val = ValidationResult.model_validate_json(val_file.read_text(encoding="utf-8"))
                val_data = val.model_dump()
                diff = compute_difficulty(record, val)
                diff_label = diff.label
                diff_score = diff.score
                for r in val.rejection_reasons:
                    rejection_counts[r] += 1

            entries.append(
                {
                    "task_id": record.task_id,
                    "function_name": record.function_name,
                    "target_file": record.spec.target_file,
                    "trap_category": record.spec.trap_category.value,
                    "provider_used": record.provider_used,
                    "status": record.status,
                    "difficulty": diff_label,
                    "difficulty_score": diff_score,
                    "validation": val_data,
                }
            )

    accepted_count = sum(1 for e in entries if e.get("validation", {}).get("accepted") is True)
    rejected_count = sum(1 for e in entries if e.get("validation", {}).get("accepted") is False)
    mut_rates = [
        e["validation"]["mutation_kill_rate"]
        for e in entries
        if "mutation_kill_rate" in e.get("validation", {})
    ]
    avg_mutation = round(sum(mut_rates) / len(mut_rates), 4) if mut_rates else 0.0
    dataset_dir = Path(cfg.paths.dataset_dir)
    if dataset_dir.exists():
        exported_count = sum(
            1 for p in dataset_dir.iterdir() if p.is_dir() and not p.name.startswith("fixture_")
        )
    else:
        exported_count = accepted_count

    funnel = {
        "candidates_attempted": len(entries) + len(synthesis_failures),
        "survived_synthesis": len(entries),
        "passed_5_gates": accepted_count,
        "exported": exported_count,
    }

    return {
        "repo": cfg.repo.name,
        "base_commit": cfg.repo.base_commit,
        "funnel": funnel,
        "summary": {
            "total_tasks": len(entries),
            "accepted": accepted_count,
            "rejected": rejected_count,
            "synthesis_failed": len(synthesis_failures),
            "avg_mutation_kill_rate": avg_mutation,
            "trap_category_distribution": dict(cat_counts),
            "rejection_reasons": dict(rejection_counts),
        },
        "synthesis_failures": synthesis_failures,
        "tasks": entries,
    }


def render_report_html(report_data: dict[str, Any]) -> str:
    """Render a self-contained HTML report from aggregated report data."""
    summary = report_data["summary"]
    rows = []
    for t in report_data["tasks"]:
        v = t.get("validation", {})
        accepted = v.get("accepted")
        badge = "PASS" if accepted else ("FAIL" if accepted is False else "PENDING")
        mut = v.get("mutation_kill_rate", 0.0)
        flaky = v.get("gate5_flakiness_passed", False)
        reasons = "; ".join(v.get("rejection_reasons", []))
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(t['task_id']))}</td>"
            f"<td><code>{html.escape(str(t['function_name']))}</code></td>"
            f"<td>{html.escape(str(t['trap_category']))}</td>"
            f"<td>{html.escape(str(t['difficulty']))} ({t['difficulty_score']})</td>"
            f"<td>{badge}</td>"
            f"<td>{mut:.0%}</td>"
            f"<td>{flaky}</td>"
            f"<td>{html.escape(reasons)}</td>"
            "</tr>"
        )

    cat_items = "".join(
        f"<li><b>{html.escape(k)}</b>: {v}</li>"
        for k, v in summary["trap_category_distribution"].items()
    )
    funnel = report_data.get("funnel", {})
    synth_rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(sf.get('task_id', '')))}</td>"
        f"<td>{html.escape(str(sf.get('trap_category', '')))}</td>"
        f"<td>{sf.get('repair_attempts', 0)}</td>"
        f"<td>{html.escape(str(sf.get('final_error', '')))}</td>"
        "</tr>"
        for sf in report_data.get("synthesis_failures", [])
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>AgentTrap Validation Report</title>
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 2rem; color: #1f2937; }}
    .cards {{ display: flex; gap: 1rem; margin-bottom: 1.5rem; flex-wrap: wrap; }}
    .card {{ border: 1px solid #d1d5db; border-radius: 8px; padding: 1rem 1.25rem; }}
    table {{ border-collapse: collapse; width: 100%; font-size: 0.9rem; margin-bottom: 1.5rem; }}
    th, td {{ border: 1px solid #e5e7eb; padding: 0.5rem; text-align: left; }}
    th {{ background: #f3f4f6; }}
  </style>
</head>
<body>
  <h1>AgentTrap Validation Report</h1>
  <p>Repository: <code>{html.escape(report_data['repo'])}</code> @
     <code>{html.escape(report_data['base_commit'][:12])}</code></p>
  <p><b>Funnel</b>: {funnel.get('candidates_attempted', 0)} attempted &rarr;
     {funnel.get('survived_synthesis', 0)} survived synthesis &rarr;
     {funnel.get('passed_5_gates', 0)} passed 5 gates &rarr;
     {funnel.get('exported', 0)} exported</p>
  <div class="cards">
    <div class="card"><b>Attempted</b><br>{funnel.get('candidates_attempted', 0)}</div>
    <div class="card"><b>Synthesis Failed</b><br>{summary.get('synthesis_failed', 0)}</div>
    <div class="card"><b>Gate Accepted</b><br>{summary['accepted']}</div>
    <div class="card"><b>Gate Rejected</b><br>{summary['rejected']}</div>
    <div class="card"><b>Avg Mutation Kill</b><br>{summary['avg_mutation_kill_rate']:.1%}</div>
  </div>
  <h2>Trap Category Distribution</h2>
  <ul>{cat_items}</ul>
  <h2>Per-Task Gate Results</h2>
  <table>
    <thead>
      <tr>
        <th>Task ID</th><th>Function</th><th>Trap Category</th>
        <th>Difficulty</th><th>Status</th><th>Mutation Kill</th>
        <th>Flakiness OK</th><th>Rejection Reasons</th>
      </tr>
    </thead>
    <tbody>
      {"".join(rows)}
    </tbody>
  </table>
  <h2>Synthesis Failures</h2>
  <table>
    <thead>
      <tr><th>Task ID</th><th>Trap Category</th><th>Repair Attempts</th><th>Final Error</th></tr>
    </thead>
    <tbody>
      {synth_rows}
    </tbody>
  </table>
</body>
</html>
"""


def render_report_md(report_data: dict[str, Any]) -> str:
    """Render a Markdown summary report from aggregated report data."""
    summary = report_data["summary"]
    funnel = report_data.get("funnel", {})
    lines = [
        "# AgentTrap Validation Report",
        "",
        f"- **Repository**: `{report_data['repo']}` @ `{report_data['base_commit'][:12]}`",
        (
            f"- **Funnel**: {funnel.get('candidates_attempted', 0)} attempted -> "
            f"{funnel.get('survived_synthesis', 0)} survived synthesis -> "
            f"{funnel.get('passed_5_gates', 0)} passed 5 gates -> "
            f"{funnel.get('exported', 0)} exported"
        ),
        f"- **Synthesis Failed**: {summary.get('synthesis_failed', 0)}",
        f"- **Gate Rejected**: {summary['rejected']}",
        f"- **Avg Mutation Kill Rate**: {summary['avg_mutation_kill_rate']:.1%}",
        "",
        "## Trap Category Distribution",
        "",
    ]
    for k, v in summary["trap_category_distribution"].items():
        lines.append(f"- **{k}**: {v}")
    lines.extend(
        [
            "",
            "## Per-Task Gate Results",
            "",
            (
                "| Task ID | Function | Category | Difficulty | Status | "
                "Mutation Kill | Flakiness OK |"
            ),
            "|---|---|---|---|---|---|---|",
        ]
    )
    for t in report_data["tasks"]:
        v = t.get("validation", {})
        accepted = v.get("accepted")
        badge = "PASS" if accepted else ("FAIL" if accepted is False else "PENDING")
        mut = v.get("mutation_kill_rate", 0.0)
        flaky = v.get("gate5_flakiness_passed", False)
        lines.append(
            f"| `{t['task_id']}` | `{t['function_name']}` | {t['trap_category']} | "
            f"{t['difficulty']} ({t['difficulty_score']}) | {badge} | {mut:.0%} | {flaky} |"
        )
    synth_failures = report_data.get("synthesis_failures", [])
    if synth_failures:
        lines.extend(
            [
                "",
                "## Synthesis Failures",
                "",
                "| Task ID | Trap Category | Repair Attempts | Final Error |",
                "|---|---|---|---|",
            ]
        )
        for sf in synth_failures:
            err = str(sf.get("final_error", "")).replace("\n", " ")[:180]
            lines.append(
                f"| `{sf.get('task_id', '')}` | {sf.get('trap_category', '')} | "
                f"{sf.get('repair_attempts', 0)} | {err} |"
            )
    lines.append("")
    return "\n".join(lines)


def generate_reports(cfg: AgentTrapConfig) -> tuple[Path, Path]:
    """Write report.json, report.html, and report.md under cfg.paths.runs_dir."""
    runs_dir = Path(cfg.paths.runs_dir)
    runs_dir.mkdir(parents=True, exist_ok=True)
    data = collect_report_data(cfg)
    json_path = runs_dir / "report.json"
    html_path = runs_dir / "report.html"
    md_path = runs_dir / "report.md"
    json_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    html_path.write_text(render_report_html(data), encoding="utf-8")
    md_path.write_text(render_report_md(data), encoding="utf-8")
    return json_path, html_path
