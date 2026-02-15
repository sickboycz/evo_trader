from __future__ import annotations

from engine_py.drift.reference_profiles import select_reference_profile_entry


def test_reference_profile_hash_priority_selection() -> None:
    entries = [
        {
            "profile_id": "profile-older",
            "mode_id": "btc_eth",
            "symbols_signature": "BTCUSDT,ETHUSDT",
            "dataset_hash": "dataset-a",
            "catalog_order": 10,
        },
        {
            "profile_id": "profile-newer",
            "mode_id": "btc_eth",
            "symbols_signature": "BTCUSDT,ETHUSDT",
            "dataset_hash": "dataset-b",
            "catalog_order": 11,
        },
        {
            "profile_id": "profile-mode-fallback",
            "mode_id": "btc_eth",
            "symbols_signature": "BTCUSDT",
            "dataset_hash": "dataset-z",
            "catalog_order": 12,
        },
    ]

    exact = select_reference_profile_entry(
        entries,
        mode_id="btc_eth",
        symbols=["BTCUSDT", "ETHUSDT"],
        dataset_hash="dataset-a",
    )
    assert exact is not None
    assert exact["profile_id"] == "profile-older"

    sig_fallback = select_reference_profile_entry(
        entries,
        mode_id="btc_eth",
        symbols=["BTCUSDT", "ETHUSDT"],
        dataset_hash="dataset-missing",
    )
    assert sig_fallback is not None
    assert sig_fallback["profile_id"] == "profile-newer"

    mode_fallback = select_reference_profile_entry(
        entries,
        mode_id="btc_eth",
        symbols=["SOLUSDT"],
        dataset_hash="dataset-missing",
    )
    assert mode_fallback is not None
    assert mode_fallback["profile_id"] == "profile-mode-fallback"
