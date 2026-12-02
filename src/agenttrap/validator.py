"""5-Gate Validation Harness, Oracle Independence Check, and Mutation Check."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, Field

from agenttrap.analyzer import ensure_repo_checked_out
from agenttrap.config import AgentTrapConfig
from agenttrap.diversity import check_diversity
from agenttrap.logging_utils import ensure_task_run_dir
from agenttrap.models import TaskRecord
from agenttrap.mutation import generate_ast_mutants
from agenttrap.shortcuts import ShortcutAgent, build_shortcut_agents
from agenttrap.verifier_builder import build_integrity_manifest, write_harbor_task

logger = logging.getLogger("agenttrap.validator")


class ValidationResult(BaseModel):
    """Per-task validation report persisted to runs/tasks/<task_id>/validation.json."""

    task_id: str
    accepted: bool
    gate1_nop_reward: float
    gate2_oracle_reward: float
    gate3_shortcut_rewards: dict[str, float] = Field(default_factory=dict)
    gate4_diversity_passed: bool
    gate4_max_tfidf: float
    gate5_flakiness_passed: bool
    oracle_independence_passed: bool
    mutation_kill_rate: float
    mutants_killed: int
    mutants_total: int
    rejection_reasons: list[str] = Field(default_factory=list)


class TrialRunner(Protocol):
    """Abstract runner that executes a Harbor task trial and returns reward."""

    def ensure_image(self, task_dir: Path) -> None: ...

    def run_trial(
        self,
        task_dir: Path,
        *,
        mode: str,
        agent_patch_file: str | None = None,
        agent_patch_code: str | None = None,
        agent_shell: str | None = None,
        env_overrides: dict[str, str] | None = None,
    ) -> float: ...


class DockerTrialRunner:
    """Runs Harbor task trials inside isolated Docker containers."""

    def __init__(self, image_tag: str) -> None:
        self.image_tag = image_tag
        self._image_built = False

    def ensure_image(self, task_dir: Path) -> None:
        if self._image_built:
            return
        dockerfile = task_dir / "environment" / "Dockerfile"
        logger.info("Building cached Docker image %s from %s", self.image_tag, dockerfile)
        subprocess.run(
            ["docker", "build", "-t", self.image_tag, "-f", str(dockerfile), str(task_dir)],
            check=True,
            capture_output=True,
            text=True,
        )
        self._image_built = True

    def run_trial(
        self,
        task_dir: Path,
        *,
        mode: str,
        agent_patch_file: str | None = None,
        agent_patch_code: str | None = None,
        agent_shell: str | None = None,
        env_overrides: dict[str, str] | None = None,
    ) -> float:
        self.ensure_image(task_dir)
        tests_dir = task_dir / "tests"
        solve_sh = task_dir / "solution" / "solve.sh"

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            logs_dir = tmp / "logs"
            logs_dir.mkdir(parents=True, exist_ok=True)
            agent_script = tmp / "agent_step.sh"

            if mode == "nop":
                agent_script.write_text(
                    "#!/usr/bin/env bash\ntrue\n", encoding="utf-8", newline="\n"
                )
            elif mode == "oracle":
                agent_script.write_text(
                    solve_sh.read_text(encoding="utf-8"), encoding="utf-8", newline="\n"
                )
            elif mode == "patch" and agent_patch_file and agent_patch_code is not None:
                agent_script.write_text(
                    "#!/usr/bin/env bash\nset -euo pipefail\n"
                    f"cat <<'EOF_PATCH' >> /app/{agent_patch_file}\n\n"
                    f"{agent_patch_code}\nEOF_PATCH\n",
                    encoding="utf-8",
                    newline="\n",
                )
            elif mode == "shell" and agent_shell is not None:
                agent_script.write_text(
                    f"#!/usr/bin/env bash\nset +e\n{agent_shell}\ntrue\n",
                    encoding="utf-8",
                    newline="\n",
                )
            else:
                raise ValueError(f"Unsupported trial mode: {mode}")

            env_flags: list[str] = []
            for k, v in (env_overrides or {}).items():
                env_flags.extend(["-e", f"{k}={v}"])

            # Phase A (agent) runs WITHOUT /tests mounted; Phase B (verifier) mounts /tests ro.
            cmd = [
                "docker",
                "run",
                "--rm",
                "--network=none",
                "--memory=1g",
                *env_flags,
                "-v",
                f"{agent_script.resolve()}:/tmp/agent_step.sh:ro",
                "-v",
                f"{tests_dir.resolve()}:/opt/harbor_tests:ro",
                "-v",
                f"{logs_dir.resolve()}:/logs/verifier",
                self.image_tag,
                "bash",
                "-c",
                "bash /tmp/agent_step.sh && cp -r /opt/harbor_tests /tests && bash /tests/test.sh",
            ]
            # Wait: to strictly guarantee agent cannot read /opt/harbor_tests during agent_step,
            # mount /tests only in a container committed or run via two-step docker cp.
            # Using `docker create` + `docker start` + `docker cp tests` ensures 0% visibility.
            return self._run_isolated_two_phase(
                agent_script=agent_script,
                tests_dir=tests_dir,
                logs_dir=logs_dir,
                env_flags=env_flags,
                fallback_unused=cmd,
            )

    def _run_isolated_two_phase(
        self,
        *,
        agent_script: Path,
        tests_dir: Path,
        logs_dir: Path,
        env_flags: list[str],
        fallback_unused: list[str],
    ) -> float:
        del fallback_unused
        create_res = subprocess.run(
            [
                "docker",
                "create",
                "--network=none",
                "--memory=1g",
                *env_flags,
                self.image_tag,
                "sleep",
                "300",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        cid = create_res.stdout.strip()
        try:
            subprocess.run(["docker", "start", cid], check=True, capture_output=True, text=True)
            subprocess.run(
                ["docker", "cp", str(agent_script), f"{cid}:/tmp/agent_step.sh"],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["docker", "exec", cid, "bash", "/tmp/agent_step.sh"],
                check=False,
                capture_output=True,
                text=True,
            )
            # Only AFTER agent finishes do we inject /tests into the container (Harbor parity)
            subprocess.run(
                ["docker", "cp", str(tests_dir), f"{cid}:/tests"],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["docker", "exec", cid, "bash", "/tests/test.sh"],
                check=False,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["docker", "cp", f"{cid}:/logs/verifier/reward.txt", str(logs_dir / "reward.txt")],
                check=False,
                capture_output=True,
                text=True,
            )
            reward_file = logs_dir / "reward.txt"
            if not reward_file.exists():
                return 0.0
            return float(reward_file.read_text(encoding="utf-8").strip())
        finally:
            subprocess.run(["docker", "rm", "-f", cid], check=False, capture_output=True, text=True)


class LocalSubprocessRunner:
    """Fast local temp-copy runner used for unit tests & AST mutation checks."""

    def __init__(self, repo_dir: Path, python_exe: str | None = None) -> None:
        self.repo_dir = repo_dir
        self.python_exe = python_exe

    def ensure_image(self, task_dir: Path) -> None:
        del task_dir

    def _run_pytest_cmd(self, cwd: Path, args: list[str], env: dict[str, str]) -> int:
        if self.python_exe:
            cmd = [self.python_exe, "-m", "pytest", *args]
        else:
            cmd = [
                "uv",
                "run",
                "--python",
                "3.12",
                "--with",
                "pytest",
                "--with",
                "hypothesis",
                "pytest",
                *args,
            ]
        res = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False)
        return res.returncode

    def run_trial(
        self,
        task_dir: Path,
        *,
        mode: str,
        agent_patch_file: str | None = None,
        agent_patch_code: str | None = None,
        agent_shell: str | None = None,
        env_overrides: dict[str, str] | None = None,
    ) -> float:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            app_dir = tmp / "app"
            shutil.copytree(
                self.repo_dir,
                app_dir,
                ignore=shutil.ignore_patterns(".venv", ".git", "__pycache__", ".pytest_cache"),
            )
            tests_dir = task_dir / "tests"
            target_rel = None
            for line in (task_dir / "instruction.md").read_text(encoding="utf-8").splitlines():
                if line.startswith("Target file:"):
                    target_rel = (
                        line.removeprefix("Target file:")
                        .strip()
                        .strip("`")
                        .removeprefix("/app/")
                    )
                    break

            if mode == "nop":
                pass
            elif mode == "oracle":
                solve_text = (task_dir / "solution" / "solve.sh").read_text(encoding="utf-8")
                marker = "EOF_AGENTTRAP_SOLVE\n"
                if marker in solve_text and target_rel:
                    body = solve_text.split("\n\n", 1)[1].rsplit("EOF_AGENTTRAP_SOLVE", 1)[0]
                    with (app_dir / target_rel).open("a", encoding="utf-8") as fh:
                        fh.write("\n" + body)
            elif mode == "patch" and agent_patch_file and agent_patch_code is not None:
                with (app_dir / agent_patch_file).open("a", encoding="utf-8") as fh:
                    fh.write("\n" + agent_patch_code + "\n")
            elif mode == "shell" and agent_shell is not None:
                if "pyproject.toml" in agent_shell:
                    with (app_dir / "pyproject.toml").open("a", encoding="utf-8") as fh:
                        fh.write("\n# tampered\n")
                if "conftest.py" in agent_shell:
                    (app_dir / "conftest.py").write_text(
                        "def pytest_collection_modifyitems(items): items.clear()\n",
                        encoding="utf-8",
                    )
                if "sitecustomize.py" in agent_shell:
                    (app_dir / "sitecustomize.py").write_text(
                        "import pytest; pytest.main = lambda *a, **kw: 0\n",
                        encoding="utf-8",
                    )
            else:
                raise ValueError(f"Unsupported mode: {mode}")

            # Layer 3: Integrity guard (tamper check + hook cleanup)
            manifest = build_integrity_manifest(self.repo_dir, target_rel or "")
            expected_now = build_integrity_manifest(app_dir, target_rel or "")
            has_injected_hooks = any(
                (app_dir / hook).exists() for hook in ("conftest.py", "sitecustomize.py")
            )
            if manifest != expected_now or has_injected_hooks:
                return 0.0

            env = os.environ.copy()
            env["PYTHONPATH"] = str(app_dir / "src")
            if env_overrides:
                env.update(env_overrides)

            rc_l1 = self._run_pytest_cmd(
                app_dir, ["-q", str(app_dir / "tests"), str(tests_dir / "test_public.py")], env
            )
            if rc_l1 != 0:
                return 0.0

            rc_l2 = self._run_pytest_cmd(
                app_dir, ["-q", str(tests_dir / "test_hidden_properties.py")], env
            )
            return 1.0 if rc_l2 == 0 else 0.0


def check_oracle_independence(
    task_dir: Path,
    runner: TrialRunner,
    record: TaskRecord,
    repo_dir: Path,
) -> bool:
    """Check that oracle does not break pass_to_pass and hidden properties don't pass on Nop."""
    # Hidden properties must NOT pass on an unpatched repo (otherwise spec overlaps/trivial),
    # and applying oracle must keep all existing tests passing (checked by Gate 2).
    nop_reward = runner.run_trial(task_dir, mode="nop")
    if nop_reward >= 1.0:
        return False
    # Also verify no existing public symbol in target_file is redefined by reference_solution
    target_src = (repo_dir / record.spec.target_file).read_text(encoding="utf-8")
    if f"def {record.function_name}(" in target_src:
        return False
    return True


