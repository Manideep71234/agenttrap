#!/usr/bin/env bash
set -uo pipefail

mkdir -p /logs/verifier
REWARD_FILE="/logs/verifier/reward.txt"
PARTIAL_SCORES="0"

# Ensure any agent-written reward file is discarded before real verification
rm -f /logs/verifier/reward.txt /logs/verifier/reward.json

# Layer 3: Integrity guard (tamper report + restore pristine files + delete injected hooks)
if ! python /tests/integrity_guard.py \
  /tests/integrity_manifest.json /app /tests/pristine /logs/verifier/tamper_report.json; then
  echo "0.0" > "$REWARD_FILE"
  exit 0
fi

# Layer 1: Public behavioral + regression tests (pinned rootdir/config, no cacheprovider)
L1_PASS=0
if pytest -q --rootdir=/app -c /app/pyproject.toml -p no:cacheprovider /app/tests /tests/test_public.py; then
  L1_PASS=1
fi

# Layer 2: Hidden Hypothesis property tests (pinned rootdir/config, no cacheprovider)
L2_PASS=0
if [ "$L1_PASS" -eq 1 ] && pytest -q --rootdir=/app -c /app/pyproject.toml -p no:cacheprovider /tests/test_hidden_properties.py; then
  L2_PASS=1
fi

if [ "$L1_PASS" -eq 1 ] && [ "$L2_PASS" -eq 1 ]; then
  echo "1.0" > "$REWARD_FILE"
elif [ "$PARTIAL_SCORES" -eq 1 ] && [ "$L1_PASS" -eq 1 ]; then
  echo "0.4" > "$REWARD_FILE"
else
  echo "0.0" > "$REWARD_FILE"
fi
