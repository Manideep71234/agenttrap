# Task: Implement `normalize_separator` in `src/itsdangerous/signer.py`

Repository: `/app`
Target file: `/app/src/itsdangerous/signer.py`
Required signature: `def normalize_separator(sep: str | bytes) -> bytes`

## Specification

Implement normalize_separator(sep: str | bytes) -> bytes in src/itsdangerous/signer.py. Convert str to utf-8 bytes via want_bytes(sep), raise ValueError if length != 1 or byte in _base64_alphabet, and return the 1-byte separator.

## Constraints

- Do not modify existing repository tests or `pyproject.toml`.
- All existing repository tests must continue to pass.
