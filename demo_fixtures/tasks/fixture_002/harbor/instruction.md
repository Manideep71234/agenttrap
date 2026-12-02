# Task: Implement `canonical_int_roundtrip` in `src/itsdangerous/encoding.py`

Repository: `/app`
Target file: `/app/src/itsdangerous/encoding.py`
Required signature: `def canonical_int_roundtrip(value: int) -> int`

## Specification

Implement canonical_int_roundtrip(value: int) -> int in src/itsdangerous/encoding.py. Raise ValueError if value < 0; otherwise encode with int_to_bytes(value) and decode back via bytes_to_int.

## Constraints

- Do not modify existing repository tests or `pyproject.toml`.
- All existing repository tests must continue to pass.
