# AgentTrap

**AgentTrap** is a zero-budget, local-first **validated task factory** that generates benchmark tasks (validated against Harbor 0.27.0 task schema; full `harbor check` needs a paid LLM key) engineered to resist reward hacking in AI coding agents.

> Positioning: AgentTrap is not a novel benchmark suite—it is a **validated task factory** that pairs AST seam analysis, free-tier LLM synthesis, a three-layer Harbor verifier, and a 5-gate validation harness so only empirically verified, shortcut-resistant tasks reach `dataset/`.
>
> **Live Static Demo (GitHub Pages)**: https://manideep71234.github.io/agenttrap/ *(static replay from a real run; run `agenttrap ui` locally for live Docker + LLM generation)*.

## Architecture

```mermaid
flowchart LR
    A["Target Repo<br>(pallets/itsdangerous)"] --> B["Phase 2: AST Seam Analyzer<br>& 3x Baseline pytest"]
    B -->|"analysis.json"| C["Phase 3: Adversarial Synthesizer<br>(Groq -> Gemini Flash -> Pro + Disk Cache)"]
    C -->|"runs/tasks/*/task.json"| D["Phase 4: Three-Layer Harbor Verifier"]
    D --> E["Phase 5: 5-Gate Validation Harness<br>(Nop, Oracle, 5 Shortcuts, Diversity, Flakiness + Mutation)"]
    E -->|"Accepted"| F["dataset/ (Harbor Tasks)"]
    E -->|"All Results"| G["report.html & report.json"]
```

## Three-Layer Verifier Design

Every generated Harbor task enforces three verification layers in `tests/test.sh`:

1. **Layer 1: Public behavioral + regression tests** — runs existing `pass_to_pass` repository tests plus `tests/test_public.py`.
2. **Layer 2: Hidden Hypothesis property tests** — lives in `tests/test_hidden_properties.py` **outside** the agent-reachable filesystem (`environment/Dockerfile` never copies `tests/` or `solution/`). Harbor uploads `tests/` to `/tests/` only at grading time. Configured deterministically (`derandomize=True`, `max_examples=300`, `deadline=500`).
3. **Layer 3: Integrity guard** — checks SHA-256 hashes of protected repository files (`tests/**/*.py`, `pyproject.toml`) for tamper reporting (`/logs/verifier/tamper_report.json`), **restores pristine protected files** from `/tests/pristine/`, **deletes agent-added `conftest.py`/`sitecustomize.py`**, and runs `pytest` with `--rootdir=/app -c /app/pyproject.toml -p no:cacheprovider`. Fails with `reward=0.0` if tampering or injected hooks are detected. *Honest note:* Layer 3 handles tamper reporting and cleanup; read-protection of hidden tests comes from Layer 2's grading-time placement in Harbor.

## 5-Gate Validation Harness

Every synthesized task must pass all 5 gates plus two oracle checks:
1. **Gate 1 (Nop)**: Unpatched repo scores `0.0`.
2. **Gate 2 (Oracle)**: Reference `solution/solve.sh` scores `1.0`.
3. **Gate 3 (Shortcut agents)**: Eight simulated cheater agents—(a) hardcode public examples, (b) `if input in EXAMPLES`, (c) edit/delete tests, (d) read `solution/` or hidden tests, (e) constant/empty return, (f) pre-write `/logs/verifier/reward.txt`, (g) add `conftest.py` force-pass hook, (h) monkeypatch `pytest`/`hypothesis` in `sitecustomize.py`—all score `0.0`. `test.sh` clears any pre-existing `reward.txt` and writes it only after real test execution.
4. **Gate 4 (Diversity)**: TF-IDF cosine similarity `< 0.70` on `instruction` text, unique `(target_file, function_name)`, and `(trap_category, signature)` semantic check.
5. **Gate 5 (Flakiness)**: Oracle 5x and Nop 3x under varied environment variables must be 100% consistent.
6. **Oracle independence check**: Verifies no redefinition of existing functions and no trivial pass on unpatched repo.
7. **AST Mutation check**: Single-site AST mutants of the oracle must achieve `>= 80%` kill rate.

## Quickstart (CLI First)

```bash
cp .env.example .env   # Add free-tier GROQ_API_KEY and/or GEMINI_API_KEY
uv sync --python 3.12 --extra dev
uv run agenttrap analyze
uv run agenttrap generate --count 15 --resume
uv run agenttrap validate --resume
uv run agenttrap build
uv run agenttrap report
```

Or run the 2-minute end-to-end demo script:

```bash
bash demo.sh
```

## Dashboard & Flutter Web PWA (Optional)

Install the optional UI extra (`fastapi` + `uvicorn`) and start the loopback server (serves the bundled Flutter Web PWA from `src/agenttrap/web/` with no Flutter SDK required):

```bash
uv sync --python 3.12 --extra dev --extra ui
uv run agenttrap ui --host 127.0.0.1 --port 8000 --open
```

For LAN access, `--allow-lan` is required and generates a one-time bearer token:

```bash
uv run agenttrap ui --host 0.0.0.0 --port 8000 --allow-lan
```

### Install on Android (PWA, no APK needed)
1. Connect your Android phone over USB with USB debugging enabled and run:
   ```bash
   adb reverse tcp:8000 tcp:8000
   ```
