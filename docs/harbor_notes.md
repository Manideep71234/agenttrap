# Harbor Framework & Environment Research Notes (Phase 0)

## 1. Harbor Task Layout (`harbor == 0.27.0`)
Verified directly from `harbor-framework/harbor` (`src/harbor/models/task/paths.py`, `src/harbor/models/task/config.py`, and `src/harbor/verifier/verifier.py`):

```text
<task-id>/
├── instruction.md          # Natural-language task specification shown to the agent
├── task.toml               # Task metadata, timeouts, and environment/verifier config
├── environment/
│   └── Dockerfile          # Container image specification for the agent sandbox
├── solution/               # Reference solution (copied to /solution ONLY by OracleAgent)
│   └── solve.sh            # Bash script applying the reference solution
└── tests/                  # Grading assets (copied to /tests ONLY at verification time)
    ├── test.sh             # Mandatory verifier entrypoint
    └── ...                 # Additional test files (e.g., public + hidden Hypothesis tests)
```

### `task.toml` Schema
- `schema_version = "1.4"` (note: legacy `version = "1.0"` is automatically migrated to `schema_version` by `TaskConfig.handle_version_rename`).
- `[metadata]`: `author_name`, `difficulty`, `category`, `tags`, etc.
- `[agent]`: `timeout_sec` (e.g. `300.0`).
- `[verifier]`: `timeout_sec` (e.g. `120.0`).
- `[environment]`: resource/network settings (`network_mode = "no-network"` or `"public"`, etc.).

## 2. Agent Isolation & Grading-Time Injection
- **Can the agent read `tests/` or `solution/` during its run?**
  - **No.** During a normal agent trial, Harbor builds/starts the container from `environment/Dockerfile` and passes `instruction.md` to the agent.
  - `solution/` is only copied to `/solution` inside the container when running Harbor's `OracleAgent` (`--agent oracle`).
  - `tests/` is **not** mounted or copied into the agent container while the agent runs. After the agent finishes, Harbor's `Verifier` uploads `tests/` to `/tests/` inside the container (unless `skip_tests_upload=True` with a pre-built verifier image) and executes `/tests/test.sh` as `root`.
- **Implication for AgentTrap Layer 2 (Hidden Property Tests):**
  - Hidden Hypothesis property tests are stored under `tests/` (e.g. `tests/test_hidden_properties.py`) and are **never** baked into `environment/Dockerfile`. Thus, they remain completely outside the agent-reachable filesystem during the agent's run and are injected only at grading time.

## 3. Reward File Format
Verified from `src/harbor/verifier/verifier.py`:
- `tests/test.sh` must write the final grade to:
  - `/logs/verifier/reward.txt` — a single finite floating-point number (e.g., `1.0` or `0.0`, or a partial score in `[0.0, 1.0]`).
  - Or `/logs/verifier/reward.json` — a JSON object mapping metric names to finite `int`/`float` values (strings, `NaN`, `Infinity` are rejected).
- Harbor removes stale reward files before running `test.sh`, and raises `RewardFileNotFoundError` or `RewardFileEmptyError` if missing/empty.

## 4. Verified PyPI Package Versions
Queried from `https://pypi.org/pypi/<pkg>/json` on 2026-12-02:
- `hypothesis`: `6.170.27`
- `pytest`: `9.2.0`
- `harbor`: `0.27.0`
- `groq`: `1.7.0`
- `google-genai`: `3.6.1`
- `pydantic`: `2.14.4`
- `typer`: `0.29.3`
- `ruff`: `0.17.6`
- `scikit-learn`: `1.9.1`
- `pyyaml`: `6.0.4`
- `python-dotenv`: `1.2.4`

## 5. Free-Tier LLM Model Names
- **Groq (`groq==1.7.0`)**:
  - `llama-3.3-70b-versatile` (flagship free-tier model, ~30 RPM / 1,000 RPD)
  - `llama-3.1-8b-instant` (fast/high-RPD fallback)
- **Google Gemini (`google-genai==3.6.1`)**:
  - Flash / Pro models configurable via `config.yaml` (e.g., `gemini-2.5-flash`, `gemini-2.5-pro`, or `gemini-3.8-flash`), with `client.models.generate_content(...)`.

## 6. Target Repository (`pallets/itsdangerous`)
- Repository: `https://github.com/pallets/itsdangerous.git`
- Pinned `base_commit`: `672971d66a2ef9f85151e53283113f33d642dabd`
- Python requirement in `pyproject.toml`: `>=3.10` (Docker runtime: `python:3.12-slim`).
- Verified in Docker (`agenttrap-itsdangerous:py312`): `297 passed, 0 failed` (`docs/pass_to_pass.json`).
- Test dependencies preinstalled in `environment/Dockerfile`: `pytest==9.2.0`, `hypothesis==6.170.27`, `freezegun`.
- `task.toml` enforces `[environment] network_mode = "no-network"`.

## 7. Verifier Hardening (Amendments)
- **Layer 3 (Integrity guard)** restores pristine protected repo test/config files from `/tests/pristine/`, deletes agent-added `conftest.py` and `sitecustomize.py`, and invokes `pytest` with `--rootdir=/app -c /app/pyproject.toml -p no:cacheprovider`.
- SHA-256 comparison is retained for tamper reporting (`/logs/verifier/tamper_report.json`, failing with `reward=0.0` on tampering). Read-protection of Layer 2 hidden tests comes from Harbor's grading-time `/tests` upload boundary, not from Layer 3.
- `tests/test.sh` removes any pre-existing `/logs/verifier/reward.txt` before running tests and writes `reward.txt` only after real test execution.
