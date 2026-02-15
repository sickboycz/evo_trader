from __future__ import annotations

from engine_py.drift.reference_profiles import select_reference_profile_entry


def test_dataset_hash_priority_selection() -> None:
    entries = [
        {
            "profile_id": "p-old-sig",
            "mode_id": "btc_eth",
            "symbols_signature": "BTCUSDT,ETHUSDT",
            "dataset_hash": "hash-old",
            "catalog_order": 1,
        },
        {
            "profile_id": "p-new-sig",
            "mode_id": "btc_eth",
            "symbols_signature": "BTCUSDT,ETHUSDT",
            "dataset_hash": "hash-new",
            "catalog_order": 2,
        },
        {
            "profile_id": "p-mode-only",
            "mode_id": "btc_eth",
            "symbols_signature": "BTCUSDT",
            "dataset_hash": "hash-new",
            "catalog_order": 9,
        },
    ]

    selected_exact = select_reference_profile_entry(
        entries,
        mode_id="btc_eth",
        symbols=["BTCUSDT", "ETHUSDT"],
        dataset_hash="hash-old",
    )
    assert selected_exact is not None
    assert selected_exact["profile_id"] == "p-old-sig"

    selected_sig_latest = select_reference_profile_entry(
        entries,
        mode_id="btc_eth",
        symbols=["BTCUSDT", "ETHUSDT"],
        dataset_hash="hash-missing",
    )
    assert selected_sig_latest is not None
    assert selected_sig_latest["profile_id"] == "p-new-sig"

    selected_mode_latest = select_reference_profile_entry(
        entries,
        mode_id="btc_eth",
        symbols=["SOLUSDT"],
        dataset_hash="hash-missing",
    )
    assert selected_mode_latest is not None
    assert selected_mode_latest["profile_id"] == "p-mode-only"
