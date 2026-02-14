import pytest

from engine_py.policy.symbols import parse_stable_quotes, split_symbol, validate_btc_stable_symbol


def test_split_symbol_uses_quote_allowlist() -> None:
    base, quote = split_symbol("BTCUSDC", ("USDT", "USDC"))
    assert base == "BTC"
    assert quote == "USDC"


def test_validate_btc_stable_symbol_rejects_non_btc_base() -> None:
    with pytest.raises(ValueError):
        validate_btc_stable_symbol("ETHUSDT", ("USDT", "USDC"))


def test_parse_stable_quotes_rejects_invalid_characters() -> None:
    with pytest.raises(ValueError):
        parse_stable_quotes("USDT,USD1")
