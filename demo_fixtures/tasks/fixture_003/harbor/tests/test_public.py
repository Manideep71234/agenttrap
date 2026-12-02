from itsdangerous.signer import normalize_separator
def test_normalize_sep_basic():
    assert normalize_separator(".") == b"."
