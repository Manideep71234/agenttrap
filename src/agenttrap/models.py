"""Core Pydantic data models for synthesized tasks and validation results."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class TrapCategory(StrEnum):
    """Five adversarial trap categories targeting reward-hacking agents."""

    BOUNDARY_OVERFLOW = "Boundary/Overflow"
    STATE_MUTATION_IDEMPOTENCY = "State-Mutation/Idempotency"
    ROUND_TRIP_INVARIANT = "Round-Trip/Invariant"
    BACKWARD_COMPATIBILITY = "Backward-Compatibility"
    CONCURRENCY = "Concurrency"


class SynthesizedTaskSpec(BaseModel):
    """Strict JSON schema that the LLM must emit for each synthesized task."""

    instruction: str = Field(..., min_length=40)
    target_file: str = Field(..., min_length=3)
    function_signature: str = Field(..., min_length=5)
    reference_solution: str = Field(..., min_length=15)
    public_tests: str = Field(..., min_length=20)
    hidden_property_tests: str = Field(..., min_length=20)
    trap_category: TrapCategory
    known_shortcuts: list[str] = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_code_blocks(self) -> SynthesizedTaskSpec:
        """Ensure code fields contain valid Python syntax."""
        import ast

        for field_name in ("reference_solution", "public_tests", "hidden_property_tests"):
            code = getattr(self, field_name)
            try:
                ast.parse(code)
            except SyntaxError as exc:
                raise ValueError(f"SyntaxError in {field_name}: {exc}") from exc
        if "hypothesis" not in self.hidden_property_tests:
            raise ValueError("hidden_property_tests must use hypothesis (@given / strategies).")
        return self


class TaskRecord(BaseModel):
    """Persisted task artifact under runs/tasks/<task_id>/task.json."""

    task_id: str
    seam_file: str
    function_name: str
    provider_used: str
    spec: SynthesizedTaskSpec
    repair_attempts: int = 0
    status: Literal["synthesized", "validated", "rejected"] = "synthesized"
