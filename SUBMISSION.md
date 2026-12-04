# AgentTrap — Submission

**Repository**: https://github.com/Manideep71234/agenttrap
**Live Demo (Static Replay)**: https://manideep71234.github.io/agenttrap/ *(replayed results from a real run; run `agenttrap ui` locally for live generation)*

## 5-Line Summary
1. **AgentTrap** is a zero-budget, local-first **validated task factory** that generates benchmark tasks for `pallets/itsdangerous` (validated against Harbor 0.27.0 task schema; full `harbor check` needs a paid LLM key).
2. It scans clean Python extension seams via `ast` and filters `297` baseline tests over 3 runs to build `pass_to_pass`.
3. A fallback LLM chain (`Groq -> Gemini Flash -> Gemini Pro`) with disk caching and a local `_preflight_oracle` repair loop synthesizes tasks across adversarial trap categories.
4. A three-layer verifier (L1 public+regression, L2 hidden Hypothesis tests injected at grading time, L3 pristine restore + hook cleanup + SHA-256 tamper report) grades inside `--network=none` Docker containers.
5. A 5-gate validation harness (Nop, Oracle, 8 shortcut agents `a-h`, TF-IDF/symbol diversity, 5x/3x flakiness, plus `>= 80%` AST mutation kill rate) filters tasks into `dataset/` and exports `report.html/json/md`, paired with an optional FastAPI + Flutter Web PWA dashboard.

## Architecture

```mermaid
flowchart LR
    A["Target Repo<br>(pallets/itsdangerous)"] --> B["AST Seam Analyzer<br>& 3x Baseline pytest"]
    B -->|"analysis.json"| C["Adversarial Synthesizer<br>(Groq -> Gemini + Disk Cache + Preflight)"]
    C -->|"runs/tasks/*/task.json"| D["Three-Layer Harbor Verifier<br>(L1 Public, L2 Hidden Hypothesis, L3 Restore/Guard)"]
    D --> E["5-Gate Docker Validation Harness<br>(Nop, Oracle, 8 Shortcuts, Diversity, Flakiness + Mutation)"]
    E -->|"12 Accepted"| F["dataset/ (Harbor Schema 1.4)"]
    E -->|"All Results"| G["report.html / report.json / report.md"]
```

## Results (`pallets/itsdangerous` @ `672971d66a2e`)

- **Pipeline Funnel**: **15 attempted → 12 survived synthesis (`3` failed synthesis: `task_012`–`task_014`) → 12 passed all 5 gates (`0` gate-rejected) → 12 exported** to `dataset/` (`demo_fixtures/` excluded). The local Oracle preflight catches broken reference solutions before the 5 gates.
- **Avg AST Mutation Kill Rate**: `99.0%` | **Flakiness (Oracle 5x / Nop 3x)**: `12/12` stable.
- **3 Hand-Crafted Adversarial Rejections** ([docs/rejection_proof.md](docs/rejection_proof.md)): `weak_hardcodable` (Gate 3), `weak_properties` (Mutation 14.29% < 80%), `weak_flaky_oracle` (Gate 5).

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

## Run Steps (CLI First, Then UI)

### 1. CLI Pipeline
```bash
cp .env.example .env   # Add free-tier GROQ_API_KEY and/or GEMINI_API_KEY
uv sync --python 3.12 --extra dev
uv run agenttrap analyze
uv run agenttrap generate --count 15 --resume
uv run agenttrap validate --resume
uv run agenttrap build
uv run agenttrap report
```

### 2. Optional Web UI (Flutter Web PWA served by FastAPI)
```bash
uv sync --python 3.12 --extra dev --extra ui
uv run agenttrap ui --host 127.0.0.1 --port 8000 --open
```

## Honest Limitations
- **TF-IDF is shallow**: Cosine similarity `< 0.70` catches lexical near-duplicates, not deep algorithmic equivalence.
- **LLM-generated oracles can be wrong**: Preflight, independence, and mutation checks catch broken/weak specs, not subtle semantic mismatches with unstated library conventions.
- **Free-tier rate limits**: Groq/Gemini free tiers enforce RPM/TPM/TPD caps (mitigated via disk cache, fallback, and `--resume`).
- **Tamper vs. read protection**: Layer 3 restores pristine files and reports tampering; read-protection of Layer 2 relies on Harbor's grading-time `/tests` boundary.
- **Full `harbor check`**: Validated against Harbor 0.27.0 `Task` schema locally; `harbor check` itself requires a paid LLM key (`claude-sonnet-4-6`).

## 2-Minute Demo Script (`demo.sh`)
```bash
bash demo.sh
```
Runs `analyze` → `generate --count 15 --resume` → `validate --resume` → `build` → `report` end-to-end.