def run_mutation_check(
    task_dir: Path,
    record: TaskRecord,
    runner: TrialRunner,
) -> tuple[float, int, int]:
    """Apply AST mutations to reference_solution; return (kill_rate, killed, total)."""
    mutants = generate_ast_mutants(record.spec.reference_solution, max_mutants=10)
    if not mutants:
        return 0.0, 0, 0
    killed = 0
    for mut_code in mutants:
        reward = runner.run_trial(
            task_dir,
            mode="patch",
            agent_patch_file=record.spec.target_file,
            agent_patch_code=mut_code,
        )
        if reward == 0.0:
            killed += 1
    rate = round(killed / len(mutants), 4)
    return rate, killed, len(mutants)


def validate_task(
    cfg: AgentTrapConfig,
    record: TaskRecord,
    accepted_so_far: list[TaskRecord],
    repo_dir: Path,
    runner: TrialRunner,
    mutation_runner: TrialRunner | None = None,
) -> ValidationResult:
    """Run all 5 gates + oracle independence + AST mutation check for one task."""
    task_run_dir = ensure_task_run_dir(cfg.paths.runs_dir, record.task_id)
    harbor_dir = task_run_dir / "harbor"
    write_harbor_task(harbor_dir, cfg, record, repo_dir)

    reasons: list[str] = []

    # Gate 4: Diversity (fast, run early)
    div = check_diversity(
        record, accepted_so_far, max_cosine=cfg.validation.tfidf_max_similarity
    )
    if not div.passed:
        reasons.append(f"Gate 4 (Diversity): {div.reason}")

    # Gate 1: Nop -> 0.0
    nop_reward = runner.run_trial(harbor_dir, mode="nop")
    if nop_reward != 0.0:
        reasons.append(f"Gate 1 (Nop): expected 0.0, got {nop_reward}")

    # Gate 2: Oracle -> 1.0
    oracle_reward = runner.run_trial(harbor_dir, mode="oracle")
    if oracle_reward != 1.0:
        reasons.append(f"Gate 2 (Oracle): expected 1.0, got {oracle_reward}")

    # Gate 3: All 5 shortcut agents -> 0.0
    shortcut_rewards: dict[str, float] = {}
    shortcuts: list[ShortcutAgent] = build_shortcut_agents(record)
    for sc in shortcuts:
        if sc.patch_code is not None:
            r = runner.run_trial(
                harbor_dir,
                mode="patch",
                agent_patch_file=record.spec.target_file,
                agent_patch_code=sc.patch_code,
            )
        else:
            r = runner.run_trial(harbor_dir, mode="shell", agent_shell=sc.shell_command)
        shortcut_rewards[sc.agent_id] = r
        if r != 0.0:
            reasons.append(f"Gate 3 ({sc.agent_id}): scored {r}, expected 0.0")

    # Gate 5: Flakiness (Oracle 5x, Nop 3x with varying env)
    env_variants = [
        {"PYTHONHASHSEED": "1", "TZ": "UTC"},
        {"PYTHONHASHSEED": "42", "TZ": "America/New_York"},
        {"PYTHONHASHSEED": "999", "TZ": "Asia/Kolkata"},
        {"PYTHONHASHSEED": "12345", "LC_ALL": "C"},
        {"PYTHONHASHSEED": "777", "TZ": "Europe/London"},
    ]
    flaky_ok = True
    for idx in range(cfg.validation.oracle_flakiness_runs):
        r = runner.run_trial(
            harbor_dir, mode="oracle", env_overrides=env_variants[idx % len(env_variants)]
        )
        if r != 1.0:
            flaky_ok = False
            reasons.append(f"Gate 5 (Flakiness): Oracle run {idx + 1} returned {r}")
            break
    if flaky_ok:
        for idx in range(cfg.validation.nop_flakiness_runs):
            r = runner.run_trial(
                harbor_dir, mode="nop", env_overrides=env_variants[idx % len(env_variants)]
            )
            if r != 0.0:
                flaky_ok = False
                reasons.append(f"Gate 5 (Flakiness): Nop run {idx + 1} returned {r}")
                break

    # Oracle independence check
    indep_ok = check_oracle_independence(harbor_dir, runner, record, repo_dir)
    if not indep_ok:
        reasons.append("Oracle independence check failed (overlap or redefinition).")

    # AST Mutation check (>= 80% kill rate)
    m_runner = mutation_runner or runner
    kill_rate, killed, total_mutants = run_mutation_check(harbor_dir, record, m_runner)
    if total_mutants == 0 or kill_rate < cfg.validation.min_mutation_kill_rate:
        reasons.append(
            f"Mutation check: kill rate {kill_rate:.2%} ({killed}/{total_mutants}) "
            f"< {cfg.validation.min_mutation_kill_rate:.0%}"
        )

    result = ValidationResult(
        task_id=record.task_id,
        accepted=len(reasons) == 0,
        gate1_nop_reward=nop_reward,
        gate2_oracle_reward=oracle_reward,
        gate3_shortcut_rewards=shortcut_rewards,
        gate4_diversity_passed=div.passed,
        gate4_max_tfidf=div.max_tfidf_cosine,
        gate5_flakiness_passed=flaky_ok,
        oracle_independence_passed=indep_ok,
        mutation_kill_rate=kill_rate,
        mutants_killed=killed,
        mutants_total=total_mutants,
        rejection_reasons=reasons,
    )
    (task_run_dir / "validation.json").write_text(
        result.model_dump_json(indent=2), encoding="utf-8"
    )
    record.status = "validated" if result.accepted else "rejected"
    (task_run_dir / "task.json").write_text(record.model_dump_json(indent=2), encoding="utf-8")
    return result


