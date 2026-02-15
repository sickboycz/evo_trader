from __future__ import annotations

from engine_py.drift.reference_profiles import select_reference_profile_entry


def test_reference_profile_selection_deterministic() -> None:
    entries = [
        {
            "profile_id": "a-profile",
            "mode_id": "curated_small",
            "symbols_signature": "BTCUSDT,ETHUSDT,SOLUSDT",
            "dataset_hash": "dataset-1",
            "catalog_order": 5,
        },
        {
            "profile_id": "b-profile",
            "mode_id": "curated_small",
            "symbols_signature": "BTCUSDT,ETHUSDT,SOLUSDT",
            "dataset_hash": "dataset-1",
            "catalog_order": 5,
        },
    ]
    selected_one = select_reference_profile_entry(
        entries,
        mode_id="curated_small",
        symbols=["SOLUSDT", "ETHUSDT", "BTCUSDT"],
        dataset_hash="dataset-1",
    )
    selected_two = select_reference_profile_entry(
        list(reversed(entries)),
        mode_id="curated_small",
        symbols=["BTCUSDT", "ETHUSDT", "SOLUSDT"],
        dataset_hash="dataset-1",
    )
    assert selected_one is not None and selected_two is not None
    assert selected_one["profile_id"] == selected_two["profile_id"] == "a-profile"
