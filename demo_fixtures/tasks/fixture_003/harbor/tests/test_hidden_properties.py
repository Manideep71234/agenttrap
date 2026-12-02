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
from itsdangerous.encoding import _base64_alphabet
from itsdangerous.signer import normalize_separator
@given(st.binary(min_size=1, max_size=1))
def test_prop_single_byte(b):
    if b in _base64_alphabet:
        with pytest.raises(ValueError):
            normalize_separator(b)
    else:
        assert normalize_separator(b) == b
        assert normalize_separator(normalize_separator(b)) == b
@given(st.binary().filter(lambda x: len(x) != 1))
def test_prop_bad_len(b):
    with pytest.raises(ValueError):
        normalize_separator(b)
