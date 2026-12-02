#!/usr/bin/env bash
set -euo pipefail
cat <<'EOF_AGENTTRAP_SOLVE' >> /app/src/itsdangerous/signer.py

def normalize_separator(sep: str | bytes) -> bytes:
    raw = want_bytes(sep)
    if len(raw) != 1:
        raise ValueError(raw)
    if raw in _base64_alphabet:
        raise ValueError(raw)
    return raw
EOF_AGENTTRAP_SOLVE
