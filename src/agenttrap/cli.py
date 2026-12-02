"""Typer CLI entrypoint for AgentTrap."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from agenttrap.config import load_config
from agenttrap.logging_utils import setup_logging

app = typer.Typer(
    name="agenttrap",
    help="Zero-budget, local-first factory for reward-hack-resistant Harbor benchmark tasks.",
    no_args_is_help=True,
)

ConfigOpt = Annotated[Path, typer.Option("--config", "-c", help="Path to config.yaml")]


@app.command()
def analyze(
    config: ConfigOpt = Path("config.yaml"),
    output: Annotated[
        Path | None, typer.Option("--output", "-o", help="Output path for analysis.json")
    ] = None,
) -> None:
    """Analyze target repository seams and record stable pass_to_pass tests."""
    cfg = load_config(config)
    logger = setup_logging(cfg.paths.runs_dir)
    out_path = output or (Path(cfg.paths.runs_dir) / "analysis.json")
    logger.info("Starting repository analysis -> %s", out_path)
    typer.echo(f"analyze: configured for {cfg.repo.name}@{cfg.repo.base_commit[:8]} -> {out_path}")


@app.command()
def generate(
    config: ConfigOpt = Path("config.yaml"),
    count: Annotated[
        int | None, typer.Option("--count", "-n", help="Number of tasks to synthesize")
    ] = None,
    resume: Annotated[
        bool, typer.Option("--resume", help="Skip already-synthesized tasks")
    ] = False,
) -> None:
    """Synthesize adversarial Harbor tasks from analyzed seams."""
    cfg = load_config(config)
    logger = setup_logging(cfg.paths.runs_dir)
    n = count if count is not None else cfg.synthesis.target_tasks
    logger.info("Starting task synthesis (target=%d, resume=%s)", n, resume)
    typer.echo(f"generate: target={n}, resume={resume}")


@app.command()
def validate(
    config: ConfigOpt = Path("config.yaml"),
    resume: Annotated[
        bool, typer.Option("--resume", help="Skip already-validated tasks")
    ] = False,
) -> None:
    """Run the 5-gate validation harness on synthesized tasks."""
    cfg = load_config(config)
    logger = setup_logging(cfg.paths.runs_dir)
    logger.info("Starting 5-gate validation (resume=%s)", resume)
    typer.echo(f"validate: resume={resume}")


@app.command()
def build(
    config: ConfigOpt = Path("config.yaml"),
    output: Annotated[
        Path | None, typer.Option("--output", "-o", help="Output dataset directory")
    ] = None,
) -> None:
    """Export validated tasks into a Harbor-compliant dataset/ directory."""
    cfg = load_config(config)
    logger = setup_logging(cfg.paths.runs_dir)
    out_dir = output or Path(cfg.paths.dataset_dir)
    logger.info("Building Harbor dataset -> %s", out_dir)
    typer.echo(f"build: output={out_dir}")


@app.command()
def report(
    config: ConfigOpt = Path("config.yaml"),
) -> None:
    """Generate report.html and report.json from validation results."""
    cfg = load_config(config)
    logger = setup_logging(cfg.paths.runs_dir)
    logger.info("Generating report in %s", cfg.paths.runs_dir)
    typer.echo(f"report: runs_dir={cfg.paths.runs_dir}")


if __name__ == "__main__":
    app()
