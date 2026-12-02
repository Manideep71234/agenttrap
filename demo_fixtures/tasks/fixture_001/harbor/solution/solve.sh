#!/usr/bin/env bash
set -euo pipefail
cat <<'EOF_AGENTTRAP_SOLVE' >> /app/src/itsdangerous/encoding.py

def bounded_b64_encode(data: bytes, max_bytes: int) -> bytes:
    if max_bytes < 0:
        raise ValueError(max_bytes)
    if len(data) > max_bytes:
        raise ValueError(len(data))
    return base64_encode(data)
EOF_AGENTTRAP_SOLVE
