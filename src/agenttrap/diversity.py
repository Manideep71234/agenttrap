"""Gate 4: Diversity & deduplication checks (TF-IDF, symbol dedup, semantic signature)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from agenttrap.models import TaskRecord


@dataclass
class DiversityResult:
    """Result of Gate 4 diversity check for a candidate task."""

    passed: bool
    max_tfidf_cosine: float
    duplicate_symbol: bool
    semantic_collision: bool
    reason: str


def _normalize_signature(sig: str) -> str:
    """Normalize parameter names away, keeping arity and type annotations."""
    m = re.search(r"\((.*)\)(?:\s*->\s*(.+))?$", sig.strip())
    if not m:
        return sig.strip()
    params_raw, ret = m.group(1), (m.group(2) or "").strip()
    parts = [p.strip() for p in params_raw.split(",") if p.strip()]
    types = []
    for p in parts:
        if ":" in p:
            types.append(p.split(":", 1)[1].split("=", 1)[0].strip())
        else:
            types.append("Any")
    return f"({','.join(types)})->{ret}"


def check_diversity(
    candidate: TaskRecord,
    accepted: list[TaskRecord],
    *,
    max_cosine: float = 0.70,
) -> DiversityResult:
    """Check TF-IDF cosine < max_cosine, (target_file, func) uniqueness, and semantic collision."""
    if not accepted:
        return DiversityResult(
            passed=True,
            max_tfidf_cosine=0.0,
            duplicate_symbol=False,
            semantic_collision=False,
            reason="first task",
        )

    cand_key = (candidate.spec.target_file, candidate.function_name)
    for prev in accepted:
        if (prev.spec.target_file, prev.function_name) == cand_key:
            return DiversityResult(
                passed=False,
                max_tfidf_cosine=1.0,
                duplicate_symbol=True,
                semantic_collision=True,
                reason=f"Duplicate (target_file, function_name): {cand_key}",
            )

    cand_sem = (
        candidate.spec.trap_category,
        _normalize_signature(candidate.spec.function_signature),
    )
    for prev in accepted:
        prev_sem = (prev.spec.trap_category, _normalize_signature(prev.spec.function_signature))
        if prev_sem == cand_sem and prev.spec.target_file == candidate.spec.target_file:
            return DiversityResult(
                passed=False,
                max_tfidf_cosine=0.0,
                duplicate_symbol=False,
                semantic_collision=True,
                reason=f"Semantic collision on {cand_sem} in {candidate.spec.target_file}",
            )

    corpus = [t.spec.instruction for t in accepted] + [candidate.spec.instruction]
    vec = TfidfVectorizer(stop_words="english")
    matrix = vec.fit_transform(corpus)
    sims = cosine_similarity(matrix[-1:], matrix[:-1]).flatten()
    max_sim = float(sims.max()) if len(sims) else 0.0

    if max_sim >= max_cosine:
        return DiversityResult(
            passed=False,
            max_tfidf_cosine=round(max_sim, 4),
            duplicate_symbol=False,
            semantic_collision=False,
            reason=f"TF-IDF cosine {max_sim:.3f} >= {max_cosine:.2f}",
        )

    return DiversityResult(
        passed=True,
        max_tfidf_cosine=round(max_sim, 4),
        duplicate_symbol=False,
        semantic_collision=False,
        reason="ok",
    )
