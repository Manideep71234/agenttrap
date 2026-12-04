"""Typer CLI entrypoint for AgentTrap."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from agenttrap.analyzer import AnalysisResult, analyze_repository
from agenttrap.builder import build_dataset
from agenttrap.config import load_config
from agenttrap.llm import ProviderRouter
from agenttrap.logging_utils import setup_logging
from agenttrap.reporter import generate_reports
from agenttrap.static_export import export_static_site
from agenttrap.synthesizer import synthesize_tasks
from agenttrap.validator import validate_all_tasks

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
    test_runs: Annotated[
        int, typer.Option("--test-runs", help="Number of pytest runs for flakiness check")
    ] = 3,
    skip_tests: Annotated[
        bool, typer.Option("--skip-tests", help="Skip running baseline pytest suite")
    ] = False,
) -> None:
    """Analyze target repository seams and record stable pass_to_pass tests."""
    cfg = load_config(config)
    logger = setup_logging(cfg.paths.runs_dir)
    out_path = output or (Path(cfg.paths.runs_dir) / "analysis.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    logger.info("Starting repository analysis -> %s", out_path)
    result = analyze_repository(cfg, runs=test_runs, skip_tests=skip_tests)
    out_path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    typer.echo(
        f"Analyzed {result.repo_name}@{result.base_commit[:8]}: "
        f"{len(result.seams)} modules, {len(result.pass_to_pass)} stable tests, "
        f"{len(result.flaky_tests)} flaky dropped -> {out_path}"
    )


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
    analysis_path = Path(cfg.paths.runs_dir) / "analysis.json"
    if not analysis_path.exists():
        raise typer.BadParameter(f"Missing {analysis_path}. Run `agenttrap analyze` first.")
    analysis = AnalysisResult.model_validate_json(analysis_path.read_text(encoding="utf-8"))
    router = ProviderRouter(cfg.llm)
    router.validate_models()
    n = count if count is not None else cfg.synthesis.target_tasks
    logger.info("Starting task synthesis (target=%d, resume=%s)", n, resume)
    records = synthesize_tasks(cfg, analysis, router, count=n, resume=resume)
    typer.echo(f"Generated {len(records)} tasks in {cfg.paths.runs_dir}/tasks/")


@app.command()
def validate(
    config: ConfigOpt = Path("config.yaml"),
    resume: Annotated[
        bool, typer.Option("--resume", help="Skip already-validated tasks")
    ] = False,
    local: Annotated[
        bool, typer.Option("--local", help="Use local subprocess runner instead of Docker")
    ] = False,
) -> None:
    """Run the 5-gate validation harness on synthesized tasks."""
    cfg = load_config(config)
    logger = setup_logging(cfg.paths.runs_dir)
    logger.info("Starting 5-gate validation (resume=%s, docker=%s)", resume, not local)
    results = validate_all_tasks(cfg, resume=resume, use_docker=not local)
    passed = sum(1 for r in results if r.accepted)
    typer.echo(
        f"Validated {len(results)} tasks: {passed} accepted, {len(results) - passed} rejected"
    )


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
    out_dir, count, checked = build_dataset(cfg, output_dir=output)
    logger.info("Built Harbor dataset (%d tasks, harbor_checked=%s) -> %s", count, checked, out_dir)
    typer.echo(f"Exported {count} validated Harbor tasks -> {out_dir} (harbor_check={checked})")


@app.command()
def report(
    config: ConfigOpt = Path("config.yaml"),
) -> None:
    """Generate report.html, report.json, and report.md from validation results."""
    cfg = load_config(config)
    logger = setup_logging(cfg.paths.runs_dir)
    json_path, html_path = generate_reports(cfg)
    logger.info("Generated reports: %s, %s", json_path, html_path)
    typer.echo(f"Generated {json_path}, {html_path}, and {html_path.with_suffix('.md')}")


@app.command()
def ui(
    host: Annotated[
        str, typer.Option("--host", help="Bind host (loopback recommended)")
    ] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port", help="Bind port")] = 8000,
    open_browser: Annotated[
        bool, typer.Option("--open", help="Open dashboard in default browser")
    ] = False,
    allow_lan: Annotated[
        bool, typer.Option("--allow-lan", help="Allow non-loopback bind with bearer token auth")
    ] = False,
    config: ConfigOpt = Path("config.yaml"),
) -> None:
    """Launch the local AgentTrap FastAPI dashboard/API."""
    try:
        import uvicorn  # noqa: PLC0415
    except ImportError as exc:
        typer.echo(
            "UI dependencies are not installed. Install with:\n  pip install 'agenttrap[ui]'",
            err=True,
        )
        raise typer.Exit(code=1) from exc

    is_loopback = host in ("127.0.0.1", "localhost", "::1")
    auth_token: str | None = None
    if not is_loopback:
        if not allow_lan:
            typer.echo(
                f"ERROR: Refusing to bind to non-loopback host '{host}' without --allow-lan.",
                err=True,
            )
            raise typer.Exit(code=1)
        import secrets  # noqa: PLC0415

        auth_token = secrets.token_urlsafe(32)
        typer.echo(
            f"WARNING: Binding to non-loopback host '{host}' with --allow-lan.\n"
            f"Bearer token (shown once): {auth_token}"
        )

    from agenttrap.web_ui import create_app  # noqa: PLC0415

    app_instance = create_app(config_path=config, auth_token=auth_token)
    if open_browser:
        import threading  # noqa: PLC0415
        import webbrowser  # noqa: PLC0415

        threading.Timer(1.0, lambda: webbrowser.open(f"http://{host}:{port}")).start()

    uvicorn.run(app_instance, host=host, port=port)


@app.command("export-static")
def export_static(
    out: Annotated[
        Path, typer.Option("--out", "-o", help="Output directory for static site JSON")
    ] = Path("site_data"),
    config: ConfigOpt = Path("config.yaml"),
) -> None:
    """Export redacted static JSON data from dataset/ and runs/ for GitHub Pages."""
    cfg = load_config(config)
    out_dir = export_static_site(cfg, out)
    typer.echo(f"Exported static site data -> {out_dir}")


if __name__ == "__main__":
    app()
