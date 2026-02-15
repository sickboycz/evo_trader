from __future__ import annotations

from engine_py.drift.reference_profiles import select_reference_profile_entry


def test_reference_profile_selection_deterministic_with_hashes() -> None:
    entries = [
        {
            "profile_id": "a",
            "mode_id": "curated_small",
            "symbols_signature": "BTCUSDT,ETHUSDT,SOLUSDT",
            "dataset_hash": "x",
            "catalog_order": 7,
        },
        {
            "profile_id": "b",
            "mode_id": "curated_small",
            "symbols_signature": "BTCUSDT,ETHUSDT,SOLUSDT",
            "dataset_hash": "x",
            "catalog_order": 7,
        },
    ]
    first = select_reference_profile_entry(
        entries,
        mode_id="curated_small",
        symbols=["BTCUSDT", "ETHUSDT", "SOLUSDT"],
        dataset_hash="x",
    )
    second = select_reference_profile_entry(
        list(reversed(entries)),
        mode_id="curated_small",
        symbols=["BTCUSDT", "ETHUSDT", "SOLUSDT"],
        dataset_hash="x",
    )
    assert first is not None and second is not None
    assert first["profile_id"] == second["profile_id"] == "a"
