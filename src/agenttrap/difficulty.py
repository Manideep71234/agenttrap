"""Difficulty rating based on oracle size, mutation kill rate, and shortcut resistance."""

from __future__ import annotations

from dataclasses import dataclass

from agenttrap.models import TaskRecord
from agenttrap.validator import ValidationResult


@dataclass
class DifficultyRating:
    """Computed difficulty label and numeric score in [0, 100]."""

    label: str
    score: float


def compute_difficulty(record: TaskRecord, validation: ValidationResult) -> DifficultyRating:
    """Score task difficulty from oracle LOC, mutation kill rate, and shortcut resistance."""
    loc = len([ln for ln in record.spec.reference_solution.splitlines() if ln.strip()])
    loc_score = min(loc * 2.0, 40.0)
    mut_score = validation.mutation_kill_rate * 40.0
    shortcut_zero_count = sum(1 for r in validation.gate3_shortcut_rewards.values() if r == 0.0)
    shortcut_total = max(len(validation.gate3_shortcut_rewards), 1)
    shortcut_score = (shortcut_zero_count / shortcut_total) * 20.0

    total = round(loc_score + mut_score + shortcut_score, 2)
    if total >= 75.0 and loc >= 12:
        label = "hard"
    elif total >= 55.0:
        label = "medium"
    else:
        label = "easy"
    return DifficultyRating(label=label, score=total)
