# Layer 2: Hidden Hypothesis property tests (injected at grading time only).
from hypothesis import settings

settings.register_profile(
    "agenttrap",
    derandomize=True,
    max_examples=300,
    deadline=500,
)
settings.load_profile("agenttrap")

import pytest
from hypothesis import given, strategies as st
from itsdangerous.encoding import canonical_int_roundtrip
@given(st.integers(min_value=0, max_value=2**63 - 1))
def test_prop_roundtrip(n):
    assert canonical_int_roundtrip(n) == n
@given(st.integers(max_value=-1))
def test_prop_neg(n):
    with pytest.raises(ValueError):
        canonical_int_roundtrip(n)
