#!/usr/bin/env bash
set -euo pipefail

run_cli() {
  if command -v uv >/dev/null 2>&1; then
    uv run agenttrap "$@"
  elif [ -x ".venv/Scripts/agenttrap.exe" ]; then
    .venv/Scripts/agenttrap.exe "$@"
  else
    python -m agenttrap.cli "$@"
  fi
}

echo "=== AgentTrap 2-Minute Demo ==="
echo "1. Analyzing pallets/itsdangerous seams and baseline tests..."
run_cli analyze

echo "2. Synthesizing 15 adversarial tasks (with disk cache & --resume)..."
run_cli generate --count 15 --resume

echo "3. Running 5-gate validation harness in Docker..."
run_cli validate --resume

echo "4. Exporting validated Harbor dataset..."
run_cli build

echo "5. Generating report.html, report.json, and report.md..."
run_cli report

echo "Done! Inspect runs/report.html and dataset/."
