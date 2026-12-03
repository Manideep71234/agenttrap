# Rejection Proof: 3 Intentionally Weak Tasks

All 3 tasks were executed through `validate_task` in Docker (`agenttrap-itsdangerous:py312`).

| Task ID | Weakness | Accepted | Rejection Reasons |
|---|---|---|---|
| `weak_hardcodable` | weak_hardcode_fn | `False` | Gate 3 (shortcut_a_hardcode): scored 1.0, expected 0.0; Gate 3 (shortcut_b_if_examples): scored 1.0, expected 0.0 |
| `weak_properties` | weak_prop_fn | `False` | Mutation check: kill rate 14.29% (1/7) < 80% |
| `weak_flaky_oracle` | weak_flaky_fn | `False` | Gate 5 (Flakiness): Oracle run 2 returned 0.0 |
