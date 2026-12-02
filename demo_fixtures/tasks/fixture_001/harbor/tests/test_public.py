from itsdangerous.encoding import bounded_b64_encode
def test_bounded_b64_encode_basic():
    assert bounded_b64_encode(b"hi", 4) == b"aGk"
