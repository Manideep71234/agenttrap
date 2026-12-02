from itsdangerous.encoding import canonical_int_roundtrip
def test_roundtrip_basic():
    assert canonical_int_roundtrip(42) == 42
