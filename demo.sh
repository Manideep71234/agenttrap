#!/usr/bin/env bash
set -euo pipefail

echo "=== AgentTrap 2-Minute Demo ==="
echo "1. Analyzing pallets/itsdangerous seams and baseline tests..."
uv run agenttrap analyze

echo "2. Synthesizing 15 adversarial tasks (with disk cache & --resume)..."
uv run agenttrap generate --count 15 --resume

echo "3. Running 5-gate validation harness in Docker..."
uv run agenttrap validate --resume

echo "4. Exporting validated Harbor dataset..."
uv run agenttrap build

echo "5. Generating report.html and report.json..."
uv run agenttrap report

echo "Done! Inspect runs/report.html and dataset/."
