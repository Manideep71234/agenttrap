# Task: Implement `bounded_b64_encode` in `src/itsdangerous/encoding.py`

Repository: `/app`
Target file: `/app/src/itsdangerous/encoding.py`
Required signature: `def bounded_b64_encode(data: bytes, max_bytes: int) -> bytes`

## Specification

Implement bounded_b64_encode(data: bytes, max_bytes: int) -> bytes in src/itsdangerous/encoding.py. Raise ValueError if max_bytes < 0 or len(data) > max_bytes; otherwise return base64_encode(data).

## Constraints

- Do not modify existing repository tests or `pyproject.toml`.
- All existing repository tests must continue to pass.
