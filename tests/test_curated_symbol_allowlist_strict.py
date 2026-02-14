import pytest

from engine_py.policy.symbols import parse_symbol_list, validate_symbol_for_curated_policy


def test_curated_policy_strict_rejects_base_outside_allowlist() -> None:
    with pytest.raises(ValueError):
        validate_symbol_for_curated_policy(
            "DOGEUSDT",
            stable_quotes=("USDT", "USDC"),
            base_allowlist=("BTC", "ETH", "SOL"),
            curated_policy="strict",
        )


def test_curated_policy_permissive_allows_non_allowlisted_base() -> None:
    base, quote = validate_symbol_for_curated_policy(
        "DOGEUSDT",
        stable_quotes=("USDT", "USDC"),
        base_allowlist=("BTC", "ETH", "SOL"),
        curated_policy="permissive",
    )
    assert base == "DOGE"
    assert quote == "USDT"


def test_parse_symbol_list_strict_enforces_allowlist() -> None:
    with pytest.raises(ValueError):
        parse_symbol_list(
            "BTCUSDT,ETHUSDT,DOGEUSDT",
            stable_quotes=("USDT",),
            base_allowlist=("BTC", "ETH"),
            curated_policy="strict",
        )