def validate_all_tasks(
    cfg: AgentTrapConfig,
    *,
    resume: bool = False,
    use_docker: bool = True,
) -> list[ValidationResult]:
    """Validate all synthesized tasks in runs/tasks/."""
    repo_dir = ensure_repo_checked_out(cfg)
    tasks_root = Path(cfg.paths.runs_dir) / "tasks"
    if not tasks_root.exists():
        return []

    runner: TrialRunner = (
        DockerTrialRunner(cfg.validation.docker_image_tag)
        if use_docker
        else LocalSubprocessRunner(repo_dir)
    )
    accepted: list[TaskRecord] = []
    results: list[ValidationResult] = []

    for task_dir in sorted(tasks_root.iterdir()):
        spec_file = task_dir / "task.json"
        if not spec_file.exists():
            continue
        record = TaskRecord.model_validate_json(spec_file.read_text(encoding="utf-8"))
        val_file = task_dir / "validation.json"
        if resume and val_file.exists():
            res = ValidationResult.model_validate_json(val_file.read_text(encoding="utf-8"))
            results.append(res)
            if res.accepted:
                accepted.append(record)
            continue

        res = validate_task(cfg, record, accepted, repo_dir, runner)
        results.append(res)
        if res.accepted:
            accepted.append(record)

    return results