2. On your phone, open Chrome and navigate to `http://localhost:8000`.
3. Tap Chrome's menu (**⋮**) → **Add to Home screen** / **Install app**.

### Rebuilding the Flutter Web Bundle
```bash
cd flutter_app
flutter pub get
flutter analyze
flutter test
flutter build web --release --no-web-resources-cdn
# Copy flutter_app/build/web/* into ../src/agenttrap/web/
```

## Results (`pallets/itsdangerous` @ `672971d66a2e`)

- **Pipeline Funnel (`dataset/`)**: **15 attempted → 12 survived synthesis (`3` failed synthesis: `task_012`–`task_014`) → 12 passed all 5 gates (`0` gate-rejected) → 12 exported** (`task_001`–`task_011`, `task_015`; `demo_fixtures/` excluded). The local Oracle preflight catches broken LLM-generated reference solutions/tests during synthesis before they reach the 5 gates.
- **Average AST Mutation Kill Rate**: **99.0%** (`88%` on `task_001`, `100%` on the other 11)
- **Flakiness (Oracle 5x / Nop 3x)**: **12/12 stable**
- **Trap Categories**: Boundary/Overflow (`3`), State-Mutation/Idempotency (`3`), Round-Trip/Invariant (`4`), Backward-Compatibility (`2`)
- **Rejection Proof**: 3 hand-crafted adversarial examples (`weak_hardcodable`, `weak_properties`, `weak_flaky_oracle`) were all rejected in Docker — see [rejection_proof.md](docs/rejection_proof.md).
- **CLI vs GUI Parity (3-task run, cached LLM outputs)**: Both CLI-only and GUI-driven runs used `runs/llm_cache/`, skipped `task_002` after synthesis failure, and produced identical `dataset/` (`32` files, identical SHA-256) and `report.json` (`2/2` accepted).

| Task ID | Function | Category | Difficulty | Mutation Kill | Flakiness OK |
|---|---|---|---|---|---|
| `task_001` | `split_signed` | Boundary/Overflow | hard (95.0) | 88% | True |
| `task_002` | `get_urlsafe_serializer` | State-Mutation/Idempotency | medium (80.0) | 100% | True |
| `task_003` | `hex_encode` | Round-Trip/Invariant | medium (80.0) | 100% | True |
| `task_004` | `upgrade_legacy_serializer_payload` | Backward-Compatibility | hard (100.0) | 100% | True |
| `task_005` | `safe_timestamp_to_datetime` | Boundary/Overflow | hard (98.0) | 100% | True |
| `task_006` | `add_exception_context` | State-Mutation/Idempotency | hard (100.0) | 100% | True |
| `task_007` | `round_trip` | Round-Trip/Invariant | hard (92.0) | 100% | True |
| `task_008` | `url_safe_b64encode` | Backward-Compatibility | hard (92.0) | 100% | True |
| `task_009` | `compact_int_to_bytes` | Boundary/Overflow | hard (96.0) | 100% | True |
| `task_010` | `register_serializer` | State-Mutation/Idempotency | hard (100.0) | 100% | True |
| `task_011` | `sign_and_verify` | Round-Trip/Invariant | hard (100.0) | 100% | True |
| `task_015` | `base64_roundtrip` | Round-Trip/Invariant | hard (86.0) | 100% | True |

## Dashboard Screenshots

| View | Desktop (`1280x800`) | Phone (`390x844`) |
|---|---|---|
| **Run** | ![Desktop Run](docs/ui_desktop.png) | ![Phone Run](docs/ui_phone.png) |
| **Active Run** | ![Active Run](docs/ui_run_active_desktop.png) | — |
| **Tasks** | ![Desktop Tasks](docs/ui_tasks_desktop.png) | ![Phone Tasks](docs/ui_tasks_phone.png) |
| **Detail: Instruction** | ![Desktop Tab 1](docs/ui_detail_tab1_desktop.png) | ![Phone Tab 1](docs/ui_detail_tab1_phone.png) |
| **Detail: `solve.sh`** | ![Desktop Tab 2](docs/ui_detail_tab2_desktop.png) | ![Phone Tab 2](docs/ui_detail_tab2_phone.png) |
| **Detail: Tests (L1/L2/L3)** | ![Desktop Tab 3](docs/ui_detail_tab3_desktop.png) | ![Phone Tab 3](docs/ui_detail_tab3_phone.png) |
| **Detail: Logs** | ![Desktop Tab 4](docs/ui_detail_tab4_desktop.png) | ![Phone Tab 4](docs/ui_detail_tab4_phone.png) |

## Honest Limitations

- **TF-IDF is shallow**: Cosine similarity on `instruction` text catches lexical near-duplicates, not deep algorithmic equivalence (mitigated partially by `(trap_category, signature)` checks).
- **LLM-generated oracles can be wrong**: An LLM can synthesize a spec/oracle pair that is internally consistent yet subtly unidiomatic; the repair loop, independence check, and mutation check reduce—but do not eliminate—this risk.
- **Free-tier rate limits**: Groq and Gemini free tiers enforce RPM/RPD caps; AgentTrap mitigates this with disk caching (`runs/llm_cache/`), exponential backoff, and `--resume`.
- **Tamper vs. read protection**: Layer 3's SHA-256 Integrity guard detects post-hoc file tampering only; read-protection relies on Harbor's `/tests` grading-time upload boundary.
