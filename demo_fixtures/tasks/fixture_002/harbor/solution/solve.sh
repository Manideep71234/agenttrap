#!/usr/bin/env bash
set -euo pipefail
cat <<'EOF_AGENTTRAP_SOLVE' >> /app/src/itsdangerous/encoding.py

def canonical_int_roundtrip(value: int) -> int:
    if value < 0:
        raise ValueError(value)
    return bytes_to_int(int_to_bytes(value))
EOF_AGENTTRAP_SOLVE
