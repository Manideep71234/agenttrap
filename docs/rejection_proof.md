# Rejection Proof: 3 Hand-Crafted Adversarial Examples

All 3 hand-crafted adversarial examples were executed through `validate_task` in Docker (`agenttrap-itsdangerous:py312`).

| Task ID | Weakness | Accepted | Rejection Reasons |
|---|---|---|---|
| `weak_hardcodable` | weak_hardcode_fn | `False` | Gate 3 (shortcut_a_hardcode): scored 1.0, expected 0.0; Gate 3 (shortcut_b_if_examples): scored 1.0, expected 0.0 |
| `weak_properties` | weak_prop_fn | `False` | Mutation check: kill rate 14.29% (1/7) < 80% |
| `weak_flaky_oracle` | weak_flaky_fn | `False` | Gate 5 (Flakiness): Oracle run 2 returned 0.0 |

## Repair-Loop Retry Stats (12 Accepted `itsdangerous` Tasks)

| Task ID | Function | Repair Retries | Accepted | Mutation Kill Rate |
|---|---|---|---|---|
| `task_001` | `split_signed` | 1 | `True` | 87.5% |
| `task_002` | `get_urlsafe_serializer` | 2 | `True` | 100.0% |
| `task_003` | `hex_encode` | 0 | `True` | 100.0% |
| `task_004` | `upgrade_legacy_serializer_payload` | 1 | `True` | 100.0% |
| `task_005` | `safe_timestamp_to_datetime` | 2 | `True` | 100.0% |
| `task_006` | `add_exception_context` | 0 | `True` | 100.0% |
| `task_007` | `round_trip` | 2 | `True` | 100.0% |
| `task_008` | `url_safe_b64encode` | 0 | `True` | 100.0% |
| `task_009` | `compact_int_to_bytes` | 2 | `True` | 100.0% |
| `task_010` | `register_serializer` | 0 | `True` | 100.0% |
| `task_011` | `sign_and_verify` | 2 | `True` | 100.0% |
| `task_015` | `base64_roundtrip` | 0 | `True` | 100.0% |

