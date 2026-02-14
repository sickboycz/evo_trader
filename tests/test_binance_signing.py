from sidecars.binance.client import canonical_query, hmac_sha256_hex


def test_canonical_query_has_stable_ordering() -> None:
    params = {"symbol": "BTCUSDT", "timestamp": 1700000000123, "recvWindow": 5000}
    assert canonical_query(params) == "recvWindow=5000&symbol=BTCUSDT&timestamp=1700000000123"


def test_hmac_signature_matches_known_vector() -> None:
    query = "recvWindow=5000&symbol=BTCUSDT&timestamp=1700000000123"
    secret = "test_secret"
    expected = "ea9c1f7e0e5604da1404d7813a3e3f2639654c342ef9d08e4d52be1644b3fc20"
    assert hmac_sha256_hex(secret, query) == expected
